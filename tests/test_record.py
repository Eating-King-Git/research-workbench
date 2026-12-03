import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import record


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.site = self.base/'site'
        shutil.copytree(ROOT/'examples/site', self.site)
        for rel in record.REQUIRED:
            p = self.site/rel
            p.parent.mkdir(parents=True, exist_ok=True)
            if p.name == 'snapshot.js':
                p.write_text('window.WORKBENCH_SNAPSHOT={"docs":{},"papers":[],"chunks":[],"state":{},"activities":{},"directions":[]};', encoding='utf-8')
            elif p.name == 'index.html':
                p.write_text('<html><body><nav aria-label="主要导航"></nav></body></html>', encoding='utf-8')
            else:
                p.write_text('# 近期文档\n' if p.suffix=='.md' else '<html><body>近期文档</body></html>', encoding='utf-8')
        self.body = self.base/'body.md'
        self.body.write_text('# 问题\n\n目前还不知道这些信息能否帮助分组。需要保持其他条件一致再比较。\n', encoding='utf-8')
        self.manifest = self.base/'manifest.json'
        self.data = dict(topic_id='clear-writing',title='清楚地记录',body='body.md',target='02_个人科研梳理/清楚地记录.md',sources=['用户讨论'],expected_sha256=None)
        self.save()

    def save(self):
        self.manifest.write_text(json.dumps(self.data,ensure_ascii=False),encoding='utf-8')

    def invoke(self, dry=False, process=False, document=False):
        args=['--site',str(self.site),'--input',str(self.manifest)]
        if dry:args.append('--dry-run')
        if process:args.append('--process')
        if document:args.append('--document')
        out=io.StringIO()
        with contextlib.redirect_stdout(out):code=record.run(args)
        return code,json.loads(out.getvalue())

    def files(self):
        return {p.relative_to(self.site).as_posix():p.read_bytes() for p in self.site.rglob('*') if p.is_file()}

    def prepare_process(self):
        code, result = self.invoke()
        self.assertEqual(code, 0, result)
        self.data['target'] = '01_工作接续/过程记录_clear-writing.md'
        self.data['title'] = '清楚地记录：过程记录'
        self.body.write_text('# 过程记录\n\n这只是待验证的想法，目前没有实验结果。\n\n[所属主题](../02_个人科研梳理/清楚地记录.html)\n', encoding='utf-8')
        self.save()

    def test_process_preserves_topic_and_has_reading_entry(self):
        self.prepare_process()
        before = self.files()
        code, result = self.invoke(process=True)
        self.assertEqual(code, 0, result)
        self.assertFalse(result['publication']['topic_updated'])
        for path in ['topics.json', 'topics.offline.json', '.publish/state/clear-writing.json',
                     '02_个人科研梳理/清楚地记录.md', '02_个人科研梳理/清楚地记录.html']:
            self.assertEqual(before[path], self.files()[path], path)
        recent = (self.site/'00_阅读入口/近期文档.html').read_text(encoding='utf-8')
        self.assertIn('过程记录', recent)
        self.data['expected_sha256'] = hashlib.sha256(self.body.read_bytes()).hexdigest()
        self.save()
        code, result = self.invoke(process=True)
        self.assertEqual(code, 0, result)
        self.assertEqual(result['publication']['status'], 'unchanged')

    def test_process_dry_run_preserves_files(self):
        self.prepare_process()
        before = self.files()
        code, result = self.invoke(dry=True, process=True)
        self.assertEqual(code, 0, result)
        self.assertEqual(before, self.files())

    def test_process_cannot_replace_topic(self):
        code, result = self.invoke()
        self.assertEqual(code, 0, result)
        before = self.files()
        code, result = self.invoke(process=True)
        self.assertEqual(code, 1, result)
        self.assertEqual(before, self.files())

    def test_process_requires_existing_parent(self):
        self.data['target'] = '01_工作接续/过程记录_clear-writing.md'
        self.save()
        before = self.files()
        code, result = self.invoke(process=True)
        self.assertEqual(code, 1, result)
        self.assertEqual(before, self.files())

    def test_document_does_not_create_or_replace_theme(self):
        code,result=self.invoke();self.assertEqual(code,0,result)
        before=(self.site/'topics.json').read_bytes()
        self.data.update(topic_id='project-plan',target='02_个人科研梳理/项目方案.md')
        self.save();code,result=self.invoke(document=True)
        self.assertEqual(code,0,result)
        self.assertEqual(before,(self.site/'topics.json').read_bytes())
        self.assertTrue((self.site/'documents.json').is_file())
        self.data.update(topic_id='clear-writing',target='02_个人科研梳理/清楚地记录.md')
        self.save();code,result=self.invoke(document=True)
        self.assertEqual(code,1,result)

    def test_publish_connect_and_idempotent_update(self):
        code,result=self.invoke()
        self.assertEqual(code,0,result)
        self.assertEqual(result['status'],'complete')
        self.assertEqual((self.site/self.data['target']).read_bytes(),self.body.read_bytes())
        self.data['expected_sha256']=hashlib.sha256(self.body.read_bytes()).hexdigest();self.save()
        code,result=self.invoke()
        self.assertEqual(code,0,result)
        self.assertEqual(result['publication']['status'],'unchanged')
        self.assertTrue(result['history'])
        self.assertEqual((self.site/result['history'][0]).read_bytes(), self.body.read_bytes())

    def test_dry_run_preserves_every_file(self):
        before=self.files();code,result=self.invoke(True)
        self.assertEqual(code,0,result)
        self.assertEqual(result['status'],'checked-not-published')
        self.assertEqual(before,self.files())

    def test_conflict_never_connects_or_overwrites(self):
        target=self.site/self.data['target'];target.parent.mkdir(parents=True,exist_ok=True)
        target.write_text('Other author update',encoding='utf-8');before=self.files()
        with patch.object(record.connect_existing,'run') as connect:
            code,result=self.invoke()
        self.assertEqual(code,1);connect.assert_not_called()
        self.assertEqual(result['status'],'blocked-before-publish')
        self.assertEqual(before,self.files())

    def test_connector_failure_is_reported_as_partial(self):
        with patch.object(record.connect_existing,'run',side_effect=OSError('fixture failure')):
            code,result=self.invoke()
        self.assertEqual(code,1)
        self.assertEqual(result['status'],'incomplete')
        self.assertTrue(result['published']);self.assertFalse(result['connected'])
        self.assertTrue((self.site/self.data['target']).is_file())

    def test_missing_workbench_blocks_before_publish(self):
        (self.site/record.REQUIRED[-1]).unlink()
        before=self.files();code,result=self.invoke()
        self.assertEqual(code,1);self.assertFalse(result['published'])
        self.assertEqual(before,self.files())


if __name__=='__main__':unittest.main()
