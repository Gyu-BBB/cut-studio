'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const image=execFileSync(ff,['-v','error','-f','lavfi','-i','color=c=purple:s=64x36:r=1','-frames:v','1','-threads','1','-c:v','png','-f','image2pipe','-']);
  async function post(endpoint,body,file){
   const r=await fetch(c.info+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',
    ...(file?{'X-Filename':encodeURIComponent(file)}:{})},body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());
   return r.json();
  }
  const assets=[];
  for(const label of ['동행–FOCUS-Café.png','private-original-media-name.png','Focus-Other.png']){
   assets.push((await post('api/assets',image,label)).asset);
  }
  const [target,other,extra]=assets.map(x=>x.id), root=path.join(c.store,'projects');
  fs.chmodSync(root,0o700);
  const base={id:'native-media-bin-mcp',name:'Private Bin QA',version:1,width:1280,height:720,fps:30,
   tracks:[{id:'v1',type:'visual',name:'Video'}],assets,clips:[{id:'scene',kind:'image',trackId:'v1',assetId:target,start:0,duration:0.4}],
   mediaBin:{folders:[{id:'old',name:'Private Inbox'},{id:'focus',name:'Private Focus'}],
    assignments:{[target]:'old',[other]:'old',[extra]:'focus'}}};
  const file=id=>path.join(root,id+'.cutstudio.json');
  const saved=id=>JSON.parse(fs.readFileSync(file(id)));
  await post('api/save',base);
  const before=fs.readFileSync(file(base.id));
  const reply=JSON.parse(execFileSync(py,['-B','qa/test_mcp_media_bin_assign.py','--browser-bridge',c.store,base.id,target,'focus'],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:25000}));
  const cards=n=>p.waitForFunction(n=>document.querySelectorAll('#asset-list .asset-card').length===n,{timeout:8000},n);
  const search=q=>p.$eval('#media-bin-search',(e,q)=>{e.value=q;e.dispatchEvent(new Event('input',{bubbles:true}));},q);
  async function open(id){
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.evaluate(x=>localStorage.setItem('cutStudioLast',x),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=scene]');
   await cards(3);
  }
  await open(reply.projectId);
  await p.select('#media-bin-folder','focus');await cards(2);
  await search('fOcUs-Cafe\u0301');await cards(1);
  assert.equal(await p.$eval('#asset-list .asset-card',e=>e.dataset.assetId),target);
  await p.click('#media-bin-clear');await cards(2);
  await p.select('#media-bin-folder','old');await cards(1);
  assert.equal(await p.$eval('#asset-list .asset-card',e=>e.dataset.assetId),other);
  await p.click('#project-save');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요')&&!document.querySelector('#project-save').disabled);
  await open(reply.projectId);
  await p.select('#media-bin-folder','focus');await cards(2);
  const originURL=assets[0].url;
  const restored=saved(reply.projectId);
  assert.equal(restored.clips[0].assetId,target);
  assert.equal(restored.assets.find(a=>a.id===target).url,originURL);
  assert.deepEqual(Buffer.from(await (await fetch(new URL(originURL,c.info))).arrayBuffer()),image);
  await post('api/save',{...base,id:'native-media-bin-control'});
  await open('native-media-bin-control');
  await p.click('#media-bin-manage');
  await p.select('#media-bin-target','focus');
  await p.click('#media-bin-files input[data-asset-id="'+target+'"]');
  await p.click('#media-bin-move');
  await p.click('#media-bin-close');await p.click('#project-save');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요')&&!document.querySelector('#project-save').disabled);
  const control=saved('native-media-bin-control');
  assert.deepEqual(control.mediaBin,restored.mediaBin);
  assert.deepEqual(restored,{...control,id:reply.projectId});
  assert.deepEqual(fs.readFileSync(file(base.id)),before);
  assert.deepEqual(c.errors,[]);
  console.log('MED-04: official SDK existing-folder move matched native Mac Chrome; Unicode search/reset, save/reopen, source bytes and timeline identity unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
