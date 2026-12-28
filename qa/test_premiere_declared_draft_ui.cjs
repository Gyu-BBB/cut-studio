'use strict';
// Actual mounted DOM callbacks, pure mocked events/HTTP/project state.
const fs=require('node:fs'),vm=require('node:vm'),test=require('node:test'),assert=require('node:assert/strict'),crypto=require('node:crypto');
const source=fs.readFileSync(require('node:path').join(__dirname,'../static/premiere-declared-draft.js'),'utf8');
const profile='cut-studio-premiere-declared-clock-native-draft-v1',planProfile='cut-studio-premiere-declared-clock-plan-v1';
const cuts=[{mediaObjectOrdinal:1,startFrame:0,endFrameExclusive:4,declaredSourceInFrame:2,declaredSourceOutFrameExclusive:6},{mediaObjectOrdinal:2,startFrame:7,endFrameExclusive:10,declaredSourceInFrame:11,declaredSourceOutFrameExclusive:14}];
const d0='a'.repeat(64),d1='b'.repeat(64);
function fixture(multitrack=false){
 const profile=multitrack?'cut-studio-premiere-declared-clock-native-draft-v2-multitrack':'cut-studio-premiere-declared-clock-native-draft-v1';
 const planProfile=multitrack?'cut-studio-premiere-declared-clock-plan-v2-multitrack':'cut-studio-premiere-declared-clock-plan-v1';
 const cutRows=multitrack?[{...cuts[0],trackOrdinal:1},{...cuts[1],trackOrdinal:2,startFrame:2,endFrameExclusive:5}]:cuts;
 const extra=multitrack?{trackCount:2}:{};
 let language='ko',current={version:1,id:'prior',clips:[],assets:[{id:'A',type:'video',hasAudio:false,name:'a'},{id:'B',type:'video',hasAudio:false,name:'b'},{id:'X',type:'video',hasAudio:true,name:'not silent'}]},consent=true,safe=true,change=null;
 const elements=[],calls=[],opened=[],notices=[],questions=[],events={};
 class E{
 constructor(tag){this.tag=tag;this.children=[];this.events={};this.values='';this.style={};this.value='';this.open=false;elements.push(this);}
 append(...items){this.children.push(...items);}
 replaceChildren(){this.children=[];}
 addEventListener(k,f){this.events[k]=f;}
 setAttribute(){}
 fire(k){return this.events[k]?.();}
 showModal(){this.open=true;}
 close(){this.open=false;this.fire('close');}
 click(){this.clicked=true;}
 }
 const reply=(route,b)=>{
 if(route.endsWith('describe'))return {profile,...extra,projectSha256:b.projectSha256,projectRevision:38,fps:25,mediaObjectCount:2,cutCount:2,sources:[{mediaObjectOrdinal:1,minDeclaredSourceInTicks:'1',maxDeclaredSourceOutTicks:'2'},{mediaObjectOrdinal:2,minDeclaredSourceInTicks:'3',maxDeclaredSourceOutTicks:'4'}],sourceOriginsOperatorDeclared:true,mediaOpened:false,hostVerified:false,projectSaved:false};
 if(route.endsWith('/preview')&&!route.includes('native-draft'))return {profile:planProfile,...extra,fps:25,mediaObjectCount:2,cutCount:2,planDigest:d0,sourceIdentityVerified:false,mediaOpened:false,nativeImportSupported:false,projectModified:false,cuts:cutRows};
 const r={profile,...extra,...(multitrack?{trackOrder:'bottom-first'}:{}),planDigest:d0,confirmationDigest:d1,width:1280,height:720,fps:25,cuts:cutRows,sources:['A','B'].map((assetId,i)=>({assetId,mediaObjectOrdinal:i+1,frameCount:48,sourceSha256:d0,metadataSha256:d1,byteCount:100})),selectedRegistryBytesAndClockVerified:true,sourceOriginsAndAssociationOperatorDeclared:true,originalAdobeSourceIdentityVerified:false,hostVerified:false,projectSaved:false};
 if(route.endsWith('confirm'))r.project={version:1,id:'new',width:1280,height:720,fps:25,tracks:multitrack?[{id:'v1',type:'visual'},{id:'v2',type:'visual'}]:[{id:'v1',type:'visual'}],assets:[{id:'A'},{id:'B'}],clips:cutRows.map((c,i)=>({id:'picture-'+(i+1),trackId:'v'+(multitrack?c.trackOrdinal:1),kind:'video',assetId:['A','B'][i],start:c.startFrame/25,sourceIn:c.declaredSourceInFrame/25,duration:(c.endFrameExclusive-c.startFrame)/25,volume:0}))};
 return r;};
 const context={window:{confirm:q=>{questions.push(q);return consent;},addEventListener:(k,f)=>events[k]=f},
 document:{createElement:t=>new E(t),body:new E('body'),querySelector:()=>elements.find(e=>e.tag==='dialog'&&e.open)||null},crypto:crypto.webcrypto,btoa,Uint8Array,JSON,Error,Number,String,Array,Set,Object};
 vm.runInNewContext(source,context);
 context.window.CutStudioPremiereDeclaredDraft.mount({list:new E('list'),host:new E('host'),tr:(ko,en)=>language==='ko'?ko:en,
 multitrack,getProject:()=>current,notify:n=>notices.push(n),openUnsavedProject:p=>opened.push(p),safeToChange:()=>safe,
 json:async(route,b)=>{calls.push([route,JSON.parse(JSON.stringify(b))]);const r=reply(route,b);return change?change(route,r):r;}});
 const by=k=>elements.find(x=>x.id==='premiere-declared-draft-'+k+(multitrack?'-multi':''));
 const choose=async()=>{const f=by('file');f.files=[{name:'synthetic.prproj',size:3,arrayBuffer:async()=>new Uint8Array([1,2,3]).buffer}];await f.fire('change');
 by('canvas').value='1280x720';const inputs=elements.filter(e=>e.tag==='input'&&e.type==='text'),selects=elements.filter(e=>e.tag==='select'&&e!==by('canvas'));
 inputs[0].value='100';inputs[1].value='48';inputs[2].value='200';inputs[3].value='48';selects[0].value='A';selects[1].value='B';
 return {inputs,selects};};
 return {choose,by,calls,opened,notices,questions,elements,setLanguage:l=>{language=l;events['cutstudio:language']();},setConsent:v=>consent=v,setSafe:v=>safe=v,
 setCurrent:v=>{current=v;},get current(){return current;},setChange:v=>change=v};
}
test('mounted bilingual explicit selection, plan and digest, new unsaved project only',async()=>{
 const f=fixture();assert.match(f.by('open').textContent,/제한/);f.setLanguage('en');assert.match(f.by('open').textContent,/limited/);
 const {selects}=await f.choose();assert.deepEqual(selects.map(s=>s.children.map(x=>x.value)),[['','A','B'],['','A','B']]);
 await f.by('preview').fire('click');assert.equal(f.calls.length,3);assert.equal(f.calls[1][1].sourceClocks[0].originTicks,'100');assert.equal(f.calls[2][1].planDigest,d0);
 assert.equal(f.opened.length,0);assert.equal(f.by('confirm').disabled,false);
 await f.by('confirm').fire('click');assert.equal(f.calls.length,4);assert.equal(f.calls[3][1].confirmationDigest,d1);assert.equal(f.opened[0].id,'new');assert.equal(f.current.id,'prior');
 assert.ok(f.calls.every(x=>!x[0].includes('/save')));assert.match(f.questions[1],/unsaved/);
});
test('cancel, invalid mapping, stale and bad response never open',async()=>{
 for(const kind of ['duplicate','cancel','stale','badResponse','safeCancel','mutatedInput','wrongProject','close']){
  const f=fixture();const {selects,inputs}=await f.choose();
  if(kind==='duplicate')selects[1].value='A';
  if(kind==='cancel')f.setConsent(false);
  if(kind==='stale')f.setChange((route,r)=>{if(route.endsWith('native-draft-preview'))f.setCurrent({...f.current,clips:[{}]});return r;});
  if(kind==='badResponse')f.setChange((route,r)=>route.endsWith('native-draft-preview')?{...r,hostVerified:true}:r);
  await f.by('preview').fire('click');
  if(kind==='safeCancel')f.setSafe(false);
  if(kind==='mutatedInput'){inputs[0].value='101';inputs[0].fire('input');}
  if(kind==='wrongProject')f.setChange((route,r)=>route.endsWith('native-draft-confirm')?{...r,project:{...r.project,id:'prior'}}:r);
  if(kind==='close')f.by('close').fire('click');
  await f.by('confirm').fire('click');assert.equal(f.opened.length,0,kind);assert.ok(f.calls.every(x=>!x[0].includes('/save')));
 }
});
test('new flow independently mounted and old preview retained',()=>{
 const root=require('node:path').join(__dirname,'..');
 assert.match(fs.readFileSync(root+'/static/exchange.js','utf8'),/CutStudioPremiereDeclaredDraft\?\.mount/);
 assert.match(fs.readFileSync(root+'/static/index.html','utf8'),/premiere-declared-draft\.js/);
 const server=fs.readFileSync(root+'/server.py','utf8');
 assert.match(server,/premiere-declared-clock\/preview/);assert.match(server,/['"]premiere-declared-draft\.js['"]/);
});

test('multitrack explicit stack and overlapping cuts, reject reordered track or altered binding',async()=>{
 const f=fixture(true);assert.match(f.by('open').textContent,/다중 트랙/);await f.choose();await f.by('preview').fire('click');
 assert.equal(f.calls.length,3);assert.ok(f.calls.every(x=>x[0].includes('clock-multitrack/')));assert.equal(f.calls[2][1].trackOrder,'bottom-first');
 await f.by('confirm').fire('click');assert.equal(f.opened.length,1);assert.deepEqual(Array.from(f.opened[0].clips,c=>c.trackId),['v1','v2']);assert.equal(f.current.id,'prior');
 for(const kind of ['reorderedTracks','alteredCut','badStack','dirtyDeclined','staleConsent','changedProject','changedMapping']){const g=fixture(true);const {selects}=await g.choose();await g.by('preview').fire('click');
  if(kind==='dirtyDeclined')g.setSafe(false);
  if(kind==='changedProject')g.setCurrent({...g.current,id:'other'});
  if(kind==='changedMapping'){selects[0].value='B';selects[0].fire('change');}
  if(kind==='staleConsent')g.setConsent(false);
  g.setChange((route,r)=>{if(!route.endsWith('confirm'))return r;
   if(kind==='reorderedTracks')return {...r,project:{...r.project,tracks:[...r.project.tracks].reverse()}};
   if(kind==='alteredCut')return {...r,cuts:r.cuts.map(c=>({...c,trackOrdinal:1}))};
   return {...r,trackOrder:'top-first'};});await g.by('confirm').fire('click');assert.equal(g.opened.length,0,kind);
 }
});
