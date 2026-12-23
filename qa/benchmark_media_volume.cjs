'use strict';
// Opt-in QA-03 benchmark. Only generated assets and a fresh ephemeral application store.
const assert = require('node:assert/strict');
const path = require('node:path');
const fs = require('node:fs');
const {execFileSync,spawn} = require('node:child_process');
const {performance} = require('node:perf_hooks');
const {createHash}=require('node:crypto');
const {launch} = require('./test_audio_meter_browser.cjs');
const guard=require('./full_4k_resource_gate.cjs');
const os=require('node:os');
const ff = process.env.FFMPEG || '/opt/homebrew/bin/ffmpeg';
const fp = process.env.FFPROBE || '/opt/homebrew/bin/ffprobe';
const late = process.argv.includes('--late'), scrub=process.argv.includes('--scrub-cache');
const fullCheck=process.argv.includes('--check-full-4k');
const full=fullCheck||process.argv.includes('--full-4k'), long=full||process.argv.includes('--long-4k');
const expected=Number(process.env.CUT_STUDIO_QA_IDLE_BUDGET??9);
assert.ok(process.argv.slice(2).every(arg=>['--late','--scrub-cache','--long-4k','--full-4k','--check-full-4k'].includes(arg))
   && process.argv.length <= 4 && !(late&&long) && (!full||process.argv.length===3),
 'Usage: node qa/benchmark_media_volume.cjs [--late | --long-4k] [--scrub-cache], --check-full-4k, or --full-4k alone');
const count = 50, clipSeconds = 12, duration = count * clipSeconds;
const LONG={start:full?0:288,seconds:full?duration:120,firstClip:full?0:24,
  frameCount:full?18000:3600,segments:full?50:10,
  freeStart:full?65:55,freeMin:full?45:40,rssMax:5500,
  renderMs:full?18*60_000:300000,decodeMs:full?6*60_000:120000,bytesMax:256*1024**2};
let stopSignal=null;
const checkStop=()=>{if(stopSignal)throw Error('Isolated QA interrupted by '+stopSignal);};
const names = Array.from({length: count}, (_, i) => 'Volume-' + String(i + 1).padStart(2, '0') + '.mp4');
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));
const cmd = (file, args) => execFileSync(file, args, {timeout: 120_000, maxBuffer: 4 * 1024 * 1024});
const sys = flag => cmd('/usr/sbin/sysctl', ['-n', flag]).toString().trim();
const phase = (name, value) => console.log(JSON.stringify({phase: name, ...value}));
function pressure() {
 const info = cmd('/usr/bin/memory_pressure', ['-Q']).toString();
 return Number(info.match(/System-wide memory free percentage: (\d+)%/)?.[1] ?? NaN);
}
function processTable() {
 return cmd('/bin/ps',['-axo','pid=,ppid=,rss=,pcpu=,comm=']).toString().trim().split('\n').map(line=>{
  const [pid,ppid,rss,pcpu,...name]=line.trim().split(/\s+/);
  return {pid:+pid,ppid:+ppid,rss:+rss,pcpu:+pcpu,name:path.basename(name.join(' '))};
 });
}
function tree(rows) {
 const pids = new Set([process.pid]);
 let lastSize=0;
 while(lastSize!==pids.size){
  lastSize=pids.size;
  for(const {pid,ppid} of rows)if(pids.has(ppid))pids.add(pid);
 }
 return pids;
}
function resources() {
 const rows=processTable(), pids=tree(rows);
 const otherCpu=Math.round(rows.reduce((n,p)=>n+(!pids.has(p.pid)?p.pcpu:0),0));
 return {freePercent:pressure(),treeRssMiB:Math.ceil(rows.reduce((n,p)=>n+(pids.has(p.pid)?p.rss:0),0)/1024),
  otherCpu,otherCpuBreakdown:guard.outsideCpuBreakdown(rows,pids,otherCpu),
  otherFfmpeg:rows.filter(p=>!pids.has(p.pid)&&['ffmpeg','ffprobe'].includes(p.name)).map(()=> 'media-worker')};
}
function temporaryOutputBytes(dir){
 let size=0;
 for(const candidate of fs.readdirSync(dir,{withFileTypes:true})){
  if(!candidate.isDirectory()||!candidate.name.startsWith('cut-export-'))continue;
  const output=path.join(dir,candidate.name);
  try{
   for(const f of fs.readdirSync(output,{withFileTypes:true}))
    if(f.isFile())try{size+=fs.statSync(path.join(output,f.name)).size;}catch(e){if(e.code!=='ENOENT')throw e;}
  }catch(e){if(e.code!=='ENOENT')throw e;}
 }
 return size;
}
function fullResources(){
 const hid=cmd('/usr/sbin/ioreg',['-r','-c','IOHIDSystem','-d','1']).toString();
 const idleSeconds=Number(hid.match(/"HIDIdleTime"\s*=\s*(\d+)/)?.[1])/1e9;
 const df=fs.statfsSync(os.tmpdir()),diskFreeGiB=df.bsize*df.bavail/(1024**3);
 const nice=Number(cmd('/bin/ps',['-o','nice=','-p',String(process.pid)]).toString().trim());
 return {idleSeconds:Math.round(idleSeconds),diskFreeGiB:Math.floor(diskFreeGiB),nice};
}
function gate(stage,{starting=false,file=null,serverTemp=null}={}){
 checkStop();
 let r,extra,bytes;
 try{
  r=resources();extra=full?fullResources():{};
  bytes=file?fs.statSync(file).size:serverTemp?temporaryOutputBytes(serverTemp):0;
 }catch(e){if(full)throw new guard.Deferred(stage,['telemetry-unavailable']);throw e;}
 if(full)return guard.checkFull(stage,{...r,...extra,bytes},LONG,starting);
 if(!Number.isFinite(r.freePercent)||r.freePercent<(starting?LONG.freeStart:LONG.freeMin)||
   r.treeRssMiB>LONG.rssMax||r.otherFfmpeg.length||bytes>LONG.bytesMax)
   throw Error('Bounded long 4K gate stopped: '+JSON.stringify({stage,...r,bytes}));
 return {...r,...extra,bytes};
}
function monitoredDecode(file,args,maxBuffer){
 return new Promise((resolve,reject)=>{
  const child=spawn(ff,args,{stdio:['ignore','pipe','pipe']});
  const output=[], errors=[];let bytes=0,failure=null,peak=0,free=100;
  const started=performance.now();
  const stop=error=>{failure??=error;child.kill('SIGKILL');};
  const timer=setInterval(()=>{
   try{
    const info=gate('decode',{file});
    peak=Math.max(peak,info.treeRssMiB);free=Math.min(free,info.freePercent);
    if(performance.now()-started>LONG.decodeMs)throw Error('Timed out during bounded 4K decode');
   }catch(e){stop(e);}
  },full?1000:1500);
  child.stdout.on('data',b=>{bytes+=b.length;if(bytes>maxBuffer)stop(Error('bounded decode output exceeded'));else output.push(b);});
  child.stderr.on('data',e=>{if(errors.length<10)errors.push(e);});
  child.once('error',e=>{clearInterval(timer);reject(e);});
  child.once('close',code=>{
   clearInterval(timer);
   if(failure||code!==0)reject(failure||Error(Buffer.concat(errors).toString()||'decode failed'));
   else resolve({buffer:Buffer.concat(output),wallMs:Math.round(performance.now()-started),peak,free});
  });
 });
}
function tone(buffer,center,hz){
 let real=0,imag=0;
 // 0.2 s contains an integer number of periods of every 10 Hz-spaced
 // stimulus and comparison tone; no rectangular-window leakage between them.
 const begin=Math.round((center-.1)*48000),end=begin+9600;
 for(let i=begin;i<end;i++){
   const value=buffer.readInt16LE(i*2),angle=2*Math.PI*hz*(i-begin)/48000;
   real+=value*Math.cos(angle);imag+=value*Math.sin(angle);
 }
 return Math.hypot(real,imag)/4800;
}
function verifyPresentationTicks(video, rows, frames){
 const [numerator,denominator]=video.time_base.split('/').map(Number);
 const tick=denominator/(numerator*30);
 assert.ok(Number.isSafeInteger(tick)&&tick>0,'expected exact 30fps integer PTS tick size');
 assert.equal(rows.length,frames);
 const seen=new Uint8Array(frames);
 for(const [pts,duration] of rows){
  const i=Number(pts)/tick;
  assert.ok(Number.isSafeInteger(i)&&i>=0&&i<frames&&!seen[i]&&Number(duration)===tick,
    JSON.stringify({pts,duration,frame:i,tick}));
  seen[i]=1;
 }
}
async function verifyLongOutput(file){
 gate('verification',{file});
 const info=JSON.parse(cmd(fp,['-v','error','-show_streams','-of','json',file])).streams;
 const v=info.find(s=>s.codec_type==='video'),a=info.find(s=>s.codec_type==='audio');
 assert.deepEqual([v.codec_name,v.width,v.height,v.avg_frame_rate,Number(v.nb_frames),Number(v.duration),a.codec_name],
  ['hevc',3840,2160,'30/1',LONG.frameCount,LONG.seconds,'aac']);
 if(full){
  const ticks=cmd(fp,['-v','error','-select_streams','v:0','-show_packets','-show_entries','packet=pts,duration',
    '-of','json',file]);
  verifyPresentationTicks(v,JSON.parse(ticks).packets.map(p=>[p.pts,p.duration]),LONG.frameCount);
  phase('full_timestamps',{exactVideoPresentationTicks:LONG.frameCount,fps:30});
 }
 // Decode once, downsample neither timeline cadence nor sample coverage.
 // The center of every native decoded frame gives a distinctive 2×2 patch.
 const video=await monitoredDecode(file,['-v','error','-nostdin','-xerror','-threads','2','-hwaccel','videotoolbox','-i',file,'-an',
    '-filter_threads','1','-vf','crop=2:2:1920:1080,format=rgb24','-fps_mode','passthrough','-f','rawvideo','-'],LONG.frameCount*12);
 assert.equal(video.buffer.length,LONG.frameCount*12);
 for(let i=0;i<LONG.frameCount;i++){
  const [r,g,b]=video.buffer.subarray(i*12,i*12+3),red=(LONG.firstClip+Math.floor(i/360))%2===0;
  assert.ok(g<25&&(red?r>220&&b<25:b>220&&r<25),JSON.stringify({frame:i,r,g,b,red}));
 }
 const {audio,signals}=await verifyLongAudio(file);
 phase('long_verify',{seconds:LONG.seconds,frames:video.buffer.length/12,cutBoundaries:LONG.segments-1,audioWindows:LONG.segments*3,signals,
  audioSamples:audio.buffer.length/2,videoDecodeMs:video.wallMs,audioDecodeMs:audio.wallMs,decodePeakMiB:Math.max(video.peak,audio.peak),
  minDecodeFreePercent:Math.min(video.free,audio.free)});
}
async function verifyLongAudio(file){
 const audio=await monitoredDecode(file,['-v','error','-nostdin','-xerror','-i',file,'-vn','-ac','1','-ar','48000','-f','s16le','-'],LONG.seconds*2*48000+8192);
 assert.ok(Math.abs(audio.buffer.length/2-48000*LONG.seconds)<=1024);
 const signals=[];
 for(let index=0;index<LONG.segments;index++){
  const hz=250+10*(LONG.firstClip+index);
  for(const offset of [.5,6,11.5]){
   const t=index*12+offset,expected=tone(audio.buffer,t,hz);
   const wrong=Math.max(tone(audio.buffer,t,hz-10),tone(audio.buffer,t,hz+10));
   assert.ok(expected>500&&expected>8*wrong,JSON.stringify({index,t,hz,expected,wrong}));
  }
  signals.push(hz);
 }
 return {audio,signals};
}
module.exports={verifyLongOutput,verifyLongAudio,verifyPresentationTicks,tone};
async function runBenchmark(){
 process.env.CUT_STUDIO_QA_LOOPBACK_ONLY = '1';
 if(long&&!full)phase('long_precheck',gate('before fixtures',{starting:true}));
 const c = await launch({isolatedServerTemp:long}), p = c.page, hosts = {chip: sys('machdep.cpu.brand_string'), memoryGiB: Number(sys('hw.memsize')) / 1024 ** 3};
 const responseErrors = [], sample = resources;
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
   if(full)gate('media import '+i);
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
   if(full&&i%10===0)gate('place clips '+i);
   await seek(i*clipSeconds);
   const id = await p.$$eval('.asset-card',(cards,name)=>cards.find(e=>e.querySelector('.asset-name')?.textContent===name)?.dataset.assetId,name);
   assert.ok(id, name);
   const button='.asset-card[data-asset-id="'+id+'"] .asset-add';
   await p.$eval(button,e=>e.click());
  }
  assert.equal(await p.$$eval('.tl-clip[data-kind=video]',e=>e.length),50,JSON.stringify({errors:c.errors,status:await p.$eval('#project-status',e=>e.textContent)}));
  const saveRequest=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');
  const saved=await saveRequest;
  assert.equal(saved.status(),200);assert.equal(JSON.parse(saved.request().postData()).clips.length,50);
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
  const cut=late?300:12;
  if(long){
   phase('long_pre_render',gate('before submit',{starting:true}));
   await p.click('#export-format-open');await p.click('input[name=format][value="hevc"]');
   await p.select('#export-encode-acceleration','preferHardware');
   await p.click('#export-format-form button[type=submit]');
  }
  if(!full){
   await seek(long?LONG.start:cut-8/30);
   await p.click('#sequence-marks');await p.click('#range-in');await p.click('#marks-close');
   await seek(long?LONG.start+LONG.seconds:cut+7/30);
   await p.click('#sequence-marks');await p.click('#range-out');
  }
  const route=full?'/api/render':'/api/render-range';
  if(full)gate('immediately before full export',{starting:true});
  const submitted=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname===route,{timeout:10000});
  start=performance.now();
  await p.click(full?'#project-export':'#range-export');
  const response=await submitted;assert.equal(response.status(),202,await response.text());
  const {id}=await response.json();pendingRender=id;
  if(long){
   let state, bucket=-1;
   const deadline=start+LONG.renderMs;
   while(performance.now()<deadline){
    const live=gate('render',{serverTemp:c.serverTemp});
    state=await fetch(c.info+'api/render/'+id,{signal:AbortSignal.timeout(4000)}).then(r=>r.json());
    assert.notEqual(state.state,'failed',JSON.stringify(state));
    assert.notEqual(state.state,'cancelled',JSON.stringify(state));
    const nextBucket=Math.floor(Number(state.percent||0)/10);
    if(nextBucket!==bucket){bucket=nextBucket;phase('long_progress',{percent:state.percent,...live});}
    if(state.state==='complete')break;
    await sleep(full?1000:1500);
   }
   assert.equal(state?.state,'complete','bounded 4K render timed out');
   pendingRender=null;
   assert.deepEqual([state.renderFormat,state.encoderPath,state.encoderCodec],['hevc','videotoolbox-nosw','hevc_videotoolbox']);
   assert.equal(state.rangePrefixSkippedFrames,full?undefined:8280);
   await p.waitForSelector('#export-link:not([hidden])',{timeout:10000});
   assert.equal(await p.$eval('#export-link',e=>e.download),state.filename);
   const file=path.join(c.store,'exports',state.filename);
   gate('after render',{file});
   phase('long_render',{wallMs:Math.round(performance.now()-start),bytes:fs.statSync(file).size,
    seconds:LONG.seconds,skippedFrames:state.rangePrefixSkippedFrames??0,
    encoderPath:state.encoderPath,encoderCodec:state.encoderCodec,renderFormat:state.renderFormat});
   await verifyLongOutput(file);
  }else{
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
  }
  phase('result',{minSystemFreePercent:Math.min(...measurements.map(x=>x.freePercent)),
   peakProcessTreeRssMiB:Math.max(...measurements.map(x=>x.treeRssMiB)),sampleCount:measurements.length,
   observedBrowserErrors:c.errors.length,observedHttpApiErrors:responseErrors.length,maxSampledDecoderDrops:maxDropped,sampledDecodedFrames:maxTotal});
  assert.deepEqual(c.errors,[]);
  assert.deepEqual(responseErrors,[]);
  if(long)phase('qa03_complete',{full,seconds:LONG.seconds,sources:count});
 } finally {
  clearInterval(timer);
  if (pendingRender) {
   try {
    const r=await fetch(c.info+'api/render-cancel', {method:'POST',headers:{'Content-Type':'application/json','X-Cut-Studio':'local'},
     body: JSON.stringify({id:pendingRender}),signal:AbortSignal.timeout(4000)});
    if(!r.ok)throw Error('isolated cancellation response '+r.status);
   } catch (error) {
    console.error('Could not cancel through isolated API:',error.message);
    if(long)for(const p of processTable()){
     if(p.ppid===c.serverPid&&['ffmpeg','ffprobe'].includes(p.name))try{process.kill(p.pid,'SIGKILL');}catch(e){if(e.code!=='ESRCH')throw e;}
    }
   }
  }
  await c.cleanup();
 }
}
if(require.main===module)(async()=>{
 if(!full)return runBenchmark();
 for(const signal of ['SIGINT','SIGTERM'])process.once(signal,()=>{stopSignal=signal;});
 if(fullCheck)guard.readReadiness();
 const lease=fullCheck?null:guard.acquire();
 let complete=false;
 try{
  await guard.onlyWhenQuiet({
   sample:i=>gate('quiet sample '+(i+1),{starting:true}),wait:sleep,
   work:async reports=>{
    phase('full_ready',{observations:reports,checkOnly:fullCheck,retryScheduled:false});
    if(!fullCheck)await runBenchmark();
   },
  });
  complete=true;
 }finally{lease?.release({deferred:!complete});}
})().catch(error => {
 if(error instanceof guard.Deferred){console.log(JSON.stringify(error.report()));process.exitCode=75;}
 else {console.error(error);process.exitCode=1;}
});
