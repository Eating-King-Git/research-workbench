"""Read-only, task-scoped paper archive checks. Never registers or merges papers.

Prints a receipt to stdout; exit 1 means incomplete. A structural pass still
requires the author's identity/version, evidence and writing review.
"""
import argparse
import hashlib
import json
import re
import unicodedata
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import quote, unquote, urljoin, urlsplit
from urllib.request import HTTPRedirectHandler, build_opener

META = '05_文献阅读/文献元数据.json'
SNAPSHOT = '06_方法与工具/工作台程序/static/snapshot.js'
PERSONAL = {'reading', 'settings', 'annotation', 'excerpt', 'discussion', 'task'}


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(',', ':')).encode()).hexdigest()


def title_key(value):
    return ''.join(c for c in unicodedata.normalize('NFKC', value).casefold() if c.isalnum())


def identity(row):
    values = [row.get(k, '') for k in ('url', 'venue_url', 'doi', 'arxiv', 'arxiv_id')]
    values += row.get('source_urls', [])
    joined = ' '.join(str(v) for v in values)
    dois = {m.rstrip('.,;').casefold() for m in re.findall(r'10\.\d{4,9}/[^\s?#<>]+', unquote(joined), re.I)}
    arxiv = set(re.findall(r'(?:arxiv\.org/(?:abs|pdf|html)/|arxiv:)(\d{4}\.\d{4,5}|[a-z-]+/\d{7})', joined, re.I))
    for key in ('arxiv', 'arxiv_id'):
        raw = row.get(key, '')
        if re.fullmatch(r'(?:\d{4}\.\d{4,5}|[a-z-]+/\d{7})(?:v\d+)?', raw, re.I):
            arxiv.add(re.sub(r'v\d+$', '', raw))
    urls = {urljoin(v, urlsplit(v).path).rstrip('/') for v in values
            if isinstance(v, str) and v.startswith(('https://', 'http://'))}
    return {'doi': dois, 'arxiv': {s.casefold() for s in arxiv}, 'url': urls,
            'title': {title_key(row.get('title', ''))} - {''}}


def matches(expected, actual):
    a, b = identity(expected), identity(actual)
    return any(a[k] & b[k] for k in a)


def baseline(boot):
    return {'schema_version': 1,
            'papers': {p['id']: {'card_path': p.get('card_path', ''), 'identity': {
                k: p.get(k, '') for k in ('title', 'url', 'version')}} for p in boot['papers']},
            'personal': {r['kind'] + '/' + r['id']: digest(r) for r in boot['records'] if r['kind'] in PERSONAL}}


class Links(HTMLParser):
    def __init__(self, text):
        super().__init__(); self.hrefs = []; self.ids = set(); self.feed(text)
    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if attrs.get('id'): self.ids.add(attrs['id'])
        if tag == 'a' and attrs.get('href'): self.hrefs.append(attrs['href'])


def local_path(root, rel):
    path = (root / rel).resolve()
    if not path.is_relative_to(root.resolve()) or any(x.startswith(('.', '07_')) for x in path.relative_to(root.resolve()).parts):
        raise ValueError('要求公开科研目录内路径：' + rel)
    return path


def reference(value, origin, parent=''):
    url = urlsplit(urljoin(origin + '/site/' + quote(parent), value))
    if (url.scheme, url.netloc) != (urlsplit(origin).scheme, urlsplit(origin).netloc):
        return None
    if not url.path.startswith('/site/'): return None
    return unquote(url.path[6:]), unquote(url.fragment)


def check(root, manifest, before, get, origin='http://127.0.0.1:8765'):
    """get(path) returns bytes and is restricted to GET by the CLI transport."""
    root = Path(root).resolve()
    boot = json.loads(get('/api/bootstrap'))
    rows = manifest.get('papers')
    if not isinstance(rows, list) or not rows: raise ValueError('缺少本次论文清单 papers')
    raw = json.loads(local_path(root, META).read_text(encoding='utf-8-sig'))
    # Portable spaces keep generated navigation in the data directory; the
    # legacy system embeds its program and snapshot under 06_方法与工具.
    snapshot = SNAPSHOT
    if (root / 'workbench-space.json').is_file():
        import space
        if space.read(root / space.MARKER).get('schema_version') != 1:
            raise ValueError('不支持的资料库版本')
        snapshot = space.REQUIRED[-1]
    snaptext = local_path(root, snapshot).read_text(encoding='utf-8-sig')
    snap = json.loads(snaptext.split('=', 1)[1].strip().removesuffix(';'))
    actual = []
    for p in boot['papers']:
        meta = next((m for m in raw if m.get('work_id') == p['id'] or m.get('card_path') == p.get('card_path') and p.get('card_path')), {})
        actual.append({**meta, **p})
    errors, checked, external, used = [], [], [], set()
    if before is None: errors.append('缺少任务前基线，不能确认原有个人记录/编号保持不变')
    else:
        after = baseline(boot)
        for key, old in before['personal'].items():
            if after['personal'].get(key) != old: errors.append('原有个人记录变化，需核对并发修改：' + key)
        for key in after['personal'].keys() - before['personal'].keys():
            errors.append('新增个人记录，需核对是否由本人明确确认：' + key)
    if snap['directions'] != boot['directions']: errors.append('在线与离线分类方向不一致')
    recent = get('/site/' + quote('00_阅读入口/近期文档.html')).decode('utf-8')
    recent_links = {reference(x, origin, '00_阅读入口/近期文档.html') for x in Links(recent).hrefs}

    def inspect_target(value, parent=''):
        ref = reference(value, origin, parent)
        if ref is None:
            if urlsplit(value).scheme not in ('http', 'https'): raise ValueError('非法外部来源：' + value)
            external.append(value); return None
        path, fragment = ref
        if not local_path(root, path).is_file(): raise ValueError('本地目标缺失：' + path)
        content = get('/site/' + quote(path))
        if fragment and fragment not in Links(content.decode('utf-8')).ids:
            raise ValueError('页内定位不存在：' + value)
        return content

    for row in rows:
        name = row.get('title', '(缺少正式题名)')
        if row.get('status') not in ('included', 'candidate', 'excluded', 'pending'):
            errors.append(name + '：缺少明确的纳入状态'); continue
        if row['status'] != 'included':
            if not row.get('reason'): errors.append(name + '：候选/排除/待核查需说明原因')
            continue
        try:
            if not row.get('title') or not row.get('source_urls'): raise ValueError('需要正式题名和来源用于身份核对')
            candidates = [p for p in actual if matches(row, p)]
            if len(candidates) != 1: raise ValueError('文献库缺项或疑似重复，匹配编号：' + str([p['id'] for p in candidates]))
            p = candidates[0]; pid = p['id']
            if pid != row['paper_id']: raise ValueError('匹配到已有编号 ' + pid + '，不得另造编号')
            if pid in used: raise ValueError('本次清单重复指向同一论文：' + pid)
            used.add(pid)
            if before:
                prior = [key for key, v in before['papers'].items() if matches(row, v['identity'])]
                if any(key != pid for key in prior): raise ValueError('旧论文编号发生变化或旧库有疑似重复')
                if pid in before['papers'] and p.get('card_path') != before['papers'][pid]['card_path']:
                    raise ValueError('已有阅读卡路径变化，先处理旧批注和链接')
            if not all(str(p.get(k, '')).strip() for k in ('title', 'url', 'version', 'venue')):
                raise ValueError('来源/版本/发表信息为空；未知应明确写待核实')
            # This is the same title/list-keyword text used by filterLibrary().
            hay = ' '.join(str(p.get(k, '')) for k in ('name', 'title', 'problem', 'venue', 'data'))
            if row.get('query', row['title']).casefold() not in hay.casefold(): raise ValueError('文献库关键词不能检索到该条目')
            card = row['card_path']; md = str(Path(card).with_suffix('.md')).replace('\\', '/')
            if str(Path(p.get('card_path', '')).with_suffix('.md')).replace('\\', '/') != md or not p.get('doc_id'):
                raise ValueError('没有可打开的正确阅读卡；仅收录基本信息不够')
            doc = json.loads(get('/api/docs/' + quote(p['doc_id'])))
            if doc['path'] != md or doc.get('paper_id') != pid: raise ValueError('阅读卡与论文编号不对应')
            text = local_path(root, md).read_text(encoding='utf-8-sig')
            if hashlib.sha256(text.encode()).hexdigest() != doc['source_hash']: raise ValueError('在线阅读卡未刷新至本地版本')
            cardhtml = str(Path(md).with_suffix('.html')).replace('\\', '/')
            served = inspect_target(cardhtml)
            if b'/app/global_notes.js' not in served: raise ValueError('阅读页缺少批注组件')
            analysis = row['analysis']
            analysis_ref = reference(analysis['path'], origin)
            if analysis_ref is None: raise ValueError('分析正文须归档本机')
            apath, _ = analysis_ref
            analysis_md = local_path(root, str(Path(apath).with_suffix('.md')))
            if hashlib.sha256(analysis_md.read_bytes()).hexdigest() != analysis['sha256']: raise ValueError('本次分析版本不一致')
            analysis_html = inspect_target(analysis['path']).decode('utf-8')
            cardlinks = {reference(h, origin, cardhtml) for h in Links(doc['html']).hrefs}
            if apath != cardhtml and analysis_ref not in cardlinks: raise ValueError('阅读卡未接入本次分析')
            attached_links = cardlinks | {reference(h, origin, apath) for h in Links(analysis_html).hrefs}
            if not row.get('attachments'): raise ValueError('未列出需核对的原文或附件链接')
            for link in row['attachments']:
                ref = reference(link, origin)
                if ref is not None and ref not in attached_links: raise ValueError('原文/附件没有从阅读卡或分析正文链接：' + link)
                inspect_target(link)
            tids, projects = row.get('topic_ids', []), row.get('project_ids', [])
            if not tids and not projects: raise ValueError('未明确所属主题或项目')
            if not set(tids) <= set(boot['research']['paper_topics'].get(pid, [])): raise ValueError('主题关系缺失')
            for tid in tids:
                topic = next(t for t in boot['research']['topics'] if t['topic_id'] == tid)
                inspect_target(str(Path(topic['target']).with_suffix('.html')).replace('\\', '/'))
            for project in projects:
                data = next(r['data'] for r in boot['records'] if r['kind'] == 'project' and r['id'] == project)
                if md not in data.get('document_paths', []) and not set(data.get('topic_ids', [])) & set(boot['research']['paper_topics'].get(pid, [])):
                    raise ValueError('项目关系缺失：' + project)
            if (cardhtml, '') not in recent_links: raise ValueError('近期文档缺少阅读卡')
            offline = next((x for x in snap['papers'] if x['id'] == pid), {})
            if any(offline.get(k) != p.get(k) for k in ('doc_id', 'card_path', 'directions', 'version', 'title')):
                raise ValueError('离线文献条目未同步')
            if snap['docs'].get(doc['id'], {}).get('source_hash') != doc['source_hash']: raise ValueError('离线阅读卡版本未同步')
            checked.append({'paper_id': pid, 'title': name, 'card_path': md})
        except (ValueError, KeyError, StopIteration, OSError) as exc:
            errors.append(name + '：' + (str(exc) or '关联对象缺失'))
    return {'status': 'incomplete' if errors else 'structural-pass', 'archive_complete': False,
            'checked': checked, 'errors': errors, 'external_links_not_fetched': sorted(set(external)),
            'manual_review': ['核对同作/版本关系与来源真实性（程序只提示疑似匹配）',
                              '核对分析内容、原文阅读深度和有价值的历史内容保留',
                              '核对外部来源可用性或明确记录无法取得的原因；未核实发表信息保持未知'],
            'personal_records_written': False}


def run(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--site', required=True)
    parser.add_argument('--base-url', default='http://127.0.0.1:8765')
    parser.add_argument('--manifest')
    parser.add_argument('--baseline')
    parser.add_argument('--capture-baseline', action='store_true')
    args = parser.parse_args(argv)
    try:
        origin = args.base_url.rstrip('/')
        u = urlsplit(origin)
        if u.scheme != 'http' or u.hostname != '127.0.0.1' or u.path or u.query or u.fragment or u.username:
            raise ValueError('只允许本机 http://127.0.0.1:<port>，不发送到外部服务')
        class LocalRedirect(HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                if (urlsplit(newurl).scheme, urlsplit(newurl).netloc) != (u.scheme, u.netloc):
                    raise ValueError('拒绝本机请求的外部跳转')
                return super().redirect_request(req, fp, code, msg, headers, newurl)
        from urllib.request import ProxyHandler
        opener = build_opener(ProxyHandler({}), LocalRedirect())
        def get(path):
            with opener.open(origin + path, timeout=15) as response:
                return response.read()
        health = json.loads(get('/api/health'))
        if Path(health['site_root']).resolve() != Path(args.site).resolve(): raise ValueError('服务根目录与 --site 不一致')
        if args.capture_baseline:
            out = baseline(json.loads(get('/api/bootstrap')))
        else:
            if not args.manifest: raise ValueError('缺少 --manifest')
            load = lambda p: json.loads(Path(p).read_text(encoding='utf-8-sig'))
            out = check(args.site, load(args.manifest), load(args.baseline) if args.baseline else None, get, origin)
        print(json.dumps(out, ensure_ascii=False, indent=2))
        return int(out.get('status') == 'incomplete')
    except (ValueError, KeyError, OSError) as exc:
        print(json.dumps({'status': 'incomplete', 'error': str(exc), 'archive_complete': False}, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(run())
