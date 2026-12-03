"""One-time connector from publisher output to an existing workbench site.

The publisher maintains standalone files (topics.json, topics.html, recent.html,
index.html). An already-installed site also has hand-maintained reading entry
pages and a static catalog snapshot. This tool adds the small, fixed links and
managed topic lists there without replacing the rest of those files:

- 00_阅读入口/index.html and
  06_方法与工具/工作台程序/static/index.html get a sidebar link to
  /site/topics.html (once; existing links are left alone).
- 00_阅读入口/近期文档.md and .html get a marker-managed topic list generated
  from topics.json. Text outside the markers is preserved; a missing marker
  pair appends the block once.
- 06_方法与工具/工作台程序/static/snapshot.js is regenerated from the site's
  public catalog with an EmptyStore, so personal records are not copied into a
  static file.

Safety:
- Only those existing files are edited; missing files/directories are reported
  as skipped, never created as placeholders.
- Every target is resolved and checked to remain inside the site; symlink or
  junction targets are refused. User data outside the edit targets is not read.
- Before writing, originals are backed up under .connect/backups/<run_id>/, the
  source hash of each dependency is rechecked, and a failed run restores only
  the files it changed. A file changed by another process after planning is not
  overwritten.
- This tool and tools/publish.py are separate commands; there is no
  cross-program transaction between them.
"""
from pathlib import Path, PurePosixPath
import argparse, codecs, hashlib, html, importlib.util, json, os, re, shutil, sys, tempfile, uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
PROGRAM = ROOT / 'program'
if str(PROGRAM) not in sys.path:
    sys.path.insert(0, str(PROGRAM))

META = '.connect'
MARK_START = '<!-- connect-existing:topics:start -->'
MARK_END = '<!-- connect-existing:topics:end -->'
TOPICS_LINK = '<a href="/site/topics.html">研究主题</a>'
NAV_FILES = ('00_阅读入口/index.html',
             '06_方法与工具/工作台程序/static/index.html')
RECENT_FILES = ('00_阅读入口/近期文档.md', '00_阅读入口/近期文档.html')
SNAPSHOT_REL = '06_方法与工具/工作台程序/static/snapshot.js'


class ConnectError(Exception):
    pass


def now():
    return datetime.now(timezone.utc).isoformat()


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def atomic_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='.__connect_', suffix='.tmp', dir=str(path.parent))
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def is_link(path):
    """True for a symlink or Windows junction; conservative on errors."""
    try:
        if path.is_symlink():
            return True
        check_junction = getattr(path, 'is_junction', None)
        return bool(check_junction and check_junction())
    except OSError:
        return True


def site_path(site_root, path, label):
    root = Path(site_root).resolve()
    p = Path(path)
    try:
        if p.exists() and is_link(p):
            raise ConnectError(label + ' 是符号链接或目录联接，拒绝操作: ' + str(p))
        resolved = p.resolve()
    except ConnectError:
        raise
    except OSError as e:
        raise ConnectError(label + ' 无法解析: ' + str(p) + ' :: ' + str(e))
    if not resolved.is_relative_to(root):
        raise ConnectError(label + ' 解析后逃出 site 目录: ' + str(p))
    parts = resolved.relative_to(root).parts
    if any(part.startswith('07_') for part in parts):
        raise ConnectError(label + ' 解析后落在 07_ 私人目录，拒绝操作: ' + str(p))
    if any(part.startswith('.') for part in parts) and (not parts or parts[0] != META):
        raise ConnectError(label + ' 解析后落在隐藏路径，拒绝操作: ' + str(p))
    return resolved


def decode_text(data):
    bom = data.startswith(codecs.BOM_UTF8)
    return data.decode('utf-8-sig'), (codecs.BOM_UTF8 if bom else b'')


def dump_json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2).encode('utf-8') + b'\n'


# ---------------------------------------------------------------- topics.json

def _valid_topic_target(value):
    if not isinstance(value, str) or not value.strip():
        return None
    if '\\' in value or ':' in value or '\x00' in value:
        return None
    p = PurePosixPath(value)
    if p.is_absolute() or p.suffix.lower() != '.md':
        return None
    parts = p.parts
    if not parts or any(part in ('.', '..') for part in parts):
        return None
    if any(part.startswith('.') for part in parts) or any(part.startswith('07_') for part in parts):
        return None
    return p.as_posix()


def load_topic_entries(site_root, index_name='topics.json'):
    p = site_root / index_name
    if not p.is_file():
        return None
    p = site_path(site_root, p, 'topics.json')
    raw_bytes = p.read_bytes()
    try:
        raw = json.loads(raw_bytes.decode('utf-8-sig'))
    except (UnicodeDecodeError, ValueError):
        raise ConnectError('topics.json 不是有效的 UTF-8 JSON，拒绝据此生成主题列表')
    if not isinstance(raw, dict) or not isinstance(raw.get('topics'), list):
        raise ConnectError('topics.json 不是发布工具维护的格式（缺少 topics 数组）')
    entries, warnings = [], []
    for item in raw['topics']:
        if not isinstance(item, dict):
            warnings.append('topics.json 中存在非对象条目，已跳过')
            continue
        target = _valid_topic_target(item.get('target'))
        if target is None:
            warnings.append('专题 %s 的 target 无效，未写入主题列表' % (item.get('topic_id', '?')))
            continue
        topic_id = item.get('topic_id')
        title = item.get('title') if isinstance(item.get('title'), str) else ''
        title = title.strip() or (str(topic_id) if topic_id else '未命名专题')
        state = item.get('state') if isinstance(item.get('state'), dict) else {}
        updated = item.get('updated_at') if isinstance(item.get('updated_at'), str) else ''
        html_rel = target[:-3] + '.html'
        if not (site_root / Path(html_rel)).is_file():
            warnings.append('专题 %s 的 HTML 尚未发布，主题列表仍按 topics.json 记录' % (topic_id or title))
        entries.append({'topic_id': str(topic_id or ''), 'title': title,
                        'href': '/site/' + quote(html_rel), 'updated_at': updated,
                        'question': str(state.get('question') or ''),
                        'next_step': str(state.get('next_step') or ''),
                        'kind': 'process' if index_name == 'process.json' else 'topic',
                        'parent_target': item.get('parent_target')})
    entries.sort(key=lambda e: (str(e.get('updated_at', '')), e.get('title', '')), reverse=True)
    return {'entries': entries, 'warnings': warnings, 'sha256': sha256_hex(raw_bytes),
            'path': p}


def _clip(text, limit=200):
    text = ' '.join(str(text or '').split())
    return text if len(text) <= limit else text[:limit - 1] + '…'


def _md_link_text(value):
    text = html.escape(str(value), quote=False)
    return text.replace('\\', '\\\\').replace('[', '\\[').replace(']', '\\]')


def topic_block_md(entries):
    lines = [MARK_START, '## 研究主题', '']
    if not entries:
        lines.append('_暂无已发布研究主题。_')
    else:
        for e in entries:
            detail = []
            if e['question']:
                detail.append('当前问题：' + _clip(e['question']))
            if e['next_step']:
                detail.append('下一步：' + _clip(e['next_step']))
            suffix = ''
            if e['updated_at']:
                suffix = '（更新：%s）' % e['updated_at']
            text = '- [%s](%s)%s' % (_md_link_text(_clip(e['title'], 300)), e['href'], suffix)
            if detail:
                text += ' — ' + '；'.join(detail)
            lines.append(text)
    lines.append(MARK_END)
    return '\n'.join(lines)


def topic_block_html(entries):
    lines = [MARK_START, '<section class="connect-existing-topics" aria-label="研究主题">',
             '<h2>研究主题</h2>']
    if not entries:
        lines.append('<p>暂无已发布研究主题。</p>')
    else:
        lines.append('<ul>')
        for e in entries:
            detail = []
            if e['question']:
                detail.append('当前问题：' + _clip(e['question']))
            if e['next_step']:
                detail.append('下一步：' + _clip(e['next_step']))
            suffix = '（更新：%s）' % e['updated_at'] if e['updated_at'] else ''
            extra = '；'.join(detail)
            lines.append('<li><a href="%s">%s</a>%s%s</li>' % (
                html.escape(e['href'], quote=True), html.escape(_clip(e['title'], 300)),
                html.escape(suffix),
                ('<span class="meta"> ' + html.escape(extra) + '</span>') if extra else ''))
        lines.append('</ul>')
    lines.extend(['</section>', MARK_END])
    return '\n'.join(lines)


def replace_or_append_block(text, block):
    starts = text.count(MARK_START)
    ends = text.count(MARK_END)
    if starts == 0 and ends == 0:
        if text and not text.endswith('\n'):
            text += '\n'
        if text:
            text += '\n'
        return text + block + '\n'
    if starts != 1 or ends != 1:
        raise ConnectError('主题列表 marker 不成对，拒绝修改')
    start = text.find(MARK_START)
    end = text.find(MARK_END, start)
    if end < 0:
        raise ConnectError('主题列表 marker 顺序错误，拒绝修改')
    return text[:start] + block + text[end + len(MARK_END):]


# ---------------------------------------------------------------- sidebar link

def _find_div_end(text, opening_start):
    depth = 0
    for m in re.finditer(r'<div\b[^>]*>|</div\s*>', text[opening_start:], re.I):
        if m.group(0).lower().startswith('</'):
            depth -= 1
        else:
            depth += 1
        if depth == 0:
            return opening_start + m.end()
    return None


def _is_sidebar_tag(opening):
    return bool(re.search(r'(?:class|id)\s*=\s*["\'][^"\']*\bsidebar\b', opening, re.I))


def _sidebar_block(text):
    for m in re.finditer(r'<aside\b[^>]*>', text, re.I):
        if not _is_sidebar_tag(m.group(0)):
            continue
        end = re.search(r'</aside\s*>', text[m.end():], re.I)
        if end:
            return m.start(), m.end() + end.end(), '</aside>'
    for m in re.finditer(r'<div\b[^>]*>', text, re.I):
        if not _is_sidebar_tag(m.group(0)):
            continue
        end = _find_div_end(text, m.start())
        if end:
            return m.start(), end, '</div>'
    # A plain <aside> is still a likely sidebar; fall back only if it contains nav.
    for m in re.finditer(r'<aside\b[^>]*>', text, re.I):
        end = re.search(r'</aside\s*>', text[m.end():], re.I)
        if end:
            block_end = m.end() + end.end()
            if re.search(r'<nav\b', text[m.start():block_end], re.I):
                return m.start(), block_end, '</aside>'
    # Last resort: a simple existing nav; safer than creating a new layout block.
    nav = re.search(r'<nav\b[^>]*>.*?</nav\s*>', text, re.S | re.I)
    if nav:
        return nav.start(), nav.end(), '</nav>'
    return None


def add_topics_link(text):
    if re.search(r'<a\b[^>]*data-nav\s*=\s*["\']topics["\']', text, re.I):
        return text, False
    if re.search(r'<a\b[^>]*href\s*=\s*["\']/site/topics\.html["\']', text, re.I):
        return text, False
    block = _sidebar_block(text)
    if block is None:
        raise ConnectError('未找到可安全插入的侧边栏（aside/div.sidebar）')
    start, end, close_tag = block
    scope = text[start:end]
    nav = re.search(r'<nav\b[^>]*>.*?</nav\s*>', scope, re.S | re.I)
    if nav:
        insert_at = start + nav.end() - len('</nav>')
        # Keep the exact matched closing spelling by inserting before the last '<'.
        close_at = scope.rfind('</', start - start, nav.end())
        if close_at >= 0:
            insert_at = start + close_at
    else:
        insert_at = end - len(close_tag)
    return text[:insert_at] + TOPICS_LINK + text[insert_at:], True


# ---------------------------------------------------------------- catalog snapshot

class EmptyStore:
    """Catalog only needs all(); an empty store keeps personal records out."""

    def all(self):
        return []


def _repo_version():
    try:
        return (ROOT / 'VERSION.txt').read_text(encoding='utf-8').strip()
    except OSError:
        return ''


def _parse_snapshot(text):
    m = re.match(r'\s*window\.WORKBENCH_SNAPSHOT\s*=\s*(\{.*\})\s*;?\s*$', text, re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(1))
    except ValueError:
        return None


def _snapshot_deps(site_root, catalog):
    paths = list(catalog.source_paths())
    for rel in ('05_文献阅读/文献元数据.json', '01_工作接续/当前状态.json',
                '01_工作接续/实验索引.json', '01_工作接续/研究关联.json', 'topics.json', 'process.json','documents.json'):
        paths.append(site_root / rel)
    program = site_root / '06_方法与工具/工作台程序'
    paths.extend(program / p for p in ('catalog.py', 'research.py', 'data/directions.json'))
    paths.append(program.parent / 'embodied_survey_v2_20261119/direction_map.json')
    deps = {}
    for p in paths:
        try:
            if p.is_file():
                checked = site_path(site_root, p, 'catalog 源文件')
                deps[str(checked)] = sha256_hex(checked.read_bytes())
        except ConnectError:
            raise
        except OSError:
            deps[str(p.resolve())] = 'unreadable'
    return deps


@contextmanager
def catalog_source(site_root):
    """Use the installed catalog/config for a local site, demo catalog otherwise."""
    deployed = site_root / '06_方法与工具/工作台程序'
    if not (deployed / 'catalog.py').is_file():
        from catalog import Catalog
        yield Catalog
        return
    previous = sys.modules.get('research')
    try:
        loaded = {}
        for name in ('research', 'catalog'):
            path = site_path(site_root, deployed / (name + '.py'), '已部署工作台代码')
            spec = importlib.util.spec_from_file_location('_site_' + name, path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            loaded[name] = module
        sys.modules['research'] = loaded['research']
        yield loaded['catalog'].Catalog
    finally:
        if previous is None: sys.modules.pop('research', None)
        else: sys.modules['research'] = previous


def snapshot_change(site_root, warnings):
    target = site_root / SNAPSHOT_REL
    if not target.is_file():
        return None, 'snapshot.js 不存在，未生成离线快照'
    target = site_path(site_root, target, 'catalog snapshot')
    old = target.read_bytes()
    old_text, bom = decode_text(old)
    old_data = _parse_snapshot(old_text)
    version = _repo_version() or (old_data or {}).get('version') or 'unknown'
    try:
        with catalog_source(site_root) as Catalog:
            catalog = Catalog(site_root, EmptyStore())
            deps_before = _snapshot_deps(site_root, catalog)
            catalog.reload()
            snap = catalog.snapshot()
            deps_after = _snapshot_deps(site_root, catalog)
    except Exception as e:
        return None, 'catalog 快照跳过（%s: %s）' % (type(e).__name__, e)
    if deps_before != deps_after:
        raise ConnectError('catalog 源文件在读取期间发生变化，未生成快照')
    snap['version'] = version
    if isinstance(old_data, dict):
        a, b = dict(snap), dict(old_data)
        a.pop('indexed_at', None)
        b.pop('indexed_at', None)
        if a == b:
            # Keep byte-identical output for an unchanged catalog.
            snap['indexed_at'] = old_data.get('indexed_at', snap.get('indexed_at'))
    text = 'window.WORKBENCH_SNAPSHOT=' + json.dumps(
        snap, ensure_ascii=False, sort_keys=True, separators=(',', ':')) + ';\n'
    new = bom + text.encode('utf-8')
    return {'rel': SNAPSHOT_REL, 'path': target, 'old': old, 'new': new,
            'old_sha256': sha256_hex(old), 'new_sha256': sha256_hex(new),
            'deps': deps_after}, None


# ---------------------------------------------------------------- planning / applying

def _change(rel, path, old, new, reason, deps=None):
    return {'rel': rel, 'path': path, 'old': old, 'new': new,
            'old_sha256': sha256_hex(old), 'new_sha256': sha256_hex(new),
            'reason': reason, 'deps': deps or {}}


def build_plan(site_root):
    changes, skipped, warnings, deps = [], [], [], {}
    for rel in NAV_FILES:
        p = site_root / rel
        if not p.is_file():
            skipped.append({'path': rel, 'reason': '文件不存在，未创建占位文件'})
            continue
        try:
            p = site_path(site_root, p, rel)
            old = p.read_bytes()
            text, bom = decode_text(old)
            new_text, changed = add_topics_link(text)
            if changed:
                changes.append(_change(rel, p, old, bom + new_text.encode('utf-8'), '侧边栏加入研究主题'))
            else:
                skipped.append({'path': rel, 'reason': '已有 /site/topics.html 链接，未重复添加'})
        except UnicodeDecodeError:
            skipped.append({'path': rel, 'reason': '不是 UTF-8 文本，未修改'})
        except ConnectError as e:
            skipped.append({'path': rel, 'reason': str(e)})

    topics = load_topic_entries(site_root)
    if topics is None:
        for rel in RECENT_FILES:
            if (site_root / rel).is_file():
                skipped.append({'path': rel, 'reason': 'topics.json 不存在，无法生成主题列表'})
    else:
        warnings.extend(topics['warnings'])
        deps[str(topics['path'].resolve())] = topics['sha256']
        blocks = {'00_阅读入口/近期文档.md': topic_block_md(topics['entries']),
                  '00_阅读入口/近期文档.html': topic_block_html(topics['entries'])}
        for name,label in [('process.json','过程记录'),('documents.json','项目与独立文档')]:
            extra_index = load_topic_entries(site_root, name)
            if extra_index:
                warnings.extend(extra_index['warnings'])
                deps[str(extra_index['path'].resolve())] = extra_index['sha256']
                for rel, block in list(blocks.items()):
                    extra = (topic_block_md(extra_index['entries']) if rel.endswith('.md')
                             else topic_block_html(extra_index['entries']))
                    extra = extra.replace(MARK_START, '').replace(MARK_END, '').replace('研究主题', label)
                    blocks[rel] = block.replace(MARK_END, extra + '\n' + MARK_END)
        for rel in RECENT_FILES:
            p = site_root / rel
            if not p.is_file():
                skipped.append({'path': rel, 'reason': '文件不存在，未创建占位文件'})
                continue
            try:
                p = site_path(site_root, p, rel)
                old = p.read_bytes()
                text, bom = decode_text(old)
                new_text = replace_or_append_block(text, blocks[rel])
                if new_text != text:
                    changes.append(_change(rel, p, old, bom + new_text.encode('utf-8'),
                                           '更新 marker 管理的主题列表',
                                           dict(deps)))
                else:
                    skipped.append({'path': rel, 'reason': '主题列表已是最新'})
            except UnicodeDecodeError:
                skipped.append({'path': rel, 'reason': '不是 UTF-8 文本，未修改'})
            except ConnectError as e:
                skipped.append({'path': rel, 'reason': str(e)})

    snap, reason = snapshot_change(site_root, warnings)
    if reason:
        skipped.append({'path': SNAPSHOT_REL, 'reason': reason})
    elif snap and snap['new'] != snap['old']:
        changes.append(_change(SNAPSHOT_REL, snap['path'], snap['old'], snap['new'],
                               '用 EmptyStore 同步 catalog 快照', snap['deps']))
        deps.update(snap['deps'])
    elif snap:
        skipped.append({'path': SNAPSHOT_REL, 'reason': 'catalog 快照已是最新'})

    if not (site_root / 'topics.html').is_file():
        warnings.append('topics.html 尚未生成；侧边栏链接将暂时指向未发布页面')
    return {'changes': changes, 'skipped': skipped, 'warnings': warnings, 'deps': deps,
            'topics_count': len(topics['entries']) if topics else 0}


def _verify_deps(deps):
    for path_str, expected in deps.items():
        p = Path(path_str)
        try:
            actual = sha256_hex(p.read_bytes()) if p.is_file() else 'missing'
        except OSError as e:
            raise ConnectError('源文件无法读取，取消写入: %s :: %s' % (path_str, e))
        if actual != expected:
            raise ConnectError('源文件在规划后发生变化，取消写入: ' + path_str)


def _backup(site_root, changes):
    run_id = datetime.now().strftime('%Y%m%d_%H%M%S') + '_' + uuid.uuid4().hex[:8]
    backup_dir = site_root / META / 'backups' / run_id
    backup_dir = site_path(site_root, backup_dir, '备份目录')
    backup_dir.mkdir(parents=True, exist_ok=True)
    entries = []
    for i, ch in enumerate(changes):
        bp = backup_dir / (str(i) + '.bak')
        site_path(site_root, bp, '备份文件')
        atomic_write(bp, ch['old'])
        entries.append({'target': ch['rel'], 'backup': str(i) + '.bak',
                        'sha256': ch['old_sha256'], 'size': len(ch['old'])})
    manifest = {'format': 'research-workbench-connect-backup', 'schema_version': 1,
                'run_id': run_id, 'created_at': now(), 'entries': entries}
    atomic_write(backup_dir / 'manifest.json', dump_json(manifest))
    return run_id, backup_dir.relative_to(site_root).as_posix()


def _restore_changes(changes):
    """Restore only files whose current bytes are still this tool's output."""
    restore_errors = []
    for ch in reversed(changes):
        try:
            current = ch['path'].read_bytes()
            if sha256_hex(current) != ch['new_sha256']:
                restore_errors.append('%s 已被其他写入改变，未覆盖' % ch['rel'])
                continue
            atomic_write(ch['path'], ch['old'])
        except Exception as e:
            restore_errors.append('%s 还原失败: %s' % (ch['rel'], e))
    return restore_errors


def _apply_changes(changes):
    target_paths = {str(ch['path']) for ch in changes}
    deps = {k: v for ch in changes for k, v in ch['deps'].items()
            if k not in target_paths}
    applied = []
    try:
        for ch in changes:
            _verify_deps(deps)  # recheck before every target write
            current = ch['path'].read_bytes()
            if sha256_hex(current) != ch['old_sha256']:
                raise ConnectError('目标文件在规划后发生变化，取消写入: ' + ch['rel'])
            atomic_write(ch['path'], ch['new'])
            applied.append(ch)
    except BaseException:
        restore_errors = _restore_changes(applied)
        if restore_errors:
            raise ConnectError('写入失败；部分文件未能安全还原（保留备份供人工处理）: '
                               + '; '.join(restore_errors))
        raise


def run(argv):
    try:
        return _run(argv)
    except ConnectError as e:
        print(json.dumps({'status': 'error', 'error': str(e)}, ensure_ascii=False), file=sys.stderr)
        return 1
    except (OSError, ValueError) as e:
        print(json.dumps({'status': 'error', 'error': str(e)}, ensure_ascii=False), file=sys.stderr)
        return 1


def _run(argv):
    parser = argparse.ArgumentParser(description='把发布输出接入既有科研工作台站点')
    parser.add_argument('--site', required=True, help='site 目录')
    parser.add_argument('--dry-run', action='store_true', help='只报告将修改的文件，不写任何内容')
    args = parser.parse_args(argv)
    site_root = Path(args.site)
    if not site_root.is_dir():
        raise ConnectError('site 目录不存在: ' + args.site)
    site_root = site_root.resolve()
    if args.dry_run:
        plan = build_plan(site_root)
        changed = [ch['rel'] for ch in plan['changes']]
        short = {'status': 'dry-run-ok', 'site': str(site_root), 'dry_run': True,
                 'changed': changed, 'would_write': changed,
                 'skipped': plan['skipped'], 'warnings': plan['warnings'],
                 'topics': plan['topics_count'], 'backup': None, 'backups': []}
        print(json.dumps(short, ensure_ascii=False))
        return 0

    # The managed recent list is itself a catalog source. A first pass may make
    # the snapshot stale, so a second pass regenerates it from the updated public
    # files. Up to two passes, and each pass has its own backup.
    changed_all, backups, skipped, warnings = [], [], [], []
    topics_count = 0
    applied_batches = []
    try:
        for pass_no in range(2):
            plan = build_plan(site_root)
            topics_count = plan['topics_count']
            for item in plan['skipped']:
                if item not in skipped:
                    skipped.append(item)
            for item in plan['warnings']:
                if item not in warnings:
                    warnings.append(item)
            if not plan['changes']:
                break
            run_id, backup_rel = _backup(site_root, plan['changes'])
            backups.append(backup_rel)
            _apply_changes(plan['changes'])
            applied_batches.append(plan['changes'])
            for ch in plan['changes']:
                if ch['rel'] not in changed_all:
                    changed_all.append(ch['rel'])
            if not any(ch['rel'] == '00_阅读入口/近期文档.md' for ch in plan['changes']):
                break
    except BaseException:
        prior = [ch for batch in applied_batches for ch in batch]
        if prior:
            restore_errors = _restore_changes(prior)
            if restore_errors:
                raise ConnectError('接入失败，且上一次接入写入未能安全还原（保留备份）: '
                                   + '; '.join(restore_errors))
        raise
    short = {'status': 'connected' if changed_all else 'nothing-to-do',
             'site': str(site_root), 'dry_run': False,
             'changed': changed_all, 'would_write': [],
             'skipped': skipped, 'warnings': warnings,
             'topics': topics_count,
             'backup': backups[0] if backups else None, 'backups': backups}
    print(json.dumps(short, ensure_ascii=False))
    return 0


def main():
    sys.exit(run(sys.argv[1:]))


if __name__ == '__main__':
    main()
