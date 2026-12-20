"""Generic research-document publisher for the research-workbench site.

Reads a manifest (topic_id, title, body, target, sources, expected_sha256),
validates the target and every local Markdown link/attachment before writing,
renders Markdown (raw HTML disabled) to a static page carrying the shared
annotation UI (/app/global_notes.js) and consistent navigation, and maintains
topic indexes.

Safety properties:
- Writes only inside <site>/; existing sources and 07_ personal records are
  never touched. Targets are restricted to non-private site descendants:
  absolute paths, traversal, hidden components, 07_ directories and symlink
  escapes are rejected.
- External links are recorded, never requested. Relative local links and
  attachments are resolved against the *published location* (the target's
  directory inside site); root-absolute links starting with /site/ are resolved
  against the site root. Both must stay inside site. Query strings and
  fragments are preserved; a .md link is rewritten to .html only when that
  .html already exists (or is this run's own target), so a published page does
  not claim a valid link to a missing page. /app/ navigation is not supported
  in body links.
- expected_sha256 is the SHA-256 of the existing target .md; mismatch or a
  pre-existing target with expected=null is a conflict and writes nothing.
- Writes are atomic per file only (we do NOT claim whole-run atomicity); a
  journal file makes interrupted runs recoverable on the next invocation, and
  an in-run exception rolls already-replaced files back from backups.
- .publish metadata, backup and journal paths are resolved under site before
  use; journal recovery validates every recorded path and refuses escapes or
  unverifiable entries without touching them.
- Idempotent: re-publishing identical content writes nothing and reports
  status "unchanged". Page HTML carries no wall-clock timestamps so stable
  URLs map to stable bytes.
- The offline topic index is a separate artifact (topics.offline.json);
  program/static/snapshot.js is never touched.
"""
from pathlib import Path, PurePosixPath
import argparse, hashlib, html, json, os, re, shutil, sys, tempfile, time, uuid
from contextlib import contextmanager
from urllib.parse import urlsplit, unquote, quote
from markdown_it import MarkdownIt

SCHEMA = 1
META = '.publish'
MARK = '<!-- research-workbench-publish v1 -->'
MD = MarkdownIt('commonmark', {'html': False, 'linkify': False}).enable('table')

STATE_ALIASES = {
    'question': ('当前问题', '本次问题', '问题'),
    'conclusions': ('已确认结论', '已确认的结论', '结论'),
    'unknowns': ('未知', '待确认', '未解决'),
    'next_step': ('下一步', '后续步骤'),
    'evidence': ('证据', '证据与来源'),
    'authorization': ('授权', '执行授权', '明确授权'),
}
STATE_FIELDS = list(STATE_ALIASES)
STATE_CAP = 400
BODY_CAP = 10 * 1024 * 1024

LIMITATIONS = [
    '仅对单个文件使用原子重命名，不声称多文件整体原子；运行中异常按备份回滚，进程中断由 .publish/journal.json 在下一次运行时显式恢复。',
    '外部链接只记录、不发起请求，不校验可达性。',
    'sources 是作者提供的出处说明，只按原文记录，未逐条核验真实性或可达性。',
    '相对本地链接与附件按发布后的位置（site 内 target 所在目录）解析；/site/ 开头的站内绝对链接按 site 根解析。二者都必须已存在于 site 内；不会把 site 外的附件复制进 site。/app/ 导航不支持写入正文。',
    '链接到 .md 时只在对应 .html 已存在（或本次正是发布该页）时改写；否则拒绝发布，避免生成死链。',
    'site 中的 target .md 以 manifest body 内容为准覆盖；对 site 内 .md 的直接手工修改需先同步回 manifest body，否则会丢失。',
    '主题页 HTML 不含墙钟时间戳（时间只记录在 topics.json），以保证稳定 URL 与幂等字节。',
    '生成的页面通过工作台 /site/ 路由查看时获得完整样式与批注支持；直接用浏览器双击打开时 /app/ 与 /site/ 资源可能不可用。',
    'site/topics.json 若已存在但并非本工具维护的格式，则拒绝覆盖。',
    'dry-run 不获取文件锁、不在 site 内创建任何文件（包括 .publish 元数据目录）。',
]


class PublishError(Exception):
    pass


class ConflictError(Exception):
    pass


def now():
    from datetime import datetime, timezone
    return datetime.now(timezone.utc).isoformat()


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def clean_topic_id(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,100}', value):
        raise PublishError('topic_id 无效：仅允许 1-100 位字母、数字、下划线与连字符')
    return value


def atomic_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.__write_', suffix='.tmp', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


# ---------------------------------------------------------------- metadata paths

def is_link(path):
    """True for a symlink or a Windows junction; conservative on errors."""
    try:
        if path.is_symlink():
            return True
        check_junction = getattr(path, 'is_junction', None)
        return bool(check_junction and check_junction())
    except OSError:
        return True


def site_path(site_root, path, label):
    """Resolve path and reject symlink/junction escapes outside site_root."""
    root = Path(site_root).resolve()
    p = Path(path)
    try:
        if p.exists() and is_link(p):
            raise PublishError(label + ' 是符号链接或目录联接，拒绝操作: ' + str(p))
        resolved = p.resolve()
    except PublishError:
        raise
    except OSError as e:
        raise PublishError(label + ' 无法解析: ' + str(p) + ' :: ' + str(e))
    if not resolved.is_relative_to(root):
        raise PublishError(label + ' 解析后逃出 site 目录（符号链接逃逸）: ' + str(p))
    return resolved


def validate_metadata_layout(site_root):
    """Validate .publish and its managed children before any read/write."""
    meta = site_root / META
    for label, p in (('.publish 元数据目录', meta),
                     ('.publish/state', meta / 'state'),
                     ('.publish/backups', meta / 'backups'),
                     ('.publish/receipts', meta / 'receipts'),
                     ('.publish/lock', meta / 'lock'),
                     ('.publish/journal.json', meta / 'journal.json')):
        site_path(site_root, p, label)
    if meta.exists() and not meta.is_dir():
        raise PublishError('.publish 已存在但不是目录')
    for name in ('state', 'backups', 'receipts'):
        p = meta / name
        if p.exists() and not p.is_dir():
            raise PublishError('.publish/%s 已存在但不是目录' % name)
    return meta


def safe_relative_parts(value, label, allow_tmp=False):
    """Validate a journal-relative POSIX path and return its components."""
    if not isinstance(value, str) or not value:
        raise PublishError(label + ' 必须是非空相对路径')
    if '\\' in value or ':' in value or '\x00' in value:
        raise PublishError(label + ' 包含非法路径字符')
    p = PurePosixPath(value)
    if p.is_absolute():
        raise PublishError(label + ' 不允许绝对路径')
    parts = list(p.parts)
    if not parts or any(part in ('.', '..') for part in parts):
        raise PublishError(label + ' 不允许 . 或 .. 路径成分')
    if any(part.startswith('07_') for part in parts):
        raise PublishError(label + ' 指向 07_ 私人目录，拒绝恢复')
    hidden_idx = {i for i, part in enumerate(parts) if part.startswith('.')}
    if hidden_idx:
        meta_state = parts[0] == META and len(parts) >= 3 and parts[1] == 'state'
        allowed = {0} if meta_state else set()
        if allow_tmp:
            allowed.add(len(parts) - 1)
        if not hidden_idx.issubset(allowed):
            raise PublishError(label + ' 指向受限元数据/隐藏路径，拒绝恢复')
    if allow_tmp:
        name = parts[-1]
        if not (name.startswith('.__pub_') and name.endswith('.tmp')):
            raise PublishError(label + ' 不是发布工具生成的临时文件名')
    return parts


def check_journal_path(site_root, rel, label, allow_tmp=False):
    parts = safe_relative_parts(rel, label, allow_tmp=allow_tmp)
    path = Path(*parts)
    if path.is_absolute():  # defensive; PurePosixPath above already rejects
        raise PublishError(label + ' 不允许绝对路径')
    site_path(site_root, site_root / path, label)
    return path


# ---------------------------------------------------------------- manifest

def load_manifest(input_path):
    p = Path(input_path)
    if not p.is_file():
        raise PublishError('manifest 不存在: ' + str(input_path))
    try:
        data = json.loads(p.read_text(encoding='utf-8-sig'))
    except ValueError:
        raise PublishError('manifest 不是有效的 JSON')
    if not isinstance(data, dict):
        raise PublishError('manifest 必须是 JSON 对象')
    for key in ('topic_id', 'title', 'body', 'target'):
        if key not in data:
            raise PublishError('manifest 缺少字段: ' + key)
    topic_id = clean_topic_id(data['topic_id'])
    title = data['title']
    if not isinstance(title, str) or not title.strip() or len(title) > 300:
        raise PublishError('title 必须是 1-300 字符的字符串')
    body_ref = data['body']
    if not isinstance(body_ref, str) or not body_ref.strip():
        raise PublishError('body 必须是非空相对路径')
    body = Path(body_ref)
    if body.is_absolute() or body.drive:
        raise PublishError('body 不允许绝对路径')
    if not body.parts:
        raise PublishError('body 路径无效')
    manifest_dir = p.parent.resolve()
    body = (manifest_dir / body).resolve()
    if not body.is_relative_to(manifest_dir):
        raise PublishError('body 解析后逃出 manifest 父目录（符号链接逃逸）: ' + body_ref)
    if not body.is_file():
        raise PublishError('body 文件不存在: ' + body_ref)
    if body.stat().st_size > BODY_CAP:
        raise PublishError('body 超过 10MB 上限')
    sources = data.get('sources', [])
    if not isinstance(sources, list) or len(sources) > 50 or \
            any(not isinstance(s, str) or not s.strip() or len(s) > 500 for s in sources):
        raise PublishError('sources 必须是 1-50 条非空字符串（每条 ≤500 字符）')
    expected = data.get('expected_sha256', None)
    if expected is not None:
        if not isinstance(expected, str) or not re.fullmatch(r'[0-9a-fA-F]{64}', expected):
            raise PublishError('expected_sha256 必须是 64 位十六进制 SHA-256 或 null')
        expected = expected.lower()
    state_override = data.get('state', {})
    if not isinstance(state_override, dict) or set(state_override) - set(STATE_FIELDS):
        raise PublishError('manifest.state 只允许字段: ' + ', '.join(STATE_FIELDS))
    return {'topic_id': topic_id, 'title': title.strip(), 'body': body,
            'target': data['target'], 'sources': [s.strip() for s in sources],
            'expected': expected, 'state': state_override,
            'manifest_path': p, 'manifest_sha256': sha256_hex(p.read_bytes())}


def read_body(manifest):
    return manifest['body'].read_bytes()


# ---------------------------------------------------------------- targets

def validate_target(site_root, rel):
    """Return the target as a posix relative path inside site, else raise."""
    if not isinstance(rel, str) or not rel.strip():
        raise PublishError('target 必须是非空相对路径')
    p = Path(rel)
    if p.is_absolute() or p.drive or p.anchor not in ('', str(Path('.').anchor)):
        raise PublishError('target 不允许绝对路径')
    parts = list(p.parts)
    if not parts:
        raise PublishError('target 无效')
    for part in parts:
        if part in ('.', '..'):
            raise PublishError('target 不允许 . 或 .. 路径成分')
        if part.startswith('.'):
            raise PublishError('target 不允许隐藏文件或目录')
        if part.startswith('07_'):
            raise PublishError('target 不允许写入 07_ 私人目录')
        if ':' in part or '\x00' in part:
            raise PublishError('target 包含非法字符')
    if p.suffix.lower() != '.md':
        raise PublishError('target 必须以 .md 结尾')
    root = site_root.resolve()
    cur = root
    for part in parts[:-1]:
        cur = cur / part
        if cur.exists() and is_link(cur):
            raise PublishError('target 经过符号链接目录，拒绝写入')
    final = cur / parts[-1]
    if final.exists() and is_link(final):
        raise PublishError('target 是符号链接，拒绝写入')
    if not final.resolve().is_relative_to(root):
        raise PublishError('target 解析后逃出 site 目录（符号链接逃逸）')
    if (root / Path(*parts)).is_dir():
        raise PublishError('target 指向目录而不是文件')
    md_rel = Path(*parts).as_posix()
    html_rel = Path(*parts).with_suffix('.html').as_posix()
    return md_rel, html_rel


# ---------------------------------------------------------------- markdown

def heading_anchor(title, used):
    slug = 's-' + hashlib.sha256(title.encode()).hexdigest()[:12]
    used[slug] = used.get(slug, 0) + 1
    return slug + ('-' + str(used[slug]) if used[slug] > 1 else '')


def heading_map(text):
    """Return (anchor_ids, {heading_text: anchor_id}) using the same slug scheme."""
    ids, used, mapping = [], {}, {}
    tokens = MD.parse(text)
    for i, t in enumerate(tokens):
        if t.type == 'heading_open':
            title = tokens[i + 1].content if i + 1 < len(tokens) else ''
            anchor = heading_anchor(title or '标题', used)
            ids.append(anchor)
            mapping[title] = anchor
    return ids, mapping


def split_sections(text):
    """Fence-aware heading sections: list of {heading, level, line, text}."""
    sections, cur, fence = [], None, None
    for i, line in enumerate(text.splitlines(), 1):
        stripped = line.strip()
        if fence:
            if cur is not None:
                cur['text'] += line + '\n'
            if stripped.startswith(fence):
                fence = None
            continue
        if stripped.startswith('```') or stripped.startswith('~~~'):
            fence = stripped[:3]
            if cur is not None:
                cur['text'] += line + '\n'
            continue
        m = re.match(r'^(#{1,6})\s+(.*)$', line)
        if m:
            if cur is not None:
                sections.append(cur)
            cur = {'heading': m.group(2).strip(), 'level': len(m.group(1)), 'line': i, 'text': ''}
            continue
        if cur is None:
            cur = {'heading': '', 'level': 0, 'line': 1, 'text': ''}
        cur['text'] += line + '\n'
    if cur is not None and (cur['text'].strip() or cur['heading']):
        sections.append(cur)
    return sections


def extract_state(text, override):
    state = {f: '' for f in STATE_FIELDS}
    alias_sets = {f: {a.casefold() for a in aliases} for f, aliases in STATE_ALIASES.items()}
    for sec in split_sections(text):
        for field, aliases in alias_sets.items():
            if sec['heading'].strip().casefold() in aliases and sec['text'].strip():
                state[field] = (state[field] + '\n' + sec['text'].strip()).strip('\n')
    for field in state:
        state[field] = state[field][:STATE_CAP]
    for key, value in (override or {}).items():
        if isinstance(value, str):
            state[key] = value[:STATE_CAP]
    return state


def render_body(text, site_root, md_rel, external, checks, warnings):
    tokens = MD.parse(text)
    used, ids, text_to_anchor = {}, [], {}
    for i, t in enumerate(tokens):
        if t.type == 'heading_open':
            title = tokens[i + 1].content if i + 1 < len(tokens) else ''
            anchor = heading_anchor(title or '标题', used)
            t.attrSet('id', anchor)
            ids.append(anchor)
            text_to_anchor[title] = anchor
    known_ids = set(ids)
    root = site_root.resolve()
    base_dir = site_root / Path(md_rel).parent
    self_md = (root / Path(md_rel)).resolve()

    def resolve_fragment(frag, known, known_text):
        raw_frag = unquote(frag)
        if not raw_frag:
            return ''
        if raw_frag in known:
            return raw_frag
        if raw_frag in known_text:
            return known_text[raw_frag]  # raw heading text -> generated anchor id
        raise PublishError('锚点不存在于文档: #' + raw_frag)

    def local_parts(raw_path, href):
        """Decode a local URL path and return (parts, root_based)."""
        decoded = unquote(raw_path)
        if not decoded:
            raise PublishError('本地引用路径为空: ' + href)
        if '\\' in decoded or '\x00' in decoded:
            raise PublishError('本地引用包含非法路径字符: ' + href)
        root_based = False
        if decoded.startswith('/'):
            if decoded.startswith('/site/'):
                root_based = True
                decoded = decoded[len('/site/'):]
            elif decoded.startswith('/app/'):
                raise PublishError('正文本地引用不支持 /app/ 应用导航，请改用 /site/ 或相对路径: ' + href)
            else:
                raise PublishError('站内绝对链接必须以 /site/ 开头: ' + href)
        if re.match(r'^[A-Za-z]:', decoded):
            raise PublishError('本地引用不允许操作系统绝对路径: ' + href)
        p = PurePosixPath(decoded)
        if p.is_absolute() or not p.parts:
            raise PublishError('本地引用路径无效: ' + href)
        if root_based and any(part == '..' for part in p.parts):
            raise PublishError('/site/ 引用不允许 .. 路径成分: ' + href)
        checked = [part for part in p.parts if part != '..']
        if any(part.startswith('.') for part in checked):
            raise PublishError('本地引用指向隐藏文件或目录，拒绝: ' + href)
        if any(part.startswith('07_') for part in checked):
            raise PublishError('本地引用指向 07_ 私人目录，拒绝: ' + href)
        if any(':' in part for part in p.parts):
            raise PublishError('本地引用包含非法路径字符: ' + href)
        return p.parts, root_based

    def resolve_local(href):
        sp = urlsplit(href)
        frag = sp.fragment
        query = sp.query
        if sp.path == '':
            # Same-page query and/or fragment. Query is preserved as-is.
            out = ('?' + query) if query else ''
            if frag:
                out += '#' + resolve_fragment(frag, known_ids, text_to_anchor)
            return out
        parts, root_based = local_parts(sp.path, href)
        candidate = (root if root_based else base_dir) / Path(*parts)
        target = candidate.resolve()
        if not target.is_relative_to(root):
            raise PublishError('本地链接或附件指向 site 外: ' + href)
        resolved_parts = target.relative_to(root).parts
        if any(part.startswith('.') for part in resolved_parts):
            raise PublishError('本地引用解析后落在隐藏路径，拒绝: ' + href)
        if any(part.startswith('07_') for part in resolved_parts):
            raise PublishError('本地引用解析后落在 07_ 私人目录，拒绝: ' + href)
        if not target.is_file():
            raise PublishError('本地链接或附件不存在: ' + href)
        rel = target.relative_to(root).as_posix()
        frag_out = ''
        if target.suffix.lower() == '.md':
            html_rel = rel[:-3] + '.html'
            html_path = root / Path(html_rel)
            if not html_path.is_file() and target != self_md:
                raise PublishError('链接的 .html 页面尚未发布，拒绝生成死链: ' + href)
            url = '/site/' + quote(html_rel)
            if frag:
                if target == self_md:
                    frag_out = resolve_fragment(frag, known_ids, text_to_anchor)
                else:
                    t_ids, t_map = heading_map(target.read_text(encoding='utf-8-sig'))
                    frag_out = resolve_fragment(frag, set(t_ids), t_map)
        else:
            url = '/site/' + quote(rel)
            if frag:
                warnings.append('非 Markdown 目标无法校验锚点: ' + href)
                frag_out = frag
        if query:
            url += '?' + query
        if frag_out:
            url += '#' + frag_out
        return url

    def walk(tokens):
        for t in tokens:
            yield t
            if t.children:
                yield from walk(t.children)

    local = 0
    for t in walk(tokens):
        if t.type == 'link_open' and t.attrGet('href') is not None:
            href = t.attrGet('href')
            if re.match(r'^[A-Za-z]:[\\/]', href):
                raise PublishError('本地引用不允许操作系统绝对路径: ' + href)
            sp = urlsplit(href)
            if href.startswith('//') or sp.scheme or sp.netloc:
                if href not in external:
                    external.append(href)
                t.attrSet('target', '_blank')
                t.attrSet('rel', 'noopener noreferrer')
                continue
            t.attrSet('href', resolve_local(href))
            local += 1
        elif t.type == 'image' and t.attrGet('src') is not None:
            src = t.attrGet('src')
            if re.match(r'^[A-Za-z]:[\\/]', src):
                raise PublishError('本地引用不允许操作系统绝对路径: ' + src)
            sp = urlsplit(src)
            if src.startswith('//') or sp.scheme or sp.netloc:
                if src not in external:
                    external.append(src)
                continue
            t.attrSet('src', resolve_local(src))
            local += 1
    checks.append({'name': '本地链接与附件校验', 'result': 'ok',
                   'detail': '校验并重写 %d 个本地引用；外部链接 %d 个仅记录未请求' % (local, len(external))})
    return MD.renderer.render(tokens, MD.options, {})


# ---------------------------------------------------------------- HTML pages

NAV = ('<nav class="pub-nav" aria-label="发布导航">'
       '<a href="/app/">科研工作台</a><a href="/site/index.html">发布首页</a>'
       '<a href="/site/topics.html">全部专题</a><a href="/site/recent.html">最近更新</a></nav>')


def esc(value):
    return html.escape(str(value or ''))


def topic_page(title, body_html, md_rel, sources, body_sha):
    src_lines = ''.join(
        '<li><a href="%s" target="_blank" rel="noopener noreferrer">%s</a></li>' % (esc(s), esc(s))
        if re.match(r'^https?://', s) else '<li>%s</li>' % esc(s) for s in sources)
    footer = ('<footer class="pub-meta"><p>来源（作者在清单中提供，未逐条核验）：</p><ul>%s</ul>'
              '<p class="meta">正文校验值 sha256: %s · 原稿：<a href="/site/%s">%s</a></p>'
              '<p class="meta">页面由 tools/publish.py 生成；选中文字可在右下角“批注与讨论”中批注。</p></footer>'
              % (src_lines, esc(body_sha), quote(md_rel), esc(md_rel)))
    return ('<!doctype html>' + MARK + '\n<html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            '<title>%s</title><link rel="stylesheet" href="/app/style.css">'
            '<link rel="stylesheet" href="/app/annotations.css">'
            '<script src="/app/global_notes.js" defer></script></head>'
            '<body><div class="shell">%s<main class="pub-page"><article class="article">%s</article>%s</main></div></body></html>\n'
            % (esc(title), NAV, body_html, footer))


def link_cell(entry):
    rel = str(entry.get('target', ''))
    href = '/site/' + quote(Path(rel).with_suffix('.html').as_posix()) if rel else '#'
    return '<a href="%s">%s</a>' % (href, esc(entry.get('title', entry.get('topic_id', ''))))


def topics_page(topics):
    rows = ''.join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>'
                   % (link_cell(t), esc(t.get('topic_id')), esc((t.get('state') or {}).get('question') or ''),
                      esc((t.get('state') or {}).get('next_step') or ''), esc(str(t.get('updated_at', ''))))
                   for t in topics)
    return ('<!doctype html>' + MARK + '\n<html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><title>全部专题</title>'
            '<link rel="stylesheet" href="/app/style.css"><script src="/app/global_notes.js" defer></script></head>'
            '<body><div class="shell">%s<main class="pub-page"><h1>全部专题</h1>'
            '<p class="subtitle">每条 topic 只保留最近一次发布记录。</p>'
            '<div class="tablewrap"><table><thead><tr><th>专题</th><th>编号</th><th>当前问题</th><th>下一步</th><th>更新时间</th></tr></thead>'
            '<tbody>%s</tbody></table></div></main></div></body></html>\n' % (NAV, rows))


def recent_page(topics):
    by_time = sorted([t for t in topics], key=lambda t: str(t.get('updated_at', '')), reverse=True)
    rows = ''.join('<li>%s<span class="meta"> %s · %s</span></li>'
                   % (link_cell(t), esc(str(t.get('updated_at', ''))),
                      esc((t.get('state') or {}).get('next_step') or '')) for t in by_time)
    return ('<!doctype html>' + MARK + '\n<html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><title>最近更新</title>'
            '<link rel="stylesheet" href="/app/style.css"><script src="/app/global_notes.js" defer></script></head>'
            '<body><div class="shell">%s<main class="pub-page"><h1>最近更新</h1>'
            '<p class="subtitle">每个 topic 一条最近记录，按更新时间倒序。</p><ul class="linklist">%s</ul></main></div></body></html>\n'
            % (NAV, rows))


def index_page(topics):
    return ('<!doctype html>' + MARK + '\n<html lang="zh-CN"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1"><title>研究发布首页</title>'
            '<link rel="stylesheet" href="/app/style.css"><script src="/app/global_notes.js" defer></script></head>'
            '<body><div class="shell">%s<main class="pub-page"><h1>研究发布首页</h1>'
            '<p class="subtitle">由 tools/publish.py 维护的公开专题页面；原始资料与个人记录保持不变。</p>'
            '<div class="stats"><div><b>%d</b><span>个专题</span></div></div>'
            '<div class="linklist"><a href="/site/topics.html">全部专题</a><a href="/site/recent.html">最近更新</a>'
            '<a href="/app/">打开科研工作台</a></div></main></div></body></html>\n' % (NAV, len(topics)))


# ---------------------------------------------------------------- topics.json

def load_topics(site_root):
    p = site_root / 'topics.json'
    if not p.exists():
        return {'schema_version': SCHEMA, 'updated_at': '', 'topics': []}, {}
    try:
        raw = json.loads(p.read_text(encoding='utf-8'))
    except ValueError:
        raise PublishError('site/topics.json 不是有效的 JSON，拒绝覆盖')
    if not isinstance(raw, dict) or not isinstance(raw.get('topics'), list):
        raise PublishError('site/topics.json 不是本工具维护的格式（缺少 topics 数组），拒绝覆盖')
    by_id = {}
    for t in raw['topics']:
        if isinstance(t, dict) and t.get('topic_id'):
            by_id[str(t['topic_id'])] = t
    return raw, by_id


def merge_topics(raw, by_id, entry):
    """Upsert one entry, preserving unknown fields and every other topic."""
    existing = by_id.get(entry['topic_id'])
    if existing is not None:
        unknown = {k: v for k, v in existing.items() if k not in entry}
        merged = {**entry, **unknown}
        topics = [merged if (isinstance(t, dict) and str(t.get('topic_id')) == entry['topic_id']) else t
                  for t in raw['topics']]
    else:
        topics = [t for t in raw['topics']] + [entry]
    result = {k: v for k, v in raw.items() if k not in ('topics', 'schema_version', 'updated_at')}
    result.update({'schema_version': SCHEMA, 'updated_at': max(t.get('updated_at', '') for t in topics), 'topics': topics})
    return result


def dump_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8') + b'\n'


# ---------------------------------------------------------------- journal / recovery

def journal_bytes(run_id, entries):
    return dump_json({'format': 'research-workbench-publish-journal', 'schema_version': 1,
                      'run_id': run_id, 'entries': entries})


def recover_if_needed(site_root, meta):
    site_root = Path(site_root).resolve()
    meta = Path(meta)
    validate_metadata_layout(site_root)
    jp = meta / 'journal.json'
    site_path(site_root, jp, 'journal')
    if not jp.exists() and not is_link(jp):
        return False
    if not jp.is_file():
        raise PublishError('journal 不是普通文件，拒绝恢复: ' + str(jp))
    try:
        journal = json.loads(jp.read_text(encoding='utf-8'))
    except ValueError:
        raise PublishError('journal 不是有效的 JSON，拒绝恢复（文件保留）')
    if not isinstance(journal, dict) or \
            journal.get('format') != 'research-workbench-publish-journal' or \
            journal.get('schema_version') != 1:
        raise PublishError('journal 格式不支持，拒绝恢复（文件保留）')
    run_id = journal.get('run_id')
    if not isinstance(run_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', run_id):
        raise PublishError('journal run_id 无效，拒绝恢复（文件保留）')
    entries = journal.get('entries')
    if not isinstance(entries, list):
        raise PublishError('journal entries 无效，拒绝恢复（文件保留）')
    backup_root = meta / 'backups'
    site_path(site_root, backup_root, 'journal 备份目录')
    backup_dir = backup_root / run_id
    site_path(site_root, backup_dir, 'journal 运行备份目录')

    checked, finals, tmps, idxs = [], set(), set(), set()
    for e in entries:
        if not isinstance(e, dict):
            raise PublishError('journal 条目无效，拒绝恢复（文件保留）')
        final_rel = check_journal_path(site_root, e.get('path'), 'journal path')
        tmp_rel = check_journal_path(site_root, e.get('tmp'), 'journal tmp', allow_tmp=True)
        if final_rel.parent != tmp_rel.parent:
            raise PublishError('journal tmp 与 target 不在同一目录，拒绝恢复')
        idx = e.get('idx')
        if type(idx) is not int or idx < 0:
            raise PublishError('journal idx 无效，拒绝恢复')
        expected_tmp = '.__pub_%s_%d.tmp' % (run_id, idx)
        if tmp_rel.name != expected_tmp:
            raise PublishError('journal tmp 文件名与 run/index 不符，拒绝恢复')
        if not isinstance(e.get('had_original'), bool) or not isinstance(e.get('done'), bool):
            raise PublishError('journal 条目标记无效，拒绝恢复')
        key_final, key_tmp = final_rel.as_posix(), tmp_rel.as_posix()
        if key_final in finals or key_tmp in tmps or idx in idxs:
            raise PublishError('journal 条目重复，拒绝恢复')
        finals.add(key_final)
        tmps.add(key_tmp)
        idxs.add(idx)
        backup_file = backup_dir / str(idx)
        site_path(site_root, backup_file, 'journal 备份文件')
        checked.append((e, final_rel, tmp_rel, backup_file))

    for e, final_rel, tmp_rel, backup_file in checked:
        if e['done']:
            continue
        final = site_root / final_rel
        tmp = site_root / tmp_rel
        if tmp.exists():
            os.replace(tmp, final)
            e['done'] = True
        elif final.exists():
            e['done'] = True  # replace already happened before the crash
        elif e['had_original']:
            if not backup_file.is_file():
                raise PublishError('journal 引用的备份缺失，拒绝恢复: ' + str(backup_file))
            atomic_write(final, backup_file.read_bytes())
            e['done'] = True
        else:
            e['done'] = True  # nothing was written
        atomic_write(jp, journal_bytes(run_id, entries))
    jp.unlink(missing_ok=True)
    shutil.rmtree(backup_dir, ignore_errors=True)
    return True


def write_outputs(site_root, outputs):
    """Write with per-file atomic rename, backups, journal and rollback."""
    site_root = Path(site_root).resolve()
    validate_metadata_layout(site_root)
    for path, _ in outputs:
        site_path(site_root, path, '输出路径')
    meta = site_root / META
    run_id = uuid.uuid4().hex[:12]
    backup_dir = meta / 'backups' / run_id
    site_path(site_root, backup_dir, '运行备份目录')
    entries = []
    for idx, (path, data) in enumerate(outputs):
        path = Path(path)
        site_path(site_root, path, '输出路径')
        had = path.exists()
        if had:
            backup_dir.mkdir(parents=True, exist_ok=True)
            backup_file = backup_dir / str(idx)
            site_path(site_root, backup_file, '备份文件')
            atomic_write(backup_file, path.read_bytes())
        tmp = path.parent / ('.__pub_%s_%d.tmp' % (run_id, idx))
        site_path(site_root, tmp, '临时输出文件')
        tmp.parent.mkdir(parents=True, exist_ok=True)
        with tmp.open('wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        entries.append({'path': path.relative_to(site_root).as_posix(),
                        'tmp': tmp.relative_to(site_root).as_posix(),
                        'idx': idx, 'done': False, 'had_original': had})
    jp = meta / 'journal.json'
    site_path(site_root, jp, 'journal')
    atomic_write(jp, journal_bytes(run_id, entries))
    try:
        for e in entries:
            os.replace(site_root / e['tmp'], site_root / e['path'])
            e['done'] = True
            atomic_write(jp, journal_bytes(run_id, entries))
    except BaseException:
        try:
            for e in entries:
                if e['done']:
                    final = site_root / e['path']
                    if e['had_original']:
                        atomic_write(final, (backup_dir / str(e['idx'])).read_bytes())
                    else:
                        final.unlink(missing_ok=True)
                else:
                    (site_root / e['tmp']).unlink(missing_ok=True)
            jp.unlink(missing_ok=True)
            shutil.rmtree(backup_dir, ignore_errors=True)
        except Exception:
            pass  # journal stays behind for explicit crash recovery
        raise
    jp.unlink(missing_ok=True)
    shutil.rmtree(backup_dir, ignore_errors=True)
    return run_id


# ---------------------------------------------------------------- locking

class FileLock:
    def __init__(self, site_root):
        site_root = Path(site_root).resolve()
        self.dir = site_root / META
        validate_metadata_layout(site_root)
        self.dir.mkdir(parents=True, exist_ok=True)
        lock_path = self.dir / 'lock'
        site_path(site_root, lock_path, 'lock 文件')
        self.file = lock_path.open('a+b')
        try:
            if os.name == 'nt':
                import msvcrt
                self.file.seek(0)
                self.file.write(b'1')
                self.file.flush()
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as e:
            self.file.close()
            raise PublishError('另一个发布正在进行，未能获得文件锁；请稍后重试。' + str(e))

    def release(self):
        try:
            if os.name == 'nt':
                import msvcrt
                self.file.seek(0)
                msvcrt.locking(self.file.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.file.fileno(), fcntl.LOCK_UN)
        finally:
            self.file.close()


@contextmanager
def lock_site(site_root):
    lock = FileLock(site_root)
    try:
        yield lock
    finally:
        lock.release()


# ---------------------------------------------------------------- planning

def check_registration(root, group, topic_id, target):
    # Called again under lock. Process notes share a topic ID but not its target.
    for name in ('topics', 'documents', 'process'):
        path = site_path(root, root / (name + '.json'), '登记索引')
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        if not isinstance(data, dict) or not isinstance(data.get('topics'), list):
            raise PublishError('无法识别登记索引：' + path.name)
        for row in data['topics']:
            if not isinstance(row, dict) or not all(isinstance(row.get(k), str) for k in ('topic_id', 'target')):
                raise PublishError('登记条目格式错误：' + path.name)
            same_id = row['topic_id'] == topic_id
            if Path(row['target']) == Path(target) and (name != group or not same_id):
                raise PublishError('正文已有登记，请复用原编号和类型：' + row['topic_id'])
            if same_id and name == group and row['target'] != target:
                raise PublishError('登记编号已对应另一份正文，请核对目标路径')
            if same_id and {group, name} == {'topics', 'documents'}:
                raise PublishError('主题与独立文档不能共用编号')


def plan(site_root, manifest, group='topics'):
    checks, warnings, external = [], [], []
    validate_metadata_layout(site_root)
    md_rel, html_rel = validate_target(site_root, manifest['target'])
    checks.append({'name': 'target 路径安全', 'result': 'ok',
                   'detail': '相对路径、非隐藏、非 07_、无符号链接逃逸，位于 site 内'})
    body_bytes = read_body(manifest)
    body_sha = sha256_hex(body_bytes)
    md_path = site_root / md_rel
    if md_path.exists():
        current_sha = sha256_hex(md_path.read_bytes())
        if manifest['expected'] is None:
            raise ConflictError('target 已存在但 expected_sha256 为 null，拒绝覆盖现有文件')
        if current_sha != manifest['expected']:
            raise ConflictError('expected_sha256 与 site 中现有 target 不符：'
                                '现有 %s，期望 %s；未写入任何文件' % (current_sha, manifest['expected']))
        checks.append({'name': 'expected_sha256 冲突检查', 'result': 'ok', 'detail': '与现有 target 一致'})
    else:
        if manifest['expected'] is not None:
            raise ConflictError('expected_sha256 已给出但 target 不存在，请使用 null 新建')
        checks.append({'name': 'expected_sha256 冲突检查', 'result': 'ok', 'detail': '新建 target'})
    text = body_bytes.decode('utf-8-sig')
    body_html = render_body(text, site_root, md_rel, external, checks, warnings)
    checks.append({'name': 'Markdown 渲染', 'result': 'ok',
                   'detail': 'commonmark + table，原始 HTML 禁用（原样转义）'})
    state = extract_state(text, manifest.get('state'))
    granted = [f for f in STATE_FIELDS if f != 'authorization' and state[f]]
    checks.append({'name': '短状态提取', 'result': 'ok',
                   'detail': '提取字段: %s；授权仅在正文或 manifest 显式给出时记录，不推断'
                             % (', '.join(granted) if granted else '无')})
    checks.append({'name': 'sources 来源说明', 'result': 'ok',
                   'detail': '%d 条出处说明仅按清单记录，未逐条核验真实性或可达性' % len(manifest['sources'])})

    raw, by_id = load_topics(site_root)
    check_registration(site_root, group, manifest['topic_id'], md_rel)
    existing = by_id.get(manifest['topic_id'])
    other_count = len([t for t in raw['topics'] if str(t.get('topic_id')) != manifest['topic_id']])
    checks.append({'name': 'topics.json 合并', 'result': 'ok',
                   'detail': '保留其他 %d 个 topic 与条目内未知字段' % other_count})

    page = topic_page(manifest['title'], body_html, md_rel, manifest['sources'], body_sha)
    page_bytes = page.encode('utf-8')
    html_path = site_root / html_rel
    state_path = site_root / META / 'state' / (manifest['topic_id'] + '.json')
    site_path(site_root, state_path, '专题状态输出路径')
    def state_matches():
        if not state_path.exists():
            return False
        try:
            return json.loads(state_path.read_text(encoding='utf-8')).get('state') == state
        except ValueError:
            return False

    # Content-level comparison decides idempotence; timestamps are only bumped
    # when content actually changes, so a re-run is byte-identical.
    content_same = (
        md_path.exists() and md_path.read_bytes() == body_bytes
        and existing is not None
        and existing.get('body_sha256') == body_sha
        and existing.get('title') == manifest['title']
        and existing.get('target') == md_rel
        and existing.get('sources') == manifest['sources']
        and existing.get('state') == state
        and html_path.exists() and html_path.read_bytes() == page_bytes
        and state_matches())
    stamp = ((existing or {}).get('updated_at') if content_same else None) or now()
    entry = {'topic_id': manifest['topic_id'], 'title': manifest['title'],
             'target': md_rel, 'sources': manifest['sources'],
             'published_at': (existing or {}).get('published_at', stamp),
             'updated_at': stamp, 'body_sha256': body_sha,
             'html_sha256': sha256_hex(page_bytes),
             'state': state}
    topics_raw = merge_topics(raw, by_id, entry)

    state_doc = {'schema_version': SCHEMA, 'topic_id': manifest['topic_id'],
                 'title': manifest['title'], 'target': md_rel,
                 'sources': manifest['sources'], 'published_at': entry['published_at'],
                 'updated_at': stamp, 'body_sha256': body_sha,
                 'html_sha256': entry['html_sha256'], 'state': state,
                 'manifest': {'body': str(manifest['body'])}}
    if state_path.exists():
        try:
            old_state = json.loads(state_path.read_text(encoding='utf-8'))
            unknown = {k: v for k, v in old_state.items() if k not in state_doc}
            state_doc = {**state_doc, **unknown}
        except ValueError:
            pass
    outputs = [
        (md_path, body_bytes),
        (html_path, page_bytes),
        (state_path, dump_json(state_doc)),
        (site_root / 'topics.json', dump_json(topics_raw)),
        (site_root / 'topics.offline.json', dump_json(topics_raw)),
        (site_root / 'topics.html', topics_page(topics_raw['topics']).encode('utf-8')),
        (site_root / 'recent.html', recent_page(topics_raw['topics']).encode('utf-8')),
        (site_root / 'index.html', index_page(topics_raw['topics']).encode('utf-8')),
    ]
    for path, _ in outputs[:2]:
        if path.exists() and path.is_dir():
            raise PublishError('输出路径是目录: ' + str(path))
    for path in (site_root / 'topics.html', site_root / 'recent.html', site_root / 'index.html'):
        if path.exists() and MARK not in path.read_text(encoding='utf-8', errors='replace'):
            raise PublishError('该文件已存在且非本工具生成，拒绝覆盖: ' + path.name)
    unchanged = all(p.exists() and p.read_bytes() == d for p, d in outputs)
    return {'outputs': outputs, 'unchanged': unchanged, 'md_rel': md_rel, 'html_rel': html_rel,
            'body_sha': body_sha, 'html_sha': entry['html_sha256'], 'stamp': stamp,
            'checks': checks, 'warnings': warnings, 'external': external,
            'entry': entry, 'state': state, 'state_path': state_path}


# ---------------------------------------------------------------- CLI

def run(argv):
    try:
        return _run(argv)
    except ConflictError as e:
        print(json.dumps({'status': 'conflict', 'error': str(e)}, ensure_ascii=False), file=sys.stderr)
        return 2
    except (PublishError, OSError, ValueError) as e:
        print(json.dumps({'status': 'error', 'error': str(e)}, ensure_ascii=False), file=sys.stderr)
        return 1


def _run(argv):
    parser = argparse.ArgumentParser(description='发布研究文档到本机 site')
    parser.add_argument('--site', required=True, help='site 目录')
    parser.add_argument('--input', required=True, help='manifest.json 路径')
    parser.add_argument('--dry-run', action='store_true', help='只校验与报告，不写任何文件')
    args = parser.parse_args(argv)
    site_root = Path(args.site)
    if not site_root.is_dir():
        raise PublishError('site 目录不存在: ' + args.site)
    site_root = site_root.resolve()
    if __name__ == '__main__':
        import space
        space.require_configured_site(site_root)
    manifest = load_manifest(args.input)
    report = plan(site_root, manifest)
    short = {'status': None, 'topic_id': manifest['topic_id'], 'target': report['md_rel'],
             'md_sha256': report['body_sha'], 'html_sha256': report['html_sha'],
             'changed': not report['unchanged'], 'dry_run': args.dry_run,
             'checks': len(report['checks']), 'warnings': len(report['warnings']),
             'external_links': len(report['external']), 'receipt': None}
    if args.dry_run:
        short['status'] = 'dry-run-ok'
        short['would_write'] = [p.relative_to(site_root).as_posix() for p, _ in report['outputs']]
        print(json.dumps(short, ensure_ascii=False))
        return 0
    run_id = None
    with lock_site(site_root):
        recover_if_needed(site_root, site_root / META)
        report = plan(site_root, manifest)  # re-plan under the lock
        short['changed'] = not report['unchanged']
        if not report['unchanged']:
            run_id = write_outputs(site_root, report['outputs'])
        receipt = {'format': 'research-workbench-publish-receipt', 'schema_version': 1,
                   'run_id': run_id or 'unchanged-' + uuid.uuid4().hex[:8],
                   'topic_id': manifest['topic_id'], 'title': manifest['title'],
                   'status': 'unchanged' if report['unchanged'] else 'published',
                   'dry_run': False, 'changed': not report['unchanged'],
                   'input': {'manifest': str(args.input),
                             'manifest_sha256': manifest['manifest_sha256'],
                             'body': str(manifest['body']), 'body_sha256': report['body_sha'],
                             'expected_sha256': manifest['expected'],
                             'sources': manifest['sources']},
                   'output': {'md': report['md_rel'], 'md_sha256': report['body_sha'],
                              'html': report['html_rel'], 'html_sha256': report['html_sha'],
                              'state': '.publish/state/%s.json' % manifest['topic_id'],
                              'topics_json': 'topics.json', 'topics_sha256':
                                  sha256_hex((site_root / 'topics.json').read_bytes())},
                   'checks': report['checks'], 'warnings': report['warnings'],
                   'external_links': report['external'], 'limitations': LIMITATIONS}
        receipt_path = site_root / META / 'receipts' / (receipt['run_id'] + '.json')
        site_path(site_root, receipt_path, 'receipt 路径')
        atomic_write(receipt_path, dump_json(receipt))
        short['receipt'] = receipt_path.relative_to(site_root).as_posix()
    short['status'] = 'unchanged' if report['unchanged'] else 'published'
    if __name__ == '__main__' and (site_root / space.MARKER).is_file():
        try:
            short['connection'] = space.sync(site_root)
        except (OSError, ValueError, PublishError, RuntimeError) as exc:
            short.update(status='incomplete', published=True, error=str(exc))
            print(json.dumps(short, ensure_ascii=False))
            return 1
    print(json.dumps(short, ensure_ascii=False))
    return 0


def main():
    sys.exit(run(sys.argv[1:]))


if __name__ == '__main__':
    main()
