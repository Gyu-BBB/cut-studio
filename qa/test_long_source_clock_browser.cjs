'use strict';
const assert=require('node:assert/strict'), fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',fp='/opt/homebrew/bin/ffprobe', seconds=301;
const run=(tool,args)=>execFileSync(tool,['-v','error',...args],{timeout:30000,maxBuffer:12*1024*1024});
const probe=(file,args)=>JSON.parse(run(fp,[...args,'-of','json',file]));
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const input=path.join(c.store,'long-synthetic.mp4');
  run(ff,['-f','lavfi','-i','testsrc2=size=96x64:rate=10:duration='+seconds,
    '-f','lavfi','-i','anullsrc=r=48000:cl=mono:d='+seconds,
    '-vf',"select=not(eq(mod(n\\,9)\\,1))",'-fps_mode','vfr','-c:v','libx264','-preset','ultrafast',
    '-g','35','-bf','2','-threads','1','-c:a','aac','-movflags','+faststart',input]);
  const raw=fs.readFileSync(input);
  const post=(route,body,file)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':path.basename(file)}:{})},
    body:file?body:JSON.stringify(body)});
  const uploaded=await post('assets',raw,input);
  assert.equal(uploaded.status,201,await uploaded.clone().text());const {asset}=await uploaded.json();
  const project={version:1,id:'long-clock',name:'Native source clock',width:1280,height:720,fps:30,
    assets:[asset],tracks:[{id:'v',type:'visual',name:'V'}],clips:[]};
  assert.ok((await post('save',project)).ok);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),project.id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},project.name);
  await p.$eval('.asset-card[data-asset-id="'+asset.id+'"] .asset-info',e=>e.click());
  await p.waitForSelector('#source-overlay[open]');
  await p.$eval('#source-metadata',e=>e.open=true);
  const audit=p.waitForResponse(r=>r.url().endsWith('/api/source-clock-audit'));
  await p.click('#source-clock-audit-run');
  const res=await audit;
  assert.equal(res.status(),200,await res.text());const result=await res.json();
  await p.waitForFunction(()=>document.querySelector('#source-clock-audit-result').textContent.includes('패킷 기준'));
  const frames=probe(input,['-select_streams','v:0','-show_frames','-show_entries','frame=best_effort_timestamp_time']).frames;
  assert.equal(result.videoFrames,frames.length);assert.equal(result.variable,true);
  assert.equal(result.minFrameInterval,'1/10');assert.equal(result.maxFrameInterval,'1/5');
  assert.equal(result.audioRate,48000);assert.equal(result.audioSamples,seconds*48000);assert.equal(result.packetPrerollSamples,1024);
  const fractional=x=>{const [a,b='1']=x.split('/');return Number(a)/Number(b);};
  for(const point of result.points){
   const t=fractional(point.requested);
   const reference=frames.map(f=>Number(f.best_effort_timestamp_time)).findLastIndex(x=>x<=t+1e-8);
   assert.equal(point.videoFrame,reference);
   assert.equal(point.audioSample,Math.round(t*48000));
  }
  assert.deepEqual(fs.readFileSync(input),raw);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),[]);
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({actualMacBrowser:true,synthetic:true,duration:result.videoDuration,
   videoFrames:result.videoFrames,audioSamples:result.audioSamples,vfrIntervals:[result.minFrameInterval,result.maxFrameInterval],
   independentDecodedPatches:result.points.length,notCameraSyncProof:true}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
