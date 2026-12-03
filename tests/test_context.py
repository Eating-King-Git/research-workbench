from pathlib import Path
from unittest.mock import patch
import contextlib, hashlib, io, json, shutil, sys, unittest, uuid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import context
import publish

TMP_ROOT = ROOT / 'tests_tmp'

BODY = '''# 卡片整理方法比较（虚构示例）

这是通用虚构示例正文，不含任何真实研究内容。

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


class ContextTests(unittest.TestCase):
    def setUp(self):
        self.tmp = TMP_ROOT / ('context-' + uuid.uuid4().hex[:8])
        self.tmp.mkdir(parents=True)
        self.base = self.tmp
        self.site = self.base / 'site'
        self.site.mkdir()
        self.src = self.base / 'src'
        self.src.mkdir()
        self.publish_topic('demo-topic', '00_阅读入口/示例专题/示例.md', BODY)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def publish_topic(self, topic_id, target, body):
        (self.src / ('body-' + topic_id + '.md')).write_text(body, encoding='utf-8')
        man = {'topic_id': topic_id, 'title': '专题 ' + topic_id,
               'body': 'body-' + topic_id + '.md', 'target': target,
               'sources': ['https://example.com/' + topic_id], 'expected_sha256': None}
        path = self.src / ('manifest-' + topic_id + '.json')
        path.write_text(json.dumps(man, ensure_ascii=False), encoding='utf-8')
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = publish.run(['--site', str(self.site), '--input', str(path)])
        self.assertEqual(code, 0, err.getvalue())
        return path

    def tamper_state_target(self, target):
        state_path = self.site / '.publish/state/demo-topic.json'
        doc = json.loads(state_path.read_text(encoding='utf-8'))
        doc['target'] = target
        state_path.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')

    def run_context(self, topic='demo-topic', extra=None):
        argv = ['--site', str(self.site), '--topic', topic] + (extra or [])
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = context.run(argv)
        return code, out.getvalue().strip(), err.getvalue().strip()

    def test_state_sections_and_locations(self):
        code, out, err = self.run_context()
        self.assertEqual((code, err), (0, ''))
        result = json.loads(out)
        self.assertEqual(result['topic_id'], 'demo-topic')
        self.assertEqual(result['state']['question'], '两种整理方法哪种查找更快？目前只有非正式观察。')
        self.assertEqual(result['state']['conclusions'], '比较时使用相同输入与评价标准是公认做法。')
        self.assertEqual(result['state']['authorization'], '')
        self.assertTrue(result['body_matches'])
        self.assertEqual(result['sources'], ['https://example.com/demo-topic'])
        headings = [s['heading'] for s in result['sections']]
        self.assertIn('公平比较', headings)
        for sec in result['sections']:
            self.assertRegex(sec['location'], r'^00_阅读入口/示例专题/示例\.md:\d+$')
            self.assertEqual(sec['hash'], hashlib.sha256(sec['text'].encode()).hexdigest())
        fair = next(s for s in result['sections'] if s['heading'] == '公平比较')
        target_text = (self.site / '00_阅读入口/示例专题/示例.md').read_text(encoding='utf-8')
        line = target_text.splitlines().index('## 公平比较') + 1
        self.assertEqual(fair['location'], '00_阅读入口/示例专题/示例.md:%d' % line)

    def test_unknown_topic_fails(self):
        code, out, err = self.run_context(topic='no-such-topic')
        self.assertEqual(code, 1)
        self.assertEqual(out, '')
        self.assertIn('未知专题', err)

    def test_keyword_selection_and_char_limit(self):
        code, out, _ = self.run_context(extra=['--keywords', '比较', '--max-chars', '900'])
        self.assertEqual(code, 0)
        result = json.loads(out)
        self.assertEqual(result['matched'], 3)  # 标题 + 已确认结论 + 公平比较 都含“比较”
        self.assertTrue(result['sections'])
        self.assertLessEqual(len(out), 900)  # trimmed to fit the limit
        for sec in result['sections']:
            self.assertIn('比较', sec['heading'] + sec['text'])
        self.assertGreaterEqual(result['included'], 1)
        # Tighter limit still honors the budget and keeps the state intact.
        code, out, _ = self.run_context(extra=['--keywords', '比较', '--max-chars', '700'])
        self.assertEqual(code, 0)
        self.assertLessEqual(len(out), 700)
        self.assertTrue(json.loads(out)['state']['question'])

    def test_hash_filter_semantics(self):
        code, out, _ = self.run_context()
        self.assertEqual(code, 0)
        all_sections = json.loads(out)['sections']
        target = next(s for s in all_sections if s['heading'] == '公平比较')
        code, out, _ = self.run_context(extra=['--hash', target['hash']])
        result = json.loads(out)
        self.assertEqual(result['matched'], 1)
        self.assertEqual(result['sections'][0]['heading'], '公平比较')
        self.assertEqual(result['sections'][0]['hash'], target['hash'])
        code, out, _ = self.run_context(extra=['--hash', '0' * 64])
        self.assertEqual(json.loads(out)['matched'], 0)
        code, _, err = self.run_context(extra=['--hash', 'zz'])
        self.assertEqual(code, 1)
        self.assertIn('SHA-256', err)
        # keywords and hash combine with AND semantics
        code, out, _ = self.run_context(extra=['--keywords', '公认做法', '--hash', '0' * 64])
        self.assertEqual(json.loads(out)['matched'], 0)

    def test_avoids_loading_unrelated_bodies(self):
        other_body = BODY + '\n\n## 另一专题独有\n\n独一无二的文字标记XYZ。\n'
        self.publish_topic('topic-b', '00_阅读入口/专题B/专题B.md', other_body)
        reads = []
        real_open = Path.open
        real_read = Path.read_text

        def spy_open(self, *args, **kwargs):
            reads.append(str(self))
            return real_open(self, *args, **kwargs)

        def spy_read(self, *args, **kwargs):
            reads.append(str(self))
            return real_read(self, *args, **kwargs)

        with patch.object(Path, 'open', spy_open), patch.object(Path, 'read_text', spy_read):
            code, out, _ = self.run_context(topic='demo-topic')
        self.assertEqual(code, 0)
        self.assertNotIn('独一无二的文字标记XYZ', out)
        self.assertNotIn(str(self.site / '00_阅读入口/专题B/专题B.md'), reads)
        self.assertIn(str(self.site / '00_阅读入口/示例专题/示例.md'), reads)

    def test_body_mismatch_after_manual_edit(self):
        md = self.site / '00_阅读入口/示例专题/示例.md'
        md.write_text(md.read_text(encoding='utf-8') + '\n\n## 手工修改\n\n新内容。\n', encoding='utf-8')
        code, out, _ = self.run_context()
        self.assertEqual(code, 0)
        result = json.loads(out)
        self.assertFalse(result['body_matches'])
        self.assertNotEqual(result['body_sha256'], result['recorded_body_sha256'])
        self.assertTrue(any('不一致' in n for n in result['notes']))
        self.assertTrue(result['sections'])  # still serves what is on disk

    def test_max_chars_guard(self):
        code, out, err = self.run_context(extra=['--max-chars', '10'])
        self.assertEqual(code, 1)
        self.assertEqual(out, '')
        self.assertIn('max-chars', err)

    def test_max_chars_too_small_fails_without_overflow(self):
        state_path = self.site / '.publish/state/demo-topic.json'
        doc = json.loads(state_path.read_text(encoding='utf-8'))
        doc['title'] = '长标题' * 100
        for field in ('question', 'conclusions', 'unknowns', 'next_step', 'evidence'):
            doc['state'][field] = '需要截断的内容' * 50
        state_path.write_text(json.dumps(doc, ensure_ascii=False), encoding='utf-8')
        code, out, err = self.run_context(extra=['--max-chars', '120'])
        self.assertEqual(code, 1)
        self.assertEqual(out, '')
        self.assertIn('max-chars', err)
        self.assertLess(len(err), 600)  # bounded error, no dumped state/sections
        self.assertNotIn('需要截断的内容' * 5, err)

    def test_state_target_must_stay_in_public_site(self):
        outside = self.base / 'outside.md'
        outside.write_text('# 外部\n\n## 外部\n\nOUTSIDE-SECRET\n', encoding='utf-8')
        private = self.site / '07_个人记录/私密.md'
        private.parent.mkdir(parents=True)
        private.write_text('# 私密\n\n## 私密\n\nPRIVATE-SECRET\n', encoding='utf-8')
        bad_targets = [
            '../outside.md',
            str(outside),
            'C:/Windows/win.ini',
            '07_个人记录/私密.md',
            '.publish/state/demo-topic.json',
            '00_阅读入口/示例专题/示例.txt',
        ]
        for target in bad_targets:
            self.tamper_state_target(target)
            code, out, err = self.run_context()
            self.assertEqual(code, 1, target)
            self.assertEqual(out, '')
            self.assertTrue(err)
            self.assertNotIn('OUTSIDE-SECRET', err)
            self.assertNotIn('PRIVATE-SECRET', err)

    def test_state_target_resolve_escape_without_real_symlink(self):
        """Exercise the resolve boundary with a stub; not a real symlink test."""
        outside = self.base / 'outside.md'
        outside.write_text('# 外部\n\n## 外部\n\nOUTSIDE-SECRET\n', encoding='utf-8')
        self.tamper_state_target('00_阅读入口/模拟逃逸.md')
        real_resolve = Path.resolve

        def fake_resolve(path, *args, **kwargs):
            if path.name == '模拟逃逸.md':
                return outside
            return real_resolve(path, *args, **kwargs)

        with patch.object(Path, 'resolve', fake_resolve):
            code, out, err = self.run_context()
        self.assertEqual(code, 1)
        self.assertEqual(out, '')
        self.assertIn('逃出 site', err)

    def test_real_symlink_state_target_escape(self):
        """Real symlink escape; skipped with an explicit reason if unavailable."""
        outside = self.base / 'outside.md'
        outside.write_text('# 外部\n\n## 外部\n\nOUTSIDE-SECRET\n', encoding='utf-8')
        link = self.site / '00_阅读入口/示例专题/逃逸.md'
        try:
            link.symlink_to(outside)
        except OSError as e:
            self.skipTest('当前环境无法创建真实符号链接（%s），context 的真实 symlink 逃逸未测' % e)
        self.tamper_state_target('00_阅读入口/示例专题/逃逸.md')
        code, out, err = self.run_context()
        self.assertEqual(code, 1)
        self.assertEqual(out, '')
        self.assertIn('符号链接', err)


if __name__ == '__main__':
    unittest.main()
