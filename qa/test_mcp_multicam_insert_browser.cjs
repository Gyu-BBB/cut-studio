'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const run=args=>execFileSync(ff,['-nostdin','-v','error',...args],{timeout:12000,maxBuffer:4*1024*1024});
  const source=[['red','yellow','.55',350],['blue','green','.82',550]].map(([color,later,s,hz],i)=>{
   const file=path.join(c.store,'private-angle-'+i+'.mp4');
   run(['-f','lavfi','-i','color='+color+':s=160x90:r=30:d=1.5,drawbox=x=0:y=0:w=iw:h=ih:color='+later+":t=fill:enable='gte(t,"+s+")'",
    '-f','lavfi','-i','sine=frequency='+hz+':sample_rate=48000:duration=1.5','-c:v','libx264','-threads','1','-preset','ultrafast','-pix_fmt','yuv420p','-c:a','aac',file]);
   return file;
  });
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.click('#project-new');await p.type('#new-project-form [name=name]','Initial multicam control');
  await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(...source);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2);
  const ids=await p.$$eval('.asset-card',cards=>Object.fromEntries(cards.map(card=>[card.querySelector('.asset-name').textContent,card.dataset.assetId])));
  const [a,b]=source.map(file=>ids[path.basename(file)]);
  const projects=path.join(c.store,'projects');fs.chmodSync(projects,0o700);
  const save=async()=>{
   const responded=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.request().method()==='POST');
   await p.click('#project-save');assert.ok((await responded).ok());
  };
  await save();
  const manualName=fs.readdirSync(projects).find(n=>JSON.parse(fs.readFileSync(path.join(projects,n))).name==='Initial multicam control');
  const manualFile=path.join(projects,manualName);
  const original=fs.readFileSync(manualFile),draft=JSON.parse(original),tid=draft.tracks.find(t=>t.type==='visual').id;
  assert.equal(draft.clips.length,0);
  const media=[a,b].map(id=>path.join(c.store,'media',id+'.mp4')),before=media.map(f=>fs.readFileSync(f));
  const root=path.join(c.store,'metadata-only'),unlinked=path.join(root,'projects');
  fs.mkdirSync(root,{mode:0o700});fs.mkdirSync(unlinked,{mode:0o700});
  fs.writeFileSync(path.join(unlinked,manualName),original);
  const bridge=(id,...errors)=>JSON.parse(execFileSync(py,['-B','qa/test_mcp_multicam_insert_bridge.py',root,id,tid,a,b,...errors],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:40000}));
  const result=bridge(draft.id);
  assert.deepEqual(result.copy.cuts,[
   {angle:1,startFrame:6,endFrameExclusive:15,sourceInFrame:3,sourceOutFrameExclusive:12},
   {angle:2,startFrame:15,endFrameExclusive:24,sourceInFrame:18,sourceOutFrameExclusive:27},
   {angle:1,startFrame:24,endFrameExclusive:33,sourceInFrame:21,sourceOutFrameExclusive:30}]);
  const copied=path.join(unlinked,result.copy.projectId+'.cutstudio.json');
  const mcpDraft=JSON.parse(fs.readFileSync(copied));
  assert.equal(fs.statSync(copied).mode&0o777,0o600);assert.deepEqual(fs.readdirSync(root),['projects']);
  assert.deepEqual(fs.readFileSync(path.join(unlinked,manualName)),original);
  const select=(selector,value,event='change')=>p.$eval(selector,(el,v,t)=>{el.value=v;el.dispatchEvent(new Event(t,{bubbles:true}));},value,event);
  await p.click('#multicam-launch');
  await p.select('#multicam-track',tid);
  await p.select('#multicam-source-0',a);await p.select('#multicam-source-1',b);
  await select('#multicam-offset-0','.1');await select('#multicam-offset-1','.3');
  await select('#multicam-start','.2');await select('#multicam-end','.9');
  await select('#multicam-scrub','9','input');await p.click('#multicam-cut-1');
  await select('#multicam-scrub','18','input');await p.click('#multicam-cut-0');
  await p.click('#multicam-apply');
  await p.waitForFunction(()=>!document.querySelector('#multicam-dialog')&&document.querySelectorAll('.tl-clip').length===3);
  await save();
  const manual=JSON.parse(fs.readFileSync(manualFile));
  const compare=p=>p.clips.map(c=>({
   asset:c.assetId,track:c.trackId,start:c.start,length:c.duration,source:c.sourceIn,volume:c.volume,
   angles:c.multicamGroup.angles,fps:c.multicamGroup.fps
  }));
  assert.deepEqual(compare(manual),compare(mcpDraft));
  assert.ok(mcpDraft.clips.every(c=>c.multicamGroup.groupId===result.copy.groupId));
  assert.deepEqual(mcpDraft.tracks,draft.tracks);assert.deepEqual(mcpDraft.assets,draft.assets);
  fs.writeFileSync(path.join(unlinked,'occupied.cutstudio.json'),JSON.stringify({...manual,id:'occupied'}));
  assert.equal(bridge('occupied','MULTICAM_INSERT_TRACK_OCCUPIED'),null);
  const output=async()=>{
   await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:25000});
   const render=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   return [run(['-i',render,'-an','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','pipe:1']),
    run(['-i',render,'-vn','-ac','1','-ar','48000','-f','f32le','pipe:1'])];
  };
  const ui=await output();
  fs.copyFileSync(copied,path.join(projects,path.basename(copied)));
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),mcpDraft.id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===3);
  await p.click('.tl-clip[data-clip-id="'+result.copy.createdClipIds[1]+'"]');
  assert.equal(await p.$eval('#multicam-angle-choice',e=>e.value),b);
  const mcp=await output();assert.deepEqual(mcp,ui);assert.equal(mcp[0].length,33*12);
  const pixel=i=>[...mcp[0].subarray(i*12,i*12+3)];
  const red=pixel(8),blue=pixel(18),yellow=pixel(27);
  assert.ok(red[0]>220&&red[1]<30&&red[2]<30&&blue[2]>220&&blue[0]<30&&yellow[0]>220&&yellow[1]>220,JSON.stringify([red,blue,yellow]));
  const tone=(hz,start,end)=>{
   let re=0,im=0;
   for(let k=start;k<end;k++){const v=mcp[1].readFloatLE(k*4),phase=k*2*Math.PI*hz/48000;re+=Math.cos(phase)*v;im+=Math.sin(phase)*v;}
   return 2*Math.hypot(re,im)/(end-start);
  };
  for(const [lo,hi,hz,other] of [[.29,.39,350,550],[.56,.66,550,350],[.9,1,350,550]]){
   assert.ok(tone(hz,Math.round(lo*48000),Math.round(hi*48000))>.04&&tone(other,Math.round(lo*48000),Math.round(hi*48000))<.003);
  }
  assert.deepEqual(fs.readFileSync(path.join(unlinked,manualName)),original);
  assert.deepEqual(media.map(f=>fs.readFileSync(f)),before);assert.deepEqual(c.errors,[]);
  console.log('MC-02: native initial A→B→A insertion and SDK private copy share exact frame placement and 33 decoded video frames + audio, following 350→550→350 Hz.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
