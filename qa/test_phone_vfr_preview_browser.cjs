'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const run=(tool,args)=>execFileSync(tool,args,{maxBuffer:10*1024*1024,timeout:90000});
const decodePTS=file=>JSON.parse(run(probe,['-v','error','-threads','2','-protocol_whitelist','file','-select_streams','v:0',
 '-show_entries','stream=codec_name,start_time,time_base:frame=best_effort_timestamp_time','-of','json',file]));
const seconds=info=>info.frames.map(f=>Number(f.best_effort_timestamp_time));
const hash=file=>crypto.createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const nominal='c75ae1775964d2e4844a640aff03246c4c971aed96ecb8970bed222966139ba7';
const fixture=process.env.CUT_STUDIO_PIXEL6_VFR;
function assess(source,preview,exact){
 const orig=seconds(source), dest=seconds(preview);
 const diffs=orig.slice(1).map((t,i)=>t-orig[i]);
 const maxError=orig.length===dest.length?Math.max(...orig.map((x,i)=>Math.abs(x-dest[i]))):null;
 console.log(JSON.stringify({sourceCodec:source.streams[0].codec_name,sourceFrames:orig.length,previewFrames:dest.length,
  minSpacing:Math.min(...diffs),maxSpacing:Math.max(...diffs),sourceClock:source.streams[0].time_base,previewClock:preview.streams[0].time_base,maxError}));
 assert.ok(Math.max(...diffs)-Math.min(...diffs)>.02,'fixture must have proven variable cadence');
 if(exact){
  assert.equal(dest.length,orig.length);assert.ok(maxError<=.000002,{maxError});
 }
 return {orig,dest};
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  let file;
  if(fixture){
   file=path.resolve(fixture);assert.ok(fs.statSync(file).size<56500000);assert.equal(hash(file),nominal);
  }else{
   file=path.join(c.store,'vfr-timestamp-fixture.mov');
   run(ff,['-v','error','-f','lavfi','-i','testsrc2=s=160x90:r=120:d=2',
    '-f','lavfi','-i','sine=f=431:sample_rate=44100:d=2','-vf',"select='not(mod(n,4+4*mod(floor(n/28),2)))'",
    '-fps_mode','passthrough','-c:v','libx264','-preset','ultrafast','-threads','1','-c:a','aac','-movflags','+faststart',file]);
  }
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const receipt=await fetch(c.info+'api/assets',{method:'POST',headers:{
     'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':path.basename(file)},
     body:fs.readFileSync(file)});
  assert.equal(receipt.status,201,await receipt.clone().text());
  const {asset}=await receipt.json();
  assert.ok(asset.previewUrl);
  const disk=path.join(c.store,'media');
  const derivative=path.join(disk,asset.id+'-preview.mp4'),original=path.join(disk,asset.id+path.extname(file));
  const native=decodePTS(original),compat=decodePTS(derivative);
  assert.equal(compat.streams[0].codec_name,'h264');
  const {orig,dest}=assess(native,compat,process.env.CUT_STUDIO_VFR_DIAGNOSTIC!=='1');
  if(fixture){assert.equal(native.streams[0].codec_name,'hevc');assert.equal(orig.length,309);assert.equal(hash(original),nominal);}
  assert.equal(hash(original),hash(file));
  const wanted=orig[Math.floor(orig.length*.72)];
  const at=await p.evaluate(async({url,t})=>{
   const v=document.createElement('video');v.muted=true;v.preload='auto';v.src=url;
   const load=(events,success)=>new Promise((resolve,reject)=>{
    if(success())return resolve();
    const check=()=>{if(success()){clearTimeout(timer);for(const e of events)v.removeEventListener(e,check);resolve();}};
    const timer=setTimeout(()=>reject(Error('Browser video metadata/seek timeout')),8000);
    for(const e of events)v.addEventListener(e,check);
   });
   await load(['loadedmetadata'],()=>v.readyState>=1);v.currentTime=t;
   await load(['seeked','loadeddata'],()=>!v.seeking&&v.readyState>=2);
   const canvas=document.createElement('canvas');canvas.width=canvas.height=16;
   const ctx=canvas.getContext('2d');ctx.drawImage(v,0,0,16,16);
   const pixels=Array.from(ctx.getImageData(0,0,16,16).data);
   const result={t:v.currentTime,duration:v.duration,nonblack:pixels.some((x,i)=>i%4!==3&&x>30)};
   v.removeAttribute('src');v.load();return result;
  },{url:asset.previewUrl,t:wanted+.004});
  assert.ok(at.nonblack&&Math.abs(at.t-wanted-.004)<.001,{at,wanted});
  assert.ok(at.duration>dest.at(-1));
  const ainfo=file=>JSON.parse(run(probe,['-v','error','-protocol_whitelist','file','-select_streams','a:0',
    '-show_entries','stream=codec_name,duration,start_time','-of','json',file])).streams[0];
  const a=ainfo(original),b=ainfo(derivative);
  assert.equal(b.codec_name,'aac');assert.ok(Math.abs(+a.start_time-+b.start_time)<.04);
  assert.ok(Math.abs(+a.duration-+b.duration)<.04);
  assert.deepEqual(c.errors,[]);
  console.log('Compatible derivative, browser playback seek, audio track timing and untouched original checked');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
