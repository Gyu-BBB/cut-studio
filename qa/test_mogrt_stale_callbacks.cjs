'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const path=require('node:path');
const root=path.join(__dirname,'..');
const planner=require('../static/mogrt-inspect.js');
const project=()=>({id:'p',fps:30,height:720,tracks:[
  {id:'ordinary',type:'visual',muted:false},{id:'psd',type:'visual',psdRaster:{}},
  {id:'matte',type:'visual'},{id:'caption',type:'visual',role:'caption'},
  {id:'locked',type:'visual',locked:true},{id:'muted',type:'visual',muted:true}
],clips:[{trackId:'ordinary',start:20,duration:1,trackMatte:{track:'matte'}}]});
const controls=[{type:6,kind:'text',value:'A'},{type:6,kind:'text',value:'B'}];

function editorCallbacks(){
  const source=fs.readFileSync(path.join(root,'static/editor.js'),'utf8');
  const begin=source.indexOf('  function applyMogrtTitlePlan('),end=source.indexOf('  window.CutStudioPremierePreset?.mount();',begin);
  assert.ok(begin>=0&&end>begin);
  let mounted,mutations=0,id=0;
  const env={project:project(),revision:7,playhead:2,UPPER_TIME:1800,availableTitleFonts:['Apple SD Gothic Neo'],
    frame:v=>v,locale:()=> 'en-US',uid:()=> 'new'+(++id),baseClip:()=>({}),
    normaliseClip:c=>c,stop:()=>{},mutate:fn=>{mutations++;fn();},notify:()=>{},
    selected:null,activeTrack:null,window:{CutStudioMogrtText:{mount:handlers=>{mounted=handlers;}},
      CutStudioMogrtSequencePlan:planner}};
  vm.createContext(env);vm.runInContext(source.slice(begin,end),env);
  assert.ok(mounted&&typeof mounted.add==='function'&&typeof mounted.sequence==='function');
  return {env,mounted,mutations:()=>mutations};
}

test('actual mounted single and sequence callbacks share stale and destination checks',()=>{
  for(const stale of ['revision','playhead','fps','id']){
    const {env,mounted,mutations}=editorCallbacks(),captured=mounted.context();
    if(stale==='revision')env.revision++;
    if(stale==='playhead')env.playhead=3;
    if(stale==='fps')env.project.fps=25;
    if(stale==='id')env.project.id='other';
    const before=JSON.stringify(env.project);
    assert.equal(mounted.add(captured,'A','#ffffff'),false);
    assert.equal(mounted.sequence(captured,controls,[0,1],null),false);
    assert.equal(mutations(),0);assert.equal(JSON.stringify(env.project),before);
  }
  for(const multiple of [false,true]){
    const {env,mounted,mutations}=editorCallbacks(),captured=mounted.context();
    const ok=multiple?mounted.sequence(captured,controls,[0,1],null):mounted.add(captured,'A','#ffffff');
    assert.equal(ok,true);assert.equal(mutations(),1);
    assert.equal(env.project.clips.length,multiple?3:2);
    assert.ok(env.project.clips.slice(1).every(x=>x.trackId==='ordinary'));
    assert.deepEqual(Array.from(env.project.clips.slice(1),x=>x.start),multiple?[2,5]:[2]);
  }
});

test('actual mounted callbacks refuse full unsuitable track capacity and normalized mismatch',()=>{
  for(const multiple of [false,true]){
    const {env,mounted,mutations}=editorCallbacks();
    env.project.tracks[0].locked=true;
    for(let i=0;i<10;i++)env.project.tracks.push({id:'extra'+i,type:'visual',muted:true});
    const captured=mounted.context(),before=JSON.stringify(env.project);
    assert.equal(multiple?mounted.sequence(captured,controls,[0,1],null):mounted.add(captured,'A'),false);
    assert.equal(JSON.stringify(env.project),before);assert.equal(mutations(),0);
    env.project.tracks[0].locked=false;
    env.normaliseClip=c=>({...c,text:'changed'});
    assert.equal(multiple?mounted.sequence(captured,controls,[0,1],null):mounted.add(captured,'A'),false);
    assert.equal(mutations(),0);
  }
});

class Element{
  constructor(tag){this.tag=tag;this.children=[];this.parent=null;this.dataset={};this.style={};this.handlers={};this.textContent='';}
  append(...nodes){for(const n of nodes){n.parent=this;this.children.push(n);}}
  prepend(node){node.parent=this;this.children.unshift(node);}
  before(node){const list=this.parent.children;node.parent=this.parent;list.splice(list.indexOf(this),0,node);}
  after(node){const list=this.parent.children;node.parent=this.parent;list.splice(list.indexOf(this)+1,0,node);}
  closest(tag){return this.tag===tag?this:this.parent?.closest(tag);}
  replaceChildren(){for(const node of this.children)node.parent=null;this.children=[];}
  setAttribute(){}
  addEventListener(name,fn){(this.handlers[name]??=[]).push(fn);}
  fire(name){return Promise.all((this.handlers[name]??[]).map(fn=>fn({type:name})));}
  querySelector(selector){
    const key=selector==='[data-mogrt-plain-title]'?'mogrtPlainTitle':null;
    if(key&&this.dataset[key])return this;
    return this.children.map(c=>c.querySelector(selector)).find(Boolean)??null;
  }
  showModal(){this.open=true;}
  close(){this.open=false;} // deliberately delay the actual close event
}
class Option extends Element{constructor(label,value){super('option');this.textContent=label;this.value=value;}}
function dialogFixture(){
  const ids={};
  for(const name of ['mogrt-dialog','mogrt-file','mogrt-status','mogrt-report','ui-language','mogrt-open',
    'mogrt-title','mogrt-hint','mogrt-label','mogrt-close'])ids[name]=new Element(name==='mogrt-dialog'?'dialog':'div');
  const dialog=ids['mogrt-dialog'];dialog.open=false;
  const label=new Element('label');label.append(ids['mogrt-file']);dialog.append(label);
  ids['ui-language'].value='en';
  let context={id:'first',at:2,revision:1,fps:30},calls=[];
  const pending=[];const nodes=[];
  const win={};
  const env={window:win,document:{getElementById:id=>ids[id],createElement:tag=>{const n=new Element(tag);nodes.push(n);return n;}},
    Option,AbortController,fetch:(route,options)=>new Promise(resolve=>{pending.push({route,options,resolve});})};
  vm.createContext(env);vm.runInContext(fs.readFileSync(path.join(root,'static/mogrt-inspect.js'),'utf8'),env);
  win.CutStudioMogrtText.mount({context:()=>context,add:(ctx,value)=>{calls.push([ctx.id,ctx.revision,value]);return true;},
    sequence:(ctx,rows,indices)=>{calls.push([ctx.id,ctx.revision,indices.map(i=>rows[i].value).join('|')]);return true;},
    draft:(ctx,rows,drafts,consent)=>{calls.push([ctx.id,ctx.revision,JSON.parse(JSON.stringify(drafts)),consent]);return true;}});
  const file=()=>{ids['mogrt-file'].files=[{name:'fixture.mogrt',size:1}];return ids['mogrt-file'].fire('change');};
  const resolve=(n,value,localized=false)=>pending[n].resolve({ok:true,json:async()=>({
    name:'Fixture',apiVersion:'1.7',fonts:[],effects:[],fileTypes:[],renderers:[],
    controls:[{label:'First',type:6,kind:'text',value,
      ...(localized?{defaultLocale:'en_US',localizations:[{locale:'en_US',text:value},{locale:'ko_KR',text:'선택'}]}:{})},
      {label:'Second',type:6,kind:'text',value:'B',...(localized?{defaultLocale:'en_US',localizations:[{locale:'en_US',text:'B'},{locale:'ko_KR',text:'두번째'}]}:{})}]
  })});
  return {ids,dialog,nodes,pending,calls,file,resolve,setContext:x=>{context=x;}};
}
test('actual dialog callbacks invalidate old request on close intent and rapid reopen',async()=>{
  const d=dialogFixture();await d.ids['mogrt-open'].fire('click');
  const toggle=d.nodes.find(n=>n.id==='mogrt-localized-text');toggle.checked=true;await toggle.fire('change');
  const old=d.file();assert.equal(d.pending[0].route,'/api/exchange/mogrt/inspect-localized');
  await d.ids['mogrt-close'].fire('click');assert.equal(d.pending[0].options.signal.aborted,true);
  d.setContext({id:'new',at:3,revision:9,fps:30});await d.ids['mogrt-open'].fire('click');
  // Even a delayed close event from the previous dialog cannot invalidate
  // the newly opened token. The old response ignores AbortSignal deliberately.
  await d.dialog.fire('close');
  const fresh=d.file();assert.equal(d.pending[1].route,'/api/exchange/mogrt/inspect');
  d.resolve(0,'Old',true);await old;
  assert.equal(d.ids['mogrt-report'].children.length,0);
  d.resolve(1,'Fresh');await fresh;
  const action=d.ids['mogrt-report'].querySelector('[data-mogrt-plain-title]');
  assert.ok(action);await action.fire('click');assert.deepEqual(d.calls,[['new',9,'Fresh']]);
});

test('actual dialog callbacks reject detached old title actions and cancel pending requests',async()=>{
  const d=dialogFixture();await d.ids['mogrt-open'].fire('click');
  const toggle=d.nodes.find(n=>n.id==='mogrt-localized-text');toggle.checked=true;await toggle.fire('change');
  const old=d.file();d.resolve(0,'Old',true);await old;
  const choice=d.nodes.find(n=>n.dataset.mogrtSourceLocale==='0');
  const choice2=d.nodes.find(n=>n.dataset.mogrtSourceLocale==='1');
  choice.value=choice2.value='ko_KR';await choice.fire('change');await choice2.fire('change');
  const oldAction=d.ids['mogrt-report'].querySelector('[data-mogrt-plain-title]');
  const oldSequence=d.nodes.find(n=>n.dataset.mogrtTitleSequence==='1');
  for(const n of d.nodes.filter(n=>n.dataset.mogrtSequenceIndex!==undefined)){n.checked=true;await n.fire('change');}
  assert.equal(oldAction.disabled,false);assert.equal(oldSequence.disabled,false);
  // Simulate external close before a queued close event then immediate open.
  d.dialog.close();d.setContext({id:'new',at:5,revision:9,fps:30});await d.ids['mogrt-open'].fire('click');
  await oldAction.fire('click');await oldSequence.fire('click');assert.deepEqual(d.calls,[]);
  const pending=d.file();await d.dialog.fire('cancel');assert.equal(d.pending[1].options.signal.aborted,true);
  d.resolve(1,'Canceled');await pending;assert.equal(d.ids['mogrt-report'].children.length,0);
});

test('dialog captures an immutable context snapshot at open, not a mutable reference',async()=>{
  const d=dialogFixture(),context={id:'captured',at:2,revision:4,fps:30};
  d.setContext(context);await d.ids['mogrt-open'].fire('click');
  context.id='mutated';context.revision=99;
  const p=d.file();d.resolve(0,'Text');await p;
  const action=d.ids['mogrt-report'].querySelector('[data-mogrt-plain-title]');
  await action.fire('click');assert.deepEqual(d.calls,[['captured',4,'Text']]);
});


test('actual mounted draft applies one transaction with explicit native values and rejects stale/invalid input',()=>{
  const drafts=[{index:1,text:'B edited',duration:5,fontSize:123,color:'#001122'},
    {index:0,text:'한글\r\n편집',duration:2,fontSize:16,color:'#ee6611'}];
  const {env,mounted,mutations}=editorCallbacks(), captured=mounted.context(), before=JSON.stringify(env.project);
  assert.equal(mounted.draft(captured,controls,drafts,false),false);
  assert.equal(mounted.draft({...captured,revision:99},controls,drafts,true),false);
  assert.equal(mounted.draft(captured,controls,[{...drafts[0],duration:999}],true),false);
  assert.equal(JSON.stringify(env.project),before);assert.equal(mutations(),0);
  assert.equal(mounted.draft(captured,controls,drafts,true),true);assert.equal(mutations(),1);
  const rows=JSON.parse(JSON.stringify(env.project.clips.slice(1)));
  assert.deepEqual(rows.map(({text,duration,fontSize,color,start})=>({text,duration,fontSize,color,start})),[
    {text:'한글\n편집',duration:2,fontSize:16,color:'#ee6611',start:2},
    {text:'B edited',duration:5,fontSize:123,color:'#001122',start:4}]);
  assert.ok(rows.every(r=>r.kind==='text'&&r.trackId==='ordinary'));
});

test('native draft UI has clear bilingual consent, edits, consent invalidation and locale reset',async()=>{
  for(const language of ['ko','en']){
    const d=dialogFixture();d.ids['ui-language'].value=language;
    await d.ids['mogrt-open'].fire('click');
    const toggle=d.nodes.find(n=>n.id==='mogrt-localized-text');
    toggle.checked=true;await toggle.fire('change');
    const pending=d.file();d.resolve(0,'Original',true);await pending;
    const field=(key,value)=>d.nodes.find(n=>n.dataset[key]===value);
    const choice=field('mogrtSourceLocale','0'),check=field('mogrtDraftIndex','0'),
      editor=field('mogrtDraftText','0'),size=field('mogrtDraftSize','0'),
      duration=field('mogrtDraftDuration','0'),color=field('mogrtDraftColor','0'),
      consent=field('mogrtDraftConsent','1'),apply=field('mogrtDraftApply','1');
    assert.ok(check.disabled&&apply.disabled);
    assert.match(apply.textContent,language==='en'?/Apply selected/:/초안 적용/);
    choice.value='ko_KR';await choice.fire('change');assert.equal(editor.value,'선택');
    check.checked=true;await check.fire('change');
    consent.checked=true;await consent.fire('change');assert.equal(apply.disabled,false);
    editor.value='Edited';await editor.fire('input');assert.equal(consent.checked,false);assert.ok(apply.disabled);
    await apply.fire('click');assert.deepEqual(d.calls,[]);
    size.value='88';duration.value='9';color.value='#123456';await size.fire('change');
    consent.checked=true;await consent.fire('change');await apply.fire('click');
    assert.deepEqual(d.calls,[['first',1,[{index:0,text:'Edited',fontSize:88,duration:9,color:'#123456'}],true]]);
    assert.equal(d.dialog.open,false);
    await apply.fire('click');assert.equal(d.calls.length,1);
  }
});
