'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync,spawn}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.equal(process.env.CUT_STUDIO_EXPERIMENTAL_CHUNK_EXPORT,'1');
 const c=await launch(),p=c.page,n=3;
 try{
  const dir=path.join(c.store,'projects');fs.chmodSync(dir,0o700);
  const files=[];
  for(let i=0;i<n;i++){
   const file=path.join(c.store,'small'+i+'.mp4');files.push(file);
   execFileSync(ff,['-v','error','-nostdin','-f','lavfi','-i','testsrc2=s=320x180:r=30',
     '-f','lavfi','-i','sine=frequency='+String(250+i*100)+':sample_rate=48000','-t','1',
     '-vf','hue=h='+String(i*60),'-c:v','libx264','-preset','ultrafast','-threads','1','-pix_fmt','yuv420p',
     '-c:a','aac','-movflags','+faststart',file],{timeout:10000});
  }
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');await (await p.$('#media-input')).uploadFile(...files);
  await p.waitForFunction(n=>document.querySelectorAll('.asset-card').length===n,{timeout:20000},n);
  for(let i=0;i<n;i++){
   await p.$eval('.tl-ruler .tl-line',(line,t)=>{const z=Number.parseFloat(line.style.getPropertyValue('--second'));const x=line.getBoundingClientRect().left+t*z;
    line.dispatchEvent(new PointerEvent('pointerdown',{button:0,clientX:x,bubbles:true}));document.dispatchEvent(new PointerEvent('pointerup',{button:0,clientX:x,bubbles:true}));},i);
   const id=await p.$$eval('.asset-card',(cards,name)=>cards.find(e=>e.querySelector('.asset-name')?.textContent===name)?.dataset.assetId,path.basename(files[i]));
   await p.$eval('.asset-card[data-asset-id="'+id+'"] .asset-add',e=>e.click());
  }
  const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await saved;
  const doc=await p.evaluate(async()=> (await fetch('/api/project/'+localStorage.getItem('cutStudioLast')).then(r=>r.json())).project);
  assert.deepEqual(doc.clips.map(x=>[x.start,x.duration,x.sourceIn]),Array.from({length:n},(_,i)=>[i,1,0]));
  const source=path.join(dir,doc.id+'.cutstudio.json'),before=fs.readFileSync(source);

  const headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
  async function request(action,data){
   return fetch(c.info+'api/chunk-export/'+action,{method:'POST',headers,body:JSON.stringify(data)});
  }
  async function step(action,data){
   const r=await request(action,data);assert.ok(r.ok,await r.clone().text());return r.json();
  }
  async function fail(action,data){
   const r=await request(action,data);assert.equal(r.status,400);assert.deepEqual(await r.json(),{error:'CHUNK_EXPORT_REFUSED'});
  }
  const cap=await fetch(c.info+'api/chunk-export-capability').then(r=>r.json());assert.equal(cap.enabled,true);
  const proof=await step('preflight',{id:doc.id});assert.equal(proof.eligible,true);assert.equal(proof.pixelIdentical,false);
  const start={id:doc.id,revision:proof.revision,binding:proof.binding,approve:true};
  await fail('create',{...start,revision:'0'.repeat(64)});
  const job=await step('create',start);assert.equal(job.completedSegments,0);
  const auth={jobId:job.jobId,binding:job.binding,approve:true};
  const selector={jobId:job.jobId,binding:job.binding};
  const jobDir=path.join(c.store,'chunk-export-jobs-v1',job.jobId);
  assert.equal(fs.statSync(jobDir).mode&0o777,0o700);
  await fail('download',auth);await fail('finalize',auth);
  const first=await step('step',auth);assert.equal(first.completedSegments,1);
  const savedPart=path.join(jobDir,'part0.mp4'),partBytes=fs.readFileSync(savedPart),stamp=fs.statSync(savedPart).mtimeMs;
  await p.reload({waitUntil:'networkidle0'});
  // Independently start the same native server against this temporary store,
  // only the status action while the first server is idle.
  const child=spawn(process.env.PYTHON||'python3',[path.join(__dirname,'..','server.py'),'--port','0'],{
    env:{...process.env,CUT_STUDIO_DATA:c.store,PYTHONDONTWRITEBYTECODE:'1'}});
  try{
   const address=await new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error('reopen server timeout')),10000);
    child.stdout.on('data',bytes=>{const match=bytes.toString().match(/http:\/\/127\.0\.0\.1:\d+\//);if(match){clearTimeout(timer);resolve(match[0]);}});
    child.once('error',reject);
   });
   const r=await fetch(address+'api/chunk-export/status',{method:'POST',headers,body:JSON.stringify(selector)});
   assert.ok(r.ok,await r.clone().text());assert.deepEqual(await r.json(),first);
  }finally{if(child.exitCode===null&&child.signalCode===null)await new Promise(resolve=>{child.once('close',resolve);child.kill('SIGINT');});}
  assert.deepEqual(await step('status',selector),first);
  await fail('step',{...auth,binding:'0'.repeat(64)});
  await fail('step',{...auth,path:'/private/invalid'});
  fs.writeFileSync(source,Buffer.concat([before,Buffer.from(' ')]));
  await fail('step',auth);fs.writeFileSync(source,before);
  const mediaFile=path.join(c.store,'media',JSON.parse(fs.readFileSync(path.join(c.store,'media',doc.assets[0].id+'.json'))).filename),mediaBefore=fs.readFileSync(mediaFile);
  fs.writeFileSync(mediaFile,Buffer.concat([mediaBefore,Buffer.from('x')]));
  await fail('step',auth);fs.writeFileSync(mediaFile,mediaBefore);
  assert.deepEqual(await step('status',selector),first);
  fs.writeFileSync(path.join(jobDir,'part1.mp4'),'orphan from interrupted publication',{mode:0o600});
  fs.writeFileSync(savedPart,Buffer.concat([partBytes,Buffer.from('corrupt')]));
  await fail('step',auth);fs.writeFileSync(savedPart,partBytes);
  const correctedStamp=fs.statSync(savedPart).mtimeMs;
  assert.equal((await step('step',auth)).completedSegments,2);
  assert.equal((await step('step',auth)).state,'ready');
  assert.deepEqual(fs.readFileSync(savedPart),partBytes);
  assert.equal(fs.statSync(savedPart).mtimeMs,correctedStamp);
  const completed=await step('finalize',auth);assert.equal(completed.downloadReady,true);
  const download=await request('download',auth);assert.ok(download.ok);assert.match(download.headers.get('content-type'),/video\/mp4/);
  const output=path.join(c.store,'experimental.mp4');fs.writeFileSync(output,Buffer.from(await download.arrayBuffer()));
  assert.deepEqual(fs.readFileSync(source),before);
  async function post(route,data){
   const result=await fetch(c.info+'api/'+route,{method:'POST',headers,body:JSON.stringify(data)});
   assert.ok(result.ok,await result.clone().text());return result.json();
  }
  let active=null;
  async function render(project){
   const job=await post('render',{...project,exportFormat:'hevc'});active=job.id;
   try{
    for(let i=0;i<140;i++){
     const s=await fetch(c.info+'api/render/'+job.id).then(r=>r.json());
     if(s.state==='complete'){active=null;return s;}
     if(s.state==='failed')throw Error(JSON.stringify(s));
     await sleep(250);
    }
    throw Error('render timeout');
   }finally{if(active){await post('render-cancel',{id:active});active=null;}}
  }
  const fast=await render(doc);assert.equal(fast.renderGraph,'boundedHardCutConcat');

  const normal=path.join(c.store,'exports',fast.filename);
  const read=(file,flags)=>execFileSync(ff,['-v','error','-nostdin','-i',file,...flags,'pipe:1'],{timeout:20000,maxBuffer:8*1024*1024});
  const pcm=file=>read(file,['-vn','-ac','2','-ar','48000','-f','s16le']);
  assert.deepEqual(pcm(normal),pcm(output));
  const probe=file=>JSON.parse(execFileSync(fp,['-v','error','-select_streams','v','-show_frames','-show_entries','frame=best_effort_timestamp,color_range,color_space,color_transfer,color_primaries,chroma_location,sample_aspect_ratio','-of','json',file])).frames.map(({side_data_list,...row})=>row);
  assert.deepEqual(probe(normal),probe(output));assert.equal(probe(output).length,90);
  const hashes=file=>read(file,['-an','-pix_fmt','yuv420p','-f','framemd5']).toString().split('\n').filter(x=>x.startsWith('0,')).map(x=>x.split(',').at(-1).trim());
  assert.deepEqual(hashes(output),[0,1,2].flatMap(i=>hashes(path.join(jobDir,'part'+i+'.mp4'))));
  assert.equal((await step('discard',auth)).discarded,true);
  assert.equal(fs.existsSync(jobDir),false);
  await fail('download',auth);
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({nativeFrames:90,metadataAndPTSExact:true,audioPCMExact:true,verifiedJoinedPixels:true,checkpointReopened:true,unchangedSavedProject:true,discarded:true,ordinaryPixelIdentityClaimed:false}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
