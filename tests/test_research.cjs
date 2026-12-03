const assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs');
const sandbox={document:{addEventListener(){}},location:{origin:'http://127.0.0.1:8765'},URL,crypto:{randomUUID:()=> 'test'}};
vm.createContext(sandbox);vm.runInContext(fs.readFileSync(__dirname+'/../program/static/research.js','utf8')+';this.R=Research;',sandbox);
const data={papers:[{id:'paper-demo',name:'示例研究'}],docs:[{id:'doc-demo',path:'05_文献阅读/示例研究.md',paper_id:'paper-demo'}],
 research:{topics:[],experiments:[],doc_topics:{'05_文献阅读/示例研究.md':['demo']},paper_topics:{'paper-demo':['demo']}},
 records:[
  {kind:'reading',id:'paper-demo',updated_at:'2026-12-02',data:{questions:'问题'}},
  {kind:'excerpt',id:'e1',updated_at:'2026-12-02',data:{source:'/app/#/paper/paper-demo',source_path:'D:\\root\\05_文献阅读\\示例研究.md',question:'批注'}},
  {kind:'excerpt',id:'e2',updated_at:'2026-12-02',data:{source:'/app/#/doc/doc-demo',question:'批注'}},
  {kind:'excerpt',id:'e3',updated_at:'2026-12-02',data:{source:'/site/'+encodeURIComponent('05_文献阅读')+'/'+encodeURIComponent('示例研究')+'.html',question:'批注'}},
  {kind:'excerpt',id:'hidden',updated_at:'2026-12-02',data:{source:'/app/#/doc/doc-demo',status:'已收起'}}]};
sandbox.R.configure({data,esc:String});
assert.equal(sandbox.R.notesFor(['demo']).length,4);
assert.equal(sandbox.R.notesFor(['other']).length,0);
assert.equal(sandbox.R.notesFor([],['05_文献阅读/示例研究.md']).length,4);
console.log('Relationship note tests passed: reading, app paper/doc excerpts, site excerpts, hidden/unrelated exclusion.');
