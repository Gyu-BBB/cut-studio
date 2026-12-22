// Mac Chrome; optionally REQUIRE_MED10=1 node qa/test_vfr_timestamps_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const run=(prog,args)=>execFileSync(prog,args,{maxBuffer:12*1024*1024});
const alternate=process.env.MED10_ALTERNATE==='1';
const eventTime=alternate?299.366666:299.5,tailStart=299+(alternate?5:8)/30,fps=30;
const cadence=file=>{
 const json=JSON.parse(run(probe,['-v','error','-select_streams','v:0','-show_entries','frame=best_effort_timestamp,pts_time','-show_frames','-of','json',file]));
 return json.frames.map(f=>+f.pts_time);
};
const deltaCounts=times=>[...new Set(times.slice(1).map((t,i)=>Math.round((t-times[i])*1000)))].sort((a,b)=>a-b);
const streams=file=>JSON.parse(run(probe,['-v','error','-show_streams','-show_format','-of','json',file]));
const tailColor=rgb=>rgb[1]>180&&rgb[2]>180&&rgb[0]<70?'cyan':rgb[2]>180&&rgb[0]>180&&rgb[1]<70?'magenta':rgb[0]>180&&rgb[1]<70?'red':rgb[1]>180&&rgb[0]<70&&rgb[2]<70?'lime':'other';
function videoEdge(file,beginAt=0){
 const rgb=run(ff,['-v','error','-i',file,'-an','-vf','crop=2:2,format=rgb24','-fps_mode','passthrough','-f','rawvideo','-']);
 const frames=Array.from({length:rgb.length/12},(_,i)=>tailColor(rgb.subarray(i*12,i*12+3)));
 return {edge:frames.findIndex((x,i)=>i>=beginAt&&x==='cyan'),frames};
}
function audioEdge(file,start,duration){
 const pcm=run(ff,['-v','error','-ss',String(start),'-i',file,'-t',String(duration),'-map','0:a:0','-ac','1','-ar','8000','-f','f32le','-']);
 // A fractional millisecond sample is not important; use a stable sustained absolute envelope.
 for(let i=0;i<pcm.length/4-24;i++){
   let strength=0;
   for(let k=0;k<24;k++)strength+=Math.abs(pcm.readFloatLE((i+k)*4));
   if(strength/24>.10)return start+(i+12)/8000;
 }
 return null;
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const input=path.join(c.store,'phone-like-vfr.mp4');
  run(ff,['-v','error','-y','-f','lavfi','-i','color=red:s=320x180:r=60:d=300',
   '-f','lavfi','-i',`aevalsrc=exprs='if(gte(t,${eventTime}),0.4*sin(2*PI*800*t),0)':s=48000:d=300`,
   '-vf',`drawbox=x=0:y=0:w=iw:h=ih:color=magenta:t=fill:enable='gte(t,299)'${alternate?",drawbox=x=0:y=0:w=iw:h=ih:color=lime:t=fill:enable='gte(t,299.15)'":''},drawbox=x=0:y=0:w=iw:h=ih:color=cyan:t=fill:enable='gte(t,${eventTime})',select='if(lt(mod(t,2),1),not(mod(n,2)),not(mod(n,${alternate?7:5})))'`,
   '-fps_mode','passthrough','-c:v','libx264','-threads','2','-preset','ultrafast','-pix_fmt','yuv420p',
   '-c:a','aac','-movflags','+faststart',input]);
  const originalTimes=cadence(input),origInfo=streams(input);
  assert.ok(+origInfo.format.duration>=300&&+origInfo.format.duration<301);
  assert.ok(deltaCounts(originalTimes).length>=2&&deltaCounts(originalTimes).includes(alternate?117:83));
  const inputAudio=audioEdge(input,299.2,.7);
  assert.ok(inputAudio!==null&&Math.abs(inputAudio-eventTime)<.01,{inputAudio});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(input);await p.waitForSelector('.asset-add');
  const id=await p.$eval('.asset-card',e=>e.dataset.assetId);
  await p.click('.proxy-asset');
  await p.waitForFunction(()=>document.querySelector('.proxy-asset').textContent==='✓',{timeout:90000});
  const proxy=path.join(c.store,'media',id+'.proxy.mp4'),proxyTimes=cadence(proxy);
  const proxyCountError=proxyTimes.length-originalTimes.length;
  const proxyEndError=Math.abs(proxyTimes.at(-1)-originalTimes.at(-1));
  const proxyMaxError=proxyCountError?null:Math.max(...originalTimes.map((t,i)=>Math.abs(t-proxyTimes[i])));
  const proxyAudio=audioEdge(proxy,299.2,.7);
  const pick=(kind,t)=>p.evaluate(async(kind,t,id)=>{
   const video=document.createElement('video');video.preload='auto';video.muted=true;
   const done=event=>new Promise((resolve,reject)=>{
    const timeout=setTimeout(()=>reject(new Error('media '+event+' timed out')),8000);
    video.addEventListener(event,()=>{clearTimeout(timeout);resolve();},{once:true});
    video.addEventListener('error',()=>{clearTimeout(timeout);reject(new Error('video decode error'));},{once:true});
   });
   let ready=done('loadeddata');video.src='/'+kind+'/'+id;await ready;
   ready=done('seeked');video.currentTime=t;await ready;
   const canvas=document.createElement('canvas');canvas.width=canvas.height=1;
   const ctx=canvas.getContext('2d');ctx.drawImage(video,0,0,1,1);
   return {t:video.currentTime,rgb:[...ctx.getImageData(0,0,1,1).data].slice(0,3)};
  },kind,t,id);
  const browser=[];
  for(const t of alternate?[.2667,299.17,299.30,299.56]:[.2667,299.35,299.56]) {
   const original=await pick('media',t),pview=await pick('proxy',t);
   browser.push({t,original:tailColor(original.rgb),proxy:tailColor(pview.rgb)});
  }
  const pickUI=async()=>{
    await p.click('#proxy-mode');
    assert.equal(await p.$eval('#proxy-mode',n=>n.checked),true);
    const src=await p.evaluate(()=>[...document.querySelectorAll('.asset-card')].length);
    assert.equal(src,1);
  };
  await pickUI();
  const edit=async(k,v)=>p.$eval('[data-clip-field="'+k+'"]',(e,v)=>{e.value=String(v);e.dispatchEvent(new Event('change',{bubbles:true}));},v);
  await p.click('.asset-add');await p.waitForSelector('.tl-clip[data-kind=video]');
  await edit('duration',.5);await edit('sourceIn',.3);
  // App's ruler selects precisely 15 frames for the second cut at 30 fps.
  const xy=await p.$eval('.tl-ruler .tl-line',e=>{
   const r=e.getBoundingClientRect(),zoom=Number(document.querySelector('#timeline-zoom').value);
   return [r.left+zoom*.5,r.top+r.height/2];
  });
  await p.mouse.click(...xy);
  await p.click('.asset-add');await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=video]').length===2);
  await edit('duration',.5);await edit('sourceIn',tailStart);
  const [save]=await Promise.all([p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save'),p.click('#project-save')]);assert.ok(save.ok());
  const pid=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',pid+'.cutstudio.json')));
  assert.equal(saved.fps,30);assert.equal(saved.clips[1].start,.5);
  assert.ok(Math.abs(saved.clips[1].sourceIn-tailStart)<1e-5);
  assert.ok(Math.abs(saved.clips[1].duration-.5)<1e-5);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=video]').length===2);
  const [receipt]=await Promise.all([p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/render'),p.click('#project-export')]);
  assert.equal(receipt.status(),202,await receipt.text());
  await p.waitForSelector('#export-link:not([hidden])',{timeout:35000});
  const out=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download)), {edge,frames}=videoEdge(out,15);
  const cutEdge=frames.findIndex(x=>x==='magenta');
  assert.equal(frames.length,30);
  const expectedProgramEvent=.5+eventTime-tailStart;
  const outputAudio=audioEdge(out,.5,.5);
  const edgeFrameError=edge<0?null:Math.abs(edge-expectedProgramEvent*fps);
  const outputMisalignmentFrames=edge<0||outputAudio===null?null:Math.abs(edge-outputAudio*fps);
  const cutErrorFrames=cutEdge<0?null:Math.abs(cutEdge-15);
  const originalProxyBrowser=browser.every(x=>x.original===x.proxy)&&browser.map(x=>x.original).join(',')===(alternate?'red,magenta,lime,cyan':'red,magenta,cyan');
  const checks={proxyFrameCount:proxyCountError===0,proxyFramePTS:proxyMaxError!==null&&proxyMaxError<=1/fps&&proxyEndError<=1/fps,
   proxyAudio:proxyAudio!==null&&Math.abs(inputAudio-proxyAudio)<=1/fps,browserSeek:originalProxyBrowser,
   cut:cutErrorFrames!==null&&cutErrorFrames<=1,heldFrameAtTailIn:frames[15]==='magenta',videoTimestamp:edgeFrameError!==null&&edgeFrameError<=1+1e-6,
   audioTimestamp:outputAudio!==null&&Math.abs(outputAudio-expectedProgramEvent)<=1/fps,outputAV:outputMisalignmentFrames!==null&&outputMisalignmentFrames<=1};
  assert.deepEqual(c.errors,[]);
  const details={originalCount:originalTimes.length,proxyCount:proxyTimes.length,sourceCadenceMs:deltaCounts(originalTimes),proxyCadenceMs:deltaCounts(proxyTimes),
   proxyMaxError,proxyEndError,inputAudio,proxyAudio,browser,cutEdge,edge,expectedEdgeFrame:Math.round(expectedProgramEvent*fps),edgeFrameError,cutErrorFrames,heldFrameAtTailIn:frames[15],outputAudio,outputMisalignmentFrames,checks};
  console.log(JSON.stringify(details,null,2));
  if(process.env.REQUIRE_MED10==='1')assert.ok(Object.values(checks).every(Boolean),'MED-10 1-frame acceptance failed');
  else console.log(Object.values(checks).every(Boolean)?'PASS synthetic five-minute MED-10 fixture only':'MED-10 failure(s) measured; acceptance is not passed.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
