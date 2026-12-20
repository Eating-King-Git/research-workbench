from pathlib import Path
from tempfile import TemporaryDirectory
import io
import json
import sys
import unittest
from unittest import mock
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
import desk
import space
from fastapi.testclient import TestClient
from app import create_app


class DeskTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.site = Path(temp.name)/'Test 空间'
        space.initialize(self.site, 'blank')
        self.file = self.site/'04_材料索引/inputs.txt'
        self.file.write_text('Original', encoding='utf8')

    def save(self, key, **changes):
        fields = dict(id=key, kind='question', title='Fictional test', source='04_材料索引/inputs.txt',
                      status='checked', observation='Sensitive finding '+key)
        desk.update(self.site, {'revision':desk.read(self.site)['revision'], 'card':{**fields, **changes}})

    def test_impact_and_restoring_a_source_require_downstream_review(self):
        self.save('p', kind='paper')
        self.save('d', depends=['p'], source='')
        self.save('q', depends=['d'], source='')
        self.save('l', links=['p'], source='00_阅读入口/近期文档.md')
        self.assertEqual(desk.query(self.site, 'impact','p')['affected'], ['d','q'])
        self.file.write_text('Changed', encoding='utf8')
        self.assertNotIn('Sensitive finding', json.dumps(desk.query(self.site, 'handoff','q')))
        self.assertEqual(desk.query(self.site,'ask','l')['alerts'], [])
        self.save('p',kind='paper',status='withdrawn')
        self.save('p',kind='paper')
        self.assertTrue(desk.query(self.site,'ask','q')['alerts'])
        self.assertEqual(len(desk.query(self.site,'history','p')['versions']),3)
        with self.assertRaises(ValueError):
            self.save('p',kind='paper',depends=['q'])
        with self.assertRaises(ValueError):
            self.save('q',depends=['d'])
        self.save('d', depends=['p'], source='')
        self.save('q', depends=['d'], source='')
        self.assertFalse(desk.query(self.site,'ask','q')['alerts'])

    def test_short_workspace_name_matches_long_name_for_state_and_sources(self):
        # GitHub Windows runners can supply an 8.3 alias for the temp folder.
        real = self.site.resolve()
        alias = real.parent / 'WORKBE~1'
        original = Path.resolve

        def expand(path, *args, **kwargs):
            if path.is_relative_to(alias):
                path = real / path.relative_to(alias)
            return original(path, *args, **kwargs)

        with mock.patch.object(Path, 'resolve', expand):
            self.assertEqual(desk.state_path(alias), desk.state_path(real))
            self.assertEqual(desk.file_hash(alias, '04_材料索引/inputs.txt'),
                             desk.file_hash(real, '04_材料索引/inputs.txt'))

    def test_linked_workspace_and_redirected_subfolders_still_rejected(self):
        root = self.site.resolve()
        with mock.patch.object(desk.publish, 'is_link', side_effect=lambda p: p == root):
            with self.assertRaises(ValueError):
                desk.state_path(root)
            with self.assertRaises(ValueError):
                desk.safe_path(root, '04_材料索引/inputs.txt')
        # A redirected child is invalid even when its destination is still inside the library.
        with mock.patch.object(desk.publish, 'site_path', return_value=root / 'different'):
            with self.assertRaises(ValueError):
                desk.state_path(root)
            with self.assertRaises(ValueError):
                desk.safe_path(root, '04_材料索引/inputs.txt')

    def test_compare_and_tools(self):
        common = dict(kind='experiment', protocol='same', metric='hits/total', inputs='same set',
                      dataset_version='v1', budget='10 minutes', denominator='all trials')
        self.save('a', split='dev', **common)
        self.save('b', split='test', **common)
        self.assertFalse(desk.query(self.site,'compare','a','b')['matched'])
        self.save('b', split='dev', **common)
        self.assertTrue(desk.query(self.site,'compare','a','b')['matched'])
        self.save('b', split='dev', **{**common, 'denominator':''})
        self.assertEqual(desk.query(self.site,'compare','a','b')['unmatched_or_missing'],['denominator'])
        self.save('b', split='dev', **common)
        self.save('script',kind='tool',usage='do not execute',verification='synthetic test')
        self.assertTrue(desk.query(self.site,'tool-check','script')['reusable'])
        self.file.write_text('Changed',encoding='utf8')
        stale = desk.query(self.site,'tool-check','script')
        self.assertFalse(stale['reusable'])
        self.assertNotIn('usage',stale)
        self.assertFalse(desk.query(self.site,'compare','a','b')['matched'])
        self.assertEqual(desk.query(self.site,'ask','Fictional')['status'],'choose')
        self.assertEqual(desk.query(self.site,'ask','NO-SUCH-ITEM')['status'],'no-match')

    def test_invalid_paths_stale_edits_and_draft(self):
        for path in ('../other', 'C:/windows', '.publish/lock', '07_个人记录/desk/workspace.json'):
            with self.assertRaises(ValueError):
                self.save('x',source=path)
        self.save('x',source='',status='draft')
        with self.assertRaises(ValueError):
            desk.update(self.site,{'revision':0,'profile':{'language':'lost'}})
        self.assertNotIn('Sensitive finding',json.dumps(desk.query(self.site,'handoff','x')))

    def test_profiles_and_exports_are_isolated(self):
        self.save('q')
        with TestClient(create_app(self.site,test_mode=True)) as client:
            headers={'X-Workbench-Token':client.get('/api/bootstrap').json()['token']}
            self.assertEqual(client.post('/api/desk/agents').status_code,403)
            self.assertTrue(client.get('/api/search',params={'q':'Sensitive finding'}).json()['total'])
            self.file.write_text('Revised', encoding='utf8')
            self.assertFalse(client.get('/api/search',params={'q':'Sensitive finding'}).json()['total'])
            payload={'revision':1,'profile':{'ui':'en','language':'日本語','categories':'Stats,微积分'}}
            self.assertEqual(client.put('/api/desk',json=payload,headers=headers).status_code,200)
            self.assertIn('微积分', client.get('/api/bootstrap').json()['directions'])
            for _ in range(2):
                offline = (self.site/space.REQUIRED[-1]).read_text(encoding='utf8').split('=',1)[1].strip().removesuffix(';')
                self.assertEqual(json.loads(offline)['directions'],client.get('/api/bootstrap').json()['directions'])
                self.assertNotIn('日本語',offline)
                space.sync(self.site)
            raw=client.post('/api/desk/agents',headers=headers).content
            with zipfile.ZipFile(io.BytesIO(raw)) as bundle:
                for f in ['AGENTS.md','GEMINI.md','CLAUDE.md','.cursor/rules/research.mdc',
                          '.agents/skills/research-flow/SKILL.md','CHAT.md']:
                    text=bundle.read('ResearchProject/'+f).decode()
                    self.assertIn('日本語',text)
                    self.assertNotIn('Sensitive finding',text)
            self.assertEqual(client.get('/site/07_个人记录/desk/workspace.json').status_code,403)
        self.assertEqual(desk.read(self.site)['profile']['ui'],'en')
