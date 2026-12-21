"""Exercise the actual ZIP, with fresh environments and a separate empty record store."""
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory
import argparse, contextlib, hashlib, http.client, json, os, socket, subprocess, sys, time, urllib.error, urllib.parse, urllib.request, zipfile

def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1', 0))
        return s.getsockname()[1]

def request(port, path, body=None, method=None, token=None):
    headers = {'Content-Type': 'application/json'}
    if token:
        headers['X-Workbench-Token'] = token
    req = urllib.request.Request(f'http://127.0.0.1:{port}/api' + path,
            data=json.dumps(body, ensure_ascii=False).encode() if body is not None else None,
            headers=headers, method=method)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(req, timeout=4) as response:
        return json.load(response)

def entry(root, action, port):
    env = {**os.environ, 'WORKBENCH_NO_PAUSE': '1', 'WORKBENCH_NO_BROWSER': '1',
           'WORKBENCH_PORT': str(port), 'PYTHONUTF8': '1'}
    labels = {'install': '首次安装', 'start': '启动工作台', 'stop': '停止工作台'}
    command = (['cmd', '/d', '/c', str(root / (labels[action] + '.cmd'))] if os.name == 'nt'
               else ['sh', str(root / 'workbench.sh'), action])
    env['WB_PYTHON'] = sys.executable
    result = subprocess.run(command,
                            env=env, capture_output=True, timeout=180)
    if result.returncode:
        raise RuntimeError(result.stdout.decode(errors='replace') + result.stderr.decode(errors='replace'))

def wait_stopped(port):
    for _ in range(40):
        try:
            request(port, '/health')
        except (urllib.error.URLError, ConnectionError, http.client.RemoteDisconnected, TimeoutError):
            return
        time.sleep(.15)
    raise AssertionError('Service failed to stop')

def cli(root, *args, success=True):
    result=subprocess.run([str(root/('.venv/Scripts/python.exe' if os.name=='nt' else '.venv/bin/python')),str(root/'tools/workbench.py'),*map(str,args)],
                          env={**os.environ,'PYTHONUTF8':'1'},capture_output=True,text=True,encoding='utf-8',timeout=90)
    if success and result.returncode:raise AssertionError(result.stdout+result.stderr)
    if not success:
        assert result.returncode!=0
        return result
    return json.loads(result.stdout)


def scenario(root, folder, name, body, target, **extra):
    folder.mkdir(parents=True,exist_ok=True)
    (folder/'body.md').write_text(body,encoding='utf-8')
    manifest=dict(topic_id=name,title=name,body='body.md',target=target,sources=['虚构发布验收'],expected_sha256=None,**extra)
    path=folder/'input.json';path.write_text(json.dumps(manifest,ensure_ascii=False),encoding='utf-8')
    return path


def verify_desk(root, port, work):
    token=request(port,'/bootstrap')['token']
    workspace=request(port, '/desk')
    assert any(c['id']=='Q1' for c in workspace['cards'])
    assert not workspace['cards'][0]['alerts']
    assert cli(root,'desk','ask','Q1')['observation']
    prefs={'language':'日本語','notes_language':'English','ui':'en','categories':'模型,Stats',
           'writing_style':'Concise','discipline':'ml','methods':'pilot,counter','save_policy':'progress','discussion':'draft','roles':'team','mode':'deep','layout':'paper,question,experiment'}
    request(port,'/desk',{'revision':workspace['revision'],'profile':prefs},'PUT',token)
    assert 'Stats' in request(port,'/bootstrap')['directions']
    for name in ['E1','E2']:
        payload={'revision':request(port,'/desk')['revision'], 'card':{
            'id':name, 'kind':'experiment','title':'Fictional comparison '+name,
            'depends':['Q1'],'status':'checked','protocol':'test-1','split':'pilot',
            'metric':'hits/total','inputs':'synthetic set','dataset_version':'v1',
            'budget':'10 minutes','denominator':'all attempts','observation':'Synthetic result'}}
        request(port,'/desk',payload,'PUT',token)
    assert cli(root,'desk','compare','E1','E2')['matched']
    assert cli(root,'desk','impact','Q1')['affected']==['E1','E2']
    assert cli(root,'desk','review','E1','results')['independent'] is False
    assert cli(root,'desk','handoff','E1')['language']=='日本語'
    assert '13　' in request(port,'/guide')['text']
    assert cli(root,'desk','policy','discussion')['record']=='draft'
    assert cli(root,'desk','policy','readonly')['record']=='none'
    assert cli(root,'desk','compare','E1','E2')['difference_second_minus_first'] is None
    result=cli(root,'desk','compare','Rank-A','Rank-B')
    assert result['raw_results_verified'] and result['difference_second_minus_first']==0.25
    graph=request(port,'/bootstrap')
    assert {'Rank-A','Rank-B','E1','E2'} <= {e['id'] for e in graph['activities']}
    assert any(e['id']=='Rank-A' and 'retrieval' in e['topic_ids'] for e in graph['research']['experiments'])
    def task(action,ok=True,**fields):
        path=work/(action+'.json')
        path.write_text(json.dumps({'id':'T-1',**fields},ensure_ascii=False),encoding='utf8')
        return cli(root,'task',action,'--input',path,success=ok)
    report='03_证据归档/demo-result.txt'
    sheet=task('assign',owner='lead',worker='reader',model='offline fixture',goal='Check rate',
               inputs=['03_证据归档/Rank-A.csv'],outputs=[report],criteria=['rate'],limits='4 cases',boundary='one report')
    assert sheet['revision']==1 and 'inputs' in cli(root,'task','brief','T-1')
    receipt={'worker':'reader','model_observed':'simulated','checks':'manual fixture','limits':'synthetic'}
    (root/'site'/report).write_text('check denominator',encoding='utf8')
    task('submit',revision=1,results={'rate':'FAIL'},**receipt)
    task('review',ok=False,reviewer='lead',decision='accept',revision=2,reason='unchecked',verification='none')
    task('review',reviewer='lead',decision='rework',revision=2,reason='include denominator')
    assert 'denominator' in cli(root,'task','brief','T-1')['feedback']
    (root/'site'/report).write_text('2/4',encoding='utf8')
    task('submit',revision=3,results={'rate':'PASS'},**receipt)
    accepted=task('review',reviewer='lead',decision='accept',revision=4,reason='verified',verification='2 of 4')
    assert accepted['state']=='accepted' and accepted['versions_match']
    assert cli(root,'desk','ask','T-1')['task']['state']=='accepted'
    capture=work/'idea.json'
    capture.write_text(json.dumps({'revision':request(port,'/desk')['revision'],'capture':{
        'mode':'discussion','id':'draft-01','topic':'retrieval','title':'Pilot design','hypothesis':'Question difficulty may matter'}}),encoding='utf8')
    assert cli(root,'desk','capture','--input',capture)['status']=='saved'
    assert cli(root,'desk','ask','draft-01')['status']=='draft'
    project=work/'ResearchProject'
    cli(root,'agents','--dest',project)
    cli(root,'agents','--dest',project,success=False)
    for file in ['AGENTS.md','CLAUDE.md','GEMINI.md','.cursor/rules/research.mdc',
                 '.agents/skills/research-flow/SKILL.md','CHAT.md']:
        text=(project/file).read_text(encoding='utf8')
        assert '日本語' in text and 'Synthetic result' not in text
    assert json.loads((project/'.agents/skills/research-flow/binding.json').read_bytes())['site']==str((root/'site').resolve())
    opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    for asset in ['desk/','desk/design.js','desk/desk.js','desk/desk.css','labels.js','recovery.js']:
        with opener.open(f'http://127.0.0.1:{port}/app/'+asset) as response:
            assert response.status==200 and response.read()
    print('PASS: research desk, EN UI, Japanese AI + English notes, categories, handoff, comparisons, review, AGENTS/Claude/Gemini/Cursor/Skill/chat exports.')


def verify(archive, keep=None):
    if not __debug__:
        raise RuntimeError('Run verification with assertions enabled')
    archive = archive.resolve()
    with zipfile.ZipFile(archive) as z:
        assert z.testzip() is None
        manifest = json.loads(z.read('ResearchWorkbench/MANIFEST.json'))
        expected = {'ResearchWorkbench/' + r['path'] for r in manifest['files']} | {'ResearchWorkbench/MANIFEST.json'}
        assert set(z.namelist()) == expected
        for name in z.namelist():
            p = PurePosixPath(name)
            assert not p.is_absolute() and '..' not in p.parts and '__pycache__' not in p.parts
            assert not any(x in p.parts for x in ['07_个人记录', '.venv', '.git'])
        for row in manifest['files']:
            raw = z.read('ResearchWorkbench/' + row['path'])
            assert len(raw) == row['bytes'] and hashlib.sha256(raw).hexdigest() == row['sha256']
        if keep:
            keep=Path(keep).resolve();keep.mkdir(parents=True,exist_ok=False)
        with (contextlib.nullcontext(str(keep)) if keep else TemporaryDirectory(prefix='workbench-验收 ')) as tmp:
            a = Path(tmp) / '解压 A/ResearchWorkbench'
            b = Path(tmp) / '空库 B/ResearchWorkbench'
            z.extractall(a.parent)
            z.extractall(b.parent)
            ports = [free_port(), free_port()]
            while ports[0] == ports[1]:
                ports[1] = free_port()
            running = []
            try:
                for root, port in zip([a, b], ports):
                    entry(root, 'install', port)
                    entry(root, 'start', port)
                    running.append((root, port))
                    boot = request(port, '/bootstrap')
                    assert boot['records'] == [] and len(boot['papers']) == 1
                p, q = ports
                boot = request(p, '/bootstrap'); token = boot['token']; paper = boot['papers'][0]
                assert request(p, '/index-status')['index_id'] == boot['index_id']
                generated = a / 'site/00_阅读入口/snapshot.js'
                generated.write_bytes(b'truncated')
                deadline = time.monotonic() + 35
                while not generated.read_bytes().startswith(b'window.WORKBENCH_SNAPSHOT='):
                    assert time.monotonic() < deadline, 'No automatic snapshot recovery'
                    time.sleep(0.5)
                assert paper['doc_id'].encode() in generated.read_bytes()
                doc = request(p, '/docs/' + paper['doc_id'])
                note = request(p, '/records/reading/' + paper['id'], {'data': {'status': '在读',
                       'understanding': '发布验收：公平比较', 'questions': '相同输入为何重要？'},
                       'expected_revision': 0, 'expected_hash': ''}, 'PUT', token)
                quote = '比较两种方法时，应使用相同的输入和评价标准。'
                annotation = {'doc_id': doc['id'], 'doc_title': '', 'doc_path': '', 'paper_id': '',
                    'quote': quote, 'prefix': '', 'suffix': '', 'start': 0, 'end': len(quote),
                    'section_id': doc['headings'][2]['id'], 'section_title': '公平比较',
                    'source_hash': doc['source_hash'], 'question': '发布验收：解释这一句',
                    'answer': '', 'understanding': '', 'status': '待讨论', 'archived': False}
                ann = request(p, '/annotations/ann-release', {'data': annotation, 'expected_revision': 0,
                              'expected_hash': ''}, 'PUT', token)
                excerpt = request(p, '/excerpts/excerpt-release', {'data': {'source':'/app/#/home','title':'Release sample','quote':'Sample quote','context':'Sample quote with full context','locator':'{}','question':'Explain this quote','answer':'','understanding':'','status':'待讨论'}, 'expected_revision':0,'expected_hash':''}, 'PUT', token)
                packet = request(p, '/discussion-packets', {'ids':['excerpt:excerpt-release']}, 'POST', token)
                discussion = request(p, '/records/discussion/'+packet['id'])
                assert 'Sample quote with full context' in packet['text']
                assert request(p, '/search?q=' + urllib.parse.quote('发布验收'))['total'] >= 2
                entry(a, 'stop', p); wait_stopped(p); entry(a, 'start', p)
                rows = request(p, '/bootstrap')['records']
                assert len(rows) == 4
                bundle = request(p, '/export')
                empty = request(q, '/bootstrap'); assert empty['records'] == []
                preview = request(q, '/import/preview', bundle, token=empty['token'])
                assert all(r['state'] == '新增' for r in preview['rows'])
                result = request(q, '/import/apply', {'preview_id': preview['preview_id'],
                        'selected': [r['key'] for r in preview['rows']]}, token=empty['token'])
                assert result['imported'] == 4
                assert list((b / 'site/07_个人记录/导入前备份').glob('*.json'))
                entry(b, 'stop', q); wait_stopped(q); entry(b, 'start', q)
                for record in [note, ann, excerpt, discussion]:
                    assert request(q, '/records/' + record['kind'] + '/' + record['id'])['data'] == record['data']
                # Complete 1.4 workflow, using only commands from the extracted ZIP.
                work=a/'_verification';site=a/'site'
                work.mkdir(exist_ok=True)
                library_before=work/'library-before.json'
                library_before.write_text(json.dumps(cli(a,'check-library','--capture-baseline'),ensure_ascii=False),encoding='utf-8')
                topic_manifest=scenario(a,work/'topic','release-topic','# 方法比较\n\n当前还不知道哪种方法更好。需要相同输入的对照。\n',
                                  '02_个人科研梳理/验收主题.md',state={'question':'怎样公平比较？','conclusions':'尚未开展实验。','unknowns':'效果待验证。','next_step':'阅读并设计对照。','evidence':'虚构案例','authorization':'仅演示'})
                before={str(x.relative_to(site)):hashlib.sha256(x.read_bytes()).hexdigest() for x in site.rglob('*') if x.is_file() and '.runtime' not in x.parts}
                assert cli(a,'record','--input',topic_manifest,'--dry-run')['status']=='checked-not-published'
                after={str(x.relative_to(site)):hashlib.sha256(x.read_bytes()).hexdigest() for x in site.rglob('*') if x.is_file() and '.runtime' not in x.parts}
                assert before==after
                result=cli(a,'record','--input',topic_manifest);assert result['status']=='complete'
                assert result['scope']=='document-publication-only' and result['library_registration']=='not-checked'
                assert result['url'].startswith(f'http://127.0.0.1:{p}/')
                topic_sha=hashlib.sha256((site/'topics.json').read_bytes()).hexdigest()
                process=scenario(a,work/'process','release-topic','# 中间问题\n\n还需要核对评价标准。\n','01_工作接续/过程记录_release-topic.md')
                assert cli(a,'record','--input',process,'--process')['status']=='complete'
                assert hashlib.sha256((site/'topics.json').read_bytes()).hexdigest()==topic_sha
                source=site/'04_材料索引/附件/虚构资料.txt';source.parent.mkdir(parents=True,exist_ok=True);source.write_text('虚构材料，不是真实论文。',encoding='utf-8')
                paper=scenario(a,work/'paper','release-paper','# 虚构阅读卡\n\n比较两种方法时，应使用相同的输入和评价标准。\n\n[附件](../../04_材料索引/附件/虚构资料.txt)\n',
                               '05_文献阅读/阅读卡/验收阅读卡.md')
                assert cli(a,'record','--input',paper,'--document')['status']=='complete'
                nested = '03_证据归档/示例/补充记录.md'
                note_input = scenario(a, work/'nested', 'nested-example', '# Example\n\nSample record.\n', nested)
                assert cli(a, 'record', '--input', note_input, '--document')['indexed_source']['path'] == nested
                mapping=site/'01_工作接续/研究关联.json'
                cli(a,'link','--path','05_文献阅读/阅读卡/验收阅读卡.md','--topic','release-topic','--expected-sha256',hashlib.sha256(mapping.read_bytes()).hexdigest())
                paper_info=work/'paper-info.json';paper_info.write_text(json.dumps({'title':'虚构验收论文','url':'https://example.org/release-paper','year':'2026','venue':'虚构验收资料','version':'演示 v1','card_path':'05_文献阅读/阅读卡/验收阅读卡.md'}),encoding='utf-8')
                registered=cli(a,'paper','--input',paper_info,'--expected-sha256',hashlib.sha256((site/'05_文献阅读/文献元数据.json').read_bytes()).hexdigest())
                request(p,'/reindex',{},token=request(p,'/bootstrap')['token'])
                refreshed=request(p,'/bootstrap');token=refreshed['token']
                assert len(refreshed['papers'])==2
                doc = next(d for d in refreshed['docs'] if d['path'] == nested)
                assert 'Sample record.' in request(p, '/docs/' + doc['id'])['text']
                project=request(p,'/records/project/release-project',{'data':{'title':'虚构对照项目','goal':'形成公平比较方案','status':'进行中','topic_ids':['release-topic'],'document_paths':['05_文献阅读/阅读卡/验收阅读卡.md']},'expected_revision':0,'expected_hash':''},'PUT',token)
                context=cli(a,'context','--topic','release-topic','--max-chars','4000')
                assert '相同输入' in json.dumps(context,ensure_ascii=False)
                assert cli(a,'check')['status']=='ready'
                library_manifest=work/'papers.json'
                library_row={'status':'included','title':'虚构验收论文','paper_id':registered['paper_id'],
                             'source_urls':['https://example.org/release-paper'],'card_path':'05_文献阅读/阅读卡/验收阅读卡.md',
                             'analysis':{'path':'05_文献阅读/阅读卡/验收阅读卡.html','sha256':hashlib.sha256((site/'05_文献阅读/阅读卡/验收阅读卡.md').read_bytes()).hexdigest()},
                             'attachments':['04_材料索引/附件/虚构资料.txt'],'topic_ids':['release-topic'],'project_ids':['release-project']}
                library_manifest.write_text(json.dumps({'papers':[library_row]},ensure_ascii=False),encoding='utf-8')
                checked=cli(a,'check-library','--manifest',library_manifest,'--baseline',library_before)
                assert checked['status']=='structural-pass' and checked['archive_complete'] is False
                bad_manifest=work/'missing-paper.json'
                bad_manifest.write_text(json.dumps({'papers':[{**library_row,'paper_id':'not-registered'}]}),encoding='utf-8')
                cli(a,'check-library','--manifest',bad_manifest,'--baseline',library_before,success=False)
                profile=work/'profile.json';profile.write_text(json.dumps({'save_policy':'用户明确要求才保存；说先讨论时不写入','writing_style':'简短说明依据'}),encoding='utf-8')
                cli(a,'skill','--dest',work/'generic-skill')
                cli(a,'skill','--dest',work/'my-research','--name','my-research','--profile',profile)
                assert json.loads((work/'my-research/binding.json').read_text(encoding='utf-8'))['installation']==str(a.resolve())
                assert (work/'my-research/references/customize.md').is_file()
                assert (work/'my-research/references/library-check.md').is_file()
                verify_desk(a, p, work)
                # Actual HTTP prose and navigation, not just files on disk.
                opener=urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(result['url']) as response: html=response.read().decode('utf-8')
                assert '当前还不知道' in html and 'global_notes.js' in html
                cli(a,'backup','--output',work/'must-not-backup-live.zip',success=False)
                entry(a,'stop',p);wait_stopped(p)
                archive_full=work/'完整资料库.zip';cli(a,'backup','--output',archive_full)
                restored=Path(tmp)/'完整恢复 C'
                cli(b,'restore','--archive',archive_full,'--target',restored)
                assert (restored/'04_材料索引/附件/虚构资料.txt').read_bytes()==source.read_bytes()
                entry(b,'stop',q);wait_stopped(q)
                cli(b,'init','--site',restored,'--port',q)
                entry(b,'start',q)
                restored_boot=request(q,'/bootstrap')
                assert any(d['path'] == nested for d in restored_boot['docs'])
                saved_desk=request(q,'/desk')
                assert saved_desk['profile']['language']=='日本語'
                assert cli(b,'task','show','T-1')['versions_match']
                assert cli(b,'desk','audit','Rank-B')['value']==0.75
                assert saved_desk['tasks'][0]['state']=='accepted'
                assert cli(b,'desk','handoff','E2')['card']['observation']=='Synthetic result'
                cli(b,'agents','--dest',work/'RestoredProject')
                assert str(restored.resolve())==json.loads((work/'RestoredProject/.agents/skills/research-flow/binding.json').read_bytes())['site']
                assert len(restored_boot['papers'])==2 and len(restored_boot['research']['topics'])==6
                assert request(q,'/records/project/release-project')['data']==project['data']
                for saved in [note,ann,excerpt,discussion]:assert request(q,'/records/'+saved['kind']+'/'+saved['id'])['data']==saved['data']
                assert cli(b,'check-library','--manifest',library_manifest,'--baseline',library_before)['status']=='structural-pass'
                entry(b,'stop',q);wait_stopped(q)
                # Reinstallation preserves the complete existing space.
                original=(restored/'02_个人科研梳理/验收主题.md').read_bytes()
                entry(b,'install',q)
                assert (restored/'02_个人科研梳理/验收主题.md').read_bytes()==original
                blank=Path(tmp)/'空白 D';cli(b,'init','--site',blank,'--mode','blank','--port',q)
                entry(b,'start',q)
                assert not request(q,'/desk')['cards']
                assert not request(q,'/desk')['profile']['language']
                empty=request(q,'/bootstrap');assert not empty['papers'] and not empty['research']['topics'] and not empty['records']
                print('PASS: clean ZIP, offline installs, save/restart/restore, topic/process, linked paper/project, library audit and missing-paper rejection, context, no-write preflight, generic/personalized skill, complete backup/restore, reinstall preservation, blank space.')
            finally:
                for root, port in running:
                    entry(root, 'stop', port)
                    wait_stopped(port)
    return {'status': 'passed', 'version': manifest['version'], 'files': len(expected),
            'zip_sha256': hashlib.sha256(archive.read_bytes()).hexdigest(), 'python': sys.version.split()[0],
            'artifacts':str(keep) if keep else None,'limits':[f'Local isolated installations on {sys.platform}','Skill 文件与绑定及工具闭环已验收；不等于所有 AI 助手的行为保证']}

if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('archive', type=Path);parser.add_argument('--keep',type=Path)
    args = parser.parse_args()
    result = verify(args.archive,args.keep)
    args.archive.with_suffix('.validation.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(json.dumps(result, indent=2))
