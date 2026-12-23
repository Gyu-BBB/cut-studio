'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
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
  const inventory=()=>Object.fromEntries(['projects','media'].map(dir=>[dir,
    fs.readdirSync(path.join(c.store,dir)).sort().map(name=>[name,require('node:crypto').createHash('sha256')
      .update(fs.readFileSync(path.join(c.store,dir,name))).digest('hex')])]));
  const originalInventory=inventory();
  const calls=[];p.on('request',r=>{
    const route=new URL(r.url()).pathname;
    if(r.method()==='POST'&&route.startsWith('/api/chunk-export/'))calls.push(route.split('/').pop());
  });
  const workbench=c.info+'chunk-export-workbench.html';
  const disabled=id=>p.$eval('#chunk-'+id,e=>e.disabled);
  const count=n=>p.waitForFunction(n=>document.querySelector('#chunk-count').textContent===n+' / 3',{timeout:60000},n);
  const click=id=>p.click('#chunk-'+id);
  async function approved(action){
    assert.equal(await disabled(action),true);
    await click(action+'-approve');assert.equal(await disabled(action),false);
    await click(action);
  }
  await p.goto(workbench,{waitUntil:'networkidle0'});
  assert.equal(await p.$eval('html',e=>e.lang),'ko');assert.equal(calls.length,0);
  assert.equal(await disabled('create'),true);
  await p.type('#chunk-project',doc.id);await click('preflight');
  await p.waitForFunction(()=>document.querySelector('#chunk-plan').textContent.includes('90'),{timeout:20000});
  assert.equal(await disabled('create'),true);
  await approved('create');await p.waitForSelector('#chunk-work:not([hidden])',{timeout:20000});await count(0);
  const job=await p.evaluate(()=>JSON.parse(localStorage.getItem('cutStudioExperimentalChunkJobV1')));
  assert.deepEqual(Object.keys(job).sort(),['binding','jobId']);
  assert.deepEqual(calls,['preflight','create']);
  const jobDir=path.join(c.store,'chunk-export-jobs-v1',job.jobId);
  assert.equal(fs.statSync(jobDir).mode&0o777,0o700);
  assert.equal(await disabled('finalize'),true);assert.equal(await disabled('download'),true);
  await approved('step');await count(1);
  const savedPart=path.join(jobDir,'part0.mp4'),partBytes=fs.readFileSync(savedPart),stamp=fs.statSync(savedPart).mtimeMs;
  const prior=calls.length;await p.reload({waitUntil:'networkidle0'});
  assert.equal(calls.length,prior);assert.equal(await p.$eval('#chunk-job-id',e=>e.value),job.jobId);
  assert.equal(await p.$eval('#chunk-work',e=>e.hidden),true);
  await click('reopen');await count(1);assert.equal(calls.at(-1),'status');
  // Reload must not rerender the first completed part.
  assert.deepEqual(fs.readFileSync(savedPart),partBytes);assert.equal(fs.statSync(savedPart).mtimeMs,stamp);
  await approved('step');await count(2);
  await approved('step');await count(3);
  assert.equal(await disabled('step'),true);assert.equal(await disabled('download'),true);
  await p.select('#chunk-language','en');assert.match(await p.$eval('#chunk-state',e=>e.textContent),/ready to finalize/);
  await approved('finalize');await p.waitForFunction(()=>document.querySelector('#chunk-state').textContent.includes('Final file complete'),{timeout:60000});
  const downloads=path.join(c.store,'actual-download');fs.mkdirSync(downloads);
  const session=await p.createCDPSession();await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await approved('download');
  const output=path.join(downloads,'cut-studio-checkpoint.mp4');
  for(let i=0;i<160&&!fs.existsSync(output);i++)await sleep(100);
  assert.ok(fs.existsSync(output),'Actual MP4 download missing');assert.ok(fs.statSync(output).size>1000);
  assert.deepEqual(fs.readFileSync(source),before);
  assert.deepEqual(inventory(),originalInventory);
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
  await approved('discard');await p.waitForFunction(()=>document.querySelector('#chunk-work').hidden,{timeout:20000});
  assert.equal(fs.existsSync(jobDir),false);
  assert.equal(await p.evaluate(()=>localStorage.getItem('cutStudioExperimentalChunkJobV1')),null);
  assert.deepEqual(calls,['preflight','create','step','status','step','step','finalize','download','discard']);
  assert.deepEqual(inventory(),originalInventory);
  // Downloaded copy still exists after private checkpoint discard.
  assert.ok(fs.existsSync(output));
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({actualWorkbenchUI:true,noAutomaticActionOnReload:true,nativeFrames:90,metadataAndPTSExact:true,audioPCMExact:true,verifiedJoinedPixels:true,checkpointReopened:true,unchangedSavedProject:true,discarded:true,ordinaryPixelIdentityClaimed:false}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
