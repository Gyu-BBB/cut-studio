'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const api=require('../static/scene-subclips.js');
const aid='a'.repeat(32),binding={assetId:aid,fps:30,sourceFrames:18,sourceSha256:'1'.repeat(64),metadataSha256:'2'.repeat(64)};
const ranges=[{inFrame:0,outFrame:4},{inFrame:4,outFrame:9},{inFrame:9,outFrame:12},{inFrame:12,outFrame:18}];
const plan={algorithm:'rgb-mean-hard-cut-v1',threshold:50,binding,ranges};
const existing=[{id:'old',name:'Scene 01',assetId:aid}],before=JSON.stringify({plan,existing});
const p=api.proposal(plan,aid,30,18,existing,true);assert.deepEqual(p.rows.map(r=>r.name),['Scene 02','Scene 03','Scene 04','Scene 05']);
assert.deepEqual(api.proposal(plan,aid,30,18,[],false).rows.map(r=>r.name),['장면 01','장면 02','장면 03','장면 04']);
let n=0;const rows=api.finalize(p,binding,existing,()=>`new-${++n}`);assert.deepEqual(rows.map(r=>[r.inFrame,r.outFrame]),[[0,4],[4,9],[9,12],[12,18]]);
assert.ok(rows.every(r=>r.sourceSha256===binding.sourceSha256&&r.metadataSha256===binding.metadataSha256));
assert.equal(api.finalize(p,{...binding,sourceSha256:'3'.repeat(64)},existing,()=> 'new'),null);
assert.equal(api.finalize(p,{...binding,metadataSha256:'3'.repeat(64)},existing,()=> 'new'),null);
assert.equal(api.finalize(p,binding,existing,()=> 'old'),null);
// Python casefold maps several non-ASCII names to ASCII or shared forms.
// Do not admit them into this deliberately narrow name generator.
for(const name of ['ſcene 01','Key','Straße','İnput','Σurface','scene\u0301','장면\u1100']){
 const unsafe=[{...existing[0],name}];
 assert.equal(api.proposal(plan,aid,30,18,unsafe,true),null);
 assert.equal(api.finalize(p,binding,unsafe,()=> 'new-id'),null);
}
const ascii=[{...existing[0],name:'sCeNe 01'}],hangul=[{...existing[0],name:'장면 01'}];
assert.equal(api.proposal(plan,aid,30,18,ascii,true).rows[0].name,'Scene 02');
const kr=api.proposal(plan,aid,30,18,hangul,false);assert.equal(kr.rows[0].name,'장면 02');
let kid=0;assert.equal(api.finalize(kr,binding,hangul,()=>`kr-${++kid}`).length,4);
assert.equal(api.proposal(plan,aid,30,18,[...ascii,{...ascii[0],id:'another',name:'SCENE 01'}],true),null);

for(const bad of [{...plan,threshold:51},{...plan,ranges:[{inFrame:1,outFrame:18}]},{...plan,ranges:[ranges[0],{inFrame:5,outFrame:18}]},{...plan,ranges:[ranges[0],{inFrame:4,outFrame:17}]}])assert.equal(api.proposal(bad,aid,30,18,existing,true),null);
assert.deepEqual(api.proposal({...plan,ranges:[]},aid,30,18,existing,true).rows,[]);
assert.equal(api.proposal(plan,aid,30,17,existing,true),null);assert.equal(api.proposal(plan,aid,30,18,[{...existing[0],assetId:'b'.repeat(32)}],true),null);
assert.equal(JSON.stringify({plan,existing}),before);
const read=n=>fs.readFileSync(path.join(__dirname,'..',n),'utf8');
const editor=read('static/editor.js'),html=read('static/index.html');assert.ok(html.includes('id="source-scene-subclips"')&&html.includes('src="/scene-subclips.js"'));
assert.ok(editor.includes("json('/api/subclips/scene-plan'")&&editor.includes('sceneSubclipCurrent(context)')&&editor.includes('api.finalize(proposal,fresh,existing,uid)'));
// Actual mounted editor handler in an isolated lexical mock, not a browser.
const vm=require('node:vm'),start=editor.indexOf('  function sceneSubclipContext('),end=editor.indexOf('  async function openReferenceSubclip(',start);
assert.ok(start>=0&&end>start);
function harness(mode,version=3){
 const a={id:aid,type:'video',hasAudio:false,width:1280,height:720,duration:.6},project={id:'initial',version,fps:30,assets:[a],clips:[],...(version===3?{subclips:[]}: {})};
 const overlay={open:true,close(){this.open=false;}},state={requests:[],confirms:0,mutations:0,loaded:0,errors:0,notices:0},btn={disabled:false,addEventListener:(e,f)=>{assert.equal(e,'click');state.click=f;}};
 let ix=0;const env={project,projectGeneration:1,revision:5,subclipPending:false,playing:false,drag:null,timelineScrubbing:false,saving:false,importing:false,exporting:false,
  sourceSession:{asset:a,node:{paused:true,seeking:false},projectId:project.id,projectRef:project,revision:5},
  $:id=>id==='source-overlay'?overlay:id==='source-scene-subclips'?btn:null,
  subclipSupported:x=>x===a,subclipOrdinary:()=>true,subclipStateValid:x=>x.version===3&&x.subclips.length<=64,
  unitFrames:()=>18,locale:()=> 'en-US',subclipText:(_,en)=>en,window:{CutStudioSceneSubclips:api,confirm:text=>{state.confirms++;assert.ok(text.includes('[0, 4)'));if(mode==='staleConfirm')env.revision++;return mode!=='cancel';}},
  uid:()=>`id-${++ix}`,clone:x=>JSON.parse(JSON.stringify(x)),notify:()=>state.notices++,alertError:()=>state.errors++,
  mutate:f=>{state.mutations++;f();},loadProject:p=>{state.loaded++;env.project=p;},changed:()=>{},updateTitle:()=>{},
  json:async(route,body)=>{assert.equal(body.assetId,aid);assert.equal(body.fps,30);state.requests.push(route);
   if(route.endsWith('scene-plan')){if(mode==='stalePlan')env.revision++;if(mode==='noCuts')return {...plan,ranges:[]};return plan;}
   assert.ok(route.endsWith('source-proof'));if(mode==='staleFresh')env.revision++;return mode==='sourceChanged'?{...binding,sourceSha256:'3'.repeat(64)}:binding;}
 };
 vm.runInNewContext(editor.slice(start,end),env,{timeout:1500});assert.equal(typeof state.click,'function');
 return {env,state,btn,overlay,project};
}
(async()=>{
 for(const flag of ['playing','drag','timelineScrubbing','saving','importing','exporting','subclipPending']){
  const h=harness('success');h.env[flag]=true;await h.state.click();assert.equal(h.state.requests.length,0);
 }
 for(const field of ['projectRef','projectId','revision']){const h=harness('success');h.env.sourceSession[field]=null;await h.state.click();assert.equal(h.state.requests.length,0);}
 for(const mode of ['cancel','noCuts','stalePlan','staleConfirm','staleFresh','sourceChanged']){
  const h=harness(mode);await h.state.click();assert.equal(h.state.mutations,0);assert.equal(h.state.loaded,0);assert.equal(h.project.subclips.length,0);
  assert.equal(h.state.requests.length,['staleFresh','sourceChanged'].includes(mode)?2:1);assert.equal(h.btn.disabled,false);assert.equal(h.env.subclipPending,false);
 }
 const h=harness('success');await h.state.click();assert.equal(h.state.confirms,1);assert.equal(h.state.requests.length,2);assert.equal(h.state.mutations,1);assert.equal(h.state.loaded,0);
 assert.deepEqual(JSON.parse(JSON.stringify(h.project.subclips.map(x=>[x.inFrame,x.outFrame]))),[[0,4],[4,9],[9,12],[12,18]]);assert.equal(h.overlay.open,false);assert.deepEqual(h.project.clips,[]);
 const promoted=harness('success',1);await promoted.state.click();assert.equal(promoted.state.mutations,0);assert.equal(promoted.state.loaded,1);
 assert.equal(promoted.project.version,1);assert.equal(promoted.env.project.version,3);assert.notEqual(promoted.env.project.id,promoted.project.id);assert.equal(promoted.env.project.subclips.length,4);
 console.log('KDL_SCENE_SUBCLIPS_UI_PURE_PASS');
})().catch(()=>{process.exitCode=1;});
