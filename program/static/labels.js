/* Translate only interface labels. Preserve original prose, field values and annotation anchors. */
(() => {
  const en = {
    '我的科研工作台':'Research Workbench','研':'R','阅读 · 理解 · 记录':'Read · Learn · Record',
    '研究台':'Research desk','偏好与 AI':'Settings & AI','工作台':'Reading desk','文献库':'Library',
    '研究主题':'Research topics','项目':'Projects','我的笔记':'My notes','问题与学习':'Questions',
    '实验与证据':'Experiments & evidence','资料与历史':'Documents & history','开始使用 · 配套 Skill':'Get started · Skill',
    '备份与恢复':'Backup & restore','使用说明':'Help','本机服务已连接':'Connected locally','个人科研记录':'Research notes',
    '搜索论文、报告和记录':'Search papers, reports and notes','让每次阅读留下可以继续的理解。':'Pick up where you left off.',
    '按问题找论文，把自己的理解留在阅读卡里。':'Find papers by question and keep your notes with the text.',
    '收录论文':'Add paper','标题与列表关键词':'Title or keyword','研究方向':'Category','全部方向':'All categories',
    '年份':'Year','全部年份':'All years','我的阅读状态':'Reading status','全部状态':'All states','全部':'All',
    '待本人确认':'Unconfirmed','待读':'To read','在读':'Reading','已读':'Read','需要复读':'Read again',
    '我的收藏':'Favorites','清空筛选':'Reset filters','助手核读与保存的筛选':'Review depth & saved filters',
    '助手核读深度':'Review depth','已保存筛选':'Saved filters','选择一个筛选':'Select filter',
    '保存当前筛选':'Save filters','需要查正文？打开全文搜索':'Search full text','收藏':'Favorite',
    '论文与版本':'Paper & version','方向':'Category','发表位置':'Venue','我的状态':'My status',
    '收录一篇论文':'Add a paper','完整题名':'Full title','原文网址':'Source URL','所读版本':'Version',
    '暂不分类':'Uncategorized','关注它的原因':'Why it matters','保存论文':'Save paper',
    '先保存原文和版本，其余信息可保持待核实。':'Start with the source and version. Fill in the rest later.',
    '返回文献库':'Back to library','打开原文':'Original source','官方代码入口':'Official code','本页目录':'Contents',
    '阅读卡':'Reading card','我的记录':'My notes','我的阅读记录':'Reading notes','收藏这篇论文':'Favorite this paper',
    '我的理解':'My interpretation','没懂的问题':'Open questions','下次继续':'Next step','阅读位置':'Reading position',
    '保存记录':'Save notes','导出草稿':'Export draft','尚未保存个人记录':'No notes saved yet',
    '批注与讨论':'Annotations & discussion','收起':'Close','添加批注':'Annotate','我的问题':'My question',
    '讨论摘录':'Discussion excerpt','查看批注时上下文':'Show saved context','状态':'Status','待讨论':'To discuss',
    '仍有疑问':'Still unclear','已理解':'Understood','已收起':'Archived','保存批注':'Save annotation',
    '讨论这条':'Discuss this','下载草稿':'Download draft','用新选区建立关联批注':'Link a new selection',
    '放弃草稿':'Discard draft','已保存。':'Saved.','全部批注':'All annotations','本页批注':'On this page',
    '讨论记录':'Discussions','搜索原句、问题或理解':'Search quotes, questions or notes','讨论选中项':'Discuss selected',
    '恢复未保存草稿':'Restore draft','编辑':'Edit','返回原文':'Locate quote','返回列表':'Back to list',
    '暂无匹配批注。选中页面文字即可添加。':'No matching annotations. Select text to add one.',
    '返回批注':'Back to annotations','复制材料':'Copy','下载完整材料':'Download packet','回填讨论摘录':'Add discussion excerpt',
    '保存讨论摘录':'Save excerpt','按段准备长材料':'Split long material','全部主题':'All topics','当前认识':'Current understanding',
    '还不知道什么':'Unknowns','下一步':'Next step','相关文献':'Related reading','相关研究主题':'Related topics',
    '关联项目':'Linked projects','阅读主线正文':'Read topic','阅读材料与过程记录':'Documents & progress',
    '我的研究与学习':'Research & learning','新建项目':'New project','编辑项目':'Edit project','进入项目':'Open project',
    '项目名称':'Project name','保存项目':'Save project','项目资料':'Project material','填写项目概况':'Project details',
    '建立第一个项目':'Create your first project','取消编辑':'Cancel','我的笔记与批注':'Notes & annotations',
    '查看全站批注与讨论':'All annotations & discussions','搜索我的记录':'Search my notes','记录类型':'Record type',
    '疑问状态':'Question status','显示已收起':'Show archived','最近记录':'Recent notes',
    '搜索资料与记录':'Search documents and notes','搜索资料':'Search documents','搜索':'Search','全文搜索':'Full-text search',
    '更新资料索引':'Refresh index','本地资料索引':'Local documents','正文':'Full text','资料阅读':'Reader','论文阅读':'Paper',
    '研究卡片、协作偏好、正文和附件请使用完整备份。先停止服务，再运行“完整备份.cmd”或 sh workbench.sh backup。用“恢复完整备份.cmd”或 sh workbench.sh restore 恢复到新目录。':'Use a full backup for research cards, preferences, documents and attachments. Stop the service, then run 完整备份.cmd or sh workbench.sh backup. Restore into a new directory with 恢复完整备份.cmd or sh workbench.sh restore.',
    '导出个人记录':'Export personal notes','下载个人记录备份':'Download backup','预览并恢复记录':'Preview & restore notes',
    '选择工作台导出的 JSON 备份':'Choose a JSON backup','也可以粘贴备份内容':'Or paste the backup',
    '预览导入':'Preview import','导入选中的记录':'Import selected','查看内容差异':'Compare changes',
    '当前内容':'Current','备份内容':'Backup','未保存':'Unsaved','还有未保存的内容':'Unsaved changes',
    '留下继续编辑':'Keep editing','放弃草稿并继续':'Discard and continue','返回工作台':'Back to desk',
    '例如 示例、阅读':'Title or keyword','试着用自己的话解释…':'Explain in your own words…',
    '具体卡在哪一句、哪个图或步骤？':'Which statement or step is unclear?','下一次先做哪一件事？':'Where will you start next time?',
    '打开文献库':'Open library','继续阅读':'Continue reading','你的阅读状态由你确认。':'You control your reading status.',
    '回到原文':'Locate quote','查看原文件':'View original','科研工作台':'Research Workbench',
    '导出原文批注、阅读笔记、任务、收藏与新增文献，换电脑或恢复时可以导入。':'Export annotations, notes, tasks, favorites and added papers.',
    '没有匹配论文。可以清空筛选，或用全文搜索查找卡片中的内容。':'No papers match. Clear the filters or search full text.',
    '没有找到匹配内容。可以缩短关键词，或切换到历史材料文件清单。':'No matches. Try a shorter search.',
    '先看正在解决的问题，再进入文献、记录与证据。':'Resume your questions and explore the supporting records.',
    '关联研究主题（可多选）':'Link topics (multiple)','关联已有方案、汇报或其他资料（可多选）':'Link documents (multiple)',
    '讨论摘录（可粘贴 AI 回答）':'Discussion notes or AI response','研究方向与项目':'Topics & projects',
    '当前主要产物':'Current deliverable','常用资料':'Resources','打开我的笔记与批注':'My notes and annotations',
    '从研究主线继续':'Resume a topic','从上次的理解继续':'Continue reading','本页批注与疑问':'Notes on this page'
  };
  const originals=new WeakMap();
  let english=false;
  const observed=new WeakSet();
  function translate(node){
    if(node.nodeType!==3 || node.parentElement?.closest('style,script,textarea,pre,blockquote,code,#annotation-content,.research-text,[data-section],#output'))return;
    const current=node.data.trim();
    if(!current)return;
    if(english && Object.hasOwn(en,current)){
      originals.set(node,node.data);
      if(node.parentElement?.tagName==='OPTION'&&!node.parentElement.hasAttribute('value'))node.parentElement.value=current;
      node.data=node.data.replace(current,en[current]);
    }else if(!english&&originals.has(node)){
      node.data=originals.get(node);originals.delete(node);
    }
  }
  function scan(root){
    if(root.nodeType===3)return translate(root);
    if(!root.querySelectorAll)return;
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
    while(walker.nextNode())translate(walker.currentNode);
    if(english)root.querySelectorAll('input[placeholder],textarea[placeholder]').forEach(el=>{
      if(Object.hasOwn(en,el.placeholder))el.placeholder=en[el.placeholder];
    });
  }
  function observe(root){
    if(!root)return;
    scan(root);
    if(observed.has(root))return;
    observed.add(root);
    new MutationObserver(events=>events.forEach(event=>event.addedNodes.forEach(scan)))
      .observe(root,{childList:true,subtree:true});
  }
  window.setWorkbenchLocale=language=>{
    english=language==='en';
    document.documentElement.lang=english?'en':'zh-CN';
    if(document.querySelector('.shell'))observe(document.querySelector('.shell'));
    observe(document.querySelector('#research-notes')?.shadowRoot);
  };
})();
