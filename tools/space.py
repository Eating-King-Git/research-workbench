"""Portable spaces and complete backups. No access to the author's live library."""
from pathlib import Path, PurePosixPath
import hashlib, html, json, os, shutil, sys, tempfile, urllib.request, zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'program'))
MARKER = 'workbench-space.json'
REQUIRED = ('00_阅读入口/index.html', '00_阅读入口/近期文档.md',
            '00_阅读入口/近期文档.html', '00_阅读入口/snapshot.js')


def read(path):
    return json.loads(Path(path).read_text(encoding='utf-8-sig'))


def hash_stream(stream):
    digest=hashlib.sha256()
    for block in iter(lambda:stream.read(1024*1024),b''):digest.update(block)
    return digest.hexdigest()


def hash_file(path):
    with Path(path).open('rb') as stream:return hash_stream(stream)


def put(path, value):
    from publish import atomic_write
    data = value if isinstance(value, bytes) else value.encode('utf-8') if isinstance(value, str) else (json.dumps(value, ensure_ascii=False, indent=2) + '\n').encode('utf-8')
    atomic_write(Path(path), data)


def config():
    p = ROOT / 'workbench.json'
    data = read(p) if p.exists() else {'schema_version': 1, 'site': 'site', 'port': 8767, 'mode': 'demo'}
    if data.get('schema_version') != 1 or data.get('mode') not in ('demo', 'blank'):
        raise ValueError('工作台配置格式不支持')
    if type(data.get('port')) is not int or not 1024 <= data['port'] <= 65535:
        raise ValueError('端口须为 1024–65535')
    return data


def site_path(cfg=None):
    cfg = cfg or config()
    return (ROOT / cfg['site']).resolve()


def page(title, body):
    return '<!doctype html><!-- research-workbench-publish v1 --><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + html.escape(title) + '</title><link rel="stylesheet" href="/app/style.css"><script src="/app/global_notes.js" defer></script><main class="pub-page"><nav><a href="/app/">科研工作台</a> · <a href="/app/#/topics">研究主题</a> · <a href="/site/recent.html">近期文档</a> · <a href="/app/#/help">使用说明</a></nav>' + body + '</main></html>'


def write_snapshot(path, snapshot):
    put(path, 'window.WORKBENCH_SNAPSHOT=' + json.dumps(snapshot, ensure_ascii=False) + ';\n')


def require_configured_site(root):
    # A remembered --site from another conversation must not change this installation's target.
    if (ROOT / 'workbench.json').is_file() and Path(root).resolve() != site_path():
        raise ValueError('目标与本安装配置的资料库不同，请核对 workbench.json 后再发布')


def file_stamp(path):
    try:
        st = path.stat()
        return st.st_mtime_ns, st.st_size
    except FileNotFoundError:
        return None


def watch_index(catalog, stop, interval=3):
    """Repair generated files only in the running installation's configured space."""
    import desk, logging, publish
    root = catalog.root
    pending = checked = None
    warned = False
    while not stop.wait(interval):
        try:
            if root != site_path() or not (root / MARKER).is_file():
                continue
            view = catalog.view()
            paths = [publish.site_path(root, root / rel, 'Generated index')
                     for rel in (*REQUIRED, 'recent.html')]
            paths.append(desk.state_path(root))
            stamp = (view.generation, tuple(file_stamp(path) for path in paths))
            # Require two matching observations. A busy writer or broken source is retried.
            if stamp != checked and stamp == pending:
                sync(root, automatic=True)
                checked = stamp
                warned = False
            pending = stamp
        except (OSError, ValueError, KeyError, TypeError, AttributeError, publish.PublishError):
            pending = None
            if not warned:
                logging.warning('索引恢复已暂停，请核对资料来源或等待发布完成。将自动重试。')
                warned = True


def sync(root, *, automatic=False):
    """Rebuild owned navigation from all three indexes; never change topic bodies."""
    import publish
    from catalog import Catalog
    class EmptyStore:
        def all(self): return []
    root = Path(root).resolve()
    if read(root / MARKER).get('schema_version') != 1:
        raise ValueError('不支持的资料库版本')
    with publish.lock_site(root):
        if automatic:
            if not (root / '05_文献阅读/文献元数据.json').is_file():
                raise ValueError('文献登记缺失，保留现有目录')
            if root != site_path() or (root / publish.META / 'journal.json').exists():
                raise ValueError('资料库已切换或有未完成的发布')
        else:
            publish.recover_if_needed(root, root / publish.META)
        groups = [(label, read(publish.site_path(root, root / filename, '登记索引'))['topics']) for label, filename in
                  [('研究主题', 'topics.json'), ('过程记录', 'process.json'), ('独立文档', 'documents.json')]]
        for _, items in groups:
            for item in items:
                rel, _ = publish.validate_target(root, item['target'])
                if automatic and not (root / rel).is_file():
                    raise ValueError('登记的原件缺失，保留现有目录')
        blocks, md = [], ['# 近期文档\n']
        for label, items in groups:
            blocks.append('<h2>' + label + '</h2><ul>')
            md.append('\n## ' + label + '\n')
            for item in sorted(items, key=lambda x: x.get('updated_at', ''), reverse=True):
                blocks.append('<li>' + publish.link_cell(item) + '</li>')
                from urllib.parse import quote
                url = '/site/' + quote(Path(item['target']).with_suffix('.html').as_posix())
                md.append('- [' + item['title'].replace('[', '').replace(']', '') + '](' + url + ')')
            blocks.append('</ul>')
        recent = page('近期文档', '<h1>近期文档</h1>' + ''.join(blocks))
        # Navigation files are owned by the application. User prose belongs in documents.
        outputs = [(root / REQUIRED[0], page('科研首页', '<h1>我的科研空间</h1><p>从工作台进入研究主题、项目与文献；有价值的讨论留下过程，关键认识再更新主题。</p>' + ''.join(blocks))),
                   (root / REQUIRED[1], '\n'.join(md)), (root / REQUIRED[2], recent),
                   (root / 'recent.html', recent)]
        for dest, data in outputs:
            publish.site_path(root, dest, '生成入口')
            if not automatic or not dest.is_file() or dest.read_bytes() != data.encode('utf-8'):
                put(dest, data)
        catalog = Catalog(root, EmptyStore())
        snap = catalog.snapshot()
        indexed = {row['path'] for row in snap['docs'].values()}
        missing = {Path(item['target']).as_posix() for _, items in groups for item in items} - indexed
        if missing:
            raise ValueError('登记的正文未进入目录，请核对原件：' + ', '.join(sorted(missing)[:5]))
        import desk
        snap['directions'] = desk.categories(desk.read(root)['profile'], catalog)
        path = publish.site_path(root, root / REQUIRED[-1], '离线目录')
        if automatic and path.is_file():
            try:
                content = path.read_text(encoding='utf-8')
                prefix = 'window.WORKBENCH_SNAPSHOT='
                if content.startswith(prefix) and content.endswith(';\n'):
                    old = json.loads(content[len(prefix):-2])
                    if isinstance(old, dict) and old.get('indexed_at') and old == dict(snap, indexed_at=old['indexed_at']):
                        return {'status': 'complete', 'changed': []}
            except (ValueError, RecursionError):
                pass  # Invalid generated JavaScript is replaced, never executed.
        write_snapshot(path, snap)
    return {'status': 'complete', 'skipped': [], 'warnings': [], 'changed': [x[0].relative_to(root).as_posix() for x in outputs]}


def initialize(root, mode='blank'):
    root = Path(root).absolute()
    if root.is_symlink() or getattr(root, 'is_junction', lambda: False)(): raise ValueError('资料库不能是目录联接')
    if (root / MARKER).exists():
        if read(root / MARKER).get('schema_version') != 1: raise ValueError('不支持的资料库版本')
        return {'status':'existing-preserved','site':str(root)}
    if root.exists() and any(root.iterdir()): raise ValueError('已有目录不是新版资料库，拒绝合并或覆盖')
    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='init-',dir=root.parent) as tmp:
        staging=Path(tmp)/'space'
        result=_initialize(staging,mode)
        if root.exists(): root.rmdir()  # only the verified empty destination
        staging.rename(root)
    result['site']=str(root)
    return result


def _initialize(root, mode='blank'):
    """Only create a new space. Existing spaces are never merged with examples."""
    import publish
    root = Path(root).absolute()
    if root.exists():
        if root.is_symlink() or getattr(root, 'is_junction', lambda: False)():
            raise ValueError('资料库不能是目录联接')
        if (root / MARKER).exists():
            if read(root / MARKER).get('schema_version') != 1: raise ValueError('不支持的资料库版本')
            return {'status': 'existing-preserved', 'site': str(root)}
        if any(root.iterdir()): raise ValueError('已有目录不是新版资料库，拒绝合并或覆盖；请选择新的空目录')
    root.mkdir(parents=True, exist_ok=True)
    if mode == 'demo':
        shutil.copytree(ROOT / 'examples/site', root, dirs_exist_ok=True)
    elif mode != 'blank': raise ValueError('请选择 demo 或 blank')
    for folder in ['00_阅读入口','01_工作接续','02_个人科研梳理','03_证据归档','04_材料索引','05_文献阅读/阅读卡','06_方法与工具','07_个人记录']:
        (root / folder).mkdir(parents=True, exist_ok=True)
    defaults = {'01_工作接续/当前状态.json': {'stage': '欢迎建立自己的科研空间', 'next_step': '建立一个主题或项目，再加入资料。', 'updated': ''},
                '01_工作接续/实验索引.json': [], '05_文献阅读/文献元数据.json': [],
                '01_工作接续/研究关联.json': {'documents': [], 'papers': [], 'experiments': [], 'focus_topic_ids': []}}
    for name in ['topics.json', 'process.json', 'documents.json']:
        defaults[name] = {'schema_version': 1, 'topics': []}
    for rel, data in defaults.items():
        if not (root / rel).exists(): put(root / rel, data)
    for rel, value in [('topics.html', publish.topics_page([])), ('index.html', publish.index_page([]))]: put(root / rel, value)
    put(root / MARKER, {'schema_version': 1, 'mode': mode, 'created_with': (ROOT / 'VERSION.txt').read_text().strip()})
    sync(root)
    if mode == 'demo':
        with tempfile.TemporaryDirectory() as tmp:
            body = Path(tmp) / 'body.md'
            body.write_text('# 怎样比较两种方法\n\n这是虚构教学主题，不是真实研究结果。\n\n当前问题：怎样避免把输入差异当成方法收益？\n\n先保持输入和评价标准一致，再记录结果。尚未开展实验。\n', encoding='utf-8')
            manifest = {'topic_id':'fair-comparison','title':'方法比较','body':body.name,
                        'target':'02_个人科研梳理/公平比较.md','sources':['虚构教学案例'], 'expected_sha256':None,
                        'state':{'question':'怎样公平比较两种方法？','conclusions':'需要保持输入和评价标准一致。','unknowns':'没有实验结果。','next_step':'阅读示例卡并写下一个问题。','evidence':'虚构教学资料','authorization':'仅演示记录，不启动实验。'}}
            put(Path(tmp) / 'manifest.json', manifest)
            import record, contextlib, io
            captured = io.StringIO()
            with contextlib.redirect_stdout(captured):
                code = record.run(['--site',str(root),'--input',str(Path(tmp)/'manifest.json')])
            if code: raise ValueError('演示主题初始化失败：' + captured.getvalue())
        put(root / '01_工作接续/研究关联.json', {'documents':[{'path':'05_文献阅读/阅读卡/示例阅读卡.md','topic_ids':['fair-comparison']}], 'papers':[], 'experiments':[], 'focus_topic_ids':['fair-comparison']})
        sync(root)
        import desk
        desk.update(root, {'revision': 0, 'card': {
            'id':'Q1', 'kind':'question', 'title':'怎样公平比较两种方法？ / A fair comparison',
            'topic':'fair-comparison', 'observation':'比较两种方法时，应使用相同的输入和评价标准。',
            'hypothesis':'统一输入后，观察到的差异可能缩小。', 'limits':'教学示例，尚无实测结果。',
            'next':'先列出两种方法的输入和指标。', 'status':'checked',
            'source':'05_文献阅读/阅读卡/示例阅读卡.md', 'locator':'公平比较 · §2'}})
        import demo
        demo.populate(root)
    return {'status': 'initialized', 'mode': mode, 'site': str(root)}


def require_stopped(root):
    marker = root / '07_个人记录/.runtime/endpoint.json'
    ports = {config()['port']}
    if marker.exists(): ports.add(read(marker)['port'])
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for port in ports:
        try:
            with opener.open(f'http://127.0.0.1:{port}/api/health', timeout=2) as response: health = json.load(response)
        except (OSError, ValueError): continue
        if Path(health.get('site_root','')).resolve() == root.resolve():
            raise ValueError('请先停止此资料库的工作台，再备份或迁移')


def inventory(root):
    result = {}
    for p in root.rglob('*'):
        rel = p.relative_to(root).as_posix()
        if '.runtime' in p.relative_to(root).parts or rel == '.publish/lock': continue
        if p.is_symlink() or getattr(p, 'is_junction', lambda: False)(): raise ValueError('备份不跟随符号链接：' + rel)
        if p.is_file(): result[rel] = hash_file(p)
    return result


def backup(root, output):
    import publish
    root, output = Path(root).resolve(), Path(output).resolve()
    if output.is_relative_to(root) or output.exists(): raise ValueError('备份必须写入资料库外的新文件')
    require_stopped(root)
    with publish.lock_site(root):
        before = inventory(root)
        before.pop('.publish/lock', None)
        output.parent.mkdir(parents=True, exist_ok=True)
        try:
            with zipfile.ZipFile(output, 'x', zipfile.ZIP_DEFLATED) as z:
                for rel in before: z.write(root / rel, 'site/' + rel)
                after = inventory(root); after.pop('.publish/lock', None)
                if before != after: raise ValueError('备份期间资料有变化，请停止编辑后重试')
                z.writestr('backup.json', json.dumps({'format':'research-workbench-space','schema_version':1,'files':before}))
        except Exception:
            if output.exists(): output.unlink()
            raise
    return {'status':'complete','files':len(before),'archive':str(output),'sha256':hash_file(output)}


def restore(archive, target):
    target = Path(target).absolute()
    if target.exists(): raise ValueError('恢复目标必须是不存在的新目录，不覆盖旧资料')
    with zipfile.ZipFile(archive) as z:
        names = z.namelist()
        if len(names) != len(set(names)) or len(names)>100000 or sum(x.file_size for x in z.infolist())>4*1024**3:
            raise ValueError('备份重复、过大或文件过多')
        meta = json.loads(z.read('backup.json'))
        if meta.get('format') != 'research-workbench-space' or meta.get('schema_version') != 1: raise ValueError('不是完整资料库备份')
        files = meta['files']
        if len({x.casefold() for x in files}) != len(files):raise ValueError('备份包含大小写冲突路径')
        if set(names) != {'backup.json'} | {'site/' + x for x in files}: raise ValueError('备份清单不一致')
        for rel, sha in files.items():
            parts = PurePosixPath(rel)
            reserved={'CON','PRN','AUX','NUL'}|{f'{x}{i}' for x in ['COM','LPT'] for i in range(1,10)}
            if parts.is_absolute() or '..' in parts.parts or ':' in rel or '\\' in rel or not rel or str(parts)!=rel or any(p.endswith(('.', ' ')) or p.split('.')[0].upper() in reserved for p in parts.parts) or '.runtime' in parts.parts or rel=='.publish/lock':
                raise ValueError('非法备份路径')
            with z.open('site/'+rel) as stream:
                if hash_stream(stream)!=sha: raise ValueError('备份校验失败：'+rel)
        if MARKER not in files: raise ValueError('缺少资料库版本信息')
        target.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='restore-', dir=target.parent) as tmp:
            staging = Path(tmp) / 'site'; staging.mkdir()
            for rel in files:
                p = staging / rel; p.parent.mkdir(parents=True, exist_ok=True)
                with z.open('site/'+rel) as src,p.open('xb') as dst:shutil.copyfileobj(src,dst)
            if inventory(staging) != files: raise ValueError('恢复回读校验失败')
            staging.rename(target)
    return {'status':'complete','site':str(target),'files':len(files)}
