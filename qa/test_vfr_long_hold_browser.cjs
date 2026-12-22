// Mac Chrome; optionally REQUIRE_MED10_LONG_HOLD=1 node qa/test_vfr_timestamps_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const run=(prog,args)=>execFileSync(prog,args,{maxBuffer:12*1024*1024,timeout:120000});
const fps=30,duration=300,cut=15;
const variant=process.env.MED10_HOLD_VARIANT||'held';
const options={held:[299+10/30,18,298.9,299.6,'magenta','magenta','lime',1],
               exact:[299.6,12,298.9,299.6,'magenta','lime','lime',0],
               short:[299.7,9,299.6,299.8,'lime','lime','cyan',0]};
assert.ok(Object.hasOwn(options,variant),'MED10_HOLD_VARIANT must be held, exact or short');
const [tailStart,tailLength,priorTime,nextTime,priorColor,cutColor,nextColor,wantAdjustments]=options[variant];
const greenTime=299.6,eventTime=299.8;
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
  const input=path.join(c.store,'mixed-duration-long-hold.mp4');
  // Dense 120 ticks/s provide real VFR frame durations, rather than setting
  // nominal header FPS. The explicit late packets include a 700 ms hold.
  const select="select='if(lt(n,35868),not(mod(n,if(lt(mod(n,420),130),5,if(lt(mod(n,420),280),13,17)))),eq(n,35868)+eq(n,35952)+eq(n,35976)+eq(n,35988)+eq(n,35999))'";
  run(ff,['-v','error','-y','-f','lavfi','-i','color=red:s=160x90:r=120:d='+duration,
   '-f','lavfi','-i',"aevalsrc=exprs='if(gte(t,299.8),0.4*sin(2*PI*800*t),0)':s=44100:d="+duration,
   '-vf',[
    "drawbox=x=0:y=0:w=iw:h=ih:color=magenta:t=fill:enable='gte(n,35868)'",
    "drawbox=x=0:y=0:w=iw:h=ih:color=lime:t=fill:enable='gte(n,35952)'",
    "drawbox=x=0:y=0:w=iw:h=ih:color=cyan:t=fill:enable='gte(n,35976)'",select].join(','),
   '-fps_mode','passthrough','-c:v','libx264','-threads','2','-preset','veryfast','-bf','2','-pix_fmt','yuv420p',
   '-c:a','aac','-movflags','+faststart',input]);
  const originalTimes=cadence(input),origInfo=streams(input);
  const video=origInfo.streams.find(s=>s.codec_type==='video'),audio=origInfo.streams.find(s=>s.codec_type==='audio');
  assert.ok(+origInfo.format.duration>=300&&+origInfo.format.duration<301);
  assert.equal(audio.sample_rate,'44100');assert.ok(video.has_b_frames>0);
  const gaps=deltaCounts(originalTimes);
  assert.ok(gaps.length>=4&&gaps.includes(700),JSON.stringify(gaps));
  const prev=originalTimes.findLast(t=>t<tailStart),next=originalTimes.find(t=>t>=tailStart);
  assert.equal(prev,priorTime);assert.equal(next,nextTime);
  const sourceColors=videoEdge(input).frames;
  assert.equal(sourceColors.length,originalTimes.length);
  const sourceAt=t=>sourceColors[originalTimes.findLastIndex(pts=>pts<=t+1e-6)];
  const observedSource={prior:sourceAt(prev),held:sourceAt(tailStart),next:sourceAt(next),finalCue:sourceAt(eventTime)};
  assert.deepEqual(observedSource,{prior:priorColor,held:cutColor,next:nextColor,finalCue:'cyan'});
  const inputAudio=audioEdge(input,299.55,.44);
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
  const proxyAudio=audioEdge(proxy,299.55,.44);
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
  for(const t of [.2667,299.2,tailStart,299.62,299.86]) {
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
  await edit('duration',tailLength/fps);await edit('sourceIn',tailStart);
  const [save]=await Promise.all([p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save'),p.click('#project-save')]);assert.ok(save.ok());
  const pid=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',pid+'.cutstudio.json')));
  assert.equal(saved.fps,30);assert.equal(saved.clips[1].start,.5);
  assert.ok(Math.abs(saved.clips[1].sourceIn-tailStart)<1e-5);
  assert.ok(Math.abs(saved.clips[1].duration-tailLength/fps)<1e-5);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=video]').length===2);
  const [receipt]=await Promise.all([p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/render'),p.click('#project-export')]);
  assert.equal(receipt.status(),202,await receipt.text());
  await p.waitForSelector('#export-link:not([hidden])',{timeout:35000});
  const {id:renderId}=await receipt.json();
  const job=await p.evaluate(async id=>(await fetch('/api/render/'+id)).json(),renderId);
  const adjustments=job.heldFramePredecessorAdjustments||0;
  const out=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download)), {edge,frames}=videoEdge(out,cut);
  const cutEdge=frames.findIndex(x=>x!==frames[0]);
  assert.equal(frames.length,cut+tailLength);
  const expectedProgramEvent=.5+eventTime-tailStart;
  const outputAudio=audioEdge(out,.5,tailLength/fps);
  const edgeFrameError=edge<0?null:Math.abs(edge-expectedProgramEvent*fps);
  const outputMisalignmentFrames=edge<0||outputAudio===null?null:Math.abs(edge-outputAudio*fps);
  const cutErrorFrames=cutEdge<0?null:Math.abs(cutEdge-cut);
  const greenEdge=frames.indexOf('lime',cut),expectedGreen=Math.max(cut,(cut/fps+greenTime-tailStart)*fps);
  const greenError=greenEdge<0?null:Math.abs(greenEdge-expectedGreen);
  const wanted=Array.from({length:cut+tailLength},(_,i)=>i<cut?sourceAt(.3+i/fps):sourceAt(tailStart+(i-cut)/fps));
  const contentMismatches=frames.flatMap((actual,i)=>actual===wanted[i]?[]:[{frame:i,expected:wanted[i],actual}]);
  const originalProxyBrowser=browser.every(x=>x.original===x.proxy&&x.original===sourceAt(x.t));
  const checks={proxyFrameCount:proxyCountError===0,proxyFramePTS:proxyMaxError!==null&&proxyMaxError<=1/fps&&proxyEndError<=1/fps,
   proxyAudio:proxyAudio!==null&&Math.abs(inputAudio-proxyAudio)<=1/fps,browserSeek:originalProxyBrowser,
   cut:cutErrorFrames!==null&&cutErrorFrames<=1,heldFrameAtTailIn:frames[cut]===cutColor,predecessorRoute:adjustments===wantAdjustments,oracle:contentMismatches.length===0,lateGreen:greenError!==null&&greenError<=1+1e-6,videoTimestamp:edgeFrameError!==null&&edgeFrameError<=1+1e-6,
   audioTimestamp:outputAudio!==null&&Math.abs(outputAudio-expectedProgramEvent)<=1/fps,outputAV:outputMisalignmentFrames!==null&&outputMisalignmentFrames<=1};
  assert.deepEqual(c.errors,[]);
  const details={fixture:'neutral synthetic; not camera footage',variant,adjustments,sourceVideoBFrames:video.has_b_frames,sourceAudioRate:audio.sample_rate,prev,next,SourceIn:tailStart,sourcePredecessorAgeSeconds:tailStart-prev,observedSource,originalCount:originalTimes.length,proxyCount:proxyTimes.length,sourceCadenceMs:deltaCounts(originalTimes),proxyCadenceMs:deltaCounts(proxyTimes),
   proxyMaxError,proxyEndError,inputAudio,proxyAudio,browser,cutEdge,edge,expectedEdgeFrame:Math.round(expectedProgramEvent*fps),edgeFrameError,cutErrorFrames,heldFrameAtTailIn:frames[cut],greenEdge,expectedGreen,greenError,contentMismatches,outputAudio,outputMisalignmentFrames,checks};
  console.log(JSON.stringify(details,null,2));
  if(process.env.REQUIRE_MED10_LONG_HOLD==='1')assert.ok(Object.values(checks).every(Boolean),'MED-10 1-frame acceptance failed');
  else console.log(Object.values(checks).every(Boolean)?'PASS synthetic mixed-duration fixture only':'MED-10 failure(s) measured; acceptance is not passed.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
