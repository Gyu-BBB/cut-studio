'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const run=(tool,args,input)=>execFileSync(tool,['-v','error',...args],{input,maxBuffer:5*1024*1024,timeout:30000});
(async()=>{
 const lab=await launch(),p=lab.page;
 try{
  const w=320,h=180,n=40,gray=i=>25+(i*37)%191;
  const silent=path.join(lab.store,'silent-2997.mp4'),audible=path.join(lab.store,'audio-2997.mp4'),raw=Buffer.alloc(w*h*3*n);
  for(let i=0;i<n;i++)raw.fill(gray(i),i*w*h*3,(i+1)*w*h*3);
  run(ff,['-f','rawvideo','-pixel_format','rgb24','-s',w+'x'+h,'-r','30000/1001','-i','-',
   '-vf','setsar=1','-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-g','13','-bf','2',
   '-video_track_timescale','30000','-movie_timescale','30000','-color_range','tv','-colorspace','bt709','-color_primaries','bt709',
   '-color_trc','bt709','-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709','-movflags','+write_colr',silent],raw);
  const tone='aevalsrc=0.15*sin(2*PI*431*t)+0.07*sin(2*PI*133*t*t)|0.09*sin(2*PI*719*t)-0.03*sin(2*PI*291*t*t):s=48000';
  run(ff,['-i',silent,'-f','lavfi','-i',tone,'-map','0:v','-map','1:a','-af','atrim=end_sample=64064',
   '-c:v','copy','-c:a','aac','-ar','48000','-ac','2','-movie_timescale','240000','-video_track_timescale','30000',
   '-movflags','+faststart+write_colr',audible]);
  const bytes=fs.readFileSync(audible);
  const ref=run(ff,['-i',audible,'-vn','-f','s24le','-']);
  assert.ok(ref.length>=64064*6);
  const call=(route,data)=>fetch(lab.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(data)});
  await p.goto(lab.info+'fractional-workbench.html',{waitUntil:'networkidle0'});
  await p.click('#frac-new');await p.waitForFunction(()=>document.querySelector('#frac-id').value.length===32);
  const id=await p.$eval('#frac-id',e=>e.value),open=()=>fetch(lab.info+'api/fractional/projects/'+id).then(r=>r.json()).then(x=>x.project);
  const edit=async(i,key,number)=>p.$$eval('#frac-cuts tr',(rows,[i,key,n])=>{
   const e=rows[i].querySelector('[data-field="'+key+'"]');e.value=String(n);e.dispatchEvent(new Event('input',{bubbles:true}));
  },[i,key,number]);
  async function add(i,file,sourceIn,length){
   const finished=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/assets'&&r.request().method()==='POST');
   await (await p.$('#frac-upload')).uploadFile(file);
   const r=await finished;if(!r.ok())throw Error(await r.text());
   await p.waitForFunction(()=>!document.querySelector('#frac-add').disabled);
   await p.click('#frac-add');
   await edit(i,'sourceInFrame',sourceIn);await edit(i,'lengthFrames',length);
  }
  await add(0,audible,5,10);
  await add(1,silent,4,5);
  await add(2,audible,20,10);
  const reply=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/fractional/save');
  await p.click('#frac-save');const saved=await reply;if(!saved.ok())throw Error(await saved.text());
  const project=await open();assert.equal(project.revision,2);assert.equal(project.cuts.length,3);
  for(const cuts of [
   [{...project.cuts[0],sourceInFrame:6},...project.cuts.slice(1)],
   [{...project.cuts[0],lengthFrames:11},...project.cuts.slice(1)],
   [project.cuts[0],{...project.cuts[1],lengthFrames:6},project.cuts[2]]
  ]){
   const bad=await call('api/fractional/save',{...project,cuts});
   assert.equal(bad.status,400);
   assert.match(await bad.text(),/5프레임/);
  }
  assert.deepEqual(await open(),project);
  await p.reload({waitUntil:'networkidle0'});await p.click('#frac-open');await p.waitForSelector('#frac-cuts tr:nth-child(3)');
  const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/fractional/render');
  await p.click('#frac-render');
  const result=await response;if(!result.ok())throw Error(await result.text());
  assert.equal(result.headers()['content-type'],'video/quicktime');
  const out=path.join(lab.store,'verified-audio.mov');fs.writeFileSync(out,await result.buffer());
  await p.waitForFunction(()=>!document.querySelector('#frac-download').hidden);
  assert.equal(await p.$eval('#frac-download',e=>e.download),'fractional-2997.mov');
  const proof=JSON.parse(run(fp,['-show_frames','-show_streams','-of','json',out]));
  assert.equal(proof.streams.length,3);
  const [v,a,t]=proof.streams;
  assert.deepEqual([t.codec_tag_string,t.avg_frame_rate,t.time_base,t.duration_ts,t.start_pts,t.tags.timecode],
   ['tmcd','30000/1001','1/30000',25025,0,'00:00:00;00']);
  assert.deepEqual([v.avg_frame_rate,v.time_base,v.nb_frames,v.duration_ts],['30000/1001','1/30000','25',25025]);
  assert.deepEqual([a.codec_name,a.sample_rate,a.channels,a.time_base,a.duration_ts],['pcm_s24le','48000',2,'1/48000',40040]);
  assert.deepEqual(proof.frames.filter(x=>x.media_type==='video').map(x=>x.best_effort_timestamp),Array.from({length:25},(_,i)=>i*1001));
  const rendered=run(ff,['-i',out,'-vn','-f','s24le','-']);
  const expected=Buffer.concat([ref.subarray(8008*6,24024*6),Buffer.alloc(8008*6),ref.subarray(32032*6,48048*6)]);
  assert.equal(expected.length,40040*6);assert.deepEqual(rendered,expected);
  const pixels=run(ff,['-i',out,'-an','-vf','format=rgb24,crop=1:1:160:90','-threads','1','-f','rawvideo','-']);
  const ids=[...Array.from({length:10},(_,i)=>i+5),...Array.from({length:5},(_,i)=>i+4),...Array.from({length:10},(_,i)=>i+20)];
  assert.equal(pixels.length,ids.length*3);
  ids.forEach((id,i)=>assert.ok(Math.abs(pixels[i*3]-gray(id))<=4,[id,pixels[i*3]]));
  assert.deepEqual(fs.readFileSync(audible),bytes);assert.deepEqual(await open(),project);
  assert.deepEqual(lab.errors,[]);
  await p.waitForFunction(()=>document.querySelector('#frac-preview').readyState>=2,{timeout:6000});
  const browser=await p.$eval('#frac-preview',v=>({ready:v.readyState,error:v.error?.code??null}));
  console.log('Native 29.97 audio: exact 25 picture IDs, 25025/30000s and 40040/48000s; all stereo PCM24 bytes equal decoded source slices, plus exactly 8008 samples silence. Chrome MOV media state:',browser);
 }finally{await lab.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
