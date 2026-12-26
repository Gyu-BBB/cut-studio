'use strict';
const fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),assert=require('node:assert/strict'),test=require('node:test');
const source=fs.readFileSync(path.join(__dirname,'../static/exchange.js'),'utf8');
const begin=source.indexOf('  const fcpOpacityIn='),end=source.indexOf('  const checkButton=',begin);
assert.ok(begin>=0&&end>begin);
const profile='fcpxml-static-normal-opacity-v1';
function withFile(){
 let lang='ko',consent=true,safe=true,change=null,current={id:'prior',name:'Project',assets:[{id:'a',type:'video',hasAudio:false},{id:'b',type:'video',hasAudio:true}],clips:[]};
 const nodes={},all=[],calls=[],opened=[],downloads=[],questions=[],events={};
 class E{constructor(){this.events={};this.value='';all.push(this);}set id(v){nodes[v]=this;}addEventListener(k,f){this.events[k]=f;}fire(k){return this.events[k]?.();}click(){if(this.download)downloads.push(this.download);}}
 const base={profile,version:'1.14',hostVerified:false,selectedRegistryClockVerified:true,originalSourceIdentityVerified:false,audioCuts:0,cuts:1,opacityCuts:1};
 const output={...base,xml:'<fcpxml/>',omittedClips:0,omittedEffects:0,omittedMarkers:0,omittedAudioCuts:0,ignoredRange:false,omittedAudioEdits:0};
 const input={...base,projectSaved:false,project:{id:'new',tracks:[{type:'visual'}],clips:[{kind:'video',assetId:'a',volume:1,opacity:.375}]}};
 const env={document:{createElement:()=>new E(),querySelector:()=>null},list:{append(){}},host:{append(){}},tr:(ko,en)=>lang==='ko'?ko:en,
   window:{addEventListener:(k,f)=>events[k]=f,confirm:q=>{questions.push(q);return consent;}},busy:false,getProject:()=>current,
   json:async(route,body)=>{calls.push([route,JSON.parse(JSON.stringify(body))]);let r=route.includes('import')?input:output;return change?change(route,r):r;},
   safeToChange:()=>safe,openUnsavedProject:p=>opened.push(p),notify:()=>{},safeFilename:s=>s,Blob,URL:{createObjectURL:()=> 'blob:test',revokeObjectURL(){}},setTimeout:f=>f()};
 vm.runInNewContext(source.slice(begin,end),env);const file=all.find(x=>x.type==='file');
 return {nodes,file,calls,opened,downloads,questions,setLanguage:v=>{lang=v;events['cutstudio:language']();},setConsent:v=>consent=v,setSafe:v=>safe=v,setChange:v=>change=v,setCurrent:v=>current=v,get current(){return current;},input,output};
}
async function pick(f){f.file.files=[{name:'fixture.fcpxml',size:20,text:async()=>'<fcpxml/>'}];await f.file.fire('change');}
test('bilingual explicit import/export, unsaved open and no project write',async()=>{
 const f=withFile();assert.match(f.nodes['fcpxml-opacity-import'].textContent,/불투명도/);f.setLanguage('en');assert.match(f.nodes['fcpxml-opacity-export'].textContent,/static opacity/);
 await pick(f);assert.deepEqual(f.calls[0],['/api/exchange/fcpxml/import-static-opacity',{profile,xml:'<fcpxml/>',assetIds:['a']}]);
 assert.equal(f.opened[0].id,'new');assert.match(f.questions[0],/unsaved/);
 await f.nodes['fcpxml-opacity-export'].fire('click');
 assert.equal(f.calls[1][0],'/api/exchange/fcpxml/export-static-opacity');assert.deepEqual(f.downloads,['Project-static-opacity.fcpxml']);assert.equal(f.current.id,'prior');
});
test('cancel dirty/stale/wrong profile and unsupported response refuse',async()=>{
 for(const type of ['cancel','dirty','stale','wrong','badClip']){
   const f=withFile();if(type==='cancel')f.setConsent(false);if(type==='dirty')f.setSafe(false);
   if(type==='stale')f.setChange((route,r)=>{f.setCurrent({...f.current,clips:[{}]});return r;});
   if(type==='wrong')f.setChange((route,r)=>({...r,profile:'wrong'}));
   if(type==='badClip')f.setChange((route,r)=>({...r,project:{...r.project,clips:[{...r.project.clips[0],opacity:1.5}]}}));
   await pick(f);assert.equal(f.opened.length,0,type);assert.ok(f.calls.every(([r])=>r!=='/api/save'));
 }
 const f=withFile();f.setChange((route,r)=>({...r,omittedEffects:1}));await f.nodes['fcpxml-opacity-export'].fire('click');assert.equal(f.downloads.length,0);
});
