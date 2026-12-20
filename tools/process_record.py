"""A stable, linked process note per topic; never writes the topic itself."""
import json
from pathlib import Path

import publish


def save_process(root, manifest, dry_run=False, document=False):
    root = Path(root).resolve()
    topic_id = manifest['topic_id']
    expected_target = '01_工作接续/过程记录_' + topic_id + '.md'
    if document:expected_target=manifest['target']
    if not document and manifest['target'] != expected_target:
        raise publish.PublishError('过程记录 target 必须为 ' + expected_target)
    # Same lock, path checks, conflict check, renderer and rollback as publishing.
    # plan() produces other outputs, but only the first two (md/html) are used.
    def prepare():
        _, topics = publish.load_topics(root)
        if not document and topic_id not in topics:
            raise publish.PublishError('先确定一个已存在的所属主题，不能用过程记录隐式新建主题')
        if document and (topic_id in topics or any(t['target']==expected_target for t in topics.values())):
            raise publish.PublishError('普通文档不能覆盖已登记主题，请用主题更新模式')
        planned = publish.plan(root, manifest, 'documents' if document else 'process')
        index_path = publish.site_path(root, root / ('documents.json' if document else 'process.json'), '文档索引')
        index = json.loads(index_path.read_text(encoding='utf-8')) if index_path.exists() else {'schema_version': 1, 'topics': []}
        if not isinstance(index, dict) or not isinstance(index.get('topics'), list):
            raise publish.PublishError('process.json 格式无效，拒绝覆盖')
        entry = dict(planned['entry'], parent_target=None if document else topics[topic_id]['target'], kind='document' if document else 'process')
        by_id = {item['topic_id']: item for item in index['topics']}
        old = by_id.get(topic_id)
        if old:
            entry['published_at'] = old['published_at']
            if all(old.get(k) == entry.get(k) for k in entry if k not in ('published_at', 'updated_at')):
                entry['updated_at'] = old['updated_at']
        merged = publish.merge_topics(index, by_id, entry)
        state_path = publish.site_path(root, root / ('.publish/documents' if document else '.publish/process') / (topic_id + '.json'), '文档状态')
        outputs = planned['outputs'][:2] + [(state_path, publish.dump_json(entry)), (index_path, publish.dump_json(merged))]
        return planned, outputs

    planned, outputs = prepare()
    if dry_run:
        return {'status': 'checked', 'would_write': [p.relative_to(root).as_posix() for p, _ in outputs]}
    with publish.lock_site(root):
        publish.recover_if_needed(root, root / publish.META)
        planned, outputs = prepare()
        changed = [(p, data) for p, data in outputs if not p.exists() or p.read_bytes() != data]
        run_id = publish.write_outputs(root, changed) if changed else None
        result = {'status': 'published' if changed else 'unchanged', 'kind': 'document' if document else 'process',
                  'topic_id': topic_id, 'target': expected_target, 'body_sha256': planned['body_sha'],
                  'run_id': run_id, 'topic_updated': False, 'warnings': planned['warnings']}
        if run_id:
            receipt = publish.site_path(root, root / '.publish/receipts' / ('process_' + run_id + '.json'), '过程记录收据')
            publish.atomic_write(receipt, publish.dump_json(result))
        return result
