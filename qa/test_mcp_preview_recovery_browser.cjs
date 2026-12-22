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
  const file=path.join(c.store,'synthetic-short.mov');
  run(['-f','lavfi','-i','testsrc2=size=320x180:rate=30:duration=0.2',
   '-f','lavfi','-i','sine=frequency=731:sample_rate=48000:duration=0.2',
   '-c:v','prores_ks','-profile:v','2','-threads','1','-pix_fmt','yuv422p10le','-c:a','pcm_s16le','-ac','2',file]);
  async function post(endpoint,body,name){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const asset=(await post('assets',fs.readFileSync(file),'synthetic-short.mov')).asset;
  const pid='approved-browser-preview-qa', aid=asset.id;
  await post('save',{id:pid,name:'MCP Browser Preview QA',version:1,width:1280,height:720,fps:30,
   assets:[asset],tracks:[{id:'v1',name:'Video',type:'visual'}],
   clips:[{id:'short',kind:'video',trackId:'v1',assetId:aid,start:0,duration:0.2,sourceIn:0}]});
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
  assert.equal(native[0].toString().split("\n").filter(line=>line&&!line.startsWith("#")).length,6);
  assert.ok(native[1].some(byte=>byte!==0));
  const preview=path.join(c.store,'media',aid+'-preview.mp4');
  const originalDerivative=fs.readFileSync(preview);
  assert.equal(asset.previewUrl,'/preview/'+aid);
  fs.unlinkSync(preview); // Simulate missing derivative only in the isolated fixture.
  assert.equal((await fetch(c.info+'preview/'+aid)).status,404);
  const reply=JSON.parse(execFileSync(py,['-B','qa/test_mcp_preview_recovery.py',c.store,pid,aid],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:55000}));
  assert.deepEqual([reply.width,reply.height,reply.frames],[320,180,6]);
  assert.equal(fs.statSync(preview).mode&0o777,0o600);
  const streams=JSON.parse(execFileSync(process.env.FFPROBE||'/opt/homebrew/bin/ffprobe',
   ['-v','error','-show_streams','-of','json',preview])).streams;
  assert.deepEqual(streams.map(r=>r.codec_name),['h264','aac']);
  assert.equal(streams[0].pix_fmt,'yuv420p');assert.equal(streams[1].profile,'LC');
  assert.deepEqual(fs.readFileSync(preview),originalDerivative);
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',aid+'.mov')),fs.readFileSync(file));
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=short]');
  const card='.asset-card[data-asset-id="'+aid+'"]';
  async function source(expected){
   await p.$eval(card+' .asset-info',e=>e.click());
   await p.waitForFunction(src=>{
    const e=document.querySelector('#source-screen video');
    return e?.readyState>=1 && new URL(e.currentSrc).pathname===src && e.videoWidth===320;
   },{timeout:8000},expected);
   await p.click('#source-close');
  }
  await source('/preview/'+aid);
  assert.deepEqual(await render(),native);
  assert.deepEqual(c.errors,[]);
  console.log('MED-05: recovered the exact missing native browser H.264/AAC derivative, Mac Chrome decoded it, all 6 original-render image hashes and audio bytes unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
