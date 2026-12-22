'use strict';
// An opt-in load test; never discovered by the ordinary test suites.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFile,execFileSync}=require('node:child_process'),{promisify}=require('node:util');
const {performance}=require('node:perf_hooks');
const run=promisify(execFile),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const cli=process.argv.slice(2),importProbe=cli.includes('--import-probe'),playbackProbe=cli.includes('--playback-probe');
if(cli.some(x=>!['--full','--import-probe','--playback-probe'].includes(x))||cli.length>1)
 throw Error('Usage: node qa/benchmark_4k_long.cjs [--full|--import-probe|--playback-probe]');
const full=cli.length===1,seconds=full?600:6,fps=30,width=3840,height=2160, frames=seconds*fps;
const duration=full?10:1, windows=full?[1,303,586]:[0,1,4];
const opts={encoding:'utf8',maxBuffer:2*1024*1024,timeout:12*60*1000};
const log=(phase,data)=>console.log(JSON.stringify({phase,...data}));
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const inspect=async file=>JSON.parse((await run(fp,['-v','error','-show_streams','-show_format','-of','json',file],opts)).stdout);
const sys=flag=>execFileSync('/usr/sbin/sysctl',['-n',flag],{encoding:'utf8'}).trim();
function rss(){
 // Process-tree sum, not physical memory: shared pages can be counted more than once.
 const ps=execFileSync('/bin/ps',['-axo','pid=,ppid=,rss='],{encoding:'utf8'}).trim().split('\n')
   .map(x=>x.trim().split(/\s+/).map(Number)),seen=new Set([process.pid]);
 let more=true,kib=0;while(more){more=false;for(const [pid,parent] of ps){
  if(!seen.has(pid)&&seen.has(parent)){seen.add(pid);more=true;}
 }}
 for(const [pid,,m] of ps)if(seen.has(pid))kib+=m;
 return kib;
}
async function measured(work){
 const start=performance.now();let peak=rss(), count=1;
 const timer=setInterval(()=>{try{peak=Math.max(peak,rss());count++;}catch{}},500);
 try{
   const value=await work();
   return {value,wallS:Number(((performance.now()-start)/1000).toFixed(2)),peakTreeRssMiB:Math.ceil(peak/1024),rssSamples:count};
 }finally{clearInterval(timer);}
}
async function verifyDecode(file,codec){
 const info=await inspect(file), v=info.streams.find(s=>s.codec_type==='video'),a=info.streams.find(s=>s.codec_type==='audio');
 assert.deepEqual([v.codec_name,v.width,v.height,v.avg_frame_rate,+v.nb_frames,a.codec_name],[codec,width,height,'30/1',frames,'aac']);
 assert.ok(Math.abs(+info.format.duration-seconds)<.04);
 const m=await measured(async()=>{
  const {stdout}=await run(ff,['-v','error','-xerror','-nostdin','-nostats','-progress','pipe:1',
    '-hwaccel','videotoolbox','-threads','2','-i',file,'-map','0:v:0','-map','0:a:0',
    '-threads','2','-f','null','-'],opts);
  const done=[...stdout.matchAll(/^frame=(\d+)\s*$/gm)].at(-1);
  assert.equal(Number(done?.[1]),frames);
  return {frames,codec,bytes:fs.statSync(file).size};
 });
 return {...m.value,wallS:m.wallS,peakTreeRssMiB:m.peakTreeRssMiB,rssSamples:m.rssSamples};
}
(async()=>{
 const host={chip:sys('machdep.cpu.brand_string'),memoryGiB:+sys('hw.memsize')/(1024**3)};
 if(full)assert.deepEqual(host,{chip:'Apple M1',memoryGiB:16},'Full test is scoped to M1/16GB');
 // Puppeteer's Fetch-domain interception cannot transport this large File upload reliably.
 // Because this fixture and code are trusted, observe origins without pausing upload requests.
 process.env.CUT_STUDIO_QA_LOOPBACK_ONLY='0';
 const c=await launch(),p=c.page,unexpected=new Set(),origin=new URL(c.info).origin;
 p.on('request',r=>{const u=new URL(r.url());if(u.origin!==origin&&u.protocol!=='data:'&&u.href!=='about:blank')unexpected.add(u.origin);});
 let exporting=false,activeRenderId=null;
 try{
  log('start',{full,host,seconds,width,height,fps,chrome:await p.browser().version(),port:new URL(c.info).port});
  assert.notEqual(new URL(c.info).port,'8768');
  const segment=path.join(c.store,'moving-segment.mp4'),input=path.join(c.store,'moving-4k.mp4'),period=full?10:3;
  await run(ff,['-v','error','-nostdin','-filter_threads','1','-f','lavfi','-i','testsrc2=size=960x540:rate=30',
    '-vf','scale=3840:2160:flags=fast_bilinear','-t',String(period),'-c:v','h264_videotoolbox',
    '-allow_sw','0','-threads','2','-b:v','2500k','-g','30','-pix_fmt','yuv420p',segment],opts);
  await run(ff,['-v','error','-nostdin','-stream_loop',String(seconds/period-1),'-i',segment,
    '-f','lavfi','-i','sine=frequency=421:sample_rate=48000','-t',String(seconds),
    '-c:v','copy','-c:a','aac','-threads','2','-movflags','+faststart',input],opts);
  log('source',{fixture:'moving testsrc2 scaled to 4K; repeated compressed GOPs; 421Hz audio',...((importProbe||playbackProbe)?{fileBytes:fs.statSync(input).size}:await verifyDecode(input,'h264'))});
  await p.evaluateOnNewDocument(()=>{
   window.__benchVideos=[];window.__benchDraws=[];
   const create=document.createElement.bind(document);
   document.createElement=function(name,options){
    const item=create(name,options);if(name.toLowerCase()==='video')window.__benchVideos.push(item);return item;
   };
   const draw=CanvasRenderingContext2D.prototype.drawImage;
   CanvasRenderingContext2D.prototype.drawImage=function(src,...args){
    if(this.canvas.id==='viewer-canvas'&&src instanceof HTMLVideoElement&&window.__benchTracking&&window.__benchDraws.length<2000)
      window.__benchDraws.push(performance.now());
    return draw.call(this,src,...args);
   };
  });
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','3840x2160');
  await p.select('#new-project-form [name=fps]','30');
  await p.$eval('#new-project-form [name=name]',e=>e.value='Long 4K benchmark');
  await p.click('#new-project-form button[type=submit]');
  p.on('requestfailed',r=>{if(new URL(r.url()).pathname==='/api/assets')log('import-request-error',{error:r.failure()?.errorText});});
  p.on('response',r=>{if(new URL(r.url()).pathname==='/api/assets')log('import-response',{status:r.status()});});
  const importStart=performance.now();
  await (await p.$('#media-input')).uploadFile(input);
  try{
   await p.waitForFunction(()=>document.querySelector('.asset-add')||document.querySelector('#project-status')?.dataset.state==='error',{timeout:120000});
   if(!await p.$('.asset-add'))throw Error('Import rejected');
  }catch(e){
   log('import-failed',{wallS:Math.round((performance.now()-importStart)/1000),
      projectStatus:await p.$eval('#project-status',e=>e.textContent),reason:String(e)});throw e;
  }
  log('import',{wallS:Number(((performance.now()-importStart)/1000).toFixed(2))});
  if(importProbe){assert.deepEqual([...unexpected],[]);return;}
  await p.click('.asset-add');
  const seek=at=>p.$eval('.tl-ruler .tl-line',(line,time)=>{
    const scale=Number.parseFloat(line.style.getPropertyValue('--second'));
    const x=line.getBoundingClientRect().left+time*scale;
    line.dispatchEvent(new PointerEvent('pointerdown',{button:0,clientX:x,bubbles:true}));
    document.dispatchEvent(new PointerEvent('pointerup',{button:0,clientX:x,bubbles:true}));
  },at);
  await seek(seconds/2);await p.click('#split-clip');
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind="video"]').length===2);
  await p.$eval('#inspector [data-clip-field=brightness]',e=>{e.value='10';e.dispatchEvent(new Event('change',{bubbles:true}));});
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const project=await p.evaluate(async()=> (await fetch('/api/project/'+localStorage.getItem('cutStudioLast')).then(r=>r.json())).project);
  const asset=project.assets[0];
  assert.equal(asset.name,'moving-4k.mp4');assert.equal(asset.previewUrl,undefined);
  const clips=project.clips.sort((a,b)=>a.start-b.start);
  assert.deepEqual(clips.map(v=>[v.start,v.sourceIn,v.duration,v.brightness]),[[0,0,seconds/2,0],[seconds/2,seconds/2,seconds/2,.1]]);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind="video"]').length===2);
  for(const at of windows){
   await seek(at);
   const result=await measured(async()=>{
    await p.click('#playback-toggle');
    // Allow the first hundred milliseconds to fill the decoder after scrubbing.
    await p.waitForFunction(target=>window.__benchVideos.some(v=>!v.paused&&!v.seeking&&v.readyState>=2&&
      v.src.includes('/media/')&&Math.abs(v.currentTime-target)<=.4),{timeout:8000},at);
    const quality=()=>p.evaluate(()=>{
     const valid=window.__benchVideos.filter(v=>!v.paused&&v.readyState>=2&&v.src.includes('/media/')).at(-1);
     if(!valid)throw Error('No playing original media');
     const {totalVideoFrames,droppedVideoFrames}=valid.getVideoPlaybackQuality();
     return {totalVideoFrames,droppedVideoFrames,t:performance.now(),srcTime:valid.currentTime};
    });
    const before=await quality();
    await p.evaluate(()=>{window.__benchDraws=[];window.__benchTracking=true;});
    await sleep(duration*1000);
    const after=await quality();
    const draws=await p.evaluate(()=>{window.__benchTracking=false;return window.__benchDraws;});
    await p.click('#playback-toggle');
    return {at,elapsedS:(after.t-before.t)/1000,sourceTimeDelta:after.srcTime-before.srcTime,
      sourceStart:before.srcTime,sourceEnd:after.srcTime,
      receivedVideoFrames:after.totalVideoFrames-before.totalVideoFrames,droppedVideoFrames:after.droppedVideoFrames-before.droppedVideoFrames,
      canvasDraws:draws.length,largestDrawGapMs:Math.round(Math.max(0,...draws.slice(1).map((v,i)=>v-draws[i])))};
   });
   assert.ok(result.value.receivedVideoFrames>0&&result.value.canvasDraws>0,JSON.stringify(result.value));
   assert.ok(Math.abs(result.value.sourceTimeDelta-result.value.elapsedS)<.5,JSON.stringify(result.value));
   log('playback',{...result.value,peakTreeRssMiB:result.peakTreeRssMiB,rssSamples:result.rssSamples});
  }
  if(playbackProbe){assert.deepEqual([...unexpected],[]);return;}
  await p.click('#export-format-open');await p.click('input[name=format][value="hevc"]');
  await p.select('#export-encode-acceleration','preferHardware');
  await p.click('#export-format-form button[type=submit]');
  const exportResult=await measured(async()=>{
   const submitted=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/render',
     {timeout:15000});
   await p.click('#project-export');exporting=true;
   const response=await submitted;
   const {id,error}=await response.json();
   if(!response.ok()||!id||!/^[A-Za-z0-9_-]{1,64}$/.test(id))throw Error(error||'Invalid render response');
   activeRenderId=id;
   // Short independent localhost reads avoid a single DevTools command spanning a long render.
   const deadline=performance.now()+15*60*1000;
   let final,reported=-1;
   while(performance.now()<deadline){
      const state=await fetch(c.info+'api/render/'+id,{signal:AbortSignal.timeout(5000)}).then(r=>r.json());
      if(state.state==='failed'||state.state==='cancelled')throw Error(state.error||state.state);
      if(state.state==='complete'){final=state;break;}
      const progress=Math.floor(Number(state.percent||0)/10)*10;
      if(progress!==reported){reported=progress;log('export-progress',{percent:progress});}
      await sleep(1500);
   }
   if(!final)throw Error('Timed out waiting for isolated render');
   exporting=false;
   await p.waitForSelector('#export-link:not([hidden])',{timeout:10000});
   assert.equal(await p.$eval('#export-link',e=>e.download),final.filename);
   return {file:path.join(c.store,'exports',final.filename),status:await p.$eval('#export-status',e=>e.textContent)};
  });
  assert.match(exportResult.value.status,/VideoToolbox/);
  log('export',{wallS:exportResult.wallS,peakTreeRssMiB:exportResult.peakTreeRssMiB,rssSamples:exportResult.rssSamples,route:exportResult.value.status});
  log('output',await verifyDecode(exportResult.value.file,'hevc'));
  assert.deepEqual(c.errors,[]);assert.deepEqual([...unexpected],[]);
  log('complete',{full,seconds,frames});
 }finally{
  if(exporting)try{
    if(activeRenderId)await fetch(c.info+'api/render-cancel',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
      body:JSON.stringify({id:activeRenderId}),signal:AbortSignal.timeout(5000)});
    else if(await p.$eval('#export-cancel',e=>!e.hidden&&!e.disabled))await p.click('#export-cancel');
  }catch{}
  await c.cleanup();
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
