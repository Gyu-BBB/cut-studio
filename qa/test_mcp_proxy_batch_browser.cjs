'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=args=>execFileSync(ff,['-v','error','-nostdin','-threads','1',...args],{timeout:18000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  for(const d of ['projects','media'])fs.chmodSync(path.join(c.store,d),0o700);
  const file=path.join(c.store,'synthetic-short.mp4');
  run(['-f','lavfi','-i','testsrc2=size=320x180:rate=30:duration=0.2',
   '-f','lavfi','-i','sine=frequency=731:sample_rate=48000:duration=0.2',
   '-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-c:a','aac','-ac','2',file]);
  async function post(endpoint,body,name){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const second=path.join(c.store,'other-short.mp4');
  run(['-f','lavfi','-i','color=blue:s=320x180:r=30:d=0.2','-f','lavfi','-i',
   'sine=frequency=557:sample_rate=48000:duration=0.2','-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-c:a','aac','-ac','2',second]);
  const assets=[];
  for(const f of [file,second])assets.push((await post('assets',fs.readFileSync(f),path.basename(f))).asset);
  const pid='approved-batch-native-qa',aid=assets[0].id,bid=assets[1].id;
  await post('save',{id:pid,name:'MCP Proxy Batch QA',version:1,width:1280,height:720,fps:30,
   assets,tracks:[{id:'v1',name:'Video',type:'visual'}],
   clips:assets.map((asset,i)=>({id:i?'other':'short',kind:'video',trackId:'v1',assetId:asset.id,start:i*.2,duration:.2,sourceIn:0}))});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),pid);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForSelector('.tl-clip[data-clip-id=short]');
  async function render(){
   const old=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(prior=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==prior;},{timeout:28000},old);
   const mp4=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   return [run(['-i',mp4,'-map','0:v:0','-f','framemd5','-']),run(['-i',mp4,'-vn','-f','s16le','-'])];
  }
  const native=await render();
  const reply=JSON.parse(execFileSync(py,['-B','qa/test_mcp_proxy_batch.py',c.store,pid,aid,bid],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:85000}));
  assert.deepEqual(reply.items.map(x=>[x.assetId,x.state]),[[aid,'complete'],[bid,'cancelled']]);
  assert.equal(fs.existsSync(path.join(c.store,'media',bid+'.proxy.mp4')),false);
  const proxy=path.join(c.store,'media',aid+'.proxy.mp4');
  assert.equal(fs.statSync(proxy).mode&0o777,0o600);
  const frames=f=>run(['-i',f,'-map','0:v:0','-f','framemd5','-']);
  assert.notDeepEqual(frames(proxy),frames(file),'proxy should have independent decoded pixels');
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',aid+'.mp4')),fs.readFileSync(file));
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=short]');
  const card='.asset-card[data-asset-id="'+aid+'"]';
  assert.equal(await p.$eval(card+' .proxy-asset',n=>n.textContent),'✓');
  async function source(expected){
   await p.$eval(card+' .asset-info',e=>e.click());
   await p.waitForFunction(src=>{
    const e=document.querySelector('#source-screen video');
    return e?.readyState>=1 && new URL(e.currentSrc).pathname===src && e.videoWidth===320;
   },{timeout:8000},expected);
   await p.click('#source-close');
  }
  await source('/media/'+aid);
  await p.click('#proxy-mode');await source('/proxy/'+aid);
  assert.deepEqual(await render(),native);
  await p.click('#proxy-mode');await source('/media/'+aid);
  assert.deepEqual(c.errors,[]);
  const nativeBatch=await post('proxy-batch',{assetIds:[aid,bid]});
  assert.deepEqual(nativeBatch.items.map(r=>r.assetId),[aid,bid]);
  assert.equal(nativeBatch.items[0].state,'complete');
  await p.waitForFunction(async id=>{
   const r=await fetch('/api/proxy-batch/'+id);return (await r.json()).state==='complete';
  },{timeout:15000},nativeBatch.id);
  const nativeState=await fetch(c.info+'api/proxy-batch/'+nativeBatch.id).then(r=>r.json());
  assert.deepEqual(nativeState.items.map(r=>r.state),['complete','complete']);
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',bid+'.mp4')),fs.readFileSync(second));
  console.log('MED-09: real approved held batch completed one/cancelled one; Mac Chrome preview consumed approved proxy, decoded original output unchanged, native batch reused existing and completed the cancelled asset separately.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
