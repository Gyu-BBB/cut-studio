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
  const wav=path.join(lab.store,'independent.wav'),hot=path.join(lab.store,'hot.wav'),mono=path.join(lab.store,'mono.wav');
  const count=32032;
  const wave = (filename,value,channels=2) => {
   const width=channels*3,b=Buffer.alloc(44+count*width);
   b.write('RIFF',0);b.writeUInt32LE(b.length-8,4);b.write('WAVEfmt ',8);
   b.writeUInt32LE(16,16);b.writeUInt16LE(1,20);b.writeUInt16LE(channels,22);
   b.writeUInt32LE(48000,24);b.writeUInt32LE(48000*width,28);
   b.writeUInt16LE(width,32);b.writeUInt16LE(24,34);b.write('data',36);b.writeUInt32LE(b.length-44,40);
   for(let i=0;i<count;i++)for(let k=0;k<channels;k++)b.writeIntLE(value(i,k),44+(i*channels+k)*3,3);
   fs.writeFileSync(filename,b);
   return b.subarray(44);
  };
  const wavRef=wave(wav,(i,k)=>k?(i*93)%500000-250000:450000-(i*259)%900000);
  wave(hot,()=>0x7fffff);wave(mono,()=>10000,1);
  await add(0,audible,5,15);
  await edit(0,'gapBeforeFrames',5);
  const audioField=async(i,key,value)=>p.$$eval('#frac-audio-clips tr',(rows,[i,k,n])=>{
   const e=rows[i].querySelector('[data-field="'+k+'"]');e.value=String(n);e.dispatchEvent(new Event('input',{bubbles:true}));
  },[i,key,value]);
  const uploadAudio=async(file,ok)=>{
   const verify=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/fractional/audio-source');
   await (await p.$('#frac-audio-upload')).uploadFile(file);
   const r=await verify;assert.equal(r.ok(),ok,await r.text());
   if(!ok)return '';
   await p.waitForFunction(name=>document.querySelector('#frac-audio-source').textContent.includes(name),{},path.basename(file));
   return p.$eval('#frac-audio-source',e=>e.textContent);
  };
  await uploadAudio(mono,false);
  assert.match(await uploadAudio(wav,true),/independent.wav · 32032 샘플/);
  await p.waitForFunction(()=>!document.querySelector('#frac-audio-add').disabled);
  await p.click('#frac-audio-add');
  await audioField(0,'sourceInFrame',5);await audioField(0,'lengthFrames',10);
  await p.click('#frac-audio-add');
  await audioField(1,'timelineFrame',15);
  const reply=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/fractional/save');
  await p.click('#frac-save');const saved=await reply;if(!saved.ok())throw Error(await saved.text());
  const project=await open(),[first,second]=project.audioClips;
  assert.deepEqual([first.timelineFrame,first.sourceInFrame,first.lengthFrames],[0,5,10]);
  assert.deepEqual([second.timelineFrame,second.sourceInFrame,second.lengthFrames],[15,0,5]);
  assert.equal(first.assetId,second.assetId);
  for(const clips of [
   [first,{...second,timelineFrame:5}], [first,{...second,sourceInFrame:20}],
   [first,{...second,timelineFrame:10,sourceInFrame:1}], [first,{...second,timelineFrame:20}],
   [first,{...second,assetId:project.cuts[0].assetId}],[{...first,gain:2}],
  ]){
   const r=await call('api/fractional/save',{...project,audioClips:clips});assert.equal(r.status,400);
  }
  assert.deepEqual(await open(),project);
  await p.reload({waitUntil:'networkidle0'});await p.click('#frac-open');await p.waitForSelector('#frac-audio-clips tr:nth-child(2)');
  assert.deepEqual(await p.$$eval('#frac-audio-clips input',e=>e.map(x=>x.valueAsNumber)),[0,5,10,15,0,5]);
  const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/fractional/render');
  await p.click('#frac-render');const result=await response;if(!result.ok())throw Error(await result.text());
  assert.equal(result.headers()['content-type'],'video/quicktime');
  const out=path.join(lab.store,'independent-output.mov');fs.writeFileSync(out,await result.buffer());
  await p.waitForFunction(()=>document.querySelector('#frac-preview').readyState>=2);
  const proof=JSON.parse(run(fp,['-show_frames','-show_streams','-of','json',out]));
  const [v,a,t]=proof.streams;
  assert.deepEqual([v.avg_frame_rate,v.time_base,v.nb_frames,v.duration_ts],['30000/1001','1/30000','20',20020]);
  assert.deepEqual([a.codec_name,a.channels,a.time_base,a.duration_ts],['pcm_s24le',2,'1/48000',32032]);
  assert.deepEqual([t.codec_tag_string,t.duration_ts],['tmcd',20020]);
  assert.deepEqual(proof.frames.filter(x=>x.media_type==='video').map(x=>[x.best_effort_timestamp,x.duration]),
   Array.from({length:20},(_,i)=>[i*1001,1001]));
  const actual=run(ff,['-i',out,'-map','0:a:0','-f','s24le','-']);
  const expected=Buffer.alloc(32032*6);
  for(let s=0;s<32032;s++)for(let k=0;k<2;k++){
   const read=(b,i)=>b.readIntLE((i*2+k)*3,3);
   const original=s>=8008?read(ref,s):0;
   const over=s<16016?read(wavRef,s+8008):s>=24024?read(wavRef,s-24024):0;
   expected.writeIntLE(original+over,(s*2+k)*3,3);
  }
  assert.deepEqual(actual,expected);
  const pixels=run(ff,['-i',out,'-an','-vf','format=rgb24,crop=1:1:160:90','-threads','1','-f','rawvideo','-']);
  assert.deepEqual(pixels.subarray(0,15),Buffer.alloc(15));
  for(let i=5;i<20;i++)assert.ok(Math.abs(pixels[i*3]-gray(i))<=4);
  await uploadAudio(hot,true);
  await p.waitForFunction(()=>!document.querySelector('#frac-audio-add').disabled);
  await p.click('#frac-audio-add');
  const rejectSave=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/fractional/save');
  await p.click('#frac-save');assert.equal((await rejectSave).ok(),true);
  const reject=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/fractional/render');
  await p.click('#frac-render');const failed=await reject;assert.equal(failed.status(),400);assert.match(await failed.text(),/클리핑/);
  assert.equal(await p.$eval('#frac-download',e=>e.hidden),true);
  // A WAV-only mix on an otherwise silent picture timeline still exports PCM MOV.
  // The short silent leading gap is intentionally off the 29.97 audio lattice:
  // only the whole document and actual audio clips must be sample-aligned.
  const uploaded=await fetch(lab.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','X-Filename':'silent-2997.mp4',
   'Content-Type':'application/octet-stream'},body:fs.readFileSync(silent)});
  assert.ok(uploaded.ok,await uploaded.clone().text());
  const videoOnlyId=(await uploaded.json()).asset.id,latest=await open();
  const wavOnly=await call('api/fractional/save',{...latest,cuts:[{assetId:videoOnlyId,sourceInFrame:2,lengthFrames:9,gapBeforeFrames:1}],
   audioClips:[{...first,lengthFrames:5}]});
  assert.ok(wavOnly.ok,await wavOnly.clone().text());
  const last=(await wavOnly.json()).project;
  const audioOnly=await call('api/fractional/render',{id,revision:last.revision});
  assert.ok(audioOnly.ok,await audioOnly.clone().text());
  const audioOnlyPath=path.join(lab.store,'overlay-only.mov');fs.writeFileSync(audioOnlyPath,Buffer.from(await audioOnly.arrayBuffer()));
  const audioOnlySamples=run(ff,['-i',audioOnlyPath,'-map','0:a:0','-f','s24le','-']);
  assert.deepEqual(audioOnlySamples,Buffer.concat([wavRef.subarray(8008*6,16016*6),Buffer.alloc(8008*6)]));
  assert.deepEqual(fs.readFileSync(audible),bytes);
  assert.deepEqual(fs.readFileSync(wav).subarray(44),wavRef);
  assert.deepEqual(lab.errors,[]);
  console.log('Fractional WAV lane: real Mac Chrome save/reopen, exact 20 video frames and 32,032 stereo PCM24 samples across independent source trims and overlap; rejects wrong media, overlapping overlays, off-grid cuts and clipping.');
 }finally{await lab.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
