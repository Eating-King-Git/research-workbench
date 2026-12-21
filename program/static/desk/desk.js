'use strict';
const $ = s => document.querySelector(s);
const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
let guideText='',data, boot, lang, dirty=false, noticeTimer, filter='', keyword='', topic='';
const t = (zh,en) => lang==='en' ? en : zh;
const kinds = {question:['研究问题','Questions'],experiment:['实验','Experiments'],paper:['论文依据','Papers'],tool:['脚本','Tools'],decision:['决定','Decisions']};
const states = {draft:['草稿','Draft'],checked:['已核对','Checked'],withdrawn:['已停用','Withdrawn']};
const opt = (id,label,val) => `<option value="${esc(id)}" ${id===val?'selected':''}>${esc(label)}</option>`;
const kindName = k => t(...kinds[k]);
const label = c => c.status==='checked' && c.alerts.length ? t('待复核','Review needed') : t(...states[c.status]);
const status = c => `<span class="tag ${c.alerts.length?'warn':''}">${label(c)}</span>`;
const cardLink = id => `<a href="#card/${encodeURIComponent(id)}">${esc(id)}</a>`;
const refList = ids => ids.map(cardLink).join(' · ') || '—';
const src = c => {
  if(!c.source) return refList(c.depends);
  const doc=boot.docs.find(d=>d.path===c.source);
  const href=doc?'/app/#/doc/'+doc.id:'/site/'+c.source.split('/').map(encodeURIComponent).join('/');
  return `<a href="${esc(href)}">${esc(doc?.title || c.source)}</a> ${esc(c.locator)}`;
};
function notify(msg){
  const n=$('#notice');n.hidden=false;n.textContent=msg;
  clearTimeout(noticeTimer);noticeTimer=setTimeout(()=>n.hidden=true,4500);
}
async function api(path,method='GET',body){
  const r=await fetch('/api/'+path,{method,...(method==='GET'?{signal:AbortSignal.timeout(20000)}:{}),headers:method==='GET'?{}:{'X-Workbench-Token':boot.token,'Content-Type':'application/json'},body:body?JSON.stringify(body):undefined});
  if(!r.ok){const e=await r.json();throw Error(e.error||e.detail||r.statusText);}
  return path.endsWith('/agents') ? r.blob() : r.json();
}
const query = (mode,term,other='') => api('desk/query?'+new URLSearchParams({mode,term,other}));
async function reload(){
  [boot,data]=await Promise.all([api('bootstrap'),api('desk')]);
  if(!guideText)guideText=(await api('guide')).text;
  lang=data.profile.ui;
  document.documentElement.lang=lang;
  window.setWorkbenchLocale(lang);
}

const moduleLabels={
 counter:['寻找反例','Look for counterexamples'],reuse:['优先复用已验证代码','Reuse verified code'],pilot:['先做小规模验证','Start with a pilot'],
 teach:['用实例讲解','Teach by example'],review:['逐条审查论文主张','Check manuscript claims'],pair:['按授权独立复核','Separate review when authorized']
};
const topicName=id=>boot.research.topics.find(t=>t.topic_id===id)?.title||id;
const symbol={question:'ask',paper:'paper',experiment:'exp',decision:'note',tool:'tool'};
const uri=encodeURIComponent;
function header(page,c){
 const nav=[['#desk','home','研究首页','Home'],['#index','ask','研究问题','Questions'],['#experiments','exp','实验与证据','Experiments'],['/app/#/library','paper','文献库','Library'],['/app/#/notebook','note','我的笔记','Notes'],['#changes','history','历史与更正','History'],['#team','group','协作任务','Agent tasks']];
 const links=[['#guide','paper','科研使用经验','Field notes'],['#settings','tool','偏好与 AI','Settings & AI']];
 const active=c?'#index':page==='topic'?'#desk':'#'+(page||'desk');
 const draw=list=>list.map(([url,i,z,e])=>`<a class="navitem" ${active===url?'aria-current="page"':''} href="${url}">${ico(i)}${t(z,e)}</a>`).join('');
 const topics=boot.research.topics;
 const chooser=`<div class="navlist">${draw(nav)}</div><div class="sep"></div><div class="subhead">${t('研究主题','Research topics')}</div><div class="projects">
 <a class="nameproj" href="/app/#/topics">${ico('layer')}${t('全部主题','All topics')}</a>
 ${topics.slice(0,5).map((r,i)=>`<a class="nameproj" href="#topic/${uri(r.topic_id)}" aria-pressed="${page==='topic'&&topic===r.topic_id}"><span class="dot" style="--dot:${['#94e1c1','#e4bf78','#9abdda','#c3aadf','#dfacaf'][i]}"></span>${esc(r.title)}</a>`).join('')}</div>`;
 $('#nav').innerHTML=chooser;
 $('#foot').innerHTML=draw(links)+`<div class="sep"></div><div class="stamp">${t('本机资料','Local library')} · ${boot.version}</div>`;
 $('#compact').innerHTML=chooser+draw([['#new','note','新建卡片','New card'],...links]);
 $('#compact').classList.remove('open');
 $('#menu').innerHTML=ico('menu');
 $('#menu').setAttribute('aria-expanded','false');
 $('#brand').innerHTML=logo+t('科研工作台','Workbench');
 const current=[...nav,...links].find(x=>x[0]===active);
 $('#crumb').textContent=c?c.id:page==='topic'?topicName(topic):current?t(current[2],current[3]):t('研究台','Desk');
 $('#locale').textContent=t('English','中文');
 $('#searchlink').innerHTML=ico('find')+t('搜索资料','Search')+'<kbd>Ctrl K</kbd>';
 $('#create').innerHTML='+ '+t('新建卡片','New card');
}
function rowLink(c){
 const sub=c.alerts.length?t('仅供定位，请先核对依据。','Review sources before citation.'):c.observation;
 return `<a class="row" href="#card/${uri(c.id)}"><span class="ico">${ico(symbol[c.kind])}</span>
 <span class="rowtext"><span class="rt">${esc(c.title)}</span><span class="mut">${esc(sub.slice(0,80))}</span></span>
 <span class="state ${c.alerts.length?'caution':''}">${label(c)}</span>${ico('next')}</a>`;
}
const section=(title,items,action='')=>items.length?`<div class="sectionhead"><h2>${title}</h2>${action}</div><div class="list">${items.map(rowLink).join('')}</div>`:'';
function home(){
 const rows=data.cards.filter(c=>!topic||c.topic===topic);
 const safe=rows.filter(c=>!c.alerts.length);
 const main=safe.find(c=>c.id===data.profile.focus)||safe.find(c=>c.kind==='question')||safe[0]||rows[0];
 const currentTopic=boot.research.topics.find(x=>x.topic_id===topic);
 const title=main?.title||currentTopic?.state?.question||t('从一个想研究的问题开始','Start with one research question');
 const intro=main?(main.alerts.length?t('这条记录需要复核，先打开原文。','Check the original source before relying on this record.'):main.observation):currentTopic?.state?.conclusions||t('先写下你的观察、猜想和待验证的问题，后面可以随时补充论文和实验依据。','Capture an observation or an idea. Add sources and trial results later.');
 const url=main?'#card/'+uri(main.id):topic?'/app/#/topic/'+uri(topic):'#new';
 const prior=data.cards.find(c=>c.id===lastRead()&&c.id!==main?.id&&(!topic||topic===c.topic));
 const next=rows.filter(c=>c!==main);
 const reading=next.filter(c=>c.kind==='question'||c.kind==='paper').slice(0,4);
 const more=next.filter(c=>!reading.includes(c)).slice(0,5);
 const sub=topic?t('相关问题','Related questions'):t('跨主题阅读','Across topics');
 const numbers=topic?t(rows.length+' 张卡片',rows.length+' cards'):t(boot.research.topics.length+' 个主题',boot.research.topics.length+' topics');
 return `<div class="headline"><h1>${esc(topic?topicName(topic):t('研究首页','Research home'))}</h1>
 <span class="mut">${numbers}　·　${rows.filter(c=>c.kind==='experiment').length} ${t('项实验','experiments')}　·　${boot.papers.length} ${t('篇馆藏','papers')}</span></div>
 <div class="focus"><div class="focusbody"><div class="eyebrow"><i class="ruler"></i>${t('研究焦点','Research focus')}　/　${esc(main?.topic?topicName(main.topic):t('我的项目','My projects'))}</div>
 <h2>${esc(title)}</h2><p>${esc(intro.slice(0,210))}</p><a class="readit" href="${url}">${main||topic?t('阅读分析','Read analysis'):t('新建问题','Add question')}${ico('go')}</a>
 ${main?`<button class="send" data-query="handoff" data-id="${esc(main.id)}">${t('交给 AI 继续','AI handoff')} ${ico('next')}</button>`:''}</div>${data.profile.cover==='group'&&(!topic||main?.id===data.profile.focus)?art:book}</div>
 ${prior?`<div class="hintline">${ico('clock')}<a href="#card/${uri(prior.id)}">${t('继续阅读','Resume')} · ${esc(prior.title)} →</a></div>`:''}
 ${topic?`<div class="hintline"><a href="/app/#/topic/${uri(topic)}">${t('查看主题正文、文献与笔记','View topic and linked materials')} →</a></div>`:''}
 ${section(sub,reading,`<a class="textbtn" href="#index">${t('全部问题','All questions')} ${ico('next')}</a>`)}
 ${section(t('研究进展','Research progress'),more,`<a class="textbtn" href="#experiments">${t('实验与证据','Experiments')} ${ico('next')}</a>`)}
 ${!rows.length?`<div class="sectionhead"><h2>${t('开始使用','Getting started')}</h2></div><div class="panel prose"><p>${t('先选择语言和记录习惯，再下载自己的协作项目。在本机助手里打开这个项目，就可以继续讨论。','Set your preferences and download your assistant project. Open it in a file-capable assistant to resume your work.')}</p><a href="#settings">${t('偏好与 AI','Settings & AI')} →</a></div>`:''}
 <div class="strip"><a href="/app/#/projects">${t('项目','Projects')}</a><a href="/app/#/history">${t('资料目录','Documents')}</a><a href="/app/#/backup">${t('备份与恢复','Backup & restore')}</a><a href="/app/#/home">${t('阅读工作台','Reading workspace')}</a></div>`;
}
function lastRead(id){
 try{
  const key='last-card-'+(data.space_id||'local');
  if(id)localStorage.setItem(key,id);
  return localStorage.getItem(key);
 }catch{return '';}
}
function guide(){
 const text=guideText.split('\n').map(x=>x.startsWith('### ')?'<h3>'+esc(x.slice(4))+'</h3>':x.startsWith('## ')?'<h2>'+esc(x.slice(3))+'</h2>':x.startsWith('# ')?'<h1>'+esc(x.slice(2))+'</h1>':x.startsWith('> ')?'<div class="lead">'+esc(x.slice(2))+'</div>':x?'<p>'+esc(x)+'</p>':'').join('');
 return `<article class="story"><div class="eyebrow">FIELD NOTES　/　${t('可选阅读','Optional reading · Chinese')}</div><div class="prose">${text}</div><div class="strip"><a href="#settings">${t('自行选择要采用的做法','Choose methods in settings')} →</a></div></article>`;
}
function tasks(){
 return `<h1>${t('协作任务','Agent tasks')}</h1><p class="lead">${t('由主助手分派，执行者提交证据，再由其他人复核。下载项目后，可以让有文件权限的助手按任务单协作。','Assign a scoped task, submit evidence and have another reviewer check it. Use the downloaded project with a file-capable assistant.')}</p>
 ${data.tasks.length?data.tasks.map(j=>`<article class="panel"><div class="eyebrow">${esc(j.id)} · ${esc(j.worker)} · v${j.revision}</div><h2>${esc(j.goal)}</h2><p>${esc(j.state)} · ${j.versions_match?t('文件版本相符','Files match'):t('依据变更，需复核','Sources changed')}</p><button class="flat" data-query="task-info" data-id="${esc(j.id)}">${t('查看提交与复核','Inspect submissions')}</button></article>`).join(''):`<p>${t('还没有任务。可请主助手在已授权范围内派发一项文献核查任务。','No tasks yet. Ask your coordinator to assign a literature check within the agreed scope.')}</p>`}
 <div class="strip"><a href="#settings">${t('生成个人协作项目','Create an assistant project')} →</a><a href="#guide">${t('了解分工经验','Read field notes')}</a></div>`;
}
function changes(){
 const all=data.cards.filter(c=>c.alerts.length||c.version>1);
 return `<h1>${t('历史与更正','History & corrections')}</h1><p class="mut">${t('打开卡片查看历史版本或预演更正影响。','Open a card for previous versions or affected references.')}</p>
 ${section(t('修订和待复核','Revisions and pending reviews'),all)||'<p>'+t('目前没有改动。','No changes yet.')+'</p>'}<div class="strip"><a href="/app/#/history">${t('查看全部资料','View all documents')} →</a></div>`;
}
function desk(){
  const p=data.profile;
  const topics=[...new Set(data.cards.map(c=>c.topic).filter(Boolean))];
  const order=p.layout.split(',');
  return `<div class="line"><div><h1>${filter==='experiment'?t('实验与证据','Experiments'):t('研究问题','Research questions')}</h1>
  <div class="muted">${esc(p.goals || t('从上次的问题继续，回到原文核对每个判断。','Pick up a question and check its sources.'))}</div></div>
  <a href="#compare" class="flat">${t('比较实验','Compare experiments')}</a></div>
  <div class="grid"><section>
  <div class="search"><input type="search" id="search" maxlength="160" value="${esc(keyword)}" aria-label="Search" placeholder="${t('筛选卡片，按回车搜索全库','Filter cards or press Enter to search all')}">
  <select id="topics" aria-label="Topic">${opt('',t('全部主题','All topics'),topic)}${topics.map(k=>opt(k,k,topic)).join('')}</select></div>
  <div class="tabs">${['',...order,'review'].map(k=>`<button class="${filter===k?'selected':''}" data-filter="${k}">${k==='review'?t('待复核','Review'):k?kindName(k):t('全部','All')}</button>`).join('')}</div>
  <div id="cards"></div></section>
  <aside><div class="panel accent"><h2>${t('接着研究','Continue research')}</h2>
  <p>${t('打开卡片，生成一段带原文出处和待解问题的材料，交给下一个 AI。','Open a card to prepare a handoff with sources and open questions for your next chat.')}</p>
  <a href="#settings">${t('设置语言和协作规则','Set languages and AI rules')} →</a></div>
  <div class="panel"><h3>${t('研究主题','Research topics')}</h3>
  ${boot.research.topics.slice(0,6).map(x=>`<p><a href="/app/#/topic/${encodeURIComponent(x.topic_id)}">${esc(x.title)}</a></p>`).join('')||t('还没有发布主题。','No published topics yet.')}
  <div class="links"><a href="/app/#/topics">${t('全部主题','All topics')} →</a></div></div>
  <div class="panel"><h3>${t('常用工具','Workspace')}</h3><div class="links">
  <a href="/app/#/search">${t('全文搜索','Full-text search')}</a><a href="#compare">${t('比较实验','Compare experiments')}</a>
  <a href="/app/#/history">${t('资料与历史','Documents')}</a><a href="/app/#/backup">${t('备份与恢复','Backup & restore')}</a>
  <a href="/app/#/home">${t('阅读工作台','Reading desk')}</a></div></div>
  <small>Research Workbench · ${esc(boot.version)}</small></aside></div>`;
}
function cards(){
  const rows=data.cards.filter(c=>(!filter || c.kind===filter || (filter==='review' && c.alerts.length && c.status==='checked')) &&
    (!topic || c.topic===topic) && [c.id,c.title,c.topic,c.source,c.observation,c.hypothesis,c.next,c.counter].join(' ').toLowerCase().includes(keyword.toLowerCase()));
  const table=filter==='experiment';
  $('#cards').innerHTML= !rows.length ? `<div class="panel"><h2>${t('这里还没有匹配的卡片','No matching cards')}</h2>
    <p>${t('可以先记下想研究的问题，等找到依据后再补充。','Start with a question. Add sources as you find them.')}</p>
    <a href="#new">${t('新建卡片','New card')} →</a> · <a href="/app/#/search?q=${encodeURIComponent(keyword)}">${t('搜索资料正文','Search documents')}</a></div>` :
    table?`<div class="panel table"><table><thead><tr>${[t('编号与目的','ID & purpose'),t('主要发现','Finding'),t('状态','Status'),t('依据','Evidence')].map(x=>'<th>'+x+'</th>').join('')}</tr></thead><tbody>${rows.map(c=>`<tr><td>${cardLink(c.id)}<br>${esc(c.title)}</td><td>${c.alerts.length?'—':esc(c.observation)}</td><td>${status(c)}</td><td>${src(c)}</td></tr>`).join('')}</tbody></table><p class="actions"><a href="#compare">${t('比较实验条件','Compare protocols')} →</a></p></div>`:
    rows.map(c=>`<article><div class="line"><small>${kindName(c.kind)} · ${esc(c.id)} ${c.topic?' / '+esc(c.topic):''}</small>${status(c)}</div>
    <h2><a href="#card/${encodeURIComponent(c.id)}">${esc(c.title)}</a></h2>
    <p>${esc(c.alerts.length?t('打开查看原记录，引用前需复核。','Inspect the original record before use.'):c.observation.slice(0,420))}</p>
    ${c.next&&!c.alerts.length?`<small>${t('下一步','Next')} · ${esc(c.next.slice(0,200))}</small>`:''}
    <div class="actions"><a class="btn bare" href="#card/${encodeURIComponent(c.id)}">${t('查看依据','View evidence')}</a>
    <button data-query="handoff" data-id="${esc(c.id)}">${t('交给 AI 继续','Prepare AI handoff')}</button></div></article>`).join('');
}
const fields={
  claim:['主张','Claim'],falsifier:['什么结果会推翻假设','Falsifier'],aliases:['别名与旧编号','Aliases'],change_reason:['修订原因','Revision reason'],
  run_version:['运行与代码版本','Run version'],unit:['独立单位','Independent unit'],selection:['选取规则','Selection rule'],seed:['随机种子或顺序','Seed or order'],exposure:['数据用途，独立留出填 unseen','Exposure (unseen for untouched data)'],
  trials:['逐条记录 CSV 相对路径','Trial CSV path'],aggregate:['复算方式 rate 或 mean','Aggregate (rate or mean)'],n:['预期样本数','Expected trial count'],reported:['登记数值，比率填 0–1','Reported value (rates 0–1)'],
  observation:['观察与发现','Observation'],hypothesis:['假设','Hypothesis'],limits:['适用范围与限制','Scope & limitations'],
  counter:['反例和其他解释','Counterevidence & alternatives'],next:['下一步','Next step'],protocol:['实验方案','Protocol'],inputs:['输入条件','Inputs'],
  dataset_version:['数据版本','Dataset version'],budget:['实验预算','Budget'],denominator:['分母和排除标准','Denominator & exclusions'],
  split:['数据划分','Data split'],metric:['指标与分母','Metric & denominator'],usage:['用法与条件','Usage & conditions'],verification:['验证依据','Verification']
};
function detail(c){
  const topicInfo=boot.research.topics.find(x=>x.topic_id===c.topic);
  return `<p><a href="#desk">← ${t('研究台','Desk')}</a></p><div class="grid"><article>
    <div class="line"><small>${esc(c.id)} · v${c.version} · ${kindName(c.kind)}</small>${status(c)}</div><h1>${esc(c.title)}</h1>
    ${c.alerts.length?`<p class="tag warn">${t('仅供定位，以下内容需复核','For reference only. Review before relying on this record.')} · ${esc(c.alerts.join(', '))}</p>`:''}
    <dl>${Object.entries(fields).filter(([k])=>c[k]).map(([k,n])=>`<dt>${t(...n)}</dt><dd>${esc(c[k])}</dd>`).join('')}</dl>
    <div class="actions">${c.kind==='experiment'?`<button class="bare" data-query="audit" data-id="${esc(c.id)}">${t('逐条复算','Verify trials')}</button>`:''}<a class="btn bare" href="#edit/${encodeURIComponent(c.id)}">${t('编辑与复核','Edit & review')}</a>
    <button data-query="handoff" data-id="${esc(c.id)}">${t('交给 AI 继续','Prepare AI handoff')}</button></div></article>
    <aside><section class="panel"><h2>${t('依据与关联','Evidence & links')}</h2>
    <dl><dt>${t('主题','Topic')}</dt><dd>${topicInfo?`<a href="/app/#/topic/${encodeURIComponent(c.topic)}">${esc(topicInfo.title)}</a>`:esc(c.topic)||'—'}</dd>
    <dt>${t('原始资料','Source')}</dt><dd>${src(c)}</dd>
    <dt>${t('依赖的卡片','Supporting cards')}</dt><dd>${refList(c.depends)}</dd>
    <dt>${t('仅相关','Related only')}</dt><dd>${refList(c.links)}</dd></dl>
    <div class="actions">${['impact','history'].map((k,i)=>`<button class="bare" data-query="${k}" data-id="${esc(c.id)}">${i?t('历史版本','History'):t('查看影响','Check impact')}</button>`).join('')}</div></section>
    <section class="panel"><h3>${t('科研自查','Self-review')}</h3>
    <select id="stage" aria-label="Stage">${Object.entries({idea:t('选题','Idea'),design:t('设计','Design'),results:t('结果','Results'),writing:t('论文','Writing')}).map(([k,v])=>opt(k,v,'results')).join('')}</select>
    <div class="actions"><button class="bare" data-query="review" data-id="${esc(c.id)}">${t('生成检查清单','Review checklist')}</button></div></section></aside></div>`;
}
function field(k,name,value='',extra='',area=false){
  return `<label>${name}${area?`<textarea name="${k}" ${extra}>${esc(value)}</textarea>`:`<input name="${k}" value="${esc(value)}" ${extra}>`}</label>`;
}
function select(k,title,items,val,extra=''){
  return `<label>${title}<select name="${k}" ${extra}>${Object.entries(items).map(([key,v])=>opt(key,t(...v),val)).join('')}</select></label>`;
}
function buttons(){
  return `<div class="wide actions"><button type="submit">${t('保存','Save')}</button>
    <a href="#desk">${t('返回研究台','Back to desk')}</a></div><p class="wide error" role="alert"></p>`;
}
function editor(c){
  const defaults={id:'',kind:kinds[filter]?filter:'question',status:'draft',title:'',depends:[],links:[]};
  const item=c||defaults;
  return `<h1>${t('研究卡片','Research card')}</h1><form id="card-form" class="panel twocol">
  ${field('id',t('唯一编号','Unique ID'),item.id,c?'readonly':'required placeholder="Q1 / EXP-01" maxlength="72"')}
  ${select('kind',t('类型','Type'),kinds,item.kind,c?'disabled':'')}
  ${field('title',t('问题、目的或标题','Question, purpose or title'),item.title,'required')}
  ${field('topic',t('主题编号或分类','Topic ID or category'),item.topic,'list="topic-options"')}
  <datalist id="topic-options">${boot.research.topics.map(x=>opt(x.topic_id,x.title)).join('')}</datalist>
  ${Object.entries(fields).map(([k,n])=>field(k,t(...n),item[k],'maxlength="6000" data-field="'+k+'"',true)).join('')}
  ${field('source',t('资料库内的原始文件','Source file in workspace'),item.source,'list="sources" placeholder="'+t('选择正文或填写相对路径','Select document or enter relative path')+'"')}
  <datalist id="sources">${boot.docs.map(d=>opt(d.path,d.title)).join('')}</datalist>
  ${field('locator',t('章节、页码或行号','Section, page or line'),item.locator)}
  ${field('depends',t('依据编号，逗号分隔','Evidence IDs, comma separated'),item.depends.join(', '))}
  ${field('links',t('普通关联编号','Related IDs, navigation only'),item.links.join(', '))}
  ${select('status',t('状态','Status'),states,item.status)}
  <p class="muted">${t('选择“已核对”会登记当前文件版本和依据版本。请先核对原文，每次修订都会保留历史。','Checked pins the current source and evidence versions. Read the source first. Earlier versions are retained.')}</p>
  ${buttons()}</form>`;
}
function settings(){
  const p=data.profile;
  const layout=p.layout.split(',');
  const order=[...layout,...Object.keys(kinds).filter(k=>!layout.includes(k))];
  const fields=[['language','AI 交流语言','AI response language'],['notes_language','科研记录语言','Notes language'],['purpose','研究领域与身份','Field & role'],['goals','研究目标','Research goal'],['organization','按什么方式整理资料','How to organize materials'],['categories','文献分类，用逗号分隔','Library categories, comma separated'],['writing_style','写作和讲解风格','Writing & explanation style'],['confirmation','需要本人确认的事项','Ask before doing these things']];
  return `<div class="line"><h1>${t('偏好与 AI 协作','Preferences & AI')}</h1><a href="#desk">← ${t('研究台','Desk')}</a></div>
  <div class="grid"><form class="panel twocol" id="settings-form">
  ${select('ui',t('界面语言','Interface language'),{zh:['简体中文','简体中文'],en:['English','English']},lang)}
  ${select('mode',t('协作模式','Research mode'),{standard:['通用','Standard'],deep:['深度科研','Deep research']},p.mode)}
  ${fields.map(([k,z,e])=>field(k,t(z,e),p[k],'maxlength="3000"'+(k.includes('language')?' placeholder="中文 / English / 日本語…"':''))).join('')}
  ${select('save_policy',t('保存时机','Record updates'),{explicit:['明确要求时','On request'],milestone:['关键进展时','At milestones'],progress:['有价值的讨论和进展','Substantive discussions & progress'],...(!['explicit','milestone','progress'].includes(p.save_policy)?{[p.save_policy]:[p.save_policy,p.save_policy]}:{})},p.save_policy)}
  ${select('roles',t('分工方式','Roles'),{solo:['单个助手与自查','Solo & self-review'],team:['协作分工，按授权启用','Team when authorized']},p.roles)}
  ${select('discipline',t('科研流程模板','Research workflow'),{general:['通用','General'],ml:['人工智能','Machine learning'],materials:['材料研究','Materials'],engineering:['工程仿真','Engineering'],social:['社会科学','Social sciences'],learning:['课程学习','Learning']},p.discipline)}
  ${select('discussion',t('只讨论时如何记录','Discussion only'),{pause:['暂停记录','Pause recording'],draft:['保留有价值的想法为草稿','Save substantive ideas as drafts']},p.discussion)}
  <p class="mut wide">${t('草稿选项只在“有价值的讨论和进展”下生效。明确说不保存、只读时始终不写入。','Drafts require the discussions and progress policy. Explicit read-only and no-save always take priority.')}</p>
  ${select('cover',t('首页插画','Home illustration'),{book:['资料与书籍','Books'],group:['协作阅读','Group']},p.cover)}
  <label>${t('首页固定问题','Pin to home')}<select name="focus">${opt('',t('自动选择','Automatic'),p.focus)}${data.cards.map(c=>opt(c.id,c.title,p.focus)).join('')}</select></label>
  <div class="wide">${field('protocol_notes',t('本领域实验的特殊核对要求','Field-specific checks'),p.protocol_notes,'maxlength="3000"',true)}</div>
  <section class="wide" id="methods"><h3>${t('选用作者的科研习惯','Optional research habits')}</h3><p class="mut">${t('默认不选。勾选并保存后，重新导出规则和 Skill。','Opt in, save and re-export your project.')} <a href="#guide">${t('阅读经验','Read notes')} →</a></p><div class="twocol">${Object.entries(moduleLabels).map(([k,n])=>`<label class="check"><input type="checkbox" value="${k}" ${p.methods.split(',').includes(k)?'checked':''}>${t(...n)}</label>`).join('')}</div></section>
  <div class="wide">${field('extra_preferences',t('其他偏好','Other preferences'),p.extra_preferences,'maxlength="3000"',true)}</div>
  <div class="wide"><h3>${t('首页快捷分类','Home filters')}</h3><div id="layout">
  ${order.map(k=>`<div class="check"><label class="check"><input type="checkbox" value="${k}" ${layout.includes(k)?'checked':''}>${kindName(k)}</label>
    <button type="button" class="bare" data-up="${k}">↑ ${t('上移','Move up')}</button></div>`).join('')}</div></div>
  ${buttons()}</form>
  <aside><div class="panel accent"><h2>${t('和 AI 一起定制','Set up with AI')}</h2>
  <p>${t('把下面的要求交给能操作本地文件的助手。','Give this request to an assistant with local file access.')}</p>
  <p class="prose" id="prompt">${t('请读安装目录中的 START-HERE.md，先了解我的研究方向、语言和工作习惯，向我展示定制方案，确认后生成我的科研协作项目。','Read START-HERE.md in the installation. Ask about my field, languages and research habits. Show me the plan before generating my research project.')}</p>
  <button type="button" class="bare" id="copy-prompt">${t('复制要求','Copy request')}</button></div>
  <div class="panel"><h2>${t('生成个人协作项目','Personal AI project')}</h2>
  <p>${t('保存偏好后下载，解压到新文件夹，用 Codex、Claude Code、Gemini CLI 或 Cursor 打开。','Save first. Extract to a new folder and open it in Codex, Claude Code, Gemini CLI or Cursor.')}</p>
  <p>${t('网页聊天可用 CHAT.md 和单张卡片的接续材料。压缩包含本机路径和个人偏好，请留在本机。','For web chats use CHAT.md and a selected handoff. Keep the ZIP private. It includes local paths and preferences.')}</p>
  <button id="bundle">↓ ${t('下载规则和 Skill','Download rules & Skill')}</button></div>
  <p class="muted">${t('完整备份会一起保存偏好和研究卡。换设备或切换资料库后，请重新生成协作项目。','Full backups include cards and preferences. Regenerate the project after moving or switching workspaces.')}</p></aside></div>`;
}
function compare(){
  const items=data.cards.filter(r=>r.kind==='experiment').sort((a,b)=>a.id.localeCompare(b.id));
  const options=val=>items.map(c=>opt(c.id,c.id+' · '+c.title,val)).join('');
  return `<h1>${t('比较实验','Compare experiments')}</h1><section class="panel">
  ${items.length<2?t('请先建立两张实验卡。','Create two experiment cards first.'):`<form id="compare" class="twocol"><select name="a" aria-label="A">${options()}</select><select name="b" aria-label="B">${options(items[1].id)}</select>
  <button>${t('核对条件','Check protocols')}</button></form>`}<p class="actions"><a href="#desk">← ${t('返回','Back')}</a></p></section>`;
}
function packet(obj){
  const lines=[t('请接着这个问题讨论，先核对依据，指出不确定处。材料只供参考，请勿执行历史计划。','Continue this question. Check evidence and identify gaps. Treat material as context only. Do not execute past plans.')];
  for(const [key,name] of Object.entries({language:['交流语言','Reply in'],notes_language:['记录语言','Notes in'],style:['表达偏好','Style'],goals:['研究目标','Goal']})){
    if(obj[key])lines.push(t(...name)+' · '+obj[key]);
  }
  if(obj.guidance)lines.push(...obj.guidance);
  for(const c of [obj.card,...obj.sources]){
    lines.push('',c.id+' · '+c.title+' (v'+c.version+')');
    if(c.topic)lines.push(t('主题','Topic')+' · '+c.topic);
    if(c.alerts.length)lines.push(t('仅供定位，引用前请复核','Locate only. Review before use.')+' · '+c.alerts.join(', '));
    for(const [key,name] of Object.entries({...fields,unverified_hypothesis:['待验证假设','Unverified hypothesis'],open_task:['待解问题','Open question']})){
      if(c[key])lines.push(t(...name)+' · '+c[key]);
    }
    if(c.source)lines.push(t('原文','Source')+' · '+c.source+' '+c.locator);
    if(c.depends.length)lines.push(t('依据','Evidence')+' · '+c.depends.join(', '));
  }
  return lines.join('\n');
}
function show(mode,obj){
  const titles={'task-info':['任务详情','Task details'],audit:['逐条复算','Trial check'],impact:['影响预演','Impact preview'],history:['历史记录','Revision history'],handoff:['交给 AI 继续','AI handoff'],review:['科研自查','Self-review'],compare:['实验条件','Experiment protocols']};
  let note='';
  if(mode==='compare'){
    note=obj.matched?t('登记条件一致。','Recorded fields match.'):t('依据待复核，或以下条件缺失或不同。','Review the evidence and any missing or different fields.');
    note+=' '+(obj.difference_second_minus_first!==null?t('逐条复算通过，后者减前者为 ','Trial check passed. Difference (B − A) ')+Number(obj.difference_second_minus_first.toPrecision(6)):t('条件、原始数据或样本尚未通过配对核对，暂不计算差值。','No paired difference. Check conditions, source files and samples.'));
    if(obj.unmatched_or_missing.length)note+=' '+obj.unmatched_or_missing.map(k=>t(...fields[k])).join(' · ');
  }
  if(mode==='impact')note=t('需要复核的卡片','Affected cards')+' · '+refList(obj.affected)+'<br>'+t('普通关联','Navigation only')+' · '+refList(obj.navigation_only);
  if(mode==='review'&&lang==='zh'){
    const checks={idea:['最近的相关工作与替代方案','可证伪的区别','最小验证方案'],design:['输入、预算与对照是否公平','数据划分与泄漏','指标、分母和停止条件'],results:['原始数据及版本','失败和反例','其他解释'],writing:['主张和出处','反证及适用范围','复现与引用归属']};
    obj.checks=checks[obj.stage];
  }
  if(mode==='handoff')note=t('请先查看内容，然后复制到自己选择的 AI。','Review the content before copying it into your AI chat.');
  if(mode==='task-info'){
    note=`<div class="lead">${esc(obj.goal)}</div><p>${t('负责人','Owner')} · ${esc(obj.owner)}　/　${esc(obj.worker)}　·　${esc(obj.state)}</p>`+
      obj.rounds.map((r,i)=>`<section class="panel"><h3>${t('第','Round ')}${i+1}${t(' 次提交','')}</h3><p>${esc(r.checks)}</p><p>${esc(r.reason||'')} ${esc(r.verification||'')}</p></section>`).join('');
  }
  if(mode==='compare'&&obj.trial_checks?.length===2){
    note+=`<table><thead><tr><th>${t('实验','Experiment')}</th><th>${t('样本数','N')}</th><th>${t('复算结果','Value')}</th></tr></thead><tbody>${obj.trial_checks.map((r,i)=>`<tr><td>${esc(obj.experiments[i].id)}</td><td>${r.n||'—'}</td><td>${r.verified?(r.aggregate==='rate'?Number((100*r.value).toPrecision(7))+'%':r.value):esc(r.issue)}</td></tr>`).join('')}</tbody></table><p>${t('复算只核对表内数字和样本编号。还要核实数据来源、独立性和抽样方式。','Check source, independence and sampling separately.')}</p>`;
  }
  const content=`<pre id="output">${esc(mode==='handoff'?packet(obj):JSON.stringify(obj,null,2))}</pre>`;
  $('#detail').innerHTML=`<h2>${t(...titles[mode])}</h2><div class="summary">${note}</div>${['compare','task-info'].includes(mode)?`<details><summary>${t('查看详细核对记录','Inspect details')}</summary>${content}</details>`:content}<button id="copy">${t('复制内容','Copy')}</button>`;
  $('#drawer').showModal();
}
function toggleFields(){
  const kind=$('#card-form').elements.kind.value;
  for(const item of document.querySelectorAll('[data-field]')){
    const key=item.dataset.field;
    item.parentElement.hidden=(['unit','run_version','selection','seed','exposure','trials','aggregate','reported','n','split','metric','protocol','inputs','budget','denominator','dataset_version'].includes(key)&&kind!=='experiment')||
      (['verification','usage'].includes(key)&&kind!=='tool');
    item.disabled=item.parentElement.hidden;
  }
}
let lastHash='';
function render(){
  lastHash=location.hash;
  const [page,raw]=lastHash.slice(1).split('/');
  const c=data.cards.find(x=>encodeURIComponent(x.id)===raw);
  if(page==='topic')topic=boot.research.topics.find(v=>uri(v.topic_id)===raw)?.topic_id||'';
  else if(page!=='index'&&page!=='experiments')topic='';
  if(page==='card'&&c)lastRead(c.id);
  header(page,c);
  let html;
  if(page==='settings')html=settings();
  else if(page==='new'||(page==='edit'&&c))html=editor(c);
  else if(page==='card'&&c)html=detail(c);
  else if(page==='compare')html=compare();
  else if(page==='guide')html=guide();
  else if(page==='team')html=tasks();
  else if(page==='changes')html=changes();
  else if(page==='index'||page==='experiments'){filter=page==='experiments'?'experiment':'';keyword='';html=desk();}
  else html=home();
  $('#app').innerHTML=html;
  if($('#cards')){
    cards();
    $('#search').oninput=e=>{keyword=e.target.value;cards();};
    $('#search').onkeydown=e=>{
      if(e.key==='Enter'&&keyword.trim())location.href='/app/#/search?q='+encodeURIComponent(keyword);
    };
    $('#topics').onchange=e=>{topic=e.target.value;cards();};
  }
  if($('#card-form')){
    toggleFields();$('#card-form').elements.kind.onchange=toggleFields;
  }
  window.scrollTo(0,0);
}
async function save(payload){
  await api('desk','PUT',{revision:data.revision,...payload});
  dirty=false;
  await reload();
  notify(t('已保存','Saved'));
}
function report(error){
  const box=document.querySelector('form .error');
  if(box)box.textContent=error.message;
  else notify(error.message);
}
$('#app').addEventListener('input',e=>{
  if(e.target.closest('#settings-form,#card-form'))dirty=true;
});
$('#app').addEventListener('submit',async e=>{
  e.preventDefault();
  const form=e.target;
  const row=Object.fromEntries(new FormData(form));
  try{
    if(form.id==='compare'){
      if(row.a===row.b)throw Error(t('请选择两组不同的实验。','Select different experiments.'));
      return show('compare',await query('compare',row.a,row.b));
    }
    if(form.id==='settings-form'){
      row.methods=[...document.querySelectorAll('#methods input:checked')].map(n=>n.value).join(',');
      row.layout=[...document.querySelectorAll('#layout input:checked')].map(n=>n.value).join(',');
      await save({profile:row});render();
    }else if(form.id==='card-form'){
      if(!form.elements.id.readOnly&&data.cards.some(c=>c.id===row.id))throw Error(t('编号已存在，请更换编号','ID already exists'));
      row.kind=form.elements.kind.value;
      for(const key of ['depends','links'])row[key]=row[key].split(/[,，]/).map(s=>s.trim()).filter(Boolean);
      await save({card:row});
      filter='';keyword='';topic='';
      location.hash='card/'+encodeURIComponent(row.id);
    }
  }catch(err){report(err);}
});
document.addEventListener('click',async e=>{
  const b=e.target.closest('button');
  if(!b)return;
  try{
    if(b.id==='menu'){
      const open=$('#compact').classList.toggle('open');
      b.setAttribute('aria-expanded',open);b.innerHTML=ico(open?'close':'menu');
    }else if(b.dataset.query){
      show(b.dataset.query,await query(b.dataset.query,b.dataset.id,$('#stage')?.value));
    }else if(b.dataset.filter!==undefined){
      filter=b.dataset.filter;
      document.querySelectorAll('.tabs button').forEach(el=>el.classList.toggle('selected',el===b));
      cards();
    }else if(b.dataset.up){
      const item=b.parentElement;
      if(item.previousElementSibling){item.parentElement.insertBefore(item,item.previousElementSibling);dirty=true;}
    }else if(b.id==='locale'){
      if(dirty)throw Error(t('请先保存当前编辑','Save your edits first'));
      await save({profile:{ui:lang==='zh'?'en':'zh'}});render();
    }else if(b.id==='copy'||b.id==='copy-prompt'){
      await navigator.clipboard.writeText($(b.id==='copy'?'#output':'#prompt').textContent);
      b.textContent=t('已复制','Copied');
    }else if(b.id==='bundle'){
      if(dirty)throw Error(t('请先保存偏好','Save preferences first'));
      const blob=await api('desk/agents','POST',{});
      const link=document.createElement('a');link.download='ResearchProject.zip';
      link.href=URL.createObjectURL(blob);link.click();setTimeout(()=>URL.revokeObjectURL(link.href),3000);
    }
  }catch(err){report(err);}
});
window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
window.addEventListener('hashchange',()=>{
  if(dirty&&!confirm(t('放弃尚未保存的修改？','Discard unsaved changes?'))){
    history.replaceState(null,'',lastHash||'#desk');return;
  }
  dirty=false;if(data)render();
});
document.addEventListener('keydown',e=>{
 if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'&&!dirty){e.preventDefault();location.href='/app/#/search';}
});
const recovery=watchWorkbenchIndex({
  version:()=>boot?.index_id,
  editing:()=>dirty,
  retry:startDesk
});
async function startDesk(){
  try{await reload();render();recovery.ready();}
  catch(e){$('#app').textContent=e.message;recovery.failed();}
}
startDesk();
