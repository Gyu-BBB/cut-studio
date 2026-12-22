'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const run=args=>execFileSync(ff,['-v','error','-nostdin','-xerror',...args],{timeout:20000});
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const files=['stereo-picture.mp4','other-wav-track.wav'].map(n=>path.join(c.store,n));
  run(['-f','lavfi','-i','color=red:s=160x90:r=25:d=1.2','-f','lavfi','-i',
   'aevalsrc=0.18*sin(2*PI*500*t)|0.12*sin(2*PI*750*t):s=48000:d=1.2','-c:v','libx264',
   '-pix_fmt','yuv420p','-threads','1','-c:a','aac','-shortest',files[0]]);
  run(['-f','lavfi','-i','aevalsrc=0.12*sin(2*PI*875*t)|0.13*sin(2*PI*625*t):s=48000:d=1.2',
   '-c:a','pcm_s16le',files[1]]);
  const sources=files.map(f=>fs.readFileSync(f));
  const raw=async(route,body,name)=>fetch(c.info+'api/'+route,{method:'POST',
   headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
   body:name?body:JSON.stringify(body)});
  const assets=[];
  for(let i=0;i<files.length;i++){
   const r=await raw('assets',sources[i],path.basename(files[i]));
   assert.equal(r.status,201,await r.clone().text());assets.push((await r.json()).asset);
  }
  const id='qa-wav-program',project={id,name:id,version:1,width:1280,height:720,fps:25,assets,
   tracks:[{id:'v',name:'Embedded tone',type:'visual',audioGainDb:-6},{id:'a',name:'WAV tone',type:'audio'}],
   exportRange:{in:5/25,out:15/25},
   clips:[{id:'c',kind:'video',trackId:'v',assetId:assets[0].id,start:2/25,sourceIn:3/25,duration:20/25,audioFadeIn:2/25},
          {id:'a',kind:'audio',trackId:'a',assetId:assets[1].id,start:8/25,sourceIn:2/25,duration:12/25,volume:.85}]};
  const saved=await raw('save',project);
  assert.ok(saved.ok,await saved.clone().text());
  const store=path.join(c.store,'projects',id+'.cutstudio.json'),before=fs.readFileSync(store);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  const results=path.join(c.store,'exports'),downloads=path.join(c.store,'wav-download');fs.mkdirSync(downloads);
  const session=await p.createCDPSession();await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  function projectPcm(file){
   return run(['-i',file,'-vn','-map','0:a','-c:a','pcm_s24le','-f','s24le','-']);
  }
  async function rendered(click,ext){
   const prior=await p.$eval('#export-link',x=>x.download);
   await click();
   await p.waitForFunction(old=>{const x=document.querySelector('#export-link');return !x.hidden&&x.download!==old;},{timeout:28000},prior);
   const name=await p.$eval('#export-link',x=>x.download);
   assert.ok(name.endsWith(ext),name);return path.join(results,name);
  }
  await p.click('#export-format-open');await p.click('input[name=format][value=prores422]');
  await p.click('#export-format-form button[type=submit]');
  const mov=await rendered(()=>p.click('#project-export'),'.mov');
  const full=await rendered(async()=>{await p.click('#export-format-open');await p.click('#export-wav');},'.wav');
  const info=JSON.parse(execFileSync(probe,['-v','error','-show_streams','-of','json',full],{encoding:'utf8'}));
  assert.deepEqual(info.streams.map(s=>[s.codec_type,s.codec_name,s.sample_rate,s.channels,s.bits_per_sample,s.duration_ts]),
    [['audio','pcm_s24le','48000',2,24,42240]]);
  const pcm=projectPcm(full),base=projectPcm(mov);
  assert.equal(pcm.length,42240*6);
  assert.deepEqual(pcm,base);
  assert.deepEqual(pcm.subarray(0,3840*6),Buffer.alloc(3840*6));
  assert.ok(pcm.subarray(19200*6,30000*6).some(Boolean),'must contain an audible mix');
  const amplitude=(hz,channel)=>{
   let re=0,im=0;
   for(let i=19200;i<28800;i++){
    const v=pcm.readIntLE(i*6+3*channel,3)/(1<<23), t=i*2*Math.PI*hz/48000;
    re+=v*Math.cos(t);im+=v*Math.sin(t);
   }
   return Math.hypot(re,im)/4800;
  };
  const db=10**(-6/20)/.97;
  for(const [hz,channel,expected] of [[500,0,.18*db],[750,1,.12*db],[875,0,.12*.85/.97],[625,1,.13*.85/.97]]){
   const a=amplitude(hz,channel);assert.ok(Math.abs(a-expected)<.006,JSON.stringify({hz,channel,a,expected}));
  }
  const range=await rendered(async()=>{await p.click('#sequence-marks');await p.click('#range-export-wav');},'.wav');
  const piece=projectPcm(range);
  assert.equal(piece.length,19200*6);assert.deepEqual(piece,pcm.subarray(9600*6,28800*6));
  const served=await fetch(c.info+(await p.$eval('#export-link',x=>x.getAttribute('href'))).slice(1));
  assert.match(served.headers.get('Content-Type'),/audio\/wav/);
  assert.match(served.headers.get('Content-Disposition'),/^attachment/);
  assert.deepEqual(Buffer.from(await served.arrayBuffer()),fs.readFileSync(range));
  await p.click('#export-link');
  const dest=path.join(downloads,path.basename(range));
  for(let i=0;i<100&&!fs.existsSync(dest);i++)await new Promise(r=>setTimeout(r,25));
  assert.deepEqual(fs.readFileSync(dest),fs.readFileSync(range));
  assert.equal(await p.evaluate(()=>localStorage.getItem('cut-studio-export-format')),'prores422');
  const unchanged=fs.readdirSync(results).sort();
  for(const extra of [{outputSize:'1920x1080'},{outputFps:50},{loudnessTarget:-16},{audioBitrateKbps:128}]){
   const denied=await raw('render',{...project,exportFormat:'wavPcm24',...extra});
   assert.equal(denied.status,400);
  }
  const denied=await raw('render-range',{...project,exportRange:{in:5/25,out:5/25},exportFormat:'wavPcm24'});
  assert.equal(denied.status,400);
  assert.deepEqual(fs.readdirSync(results).sort(),unchanged);
  assert.deepEqual(fs.readFileSync(store),before);
  assert.deepEqual(files.map(f=>fs.readFileSync(f)),sources);
  assert.deepEqual(c.errors,[]);
  console.log('Actual Mac Chrome WAV: full 42,240 stereo PCM24 samples match ProRes; range 19,200 exact samples, WAV download and unsupported options checked.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
