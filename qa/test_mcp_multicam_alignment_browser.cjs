'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const files=[[1.2,'red','yellow','.30'],[1.4,'blue','green','.75']].map(([length,color,later,when],i)=>{
   const file=path.join(c.store,'private-camera-'+i+'.mp4');
   execFileSync(ff,['-nostdin','-v','error','-f','lavfi','-i',
    'color='+color+':s=160x90:r=30:d='+length+',drawbox=x=0:y=0:w=iw:h=ih:color='+later+":t=fill:enable='gte(t,"+when+")'",
    '-an','-c:v','libx264','-threads','1','-preset','ultrafast','-pix_fmt','yuv420p',file]);
   return file;
  });
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.click('#project-new');
  await p.type('#new-project-form [name=name]','MCP manual multicam');
  await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(...files);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2);
  const ids=await p.$$eval('.asset-card',cards=>Object.fromEntries(cards.map(c=>[c.querySelector('.asset-name').textContent,c.dataset.assetId])));
  const set=(selector,value,event='change')=>p.$eval(selector,(el,v,t)=>{el.value=v;el.dispatchEvent(new Event(t,{bubbles:true}));},value,event);
  await p.click('#multicam-launch');
  await p.select('#multicam-source-0',ids['private-camera-0.mp4']);await p.select('#multicam-source-1',ids['private-camera-1.mp4']);
  await set('#multicam-offset-0','.1');await set('#multicam-offset-1','.3');
  await set('#multicam-start','.2');await set('#multicam-end','.8');
  await set('#multicam-scrub','12','input');
  await p.waitForFunction(()=>[...document.querySelectorAll('#multicam-dialog video')].every((v,i)=>Math.abs(v.currentTime-[.5,.7][i])<.02));
  await p.click('#multicam-cut-1');await p.click('#multicam-apply');
  await p.waitForFunction(()=>!document.querySelector('#multicam-dialog')&&document.querySelectorAll('.tl-clip').length===2);
  const save=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.request().method()==='POST');
  await p.click('#project-save');assert.ok((await save).ok());
  const directory=path.join(c.store,'projects'), name=fs.readdirSync(directory).find(n=>JSON.parse(fs.readFileSync(path.join(directory,n))).name==='MCP manual multicam');
  const file=path.join(directory,name), before=fs.readFileSync(file), project=JSON.parse(before);
  const group=project.clips[0].multicamGroup.groupId;
  const noMedia=path.join(c.store,'metadata-only');fs.mkdirSync(noMedia,{mode:0o700});
  fs.mkdirSync(path.join(noMedia,'projects'),{mode:0o700});
  fs.writeFileSync(path.join(noMedia,'projects',name),before);
  const bridge=(pid,...flags)=>JSON.parse(execFileSync(py,['-B','qa/test_mcp_multicam_alignment_bridge.py',noMedia,pid,group,...flags],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:45000}));
  const result=bridge(project.id);
  assert.deepEqual(result,{
   kind:'approved_multicam_alignment',fps:30,groupStartFrame:6,groupEndFrameExclusive:30,sharedCapacityFrames:33,
   angles:[{angle:1,offsetFrame:3,sourceFrameLimit:36},{angle:2,offsetFrame:9,sourceFrameLimit:42}],
   cuts:[{angle:1,startFrame:6,endFrameExclusive:18,sourceInFrame:3,sourceOutFrameExclusive:15},
         {angle:2,startFrame:18,endFrameExclusive:30,sourceInFrame:21,sourceOutFrameExclusive:33}],
   basis:'saved_native_multicam_offsets'
  });
  const inconsistent={...project,id:'inconsistent-multicam',clips:[project.clips[0],{...project.clips[1],sourceIn:.8}]};
  fs.writeFileSync(path.join(noMedia,'projects',inconsistent.id+'.cutstudio.json'),JSON.stringify(inconsistent));
  assert.equal(bridge(inconsistent.id,'--inconsistent'),null);
  assert.deepEqual(fs.readdirSync(noMedia),['projects']);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:24000});
  const output=path.join(c.store,'exports',await p.$eval('#export-link',el=>el.download));
  const decode=t=>[...execFileSync(ff,['-v','error','-ss',String(t),'-i',output,'-frames:v','1','-vf',
   'crop=2:2:640:360,format=rgb24','-f','rawvideo','pipe:1']).subarray(0,3)];
  const a=decode(.27),b=decode(.45),d=decode(.62),e=decode(.79);
  assert.ok(a[0]>220&&a[1]<40&&a[2]<30&&b[0]>220&&b[1]>220&&b[2]<30,JSON.stringify([a,b]));
  assert.ok(d[2]>220&&d[0]<30&&d[1]<30&&e[1]>105&&e[0]<30&&e[2]<30,JSON.stringify([d,e]));
  assert.deepEqual(fs.readFileSync(file),before);
  assert.deepEqual(fs.readFileSync(path.join(noMedia,'projects',name)),before);
  assert.deepEqual(c.errors,[]);
  console.log('MC-01: saved manual offsets 3/9, two precise source ranges, no-media official SDK inspection, real preview sync and reopened four-color boundaries.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
