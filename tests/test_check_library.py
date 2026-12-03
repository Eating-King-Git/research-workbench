import hashlib
import json
from pathlib import Path
import shutil
import sys
import unittest
from urllib.parse import unquote

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
sys.path.insert(0, str(ROOT/'program'))
import check_library as audit
import connect_existing as connect
import record
from app import create_app
from fastapi.testclient import TestClient
import test_record


class LibraryArchiveTests(unittest.TestCase):
    def setUp(self):
        self.fixture = test_record.RecordTests(methodName='runTest'); self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.site = self.fixture.site
        self.publish('seed', '02_个人科研梳理/seed.md', '# Seed\n')
        self.pid = 'arxiv-2601-12345'
        self.md = '05_文献阅读/example.md'
        self.attachment = '03_证据归档/source.txt'
        (self.site/'03_证据归档').mkdir()
        (self.site/self.attachment).write_text('Isolated source', encoding='utf-8')
        body = '# A Study of Groups\n\nOriginal analysis.\n\n[Source](../03_证据归档/source.txt)\n'
        self.publish('card', self.md, body, document=True)
        self.publish('topic', '02_个人科研梳理/topic.md', '# Topic\n\n[Paper](../05_文献阅读/example.html)\n')
        self.meta = [{'work_id': self.pid, 'name': 'Short Name', 'title': 'A Study of Groups',
                      'url': 'https://arxiv.org/abs/2601.12345v1', 'version': 'arXiv v1',
                      'year': '2026', 'venue': '预印本，录用待核实',
                      'card_path': self.md.replace('.md', '.html'), 'directions': []}]
        self.write(audit.META, self.meta)
        self.app = create_app(self.site, test_mode=True)
        self.client = TestClient(self.app); self.addCleanup(self.client.close)
        self.app.state.store.save('reading', self.pid, {'status': '在读', 'favorite': True, 'understanding': '本人笔记'}, 0, '')
        self.before = audit.baseline(self.boot())
        self.row = {'status': 'included', 'title': 'A Study of Groups', 'paper_id': self.pid,
                    'source_urls': ['https://arxiv.org/pdf/2601.12345v2'], 'arxiv': '2601.12345v2',
                    'card_path': self.md, 'analysis': {'path': self.md.replace('.md', '.html'),
                    'sha256': hashlib.sha256((self.site/self.md).read_bytes()).hexdigest()},
                    'attachments': [self.attachment], 'topic_ids': ['topic']}
        self.refresh()

    def write(self, rel, value):
        (self.site/rel).write_text(json.dumps(value, ensure_ascii=False), encoding='utf-8')

    def publish(self, id, target, text, document=False, expected=None):
        f = self.fixture
        f.body.write_text(text, encoding='utf-8')
        f.data = dict(topic_id=id, title=text.splitlines()[0][2:], target=target,
                      body='body.md', expected_sha256=expected, sources=['Isolated test'])
        f.save(); code, result = f.invoke(document=document)
        self.assertEqual(code, 0, result)
        return result

    def boot(self): return self.client.get('/api/bootstrap').json()

    def refresh(self):
        self.app.state.catalog.ensure(force=True)
        record.invoke(connect.run, ['--site', str(self.site)])

    def get(self, path):
        response = self.client.get(path)
        if response.status_code != 200: raise ValueError('HTTP ' + str(response.status_code) + ': ' + unquote(path))
        return response.content

    def verify(self, rows=None, before=True):
        return audit.check(self.site, {'papers': rows or [self.row]}, self.before if before else None, self.get)

    def test_new_paper_and_read_only(self):
        self.before['papers'] = {}
        before = {str(p.relative_to(self.site)): p.read_bytes() for p in self.site.rglob('*') if p.is_file()}
        result = self.verify()
        self.assertEqual(result['status'], 'structural-pass', result)
        self.assertFalse(result['archive_complete'])
        self.assertEqual(before, {str(p.relative_to(self.site)): p.read_bytes() for p in self.site.rglob('*') if p.is_file()})

    def test_update_existing_preserves_identity_card_and_personal_records(self):
        old = (self.site/self.md).read_bytes()
        self.publish('card', self.md, old.decode() + '\nNew analysis with explicit uncertainty.\n', True, hashlib.sha256(old).hexdigest())
        self.row['analysis']['sha256'] = hashlib.sha256((self.site/self.md).read_bytes()).hexdigest()
        self.refresh()
        self.assertEqual(self.verify()['status'], 'structural-pass')
        self.assertEqual(self.before['personal'], audit.baseline(self.boot())['personal'])

    def test_versions_same_identity_but_duplicate_rows_block(self):
        self.assertEqual(self.verify()['status'], 'structural-pass')
        duplicate = dict(self.meta[0], work_id='wrong-new-id', url='https://arxiv.org/pdf/2601.12345v2')
        self.write(audit.META, self.meta + [duplicate]); self.refresh()
        result = self.verify()
        self.assertEqual(result['status'], 'incomplete')
        self.assertTrue(any('疑似重复' in e for e in result['errors']))

    def test_doi_title_and_acronym_boundaries(self):
        self.assertTrue(audit.matches({'doi': '10.1000/AbCd'}, {'url': 'https://doi.org/10.1000/abcd'}))
        self.assertTrue(audit.matches({'title': 'A Study: of Groups'}, {'title': 'A STUDY OF GROUPS'}))
        self.assertFalse(audit.matches({'name': 'ABC', 'title': 'One Paper'}, {'name': 'ABC', 'title': 'Different Paper'}))

    def test_report_success_does_not_hide_missing_library_entry(self):
        publication = self.publish('report', '05_文献阅读/report.md', '# Published report\n\nAnalysis exists.\n', True)
        self.assertEqual(publication['status'], 'complete')
        self.assertEqual(publication['scope'], 'document-publication-only')
        self.assertEqual(publication['library_registration'], 'not-checked')
        self.write(audit.META, []); self.refresh()
        self.assertEqual(self.verify()['status'], 'incomplete')

    def test_missing_analysis_attachment_or_relation_is_incomplete(self):
        for field, value in [('analysis', {'path': '05_文献阅读/missing.html', 'sha256': '0'*64}),
                             ('attachments', ['03_证据归档/missing.pdf']), ('topic_ids', ['unknown-topic'])]:
            with self.subTest(field=field):
                row = dict(self.row, **{field: value})
                self.assertEqual(self.verify([row])['status'], 'incomplete')

    def test_existing_card_must_link_current_analysis(self):
        target = '05_文献阅读/new-analysis.md'
        self.publish('new-analysis', target, '# New analysis\n\nNew evidence.\n', True)
        self.row['analysis'] = {'path': target.replace('.md', '.html'),
                               'sha256': hashlib.sha256((self.site/target).read_bytes()).hexdigest()}
        self.refresh()
        self.assertTrue(any('未接入本次分析' in e for e in self.verify()['errors']))

    def test_personal_changes_and_absent_baseline_block(self):
        self.assertEqual(self.verify(before=False)['status'], 'incomplete')
        old = self.app.state.store.get('reading', self.pid)
        self.app.state.store.save('reading', self.pid, {'status': '已读'}, old['revision'], old['hash'])
        self.assertTrue(any('原有个人记录变化' in e for e in self.verify()['errors']))

    def test_candidates_not_automatically_required(self):
        rows = [self.row, {'title': 'Unscreened result', 'status': 'candidate', 'reason': '尚未筛选'},
                {'title': 'Excluded paper', 'status': 'excluded', 'reason': '不符合任务范围'}]
        result = self.verify(rows)
        self.assertEqual(result['status'], 'structural-pass', result)
        self.assertEqual(len(result['checked']), 1)

    def test_offline_catalog_uses_deployed_configuration(self):
        program = self.site/'06_方法与工具/工作台程序'
        for name in ('catalog.py', 'research.py'): shutil.copyfile(ROOT/'program'/name, program/name)
        (program/'data').mkdir()
        self.write('06_方法与工具/工作台程序/data/directions.json', [{'id': 'mine', 'name': '实际分类'}])
        with connect.catalog_source(self.site) as Catalog:
            self.assertEqual(Catalog(self.site, connect.EmptyStore()).snapshot()['directions'], ['实际分类'])
        self.refresh()
        snap = connect._parse_snapshot((self.site/audit.SNAPSHOT).read_text(encoding='utf-8'))
        self.assertEqual(snap['directions'], ['实际分类'])
        self.assertTrue(any('在线与离线分类' in e for e in self.verify()['errors']))


if __name__ == '__main__': unittest.main()
