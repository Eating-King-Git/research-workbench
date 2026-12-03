from pathlib import Path
from unittest.mock import patch
import contextlib, hashlib, io, json, os, shutil, sys, unittest, uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import publish

TMP_ROOT = ROOT / 'tests_tmp'

BODY = '''# 卡片整理方法比较（虚构示例）

这是通用虚构示例正文，不含任何真实研究内容。参考：<https://example.com/fake>。

## 当前问题

两种整理方法哪种查找更快？目前只有非正式观察。

## 已确认结论

比较时使用相同输入与评价标准是公认做法。

## 未知

实际测量缺失，尚不能下结论。

## 下一步

在本地记录一次小规模对比操作。

## 证据

没有实际测量，不填写结果数字。

## 公平比较

比较两种方法时，应使用相同的输入和评价标准。
'''


class PublisherTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TMP_ROOT / ('publish-' + uuid.uuid4().hex[:8])
        self.tmp.mkdir(parents=True)
        self.base = self.tmp
        self.site = self.base / 'site'
        self.site.mkdir()
        self.src = self.base / 'src'
        self.src.mkdir()
        self.manifest_path = self.write_manifest()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write_manifest(self, body=BODY, **kw):
        (self.src / 'body.md').write_text(body, encoding='utf-8')
        man = {'topic_id': 'demo-topic', 'title': '卡片整理方法比较（虚构示例）',
               'body': 'body.md', 'target': '00_阅读入口/示例专题/示例.md',
               'sources': ['https://example.com/fake'], 'expected_sha256': None}
        man.update(kw)
        path = self.src / 'manifest.json'
        path.write_text(json.dumps(man, ensure_ascii=False), encoding='utf-8')
        return path

    def run_publish(self, manifest=None, site=None, dry=False):
        argv = ['--site', str(site or self.site),
                '--input', str(manifest or self.manifest_path)]
        if dry:
            argv.append('--dry-run')
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = publish.run(argv)
        return code, out.getvalue().strip(), err.getvalue().strip()

    def set_expected(self, rel='00_阅读入口/示例专题/示例.md'):
        man = json.loads(self.manifest_path.read_text(encoding='utf-8'))
        man['expected_sha256'] = hashlib.sha256(
            (self.site / rel).read_bytes()).hexdigest()
        self.manifest_path.write_text(json.dumps(man, ensure_ascii=False), encoding='utf-8')

    def snapshot(self):
        return {str(p.relative_to(self.site)): p.read_bytes()
                for p in self.site.rglob('*')
                if p.is_file() and 'receipts' not in p.relative_to(self.site).parts
                and p.name != 'lock'}

    def test_publish_idempotence_and_indexes(self):
        code, out, err = self.run_publish()
        self.assertEqual((code, err), (0, ''))
        result = json.loads(out)
        self.assertEqual(result['status'], 'published')
        self.assertTrue(result['changed'])
        md = self.site / '00_阅读入口/示例专题/示例.md'
        html_file = self.site / '00_阅读入口/示例专题/示例.html'
        self.assertEqual(md.read_text(encoding='utf-8'), BODY)
        html_text = html_file.read_text(encoding='utf-8')
        for needle in ('/app/global_notes.js', '/app/', '/site/index.html',
                       '/site/topics.html', '/site/recent.html', '公平比较',
                       'research-workbench-publish v1'):
            self.assertIn(needle, html_text)
        topics = json.loads((self.site / 'topics.json').read_text(encoding='utf-8'))
        self.assertEqual(len(topics['topics']), 1)
        entry = topics['topics'][0]
        self.assertEqual(entry['topic_id'], 'demo-topic')
        self.assertEqual(entry['state']['question'], '两种整理方法哪种查找更快？目前只有非正式观察。')
        self.assertEqual(entry['state']['authorization'], '')  # no inferred grants
        self.assertEqual(entry['state']['next_step'], '在本地记录一次小规模对比操作。')
        self.assertTrue((self.site / '.publish/state/demo-topic.json').is_file())
        self.assertTrue((self.site / 'topics.offline.json').is_file())
        self.assertTrue((self.site / 'recent.html').is_file())
        self.assertTrue((self.site / 'index.html').is_file())
        receipts = list((self.site / '.publish/receipts').glob('*.json'))
        self.assertEqual(len(receipts), 1)
        receipt = json.loads(receipts[0].read_text(encoding='utf-8'))
        self.assertIn('https://example.com/fake', receipt['external_links'])
        self.assertTrue(receipt['checks'])
        self.assertTrue(receipt['limitations'])
        self.assertEqual(receipt['input']['body_sha256'], entry['body_sha256'])

        before = self.snapshot()
        self.set_expected()
        code, out, err = self.run_publish()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)['status'], 'unchanged')
        self.assertFalse(json.loads(out)['changed'])
        self.assertEqual(self.snapshot(), before)  # byte-identical, idempotent
        self.assertEqual(len(json.loads((self.site / 'topics.json').read_text(encoding='utf-8'))['topics']), 1)

        # Content change: one recent entry per topic, updated_at moves on.
        (self.src / 'body.md').write_text(BODY + '\n\n## 追加段落\n\n补充内容。\n', encoding='utf-8')
        self.set_expected()
        code, out, _ = self.run_publish()
        self.assertEqual(code, 0)
        result = json.loads(out)
        self.assertEqual(result['status'], 'published')
        topics = json.loads((self.site / 'topics.json').read_text(encoding='utf-8'))
        self.assertEqual(len(topics['topics']), 1)
        self.assertIn('补充内容', (self.site / '00_阅读入口/示例专题/示例.md').read_text(encoding='utf-8'))

    def test_sha_conflict_writes_nothing(self):
        code, _, _ = self.run_publish()
        self.assertEqual(code, 0)
        before = self.snapshot()
        self.write_manifest(expected_sha256='0' * 64)
        code, out, err = self.run_publish()
        self.assertEqual(code, 2)
        self.assertEqual(out, '')
        self.assertIn('conflict', err)
        self.assertIn('expected_sha256', err)
        self.assertEqual(self.snapshot(), before)

        self.write_manifest()  # expected null but target exists
        code, _, err = self.run_publish()
        self.assertEqual(code, 2)
        self.assertIn('null', err)
        self.assertEqual(self.snapshot(), before)

        self.write_manifest(target='00_阅读入口/新专题.md', expected_sha256='1' * 64)
        code, _, err = self.run_publish()
        self.assertEqual(code, 2)
        self.assertIn('null', err)
        self.assertEqual(self.snapshot(), before)

        self.write_manifest(target='00_阅读入口/新专题.md', expected_sha256='zz')
        code, _, err = self.run_publish()
        self.assertEqual(code, 1)
        self.assertIn('expected_sha256', err)
        self.assertEqual(self.snapshot(), before)

    def test_failure_midway_rollback(self):
        code, _, _ = self.run_publish()
        self.assertEqual(code, 0)
        before = self.snapshot()
        self.write_manifest(topic_id='topic-b', target='00_阅读入口/专题B/专题B.md')
        real = os.replace

        def flaky(src, dst):
            if Path(dst).name == 'topics.json' and not flaky.done:
                flaky.done = True
                raise OSError('simulated disk failure')
            return real(src, dst)
        flaky.done = False
        with patch('publish.os.replace', side_effect=flaky):
            code, _, err = self.run_publish()
        self.assertEqual(code, 1)
        self.assertIn('simulated disk failure', err)
        self.assertFalse((self.site / '00_阅读入口/专题B/专题B.md').exists())
        self.assertFalse((self.site / '00_阅读入口/专题B/专题B.html').exists())
        self.assertFalse((self.site / '.publish/state/topic-b.json').exists())
        self.assertEqual(self.snapshot(), before)  # topic A files byte-identical
        self.assertFalse((self.site / '.publish/journal.json').exists())
        self.assertFalse(list(self.site.rglob('*.tmp')))
        self.assertFalse(list((self.site / '.publish/backups').glob('*')) if (self.site / '.publish/backups').exists() else [])
        # A later run succeeds.
        self.write_manifest()
        self.set_expected()
        code, out, _ = self.run_publish()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)['status'], 'unchanged')

    def test_preserve_other_topics_and_unknown_metadata(self):
        code, _, _ = self.run_publish()
        self.assertEqual(code, 0)
        topics_path = self.site / 'topics.json'
        topics = json.loads(topics_path.read_text(encoding='utf-8'))
        topics['owner'] = '虚构拥有者'  # unknown top-level field
        topics['topics'][0]['my_note'] = '保留我'  # unknown entry field
        other = {'topic_id': 'topic-b', 'title': '另一个专题', 'target': '00_阅读入口/b.md',
                 'sources': [], 'updated_at': '2020-01-01T00:00:00+00:00', 'x_custom': 1}
        topics['topics'].append(other)
        topics_path.write_text(json.dumps(topics, ensure_ascii=False), encoding='utf-8')

        (self.src / 'body.md').write_text(BODY + '\n\n## 追加\n\n新内容。\n', encoding='utf-8')
        self.set_expected()
        code, _, _ = self.run_publish()
        self.assertEqual(code, 0)
        merged = json.loads(topics_path.read_text(encoding='utf-8'))
        self.assertEqual(merged['owner'], '虚构拥有者')
        self.assertEqual(len(merged['topics']), 2)
        by_id = {t['topic_id']: t for t in merged['topics']}
        self.assertEqual(by_id['topic-b'], other)  # untouched, including unknown field
        self.assertEqual(by_id['demo-topic']['my_note'], '保留我')  # unknown field preserved
        self.assertNotEqual(by_id['demo-topic']['updated_at'], '2020-01-01T00:00:00+00:00')

    def test_invalid_targets_write_nothing(self):
        self.write_manifest(sources=[])
        bad_targets = [
            'C:/abs/绝对路径.md', '/abs/rooted.md', '../逃逸.md', 'a/../../b.md',
            '.hidden/隐藏.md', 'a/.h.md', '07_个人记录/私密.md', 'a/07_x/b.md',
            'a.txt', 'a', '', 'C:rel.md',
        ]
        for target in bad_targets:
            self.write_manifest(target=target)
            code, out, err = self.run_publish()
            self.assertEqual(code, 1, 'target %r 应被拒绝: %s' % (target, err))
            self.assertEqual(out, '')
        self.assertEqual(list(self.site.rglob('*')), [])

    def test_target_resolve_escape_without_real_symlink(self):
        """Exercise the resolve boundary with a stub; not a real symlink test."""
        outside = self.base / 'outside'
        outside.mkdir()
        (outside / 'escape.md').write_text('outside', encoding='utf-8')
        real_resolve = Path.resolve

        def fake_resolve(path, *args, **kwargs):
            if path.name == '模拟逃逸.md':
                return outside / 'escape.md'
            return real_resolve(path, *args, **kwargs)

        self.write_manifest(target='00_阅读入口/模拟逃逸.md')
        with patch.object(Path, 'resolve', fake_resolve):
            code, out, err = self.run_publish()
        self.assertEqual(code, 1)
        self.assertEqual(out, '')
        self.assertIn('逃出 site', err)
        self.assertFalse((self.site / '00_阅读入口/模拟逃逸.md').exists())

    def test_real_symlink_target_escape(self):
        """Real symlink/junction escape; skipped with an explicit reason if unavailable."""
        outside = self.base / 'outside'
        outside.mkdir()
        (outside / 'escape.md').write_text('outside', encoding='utf-8')
        try:
            os.symlink(outside, self.site / 'link', target_is_directory=True)
        except OSError as e:
            self.skipTest('当前环境无法创建真实符号链接（%s），真实 symlink 逃逸未测' % e)
        self.write_manifest(target='link/escape.md')
        code, _, err = self.run_publish()
        self.assertEqual(code, 1)
        self.assertIn('符号链接', err)
        (outside / 'file.md').write_text('outside', encoding='utf-8')
        os.symlink(outside / 'file.md', self.site / 'link.md')
        self.write_manifest(target='link.md')
        code, _, err = self.run_publish()
        self.assertEqual(code, 1)
        self.assertIn('符号链接', err)
        self.assertFalse((self.site / 'link.md').with_suffix('.html').exists())

    def test_metadata_resolve_escape_without_real_symlink(self):
        """Simulate every managed metadata path resolving outside site."""
        outside = self.base / 'metadata-outside'
        outside.mkdir()
        real_resolve = Path.resolve
        targets = (('.publish', '.publish'),
                   ('state', '.publish/state'),
                   ('backups', '.publish/backups'),
                   ('receipts', '.publish/receipts'),
                   ('lock', '.publish/lock'),
                   ('journal.json', '.publish/journal.json'))
        for name, label in targets:
            def fake_resolve(path, *args, _name=name, **kwargs):
                if path.name == _name:
                    return outside / _name
                return real_resolve(path, *args, **kwargs)
            with self.subTest(label=label), patch.object(Path, 'resolve', fake_resolve):
                code, out, err = self.run_publish()
            self.assertEqual(code, 1)
            self.assertEqual(out, '')
            self.assertIn('逃出 site', err)
        self.assertFalse(any(outside.iterdir()))

    def test_real_symlink_metadata_escape(self):
        """Real .publish symlink escape; skipped if symlink creation is unavailable."""
        outside = self.base / 'metadata-outside'
        outside.mkdir()
        try:
            os.symlink(outside, self.site / '.publish', target_is_directory=True)
        except OSError as e:
            self.skipTest('当前环境无法创建真实符号链接（%s），.publish symlink 逃逸未测' % e)
        code, out, err = self.run_publish()
        self.assertEqual(code, 1)
        self.assertEqual(out, '')
        self.assertIn('符号链接', err)
        self.assertFalse(any(outside.iterdir()))

    def test_recovery_metadata_resolve_escape_without_real_symlink(self):
        """Simulate backup dir/file resolving outside site; not a real symlink test."""
        meta = self.site / '.publish'
        (meta / 'backups/run1').mkdir(parents=True)
        outside = self.base / 'recovery-outside'
        outside.mkdir()
        entry = {'path': 'a.md', 'tmp': '.__pub_run1_0.tmp', 'idx': 0,
                 'done': False, 'had_original': True}
        (meta / 'journal.json').write_bytes(publish.journal_bytes('run1', [entry]))
        real_resolve = Path.resolve

        for target_name in ('run1', '0'):
            def fake_resolve(path, *args, _name=target_name, **kwargs):
                if path.name == _name and '.publish' in path.parts:
                    return outside / _name
                return real_resolve(path, *args, **kwargs)
            with self.subTest(target=target_name), patch.object(Path, 'resolve', fake_resolve):
                with self.assertRaises(publish.PublishError):
                    publish.recover_if_needed(self.site, meta)
                self.assertTrue((meta / 'journal.json').exists())
                self.assertFalse((self.site / 'a.md').exists())
                self.assertFalse(any(outside.iterdir()))

    def test_journal_recovery_rejects_unverified_paths(self):
        meta = self.site / '.publish'
        (meta / 'backups/run1').mkdir(parents=True)
        outside = self.base / 'outside.md'
        outside.write_text('KEEP-OUTSIDE', encoding='utf-8')
        good = {'path': 'a.md', 'tmp': '.__pub_run1_0.tmp', 'idx': 0,
                'done': False, 'had_original': False}
        bad_entries = [
            dict(good, path='../outside.md'),
            dict(good, path='C:/outside.md'),
            dict(good, tmp='../outside.tmp'),
            dict(good, path='a.md', tmp='b/.__pub_run1_0.tmp'),
            dict(good, path='.publish/receipts/x.json', idx=1,
                 tmp='.publish/receipts/.__pub_run1_1.tmp'),
        ]
        for entry in bad_entries:
            (meta / 'journal.json').write_bytes(publish.journal_bytes('run1', [entry]))
            with self.assertRaises(publish.PublishError):
                publish.recover_if_needed(self.site, meta)
            self.assertEqual(outside.read_text(encoding='utf-8'), 'KEEP-OUTSIDE')
            self.assertTrue((meta / 'journal.json').exists())
        # CLI maps the same refusal to a non-zero status and writes no target.
        (meta / 'journal.json').write_bytes(publish.journal_bytes('run1', [bad_entries[0]]))
        code, out, err = self.run_publish()
        self.assertEqual(code, 1)
        self.assertEqual(out, '')
        self.assertIn('journal', err)
        self.assertFalse((self.site / 'a.md').exists())

    def test_bad_attachments_and_links_rejected(self):
        bad_bodies = {
            'missing attachment': '## 图\n\n![示意图](不存在.png)\n',
            'outside attachment': '## 图\n\n![示意图](../图片.png)\n',
            'missing link': '## 链接\n\n[目标](不存在.md)\n',
            'bad anchor': '## 锚点\n\n[跳转](#不存在的小节)\n',
        }
        for name, body in bad_bodies.items():
            self.write_manifest(body=body, target='00_阅读入口/坏用例.md')
            code, out, err = self.run_publish()
            self.assertEqual(code, 1, name)
            self.assertEqual(out, '')
            self.assertFalse((self.site / '00_阅读入口/坏用例.md').exists())
        # link escaping the site
        outside = self.base / 'x.md'
        outside.write_text('x', encoding='utf-8')
        self.write_manifest(body='## 链接\n\n[逃逸](../../x.md)\n', target='00_阅读入口/坏用例.md')
        code, _, err = self.run_publish()
        self.assertEqual(code, 1)
        self.assertIn('site 外', err)

    def test_local_links_rewritten_and_external_recorded(self):
        self.site.joinpath('00_阅读入口').mkdir(parents=True, exist_ok=True)
        (self.site / '00_阅读入口/另一篇.md').write_text('# 另一篇\n\n## 小节甲\n\n内容。\n', encoding='utf-8')
        (self.site / '00_阅读入口/另一篇.html').write_text('<html>已发布页面</html>', encoding='utf-8')
        body = ('## 链接\n\n[另一篇](../另一篇.md#小节甲)\n\n'
                '<script>alert(1)</script>\n\n[外部](https://example.com/x)\n')
        self.write_manifest(body=body)
        code, _, err = self.run_publish()
        self.assertEqual(code, 0, err)
        html_text = (self.site / '00_阅读入口/示例专题/示例.html').read_text(encoding='utf-8')
        self.assertIn('/site/' + publish.quote('00_阅读入口/另一篇.html') + '#s-', html_text)
        self.assertIn('target="_blank"', html_text)
        self.assertIn('&lt;script&gt;alert(1)&lt;/script&gt;', html_text)  # html disabled
        self.assertNotIn('<script>alert(1)</script>', html_text)
        receipt = json.loads(sorted((self.site / '.publish/receipts').glob('*.json'))[-1].read_text(encoding='utf-8'))
        self.assertIn('https://example.com/x', receipt['external_links'])

    def test_site_absolute_links_query_fragment_and_attachment(self):
        (self.site / '00_阅读入口').mkdir(parents=True, exist_ok=True)
        (self.site / '00_阅读入口/目标页.md').write_text(
            '# 目标页\n\n## 小节甲\n\n内容。\n', encoding='utf-8')
        (self.site / '00_阅读入口/目标页.html').write_text('<html>已发布</html>', encoding='utf-8')
        (self.site / '00_阅读入口/图.png').write_bytes(b'PNG')
        body = ('## 链接\n\n'
                '[站内绝对](/site/00_阅读入口/目标页.md?download=1#小节甲)\n\n'
                '[相对](../目标页.md?x=1#小节甲)\n\n'
                '[同页](#链接) [同页查询](?view=1#链接)\n\n'
                '![图](/site/00_阅读入口/图.png?raw=true)\n')
        self.write_manifest(body=body)
        code, _, err = self.run_publish()
        self.assertEqual(code, 0, err)
        html_text = (self.site / '00_阅读入口/示例专题/示例.html').read_text(encoding='utf-8')
        page = '/site/' + publish.quote('00_阅读入口/目标页.html')
        self.assertIn(page + '?download=1#s-', html_text)
        self.assertIn(page + '?x=1#s-', html_text)
        self.assertIn('href="#s-', html_text)
        self.assertIn('href="?view=1#s-', html_text)
        self.assertIn('/site/' + publish.quote('00_阅读入口/图.png') + '?raw=true', html_text)

    def test_site_absolute_missing_html_and_private_paths_rejected(self):
        (self.site / '00_阅读入口').mkdir(parents=True, exist_ok=True)
        (self.site / '00_阅读入口/只有正文.md').write_text('# 只有正文\n', encoding='utf-8')
        (self.site / '07_个人记录').mkdir()
        (self.site / '07_个人记录/私密.md').write_text('# 私密\n', encoding='utf-8')
        (self.site / '.hidden').mkdir()
        (self.site / '.hidden/x.md').write_text('# 隐藏\n', encoding='utf-8')
        bad = [
            ('missing html', '/site/00_阅读入口/只有正文.md', '尚未发布'),
            ('private', '/site/07_个人记录/私密.md', '07_'),
            ('hidden', '/site/.hidden/x.md', '隐藏'),
            ('dotdot', '/site/../outside.md', '..'),
            ('encoded dotdot', '/site/%2e%2e/outside.md', '..'),
            ('app nav', '/app/', '/app/'),
            ('windows abs', 'C:/outside.md', '绝对路径'),
            ('unrooted abs', '/other/x.md', '/site/'),
        ]
        for name, link, needle in bad:
            self.write_manifest(body='## 链接\n\n[目标](%s)\n' % link,
                                target='00_阅读入口/坏链接_%s.md' % name.replace(' ', '_'))
            target = '00_阅读入口/坏链接_%s.md' % name.replace(' ', '_')
            code, out, err = self.run_publish()
            self.assertEqual(code, 1, name + ': ' + err)
            self.assertEqual(out, '', name)
            self.assertIn(needle, err, name)
            self.assertFalse((self.site / target).exists())

    def test_manifest_body_confined_to_manifest_parent(self):
        outside = self.base / 'outside-body.md'
        outside.write_text(BODY, encoding='utf-8')
        man = {'topic_id': 'demo-topic', 'title': '卡片整理方法比较（虚构示例）',
               'body': '../outside-body.md', 'target': '00_阅读入口/示例专题/示例.md',
               'sources': [], 'expected_sha256': None}
        self.manifest_path.write_text(json.dumps(man, ensure_ascii=False), encoding='utf-8')
        code, out, err = self.run_publish()
        self.assertEqual(code, 1)
        self.assertEqual(out, '')
        self.assertIn('manifest 父目录', err)
        self.assertFalse((self.site / '00_阅读入口/示例专题/示例.md').exists())

        (self.src / 'sub').mkdir()
        (self.src / 'sub/body.md').write_text(BODY, encoding='utf-8')
        man['body'] = 'sub/body.md'
        self.manifest_path.write_text(json.dumps(man, ensure_ascii=False), encoding='utf-8')
        code, out, err = self.run_publish()
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)['status'], 'published')

    def test_real_symlink_manifest_body_escape(self):
        outside = self.base / 'outside-body.md'
        outside.write_text(BODY, encoding='utf-8')
        try:
            os.symlink(outside, self.src / 'link.md')
        except OSError as e:
            self.skipTest('当前环境无法创建真实符号链接（%s），body symlink 逃逸未测' % e)
        man = {'topic_id': 'demo-topic', 'title': '卡片整理方法比较（虚构示例）',
               'body': 'link.md', 'target': '00_阅读入口/示例专题/示例.md',
               'sources': [], 'expected_sha256': None}
        self.manifest_path.write_text(json.dumps(man, ensure_ascii=False), encoding='utf-8')
        code, out, err = self.run_publish()
        self.assertEqual(code, 1)
        self.assertEqual(out, '')
        self.assertIn('manifest 父目录', err)
        self.assertFalse((self.site / '00_阅读入口/示例专题/示例.md').exists())

    def test_sources_are_notes_not_verified_claims(self):
        code, _, err = self.run_publish()
        self.assertEqual(code, 0, err)
        html_text = (self.site / '00_阅读入口/示例专题/示例.html').read_text(encoding='utf-8')
        self.assertIn('作者在清单中提供，未逐条核验', html_text)
        receipt = json.loads(sorted((self.site / '.publish/receipts').glob('*.json'))[-1].read_text(encoding='utf-8'))
        source_check = next(c for c in receipt['checks'] if c['name'] == 'sources 来源说明')
        self.assertIn('未逐条核验', source_check['detail'])

    def test_annotation_and_navigation_pages(self):
        code, _, _ = self.run_publish()
        self.assertEqual(code, 0)
        topic_html = (self.site / '00_阅读入口/示例专题/示例.html').read_text(encoding='utf-8')
        for page in ['topics.html', 'recent.html', 'index.html']:
            text = (self.site / page).read_text(encoding='utf-8')
            self.assertIn('/app/global_notes.js', text)
            self.assertIn('/app/', text)
            self.assertIn('/site/topics.html', text)
            self.assertIn('/site/recent.html', text)
            self.assertIn('research-workbench-publish v1', text)
        self.assertIn('demo-topic', (self.site / 'topics.html').read_text(encoding='utf-8'))
        self.assertIn('/site/' + publish.quote('00_阅读入口/示例专题/示例.html'),
                      (self.site / 'recent.html').read_text(encoding='utf-8'))
        self.assertIn('<script src="/app/global_notes.js" defer></script>', topic_html)

    def test_dry_run_writes_nothing(self):
        code, out, err = self.run_publish(dry=True)
        self.assertEqual((code, err), (0, ''))
        result = json.loads(out)
        self.assertEqual(result['status'], 'dry-run-ok')
        self.assertTrue(result['would_write'])
        self.assertEqual(list(self.site.rglob('*')), [])  # nothing written, no lock dir

        code, _, _ = self.run_publish()
        self.assertEqual(code, 0)
        before = self.snapshot()
        (self.src / 'body.md').write_text(BODY + '\n\n## 新\n\n改动。\n', encoding='utf-8')
        self.set_expected()
        code, out, _ = self.run_publish(dry=True)
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)['status'], 'dry-run-ok')
        self.assertEqual(self.snapshot(), before)

    def test_file_lock_blocks_concurrent_publication(self):
        lock = publish.FileLock(self.site)
        try:
            code, out, err = self.run_publish()
            self.assertEqual(code, 1)
            self.assertIn('文件锁', err)
            self.assertEqual(out, '')
        finally:
            lock.release()
        code, out, _ = self.run_publish()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)['status'], 'published')

    def test_crash_recovery_journal(self):
        meta = self.site / '.publish'
        (meta / 'backups/run1').mkdir(parents=True)
        def touch(rel, content):
            p = self.site / rel
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_bytes(content)
        touch('a.md', b'OLD-A')
        touch('.__pub_run1_0.tmp', b'NEW-A')
        touch('b.html', b'NEW-B')
        touch('c.md', b'NEW-C')
        (meta / 'backups/run1/3').write_bytes(b'OLD-D')
        entries = [
            {'path': 'a.md', 'tmp': '.__pub_run1_0.tmp', 'idx': 0, 'done': False, 'had_original': True},
            {'path': 'b.html', 'tmp': '.__pub_run1_1.tmp', 'idx': 1, 'done': True, 'had_original': False},
            {'path': 'c.md', 'tmp': '.__pub_run1_2.tmp', 'idx': 2, 'done': False, 'had_original': True},
            {'path': 'd.md', 'tmp': '.__pub_run1_3.tmp', 'idx': 3, 'done': False, 'had_original': True},
            {'path': 'e.md', 'tmp': '.__pub_run1_4.tmp', 'idx': 4, 'done': False, 'had_original': False},
        ]
        (meta / 'journal.json').write_bytes(publish.journal_bytes('run1', entries))
        self.assertTrue(publish.recover_if_needed(self.site, meta))
        self.assertEqual((self.site / 'a.md').read_bytes(), b'NEW-A')   # completed forward
        self.assertEqual((self.site / 'b.html').read_bytes(), b'NEW-B')  # done, untouched
        self.assertEqual((self.site / 'c.md').read_bytes(), b'NEW-C')   # already replaced, kept
        self.assertEqual((self.site / 'd.md').read_bytes(), b'OLD-D')   # restored from backup
        self.assertFalse((self.site / 'e.md').exists())                 # nothing written, stays absent
        self.assertFalse((meta / 'journal.json').exists())
        self.assertFalse(list(meta.glob('backups/*')))
        self.assertFalse(list(self.site.rglob('*.tmp')))
        # A normal publish works afterwards.
        code, out, _ = self.run_publish()
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)['status'], 'published')

    def test_sources_and_personal_records_untouched(self):
        src_md = self.site / '05_文献阅读/文献元数据.json'
        src_md.parent.mkdir(parents=True)
        src_md.write_text('{"papers":[]}', encoding='utf-8')
        private = self.site / '07_个人记录/阅读记录/paper-1.json'
        private.parent.mkdir(parents=True)
        private.write_text('{"private":true}', encoding='utf-8')
        before = self.snapshot()
        code, _, _ = self.run_publish()
        self.assertEqual(code, 0)
        after = self.snapshot()
        for rel, data in before.items():
            self.assertEqual(after[rel], data, rel)
        self.assertFalse(list(self.site.rglob('snapshot.js')))  # snapshot.js never written
        self.assertTrue((self.site / 'topics.offline.json').is_file())  # separate offline artifact

    def test_state_authorization_only_when_explicit(self):
        self.write_manifest(state={'question': '显式覆盖的问题'})
        code, _, _ = self.run_publish()
        self.assertEqual(code, 0)
        entry = json.loads((self.site / 'topics.json').read_text(encoding='utf-8'))['topics'][0]
        self.assertEqual(entry['state']['question'], '显式覆盖的问题')
        self.assertEqual(entry['state']['authorization'], '')

        granted_body = BODY + '\n\n## 授权\n\n仅限本机演示性发布，不构成任何研究执行授权。\n'
        self.write_manifest(topic_id='topic-grant', target='00_阅读入口/授权专题.md',
                            body=granted_body)
        code, _, _ = self.run_publish()
        self.assertEqual(code, 0)
        topics = json.loads((self.site / 'topics.json').read_text(encoding='utf-8'))['topics']
        entry = next(t for t in topics if t['topic_id'] == 'topic-grant')
        self.assertIn('演示性发布', entry['state']['authorization'])

    def test_foreign_files_not_clobbered(self):
        (self.site / 'topics.html').write_text('<html>user file</html>', encoding='utf-8')
        code, out, err = self.run_publish()
        self.assertEqual(code, 1)
        self.assertIn('拒绝覆盖', err)
        self.assertEqual((self.site / 'topics.html').read_text(encoding='utf-8'), '<html>user file</html>')
        (self.site / 'topics.html').unlink()
        (self.site / 'topics.json').write_text('{"not":"ours"}', encoding='utf-8')
        code, _, err = self.run_publish()
        self.assertEqual(code, 1)
        self.assertIn('拒绝覆盖', err)
        self.assertEqual((self.site / 'topics.json').read_text(encoding='utf-8'), '{"not":"ours"}')

    def test_main_maps_exit_codes(self):
        code, _, _ = self.run_publish()
        self.assertEqual(code, 0)
        self.set_expected()
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with patch.object(sys, 'argv', ['publish.py', '--site', str(self.site),
                                            '--input', str(self.manifest_path)]):
                with self.assertRaises(SystemExit) as ctx:
                    publish.main()
        self.assertEqual(ctx.exception.code, 0)
        self.write_manifest(expected_sha256='0' * 64)
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            with patch.object(sys, 'argv', ['publish.py', '--site', str(self.site),
                                            '--input', str(self.manifest_path)]):
                with self.assertRaises(SystemExit) as ctx:
                    publish.main()
        self.assertEqual(ctx.exception.code, 2)


if __name__ == '__main__':
    unittest.main()
