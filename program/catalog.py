from pathlib import Path
from markdown_it import MarkdownIt
from urllib.parse import quote, unquote, urlsplit, urlunsplit
import copy, hashlib, json, re, threading, time, uuid

BASE=Path(__file__).resolve().parent
SURVEY='05_文献阅读/阅读卡'
HOME='00_阅读入口'

def work_id(url):
    m=re.search(r'arxiv\.org/(?:abs|html|pdf)/(\d{4}\.\d{4,5})',url,re.I)
    if m: return 'arxiv-'+m[1].replace('.','-')
    p=urlsplit(url)
    normalized=urlunsplit((p.scheme.lower(),p.netloc.lower(),p.path.rstrip('/'),p.query,''))
    return 'paper-'+hashlib.sha256(normalized.encode()).hexdigest()[:20]

class Catalog:
    def __init__(self,root,store, *, allow_pending=False):
        self.root=Path(root).resolve(); self.store=store
        self.meta_path=self.root/'05_文献阅读/文献元数据.json'
        self.fallback=BASE/'data/papers.json'
        direction_source=BASE/'data/directions.json'
        directions=json.loads(direction_source.read_text(encoding='utf-8'))
        self.directions={d['id']:d['name'] for d in directions}
        self.md=MarkdownIt('commonmark',{'html':False,'linkify':False}).enable('table')
        self.last_check=0; self.signature=None
        self.lock=threading.RLock()
        try:
            self.ensure(force=True)
        except OSError:
            # Web requests can return 503 while a writer finishes during startup.
            # CLI builds and exports still require a complete initial catalog.
            if not allow_pending:
                raise

    def public_markdown(self, raw):
        # Resolve only relative, public paths. Do not traverse linked directories.
        if not isinstance(raw, str):
            return None
        rel = Path(raw)
        if rel.anchor or rel.suffix.lower() != '.md':
            return None
        current = self.root
        for part in rel.parts:
            if part.startswith(('.', '07_')) or ':' in part or '\x00' in part:
                return None
            current /= part
            if current.is_symlink() or current.is_junction():
                return None
        if current.is_file() and current.resolve().is_relative_to(self.root):
            return current
        return None

    def source_paths(self):
        paths=[]
        for folder in ['00_阅读入口','01_工作接续','02_个人科研梳理','06_方法与工具',SURVEY,'05_文献阅读']:
            paths.extend(p.relative_to(self.root).as_posix() for p in (self.root/folder).glob('*.md'))
        # Registered targets can live outside the flat browsing folders.
        # Do not recursively publish unrelated files from attachment directories.
        for name in ('topics.json', 'process.json', 'documents.json'):
            index = self.root / name
            if index.is_file() and not index.is_symlink():
                for row in json.loads(index.read_text(encoding='utf-8-sig'))['topics']:
                    paths.append(row.get('target'))
        source=self.meta_path if self.meta_path.exists() else self.fallback
        for paper in json.loads(source.read_text(encoding='utf-8')):
            raw=paper.get('card_path')
            if not raw:continue
            paths.append(str(Path(raw).with_suffix('.md')))
        return sorted({p for raw in paths if (p := self.public_markdown(raw))})

    def source_signature(self):
        if (self.root/'workbench-space.json').is_file():
            for name in ('topics.json','documents.json','process.json','05_文献阅读/文献元数据.json'):
                if not (self.root/name).is_file() or (self.root/name).is_symlink():
                    raise OSError('资料库登记不完整，暂缓更新目录')
        paths=self.source_paths()+[self.meta_path if self.meta_path.exists() else self.fallback,
                                   self.root/'01_工作接续/当前状态.json', self.root/'01_工作接续/实验索引.json']
        paths += [p for p in [self.root/'topics.json',self.root/'process.json',self.root/'documents.json',
                              self.root/'01_工作接续/研究关联.json'] if p.exists()]
        return tuple((str(p), st.st_mtime_ns, st.st_size) for p in paths for st in (p.stat(),))

    def ensure(self,force=False, *, probe=False):
        with self.lock:
            if not force and not probe and self.signature is not None and time.monotonic()-self.last_check<2:
                return
            self.last_check=float('-inf')
            try:
                sig=self.source_signature()
                if force or sig!=self.signature:
                    # Build privately. A failed or interrupted read must never publish half a catalog.
                    candidate=copy.copy(self)
                    candidate.reload()
                    if sig!=candidate.source_signature():
                        raise OSError('资料正在更新，请稍后重试')
                    candidate.signature=sig
                    candidate.generation=uuid.uuid4().hex
                    self.__dict__=candidate.__dict__
            except (ValueError, KeyError, TypeError, AttributeError, AssertionError) as exc:
                raise OSError('索引来源暂时无法读取，请检查登记和原件') from exc
            self.last_check=time.monotonic()

    def view(self):
        with self.lock:
            self.ensure(probe=True)
            return copy.copy(self)

    def status_for(self,rel):
        if rel.startswith(SURVEY): return '通用示例','论文卡'
        if '当前状态' in rel: return '当前有效','当前任务'
        if rel.startswith('06_') or rel.startswith('00_'): return '使用指南','学习资料'
        return '本地资料','资料记录'

    def render(self,path):
        text=path.read_text(encoding='utf-8-sig')
        tokens=self.md.parse(text)
        headings=[]; used={}; current='概览'; anchor='top'; chunks=[]; lines=[]
        def flush():
            if lines: chunks.append({'heading':current,'anchor':anchor,'text':'\n'.join(lines)})
        for i,t in enumerate(tokens):
            if t.type=='heading_open':
                flush(); lines=[]
                title=tokens[i+1].content
                slug='s-'+hashlib.sha256(title.encode()).hexdigest()[:12]
                used[slug]=used.get(slug,0)+1
                anchor=slug+('-'+str(used[slug]) if used[slug]>1 else '')
                current=title; t.attrSet('id',anchor)
                headings.append({'text':title,'id':anchor,'level':int(t.tag[1])})
            if t.type=='inline':
                # Index visible prose rather than Markdown URLs and formatting.
                lines.append(''.join('\n' if c.type in ('softbreak','hardbreak') else c.content if c.type in ('text','code_inline','image') else '' for c in t.children or []))
                for child in t.children or []:
                    attr='href' if child.type=='link_open' else ('src' if child.type=='image' else None)
                    if not attr: continue
                    href=child.attrGet(attr) or ''
                    if href and not urlsplit(href).scheme and not href.startswith('#'):
                        raw,_,frag=href.partition('#')
                        target=(path.parent/unquote(raw)).resolve()
                        if target.is_relative_to(self.root): child.attrSet(attr,'/site/'+quote(target.relative_to(self.root).as_posix())+('#'+frag if frag else ''))
                    if child.type=='link_open': child.attrSet('target','_blank'); child.attrSet('rel','noopener noreferrer')
            elif t.type in ('fence','code_block'): lines.append(t.content)
        flush()
        return text,self.md.renderer.render(tokens,self.md.options,{}),headings,chunks

    def reload(self):
        src=self.meta_path if self.meta_path.exists() else self.fallback
        original=json.loads(src.read_text(encoding='utf-8'))
        self.papers=[]
        for p in original:
            self.papers.append({
                'id':p.get('work_id') or work_id(p['url']), 'legacy_id':p.get('legacy_id',p.get('id')),
                **{k:p.get(k,'') for k in ['name','title','year','venue','url','version','card_path','depth','code_status','data','cost','problem','code']},
                'directions':[self.directions.get(x,x) for x in p.get('directions',[])],
            })
        assert len({p['id'] for p in self.papers})==len(self.papers)
        self.state=json.loads((self.root/'01_工作接续/当前状态.json').read_text(encoding='utf-8'))
        self.activities=json.loads((self.root/'01_工作接续/实验索引.json').read_text(encoding='utf-8'))
        self.docs={}; self.chunks=[]
        document_index=self.root/'documents.json'
        registered_documents={d.get('target') for d in json.loads(document_index.read_text(encoding='utf-8')).get('topics',[])} if document_index.exists() else set()
        paper_by_path={Path(p['card_path']).with_suffix('.md').as_posix():p for p in self.papers}
        for path in self.source_paths():
            rel=path.relative_to(self.root).as_posix()
            text,html,headings,chunks=self.render(path)
            key='doc-'+hashlib.sha256(rel.encode()).hexdigest()[:16]
            status,kind=self.status_for(rel)
            if rel in registered_documents: status,kind='持续维护','项目与独立文档'
            paper=paper_by_path.get(rel)
            title=headings[0]['text'] if headings else path.stem
            updated=time.strftime('%Y-%m-%d',time.localtime(path.stat().st_mtime))
            doc={'id':key,'title':title,'path':rel,'status':status,'kind':kind,'updated':updated,'paper_id':paper['id'] if paper else None,'headings':headings,'html':html,'text':text,'source_hash':hashlib.sha256(text.encode()).hexdigest()}
            self.docs[key]=doc
            if paper: paper['doc_id']=key
            for c in chunks:
                self.chunks.append({**{k:doc[k] for k in ['id','title','status','kind','updated','paper_id']},**c})
        self.indexed_at=time.strftime('%Y-%m-%d %H:%M:%S')

    def all_papers(self):
        if self.signature is None: self.ensure()
        extras=[]
        for r in self.store.all():
            if r['kind']=='paper':
                d=r['data']; extras.append({**d,'id':r['id'],'name':d.get('name') or d['title'],'legacy_id':'新增','depth':'待核实','code_status':'待核实','data':'待核实','cost':'待核实','card_path':'','doc_id':None,'code':''})
        return self.papers+extras

    def search(self,q,scope='curated'):
        self.ensure()
        terms=q.casefold().split()
        if not terms: return {'results':[],'total':0,'indexed_at':self.indexed_at}
        candidates=[]
        if scope=='archive':
            archive_index = self.root/'04_材料索引/材料索引.json'
            raw = json.loads(archive_index.read_text(encoding='utf-8')) if archive_index.is_file() else []
            for r in raw:
                text=' '.join(str(r.get(k,'')) for k in ['relative_source','source','category','status'])
                if all(t in text.casefold() for t in terms):
                    candidates.append({'title':r.get('relative_source') or r.get('source'),'heading':r.get('category',''),'text':text,'anchor':'','url':'/site/'+quote(r['archive']) if r.get('archive') else None,'status':'历史清单快照','kind':'材料路径','updated':r.get('updated','')})
        else:
            chunks=self.chunks.copy()
            if (self.root/'07_个人记录/desk/workspace.json').exists():
                import desk
                for item in desk.snapshot(self.root)['cards']:
                    text = '' if item['alerts'] else '\n'.join(item[k] for k in ('observation','limits','next'))
                    chunks.append({'id':None,'paper_id':None,'url':'/app/desk/#card/'+quote(item['id']),
                                   'title':item['id']+' · '+item['title'],'heading':item['topic'],
                                   'text':text,'status':'待复核' if item['alerts'] else '已核对',
                                   'kind':'研究卡片','updated':item['updated'][:10]})
            for r in self.store.all():
                if r['kind']=='project':
                    d=r['data']
                    chunks.append({'id':None,'paper_id':None,'url':'#/project/'+r['id'],'title':d['title'],'heading':'项目方案与进展','text':'\n'.join(d.get(k,'') for k in ['goal','requirements','plan','progress','decisions','deliverables','next_step']),'anchor':'','status':d.get('status','待明确'),'kind':'项目','updated':r['updated_at'][:10]})
                if r['kind']=='excerpt' and r['data'].get('status')!='已收起':
                    d=r['data']
                    chunks.append({'id':None,'paper_id':None,'url':d['source'],'title':d['title'],
                                   'heading':'选文批注','text':'\n'.join(d.get(k,'') for k in ('quote','question','answer','understanding')),
                                   'status':d['status'],'kind':'全站批注','updated':r['updated_at'][:10]})
                if r['kind']=='annotation' and not r['data'].get('archived'):
                    d=r['data'];doc=self.docs.get(d['doc_id'])
                    chunks.append({'id':d['doc_id'],'paper_id':d.get('paper_id'),'url':'#/doc/'+d['doc_id']+'?annotation='+r['id'],'title':d['doc_title']+' · 原文批注','heading':d.get('section_title','原文批注'),'text':'\n'.join(d.get(k,'') for k in ['quote','question','answer','understanding']),'anchor':'','status':d['status'],'kind':'原文批注','updated':r['updated_at'][:10]})
                if r['kind']=='task':
                    d=r['data']
                    chunks.append({'id':None,'paper_id':None,'url':'#/home','title':d.get('title') or '当前产物','heading':'当前产物与完成标准','text':'\n'.join(str(d.get(k,'')) for k in ['reason','criteria','status']),'anchor':'','status':'个人记录','kind':'当前产物','updated':r['updated_at'][:10]})
                if r['kind']=='paper':
                    d=r['data']
                    chunks.append({'id':None,'paper_id':r['id'],'title':d['title'],'heading':'收录信息','text':'\n'.join(str(d.get(k,'')) for k in ['problem','version','year','url','directions']),'anchor':'','status':'待核实','kind':'新增文献','updated':r['updated_at'][:10]})
                if r['kind']=='reading':
                    p=next((p for p in self.all_papers() if p['id']==r['id']),None)
                    if p:
                        chunks.append({'id':p.get('doc_id'),'paper_id':p['id'],'title':p['name']+' · 我的记录','heading':'我的理解与疑问','text':'\n'.join(str(r['data'].get(k,'')) for k in ['understanding','questions','next_step','location']),'anchor':'notes','status':'个人记录','kind':'我的记录','updated':r['updated_at'][:10]})
            for c in chunks:
                hay=(c['title']+' '+c['heading']+' '+c['text']).casefold()
                if all(t in hay for t in terms):
                    score=sum((15 if t in c['title'].casefold() else 0)+(6 if t in c['heading'].casefold() else 0)+min(hay.count(t),8) for t in terms)
                    if c['status'] in ['当前有效','当前汇总','已停止']: score+=25
                    candidates.append({**c,'score':score})
            candidates.sort(key=lambda c:(-c['score'],c['title']))
        total=len(candidates)
        for c in candidates[:80]:
            t=c['text']; indexes=[t.casefold().find(term) for term in terms]; idx=min((x for x in indexes if x>=0),default=0)
            start=max(0,idx-65); c['snippet']=('…' if start else '')+t[start:start+240]+('…' if len(t)>start+240 else '')
            c.pop('text',None)
        return {'results':candidates[:80],'total':total,'indexed_at':self.indexed_at}

    def snapshot(self):
        return {'papers':self.papers,'state':self.state,'activities':self.activities,'docs':self.docs,'chunks':self.chunks,'indexed_at':self.indexed_at,'directions':list(self.directions.values()),'research':self.research()}

    def research(self):
        from research import build_research
        return build_research(self)
