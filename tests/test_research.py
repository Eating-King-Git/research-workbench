from pathlib import Path
import json, shutil, sys, tempfile, unittest
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'program'))
from fastapi.testclient import TestClient
from app import create_app


class ResearchTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.site=Path(self.temp.name)/'site';shutil.copytree(ROOT/'examples/site',self.site)
        self.card='05_文献阅读/阅读卡/示例阅读卡.md'
        (self.site/'02_个人科研梳理').mkdir()
        self.report='02_个人科研梳理/比较记录.md'
        (self.site/self.report).write_text('# 比较记录\n\n尚无效果结论。\n',encoding='utf-8')
        self.topic='02_个人科研梳理/研究主题.md'
        (self.site/self.topic).write_text('# 研究主题\n\n[阅读卡](../05_文献阅读/阅读卡/示例阅读卡.md)\n',encoding='utf-8')
        self.write('topics.json',{'topics':[{'topic_id':'fair-comparison','title':'怎样公平比较','target':self.topic,'state':{'question':'是否保持相同输入？'},'sources':[self.report],'updated_at':'2026-12-02'}]})
        self.write('01_工作接续/研究关联.json',{'experiments':[{'id':'comparison','name':'比较记录','report':self.report}],'focus_topic_ids':['fair-comparison']})
        self.app=create_app(self.site,test_mode=True);self.client=TestClient(self.app);self.addCleanup(self.client.close)
        self.boot=self.client.get('/api/bootstrap').json()
        self.headers={'X-Workbench-Token':self.boot['token'],'Origin':'http://testserver'}
    def write(self,path,value):
        (self.site/path).write_text(json.dumps(value,ensure_ascii=False),encoding='utf-8')
    def payload(self):
        return {'data':{'title':'导师项目（测试）','goal':'比较方案','status':'进行中','topic_ids':['fair-comparison'],'document_paths':[self.report]},'expected_revision':0,'expected_hash':''}
    def test_bidirectional_paper_document_experiment_connections(self):
        graph=self.boot['research'];paper=self.boot['papers'][0]
        self.assertEqual(graph['paper_topics'][paper['id']],['fair-comparison'])
        self.assertEqual(graph['doc_topics'][self.card],['fair-comparison'])
        self.assertEqual(graph['doc_topics'][self.report],['fair-comparison'])
        self.assertEqual(graph['experiments'][0]['topic_ids'],['fair-comparison'])
        self.assertEqual(graph['doc_experiments'][self.report],['comparison'])
    def test_project_roundtrip_conflict_and_export(self):
        payload=self.payload();path='/api/records/project/project-test'
        saved=self.client.put(path,json=payload,headers=self.headers)
        self.assertEqual(saved.status_code,200,saved.text)
        self.assertEqual(self.client.put(path,json=payload,headers=self.headers).status_code,409)
        self.assertEqual(self.client.get(path).json()['data'],payload['data'])
        exported=self.client.get('/api/export').json()
        self.assertTrue(any(r['kind']=='project' and r['data']==payload['data'] for r in exported['records']))
        self.assertTrue(any(r['kind']=='项目' for r in self.client.get('/api/search?q=比较方案').json()['results']))
    def test_reject_missing_links_and_unknown_fields_without_writing(self):
        payload=self.payload();payload['data']['document_paths']=['../../outside.md']
        self.assertEqual(self.client.put('/api/records/project/project-test',json=payload,headers=self.headers).status_code,400)
        payload=self.payload();payload['data']['injected']=True
        self.assertEqual(self.client.put('/api/records/project/project-test',json=payload,headers=self.headers).status_code,400)
        self.assertEqual(self.app.state.store.all(),[])
    def test_new_published_source_links_are_read_without_manual_mapping(self):
        raw=json.loads((self.site/'topics.json').read_text(encoding='utf-8'))
        raw['topics'][0]['sources'].append('06_方法与工具/使用指南.md')
        self.write('topics.json',raw)
        self.app.state.catalog.ensure(force=True)
        self.assertIn('fair-comparison',self.client.get('/api/bootstrap').json()['research']['doc_topics']['06_方法与工具/使用指南.md'])
    def test_offline_snapshot_contains_relations_but_no_private_projects(self):
        self.client.put('/api/records/project/project-test',json=self.payload(),headers=self.headers)
        snapshot=self.app.state.catalog.snapshot()
        self.assertIn('research',snapshot)
        self.assertNotIn('导师项目（测试）',json.dumps(snapshot,ensure_ascii=False))
    def test_document_registration_refreshes_existing_catalog(self):
        self.write('documents.json',{'topics':[{'topic_id':'project-plan','target':self.report}]})
        self.app.state.catalog.last_check=0
        self.app.state.catalog.ensure()
        doc=next(d for d in self.app.state.catalog.docs.values() if d['path']==self.report)
        self.assertEqual((doc['status'],doc['kind']),('持续维护','项目与独立文档'))

if __name__=='__main__':unittest.main()
