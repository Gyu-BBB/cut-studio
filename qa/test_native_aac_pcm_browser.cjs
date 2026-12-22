'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'), fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const run=(...args)=>execFileSync(ff,['-v','error','-nostdin','-xerror',...args],{timeout:20000,maxBuffer:4*1024*1024});
const fps=30, step=48000/fps, channels=2;
const baseline=process.env.CUT_AAC_BASELINE==='1';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const post=async(route,body,name)=>{
   const r=await fetch(c.info+'api/'+route,{method:'POST',
    headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const assets=[],samples=[],sourceFiles=[],sourceBytes=[];
  for(const [i,video] of [false,true].entries()){
   const name=video?'video.mov':'audio.m4a',file=path.join(c.store,name);
   // No repeated waveform: a seek or one sample misalignment is observable.
   run('-f','lavfi','-i','aevalsrc=0.1*sin(2*PI*(239*t+19*t*t))|0.15*cos(2*PI*(399*t+71*t*t)):s=48000:d=3',
    ...(video?['-f','lavfi','-i','color=red:s=160x90:r=120:d=3','-map','1:v','-map','0:a',
     '-vf', "drawbox=color=lime:t=fill:enable='gte(n,240)',select='if(lt(n,156),not(mod(n,if(lt(mod(n,120),64),5,13))),eq(n,156)+eq(n,240)+gte(n,250)*not(mod(n,4)))'",
     '-fps_mode','passthrough','-c:v','libx264','-g','1000','-threads','1','-pix_fmt','yuv420p',
     '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-color_range','tv']:[]),
    '-c:a','aac','-b:a','256k','-avoid_negative_ts','disabled',file);
   const input=fs.readFileSync(file);
   sourceFiles.push(file);sourceBytes.push(input);
   samples.push(run('-i',file,'-map','0:a:0','-c:a','pcm_f32le','-f','f32le','-'));
   const {asset}=await post('assets',input,name);
   assert.equal(asset.nativeAacSamples,baseline?undefined:144000,JSON.stringify(asset));
   assets.push(asset);
  }
  // 30fps positions intentionally do not all fall on millisecond boundaries.
  const id='qa-mov-native-audio',ranges=[[1,31,9],[11,52,12]];
  const project={id,name:id,version:1,width:1280,height:720,fps,assets,exportRange:{in:4/fps,out:19/fps},
   tracks:[{id:'a',name:'AAC audio',type:'audio'},{id:'v',name:'VFR AVC + AAC',type:'visual'}],
   clips:ranges.map(([start,sourceIn,duration],i)=>({id:'clip'+i,kind:i?'video':'audio',trackId:i?'v':'a',assetId:assets[i].id,
    start:start/fps,sourceIn:sourceIn/fps,duration:duration/fps}))};
  await post('save',project);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  async function actual(click,ext){
   const prior=await p.$eval('#export-link',e=>e.download);
   await click();
   await p.waitForFunction(old=>{const a=document.querySelector('#export-link');return !a.hidden&&a.download!==old;},{timeout:28000},prior);
   const file=await p.$eval('#export-link',a=>a.download);
   assert.ok(file.endsWith(ext),file);
   return path.join(c.store,'exports',file);
  }
  const full=await actual(async()=>{await p.click('#export-format-open');await p.click('#export-wav');},'.wav');
  const pcm=run('-i',full,'-c:a','pcm_s24le','-f','s24le','-');
  assert.equal(pcm.length,23*step*channels*3);
  const sample=(i,ch,frame)=>samples[i].readFloatLE((frame*channels+ch)*4);
  let worst=0;
  for(let f=0;f<23*step;f++){
   for(let ch=0;ch<channels;ch++){
    let expected=0;
    for(const [i,[start,source,count]] of ranges.entries()){
      if(f>=start*step&&f<(start+count)*step)expected+=sample(i,ch,f+(source-start)*step);
    }
    // The existing program limiter includes a fixed /0.97 auto-level.
    const actual=pcm.readIntLE((f*channels+ch)*3,3);
    worst=Math.max(worst,Math.abs(actual-Math.round(expected*(1<<23)/.97)));
   }
  }
  if(baseline){
   assert.ok(worst>500,JSON.stringify({worst}));
   console.log(JSON.stringify({baseline,worstPcm24Lsb:worst}));
   return;
  }
  assert.ok(worst<=2,JSON.stringify({worst}));
  const videoExport=await actual(()=>p.click('#project-export'),'.mp4');
  const rgb=run('-i',videoExport,'-an','-vf','crop=2:2,format=rgb24','-f','rawvideo','-');
  assert.ok(rgb[11*12]>180&&rgb[11*12+1]<80,'A/V edit starts on the prior held red source frame');
  const aac=run('-i',videoExport,'-map','0:a:0','-c:a','pcm_f32le','-f','f32le','-');
  let best=[Infinity,0];
  for(let off=-48;off<=48;off++){
   let sq=0;
   for(let f=12*step;f<21*step;f++){
    const ref=sample(1,0,f+(52-11)*step)/.97;
    sq+=(aac.readFloatLE((f+off)*8)-ref)**2;
   }
   if(sq<best[0])best=[sq,off];
  }
  assert.ok(best[0]/(9*step)<0.00002&&Math.abs(best[1])<=1,JSON.stringify({best}));

  const range=await actual(async()=>{await p.click('#sequence-marks');await p.click('#range-export-wav');},'.wav');
  assert.deepEqual(run('-i',range,'-f','s24le','-c:a','pcm_s24le','-'),pcm.subarray(4*step*6,19*step*6));
  const stemPath=await actual(async()=>{await p.click('#export-format-open');await p.click('#export-stems');},'.zip');
  const stemRange=await actual(async()=>{await p.click('#sequence-marks');await p.click('#range-export-stems');},'.zip');
  for(const [file,lo,hi] of [[stemPath,0,23],[stemRange,4,19]]){
  const unpack=path.join(c.store,'stems-'+lo);fs.mkdirSync(unpack);
  execFileSync('/usr/bin/unzip',['-q',file,'-d',unpack]);
  const stemFiles=fs.readdirSync(unpack).filter(f=>f.endsWith('.wav')).sort();
  assert.equal(stemFiles.length,2);
  for(const [i,[start,source,count]] of ranges.entries()){
   const pcm=run('-i',path.join(unpack,stemFiles[i]),'-c:a','pcm_f32le','-f','f32le','-');
   const oracle=Buffer.alloc(23*step*8);
   samples[i].copy(oracle,start*step*8,source*step*8,(source+count)*step*8);
   assert.deepEqual(pcm,oracle.subarray(lo*step*8,hi*step*8),stemFiles[i]);
  }
  }
  assert.deepEqual(sourceFiles.map(f=>fs.readFileSync(f)),sourceBytes);
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({projectSamples:23*step,rangeSamples:15*step,stems:2,worstPcm24Lsb:worst,MP4AudioLagSamples:best[1]}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
