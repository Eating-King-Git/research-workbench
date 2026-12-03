"""Return one published topic's short state and relevant body sections.

Reads only the requested topic's per-topic state JSON and its published site
Markdown; other topics' bodies are never loaded. Sections can be filtered by
keywords (all terms must appear in heading+text) and by an optional SHA-256
hash list. Hash semantics: sha256 of the section's exact text as parsed from
the site .md (UTF-8, BOM stripped, heading line excluded, LF line endings),
hex-encoded; body_sha256 is the sha256 of the raw md file bytes and is
compared against the value recorded at publish time. Output JSON is trimmed
to fit --max-chars; the last included section is cut first, then state text.
If the fixed metadata cannot fit, the command exits non-zero without printing
an over-budget JSON document.
"""
from pathlib import Path
import argparse, hashlib, json, re, sys

SCHEMA = 1
STATE_FIELDS = ('question', 'conclusions', 'unknowns', 'next_step', 'evidence', 'authorization')
STATE_LABELS = {'question': '当前问题', 'conclusions': '已确认结论', 'unknowns': '未知',
                'next_step': '下一步', 'evidence': '证据', 'authorization': '授权'}


class ContextError(Exception):
    pass


def fail(message):
    raise ContextError(message)


def sha256_hex(data):
    return hashlib.sha256(data.encode('utf-8')).hexdigest()


def clean_topic_id(value):
    if not value or not re.fullmatch(r'[a-zA-Z0-9_-]{1,100}', value):
        fail('topic 编号无效')
    return value


def is_link(path):
    """True for a symlink or a Windows junction; conservative on errors."""
    try:
        if path.is_symlink():
            return True
        check_junction = getattr(path, 'is_junction', None)
        return bool(check_junction and check_junction())
    except OSError:
        return True


def validate_state_target(site_root, target):
    """Validate a state-recorded target before reading it.

    The state JSON is local input and can be edited, so the target gets the
    same public-site rules as publisher targets: relative, non-hidden,
    non-07_, Markdown only, and no symlink/junction escape. Returns
    (normalized relative path, resolved file path) after the file check.
    """
    if not isinstance(target, str) or not target.strip():
        fail('专题状态缺少有效的 target 字段')
    p = Path(target)
    if p.is_absolute() or p.drive or p.anchor not in ('', str(Path('.').anchor)):
        fail('专题状态的 target 不允许绝对路径')
    parts = list(p.parts)
    if not parts:
        fail('专题状态的 target 无效')
    for part in parts:
        if part in ('.', '..'):
            fail('专题状态的 target 不允许 . 或 .. 路径成分')
        if part.startswith('.'):
            fail('专题状态的 target 不允许隐藏路径')
        if part.startswith('07_'):
            fail('专题状态的 target 指向 07_ 私人目录，拒绝读取')
        if ':' in part or '\x00' in part:
            fail('专题状态的 target 包含非法字符')
    if p.suffix.lower() != '.md':
        fail('专题状态的 target 必须以 .md 结尾')
    root = site_root.resolve()
    cur = root
    for part in parts[:-1]:
        cur = cur / part
        if cur.exists() and is_link(cur):
            fail('专题状态的 target 经过符号链接，拒绝读取')
    final = cur / parts[-1]
    if final.exists() and is_link(final):
        fail('专题状态的 target 是符号链接，拒绝读取')
    try:
        resolved = final.resolve()
    except OSError as e:
        fail('专题状态的 target 无法解析: ' + str(e))
    if not resolved.is_relative_to(root):
        fail('专题状态的 target 解析后逃出 site 目录（符号链接逃逸）')
    if not resolved.is_file():
        fail('专题正文缺失，请重新发布: ' + target)
    return Path(*parts).as_posix(), resolved


def split_sections(text):
    """Fence-aware heading sections: {heading, level, line, text}."""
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


def run(argv):
    try:
        return _run(argv)
    except ContextError as e:
        print(json.dumps({'status': 'error', 'error': str(e)}, ensure_ascii=False), file=sys.stderr)
        return 1
    except (OSError, ValueError) as e:
        print(json.dumps({'status': 'error', 'error': str(e)}, ensure_ascii=False), file=sys.stderr)
        return 1


def _run(argv):
    parser = argparse.ArgumentParser(description='读取已发布专题的短状态与相关正文段落')
    parser.add_argument('--site', required=True, help='site 目录')
    parser.add_argument('--topic', required=True, help='topic_id')
    parser.add_argument('--keywords', nargs='*', default=[], help='所有关键词都须命中的段落')
    parser.add_argument('--hash', action='append', default=[], help='按段落原文 SHA-256 过滤，可重复')
    parser.add_argument('--max-chars', type=int, default=6000, help='输出 JSON 长度上限（默认 6000）')
    args = parser.parse_args(argv)
    site = Path(args.site)
    if not site.is_dir():
        fail('site 目录不存在: ' + args.site)
    site = site.resolve()
    topic_id = clean_topic_id(args.topic)
    if args.max_chars < 120:
        fail('--max-chars 至少为 120')
    keywords = [k.strip().casefold() for k in args.keywords if k.strip()]
    hashes = set()
    for h in args.hash:
        if not re.fullmatch(r'[0-9a-fA-F]{64}', h):
            fail('--hash 必须是 64 位十六进制 SHA-256')
        hashes.add(h.lower())

    state_path = site / '.publish' / 'state' / (topic_id + '.json')
    try:
        state_resolved = state_path.resolve()
    except OSError as e:
        fail('专题状态文件无法解析: ' + str(e))
    if not state_resolved.is_relative_to(site):
        fail('专题状态文件解析后逃出 site 目录（符号链接逃逸）')
    if is_link(state_path):
        fail('专题状态文件是符号链接，拒绝读取')
    if not state_path.is_file():
        fail('未知专题：%s（未找到 .publish/state/%s.json，请先运行 tools/publish.py 发布）' % (topic_id, topic_id))
    try:
        state_doc = json.loads(state_path.read_text(encoding='utf-8'))
    except ValueError:
        fail('专题状态文件损坏: ' + str(state_path))
    if not isinstance(state_doc, dict) or state_doc.get('schema_version') != SCHEMA or \
            not isinstance(state_doc.get('state'), dict):
        fail('专题状态文件格式不支持')
    target, md_path = validate_state_target(site, state_doc.get('target'))
    try:
        body_bytes = md_path.read_bytes()
        text = body_bytes.decode('utf-8-sig')
    except OSError as e:
        fail('专题正文无法读取: ' + str(e))
    except UnicodeDecodeError:
        fail('专题正文不是有效的 UTF-8: ' + target)
    body_sha = hashlib.sha256(body_bytes).hexdigest()
    recorded_sha = state_doc.get('body_sha256', '')

    state = {f: str(state_doc['state'].get(f, '')) for f in STATE_FIELDS}
    sections = []
    for sec in split_sections(text):
        sec['text'] = sec['text'].rstrip('\n')
        sections.append(sec)

    def matches(sec):
        hay = (sec['heading'] + '\n' + sec['text']).casefold()
        if not all(t in hay for t in keywords):
            return False
        if hashes and sha256_hex(sec['text']) not in hashes:
            return False
        return True

    chosen = []
    for sec in sections:
        if matches(sec):
            chosen.append({'heading': sec['heading'], 'location': '%s:%d' % (target, sec['line']),
                           'text': sec['text'], 'hash': sha256_hex(sec['text']), 'truncated': False})
    matched = len(chosen)
    notes = []
    if recorded_sha and recorded_sha != body_sha:
        notes.append('site 中的正文与上次发布记录不一致（当前 %s，记录 %s），请重新发布以更新状态。'
                     % (body_sha, recorded_sha))
    out = {'tool': 'research-workbench-context', 'schema_version': SCHEMA,
           'topic_id': topic_id, 'title': state_doc.get('title', ''),
           'target': target, 'state': state,
           'body_sha256': body_sha, 'recorded_body_sha256': recorded_sha,
           'body_matches': (not recorded_sha) or recorded_sha == body_sha,
           'keywords': args.keywords, 'hash_filter': sorted(hashes),
           'max_chars': args.max_chars, 'matched': matched,
           'sources': state_doc.get('sources', []), 'notes': notes,
           'sections': chosen, 'included': 0}

    def dump():
        out['included'] = len(out['sections'])
        return json.dumps(out, ensure_ascii=False, separators=(',', ':'))

    text_out = dump()
    # Hard guarantee: the printed output (JSON + trailing newline) stays
    # within max_chars. Sections are trimmed first, then state fields, and
    # only as a last resort the state is emptied (with a note).
    while len(text_out) > args.max_chars - 1:
        if out['sections']:
            last = out['sections'][-1]
            if len(last['text']) > 20:
                last['text'] = last['text'][:len(last['text']) // 2].rstrip() + '…'
                last['truncated'] = True
                last['hash'] = ''
            else:
                out['sections'].pop()
        elif any(len(v) > 10 for v in state.values()):
            longest = max(STATE_FIELDS, key=lambda f: len(state[f]))
            state[longest] = state[longest][:len(state[longest]) // 2].rstrip() + '…'
        else:
            # Below the section/state budget: return a minimal form and note it.
            for f in STATE_FIELDS:
                state[f] = ''
            out['sources'] = []
            out['keywords'] = []
            out['hash_filter'] = []
            out['notes'] = ['max_chars 过小，已省略短状态和可选字段以遵守字符上限']
            text_out = dump()
            if len(text_out) <= args.max_chars - 1:
                break
            # The fixed metadata floor (long title/target/SHA fields) does not
            # fit. Never print an over-budget document: fail explicitly.
            fail('--max-chars 过小，无法容纳最小输出（至少需要 %d 字符，正文未输出）'
                 % (len(text_out) + 1))
        text_out = dump()
    if len(text_out) + 1 > args.max_chars:
        fail('--max-chars 过小，无法容纳最小输出（至少需要 %d 字符，正文未输出）'
             % (len(text_out) + 1))
    print(text_out)
    return 0


def main():
    sys.exit(run(sys.argv[1:]))


if __name__ == '__main__':
    main()
