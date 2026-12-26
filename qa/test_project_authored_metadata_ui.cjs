'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path');
const native=require('../static/project-authored-metadata.js');
test('bounded exact values, opt in and malformed refusal',()=>{
  const input={author:'작성자 = -i /not-a-path',description:'줄 1\nline 2',copyright:'© Synthetic',includeInExport:true};
  assert.deepEqual(native.normalize(input),input);assert.deepEqual(native.normalize({}),{});
  assert.deepEqual(native.normalize({author:'a'}),{author:'a',includeInExport:false});
  for(const b of [null,[],{author:['x']},{includeInExport:1},{includeInExport:true},{author:'x\0'},{description:'x\r'},{author:'x\u202e'}, {description:'x\u2028'},{author:'\ud800'},{author:'a'.repeat(121)},{private:'x'}])assert.equal(native.normalize(b),null);
});
function mock(){
  const listeners=new Map();
  const node=id=>({textContent:'',addEventListener:(ev,fn)=>listeners.set(id+':'+ev,fn)});
  const nodes=Object.fromEntries(['project-metadata-dialog','project-metadata-form','project-metadata-status','project-metadata-open','project-metadata-close'].map(id=>[id,node(id)]));
  const dialog=nodes['project-metadata-dialog'];dialog.open=false;dialog.showModal=()=>{dialog.open=true;};dialog.close=()=>{dialog.open=false;listeners.get('project-metadata-dialog:close')();};
  const form=nodes['project-metadata-form'];form.elements={author:{value:''},description:{value:''},copyright:{value:''},includeInExport:{checked:false}};
  const window={document:{getElementById:id=>nodes[id]},CutStudioLocale:{tr:x=>x}};
  const ctx=vm.createContext({window,TextEncoder,module:{exports:{}}});
  vm.runInContext(fs.readFileSync(path.join(__dirname,'../static/project-authored-metadata.js'),'utf8'),ctx);
  let state={id:'a',revision:1,metadata:{author:'old',includeInExport:false}};const applied=[],notices=[];
  window.CutStudioProjectAuthoredMetadata.mount({get:()=>state,apply:v=>applied.push(JSON.parse(JSON.stringify(v))),notify:(...v)=>notices.push(v)});
  return {dialog,form,applied,notices,nodes,open:()=>listeners.get('project-metadata-open:click')(),
    close:()=>listeners.get('project-metadata-close:click')(),submit:()=>listeners.get('project-metadata-form:submit')({preventDefault(){}}),change:()=>state={...state,revision:2}};
}
test('explicit commit once; stale/cancel/no-op do not mutate',()=>{
  const f=mock();f.open();assert.equal(f.form.elements.author.value,'old');assert.equal(f.form.elements.includeInExport.checked,false);
  f.submit();assert.equal(f.applied.length,0);
  f.open();f.form.elements.author.value='cancel';f.close();assert.equal(f.applied.length,0);
  f.open();f.form.elements.author.value='stale';f.change();f.submit();assert.equal(f.applied.length,0);assert.match(f.nodes['project-metadata-status'].textContent,/변경/);f.close();
  f.open();f.form.elements.author.value='new';f.form.elements.includeInExport.checked=true;f.submit();
  assert.deepEqual(f.applied,[{author:'new',includeInExport:true}]);assert.equal(f.dialog.open,false);assert.equal(f.notices.length,1);
  f.submit();assert.equal(f.applied.length,1);
});
