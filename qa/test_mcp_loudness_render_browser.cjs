'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync,spawnSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const decode=(file,video=false)=>execFileSync(ff,['-v','error','-i',file,...(video?
  ['-an','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo']:['-vn','-f','s24le']),'-'],
  {maxBuffer:4*1024*1024,timeout:12000});
function levels(file){
 const r=spawnSync(ff,['-nostdin','-hide_banner','-i',file,'-vn','-af','ebur128=peak=true','-f','null','-'],{encoding:'utf8',timeout:8000});
 assert.equal(r.status,0,r.stderr);
 const summary=r.stderr.slice(r.stderr.lastIndexOf('Summary:'));
 return [Number(summary.match(/I:\s+(-?\d+\.\d+) LUFS/)[1]), Number(summary.match(/Peak:\s+(-?\d+\.\d+) dBFS/)[1])];
}
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page,id='fixture-loudness-range';
 try{
  const file=path.join(c.store,'quiet.mp4');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=0x615a96:s=160x90:r=30:d=5',
   '-f','lavfi','-i','aevalsrc=0.025*sin(2*PI*300*t)+0.009*sin(2*PI*760*t):s=48000:d=5',
   '-c:v','libx264','-threads','1','-preset','ultrafast','-pix_fmt','yuv420p','-c:a','aac',file]);
  const post=(route,data,filename)=>fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},
   body:filename?data:JSON.stringify(data)});
  const source=await post('api/assets',fs.readFileSync(file),'quiet.mp4');
  assert.equal(source.status,201,await source.clone().text());
  const {asset}=await source.json();
  const doc={version:1,id,name:id,width:1280,height:720,fps:30,exportRange:{in:.5,out:4.5},
   tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],
   clips:[{id:'clip',assetId:asset.id,kind:'video',trackId:'v',start:0,duration:5}]};
  assert.equal((await post('api/save',doc)).status,200);
  const saved=path.join(c.store,'projects',id+'.cutstudio.json'),media=path.join(c.store,'media',asset.id+'.mp4');
  const originals=[saved,media].map(f=>fs.readFileSync(f));
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  await p.click('#sequence-marks');
  const output=async()=>{
   const before=await p.$eval('#export-link',el=>el.download);
   await p.click('#range-export');
   await p.waitForFunction(before=>{const el=document.querySelector('#export-link');return !el.hidden&&el.download!==before},{timeout:22000},before);
   return path.join(c.store,'exports',await p.$eval('#export-link',el=>el.download));
  };
  const ordinary=await output();
  await p.click('#export-format-open');
  await p.select('#export-loudness','-16');await p.select('#export-loudness-peak','-3');
  await p.click('#export-format-form button[type=submit]');
  await p.click('#sequence-marks');
  const normalized=await output();
  for(const dir of ['projects','media'])fs.chmodSync(path.join(c.store,dir),0o700);
  const dest=path.join(c.store,'mcp-render-output');fs.mkdirSync(dest,{mode:0o700});
  const mcp=(project,...args)=>JSON.parse(execFileSync(py,['-B','qa/test_mcp_loudness_render_job.py',c.store,project,...args],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:48000}));
  const result=mcp(id), mcpPath=path.join(dest,result.receipt.outputId+'.mp4');
  const nativePCM=decode(normalized);assert.equal(nativePCM.length,192512*6);
  assert.deepEqual(decode(mcpPath),nativePCM);
  const image=decode(normalized,true);assert.equal(image.length,120*12);
  assert.deepEqual(decode(mcpPath,true),image);
  assert.deepEqual(decode(ordinary,true),image);
  const [lufs,peak]=levels(mcpPath),[before]=levels(ordinary);
  assert.ok(Math.abs(lufs+16)<=1&&peak<=-3&&Math.abs(before+16)>4,JSON.stringify([before,lufs,peak]));
  assert.deepEqual([saved,media].map(f=>fs.readFileSync(f)),originals);
  assert.equal(fs.statSync(mcpPath).mode&0o777,0o600);
  const silent={...doc,id:'fixture-silent',clips:[{...doc.clips[0],volume:0}]};
  assert.equal((await post('api/save',silent)).status,200);
  assert.equal(mcp(silent.id,'RENDER_AUDIO_RANGE_EMPTY').receipt,null);
  const silentFile=path.join(c.store,'silent-aac.mp4');
  execFileSync(ff,['-v','error','-i',file,'-f','lavfi','-i','anullsrc=r=48000:cl=mono',
   '-map','0:v','-map','1:a','-t','5','-c:v','copy','-c:a','aac',silentFile]);
  const silentAssetResponse=await post('api/assets',fs.readFileSync(silentFile),'silent-aac.mp4');
  assert.equal(silentAssetResponse.status,201);
  const silentAsset=(await silentAssetResponse.json()).asset;assert.equal(silentAsset.hasAudio,true);
  const nativeSilent={...doc,id:'fixture-silent-aac',assets:[silentAsset],clips:[{...doc.clips[0],assetId:silentAsset.id}]};
  assert.equal((await post('api/save',nativeSilent)).status,200);
  assert.equal(mcp(nativeSilent.id,'LOCAL_RENDER_FAILED').receipt,null);
  assert.deepEqual(fs.readdirSync(dest),[path.basename(mcpPath)]);
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({baselineLUFS:before,exactNativeOutputLUFS:lufs,truePeakDBTP:peak,decodedAudioFrames:nativePCM.length/6,videoFrames:image.length/12}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
