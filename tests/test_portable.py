import contextlib, hashlib, io, json, sys, tempfile, unittest, zipfile
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import space, record, workbench


class PortableTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.base=Path(self.tmp.name);self.site=self.base/'空白 space'
        space.initialize(self.site,'blank')

    def publish(self, text, *, process=False, expected=None):
        body=self.base/'body.md';body.write_text(text,encoding='utf-8')
        data={'topic_id':'comparison','title':'方法比较','body':body.name,
              'target':'01_工作接续/过程记录_comparison.md' if process else '02_个人科研梳理/比较.md',
              'sources':['虚构测试'],'expected_sha256':expected}
        manifest=self.base/'manifest.json';space.put(manifest,data)
        with contextlib.redirect_stdout(io.StringIO()) as out:
            code=record.run(['--site',str(self.site),'--input',str(manifest)]+(['--process'] if process else []))
        self.assertEqual(code,0,out.getvalue());return json.loads(out.getvalue())

    def document(self, target, key='sample', expected=None):
        body = self.base / 'nested.md'
        body.write_bytes(b'\xef\xbb\xbf# Sample\r\n\r\nNested publication\r\n')
        manifest = self.base / 'input.json'
        space.put(manifest, dict(topic_id=key, title='Example', target=target,
                                 body=body.name, expected_sha256=expected, sources=['Synthetic']))
        with contextlib.redirect_stdout(io.StringIO()) as out:
            rc = record.run(['--site', str(self.site), '--input', str(manifest), '--document'])
        return rc, json.loads(out.getvalue())

    def watch(self, site, checks=4):
        from catalog import Catalog
        from unittest.mock import Mock
        stop = Mock()
        stop.wait.side_effect = [False] * checks + [True]
        # Exercise the production path resolver, including Windows short temp paths.
        configured = site.parent / '..' / site.parent.name / site.name
        with patch.object(space, 'config', return_value={'site': str(configured)}):
            self.assertEqual(space.site_path(), site.resolve())
            space.watch_index(Catalog(self.site, Mock()), stop, interval=0)

    def test_generated_files_recover_only_in_configured_space(self):
        self.publish('# Synthetic content')
        path = self.site / space.REQUIRED[-1]
        saved = path.read_bytes()
        source = self.site / '02_个人科研梳理/比较.md'
        original = source.read_bytes()
        path.write_bytes(b'invalid')
        self.watch(self.base / 'different')
        self.watch(self.site, checks=1)
        self.assertEqual(path.read_bytes(), b'invalid')
        self.watch(self.site)
        self.assertIn(b'Synthetic content', path.read_bytes())
        stamp = path.stat().st_mtime_ns
        self.watch(self.site)
        self.assertEqual(stamp, path.stat().st_mtime_ns)
        self.assertEqual(original, source.read_bytes())
        path.unlink()
        (self.site / space.REQUIRED[0]).unlink()
        self.watch(self.site)
        self.assertTrue(all((self.site / rel).is_file() for rel in space.REQUIRED))
        source.write_text('# Replacement body', encoding='utf-8')
        path.write_bytes(saved)
        self.watch(self.site)
        self.assertIn(b'Replacement body', path.read_bytes())
        self.assertEqual(source.read_text(encoding='utf-8'), '# Replacement body')

    def test_automatic_repair_preserves_journal_and_missing_sources(self):
        self.publish('# Original body')
        snapshot = self.site / space.REQUIRED[-1]
        before = snapshot.read_bytes()
        source = self.site / '02_个人科研梳理/比较.md'
        source.write_text('# Pending edit', encoding='utf-8')
        journal = self.site / '.publish/journal.json'
        journal.write_bytes(b'pending')
        self.watch(self.site)
        self.assertEqual(snapshot.read_bytes(), before)
        self.assertEqual(journal.read_bytes(), b'pending')
        journal.unlink()
        source.unlink()
        self.watch(self.site)
        self.assertEqual(snapshot.read_bytes(), before)
        self.assertFalse(source.exists())

    def test_nested_publications_and_reindex(self):
        paths = ['03_证据归档/sample/notes.md', '05_文献阅读/subgroup/card.md']
        for i, target in enumerate(paths):
            rc, result = self.document(target, 'example-' + str(i))
            self.assertEqual(rc, 0, result)
            self.assertEqual(result['indexed_source']['path'], target)
        snapshot = self.site / space.REQUIRED[-1]
        snapshot.write_text('window.WORKBENCH_SNAPSHOT={};', encoding='utf8')
        space.sync(self.site)
        docs = record.connect_existing._parse_snapshot(snapshot.read_text(encoding='utf8'))['docs']
        for target in paths:
            self.assertEqual(sum(doc['path'] == target for doc in docs.values()), 1)

    def test_private_unregistered_and_hidden_paths_excluded(self):
        from catalog import Catalog
        names = ['07_个人记录/private.md', '03_证据归档/.hidden/other.md',
                 '03_证据归档/07_private/x.md', '03_证据归档/sample/extra.md']
        for name in names:
            (self.site/name).parent.mkdir(parents=True, exist_ok=True)
            (self.site/name).write_text('private', encoding='utf8')
        space.put(self.site/'documents.json', {'topics':[{'target':p} for p in names[:-1] + ['../outside.md']]})
        view = Catalog(self.site, None)
        self.assertFalse(set(names) & {doc['path'] for doc in view.docs.values()})

    def test_reference_without_body_is_incomplete(self):
        target = '03_证据归档/experiment/summary.md'
        original = space.write_snapshot
        def broken(path, data):
            data['docs'] = {}
            data['references'] = [target]
            original(path, data)
        with patch.object(space, 'write_snapshot', broken):
            rc, result = self.document(target)
        self.assertEqual((rc, result['status'], result['published']), (1, 'incomplete', True))

    def test_conflicts_and_replay(self):
        target = '03_证据归档/test/report.md'
        rc, first = self.document(target)
        self.assertEqual(rc, 0, first)
        self.assertEqual(self.document('05_文献阅读/sub/other.md', 'other')[0], 0)
        before = (self.site/'documents.json').read_bytes()
        self.assertEqual(self.document(target, 'alias', first['body_sha256'])[0], 1)
        self.assertEqual(self.document(target, expected='0'*64)[1]['status'], 'blocked-before-publish')
        self.assertEqual(self.document(target, expected=first['body_sha256'])[0], 0)
        self.assertEqual(before, (self.site/'documents.json').read_bytes())

    def test_other_configured_space_rejected(self):
        with patch.object(space, 'ROOT', self.base):
            space.put(self.base/'workbench.json', dict(schema_version=1,site=self.site.name,port=8767,mode='blank'))
            space.require_configured_site(self.site)
            with self.assertRaises(ValueError):
                space.require_configured_site(self.base/'different')

    def test_blank_demo_and_repeat_init_preserve_user_content(self):
        self.assertEqual(space.read(self.site/'05_文献阅读/文献元数据.json'),[])
        demo=self.base/'demo';space.initialize(demo,'demo')
        self.assertEqual(len(space.read(demo/'topics.json')['topics']),5)
        self.assertEqual(len(space.read(demo/'05_文献阅读/文献元数据.json')),1)
        (demo/'用户.txt').write_text('keep',encoding='utf-8')
        before=space.inventory(demo);space.initialize(demo,'blank')
        self.assertEqual(before,space.inventory(demo))

    def test_failed_init_does_not_leave_partial_library(self):
        target=self.base/'failed'
        with patch.object(space,'sync',side_effect=OSError('disk')):
            with self.assertRaises(OSError):space.initialize(target)
        self.assertFalse(target.exists())

    def test_existing_unrecognized_directory_refused(self):
        old=self.base/'old';old.mkdir();(old/'mine.txt').write_text('private')
        with self.assertRaises(ValueError):space.initialize(old,'demo')
        self.assertEqual(list(old.iterdir()),[old/'mine.txt'])

    def test_topic_process_and_configured_link(self):
        with patch.object(space,'config',return_value={'port':19876}):
            result=self.publish('# 问题\n\n需要保持输入一致。')
        self.assertTrue(result['url'].startswith('http://127.0.0.1:19876/'))
        before=(self.site/'topics.json').read_bytes()
        self.publish('# 中间问题\n\n尚未形成结论。',process=True)
        self.assertEqual(before,(self.site/'topics.json').read_bytes())
        recent=(self.site/'recent.html').read_text(encoding='utf-8')
        self.assertIn('过程记录',recent);self.assertIn('comparison',recent)
        before_body=(self.site/'02_个人科研梳理/比较.md').read_bytes()
        self.publish('# 问题\n\n加入新的依据。',expected=hashlib.sha256(before_body).hexdigest())
        self.assertTrue(any(p.read_bytes()==before_body for p in (self.site/'.publish/history/comparison').glob('*.md')))

    def test_complete_backup_restore_and_bad_checksum(self):
        self.publish('# 问题\n\n明确依据。')
        attachment=self.site/'04_材料索引/附件/data.bin';attachment.parent.mkdir();attachment.write_bytes(bytes(range(255)))
        space.put(self.site/'07_个人记录/private.json',{'note':'私人记录测试'})
        archive=self.base/'full.zip';space.backup(self.site,archive)
        dest=self.base/'restored';space.restore(archive,dest)
        self.assertEqual(space.inventory(self.site),space.inventory(dest))
        with self.assertRaises(ValueError):space.restore(archive,dest)
        corrupt=self.base/'bad.zip'
        with zipfile.ZipFile(archive) as src,zipfile.ZipFile(corrupt,'w') as dst:
            for name in src.namelist():dst.writestr(name,b'broken' if name.endswith('data.bin') else src.read(name))
        with self.assertRaises(ValueError):space.restore(corrupt,self.base/'bad-target')
        self.assertFalse((self.base/'bad-target').exists())

    def test_link_conflict_preserves_mapping(self):
        self.publish('# 问题\n\n确定问题。')
        path=self.site/'02_个人科研梳理/材料.md';path.write_text('# 资料',encoding='utf-8')
        mapping=self.site/'01_工作接续/研究关联.json';raw=mapping.read_bytes()
        with self.assertRaises(ValueError):workbench.link(self.site,path.relative_to(self.site).as_posix(),'comparison','bad')
        self.assertEqual(raw,mapping.read_bytes())
        workbench.link(self.site,path.relative_to(self.site).as_posix(),'comparison',hashlib.sha256(raw).hexdigest())
        self.assertEqual(space.read(mapping)['documents'][0]['topic_ids'],['comparison'])

    def test_link_normalizes_root_before_comparing_paths(self):
        self.publish('# Question\n\nA basis for comparison.')
        paper=self.site/'02_个人科研梳理/material.md';paper.write_text('# Material',encoding='utf-8')
        mapping=self.site/'01_工作接续/研究关联.json'
        before=mapping.read_bytes()
        # A relative/Windows short-form root and the resolved target identify
        # the same directory. Compare canonical paths on both sides.
        with contextlib.chdir(self.base):
            result=workbench.link(Path(self.site.name),paper.relative_to(self.site).as_posix(),'comparison',hashlib.sha256(before).hexdigest())
        self.assertEqual(result['status'],'complete')
        self.assertEqual(space.read(mapping)['documents'][0]['path'],paper.relative_to(self.site).as_posix())

    def test_personalized_skill_and_no_overwrite(self):
        profile=self.base/'profile.json';space.put(profile,{'save_policy':'用户明确要求才保存','writing_style':'简短说明依据'})
        dest=self.base/'my-flow';workbench.skill_export(dest,'my-flow',profile)
        self.assertIn('name: my-flow',(dest/'SKILL.md').read_text(encoding='utf-8'))
        self.assertEqual(space.read(dest/'profile.json')['save_policy'],'用户明确要求才保存')
        self.assertTrue((dest/'references/operations.md').is_file())
        before=space.inventory(dest)
        with self.assertRaises(ValueError):workbench.skill_export(dest)
        self.assertEqual(before,space.inventory(dest))


if __name__=='__main__':unittest.main()
