"""Fictional teaching examples, only for new demonstration workspaces."""
from pathlib import Path
import io
import contextlib
import tempfile
import space

def populate(root):
    import desk, record
    topics=[
      ('team-reading','协作阅读','三人一起读论文，怎样发现分歧？','三位读者独立标记同一句话。两人把它看作实验结论，另一人认为它只描述了假设。回到原文，查找支持判断的数字和适用条件。','找到原文中的实验表，逐项核对。'),
      ('coating','材料表征','涂层变厚，重复测量会更稳定吗？','同一片样品上的三个测点共享制备条件。先按样品和批次分组，再决定怎样统计。','补上批次编号和仪器校准记录。'),
      ('beams','工程仿真','网格加密后，位移还会变化吗？','固定几何、载荷和约束，在同一位置读取位移。先核对单位，再讨论网格是否足够细。','比较三档网格，并记录求解误差。'),
      ('retrieval','文献检索','换个检索顺序能找到更多文献吗？','用同一组检索问题对比两个排序方案，超时也计入总数。下方的四个虚构样本用于练习复算。','增加独立的问题集。')]
    with tempfile.TemporaryDirectory() as tmp:
        for key,name,title,body,nxt in topics:
            doc=Path(tmp)/'body.md'
            doc.write_text('# '+title+'\n\n## 思路\n\n'+body+'\n\n## 下一步\n\n'+nxt+'\n\n虚构示例，仅供演示。',encoding='utf8')
            spec=dict(topic_id=key,title=name,body=doc.name,target='02_个人科研梳理/'+name+'.md',
                      expected_sha256=None,sources=['虚构演示'],state=dict(question=title,conclusions=body,
                      unknowns='仅作教学演示',next_step=nxt,evidence='示例设计',authorization='不授权执行'))
            f=Path(tmp)/'demo.json'
            space.put(f,spec)
            with contextlib.redirect_stdout(io.StringIO()):
                if record.run(['--site',str(root),'--input',str(f)]):raise ValueError('Demo topic failed')
            desk.update(root,dict(revision=desk.read(root)['revision'],card=dict(id=key,kind='question',
                topic=key,title=title,observation=body,next=nxt,limits='教学示例，无真实研究结果。',
                source=spec['target'],locator='思路',status='checked')))
    for key,values in [('Rank-A',[1,0,1,0]),('Rank-B',[1,1,1,0])]:
        path='03_证据归档/'+key+'.csv'
        space.put(root/path,'sample_id,value\n'+''.join('q%d,%d\n'%(i+1,v) for i,v in enumerate(values)))
        desk.update(root,dict(revision=desk.read(root)['revision'],card=dict(id=key,kind='experiment',
            topic='retrieval',title='模拟检索 · 排序 '+key[-1],observation='四个问题中命中 %d 个。'%sum(values),
            protocol='固定问题与候选文献',inputs='q1–q4',dataset_version='demo-1',budget='60 s',metric='hits / total',
            seed='固定顺序',selection='固定参数',unit='检索问题',run_version='v1',exposure='development',
            split='pilot',denominator='含超时',n='4',reported=str(sum(values)/4),aggregate='rate',trials=path,
            limits='数据为虚构，不能用于科研结论。',depends=['retrieval'],status='checked')))
    desk.update(root,dict(revision=desk.read(root)['revision'],profile={'focus':'team-reading','cover':'group'}))
