'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const file=path.join(c.store,'known-stereo-program.wav');
  execFileSync(ff,['-v','error','-nostdin','-f','lavfi','-i',
   'aevalsrc=0.177*sin(2*PI*1000*t)|0.177*sin(2*PI*1000*t):s=48000:d=8',
   '-c:a','pcm_s24le','-threads','1',file]);
  const bytes=fs.readFileSync(file),post=(route,data,name)=>fetch(c.info+'api/'+route,{method:'POST',
   headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
   body:name?data:JSON.stringify(data)});
  const imported=await post('assets',bytes,path.basename(file));assert.equal(imported.status,201,await imported.clone().text());
  const {asset}=await imported.json(),id='loudness-reference';
  const project={version:1,id,name:id,fps:25,width:1280,height:720,assets:[asset],exportRange:{in:4,out:8},
   tracks:[{id:'a',type:'audio'}],clips:[
    {id:'quiet',trackId:'a',kind:'audio',assetId:asset.id,start:0,sourceIn:0,duration:4,volume:.5},
    {id:'loud',trackId:'a',kind:'audio',assetId:asset.id,start:4,sourceIn:4,duration:4,volume:1}]};
  const saved=await post('save',project);assert.equal(saved.status,200,await saved.clone().text());
  const savedFile=path.join(c.store,'projects',id+'.cutstudio.json'),savedBytes=fs.readFileSync(savedFile),exports=path.join(c.store,'exports');
  const prior=fs.readdirSync(exports);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  async function result(token){
   for(let i=0;i<100;i++){
    const r=await (await fetch(c.info+'api/render/'+token)).json();
    if(r.state==='complete')return r;
    assert.notEqual(r.state,'failed',JSON.stringify(r));await sleep(70);
   }
   throw Error('Waiting for native audio work timed out.');
  }
  async function ui(range,select){
   const route=c.info+'api/'+(range?'render-range':'render');
   const response=p.waitForResponse(r=>r.url()===route&&r.status()===202&&r.request().method()==='POST');
   await p.click(range?'#sequence-marks':'#export-format-open');
   await p.click(select);
   const last=await (await response).json();
   const job=await result(last.id);
   await p.waitForFunction(()=>!document.querySelector('#export-format-open').disabled);
   return job;
  }
  const full=await ui(false,'#measure-program-loudness');
  const range=await ui(true,'#range-measure-loudness');
  for(const [job,a,b,caption] of [[full,0,384000,'전체 음량'],[range,192000,384000,'구간 음량']]){
   assert.deepEqual([job.programLoudness.scope,job.programLoudness.sampleRate,job.programLoudness.channels,
    job.programLoudness.startSample,job.programLoudness.endExclusiveSample,job.programLoudness.status],
    ['postMasterPcm24',48000,2,a,b,'measured']);
   assert.equal(job.url,undefined);assert.equal(job.filename,undefined);
   if(job===range)assert.match(await p.$eval('#export-status',n=>n.textContent),new RegExp(caption+'.*LUFS.*dBTP.*LU'));
  }
  assert.equal(await p.$eval('#export-link',n=>n.hidden),true);
  assert.deepEqual(fs.readdirSync(exports),prior);
  const normalFull=await ui(false,'#export-wav'),normalRange=await ui(true,'#range-export-wav');
  function reference(job){
   // Obtain stderr, which contains the independent EBU filter's summary.
   const out=require('node:child_process').spawnSync(ff,['-hide_banner','-nostdin','-nostats','-i',
     path.join(exports,job.filename),'-af','ebur128=peak=true:framelog=verbose','-f','null','-'],
     {encoding:'utf8',timeout:15000});
   assert.equal(out.status,0,out.stderr);
   const info=out.stderr.split('Summary:').at(-1);
   const value=re=>Number(info.match(re)?.[1]);
   return [value(/I:\s+(-?[\d.]+) LUFS/),value(/Peak:\s+(-?[\d.]+) dBFS/),value(/LRA:\s+([\d.]+) LU/)];
  }
  for(const [job,normal] of [[full,normalFull],[range,normalRange]]){
   const metric=job.programLoudness,actual=reference(normal);
   assert.ok(Math.abs(metric.integratedLufs-actual[0])<=.2,JSON.stringify([metric,actual]));
   assert.ok(Math.abs(metric.truePeakDbtp-actual[1])<=.2,JSON.stringify([metric,actual]));
   assert.ok(Math.abs(metric.loudnessRangeLu-actual[2])<=.2,JSON.stringify([metric,actual]));
  }
  const truePeak=20*Math.log10(.177/.97);
  assert.ok(Math.abs(range.programLoudness.truePeakDbtp-truePeak)<.06);
  // Two level-equivalent four-second segments, -6.0206 dB and 0 dB.
  // All complete 400 ms blocks on the 100 ms grid pass relative/absolute gates.
  // Their powers average 0.625 of steady loud sine (symmetric transition).
  assert.ok(Math.abs(range.programLoudness.integratedLufs-truePeak)<.20);
  assert.ok(Math.abs(full.programLoudness.integratedLufs-(truePeak+10*Math.log10(.625)))<.20);
  assert.ok(Math.abs(full.programLoudness.loudnessRangeLu-20*Math.log10(2))<.20);
  assert.ok(full.programLoudness.integratedLufs<range.programLoudness.integratedLufs-1);
  const before=fs.readdirSync(exports);
  async function measure(data,range=false){
   const r=await post(range?'render-range':'render',{...data,exportFormat:'wavPcm24',measureProgramLoudness:true});
   assert.equal(r.status,202,await r.clone().text());return (await result((await r.json()).id)).programLoudness;
  }
  const silence=structuredClone(project);silence.tracks[0].muted=true;
  const blank=await measure(silence);
  assert.deepEqual([blank.status,blank.integratedLufs,blank.truePeakDbtp,blank.loudnessRangeLu],['silence',null,null,null]);
  const short=await measure({...project,exportRange:{in:4,out:4.2}},true);
  assert.equal(short.status,'short');assert.equal(short.integratedLufs,null);assert.equal(short.loudnessRangeLu,null);
  assert.ok(Number.isFinite(short.truePeakDbtp));
  const long=structuredClone(project);long.clips[1].start=121;
  for(const data of [{...long,exportFormat:'wavPcm24',measureProgramLoudness:true},
   {...project,exportFormat:'wavPcm24',measureProgramLoudness:'true'},
   {...project,exportFormat:'mp4',measureProgramLoudness:true},
   {...project,exportFormat:'wavPcm24',measureProgramLoudness:true,loudnessTarget:-23}]){
   const r=await post('render',data);assert.equal(r.status,400,await r.clone().text());
  }
  assert.deepEqual(fs.readdirSync(exports),before);assert.deepEqual(fs.readFileSync(savedFile),savedBytes);
  assert.deepEqual(fs.readFileSync(file),bytes);assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome program loudness full/range matches external EBU analyzer of native WAV; independent analytical 1 kHz integrated level, range, true peak, silence/short omission, no measurement output files.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
