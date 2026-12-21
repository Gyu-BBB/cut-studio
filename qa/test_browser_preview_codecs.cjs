const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),
  {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
(async()=>{
 const c=await launch(), p=c.page;
 const enc=(file,args)=>{
   const out=path.join(c.store,file);
   execFileSync(ff,['-v','error','-y',...args,out]);return out;
 };
 const importFile=async file=>{
   const r=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local',
      'Content-Type':'application/octet-stream','X-Filename':path.basename(file)},body:fs.readFileSync(file)});
   assert.equal(r.status,201,await r.clone().text());return (await r.json()).asset;
 };
 const video=['-f','lavfi','-i','color=red:s=320x240:r=24'], audio=['-f','lavfi','-i','sine=frequency=431:sample_rate=48000'];
 try{
  const cases=[
   {file:enc('muxed.mp4',[...video,...audio,'-t','0.5','-c:v','libx264','-pix_fmt','yuv420p','-c:a','alac']),preview:true,w:320,h:240,audio:true},
   {file:enc('audio.m4a',[...audio,'-t','0.5','-c:a','alac']),preview:true,w:0,h:0,audio:true},
   {file:enc('ordinary.mp4',[...video,...audio,'-t','0.5','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac']),preview:false,w:320,h:240,audio:true},
   {file:enc('odd.mkv',['-f','lavfi','-i','testsrc=s=321x241:r=24','-t','0.5','-c:v','ffv1','-pix_fmt','yuv444p']),preview:true,w:320,h:240,audio:false},
  ];
  await p.goto(c.info,{waitUntil:'networkidle0'});
  for(const test of cases){
   const a=await importFile(test.file);
   assert.equal(Boolean(a.previewUrl),test.preview,path.basename(test.file));
   const data=JSON.parse(fs.readFileSync(path.join(c.store,'media',a.id+'.json')));
   assert.ok(fs.readFileSync(test.file).equals(fs.readFileSync(path.join(c.store,'media',data.filename))));
   const pathUsed=a.previewUrl||a.url;
   const decoded=await p.evaluate(async ({tag,url})=>{
    const m=document.createElement(tag);
    m.preload='auto';m.src=url;
    return new Promise((resolve,reject)=>{
      const timeout=setTimeout(()=>reject(Error('decode timeout: '+url)),5000);
      function done(fn,val){clearTimeout(timeout);fn(val);}
      m.addEventListener('loadeddata',()=>done(resolve,{w:m.videoWidth||0,h:m.videoHeight||0,
        duration:m.duration,src:new URL(m.currentSrc).pathname}),{once:true});
      m.addEventListener('error',()=>done(reject,Error(m.error?.message)),{once:true});
    });
   },{tag:test.w?'video':'audio',url:pathUsed});
   assert.equal(decoded.src,pathUsed);assert.equal(decoded.w,test.w);assert.equal(decoded.h,test.h);
   assert.ok(decoded.duration>=.49&&decoded.duration<=.55,JSON.stringify(decoded));
   const streams=JSON.parse(execFileSync(probe,['-v','error','-show_streams','-of','json',
      path.join(c.store,'media',data.previewFilename||data.filename)])).streams;
   if(test.w){const v=streams.find(s=>s.codec_type==='video');assert.equal(v.codec_name,'h264');assert.equal(v.pix_fmt,'yuv420p');}
   if(test.audio){const audio=streams.find(s=>s.codec_type==='audio');assert.equal(audio.codec_name,'aac');assert.equal(audio.profile,'LC');}
   console.log(path.basename(test.file),decoded);
  }
  assert.deepEqual(c.errors,[]);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
