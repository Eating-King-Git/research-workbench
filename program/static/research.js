'use strict';
const Research=(()=>{
  let env,projectBase;
  const configure=x=>{env=x;};
  const data=()=>env.data;
  const graph=()=>data().research||{topics:[],doc_topics:{},paper_topics:{},experiments:[],focus_topic_ids:[]};
  const esc=x=>env.esc(x);
  const projects=()=>data().records.filter(r=>r.kind==='project');
  const topicIds=(kind,id)=>kind==='paper'?(graph().paper_topics[id]||[]):(graph().doc_topics[id]||[]);
  const unique=values=>[...new Set(values)];
  const topicLink=t=>`<a href="#/topic/${esc(t.topic_id)}">${esc(t.title)}</a>`;
  const docLink=d=>`<a href="${env.docLink(d.path)}">${esc(d.title)}</a>`;
  const empty=text=>`<p class="muted">${esc(text)}</p>`;
  const paragraphs=text=>`<p class="research-text">${esc(text||'尚未记录')}</p>`;
  function docsFor(ids,paths=[]){
    const priority={start:0,reference:2,navigation:3,history:4};
    const rank=d=>d.path.includes('过程记录_')?1:(priority[graph().reading_roles?.[d.path]]??2);
    return data().docs.filter(d=>paths.includes(d.path)||(graph().doc_topics[d.path]||[]).some(x=>ids.includes(x))).sort((a,b)=>rank(a)-rank(b));
  }
  function papersFor(ids,paths=[]){const direct=data().docs.filter(d=>paths.includes(d.path)).map(d=>d.paper_id);return data().papers.filter(p=>direct.includes(p.id)||(graph().paper_topics[p.id]||[]).some(x=>ids.includes(x)));}
  function notesFor(ids,paths=[]){
    const docs=docsFor(ids,paths),docIds=docs.map(d=>d.id),docPaths=docs.map(d=>d.path),papers=papersFor(ids,paths).map(p=>p.id);
    return data().records.filter(r=>{
      if(r.data.archived||r.data.status==='已收起')return false;
      if(r.kind==='reading')return papers.includes(r.id)&&['understanding','questions','next_step','location'].some(k=>r.data[k]);
      if(r.kind==='annotation')return docIds.includes(r.data.doc_id)||papers.includes(r.data.paper_id);
      if(r.kind==='excerpt'){
        let source;try{source=new URL(r.data.source,location.origin);}catch{return false;}
        const route=source.hash.split('?')[0];
        if(route.startsWith('#/paper/'))return papers.includes(route.slice(8));
        if(route.startsWith('#/doc/'))return docIds.includes(route.slice(6));
        const path=String(r.data.source_path||decodeURIComponent(source.pathname.replace(/^\/site\//,''))).replaceAll('\\','/').replace(/\.html$/,'.md');
        return docPaths.some(p=>path===p||path.endsWith('/'+p));
      }
      return false;
    }).sort((a,b)=>b.updated_at.localeCompare(a.updated_at));
  }
  function notesList(notes){
    return notes.length?notes.map(r=>{
      const d=r.data;let href='#/notebook';
      if(r.kind==='reading')href='#/paper/'+r.id+'?section=notes';
      if(r.kind==='annotation')href='#/doc/'+d.doc_id+'?annotation='+r.id;
      if(r.kind==='excerpt'){
        try{const source=new URL(d.source,location.origin);if(source.origin===location.origin)href=source.pathname+source.search+source.hash;}catch{}
      }
      return `<article class="searchresult"><a href="${esc(href)}">${esc(d.doc_title||d.title||data().papers.find(p=>p.id===r.id)?.name||'阅读记录')}</a>${paragraphs(d.questions||d.question||d.understanding)}<small class="meta">${esc(d.status||'待讨论')} · ${esc(r.updated_at.slice(0,10))}</small></article>`;
    }).join(''):empty('这里会自动汇总关联文献和资料上的笔记与批注，不需要复制一份。');
  }
  function experimentList(items){
    return items.length?items.map(e=>`<article class="searchresult"><h3>${e.card?`<a href="/app/desk/#card/${encodeURIComponent(e.card)}">${esc(e.card)} · ${esc(e.name)}</a>`:e.doc_id?`<a href="#/doc/${esc(e.doc_id)}">${esc(e.name)}</a>`:esc(e.name)}</h3>${e.historical?'<span class="badge history">历史摘要</span>':''}${paragraphs(e.summary||e.result||'打开原记录查看实验依据和结果。')}${e.boundary?`<p class="meta">${esc(e.boundary)}</p>`:''}<div class="row">${(e.topic_ids||[]).map(id=>graph().topics.find(t=>t.topic_id===id)).filter(Boolean).map(topicLink).join(' · ')}</div></article>`).join(''):empty('尚无已关联的实验记录。计划不会自动显示为已完成实验。');
  }
  function related(kind,id){
    const ids=topicIds(kind,id);
    const path=kind==='paper'?data().papers.find(p=>p.id===id)?.card_path?.replace(/\.html$/,'.md'):id;
    const ps=projects().filter(r=>(r.data.topic_ids||[]).some(x=>ids.includes(x))||(r.data.document_paths||[]).includes(path));
    if(!ids.length&&!ps.length)return '';
    return `<section class="panel related-context"><strong>这份资料关联到</strong><div class="linklist">${ids.map(x=>graph().topics.find(t=>t.topic_id===x)).filter(Boolean).map(topicLink).join('')}${ps.map(p=>`<a href="#/project/${esc(p.id)}">项目：${esc(p.data.title)}</a>`).join('')}</div></section>`;
  }
  function topics(){return `<h1>研究主题</h1><p class="subtitle">先看正在解决的问题，再进入文献、记录与证据。</p><div class="grid two">${graph().topics.map(t=>`<section class="panel"><h2>${topicLink(t)}</h2>${paragraphs(t.state?.question)}<p class="meta">记录更新 ${esc(t.updated_at?.slice(0,10)||'未知')}</p></section>`).join('')||empty('还没有登记主题。')}</div>`;}
  function topic(id){
    const t=graph().topics.find(t=>t.topic_id===id);if(!t)throw Error('主题不存在，请回到主题列表。');
    const docs=docsFor([id]).filter(d=>d.id!==t.doc_id),papers=papersFor([id]),notes=notesFor([id]);
    const exps=graph().experiments.filter(e=>(e.topic_ids||[]).includes(id));
    const ps=projects().filter(p=>(p.data.topic_ids||[]).includes(id));
    return `<a href="#/topics">研究主题</a><h1>${esc(t.title)}</h1><p class="subtitle">${esc(t.state?.question||'')}</p><section class="panel hero"><h2>当前认识</h2>${paragraphs(t.state?.conclusions)}<h3>还不知道什么</h3>${paragraphs(t.state?.unknowns)}<h3>下一步</h3>${paragraphs(t.state?.next_step)}<a class="button" href="#/doc/${esc(t.doc_id)}">阅读主线正文</a><p class="meta">这是 ${esc(t.updated_at?.slice(0,10)||'已保存')} 的记录；实验运行状态请以对应原记录为准。</p></section>
    ${ps.length?`<section class="panel"><h2>关联项目</h2>${ps.map(p=>`<p><a href="#/project/${esc(p.id)}">${esc(p.data.title)}</a></p>`).join('')}</section>`:''}
    <section class="panel"><h2>相关文献 <span class="meta">${papers.length} 篇</span></h2><div class="linklist">${papers.map(p=>`<a href="#/paper/${esc(p.id)}">${esc(p.name)}</a>`).join('')||empty('还没有关联已收录文献。')}</div><a href="#/library">打开原文献库</a></section>
    <section class="panel" id="notes"><h2>笔记与待讨论问题 <span class="meta">${notes.length} 条</span></h2>${notesList(notes)}</section>
    <section class="panel"><h2>实验与证据</h2>${experimentList(exps)}</section>
    <section class="panel"><h2>阅读材料与过程记录</h2><div class="linklist">${docs.slice(0,8).map(docLink).join('')}</div>${docs.length>8?`<details><summary>查看其余 ${docs.length-8} 份关联资料</summary><div class="linklist">${docs.slice(8).map(docLink).join('')}</div></details>`:''}</section>`;
  }
  function projectList(){return `<div class="row between"><div><h1>项目</h1><p class="subtitle">一个实际项目一张卡，把给导师的方案、反馈、进展和交付放在一起。</p></div><a class="button" href="#/project/new">新建项目</a></div><div class="grid two">${projects().map(p=>`<section class="panel"><span class="badge">${esc(p.data.status)}</span><h2><a href="#/project/${esc(p.id)}">${esc(p.data.title)}</a></h2>${paragraphs(p.data.goal)}<p><strong>下一步：</strong>${esc(p.data.next_step||'尚未确定')}</p></section>`).join('')||'<section class="panel"><h2>建立第一个项目</h2><p>先填项目名称和要完成什么，其他信息可以逐步补充。已有方案直接关联，不必搬文件。</p><a href="#/project/new">填写项目概况</a></section>'}</div>`;}
  const fields=[['owner','导师或对接人'],['goal','项目目标'],['requirements','需求与范围'],['plan','给导师的方案'],['progress','当前进展与问题'],['decisions','反馈与决定'],['deliverables','交付内容与完成标准'],['next_step','下一步']];
  function project(id,edit=false){
    const r=id==='new'?{id:'project-'+crypto.randomUUID(),revision:0,hash:'',data:{status:'待明确'}}:projects().find(p=>p.id===id);
    if(!r)throw Error('项目不存在，请回到项目列表。');
    const d=r.data;projectBase=r;
    if(edit||id==='new')return `<a href="#/projects">项目</a><h1>${id==='new'?'新建项目':'编辑项目'}</h1><p class="subtitle">名称必填。先写清眼前任务，尚未确定的内容可以留空。</p><form id="project-form" class="panel"><label class="field">项目名称<input name="title" maxlength="200" required value="${esc(d.title)}"></label><label class="field">状态<select name="status">${['待明确','进行中','暂停','已完成'].map(x=>`<option ${d.status===x?'selected':''}>${x}</option>`).join('')}</select></label>${fields.map(([key,label])=>`<label class="field">${label}<textarea name="${key}" rows="${key==='owner'?1:3}" maxlength="30000">${esc(d[key])}</textarea></label>`).join('')}<label class="field">关联研究主题（可多选）<select name="topic_ids" multiple size="5">${graph().topics.map(t=>`<option value="${esc(t.topic_id)}" ${(d.topic_ids||[]).includes(t.topic_id)?'selected':''}>${esc(t.title)}</option>`).join('')}</select></label><label class="field">关联已有方案、汇报或其他资料（可多选）<select name="document_paths" multiple size="7">${data().docs.map(doc=>`<option value="${esc(doc.path)}" ${(d.document_paths||[]).includes(doc.path)?'selected':''}>${esc(doc.title)}</option>`).join('')}</select></label><p class="meta">主题中的文献、笔记和实验会一起关联过来；原件保持原位置。</p><button ${env.online?'':'disabled'}>保存项目</button><span id="project-status" role="status"></span></form>`;
    const ids=d.topic_ids||[],paths=d.document_paths||[],notes=notesFor(ids,paths);
    return `<a href="#/projects">项目</a><div class="row between"><h1>${esc(d.title)}</h1><a class="button secondary" href="#/project/${esc(id)}?edit=1">编辑项目</a></div><p class="meta">${esc(d.status)} · ${esc(d.owner||'尚未填写对接人')}</p>${fields.filter(([key])=>key!=='owner'&&(d[key]||['goal','plan','next_step'].includes(key))).map(([key,label])=>`<section class="panel"><h2>${label}</h2>${paragraphs(d[key])}</section>`).join('')}<section class="panel"><h2>相关研究主题</h2><div class="linklist">${graph().topics.filter(t=>ids.includes(t.topic_id)).map(topicLink).join('')||empty('尚未关联主题。')}</div></section><section class="panel"><h2>项目资料</h2><div class="linklist">${data().docs.filter(doc=>paths.includes(doc.path)).map(docLink).join('')||empty('可在编辑项目时关联已有方案、汇报和成果。')}</div></section><section class="panel"><h2>相关文献</h2><div class="linklist">${papersFor(ids,paths).map(p=>`<a href="#/paper/${esc(p.id)}">${esc(p.name)}</a>`).join('')||empty('关联研究主题后，这里会显示其文献。')}</div></section><section class="panel"><h2>相关笔记与问题</h2>${notesList(notes)}</section><section class="panel"><h2>实验与证据</h2>${experimentList(graph().experiments.filter(e=>(e.topic_ids||[]).some(t=>ids.includes(t))||paths.includes(e.report)))}</section>`;
  }
  function homePanel(){
    const focus=graph().focus_topic_ids.length?graph().focus_topic_ids:graph().topics.slice(0,3).map(t=>t.topic_id);
    if(!focus.length)return '';
    return `<section class="panel hero"><div class="row between"><h2>从研究主线继续</h2><a href="#/topics">全部主题</a></div>${focus.map(id=>graph().topics.find(t=>t.topic_id===id)).filter(Boolean).map(t=>`<article class="searchresult"><h3>${topicLink(t)}</h3><p>${esc(t.state?.question||'')}</p><p class="muted">下一步：${esc(t.state?.next_step||'尚未确定')}</p></article>`).join('')}</section><div class="grid two"><section class="panel"><h2>项目</h2>${projects().slice(0,3).map(p=>`<p><a href="#/project/${esc(p.id)}">${esc(p.data.title)}</a> · ${esc(p.data.status)}</p>`).join('')||empty('给导师的方案、需求和交付可以放进项目。')}<a href="#/projects">进入项目</a></section><section class="panel"><h2>近期文档</h2><p>继续查看最近整理的正文与过程记录。</p><a href="${env.siteUrl('00_阅读入口/近期文档.html')}">打开近期文档</a><p><a href="#/notebook">查看我的笔记与批注</a></p></section></div>`;
  }
  function evidence(){return `<h1>实验与证据</h1><p class="subtitle">从研究问题进入原始报告；历史摘要保留原来的结论范围。</p><section class="panel">${experimentList(graph().experiments)}</section>`;}
  document.addEventListener('input',e=>{if(e.target.closest('#project-form'))env?.dirty(true);});
  document.addEventListener('submit',async e=>{
    if(e.target.id!=='project-form')return;
    e.preventDefault();const form=e.target,button=form.querySelector('button');button.disabled=true;
    const out=document.getElementById('project-status');out.textContent='正在保存…';
    const values=new FormData(form),payload=Object.fromEntries(values);
    payload.topic_ids=values.getAll('topic_ids');payload.document_paths=values.getAll('document_paths');
    try{await env.save(projectBase.id,payload,projectBase);env.dirty(false);await env.reload();location.hash='/project/'+projectBase.id;}
    catch(error){out.textContent=error.message+' 草稿仍保留。';if(error.status===409){out.textContent+=' 请复制草稿后刷新、比较新版本再保存。';}}
    finally{button.disabled=false;}
  });
  return {configure,homePanel,topics,topic,projectList,project,related,evidence,notesFor};
})();
