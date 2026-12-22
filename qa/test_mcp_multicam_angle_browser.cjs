'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const run=(args)=>execFileSync(ff,['-nostdin','-v','error',...args],{timeout:12000,maxBuffer:4*1024*1024});
  const sources=[[1.1,'red','yellow','.4',350],[1.3,'blue','green','.7',550]].map(([len,col,later,at,hz],i)=>{
   const file=path.join(c.store,'private-camera-'+i+'.mp4');
   run(['-f','lavfi','-i','color='+col+':s=160x90:r=30:d='+len+',drawbox=x=0:y=0:w=iw:h=ih:color='+later+":t=fill:enable='gte(t,"+at+")'",
    '-f','lavfi','-i','sine=frequency='+hz+':sample_rate=48000:duration='+len,'-c:v','libx264','-threads','1','-preset','ultrafast','-pix_fmt','yuv420p','-c:a','aac',file]);
   return file;
  });
  const rec=path.join(c.store,'private-recorder.wav');
  run(['-f','lavfi','-i','sine=frequency=810:sample_rate=48000:duration=1.4','-c:a','pcm_s16le',rec]);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.click('#project-new');await p.type('#new-project-form [name=name]','MCP angle fixed route');
  await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(...sources,rec);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===3);
  const ids=await p.$$eval('.asset-card',cards=>Object.fromEntries(cards.map(card=>[card.querySelector('.asset-name').textContent,card.dataset.assetId])));
  const set=(selector,value,event='change')=>p.$eval(selector,(el,v,t)=>{el.value=v;el.dispatchEvent(new Event(t,{bubbles:true}));},value,event);
  await p.click('#multicam-launch');
  await p.select('#multicam-source-0',ids['private-camera-0.mp4']);await p.select('#multicam-source-1',ids['private-camera-1.mp4']);
  await set('#multicam-offset-0','.1');await set('#multicam-offset-1','.3');
  await set('#multicam-start','0');await set('#multicam-end','.8');
  await p.select('#multicam-audio-source',ids['private-recorder.wav']);await set('#multicam-audio-in','.2');
  await set('#multicam-scrub','12','input');await p.click('#multicam-cut-1');await p.click('#multicam-apply');
  await p.waitForFunction(()=>!document.querySelector('#multicam-dialog')&&document.querySelectorAll('.tl-clip').length===3);
  const save=async()=>{
   const responded=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.request().method()==='POST');
   await p.click('#project-save');assert.ok((await responded).ok());
  };
  await save();
  const projects=path.join(c.store,'projects');fs.chmodSync(projects,0o700);
  const savedName=fs.readdirSync(projects).find(n=>JSON.parse(fs.readFileSync(path.join(projects,n))).name==='MCP angle fixed route');
  const savedFile=path.join(projects,savedName),original=fs.readFileSync(savedFile),draft=JSON.parse(original);
  const mediaPaths=draft.assets.map(a=>path.join(c.store,'media',a.id+(a.type==='audio'?'.wav':'.mp4')));
  const mediaBytes=mediaPaths.map(f=>fs.readFileSync(f));
  const video=draft.clips.filter(f=>f.kind==='video'),cut=video[1],audio=draft.clips.find(c=>c.kind==='audio');
  assert.deepEqual(video.map(c=>c.volume),[0,0]);
  const bridge=(root,id,...args)=>JSON.parse(execFileSync(py,['-B','qa/test_mcp_multicam_angle_bridge.py',root,id,cut.id,...args],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:45000}));
  const root=path.join(c.store,'metadata-only');
  const isolatedProjects=path.join(root,'projects');fs.mkdirSync(root,{mode:0o700});fs.mkdirSync(isolatedProjects,{mode:0o700});
  fs.writeFileSync(path.join(isolatedProjects,savedName),original);
  const result=bridge(root,draft.id);
  assert.deepEqual([result.preview.previousAngle,result.preview.newAngle,result.preview.sourceInFrame,result.preview.targetSourceInFrame,result.preview.targetSourceOutFrameExclusive],
   [2,1,21,15,27]);
  const alternative=path.join(isolatedProjects,result.copy.projectId+'.cutstudio.json'),after=JSON.parse(fs.readFileSync(alternative));
  const expected={...draft,id:after.id,clips:draft.clips.map(c=>c.id===cut.id?{...c,assetId:video[0].assetId,sourceIn:.5}:c)};
  assert.deepEqual(after,expected);assert.deepEqual(after.clips.find(c=>c.id===audio.id),audio);
  assert.deepEqual(fs.readdirSync(root),['projects']);assert.equal(fs.statSync(alternative).mode&0o777,0o600);
  for(const [name,error,patch] of [
   ['locked-cut-fixture','TRACK_LOCKED',p=>({...p,tracks:p.tracks.map(t=>t.id===cut.trackId?{...t,locked:true}:t)})],
   ['short-angle-fixture','MULTICAM_ANGLE_SOURCE_RANGE',p=>({...p,assets:p.assets.map(a=>a.id===video[0].assetId?{...a,duration:.75}:a)})]
  ]){
   fs.writeFileSync(path.join(isolatedProjects,name+'.cutstudio.json'),JSON.stringify({...patch(draft),id:name}));
   assert.equal(bridge(root,name,error),null);
  }
  const manual={...draft,id:'angle-manual-control',name:'Angle manual control'};
  const staged=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(manual)});
  assert.ok(staged.ok,await staged.clone().text());
  fs.copyFileSync(alternative,path.join(projects,path.basename(alternative)));
  const open=async id=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===3);
  };
  const exportVideo=async()=>{
   await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:24000});
   const file=path.join(c.store,'exports',await p.$eval('#export-link',el=>el.download));
   return [run(['-i',file,'-an','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','pipe:1']),
    run(['-i',file,'-vn','-ac','1','-ar','48000','-f','f32le','pipe:1'])];
  };
  await open(manual.id);
  await p.click('.tl-clip[data-clip-id="'+cut.id+'"]');
  await p.select('#multicam-angle-choice',video[0].assetId);await save();
  const manualSaved=JSON.parse(fs.readFileSync(path.join(projects,manual.id+'.cutstudio.json')));
  assert.deepEqual(manualSaved.clips,after.clips);assert.deepEqual(manualSaved.tracks,after.tracks);
  const ui=await exportVideo();
  await open(after.id);
  const mcp=await exportVideo();
  assert.deepEqual(mcp,ui);assert.equal(mcp[0].length,24*12);
  const at=i=>[...mcp[0].subarray(i*12,i*12+3)];
  const a=at(3),b=at(15);assert.ok(a[0]>220&&a[1]<30&&a[2]<30&&b[0]>220&&b[1]>220&&b[2]<30,JSON.stringify([a,b]));
  function tone(hz,start,end){
   let re=0,im=0;
   for(let k=start;k<end;k++){const v=mcp[1].readFloatLE(k*4),phase=k*2*Math.PI*hz/48000;re+=Math.cos(phase)*v;im+=Math.sin(phase)*v;}
   return 2*Math.hypot(re,im)/(end-start);
  }
  for(const [start,end] of [[4800,14400],[21600,33600]]){
   assert.ok(tone(810,start,end)>.05&&tone(350,start,end)<.003&&tone(550,start,end)<.003);
  }
  assert.deepEqual(fs.readFileSync(savedFile),original);
  assert.deepEqual(mediaPaths.map(f=>fs.readFileSync(f)),mediaBytes);
  assert.deepEqual(c.errors,[]);
  console.log('MC-06: native/SDK exact saved angle switch and decoded output, 24 video frames, continuous fixed 810Hz WAV throughout.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
