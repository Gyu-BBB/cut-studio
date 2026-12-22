'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const run=(tool,args,input)=>execFileSync(tool,['-v','error',...args],{input,maxBuffer:5*1024*1024,timeout:30000});
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const w=320,h=180,n=20,shade=i=>25+(i*37)%191,rate='60000/1001';
  const raw=Buffer.alloc(w*h*3*n),original=path.join(c.store,'5994-audio.mp4');
  for(let i=0;i<n;i++)raw.fill(shade(i),i*w*h*3,(i+1)*w*h*3);
  run(ff,['-f','rawvideo','-pixel_format','rgb24','-s',w+'x'+h,'-r',rate,'-i','-',
   '-f','lavfi','-i','aevalsrc=0.15*sin(2*PI*431*t)|0.09*sin(2*PI*719*t):s=48000',
   '-map','0:v','-map','1:a','-af','atrim=end_sample='+(n*4004/5),'-c:a','aac','-ac','2','-ar','48000',
   '-vf','setsar=1','-c:v','libx264','-threads','1','-pix_fmt','yuv420p','-bf','2',
   '-video_track_timescale','60000','-movie_timescale','240000','-color_range','tv','-colorspace','bt709',
   '-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709','-movflags','+write_colr','-timecode','00:00:59;58',original],raw);
  const originalBytes=fs.readFileSync(original);
  const ref=run(ff,['-i',original,'-map','0:a:0','-f','s24le','-']);
  const call=(route,data)=>fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(data)});
  await p.goto(c.info+'fractional-workbench.html',{waitUntil:'networkidle0'});
  await p.select('#frac-rate',rate);
  await p.click('#frac-new');await p.waitForFunction(()=>document.querySelector('#frac-id').value.length===32);
  const id=await p.$eval('#frac-id',e=>e.value),open=()=>fetch(c.info+'api/fractional/projects/'+id).then(r=>r.json()).then(x=>x.project);
  assert.equal((await open()).frameRate,rate);
  const validEdl='FCM: DROP FRAME\n001 CAM1 V C 00:00:00;00 00:00:00;01 00:00:00;00 00:00:00;01';
  assert.equal((await call('api/fractional/edl-scan',{id,revision:1,edl:validEdl})).status,400);
  assert.equal(await p.$eval('#frac-start-tc',e=>e.value),'00:00:00;00');
  const apply=async(label)=>{await p.$eval('#frac-start-tc',(e,value)=>e.value=value,label);await p.click('#frac-start-apply');};
  await apply('00:01:00;03');assert.match(await p.$eval('#frac-status',e=>e.textContent),/올바른 DF/);
  await apply('23:59:59;58');
  await (await p.$('#frac-upload')).uploadFile(original);
  const waitFor=(label,index)=>p.waitForFunction((label,i)=>document.querySelector('#frac-source-clock').textContent.startsWith(label+' · '+i+' ·'),{timeout:6000},label,index);
  await waitFor('00:00:59;58',0);
  const next=async(label,index)=>{
   await p.waitForFunction(()=>!document.querySelector('#frac-source-next').disabled);
   await p.$eval('#frac-source-next',e=>e.click());await waitFor(label,index);
  };
  await next('00:00:59;59',1);await next('00:01:00;04',2);
  for(let i=3;i<=5;i++)await next('00:01:00;0'+(i+2),i);
  await p.click('#frac-source-in');
  for(let i=6;i<=10;i++)await next('00:01:00;'+String(i+2).padStart(2,'0'),i);
  await p.click('#frac-source-out');await p.click('#frac-add');
  assert.match(await p.$eval('#frac-clock',e=>e.textContent),/60000\/1001 fps · DF · 5프레임 · 끝점 00:00:00;03/);
  assert.equal(await p.$eval('#frac-edl-tools',e=>e.hidden),true);
  const ack=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/fractional/save');
  await p.click('#frac-save');const saved=await ack;if(!saved.ok())throw Error(await saved.text());
  const proj=await open(),assetId=proj.cuts[0].assetId;
  assert.deepEqual(proj.cuts,[{assetId,sourceInFrame:5,lengthFrames:5}]);
  assert.equal(proj.startTimecode,'23:59:59;58');
  assert.equal((await call('api/fractional/source',{assetId,width:w,height:h,frameRate:'30000/1001'})).status,400);
  assert.equal((await call('api/fractional/save',{...proj,cuts:[],startTimecode:'00:00:00;00',frameRate:'30000/1001'})).status,400);
  assert.equal((await call('api/fractional/new',{name:'rounded',width:w,height:h,frameRate:'59.94'})).status,400);
  const off=await call('api/fractional/save',{...proj,cuts:[{assetId,sourceInFrame:6,lengthFrames:5}]});
  assert.equal(off.status,400);
  assert.match(await off.text(),/5프레임/);
  assert.equal((await call('api/fractional/edl-export',{id,revision:proj.revision,reel:'REEL01'})).status,400);
  await p.reload({waitUntil:'networkidle0'});await p.click('#frac-open');await p.waitForSelector('#frac-cuts tr');
  assert.equal(await p.$eval('#frac-rate',e=>e.value),rate);
  assert.equal(await p.$eval('#frac-start-tc',e=>e.value),'23:59:59;58');
  const res=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/fractional/render');
  await p.click('#frac-render');const response=await res;if(!response.ok())throw Error(await response.text());
  const out=path.join(c.store,'5994-output.mov');fs.writeFileSync(out,await response.buffer());
  await p.waitForFunction(()=>document.querySelector('#frac-preview').readyState>=2);
  assert.equal(await p.$eval('#frac-download',e=>e.download),'fractional-5994.mov');
  const proof=JSON.parse(run(fp,['-show_frames','-show_streams','-of','json',out]));
  const [v,a,t]=proof.streams;
  assert.deepEqual([v.avg_frame_rate,v.time_base,v.nb_frames,v.start_pts,v.duration_ts],[rate,'1/60000','5',0,5005]);
  assert.deepEqual([a.codec_name,a.sample_rate,a.time_base,a.duration_ts],['pcm_s24le','48000','1/48000',4004]);
  assert.deepEqual([t.codec_tag_string,t.avg_frame_rate,t.duration_ts,t.tags.timecode],['tmcd',rate,5005,'23:59:59;58']);
  assert.deepEqual(proof.frames.filter(x=>x.media_type==='video').map(x=>[x.best_effort_timestamp,x.duration]),Array.from({length:5},(_,i)=>[i*1001,1001]));
  const audio=run(ff,['-i',out,'-map','0:a:0','-f','s24le','-']);
  assert.deepEqual(audio,ref.subarray(4004*6,8008*6));
  const image=run(ff,['-i',out,'-an','-vf','format=rgb24,crop=1:1:160:90','-threads','1','-f','rawvideo','-']);
  assert.equal(image.length,15);
  [5,6,7,8,9].forEach((n,i)=>assert.ok(Math.abs(image[i*3]-shade(n))<=4,[n,image[i*3]]));
  assert.deepEqual(fs.readFileSync(original),originalBytes);assert.deepEqual(await open(),proj);
  const silent=path.join(c.store,'5994-silent.mp4');
  run(ff,['-i',original,'-map','0:v','-c:v','copy','-map_metadata','-1','-metadata:s:v:0','timecode=',
   '-write_tmcd','0','-video_track_timescale','60000','-movie_timescale','60000','-movflags','+write_colr',silent]);
  const uploaded=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','X-Filename':'5994-silent.mp4',
   'Content-Type':'application/octet-stream'},body:fs.readFileSync(silent)});
  assert.ok(uploaded.ok,await uploaded.clone().text());
  const silentId=(await uploaded.json()).asset.id;
  const edit=await call('api/fractional/save',{...proj,tailGapFrames:2,cuts:[{assetId:silentId,sourceInFrame:8,lengthFrames:2,gapBeforeFrames:1}]});
  assert.ok(edit.ok,await edit.clone().text());
  const mp4=await call('api/fractional/render',{id,revision:proj.revision+1});
  assert.equal(mp4.headers.get('content-type'),'video/mp4');
  const mp4path=path.join(c.store,'5994-output.mp4');fs.writeFileSync(mp4path,Buffer.from(await mp4.arrayBuffer()));
  const silentProof=JSON.parse(run(fp,['-show_streams','-of','json',mp4path])).streams;
  assert.deepEqual(silentProof.map(x=>[x.codec_tag_string,x.time_base,x.duration_ts,x.tags.timecode]),
   [['avc1','1/60000',5005,'23:59:59;58'],['tmcd','1/60000',5005,'23:59:59;58']]);
  const silentPixels=run(ff,['-i',mp4path,'-vf','format=rgb24,crop=1:1:160:90','-threads','1','-f','rawvideo','-']);
  assert.equal(silentPixels.length,15);
  assert.deepEqual([...silentPixels.subarray(0,3),...silentPixels.subarray(9)],Array(9).fill(0));
  [8,9].forEach((n,i)=>assert.ok(Math.abs(silentPixels[(i+1)*3]-shade(n))<=4));
  assert.deepEqual(c.errors,[]);
  console.log('59.94 DF native source four skipped labels and sequence midnight labels; immutable rate; exact 5 picture frames and 4004 literal stereo samples in Chrome MOV output.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
