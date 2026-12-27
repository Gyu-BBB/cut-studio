'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),vm=require('node:vm'),fs=require('node:fs'),path=require('node:path');
const {plan}=require('../static/clip-batch-move.js');
const clone=p=>JSON.parse(JSON.stringify(p));
function sample(fps=30){
  const clip=(id,kind,trackId,start,length,extra={})=>({id,kind,trackId,start:start/fps,duration:length/fps,sourceIn:3/fps,assetId:id,...extra});
  return {id:'p',fps,tracks:[{id:'v',type:'visual',name:'Video'},{id:'a',type:'audio',name:'Audio'},{id:'v2',type:'visual',name:'Pictures'}],
    clips:[clip('v1','video','v',10,5,{assetId:'shared',audioDetached:true,avPeerId:'a1'}),
      clip('a1','audio','a',10,5,{assetId:'shared',audioFromVideo:true,avOriginId:'v1',avPeerId:'v1'}),
      clip('i1','image','v',20,5,{sourceIn:0,opacity:.7}),clip('t1','text','v2',11,4,{sourceIn:0,text:'title'}),
      clip('other','image','v',45,5,{sourceIn:0}),clip('sound','audio','a',40,5)]};
}
const run=(p,ids=['v1','i1'],delta=15,maxFrame=60)=>plan({clips:p.clips,tracks:p.tracks,ids,delta,fps:p.fps,maxFrame});
test('five native clocks, same-lane delta, selected old positions ignored, linked peer auto included, input unchanged',()=>{
  for(const fps of [24,25,30,50,60]){
    const p=sample(fps),before=clone(p),result=run(p);
    assert.deepEqual(result.changes.map(c=>[c.id,c.trackId,c.beforeFrame,c.afterFrame,c.linkedAdded]),[
      ['v1','v',10,25,false],['a1','a',10,25,true],['i1','v',20,35,false]]);
    assert.deepEqual(result.changes.map(c=>c.start),[25/fps,25/fps,35/fps]);assert.deepEqual(p,before);
    assert.deepEqual(run(p,['i1','v1'],10).changes.map(c=>c.afterFrame),[20,20,30]);
    assert.deepEqual(run(p,['a1','v1','i1'],15).changes.map(c=>c.linkedAdded),[false,false,false]);
    assert.deepEqual(run(p,['v1','i1'],-10).changes.map(c=>c.afterFrame),[0,0,10]);
    assert.deepEqual(run(p,['v1','t1'],1).changes.map(c=>c.id),['v1','a1','t1']);
  }
});
test('all-or-nothing collision, linked source and lock, bounds, special profiles, malformed selection',()=>{
  const cases=[
    ['overlap',p=>{},['v1','i1'],21],['overlap',p=>{},['v1','i1'],27],
    ['overlap',p=>p.clips[2].start=14/p.fps],['overlap',p=>p.clips[4].start=12/p.fps],
    ['locked',p=>p.tracks[0].locked=true],['locked',p=>p.tracks[1].locked=true],
    ['link',p=>p.clips[1].avPeerId='bad'],['link',p=>p.clips[1].sourceIn=4/p.fps],
    ['link',p=>p.clips[1].assetId='other'],['link',p=>p.clips[1].start=11/p.fps],
    ['link',p=>p.clips[5].avPeerId='v1'],
    ['geometry',p=>{},['v1','i1'],-11],['geometry',p=>{},['v1','i1'],36],
    ['geometry',p=>p.clips[2].duration=5.5/p.fps],['geometry',p=>p.clips[4].start=NaN],
    ['offset',p=>{},['v1','i1'],0],['offset',p=>{},['v1','i1'],1.5],['offset',p=>p.fps=29.97],
    ['selection',p=>{},['v1','v1']],['selection',p=>{},['v1','missing']],['selection',p=>{},['v1']],
    ['selection',p=>p.clips.push(clone(p.clips[0]))],
    ['special',p=>p.tracks[0].psdRaster={ordinaryExact:true}],['special',p=>p.tracks[0].role='caption'],
    ['special',p=>p.clips[0].multicamGroup={groupId:'g'}],['special',p=>p.clips[3].trackMatte={track:'v',mode:'alpha'}],
    ['transition',p=>p.clips[0].transition={fromId:'other'}],['transition',p=>p.clips[4].transition={fromId:'i1'}],
    ['transition',p=>p.clips[5].audioCrossfade={fromId:'a1'}]
  ];
  for(const [reason,edit,ids,delta] of cases){
    const p=sample();edit(p);const before=JSON.stringify(p);
    assert.deepEqual(run(p,ids,delta),{error:reason},reason+' '+edit);
    assert.equal(JSON.stringify(p),before);
  }
});
test('mocked accessible bilingual multi-select, linked preview, cancel/stale/refusal and one commit',()=>{
  const nodes={},events={},notices=[],applied=[];
  class Node{
    constructor(tag){this.tag=tag;this.handlers={};this.children=[];this.dataset={};this.attrs={};this.value='';this.open=false;this.checked=false;this.disabled=false;}
    set id(v){this._id=v;nodes[v]=this;}get id(){return this._id;}
    get valueAsNumber(){return this.value===''?NaN:Number(this.value);}
    append(n){this.children.push(n);}replaceChildren(){this.children=[];}
    setAttribute(k,v){this.attrs[k]=v;}addEventListener(k,f){this.handlers[k]=f;}
    fire(k){this.handlers[k]?.({preventDefault(){}});}focus(){this.focused=true;}
    showModal(){this.open=true;}close(){this.open=false;this.fire('close');}
  }
  let p=sample(),rev=0,lang='ko',busy=false;const opener=new Node('button');opener.id='clip-batch-move';
  const document={body:new Node('body'),createElement:tag=>new Node(tag),getElementById:k=>nodes[k]};
  const win={addEventListener:(k,f)=>events[k]=f};
  vm.runInNewContext(fs.readFileSync(path.join(__dirname,'../static/clip-batch-move.js'),'utf8'),{window:win,document});
  win.CutStudioClipBatchMove.mount({getProject:()=>p,getSelection:()=> 'v1',getRevision:()=>rev,label:c=>c.id,stop(){},busy:()=>busy,
    apply:changes=>{applied.push(clone(changes));for(const row of changes)p.clips.find(c=>c.id===row.id).start=row.start;rev++;return true;},
    notify:(message,error)=>notices.push({message,error}),maxTime:2,language:()=>lang});
  const dialog=nodes['clip-batch-move-dialog'],form=dialog.children[1],list=nodes['clip-batch-move-list'],offset=nodes['clip-batch-move-offset'],
    submit=nodes['clip-batch-move-apply'],status=nodes['clip-batch-move-status'],preview=nodes['clip-batch-move-preview'];
  const box=id=>list.children[1].children.map(row=>row.children[0]).find(b=>b.dataset.clipId===id);
  const select=()=>{box('i1').checked=true;box('i1').fire('change');offset.value='15';offset.fire('input');};
  assert.equal(opener.textContent,'여러 클립 이동');opener.fire('click');
  assert.equal(dialog.attrs['aria-labelledby'],'clip-batch-move-heading');assert.equal(box('v1').checked,true);assert.ok(box('v1').focused);
  assert.equal(submit.disabled,true);select();assert.equal(submit.disabled,false);
  assert.equal(preview.children.length,3);assert.match(preview.children[1].children[1].textContent,/링크로 자동 포함/);
  lang='en-US';events['cutstudio:language']();assert.equal(opener.textContent,'Move multiple clips');assert.match(preview.children[1].children[1].textContent,/Linked peer included/);
  dialog.close();assert.equal(applied.length,0);
  opener.fire('click');select();rev++;form.fire('submit');assert.equal(applied.length,0);assert.match(status.textContent,/project changed/i);dialog.close();
  opener.fire('click');select();offset.value='21';offset.fire('input');assert.equal(submit.disabled,true);form.fire('submit');assert.equal(applied.length,0);
  offset.value='15';offset.fire('input');assert.equal(submit.disabled,false);
  offset.value='10';form.fire('submit');assert.equal(applied.length,0);offset.value='15';offset.fire('input');
  const before=clone(p);form.fire('submit');assert.equal(applied.length,1);assert.equal(dialog.open,false);
  assert.equal(notices.at(-1).error,false);assert.match(notices.at(-1).message,/One Undo/);
  for(const c of p.clips){const original=before.clips.find(o=>o.id===c.id);const moved=['v1','a1','i1'].includes(c.id);
    assert.equal(c.start,moved?(Math.round(original.start*p.fps)+15)/p.fps:original.start);
    assert.deepEqual({...c,start:original.start},original);}
});
test('wiring is one old snapshot/mutate route, no new native schema or direct writes',()=>{
 const editor=fs.readFileSync(path.join(__dirname,'../static/editor.js'),'utf8'),html=fs.readFileSync(path.join(__dirname,'../static/index.html'),'utf8'),server=fs.readFileSync(path.join(__dirname,'../server.py'),'utf8');
 const block=editor.slice(editor.indexOf('window.CutStudioClipBatchMove?.mount('),editor.indexOf('window.CutStudioPrecisionEdit?.mount('));
 assert.equal((block.match(/\bmutate\(/g)||[]).length,1);assert.match(block,/c\.start=patches\.get\(c\.id\)\.start/);
 assert.match(editor,/function mutate\(step\) \{\s*if\(project\.version===groups\?\.VERSION\)return mutateGrouped\(step\);\s*remember\(\); step\(\); cleanupMedia\(\); renderAll\(\);\s*\}/);
 assert.match(editor,/function snapshot\(\) \{ return clone\(\{project,selected,activeTrack\}\); \}/);
 assert.match(html,/<script defer src="\/clip-batch-move\.js"><\/script>/);assert.match(server,/'av-link\.js','clip-groups\.js','clip-batch-move\.js','ase-swatches\.js'/);
});
