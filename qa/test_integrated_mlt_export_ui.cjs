'use strict';
// Actual mounted export callback isolated from unrelated exchange UI;
// mocked DOM/fetch only, no browser, registered media or network.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm'),path=require('node:path'),test=require('node:test');
const source=fs.readFileSync(path.join(__dirname,'../static/exchange.js'),'utf8');
const begin=source.indexOf('  const mltExport='),end=source.indexOf('  const premiere=',begin);
assert.ok(begin>=0&&end>begin);
const MLT_V1='cut-studio-mlt-elementary-v1',MLT_V2='cut-studio-mlt-elementary-native-profiles-v2';
assert.ok(source.includes("const MLT_V1='"+MLT_V1+"',MLT_V2='"+MLT_V2+"';"));
function fixture(){
  const project={id:'synthetic',fps:30,width:1280,height:720,tracks:[{id:'v',type:'visual'}],
    clips:[{assetId:'assetA',kind:'video'},{assetId:'assetB',kind:'video'},{assetId:'assetA',kind:'video'}],
    assets:[{id:'assetA',type:'video',name:'localA',hasAudio:false},{id:'assetB',type:'video',name:'localB',hasAudio:false}]};
  let current=project,language='ko',response,consent=true,prompts=['outA.mp4','outB.mov'],open=false;
  let blob;const buttons={};
  const calls=[],notices=[],downloads=[],questions=[],handlers={};
  class E{constructor(){this.handlers={};this.disabled=false;}addEventListener(k,f){this.handlers[k]=f;}fire(k){return this.handlers[k]?.();}click(){downloads.push(this.download);}}
  const ok={profile:'cut-studio-mlt-elementary-v1',xml:'<mlt/>',hostVerified:false,renderParityVerified:false,
    selectedSourceClockVerified:true,sourceLabelsOperatorDeclared:true,originalPathsUsed:false,projectSaved:false};
  response=async()=>ok;
  const env={document:{createElement:()=>new E(),querySelector:()=>open?{}:null},list:{append:n=>{buttons[n.id]=n;}},host:{open:true},MLT_V1,MLT_V2,
    window:{prompt:(question,initial)=>{questions.push([question,initial]);return prompts.shift();},confirm:q=>{questions.push(q);return consent;},
      addEventListener:(name,fn)=>{handlers[name]=fn;}},tr:(ko,en)=>language==='en'?en:ko,
    getProject:()=>current,json:async(route,body)=>{calls.push([route,JSON.parse(JSON.stringify(body))]);return response();},
    notify:(...args)=>notices.push(args),Blob,URL:{createObjectURL:b=>{blob=b;return 'blob:synthetic';},revokeObjectURL:()=>{}},setTimeout:f=>f()};
  vm.runInNewContext(source.slice(begin,end),env);
  return {project,button:buttons['mlt-elementary-export'],v2:buttons['mlt-native-profile-export'],calls,notices,downloads,questions,ok,get blob(){return blob;},
    setLanguage:v=>{language=v;handlers['cutstudio:language']();},setCurrent:v=>{current=v;},
    setResponse:v=>{response=v;},setConsent:v=>{consent=v;},setPrompts:v=>{prompts=v;},setOpen:v=>{open=v;}};
}
test('exact mounted export explicit KR/EN choices and fixed local XML download',async()=>{
  const d=fixture();assert.match(d.button.textContent,/내보내기/);
  d.setLanguage('en');assert.match(d.button.textContent,/Export elementary/);
  await d.button.fire('click');
  assert.equal(d.calls.length,1);assert.equal(d.calls[0][0],'/api/exchange/mlt-elementary/export');
  assert.deepEqual(d.calls[0][1],{profile:'cut-studio-mlt-elementary-v1',project:d.project,
    mapping:[{assetId:'assetA',resource:'outA.mp4'},{assetId:'assetB',resource:'outB.mov'}],acknowledged:true});
  assert.equal(d.questions[0][1],'');assert.equal(d.questions[1][1],'');
  assert.match(d.questions[2],/Kdenlive host and rendering parity are unverified/);
  assert.deepEqual(d.downloads,['picture-cuts.mlt']);assert.equal(await d.blob.text(),'<mlt/>');
  assert.equal(d.button.disabled,false);
});
test('cancel, path/duplicate refusal, open dialog, stale result and wrong flags never download',async()=>{
  for(const values of [[null],['../name.mp4'],['same.mp4','SAME.MP4']]){
    const d=fixture();d.setPrompts(values);await d.button.fire('click');assert.equal(d.calls.length,0);assert.deepEqual(d.downloads,[]);
  }
  for(const reason of ['no-consent','dialog']){
    const d=fixture();if(reason==='no-consent')d.setConsent(false);else d.setOpen(true);
    await d.button.fire('click');assert.equal(d.calls.length,0);assert.deepEqual(d.downloads,[]);
  }
  const stale=fixture();stale.setResponse(async()=>{stale.setCurrent({...stale.project,id:'changed'});return stale.ok;});
  await stale.button.fire('click');assert.equal(stale.calls.length,1);assert.deepEqual(stale.downloads,[]);
  for(const key of ['hostVerified','renderParityVerified','selectedSourceClockVerified','sourceLabelsOperatorDeclared','originalPathsUsed','projectSaved']){
    const d=fixture();d.setResponse(async()=>({...d.ok,[key]:!d.ok[key]}));await d.button.fire('click');
    assert.equal(d.calls.length,1);assert.deepEqual(d.downloads,[]);assert.equal(d.button.disabled,false);
  }
});


test('explicit v2 export sends exact profile and rejects wrong profile; both actions busy',async()=>{
  const d=fixture();d.setCurrent({...d.project,width:2160,height:3840,fps:60});
  d.setLanguage('en');assert.match(d.v2.textContent,/50–60fps/);
  let finish;d.setResponse(()=>new Promise(resolve=>{finish=resolve;}));
  const pending=d.v2.fire('click');assert.ok(d.button.disabled&&d.v2.disabled);
  await d.button.fire('click');assert.equal(d.calls.length,1);
  assert.equal(d.calls[0][1].profile,MLT_V2);assert.equal(d.calls[0][1].project.fps,60);
  finish({...d.ok,profile:MLT_V2});await pending;assert.deepEqual(d.downloads,['picture-cuts.mlt']);
  assert.equal(d.button.disabled,false);assert.equal(d.v2.disabled,false);
  const wrong=fixture();await wrong.v2.fire('click');assert.equal(wrong.calls[0][1].profile,MLT_V2);
  assert.deepEqual(wrong.downloads,[]); // v1 reply is not accepted for v2
});
