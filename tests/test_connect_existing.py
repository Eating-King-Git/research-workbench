from pathlib import Path
from unittest.mock import patch
import contextlib, hashlib, io, json, os, shutil, sys, unittest, uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import connect_existing as connect

TMP_ROOT = ROOT / 'tests_tmp'


class ConnectExistingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TMP_ROOT / ('connect-' + uuid.uuid4().hex[:8])
        self.tmp.mkdir(parents=True)
        self.site = self.tmp / 'site'
        shutil.copytree(ROOT / 'examples/site', self.site)
        home = self.site / '00_阅读入口'
        home.mkdir()
        (home / 'index.html').write_text(
            '<!doctype html><html><body><div class="shell">'
            '<aside class="sidebar"><nav aria-label="主要导航">'
            '<a href="index.html">首页</a></nav></aside>'
            '<main><p id="keep">保留首页内容</p></main></div></body></html>',
            encoding='utf-8')
        static = self.site / '06_方法与工具/工作台程序/static'
        static.mkdir(parents=True)
        shutil.copyfile(ROOT / 'program/static/index.html', static / 'index.html')
        (static / 'snapshot.js').write_text(
            'window.WORKBENCH_SNAPSHOT={"activities":{},"chunks":[],"docs":{},'
            '"indexed_at":"2026-01-01T00:00:00","papers":[],"state":{},'
            '"directions":[],"version":"old"};\n', encoding='utf-8')
        (home / '近期文档.md').write_text('# 近期文档\n\n保留内容：不要丢。\n', encoding='utf-8')
        (home / '近期文档.html').write_text(
            '<!doctype html><html><body><h1>近期文档</h1><p id="keep">保留内容</p>'
            '</body></html>\n', encoding='utf-8')
        (home / '专题甲.md').write_text('# 专题甲\n', encoding='utf-8')
        (home / '专题甲.html').write_text('<html>专题甲</html>', encoding='utf-8')
        (home / '专题乙.md').write_text('# 专题乙\n', encoding='utf-8')
        (home / '专题乙.html').write_text('<html>专题乙</html>', encoding='utf-8')
        topics = {
            'schema_version': 1, 'updated_at': '2026-01-02T00:00:00+00:00',
            'topics': [
                {'topic_id': 'topic-b', 'title': '专题乙 <script>', 'target': '00_阅读入口/专题乙.md',
                 'updated_at': '2026-01-01T00:00:00+00:00', 'state': {}},
                {'topic_id': 'topic-a', 'title': '专题甲', 'target': '00_阅读入口/专题甲.md',
                 'updated_at': '2026-01-02T00:00:00+00:00',
                 'state': {'question': '问题甲', 'next_step': '下一步甲'}},
            ]}
        (self.site / 'topics.json').write_text(
            json.dumps(topics, ensure_ascii=False), encoding='utf-8')
        (self.site / 'topics.html').write_text('<html>topics</html>', encoding='utf-8')
        private = self.site / '07_个人记录/阅读记录/secret.json'
        private.parent.mkdir(parents=True, exist_ok=True)
        private.write_text('{"secret":"SECRET-MARKER"}', encoding='utf-8')
        self.private = private

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_connect(self, dry=False):
        argv = ['--site', str(self.site)]
        if dry:
            argv.append('--dry-run')
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = connect.run(argv)
        return code, out.getvalue().strip(), err.getvalue().strip()

    def snapshot(self):
        return {str(p.relative_to(self.site)): p.read_bytes()
                for p in self.site.rglob('*') if p.is_file()
                and '.connect' not in p.relative_to(self.site).parts}

    def test_dry_run_writes_nothing(self):
        before = self.snapshot()
        code, out, err = self.run_connect(dry=True)
        self.assertEqual((code, err), (0, ''))
        result = json.loads(out)
        self.assertEqual(result['status'], 'dry-run-ok')
        self.assertTrue(result['would_write'])
        self.assertEqual(self.snapshot(), before)
        self.assertFalse((self.site / '.connect').exists())

    def test_connect_nav_recent_snapshot_and_idempotence(self):
        code, out, err = self.run_connect()
        self.assertEqual((code, err), (0, ''))
        result = json.loads(out)
        self.assertEqual(result['status'], 'connected')
        self.assertIn('00_阅读入口/index.html', result['changed'])
        self.assertTrue(result['backup'])
        self.assertTrue((self.site / result['backup'] / 'manifest.json').is_file())

        home_html = (self.site / '00_阅读入口/index.html').read_text(encoding='utf-8')
        self.assertIn('保留首页内容', home_html)
        self.assertIn('href="/site/topics.html"', home_html)
        self.assertIn('研究主题', home_html)
        workbench = (self.site / '06_方法与工具/工作台程序/static/index.html').read_text(encoding='utf-8')
        self.assertIn('data-nav="home"', workbench)  # other sidebar entries preserved
        self.assertIn('data-nav="topics"', workbench)
        self.assertNotIn('<a href="/site/topics.html">研究主题</a>', workbench)

        recent_md = (self.site / '00_阅读入口/近期文档.md').read_text(encoding='utf-8')
        self.assertIn('保留内容', recent_md)
        self.assertEqual(recent_md.count(connect.MARK_START), 1)
        self.assertEqual(recent_md.count(connect.MARK_END), 1)
        self.assertIn('专题甲', recent_md)
        self.assertIn('专题乙 &lt;script&gt;', recent_md)
        self.assertNotIn('专题乙 <script>', recent_md)
        self.assertLess(recent_md.index('专题甲'), recent_md.index('专题乙'))

        recent_html = (self.site / '00_阅读入口/近期文档.html').read_text(encoding='utf-8')
        self.assertIn('保留内容', recent_html)
        self.assertEqual(recent_html.count(connect.MARK_START), 1)
        self.assertIn('专题乙 &lt;script&gt;', recent_html)
        self.assertNotIn('专题乙 <script>', recent_html)

        snap_text = (self.site / '06_方法与工具/工作台程序/static/snapshot.js').read_text(encoding='utf-8')
        self.assertIn('window.WORKBENCH_SNAPSHOT=', snap_text)
        self.assertIn('怎样比较两种方法', snap_text)  # public catalog content is included
        self.assertNotIn('SECRET-MARKER', snap_text)
        self.assertNotIn('"records"', snap_text)
        self.assertEqual(self.private.read_text(encoding='utf-8'), '{"secret":"SECRET-MARKER"}')
        self.assertFalse((self.site / '07_个人记录/阅读记录/index.html').exists())

        before = self.snapshot()
        backups_before = len(list((self.site / '.connect/backups').iterdir()))
        code, out, err = self.run_connect()
        self.assertEqual((code, err), (0, ''))
        self.assertEqual(json.loads(out)['status'], 'nothing-to-do')
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(len(list((self.site / '.connect/backups').iterdir())), backups_before)

    def test_missing_targets_are_skipped_not_created(self):
        empty = self.tmp / 'empty-site'
        empty.mkdir()
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = connect.run(['--site', str(empty)])
        self.assertEqual((code, err.getvalue()), (0, ''))
        result = json.loads(out.getvalue())
        self.assertEqual(result['status'], 'nothing-to-do')
        self.assertTrue(result['skipped'])
        self.assertEqual(list(empty.rglob('*')), [])

    def test_write_failure_rolls_back_this_run_only(self):
        originals = self.snapshot()
        real = connect.atomic_write
        failed = {'done': False}

        def flaky(path, data):
            if Path(path).name == '近期文档.html' and not failed['done']:
                failed['done'] = True
                raise OSError('simulated connect write failure')
            return real(path, data)

        with patch.object(connect, 'atomic_write', side_effect=flaky):
            code, out, err = self.run_connect()
        self.assertEqual(code, 1)
        self.assertEqual(out, '')
        self.assertIn('simulated connect write failure', err)
        self.assertEqual(self.snapshot(), originals)
        self.assertEqual(self.private.read_text(encoding='utf-8'), '{"secret":"SECRET-MARKER"}')
        backups = list((self.site / '.connect/backups').glob('*/manifest.json'))
        self.assertTrue(backups)

    def test_source_change_during_apply_rolls_back(self):
        originals = self.snapshot()
        real = connect.atomic_write
        changed = {'done': False}

        def mutate_then_write(path, data):
            if Path(path).name == 'index.html' and not changed['done']:
                changed['done'] = True
                topics = json.loads((self.site / 'topics.json').read_text(encoding='utf-8'))
                topics['topics'][0]['title'] = '规划后被修改的专题'
                (self.site / 'topics.json').write_text(
                    json.dumps(topics, ensure_ascii=False), encoding='utf-8')
            return real(path, data)

        with patch.object(connect, 'atomic_write', side_effect=mutate_then_write):
            code, out, err = self.run_connect()
        self.assertEqual(code, 1)
        self.assertEqual(out, '')
        self.assertIn('源文件在规划后发生变化', err)
        # The changed topics.json is not part of this task's edits and is left
        # as the other writer left it; only this run's target edits are undone.
        expected = dict(originals)
        expected['topics.json'] = (self.site / 'topics.json').read_bytes()
        self.assertEqual(self.snapshot(), expected)


if __name__ == '__main__':
    unittest.main()
