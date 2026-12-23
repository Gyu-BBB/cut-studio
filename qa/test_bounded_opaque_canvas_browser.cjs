'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const run=(bin,args)=>execFileSync(bin,['-v','error','-nostdin',...args],{timeout:45000,maxBuffer:8*1024*1024});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page,n=3;
 try {
  const files=[];
  for(let i=0;i<n;i++){
   const file=path.join(c.store,'small'+i+'.mp4');files.push(file);
   run(ff,['-f','lavfi','-i','testsrc2=s=320x180:r=30','-f','lavfi','-i','sine=frequency='+String(250+i*100)+':sample_rate=48000',
    '-t','1','-vf','hue=h='+String(i*60),'-c:v','libx264','-preset','ultrafast','-threads','1','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',file]);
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
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(n=>document.querySelectorAll('.tl-clip[data-kind=video]').length===n,{},n);
  await p.click('#export-format-open');await p.click('input[name=format][value=hevc]');await p.click('#export-format-form button[type=submit]');
  const res=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/render');
  await p.click('#project-export');const response=await res;assert.equal(response.status(),202);const candidate=(await response.json()).id;
  async function finish(id){
   let peak=0;
   for(let i=0;i<180;i++){
    const table=execFileSync('/bin/ps',['-axo','ppid=,rss=,comm='],{encoding:'utf8'});
    let rss=0;
    for(const row of table.split('\n')){
     const [ppid,kib,...command]=row.trim().split(/\s+/);
     if(+ppid===c.serverPid&&path.basename(command.join(' '))==='ffmpeg')rss+=+kib;
    }
    peak=Math.max(peak,rss);
    const t=await fetch(c.info+'api/render/'+id).then(r=>r.json());
    if(t.state==='complete')return {...t,ffmpegPeakKiB:peak};
    if(t.state==='failed')throw new Error(JSON.stringify(t));
    await sleep(250);
   }
   throw Error('render timeout');
  }
  const fast=await finish(candidate);
  assert.equal(fast.renderCompositor,'opaqueFullFrame');
  assert.equal(fast.renderGraph,'boundedHardCutConcat',JSON.stringify({fast,tracks:doc.tracks,clip:doc.clips[0],asset:doc.assets[0]}));
  const old=await fetch(c.info+'api/render-range',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify({...doc,exportFormat:'hevc',exportRange:{in:0,out:n}})});
  assert.equal(old.status,202,await old.clone().text());const baseline=await finish((await old.json()).id);assert.equal(baseline.renderGraph,undefined);
  const media=t=>path.join(c.store,'exports',t.filename);
  const inspect=t=>{
   const file=media(t),streams=JSON.parse(execFileSync(fp,['-v','error','-show_streams','-of','json',file])).streams;
   assert.deepEqual([streams[0].codec_name,+streams[0].nb_frames,streams[0].avg_frame_rate,streams[1].codec_name,streams[1].sample_rate],['hevc',n*30,'30/1','aac','48000']);
   const rgb=run(ff,['-i',file,'-an','-vf','format=rgb24','-f','framemd5','pipe:1']).toString().split('\n').filter(s=>/^0,/.test(s));
   assert.equal(rgb.length,n*30);
   const audio=run(ff,['-i',file,'-vn','-ac','2','-ar','48000','-f','s16le','pipe:1']);
   assert.ok(Math.abs(audio.length/4-n*48000)<=1024);
   const yuv=run(ff,['-i',file,'-an','-pix_fmt','yuv420p','-f','framemd5','pipe:1']).toString().split('\n').filter(s=>/^0,/.test(s));
   const fields=['color_range','color_space','color_transfer','color_primaries','chroma_location','sample_aspect_ratio'];
   const colors=Object.fromEntries(fields.map(k=>[k,streams[0][k]??null]));
   const decoded=JSON.parse(execFileSync(fp,['-v','error','-select_streams','v','-show_frames','-show_entries','frame=best_effort_timestamp,color_range,color_space,color_transfer,color_primaries,chroma_location,sample_aspect_ratio','-of','json',file]).toString()).frames;
   return {rgb,yuv,audio,colors,decoded};
  };
  const x=inspect(fast),y=inspect(baseline);
  assert.deepEqual(x,y);
  // A non-neutral clip must take the regular full graph, with the same output
  // as its full-range export, rather than accidentally dropping its transform.
  async function request(route,d){
   const r=await fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
    body:JSON.stringify({...d,exportFormat:'hevc'})});
   assert.equal(r.status,202,await r.clone().text());return (await r.json()).id;
  }
  const aspect=structuredClone(doc);aspect.width=720;aspect.height=720;
  const aspectResult=await finish(await request('render',aspect));
  assert.equal(aspectResult.renderGraph,'boundedHardCutConcat');assert.equal(aspectResult.renderCompositor,undefined);
  const aspectRange=await finish(await request('render-range',{...aspect,exportRange:{in:0,out:n}}));
  assert.deepEqual(inspect(aspectResult),inspect(aspectRange));
  // The same-color BT709-tagged sources must preserve old compositor metadata.
  const tagged=structuredClone(doc);tagged.assets=[];
  for(let i=0;i<n;i++){
   const file=path.join(c.store,'tagged'+i+'.mp4');
   run(ff,['-f','lavfi','-i','testsrc2=s=320x180:r=30','-f','lavfi','-i','sine=frequency='+String(250+i*100)+':sample_rate=48000',
    '-t','1','-vf','hue=h='+String(i*60),'-c:v','libx264','-preset','ultrafast','-threads','1','-pix_fmt','yuv420p',
    '-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709','-color_range','tv','-c:a','aac','-movflags','+faststart',file]);
   const response=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':path.basename(file)},body:fs.readFileSync(file)});
   assert.ok(response.ok,await response.clone().text());
   const asset=(await response.json()).asset;tagged.assets.push(asset);tagged.clips[i].assetId=asset.id;
  }
  const taggedResult=await finish(await request('render',tagged));
  assert.equal(taggedResult.renderCompositor,undefined);
  const taggedRange=await finish(await request('render-range',{...tagged,exportRange:{in:0,out:n}}));
  assert.deepEqual(inspect(taggedResult),inspect(taggedRange));
  const changed=structuredClone(doc);changed.clips[1].opacity=.5;
  const regular=await finish(await request('render',changed));
  const regularRange=await finish(await request('render-range',{...changed,exportRange:{in:0,out:n}}));
  assert.equal(regular.renderGraph,undefined);assert.equal(regularRange.renderGraph,undefined);
  const r=inspect(regular);assert.deepEqual(r,inspect(regularRange));assert.notDeepEqual(r.rgb,x.rgb);
  // Stop a fresh candidate while its probe/render may still be active. Nothing
  // may publish or transition from cancelled to complete after this response.
  const cancelId=await request('render',doc);
  const cancelled=await fetch(c.info+'api/render-cancel',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify({id:cancelId})});
  assert.equal(cancelled.status,200);assert.equal((await cancelled.json()).state,'cancelled');
  await sleep(500);
  const cancelledState=await fetch(c.info+'api/render/'+cancelId).then(r=>r.json());
  assert.equal(cancelledState.state,'cancelled');assert.equal(cancelledState.filename,undefined);
  assert.deepEqual(c.errors,[]);
  assert.ok(fast.ffmpegPeakKiB>0&&baseline.ffmpegPeakKiB>0);
  console.log(JSON.stringify({candidatePeakKiB:fast.ffmpegPeakKiB,baselinePeakKiB:baseline.ffmpegPeakKiB,intervalMs:250,scope:'720p isolated child only'}));
  console.log('PASS bounded HEVC hard-cut native output: exact decoded '+n*30+' full RGB frames, timestamps and stereo AAC decoded PCM vs normal range renderer.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
