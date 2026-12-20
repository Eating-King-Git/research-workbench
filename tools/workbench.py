"""User/agent entrypoint: one installed app, configurable independent spaces."""
from pathlib import Path
import argparse, hashlib, json, os, sys
import space
from agents_bundle import export_directory, project, skill_export
import desk
import publish

def link(root, target, topic, expected):
    import publish
    root = Path(root).resolve()
    path = publish.site_path(root, root / target, '资料关联')
    if not path.is_file() or path.suffix!='.md': raise ValueError('关联目标须为已有 Markdown 正文')
    if any(x.startswith(('.', '07_')) for x in path.relative_to(root).parts): raise ValueError('不能关联私人存储或隐藏路径')
    if topic not in {t['topic_id'] for t in space.read(root/'topics.json')['topics']}: raise ValueError('主题不存在')
    rel = path.relative_to(root).as_posix()
    mapping = root/'01_工作接续/研究关联.json'
    with publish.lock_site(root):
        publish.site_path(root,mapping,'关联清单')
        raw=mapping.read_bytes()
        if hashlib.sha256(raw).hexdigest()!=expected: raise ValueError('关联清单版本冲突，请重新读取')
        data=json.loads(raw)
        rows=data.setdefault('documents',[])
        row=next((r for r in rows if r['path']==rel),None)
        if row is None: row={'path':rel,'topic_ids':[]};rows.append(row)
        row['topic_ids']=sorted(set(row.get('topic_ids',[]))|{topic})
        space.put(mapping,data)
    space.sync(root)
    return {'status':'complete','path':rel,'topic':topic}


def main(argv=None):
    p=argparse.ArgumentParser(description='科研工作台：初始化、记录、接续、Skill 和完整备份')
    sub=p.add_subparsers(dest='action',required=True)
    q=sub.add_parser('init');q.add_argument('--site');q.add_argument('--mode',choices=['blank','demo'],default='blank');q.add_argument('--port',type=int,default=8767)
    sub.add_parser('info')
    sub.add_parser('check')
    q=sub.add_parser('check-library');q.add_argument('--capture-baseline',action='store_true');q.add_argument('--manifest');q.add_argument('--baseline')
    q=sub.add_parser('record');q.add_argument('--input',required=True);q.add_argument('--process',action='store_true');q.add_argument('--document',action='store_true');q.add_argument('--dry-run',action='store_true')
    q=sub.add_parser('context');q.add_argument('--topic',required=True);q.add_argument('--keywords',nargs='*',default=[]);q.add_argument('--max-chars',type=int,default=4000)
    q=sub.add_parser('link');q.add_argument('--path',required=True);q.add_argument('--topic',required=True);q.add_argument('--expected-sha256',required=True)
    q=sub.add_parser('paper');q.add_argument('--input',required=True);q.add_argument('--expected-sha256',required=True)
    q=sub.add_parser('sync')
    q=sub.add_parser('backup');q.add_argument('--output',required=True)
    q=sub.add_parser('restore');q.add_argument('--archive',required=True);q.add_argument('--target',required=True)
    q=sub.add_parser('skill');q.add_argument('--dest',required=True);q.add_argument('--name',default='research-flow');q.add_argument('--profile')
    q=sub.add_parser('desk')
    q.add_argument('mode', choices=['profile','list','ask','deep','handoff','impact','compare',
                                    'protocol','tools','tool-check','paper','history','review','save','capture','resume','audit','policy','paper-preview','paper-history'])
    q.add_argument('term', nargs='?', default='')
    q.add_argument('other', nargs='?', default='')
    q.add_argument('--input')
    q.add_argument('--limit', type=int, default=5)
    q=sub.add_parser('task')
    q.add_argument('operation',choices=['assign','submit','review','show','brief'])
    q.add_argument('key',nargs='?')
    q.add_argument('--input')
    q=sub.add_parser('agents')
    q.add_argument('--dest', required=True)
    args=p.parse_args(argv)
    cfg=space.config();root=space.site_path(cfg)
    if args.action=='init':
        if not 1024<=args.port<=65535: raise ValueError('端口须为 1024–65535')
        newroot=(space.ROOT/(args.site or cfg['site'])).resolve()
        if (space.ROOT/'workbench.json').exists(): space.require_stopped(root)
        result=space.initialize(newroot,args.mode)
        if result['status'] == 'existing-preserved':
            space.sync(newroot)
        relative=os.path.relpath(newroot,space.ROOT) if newroot.drive==space.ROOT.drive else str(newroot)
        space.put(space.ROOT/'workbench.json',{'schema_version':1,'site':relative,'port':args.port,'mode':space.read(newroot/space.MARKER)['mode']})
    elif args.action=='task':
        import flow
        if not (root/space.MARKER).is_file():raise ValueError('Initialize a workspace first')
        result=flow.task(root,args.operation,space.read(args.input) if args.input else {'id':args.key})
    elif args.action in ('desk','agents'):
        if not (root/space.MARKER).is_file():
            raise ValueError('Initialize your workspace first')
        if args.action=='agents':
            prefs=desk.read(root)['profile']
            path=export_directory(args.dest, lambda p: project(p, root, prefs))
            result={'status':'exported','project':str(path)}
        elif args.mode=='capture':
            if not args.input: raise ValueError('Missing --input')
            draft=space.read(args.input)
            if not isinstance(draft,dict) or set(draft)!={'capture','revision'}:raise ValueError('Need capture and revision')
            result=desk.update(root,draft)
        elif args.mode=='save':
            if not args.input: raise ValueError('Missing --input')
            result=desk.update(root, space.read(args.input))
        else:
            result=desk.query(root, args.mode, args.term, args.other, args.limit)
    elif args.action=='check-library':
        import check_library
        endpoint=root/'07_个人记录/.runtime/endpoint.json'
        port=space.read(endpoint)['port'] if endpoint.exists() else cfg['port']
        flags=['--capture-baseline'] if args.capture_baseline else []
        if args.manifest:flags+=['--manifest',str(Path(args.manifest).resolve())]
        if args.baseline:flags+=['--baseline',str(Path(args.baseline).resolve())]
        return check_library.run(['--site',str(root),'--base-url',f'http://127.0.0.1:{port}',*flags])
    elif args.action=='record':
        import record
        flags=[f for f,v in [('--process',args.process),('--document',args.document),('--dry-run',args.dry_run)] if v]
        return record.run(['--site',str(root),'--input',str(Path(args.input).resolve()),*flags])
    elif args.action=='context':
        import context
        return context.run(['--site',str(root),'--topic',args.topic,'--max-chars',str(args.max_chars),'--keywords',*args.keywords])
    elif args.action=='link': result=link(root,args.path,args.topic,args.expected_sha256)
    elif args.action=='paper':
        import publish
        from catalog import work_id
        from storage import validate, Store
        data=space.read(args.input)
        card=data.get('card_path','')
        meta={k:v for k,v in data.items() if k!='card_path'}
        validate('paper',meta)
        path=publish.site_path(root,root/card,'阅读卡')
        if path.suffix!='.md' or not path.is_file() or not path.with_suffix('.html').is_file(): raise ValueError('请先发布阅读卡正文和 HTML')
        if not path.is_relative_to(root/'05_文献阅读'): raise ValueError('阅读卡须放在 05_文献阅读 下')
        identity=work_id(data['url'])
        store=Store(root/'07_个人记录')
        if any(r['kind']=='paper' and r['id']==identity for r in store.all()):
            raise ValueError('此论文已通过网页收录；为避免重复，请使用现有条目和独立资料关联，或在迁移工具中合并')
        target=root/'05_文献阅读/文献元数据.json'
        with publish.lock_site(root):
            publish.site_path(root,target,'文献元数据')
            raw=target.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=args.expected_sha256: raise ValueError('文献元数据版本冲突')
            rows=json.loads(raw);data.update(work_id=identity,name=data.get('name') or data['title'],card_path=path.relative_to(root).as_posix())
            rows=[r for r in rows if (r.get('work_id') or work_id(r['url']))!=identity]+[data]
            space.put(target,rows)
        space.sync(root);result={'status':'complete','paper_id':identity,'card_path':data['card_path']}
    elif args.action=='sync': result=space.sync(root)
    elif args.action=='backup': result=space.backup(root,args.output)
    elif args.action=='restore': result=space.restore(args.archive,args.target)
    elif args.action=='skill': result=skill_export(args.dest,args.name,args.profile)
    elif args.action in ('info','check'):
        result={'status':'ready' if root.exists() else 'not-initialized','installation':str(space.ROOT),'site':str(root),'port':cfg['port'],
                'url':f"http://127.0.0.1:{cfg['port']}/app/",'version':(space.ROOT/'VERSION.txt').read_text().strip(),
                'mode':cfg['mode'],'python':str(space.ROOT/('.venv/Scripts/python.exe' if os.name=='nt' else '.venv/bin/python'))}
        if args.action=='check':
            from catalog import Catalog
            class EmptyStore:
                def all(self):return []
            missing=[x for x in space.REQUIRED if not (root/x).is_file()]
            if missing:raise ValueError('缺少初始化文件：'+str(missing))
            c=Catalog(root,EmptyStore());graph=c.research()
            if graph['warnings']:raise ValueError(str(graph['warnings']))
            result.update(documents=len(c.docs),topics=len(graph['topics']),checks=['基础结构','文献目录','主题关联'])
    print(json.dumps(result,ensure_ascii=False,indent=2));return 0


if __name__=='__main__':
    try:raise SystemExit(main())
    except (OSError,ValueError,RuntimeError,KeyError,publish.PublishError) as e:
        print(json.dumps({'status':'error','error':str(e)},ensure_ascii=False),file=sys.stderr);raise SystemExit(1)
