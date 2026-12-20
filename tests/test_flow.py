from pathlib import Path
from tempfile import TemporaryDirectory
import io
import sys
import unittest
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import desk, flow, space, agents_bundle
from fastapi.testclient import TestClient
from app import create_app

class FlowTests(unittest.TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)/'演示'
        space.initialize(self.root,'blank')
        self.source='03_证据归档/a.txt'
        self.trials='03_证据归档/a.csv'
        space.put(self.root/self.source,'test evidence')
        self.sheet='sample_id,value\nA,1\nB,0\n'
        space.put(self.root/self.trials,self.sheet)

    def add(self,key,**kw):
        vals=dict(kind='experiment',source=self.source,title='rate '+key,status='checked',topic='pilot',observation='finding',
                  protocol='run',inputs='same',dataset_version='1',budget='1',split='dev',metric='rate',denominator='all',
                  trials=self.trials,n='2',reported='0.5',aggregate='rate')
        if kw.get('kind','experiment')!='experiment':vals.pop('trials')
        desk.update(self.root,{'revision':desk.read(self.root)['revision'],'card':dict(vals,id=key)|kw})

    def query(self,*args):
        return desk.query(self.root,*args)

    def test_paired_and_duplicate(self):
        self.add('A');self.add('B')
        self.assertEqual(self.query('compare','A','B')['difference_second_minus_first'],0)
        other='03_证据归档/b.csv'
        space.put(self.root/other,self.sheet.replace('A,1','Z,1'))
        self.add('B',trials=other)
        r=self.query('compare','A','B')
        self.assertTrue(r['raw_results_verified'])
        self.assertIsNone(r['difference_second_minus_first'])
        space.put(self.root/other,'sample_id,value\nA,1\nA,0\n')
        self.assertIn('trials-changed',self.query('ask','B')['alerts'])
        self.add('B',trials=other)
        self.assertFalse(self.query('audit','B')['verified'])
        self.add('B',n='3')
        self.assertFalse(self.query('audit','B')['verified'])
        self.add('B',reported='0.9')
        self.assertFalse(self.query('audit','B')['verified'])
        self.add('B',selection='best')
        self.assertFalse(self.query('compare','A','B')['matched'])
        self.assertIn('missing:seed',self.query('review','A','results')['gaps'])

    def test_original_view_and_paper_lifecycle(self):
        self.add('P',kind='paper')
        self.add('B',depends=['P'])
        with TestClient(create_app(self.root,test_mode=True)) as client:
            s=client.get('/api/bootstrap').json()
            self.assertEqual(s['activities'][0]['card'],'B')
            self.assertEqual(s['research']['experiments'][0]['topic_ids'],['pilot'])
            self.assertEqual(self.query('paper-preview','P')['affected'],['B'])
            self.add('P',kind='paper',status='withdrawn')
            s=client.get('/api/bootstrap').json()
            self.assertNotIn('finding',str(s['activities']))
            self.assertEqual(len(self.query('paper-history','P')['versions']),2)
            self.add('P',kind='paper')
            self.assertTrue(self.query('ask','B')['alerts'])
            self.assertIn('B',[v['id'] for v in self.query('resume','pilot')['pending']])
            self.assertNotIn('finding',str(self.query('handoff','B')))
            self.assertEqual(len(self.query('ask','P B')['matches']),2)

    def test_methods_and_discussion_policy(self):
        self.assertEqual(self.query('policy','discussion')['record'],'none')
        prefs={'discussion':'draft','save_policy':'progress','methods':'pilot,reuse','discipline':'engineering'}
        desk.update(self.root,{'revision':0,'profile':prefs})
        self.assertEqual(self.query('policy','discussion')['record'],'draft')
        self.assertEqual(self.query('policy','readonly')['record'],'none')
        self.assertFalse(self.query('policy','request')['execution_authorized'])
        with zipfile.ZipFile(io.BytesIO(agents_bundle.archive(self.root,prefs))) as z:
            rules=z.read('ResearchProject/AGENTS.md').decode()
            for k in ('pilot','reuse'):self.assertIn(flow.OPTIONS[k],rules)
            self.assertIn(flow.DISCIPLINES['engineering'],rules)
            self.assertNotIn(flow.OPTIONS['teach'],rules)
        with self.assertRaises(ValueError): desk.profile_values({'methods':'foreign'})
        with self.assertRaises(ValueError): desk.profile_values({'discipline':'invalid'})

    def test_recording_guard_and_deduplication(self):
        draft={'mode':'discussion','id':'draft-1','title':'Sampling','hypothesis':'Different sample counts'}
        with self.assertRaises(ValueError):desk.update(self.root,{'revision':0,'capture':draft})
        desk.update(self.root,{'revision':0,'profile':{'discussion':'draft','save_policy':'progress'}})
        desk.update(self.root,{'revision':1,'capture':draft})
        self.assertEqual(self.query('ask','draft-1')['status'],'draft')
        self.assertEqual(self.query('ask','draft-1')['unverified_hypothesis'],draft['hypothesis'])
        with self.assertRaises(ValueError):desk.update(self.root,{'revision':2,'capture':dict(draft,id='duplicate')})
        self.assertEqual(desk.read(self.root)['revision'],2)

    def test_coordination(self):
        output='03_证据归档/note.md'
        def task(mode,**extras):return flow.task(self.root,mode,dict(id='T1')|extras)
        task('assign',goal='verify',owner='lead',worker='reader',inputs=[self.source],outputs=[output],
             model='local',boundary='only this',limits='1 case',criteria=['rate'])
        def audit_files():
            return {f.relative_to(self.root):(space.hash_file(f),f.stat().st_mtime_ns) for f in self.root.rglob('*') if f.is_file()}
        before=audit_files()
        self.assertEqual(task('brief')['revision'],1)
        self.assertTrue(task('show')['versions_match'])
        self.assertEqual(self.query('ask','T1')['task']['state'],'assigned')
        self.assertEqual(before,audit_files())
        submission=dict(worker='reader',model_observed='unknown',checks='check',limits='one case',results={'rate':'PASS'})
        with self.assertRaises(ValueError):task('submit',revision=0,**submission)
        task('submit',revision=1,blocked=True,**(submission|{'results':{'rate':'NOT_RUN'}}))
        space.put(self.root/output,'first')
        task('submit',revision=2,**(submission|{'results':{'rate':'FAIL'}}))
        review=dict(reviewer='lead',reason='recalculated',verification='by hand',decision='accept')
        with self.assertRaises(ValueError):task('review',revision=3,**review)
        task('review',revision=3,**(review|{'decision':'rework'}))
        space.put(self.root/output,'fixed')
        task('submit',revision=4,**submission)
        with self.assertRaises(ValueError):task('review',revision=5,**(review|{'reviewer':'reader'}))
        accepted=task('review',revision=5,**review)
        self.assertEqual(accepted['state'],'accepted')
        self.assertEqual(len(accepted['rounds']),3)
        self.assertFalse(self.query('resume')['tasks'])
        self.assertEqual(self.query('resume','T1')['task']['state'],'accepted')
        self.assertEqual(self.query('deep','T1')['rounds'][-1]['decision'],'accept')
        space.put(self.root/output,'changed')
        self.assertFalse(task('show')['versions_match'])
        self.assertTrue(self.query('resume')['tasks'])
