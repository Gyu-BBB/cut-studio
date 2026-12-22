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
  const unity=await open(),[first,second]=unity.audioClips;
  const setGain=async(name,value)=>p.$eval('#frac-'+name+'-gain',(e,v)=>{
   e.value=String(v);e.dispatchEvent(new Event('input',{bubbles:true}));
  },value);
  await setGain('embedded',-6);await setGain('overlay',3);
  const audioSaved=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/fractional/save');
  await p.click('#frac-save');assert.equal((await audioSaved).ok(),true);
  const got=await open(),mixer={embedded:{gainDb:-6,muted:false},overlay:{gainDb:3,muted:false}};
  assert.deepEqual(got.audioMixer,mixer);
  for(const mixer of [
   {overlay:{gainDb:3,muted:false}},
   {embedded:{gainDb:-25,muted:false},overlay:{gainDb:3,muted:false}},
   {embedded:{gainDb:true,muted:false},overlay:{gainDb:3,muted:false}},
   {embedded:{gainDb:-6,muted:1},overlay:{gainDb:3,muted:false}},
   {embedded:{gainDb:3.5,muted:false},overlay:{gainDb:3,muted:false}},
  ]){
   assert.equal((await call('api/fractional/save',{...got,audioMixer:mixer})).status,400);
  }
  assert.deepEqual(await open(),got);
  await p.reload({waitUntil:'networkidle0'});await p.click('#frac-open');await p.waitForSelector('#frac-audio-clips tr:nth-child(2)');
  assert.equal(await p.$eval('#frac-embedded-gain',e=>e.valueAsNumber),-6);
  assert.equal(await p.$eval('#frac-overlay-gain',e=>e.valueAsNumber),3);
  assert.equal(await p.$eval('#frac-overlay-mute',e=>e.checked),false);
  const q=2**24,coefficient=db=>Math.round(q*10**(db/20));
  const quantize=(s,k)=>Math.sign(s)*Math.floor((Math.abs(s)*k+q/2)/q);
  const pcmExpected=state=>{
   const out=Buffer.alloc(32032*6),a=coefficient(state.embedded.gainDb),b=coefficient(state.overlay.gainDb);
   for(let s=0;s<32032;s++)for(let k=0;k<2;k++){
    const read=(bytes,i)=>bytes.readIntLE((i*2+k)*3,3);
    const original=s>=8008?read(ref,s):0;
    const over=s<16016?read(wavRef,s+8008):s>=24024?read(wavRef,s-24024):0;
    const val=(state.embedded.muted?0:quantize(original,a))+(state.overlay.muted?0:quantize(over,b));
    out.writeIntLE(val,(s*2+k)*3,3);
   }
   return out;
  };
  const checkOutput=async(state,label)=>{
   const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/fractional/render');
   await p.click('#frac-render');const result=await response;if(!result.ok())throw Error(await result.text());
   const out=path.join(lab.store,label+'.mov');fs.writeFileSync(out,await result.buffer());
   await p.waitForFunction(()=>document.querySelector('#frac-preview').readyState>=2);
   const proof=JSON.parse(run(fp,['-show_streams','-of','json',out])).streams;
   assert.deepEqual(proof.map(x=>[x.codec_tag_string,x.time_base,x.duration_ts]),
    [['avc1','1/30000',20020],['in24','1/48000',32032],['tmcd','1/30000',20020]]);
   assert.deepEqual(run(ff,['-i',out,'-map','0:a:0','-f','s24le','-']),pcmExpected(state));
   const pixels=run(ff,['-i',out,'-an','-vf','format=rgb24,crop=1:1:160:90','-threads','1','-f','rawvideo','-']);
   assert.equal(pixels.length,60);
   assert.deepEqual(pixels.subarray(0,15),Buffer.alloc(15));
   for(let i=5;i<20;i++)assert.ok(Math.abs(pixels[i*3]-gray(i))<=4);
  };
  const saveMixer=async()=>{
   const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/fractional/save');
   await p.click('#frac-save');const result=await response;if(!result.ok())throw Error(await result.text());
   await p.waitForFunction(()=>!document.querySelector('#frac-render').disabled);
   return (await open()).audioMixer;
  };
  await checkOutput(mixer,'gain-overlap');
  await p.click('#frac-overlay-mute');let state=await saveMixer();
  assert.equal(state.overlay.muted,true);assert.equal(state.embedded.muted,false);
  await checkOutput(state,'overlay-muted');
  await p.click('#frac-embedded-mute');await p.click('#frac-overlay-mute');state=await saveMixer();
  assert.equal(state.overlay.muted,false);assert.equal(state.embedded.muted,true);
  await checkOutput(state,'embedded-muted');
  await p.click('#frac-overlay-mute');state=await saveMixer();
  assert.equal(state.overlay.muted,true);assert.equal(state.embedded.muted,true);
  await checkOutput(state,'both-muted');
  assert.equal(await p.$eval('#frac-edl-export',e=>e.disabled),true);
  assert.deepEqual((await open()).audioClips,[first,second]);
  const withoutOverlay=await call('api/fractional/save',{...await open(),audioClips:[],
   audioMixer:{embedded:{gainDb:-6,muted:false},overlay:{gainDb:0,muted:false}}});
  assert.ok(withoutOverlay.ok,await withoutOverlay.clone().text());
  const single=(await withoutOverlay.json()).project;
  const withoutOutput=await call('api/fractional/render',{id,revision:single.revision});
  assert.ok(withoutOutput.ok,await withoutOutput.clone().text());
  const only=path.join(lab.store,'embedded-gain-no-wav.mov');
  fs.writeFileSync(only,Buffer.from(await withoutOutput.arrayBuffer()));
  assert.deepEqual(run(ff,['-i',only,'-map','0:a:0','-f','s24le','-']),
   pcmExpected({embedded:single.audioMixer.embedded,overlay:{gainDb:0,muted:true}}));
  assert.deepEqual(fs.readFileSync(audible),bytes);
  assert.deepEqual(fs.readFileSync(wav).subarray(44),wavRef);
  assert.deepEqual(lab.errors,[]);
  console.log('Mac Chrome fractional mixer: persisted −6/+3 dB and two independent mutes; four exact PCM24 renders, 32,032 stereo samples each, unchanged video, clocks and segment placements.');
 }finally{await lab.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
