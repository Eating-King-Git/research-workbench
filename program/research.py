"""Read-only relationships between existing sources; personal notes stay in Store."""
from pathlib import Path
from urllib.parse import unquote, urlsplit
import hashlib, json, re

MAP_PATH = '01_工作接续/研究关联.json'


def public_json(root, relative, fallback):
    path = root / relative
    if not path.exists(): return fallback
    if not path.resolve().is_relative_to(root.resolve()):
        raise ValueError('关联配置不能指向科研目录外')
    return json.loads(path.read_text(encoding='utf-8-sig'))


def build_research(catalog):
    root = catalog.root
    config = public_json(root, MAP_PATH, {})
    topic_source = public_json(root, 'topics.json', {'topics': []})
    process_source = public_json(root, 'process.json', {'topics': []})
    by_path = {d['path']: d for d in catalog.docs.values()}
    doc_topics = {p: set() for p in by_path}
    topic_ids = {t['topic_id'] for t in topic_source['topics']}
    topics = []
    warnings = []

    def normalized(value, parent=''):
        if not isinstance(value, str): return None
        url = urlsplit(value)
        if url.scheme or url.netloc: return None
        text = unquote(url.path)
        if text.startswith('/site/'): text = text[6:]
        else: text = (Path(parent).parent / text).as_posix() if parent else text
        path = (root/text).resolve()
        if not path.is_relative_to(root.resolve()): return None
        relative = path.relative_to(root.resolve()).with_suffix('.md').as_posix()
        return relative if relative in by_path else None

    for t in topic_source['topics']:
        target = normalized(t.get('target'))
        if not target:
            warnings.append('主题正文不在目录中：'+t['topic_id']); continue
        tid = t['topic_id']
        doc_topics[target].add(tid)
        for source in t.get('sources', []):
            rel = normalized(source)
            if rel: doc_topics[rel].add(tid)
        # Published topic links connect existing reading cards without title guessing.
        for href in re.findall(r'\]\(([^\s)]+)', by_path[target]['text']):
            rel = normalized(href, target)
            if rel: doc_topics[rel].add(tid)
        topics.append({**{k:t.get(k) for k in ['topic_id','title','target','state','updated_at']},
                       'doc_id':by_path[target]['id']})
    for link in config.get('documents', []):
        path = normalized(link.get('path'))
        if not path: continue
        doc_topics[path].update(t for t in link.get('topic_ids', []) if t in topic_ids)
    for p in process_source.get('topics', []):
        path = normalized(p.get('target'))
        if path and p.get('topic_id') in topic_ids: doc_topics[path].add(p['topic_id'])

    papers = catalog.all_papers()
    paper_topics = {p['id']: set(doc_topics.get(normalized(p.get('card_path')), [])) for p in papers}
    for link in config.get('papers', []):
        if link.get('paper_id') in paper_topics:
            paper_topics[link['paper_id']].update(t for t in link.get('topic_ids', []) if t in topic_ids)

    experiments = []
    for item in config.get('experiments', []):
        path = normalized(item.get('report'))
        if not path:
            warnings.append('实验记录不在目录中：'+str(item.get('id'))); continue
        experiments.append({**item,'report':path,'doc_id':by_path[path]['id'],
                            'topic_ids':sorted(doc_topics[path] | set(item.get('topic_ids', [])))})
    for item in catalog.activities:
        path = normalized(item.get('report'))
        experiments.append({**item,'id':'legacy-'+str(item['id']), 'report':path,
                            'doc_id':by_path[path]['id'] if path else None,
                            'topic_ids':sorted(doc_topics.get(path, [])), 'historical':True})
    doc_experiments = {p:[] for p in by_path}
    for e in experiments:
        if e.get('report'):doc_experiments[e['report']].append(e['id'])
    for p in papers:
        rel = normalized(p.get('card_path'))
        if rel: doc_topics[rel].update(paper_topics[p['id']])
    return {'topics':topics,'doc_topics':{p:sorted(v) for p,v in doc_topics.items() if v},
            'reading_roles':{m['path']:m.get('reading_role','reference') for m in config.get('documents',[])},
            'paper_topics':{p:sorted(v) for p,v in paper_topics.items() if v},
            'experiments':experiments,'doc_experiments':doc_experiments,
            'focus_topic_ids':[t for t in config.get('focus_topic_ids', []) if t in topic_ids],
            'warnings':warnings}


def validate_project_refs(data, catalog):
    graph = build_research(catalog)
    choices = {'topic_ids':{x['topic_id'] for x in graph['topics']},
               'document_paths':{d['path'] for d in catalog.docs.values()}}
    for field, allowed in choices.items():
        if set(data.get(field, []))-allowed:raise ValueError('关联对象已不存在，请刷新后核对：'+field)
