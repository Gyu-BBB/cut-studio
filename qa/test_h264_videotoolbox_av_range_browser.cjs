'use strict';
// Explicit, extra Mac acceptance only. Do not run during another regression,
// a user session, or other media work. Two outputs x 18 frames = 1.2 s total.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {createHash}=require('node:crypto'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const W=1280,H=720,FPS=30,COUNT=18;
const ORIG_HZ=440,PCM_HZ=730,PROXY_HZ=950;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const hash=file=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const run=(args,opts={})=>execFileSync(ff,['-v','error','-nostdin','-threads','1',...args],{
 timeout:18000,maxBuffer:8*1024*1024,...opts});
const codecs=['-c:v','libx264','-threads','1','-preset','ultrafast','-pix_fmt','yuv420p',
 '-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-color_range','tv',
 '-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709:fullrange=off'];
const audioOpts=['-c:a','aac','-ar','48000','-ac','2','-b:a','128k'];
// Read the same four center pixels in each 720p frame, without resampling.
 // A measured extreme 1280x720→2x2 scale changed uniform blue to B=174/226
 // depending on output row, while direct crop measured B=250 on all four.
const rgb=file=>run(['-i',file,'-map','0:v:0','-vf','crop=2:2:iw/2:ih/2,format=rgb24',
 '-threads','1','-fps_mode','passthrough','-f','rawvideo','-']);
const pcm=file=>run(['-i',file,'-map','0:a:0','-ac','2','-ar','48000','-f','s16le','-']);

function original(file){
 // Frames 0..11 red; frames 12..29 blue. Source registration sees normal SDR.
 run(['-f','lavfi','-i','color=red:s=1280x720:r=30:d=0.4',
      '-f','lavfi','-i','color=blue:s=1280x720:r=30:d=0.6',
      '-f','lavfi','-i','sine=frequency='+ORIG_HZ+':sample_rate=48000:duration=1',
      '-filter_complex_threads','1','-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[out]',
      '-map','[out]','-map','2:a:0','-r','30','-t','1',...codecs,...audioOpts,file]);
}
function proxy(file){
 // Deliberately different synthetic preview bytes: a real export must NOT
 // decode these pixels or samples merely because preview proxy mode is on.
 run(['-f','lavfi','-i','color=lime:s=320x180:r=30:d=1',
      '-f','lavfi','-i','sine=frequency='+PROXY_HZ+':sample_rate=48000:duration=1',
      '-t','1',...codecs,...audioOpts,file]);
}
function wav(file){
 // Nonmusical diagnostic 48 kHz PCM16 stereo tone, exact 48,000 sample frames.
 const rate=48000,frames=48000,bytes=frames*4,b=Buffer.alloc(44+bytes);
 b.write('RIFF',0);b.writeUInt32LE(36+bytes,4);b.write('WAVEfmt ',8);
 b.writeUInt32LE(16,16);b.writeUInt16LE(1,20);b.writeUInt16LE(2,22);
 b.writeUInt32LE(rate,24);b.writeUInt32LE(rate*4,28);b.writeUInt16LE(4,32);
 b.writeUInt16LE(16,34);b.write('data',36);b.writeUInt32LE(bytes,40);
 for(let i=0;i<frames;i++){
   const v=Math.round(.08*32767*Math.sin(2*Math.PI*PCM_HZ*i/rate));
   b.writeInt16LE(v,44+i*4);b.writeInt16LE(v,46+i*4);
 }
 fs.writeFileSync(file,b);
}
function unsafeGamut(file){
 // Small, real registered 8-bit wide-gamut SDR metadata fixture, not HDR
 // reconstruction. Guard must reject the registered BT.2020 source even if
 // the caller falsifies its public sourceColor in a render request.
 run(['-f','lavfi','-i','color=white:s=160x90:r=30:d=0.2','-an','-c:v','libx264',
      '-threads','1','-preset','ultrafast','-pix_fmt','yuv420p',
      '-color_primaries','bt2020','-color_trc','bt709','-colorspace','bt2020nc','-color_range','tv',
      '-x264-params','colorprim=bt2020:transfer=bt709:colormatrix=bt2020nc:fullrange=off',file]);
}

function assertColors(buf,reds,blues){
 assert.equal(buf.length,(reds+blues)*12);
 for(let frame=0;frame<reds+blues;frame++){
   const color=frame<reds?0:2;
   for(let j=0;j<12;j+=3){
     const v=buf.subarray(frame*12+j,frame*12+j+3);
     assert.ok(v[color]>215&&v[1]<45&&v[2-color]<45,
               'wrong declared source frame '+frame+' '+JSON.stringify([...v]));
   }
 }
}
function tone(buf,hz,start=.10,end=.50){
 // Analyze the interior, excluding AAC priming/edge padding. Average both
 // actual decoded channels; no audio file is retained beyond this QA store.
 assert.ok(buf.length%4===0&&buf.length/4>=Math.round(end*48000));
 let a=0,b=0,first=Math.round(start*48000),last=Math.round(end*48000);
 for(let i=first;i<last;i++){
   const v=(buf.readInt16LE(i*4)+buf.readInt16LE(i*4+2))/65536,t=2*Math.PI*i*hz/48000;
   a+=v*Math.cos(t);b+=v*Math.sin(t);
 }
 return 2*Math.hypot(a,b)/(last-first);
}
function proof(file){
 const info=JSON.parse(execFileSync(fp,['-v','error','-show_streams','-show_packets','-of','json',file],
                                     {encoding:'utf8',timeout:10000,maxBuffer:2*1024*1024}));
 assert.equal(info.streams.length,2);
 const v=info.streams.find(s=>s.codec_type==='video'),a=info.streams.find(s=>s.codec_type==='audio');
 assert.deepEqual([v.codec_name,v.codec_tag_string,v.pix_fmt,v.width,v.height,v.avg_frame_rate,Number(v.nb_frames)],
                  ['h264','avc1','yuv420p',W,H,'30/1',COUNT]);
 assert.deepEqual([a.codec_name,a.sample_rate,a.channels],['aac','48000',2]);
 const pts=info.packets.filter(s=>s.codec_type==='video').map(p=>Number(p.pts_time)).sort((x,y)=>x-y);
 assert.equal(pts.length,COUNT);assert.ok(pts.every((x,i)=>Math.abs(x-i/FPS)<.00001));
 assert.ok(Math.abs(Number(v.duration)-COUNT/FPS)<.00001);
 // Container-declared 0.6 s audio duration; decoded AAC may contain padding.
 const [n,d]=a.time_base.split('/').map(Number);
 assert.equal(Number(a.duration_ts)*n*48000/d,COUNT*1600);
 const picture=rgb(file),audio=pcm(file);
 // Clip sourceIn=3 frames, range starts at +3 and ends +21 exclusive:
 // source frames 6..23, hence exactly 6 red then 12 blue. Preview is green.
 assertColors(picture,6,12);
 const tones={source:tone(audio,ORIG_HZ),mixedWav:tone(audio,PCM_HZ),proxy:tone(audio,PROXY_HZ)};
 assert.ok(tones.source>.02&&tones.mixedWav>.02&&
           Math.min(tones.source,tones.mixedWav)>tones.proxy*8,JSON.stringify(tones));
 return {picture,audio,tones,frames:COUNT,declaredAudioFrames:COUNT*1600};
}

(async()=>{
 assert.equal(process.platform,'darwin');
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.equal(process.env.CUT_STUDIO_QA_H264_AV_ACCEPT,'1');
 const c=await launch(),p=c.page;
 try{
   const origin=path.join(c.store,'source-red-blue.mp4'),mix=path.join(c.store,'mix.wav'),
         wide=path.join(c.store,'negative-wide.mp4');
   original(origin);wav(mix);unsafeGamut(wide);
   assertColors(rgb(origin),12,18);
   async function post(route,data,file){
     const r=await fetch(c.info+'api/'+route,{method:'POST',
       headers:{'X-Cut-Studio':'local','Content-Type':file?'application/octet-stream':'application/json',
                ...(file?{'X-Filename':file}:{})},body:file?data:JSON.stringify(data)});
     assert.ok(r.ok,await r.clone().text());return r.json();
   }
   const asset=(await post('assets',fs.readFileSync(origin),'source-red-blue.mp4')).asset;
   const voice=(await post('assets',fs.readFileSync(mix),'mix.wav')).asset;
   const negative=(await post('assets',fs.readFileSync(wide),'negative-wide.mp4')).asset;
   assert.deepEqual(asset.sourceColor,{color_primaries:'bt709',color_transfer:'bt709',color_space:'bt709',color_range:'tv',pix_fmt:'yuv420p'});
   assert.equal(asset.hasAudio,true);assert.equal(voice.type,'audio');
   assert.deepEqual(negative.sourceColor,{color_primaries:'bt2020',color_transfer:'bt709',color_space:'bt2020nc',color_range:'tv',pix_fmt:'yuv420p'});
   const media=path.join(c.store,'media'),aid=asset.id,pid='synthetic-h264-av-range';
   const proxyPath=path.join(media,aid+'.proxy.mp4');proxy(proxyPath);
   assert.ok(tone(pcm(proxyPath),PROXY_HZ)>.02);
   const saved=(await post('save',{version:1,id:pid,name:'Synthetic H264 AV range',width:W,height:H,fps:FPS,
      assets:[asset,voice],tracks:[{id:'v1',name:'Picture',type:'visual'},{id:'a1',name:'PCM',type:'audio'}],
      clips:[{id:'picture',kind:'video',trackId:'v1',assetId:asset.id,start:0,duration:.8,sourceIn:.1},
             {id:'audio',kind:'audio',trackId:'a1',assetId:voice.id,start:0,duration:.8,sourceIn:0}],
      exportRange:{in:.1,out:.7}})).project;
   assert.deepEqual(saved.clips.map(x=>[x.kind,x.start,x.duration,x.sourceIn]),[['video',0,.8,.1],['audio',0,.8,0]]);
   const savedPath=path.join(c.store,'projects',pid+'.cutstudio.json');
   const registered=[path.join(media,aid+'.mp4'),path.join(media,voice.id+'.wav'),
                     path.join(media,negative.id+'.mp4'),proxyPath,savedPath];
   assert.equal(hash(registered[0]),hash(origin));assert.equal(hash(registered[1]),hash(mix));
   const startHashes=registered.map(hash);
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),pid);
   await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=picture]');
   const card='.asset-card[data-asset-id="'+aid+'"]';
   async function show(src,color){
     await p.$eval(card+' .asset-info',node=>node.click());
     await p.waitForFunction(({src,color})=>{
       const v=document.querySelector('#source-screen video');
       if(!v||v.readyState<2||new URL(v.currentSrc).pathname!==src)return false;
       const canvas=document.createElement('canvas');canvas.width=canvas.height=1;
       const g=canvas.getContext('2d');g.drawImage(v,0,0,1,1);
       const rgb=g.getImageData(0,0,1,1).data;
       return rgb[color]>205&&rgb[1-color]<35;
     },{timeout:12000},{src,color});
     await p.click('#source-close');
   }
   await show('/media/'+aid,0);
   await p.click('#proxy-mode');await show('/proxy/'+aid,1);
   assert.equal(await p.$eval('#proxy-mode',e=>e.checked),true);
   // Actual browser selection of explicit hardware route and explicit *same*
   // raster and FPS, custom video/audio bitrates, no loudness conversion.
   await p.click('#export-format-open');await p.click('input[name=format][value=mp4]');
   await p.select('#export-encode-acceleration','h264Hardware');
   await p.select('#export-format-form [name=outputFps]','30');
   await p.select('#export-format-form [name=outputSize]','1280x720');
   await p.select('#export-format-form [name=audioBitrateKbps]','128');
   await p.$eval('#export-format-form [name=videoBitrateKbps]',e=>{e.value='4000';e.dispatchEvent(new Event('change',{bubbles:true}));});
   await p.waitForFunction(()=>document.querySelector('#export-encode-route').textContent.includes('H.264 VideoToolbox 전용')
     &&!document.querySelector('#export-format-form button[type=submit]').disabled);
   await p.click('#export-format-form button[type=submit]');
   await p.click('#sequence-marks');await p.waitForSelector('#marks-dialog[open]');
   const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/render-range'&&r.request().method()==='POST');
   await p.click('#range-export');const nativeResponse=await response;
   assert.equal(nativeResponse.status(),202);const nativeBody=await nativeResponse.json();
   const originalRequest=JSON.parse(nativeResponse.request().postData());
   assert.deepEqual([originalRequest.exportFormat,originalRequest.encodeAcceleration,originalRequest.outputFps,
                     originalRequest.outputSize,originalRequest.videoBitrateKbps,originalRequest.audioBitrateKbps,
                     originalRequest.loudnessTarget],[ 'mp4','h264Hardware',30,'1280x720',4000,128,null]);
   assert.equal(nativeBody.encodingRoute.encoder,'h264_videotoolbox');
   assert.equal(nativeBody.encodingRoute.path,'videotoolbox-nosw');
   async function finish(id,codec,route){
     for(let i=0;i<150;i++){
       const result=await fetch(c.info+'api/render/'+id).then(r=>r.json());
       if(!['queued','rendering'].includes(result.state)){
         assert.equal(result.state,'complete',JSON.stringify(result));
         assert.equal(result.encoderCodec,codec);assert.equal(result.encoderPath,route);
         return path.join(c.store,'exports',result.filename);
       }
       await sleep(200);
     }
     throw Error('bounded AV export timed out');
   }
   const hw=proof(await finish(nativeBody.id,'h264_videotoolbox','videotoolbox-nosw'));
   await p.waitForFunction(()=>!document.querySelector('#export-link').hidden);
   // Only one comparison output, same approved source/timing/audio settings.
   const software=await post('render-range',{...originalRequest,encodeAcceleration:'off'});
   assert.equal(software.encodingRoute.encoder,'libx264');
   const sw=proof(await finish(software.id,'libx264','software'));
   assert.deepEqual(hw.audio,sw.audio);
   assert.ok(hw.picture.every((value,i)=>Math.abs(value-sw.picture[i])<=8),'hardware color tolerance exceeded');
   const beforeFiles=fs.readdirSync(path.join(c.store,'exports')).sort();
   assert.equal(beforeFiles.length,2);
   // Current native validation uses the registered metadata, not the supplied
   // asset flags. Do not alter any input file or saved project.
   const badTitle={...saved,tracks:[...saved.tracks,{id:'vt',name:'Muted title',type:'visual',muted:true}],
     clips:[...saved.clips,{id:'title',kind:'text',trackId:'vt',text:'QA title only',start:0,duration:.1}]};
   const badRate={...saved,clips:saved.clips.map(x=>x.id==='picture'?{...x,ratePercent:50}:x)};
   const badGamut={...saved,assets:[{...negative,sourceColor:{pix_fmt:'yuv420p',color_primaries:'bt709'}},voice],
     clips:[{id:'wide',kind:'video',trackId:'v1',assetId:negative.id,start:0,duration:.1,sourceIn:0}],
     exportRange:{in:0,out:.1}};
   const rejects=[
     ['render',badTitle,/H\.264 하드웨어는 일반 SDR/],
     ['render',badRate,/H\.264 하드웨어는 일반 SDR/],
     ['render',badGamut,/H\.264 하드웨어는 일반 SDR/],
     ['render',{...saved,stillWorkingColor:'srgb-linear-16'},/H\.264 하드웨어는 일반 SDR/],
     ['render',{...saved,outputFps:25},/H\.264 하드웨어는 일반 SDR/],
     ['render',{...saved,outputSize:'1920x1080'},/H\.264 하드웨어는 일반 SDR/],
     ['render',{...saved,exportFormat:'wavPcm24'},/H\.264 하드웨어는 일반 MP4/],
     ['render',{...saved,exportFormat:'hdr10SourceCopy'},/H\.264 하드웨어는 일반 MP4/]
   ];
   for(const [index,[route,data,error]] of rejects.entries()){
     const r=await fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
        body:JSON.stringify({exportFormat:'mp4',...data,encodeAcceleration:'h264Hardware'})});
     const body=await r.json();
     assert.equal(r.status,400,JSON.stringify(body));assert.ok(!body.id);assert.match(body.error,error,'unexpected preflight refusal at case '+index);
   }
   assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')).sort(),beforeFiles);
   assert.deepEqual(registered.map(hash),startHashes);
   const diag=await fetch(c.info+'api/hardware-diagnostics').then(r=>r.json());
   assert.equal(diag.profiles.mp4Hardware.completed,true);assert.equal(diag.profiles.mp4.completed,true);
   assert.deepEqual([diag.profiles.mp4Hardware.lastState,diag.profiles.mp4.lastState],['complete','complete']);
   assert.deepEqual(c.errors,[]);
   console.log(JSON.stringify({verifiedSynthetic720pRange:true,hardwareFrames:hw.frames,softwareFrames:sw.frames,
      declaredAudioFrames:hw.declaredAudioFrames,decodedStereoPCMEqual:true,
      originalTransitionFrames:[6,12],nativeMixedTonesPresent:true,proxyPreviewObserved:true,
      proxyToneAbsent:true,maximumRGBDelta:Math.max(...hw.picture.map((v,i)=>Math.abs(v-sw.picture[i]))),
      rejectedBeforeEnqueue:rejects.length,sourcesAndSavedProjectUnchanged:true}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
