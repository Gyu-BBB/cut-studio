'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync,spawnSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',delay=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const files=['loud','other'].map(x=>path.join(c.store,x+'.wav'));
  for(const [i,file] of files.entries()){
   const amp=i ? .1 : .7,frequency=i?631:1000;
   execFileSync(ff,['-v','error','-nostdin','-f','lavfi','-i',
    `aevalsrc=${amp}*sin(2*PI*${frequency}*t)|${amp}*sin(2*PI*${frequency}*t):s=48000:d=8`,
    '-c:a','pcm_s24le','-threads','1',file]);
  }
  const originals=files.map(f=>fs.readFileSync(f)),post=(route,body,name)=>fetch(c.info+'api/'+route,{method:'POST',
   headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
   body:name?body:JSON.stringify(body)});
  const src=[];
  for(const [i,file] of files.entries()){
   const r=await post('assets',originals[i],path.basename(file));assert.equal(r.status,201,await r.clone().text());
   src.push((await r.json()).asset);
  }
  const id='track-loudness-check',clip=(id,trackId,index)=>({id,trackId,kind:'audio',assetId:src[index].id,
                                                           start:0,sourceIn:0,duration:8});
  const project={version:1,id,name:id,fps:25,width:1280,height:720,assets:src,exportRange:{in:4,out:8},
   tracks:[{id:'one',type:'audio',name:'Signal A'},{id:'two',type:'audio',name:'Signal B',audioGainDb:-6},
           {id:'blank',type:'audio',name:'Blank'}],
   clips:[clip('loud1','one',0),clip('loud2','one',0),clip('quiet1','two',1)]};
  const saved=await post('save',project);assert.equal(saved.status,200,await saved.clone().text());
  const savedFile=path.join(c.store,'projects',id+'.cutstudio.json'),savedBytes=fs.readFileSync(savedFile),exports=path.join(c.store,'exports');
  const prior=fs.readdirSync(exports);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===3);
  async function settle(token){
   for(let i=0;i<160;i++){
    const x=await (await fetch(c.info+'api/render/'+token)).json();
    if(x.state==='complete')return x;
    assert.notEqual(x.state,'failed',JSON.stringify(x));await delay(70);
   }throw Error('Track analysis timed out.');
  }
  async function clicked(route,invoke){
   const pending=p.waitForResponse(r=>r.url()===c.info+'api/'+route&&r.status()===202&&r.request().method()==='POST');
   await invoke();
   const job=await settle((await (await pending).json()).id);
   await p.waitForFunction(()=>!document.querySelector('#export-format-open').disabled);
   return job;
  }
  async function browserMeasure(track,range=false){
   return clicked(range?'render-range':'render',async()=>{
    await p.click('#manage-tracks');
    assert.equal(await p.$$eval('#measure-track-source option',xs=>xs.some(n=>n.value==='blank')),false);
    await p.select('#measure-track-source',track);
    await p.click(range?'#measure-track-range':'#measure-track-full');
   });
  }
  const full=await browserMeasure('one'),range=await browserMeasure('two',true);
  for(const [job,id,start,end] of [[full,'one',0,384000],[range,'two',192000,384000]]){
   const m=job.programLoudness;
   assert.deepEqual([m.scope,m.trackId,m.routing,m.status,m.startSample,m.endExclusiveSample],
    ['preMasterFloat32',id,'preserved','measured',start,end]);
   assert.equal(job.url,undefined);assert.equal(job.filename,undefined);
  }
  assert.match(await p.$eval('#export-status',n=>n.textContent),/Signal B.*마스터 전.*LUFS.*dBTP.*LRA/);
  assert.equal(await p.$eval('#export-link',n=>n.hidden),true);
  assert.deepEqual(fs.readdirSync(exports),prior);
  const fullZip=await clicked('render',async()=>{await p.click('#export-format-open');await p.click('#export-stems');});
  const rangeZip=await clicked('render-range',async()=>{await p.click('#sequence-marks');await p.click('#range-export-stems');});
  function separatelyAnalyze(zip,entry){
   const file=execFileSync('/usr/bin/unzip',['-p',path.join(exports,zip.filename),entry],{maxBuffer:4*1024*1024});
   const out=spawnSync(ff,['-hide_banner','-nostdin','-nostats','-f','wav','-i','pipe:0','-af',
     'ebur128=peak=true:framelog=verbose','-f','null','-'],{input:file,encoding:'utf8',timeout:12000});
   assert.equal(out.status,0,out.stderr);
   const stats=out.stderr.split('Summary:').at(-1);
   const value=re=>Number(stats.match(re)?.[1]);
   return [value(/I:\s+(-?[\d.]+) LUFS/),value(/Peak:\s+(-?[\d.]+) dBFS/),value(/LRA:\s+([\d.]+) LU/)];
  }
  for(const [m,z,entry] of [[full.programLoudness,fullZip,'track-01.wav'],[range.programLoudness,rangeZip,'track-02.wav']]){
   assert.deepEqual([m.integratedLufs,m.truePeakDbtp,m.loudnessRangeLu],separatelyAnalyze(z,entry));
  }
  assert.ok(full.programLoudness.truePeakDbtp>2.8);
  assert.ok(Math.abs(full.programLoudness.truePeakDbtp-20*Math.log10(1.4))<.06);
  assert.ok(Math.abs(range.programLoudness.truePeakDbtp-(-26))<.06);
  const before=fs.readdirSync(exports),muted=structuredClone(project),solo=structuredClone(project);
  muted.tracks[0].muted=true;solo.tracks[1].audioSolo=true;
  const req=x=>({...x,exportFormat:'wavTrackStems',measureTrackLoudness:'one'});
  for(const [draft,routing] of [[muted,'muted'],[solo,'excludedBySolo']]){
   const res=await post('render',req(draft));assert.equal(res.status,202,await res.clone().text());
   const {programLoudness:m}=await settle((await res.json()).id);
   assert.deepEqual([m.routing,m.status,m.integratedLufs,m.truePeakDbtp,m.loudnessRangeLu],[routing,'silence',null,null,null]);
  }
  for(const patch of [{measureTrackLoudness:'blank'},{measureTrackLoudness:'missing'},{measureTrackLoudness:['one','two']},
   {exportFormat:'wavPcm24'},{stemsMasterReference:true},{measureProgramLoudness:true},{loudnessTarget:-23}]){
   const r=await post('render',{...req(project),...patch});assert.equal(r.status,400,await r.clone().text());
  }
  assert.deepEqual(fs.readdirSync(exports),before);assert.deepEqual(fs.readFileSync(savedFile),savedBytes);
  assert.deepEqual(files.map(f=>fs.readFileSync(f)),originals);assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome selected pre-master track full/range loudness equals separate actual Float32 stem analysis, retaining +2.9 dBTP and honoring gain, mute and solo.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
