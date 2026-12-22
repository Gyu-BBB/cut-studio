'use strict';
// Opt-in QA-03 benchmark. Only generated assets and a fresh ephemeral application store.
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {execFileSync} = require('node:child_process');
const {performance} = require('node:perf_hooks');
const {createHash}=require('node:crypto');
const {launch} = require('./test_audio_meter_browser.cjs');
const ff = process.env.FFMPEG || '/opt/homebrew/bin/ffmpeg';
const fp = process.env.FFPROBE || '/opt/homebrew/bin/ffprobe';
const late = process.argv.includes('--late'), scrub=process.argv.includes('--scrub-cache');
const expected=Number(process.env.CUT_STUDIO_QA_IDLE_BUDGET??9);
assert.ok(process.argv.slice(2).every(arg=>['--late','--scrub-cache'].includes(arg)) && process.argv.length <= 4,
 'Usage: node qa/benchmark_media_volume.cjs [--late] [--scrub-cache]');
const count = 50, clipSeconds = 12, duration = count * clipSeconds;
const names = Array.from({length: count}, (_, i) => 'Volume-' + String(i + 1).padStart(2, '0') + '.mp4');
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const cmd = (file, args) => execFileSync(file, args, {timeout: 120_000, maxBuffer: 4 * 1024 * 1024});
const sys = flag => cmd('/usr/sbin/sysctl', ['-n', flag]).toString().trim();
const phase = (name, value) => console.log(JSON.stringify({phase: name, ...value}));
function pressure() {
 const info = cmd('/usr/bin/memory_pressure', ['-Q']).toString();
 return Number(info.match(/System-wide memory free percentage: (\d+)%/)?.[1] ?? NaN);
}
function treeRssMiB() {
 const refs = cmd('/bin/ps', ['-axo', 'pid=,ppid=,rss=']).toString().trim().split('\n').map(x => x.trim().split(/\s+/).map(Number));
 const pids = new Set([process.pid]);
 let lastSize = 0;
 while (lastSize !== pids.size) {
  lastSize = pids.size;
  for (const [pid, ppid] of refs) if (pids.has(ppid)) pids.add(pid);
 }
 return Math.ceil(refs.reduce((n, [pid,, rss]) => n + (pids.has(pid) ? rss : 0), 0) / 1024);
}
(async () => {
 process.env.CUT_STUDIO_QA_LOOPBACK_ONLY = '1';
 const c = await launch(), p = c.page, hosts = {chip: sys('machdep.cpu.brand_string'), memoryGiB: Number(sys('hw.memsize')) / 1024 ** 3};
 const responseErrors = [], sample = () => ({freePercent: pressure(), treeRssMiB: treeRssMiB()});
 const measurements = [sample()];
 let timer, pendingRender;
 p.on('response', r => {if (r.status() >= 400 && new URL(r.url()).pathname.startsWith('/api/')) responseErrors.push(r.status());});
 try {
  phase('start', {hosts, browser: await p.browser().version(), count, duration});
  const files = [];
  for (const [i, name] of names.entries()) {
   const dest = path.join(c.store, name);
   const color = i % 2 ? 'blue' : 'red';
   cmd(ff, ['-v','error','-nostdin','-f','lavfi','-i','color='+color+':s=320x180:r=30',
    '-f','lavfi','-i','sine=frequency='+String(250+10*i)+':sample_rate=48000',
    '-t',String(clipSeconds),'-c:v','libx264','-preset','ultrafast','-threads','1','-c:a','aac','-movflags','+faststart',dest]);
   files.push(dest);
  }
  phase('fixtures', {bytes: files.reduce((n, f) => n + fs.statSync(f).size, 0)});
  timer = setInterval(() => {measurements.push(sample());}, 1000);
  await p.evaluateOnNewDocument(() => {
   const create = document.createElement.bind(document);
   window.__volumeVideoRefs = [];
   Object.defineProperty(window,'__volumeVideos',{get:()=>window.__volumeVideoRefs.map(ref=>ref.deref()).filter(Boolean)});
   document.createElement = (tag, options) => {
    const node = create(tag, options);
    if (tag.toLowerCase() === 'video') window.__volumeVideoRefs.push(new WeakRef(node));
    return node;
   };
  });
  await p.goto(c.info, {waitUntil:'domcontentloaded'});
  await p.waitForSelector('.tl-clip');
  await p.click('#project-new');
  await p.select('#new-project-form [name=profile]', '3840x2160');
  await p.select('#new-project-form [name=fps]', '30');
  await p.click('#new-project-form button[type=submit]');
  const complete = n => p.waitForFunction(n => document.querySelectorAll('.asset-card').length===n,{timeout:45000},n);
  let start = performance.now();
  // Ten mostly sequential local uploads per batch to preserve real browser upload entry point.
  for (let i=0;i<files.length;i+=10) {
   await (await p.$('#media-input')).uploadFile(...files.slice(i,i+10));
   await complete(i+10);
  }
  phase('import', {wallMs: Math.round(performance.now()-start), assets: count});
  async function seek(at) {
   await p.$eval('.tl-ruler .tl-line', (line, time) => {
    const scale = Number.parseFloat(line.style.getPropertyValue('--second'));
    const x = line.getBoundingClientRect().left + time * scale;
    line.dispatchEvent(new PointerEvent('pointerdown',{button:0,clientX:x,bubbles:true}));
    document.dispatchEvent(new PointerEvent('pointerup',{button:0,clientX:x,bubbles:true}));
   }, at);
  }
  start = performance.now();
  for (const [i, name] of names.entries()) {
   await seek(i*clipSeconds);
   const id = await p.$$eval('.asset-card',(cards,name)=>cards.find(e=>e.querySelector('.asset-name')?.textContent===name)?.dataset.assetId,name);
   assert.ok(id, name);
   await p.click('.asset-card[data-asset-id="'+id+'"] .asset-add');
  }
  await p.click('#project-save');
  await p.waitForFunction(() => document.querySelector('#project-status').textContent.includes('저장했어요'));
  const current = () => p.evaluate(async()=> (await fetch('/api/project/'+localStorage.getItem('cutStudioLast')).then(r=>r.json())).project);
  const verify = project => {
   assert.deepEqual([project.width,project.height,project.fps,project.assets.length,project.clips.length],[3840,2160,30,50,50]);
   const assets = new Map(project.assets.map(a=>[a.id,a.name]));
   assert.deepEqual(project.clips.slice().sort((a,b)=>a.start-b.start).map(c=>[assets.get(c.assetId),c.start,c.sourceIn,c.duration]),
    names.map((name, i) => [name,i*clipSeconds,0,clipSeconds]));
  };
  verify(await current());
  phase('layout_and_save', {wallMs: Math.round(performance.now()-start), clipCount: count, duration});
  start = performance.now();
  await p.reload({waitUntil:'domcontentloaded'});
  await complete(50);
  await p.waitForFunction(() => document.querySelectorAll('.tl-clip[data-kind=video]').length===50);
  phase('reload', {wallMs: Math.round(performance.now()-start)});
  const project = await current();
  verify(project);
  if(scrub){
   const measure=[], previewColors=[], playerCounts=[], visit=[...names.keys(),0,24,49];
   for(const i of visit){
    const source=new URL(project.assets.find(a=>a.name===names[i]).url,c.info).pathname;
    const t=performance.now();await seek(i*clipSeconds+3);
    const sample=await p.waitForFunction((url,idx)=>{
     const canvas=document.querySelector('#viewer-canvas');
     const active=window.__volumeVideos.find(v=>v.getAttribute('src')===url && !v.seeking && v.readyState>=2 && Math.abs(v.currentTime-3)<.06);
     if(!active)return false;
     const [r,g,b]=canvas.getContext('2d').getImageData(1920,1080,1,1).data;
     return (idx%2 ? b>220&&r<20 : r>220&&b<20) && [r,g,b];
    },{timeout:8000},source,i);
    previewColors.push(await sample.jsonValue());await sample.dispose();
    measure.push(performance.now()-t);
    playerCounts.push(await p.evaluate(()=>window.__volumeVideos.filter(v=>v.getAttribute('src')?.startsWith('/media/')).length));
   }
   const sorted=[...measure].sort((a,b)=>a-b), attached=Math.max(...playerCounts), lastAttached=playerCounts.at(-1);
   assert.ok(attached<=expected,JSON.stringify({attached,expected,playerCounts}));
   phase('scrub_cache',{visits:visit.length,attachedMax:attached,lastAttached,medianSettledMs:Math.round(sorted[Math.floor(sorted.length*.5)]),
    p95SettledMs:Math.round(sorted[Math.floor(sorted.length*.95)]),settledRgbSignature:createHash('sha256').update(JSON.stringify(previewColors)).digest('hex')});
  }
  async function quality() {
   return p.evaluate(() => window.__volumeVideos.filter(v=>!v.paused&&!v.seeking&&v.readyState>=2&&v.src.includes('/media/')).map(v=>{
    const q=v.getVideoPlaybackQuality();
    return [new URL(v.src).pathname, {total:q.totalVideoFrames, dropped:q.droppedVideoFrames, time:v.currentTime}];
   }));
  }
  let maxTotal=0,maxDropped=0;
  for (const i of [0,24,49]) {
   const url=new URL(project.assets.find(a=>a.name===names[i]).url,c.info).pathname;
   await seek(i*clipSeconds+3);
   await p.click('#playback-toggle');
   await p.waitForFunction(src=>window.__volumeVideos.some(v=>!v.paused&&!v.seeking&&v.readyState>=2&&new URL(v.src).pathname===src&&v.currentTime>=2.7&&v.currentTime<=3.7),{timeout:12000},url);
   const prior = new Map(await quality()).get(url);
   await sleep(1000);
   const post = new Map(await quality()).get(url);
   await p.click('#playback-toggle');
   assert.ok(prior&&post&&post.time-prior.time>=.6);
   const playback = {clip: names[i], total: post.total-prior.total, dropped: post.dropped-prior.dropped, seconds: Number((post.time-prior.time).toFixed(3))};
   assert.ok(playback.total>0 && playback.dropped>=0 && playback.dropped<=playback.total);
   maxTotal+=playback.total;maxDropped=Math.max(maxDropped,playback.dropped);
   phase('playback_window', playback);
  }
  // Exercise both sides of the selected cut, not a 10-minute export.
  const cut=late?300:12;
  await seek(cut-8/30);
  await p.click('#sequence-marks');await p.click('#range-in');await p.click('#marks-close');
  await seek(cut+7/30);
  await p.click('#sequence-marks');await p.click('#range-out');
  const submitted=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/render-range');
  start=performance.now();
  await p.click('#range-export');
  const response=await submitted;assert.equal(response.status(),202,await response.text());
  const {id}=await response.json();pendingRender=id;
  await p.waitForFunction(()=>!document.querySelector('#export-link').hidden||document.querySelector('#project-status').dataset.state==='error',{timeout:60000});
  const state=await p.evaluate(async id=>await (await fetch('/api/render/'+id)).json(),id);
  assert.equal(state.state,'complete',JSON.stringify(state));pendingRender=null;
  if(late)assert.equal(state.rangePrefixSkippedFrames,8640);
  else assert.equal(state.rangePrefixSkippedFrames,undefined);
  const out=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const info=JSON.parse(cmd(fp,['-v','error','-count_frames','-show_streams','-of','json',out])).streams;
  const v=info.find(s=>s.codec_type==='video'),a=info.find(s=>s.codec_type==='audio');
  // The two bounds are exact 30 fps frame ticks and span 15 frames.
  assert.deepEqual([v.codec_name,v.width,v.height,v.avg_frame_rate,Number(v.nb_read_frames),a.codec_name],['h264',3840,2160,'30/1',15,'aac']);
  const pixels=cmd(ff,['-v','error','-xerror','-i',out,'-an','-vf','crop=2:2:1920:1080,format=rgb24','-f','rawvideo','-']);
  const before=[...pixels.subarray(0,3)],after=[...pixels.subarray(pixels.length-12,pixels.length-9)];
  assert.ok(before[0]>220&&before[2]<20&&after[2]>220&&after[0]<20, JSON.stringify({before,after}));
  const hashes=cmd(ff,['-v','error','-xerror','-i',out,'-map','0:v:0','-map','0:a:0','-f','framemd5','-']);
  const decodedFrameAudioHash=createHash('sha256').update(hashes).digest('hex');
  phase('4k_cut_output', {decodedFrameAudioHash,wallMs:Math.round(performance.now()-start),frames:Number(v.nb_read_frames),cut,skippedFrames:state.rangePrefixSkippedFrames??0,before,after});
  phase('result',{minSystemFreePercent:Math.min(...measurements.map(x=>x.freePercent)),
   peakProcessTreeRssMiB:Math.max(...measurements.map(x=>x.treeRssMiB)),sampleCount:measurements.length,
   observedBrowserErrors:c.errors.length,observedHttpApiErrors:responseErrors.length,maxSampledDecoderDrops:maxDropped,sampledDecodedFrames:maxTotal});
  assert.deepEqual(c.errors,[]);
  assert.deepEqual(responseErrors,[]);
 } finally {
  clearInterval(timer);
  if (pendingRender) {
   try {
    await fetch(c.info+'api/render-cancel', {method:'POST',headers:{'Content-Type':'application/json','X-Cut-Studio':'local'},
     body: JSON.stringify({id:pendingRender}),signal:AbortSignal.timeout(4000)});
   } catch (error) { console.error('Could not cancel isolated render:', error.message); }
  }
  await c.cleanup();
 }
})().catch(error => { console.error(error); process.exitCode=1; });
