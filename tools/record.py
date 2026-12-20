"""Publish a Codex-written update and connect it to the existing workbench.

No model calls: the author reviews meaning and style before invoking this command.
This composes existing tools; it does not promise a cross-command transaction.
"""
import argparse
import contextlib
import hashlib
import io
import json
from pathlib import Path
from urllib.parse import quote

import publish
import connect_existing

REQUIRED = ('00_阅读入口/index.html', '00_阅读入口/近期文档.md',
            '00_阅读入口/近期文档.html', '06_方法与工具/工作台程序/static/index.html',
            '06_方法与工具/工作台程序/static/snapshot.js')
BENIGN_SKIPS = {'已有 /site/topics.html 链接，未重复添加', '主题列表已是最新',
                'catalog 快照已是最新'}


def invoke(fn, args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = fn(args)
    if code:
        raise RuntimeError(err.getvalue().strip() or out.getvalue().strip())
    return json.loads(out.getvalue())


def digest(data):
    return hashlib.sha256(data).hexdigest()


def run(argv=None):
    parser = argparse.ArgumentParser(description='Codex正文发布、入口同步及机器检查；不调用AI')
    parser.add_argument('--site', required=True)
    parser.add_argument('--input', required=True)
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--process', action='store_true', help='只保存所属主题的过程记录，不更新主题正文或状态')
    parser.add_argument('--document', action='store_true', help='发布独立文档，不登记为研究主题')
    args = parser.parse_args(argv)
    report = {'status': 'pending', 'published': False, 'connected': False,
              'scope': 'document-publication-only', 'library_registration': 'not-checked',
              'semantic_review': '由写作者在调用前完成，程序不判定文章是否通俗或结论成立'}
    try:
        if args.process and args.document:raise ValueError('不能同时使用过程与独立文档模式')
        root = Path(args.site).resolve()
        if not root.is_dir():
            raise ValueError('科研根目录不存在')
        import space
        if __name__ == '__main__':
            space.require_configured_site(root)
        modern = (root / space.MARKER).is_file()
        required = space.REQUIRED if modern else REQUIRED
        for rel in required:
            p = publish.site_path(root, root / rel, '现有工作台文件')
            if not p.is_file():
                raise ValueError('缺少现有工作台文件：' + rel)
        manifest = publish.load_manifest(args.input)
        original_input = Path(args.input).read_bytes()
        original_body = publish.read_body(manifest)
        if args.process or args.document:
            from process_record import save_process
            report['preflight'] = save_process(root, manifest, dry_run=True, document=args.document)
        else:
            report['preflight'] = invoke(publish.run, ['--site', str(root), '--input', args.input, '--dry-run'])
        if args.dry_run:
            report['status'] = 'checked-not-published'
            report['limits'] = '仅预检正文；没有写入、同步目录或执行语义审阅'
            print(json.dumps(report, ensure_ascii=False))
            return 0
        # Keep superseded text available after successful updates as well as failures.
        # Publisher's transaction backups are temporary, not permanent history.
        history = []
        old_target = root / manifest['target']
        for old in (old_target, old_target.with_suffix('.html')):
            old = publish.site_path(root, old, '旧正文')
            if old.is_file():
                data = old.read_bytes()
                dest = publish.site_path(root, root / '.publish/history' / manifest['topic_id'] /
                                         (digest(data) + old.suffix), '正文历史')
                if dest.exists() and dest.read_bytes() != data:
                    raise RuntimeError('历史文件校验失败，未覆盖：' + str(dest))
                if not dest.exists():
                    publish.atomic_write(dest, data)
                history.append(dest.relative_to(root).as_posix())
        report['history'] = history
        if args.process or args.document:
            report['publication'] = save_process(root, manifest, document=args.document)
        else:
            report['publication'] = invoke(publish.run, ['--site', str(root), '--input', args.input])
        report['published'] = True
        report['connection'] = space.sync(root) if modern else invoke(connect_existing.run, ['--site', str(root)])
        issues = [s for s in report['connection']['skipped'] if s['reason'] not in BENIGN_SKIPS]
        if issues or report['connection']['warnings']:
            raise RuntimeError('正文已发布，但入口同步需要处理：' + json.dumps(
                {'skipped': issues, 'warnings': report['connection']['warnings']}, ensure_ascii=False))
        report['connected'] = True
        if Path(args.input).read_bytes() != original_input or publish.read_body(manifest) != original_body:
            raise RuntimeError('执行期间输入发生变化，请核对版本')
        target = publish.site_path(root, root / manifest['target'], '正文')
        html = target.with_suffix('.html').read_text(encoding='utf-8')
        state_folder = '.publish/documents' if args.document else '.publish/process' if args.process else '.publish/state'
        state = json.loads((root / state_folder / (manifest['topic_id'] + '.json')).read_text(encoding='utf-8'))
        index_name = 'documents.json' if args.document else 'process.json' if args.process else 'topics.json'
        entries = space.read(root / index_name)['topics']
        rel = target.relative_to(root).as_posix()
        matches = [x for x in entries if x['target'] == rel]
        html_sha = digest(target.with_suffix('.html').read_bytes())
        if (target.read_bytes() != original_body or len(matches) != 1 or
                any(x.get('body_sha256') != digest(original_body) or x.get('html_sha256') != html_sha or
                    x.get('topic_id') != manifest['topic_id'] or x.get('target') != rel
                    for x in (matches[0], state))):
            raise RuntimeError('发布正文、阅读页或登记版本不一致')
        if digest(original_body) not in html or '/app/global_notes.js' not in html:
            raise RuntimeError('阅读页缺少正文版本或批注组件')
        recent = (root / '00_阅读入口/近期文档.html').read_text(encoding='utf-8')
        url_path = '/site/' + quote(target.with_suffix('.html').relative_to(root).as_posix())
        if url_path not in recent:
            raise RuntimeError('近期文档没有对应正文入口')
        snapshot = (root / required[-1]).read_text(encoding='utf-8')
        data = connect_existing._parse_snapshot(snapshot)
        docs = [row for row in (data or {}).get('docs', {}).values() if row.get('path') == rel]
        # Catalog.render reads UTF-8 with BOM removal and universal newlines.
        text = original_body.decode('utf-8-sig').replace('\r\n', '\n').replace('\r', '\n')
        if (len(docs) != 1 or docs[0].get('text') != text or
                docs[0].get('source_hash') != digest(text.encode('utf-8'))):
            raise RuntimeError('离线目录缺少对应正文或正文版本过期，请核对原文后重新同步')
        report['indexed_source'] = {'path': rel, 'sha256': docs[0]['source_hash']}
        endpoint = root / '07_个人记录/.runtime/endpoint.json'
        port = space.read(endpoint)['port'] if endpoint.exists() else space.config()['port']
        report.update(status='complete', url=f'http://127.0.0.1:{port}' + url_path,
                      body_sha256=digest(original_body),
                      checks=['正文预检与版本保护', '原稿回读', '主题状态版本', '批注脚本', '近期入口', '离线目录'],
                      limits='未做HTTP或浏览器交互检查；模板变更或异常仍需定向复验。跨命令失败不回滚已成功发布的正文。')
        print(json.dumps(report, ensure_ascii=False))
        return 0
    except (OSError, ValueError, RuntimeError, publish.PublishError, publish.ConflictError) as e:
        report.update(status='incomplete' if report['published'] else 'blocked-before-publish', error=str(e))
        print(json.dumps(report, ensure_ascii=False))
        return 1


if __name__ == '__main__':
    raise SystemExit(run())
