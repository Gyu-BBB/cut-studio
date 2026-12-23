'use strict';
// Explicit opt-in, not part of the normal test suite. No acquisition/download.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {execFileSync,spawn}=require('node:child_process'),{createHash}=require('node:crypto'),{performance}=require('node:perf_hooks');
const guard=require('./full_4k_resource_gate.cjs');
const HASH='2d6f2319d2de9eeaeec3f0b2bb8bb605baf4d5a33e437ad1174eb5bb12ac6ead',SIZE=750139657;
const FPS=30,SECONDS=315,FRAMES=FPS*SECONDS,FRAME_BYTES=576;
const BOUNDS={freeStart:65,freeMin:45,rssMax:4500,bytesMax:768*1024**2};
const FF='/opt/homebrew/bin/ffmpeg',FP='/opt/homebrew/bin/ffprobe';
const CUTS=Object.freeze([[0,450,2400],[2400,6557,2400],[4800,3600,2400],[7200,10200,2250]].map(([start,sourceIn,duration])=>Object.freeze({start:start/FPS,sourceIn:sourceIn/FPS,duration:duration/FPS})));
const windows=()=>CUTS.flatMap((c,i)=>[
 {clip:i,programFrame:c.start*FPS,sourceFrame:Math.round(c.sourceIn*FPS)},
 {clip:i,programFrame:(c.start+c.duration)*FPS-8,sourceFrame:Math.round((c.sourceIn+c.duration)*FPS)-8}]);
const audioWindows=()=>CUTS.flatMap((c,i)=>[0,c.duration-1].map(offset=>({clip:i,programStart:c.start+offset,sourceStart:c.sourceIn+offset})));
function clockIndex(clock,t){let lo=0,hi=clock.length;while(lo<hi){const mid=(lo+hi)>>1;if(clock[mid]<=t+1e-8)lo=mid+1;else hi=mid;}return lo-1;}
function mse(a,b){assert.equal(a.length,b.length);let sum=0;for(let i=0;i<a.length;i++)sum+=(a[i]-b[i])**2;return sum/a.length;}
function corr(a,b,max=3200){
 const n=Math.min(a.length,b.length)/4,guard=max+1024;assert.ok(n>2*guard);
 let best={corr:-2,lag:null};
 for(let lag=-max;lag<=max;lag+=4){let ab=0,aa=0,bb=0;for(let i=guard;i<n-guard;i+=8){
  const x=a.readFloatLE(i*4),y=b.readFloatLE((i+lag)*4);ab+=x*y;aa+=x*x;bb+=y*y;
 }const v=ab/Math.sqrt(aa*bb);if(v>best.corr)best={corr:v,lag};}
 return best;
}
const sleep=ms=>new Promise(r=>setTimeout(r,ms)), log=(phase,data)=>console.log(JSON.stringify({phase,...data}));
const cmd=(exe,args)=>execFileSync(exe,args,{timeout:5000,maxBuffer:2*1024*1024,encoding:'utf8'});
function processes(){return cmd('/bin/ps',['-axo','pid=,ppid=,rss=,pcpu=,comm=']).trim().split('\n').map(s=>{
 const [pid,ppid,rss,pcpu,...name]=s.trim().split(/\s+/);return {pid:+pid,ppid:+ppid,rss:+rss,pcpu:+pcpu,name:path.basename(name.join(' '))};
});}
function tree(rows,root=process.pid){const seen=new Set([root]);let n=0;while(seen.size!==n){n=seen.size;for(const p of rows)if(seen.has(p.ppid))seen.add(p.pid);}return seen;}
function bytesAt(dir){let n=0;if(!dir||!fs.existsSync(dir))return n;for(const e of fs.readdirSync(dir,{withFileTypes:true})){
 const p=path.join(dir,e.name);try{if(e.isDirectory())n+=bytesAt(p);else if(e.isFile())n+=fs.statSync(p).size;}catch(e){if(e.code!=='ENOENT')throw e;}
}return n;}
let stopping=false, app=null, pending=null;
function gate(stage,starting=false){
 if(stopping)throw new guard.Deferred(stage,['interrupted']);
 let r;
 try{
  const rows=processes(),ids=tree(rows),df=fs.statfsSync(os.tmpdir()),hid=cmd('/usr/sbin/ioreg',['-r','-c','IOHIDSystem','-d','1']);
  const otherCpu=Math.round(rows.reduce((n,p)=>n+(!ids.has(p.pid)?p.pcpu:0),0));
  r={freePercent:+cmd('/usr/bin/memory_pressure',['-Q']).match(/System-wide memory free percentage: (\d+)%/)?.[1],
   treeRssMiB:Math.ceil(rows.reduce((n,p)=>n+(ids.has(p.pid)?p.rss:0),0)/1024),
   otherCpu,otherCpuBreakdown:guard.outsideCpuBreakdown(rows,ids,otherCpu),
   otherFfmpeg:rows.filter(p=>!ids.has(p.pid)&&['ffmpeg','ffprobe'].includes(p.name)).map(()=> 'media-worker'),
   idleSeconds:Number(hid.match(/"HIDIdleTime"\s*=\s*(\d+)/)?.[1])/1e9,
   diskFreeGiB:Math.floor(df.bsize*df.bavail/(1024**3)),nice:+cmd('/bin/ps',['-o','nice=','-p',String(process.pid)]).trim(),
   bytes:app?bytesAt(path.join(app.store,'tmp'))+bytesAt(path.join(app.store,'exports')):0};
 }catch{throw new guard.Deferred(stage,['telemetry-unavailable']);}
 if(r.diskFreeGiB<6)throw new guard.Deferred(stage,['six-gib-scratch-required'],r);
 return guard.checkFull(stage,r,BOUNDS,starting);
}
async function monitored(exe,args,{stage,maxBytes=8*1024**2,timeout=60_000}={}){
 gate(stage);return new Promise((resolve,reject)=>{
  const child=spawn(exe,args,{stdio:['ignore','pipe','pipe']}),out=[],err=[];let count=0,errBytes=0,failure=null;
  const start=performance.now(),stop=e=>{failure??=e;child.kill('SIGKILL');};
  const timer=setInterval(()=>{try{gate(stage);if(performance.now()-start>timeout)throw new guard.Deferred(stage,['timeout']);}catch(e){stop(e);}},1000);
  child.stdout.on('data',b=>{count+=b.length;if(count>maxBytes)stop(Error('bounded stdout exceeded'));else out.push(b);});
  child.stderr.on('data',b=>{errBytes+=b.length;if(errBytes<=65536)err.push(b);});
  child.once('error',e=>{clearInterval(timer);reject(e);});
  child.once('close',code=>{clearInterval(timer);if(failure||code!==0)reject(failure||Error(Buffer.concat(err).toString()||stage+' failed'));else resolve(Buffer.concat(out));});
 });
}
async function sha(file){const h=createHash('sha256');let n=0;for await(const b of fs.createReadStream(file,{highWaterMark:1024**2})){
 h.update(b);n+=b.length;if(n%(32*1024**2)===0)gate('source-hash');
}return h.digest('hex');}
const post=async(route,body)=>fetch(app.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(body),signal:AbortSignal.timeout(15000)});
const readClock=async f=>JSON.parse(await monitored(process.env.PYTHON||'python3',['-B',path.join(__dirname,'..','mp4_source_clock.py'),f],{stage:'independent-clock',maxBytes:2*1024**2,timeout:15000}));
const decode=async(file,seek,duration,frames=null)=>monitored(FF,['-nostdin','-v','error','-xerror','-threads','1','-ss',String(seek),'-i',file,
 ...(frames===null?['-t',String(duration)]:['-frames:v',String(frames)]),'-an','-filter_threads','1','-vf','scale=32:18:flags=area','-pix_fmt','gray','-fps_mode','passthrough','-f','rawvideo','-'],{stage:'video-window',timeout:30000});
const pcm=(file,seek)=>monitored(FF,['-nostdin','-v','error','-xerror','-threads','1','-ss',String(seek),'-i',file,'-t','1','-vn','-ac','1','-ar','48000','-c:a','pcm_f32le','-f','f32le','-'],{stage:'audio-window',timeout:30000});
function frameList(buf){assert.equal(buf.length%FRAME_BYTES,0);return Array.from({length:buf.length/FRAME_BYTES},(_,i)=>buf.subarray(i*FRAME_BYTES,(i+1)*FRAME_BYTES));}
function matchFrame(clock,sourceFrame,ref,base,actual){
 const time=sourceFrame/FPS,idx=clockIndex(clock,time),q=idx-base;
 assert.ok(q>=0&&q<ref.length);
 let near=[];for(let k=Math.max(0,q-4);k<=Math.min(ref.length-1,q+4);k++)near.push({idx:base+k,mse:mse(actual,ref[k])});
 near.sort((a,b)=>a.mse-b.mse);
 const expected=near.find(x=>x.idx===idx),best=near[0];
 return {expectedIndex:idx,bestIndex:best.idx,expectedMse:expected.mse,bestMse:best.mse,
  sourceTimeError:Math.abs(clock[best.idx]-clock[idx]),signedSourceTimeError:clock[best.idx]-clock[idx]};
}
async function checkOutput(input,out,clock){
 const outputClock=await readClock(out),v=outputClock.tracks.find(t=>t.handler==='vide'),a=outputClock.tracks.find(t=>t.handler==='soun');
 assert.equal(v.presentationSamples,FRAMES);assert.equal(v.decodeSamples,FRAMES);
 for(let i=0;i<FRAMES;i++)assert.ok(Math.abs(v.pts[i]-i/FPS)<1e-6,'noncontinuous output timestamp at '+i);
 assert.ok(Math.abs(outputClock.movieDuration/outputClock.movieTimescale-SECONDS)<=1/FPS);
 const info=JSON.parse(await monitored(FP,['-v','error','-show_streams','-of','json',out],{stage:'output-streams'})).streams;
 const pv=info.find(s=>s.codec_type==='video'),pa=info.find(s=>s.codec_type==='audio');
 assert.deepEqual([pv.codec_name,pv.width,pv.height,pv.avg_frame_rate,pa.codec_name],['h264',1280,720,'30/1','aac']);
 assert.ok(Math.abs(+pa.duration-SECONDS)<=1/FPS&&Math.abs(+pa.start_time)<=1/FPS);
 assert.ok(a.presentationSamples>0);
 const video=[];
 // Six cut sides plus start/end; add two independently known VFR-gap interior windows.
 const interior=[{clip:0,programFrame:1641-450,sourceFrame:1641},{clip:3,programFrame:7200+11473-10200,sourceFrame:11473}];
 for(const w of [...windows(),...interior]){
  const src=w.sourceFrame/FPS,near=Math.floor(src)-1,base=clock.findIndex(t=>t>=near-1e-7);
  assert.ok(base>=0);
  const ref=frameList(await decode(input,near,3)),actual=frameList(await decode(out,w.programFrame/FPS,null,8));
  assert.equal(actual.length,8);
  const matches=actual.map((f,i)=>matchFrame(clock,w.sourceFrame+i,ref,base,f));
  for(const m of matches){assert.ok(m.expectedMse<=8&&m.sourceTimeError<=1/FPS+1e-7,JSON.stringify(m));}
  video.push({programFrame:w.programFrame,sourceFrame:w.sourceFrame,matches});log('video-window',video.at(-1));
 }
 const audio=[];
 for(const w of audioWindows()){
  const reference=await pcm(input,w.sourceStart),actual=await pcm(out,w.programStart);
  assert.equal(reference.length,48000*4);assert.equal(actual.length,48000*4);
  const signal=corr(reference,actual);
  assert.ok(signal.corr>.95&&Math.abs(signal.lag)<=1600,JSON.stringify({w,signal}));
  audio.push({...w,...signal});log('audio-window',audio.at(-1));
 }
 // PCM lag >0 means audio is delayed; a later matched source picture
 // means picture is advanced. Their relative error therefore adds.
 const edgeAvErrors=video.slice(0,8).flatMap((w,i)=>w.matches.map(m=>Math.abs(audio[i].lag/48000+m.signedSourceTimeError)));
 assert.ok(Math.max(...edgeAvErrors)<=1/FPS+1e-7,'relative A/V error exceeds one frame');
 return {videoWindows:video.length,audioWindows:audio.length,exactVideoPts:FRAMES,maxEdgeAvErrorSeconds:Math.max(...edgeAvErrors),
  maxSourceVideoErrorSeconds:Math.max(...video.flatMap(w=>w.matches.map(m=>m.sourceTimeError))),
  maxPcmLagSamples:Math.max(...audio.map(w=>Math.abs(w.lag))),minPcmCorrelation:Math.min(...audio.map(w=>w.corr))};
}
async function full(input){
 process.env.CUT_STUDIO_QA_LOOPBACK_ONLY='1';process.env.CUT_STUDIO_QA_PARALLEL_SEATBELT='1';
 const {launch}=require('./test_audio_meter_browser.cjs');
 assert.equal(await sha(input),HASH);const md=await readClock(input);
 const v=md.tracks.find(t=>t.handler==='vide'),a=md.tracks.find(t=>t.handler==='soun');
 assert.deepEqual([md.movieTimescale,md.movieDuration,v.mediaTimescale,v.decodeSamples,v.gapTimes.length,a.decodeSamples],[720000,310125888,90000,12731,7,20188]);
 assert.deepEqual(v.edits,[[21600,-1],[310104288,0]]);
 app=await launch();
 try{
  gate('isolated-launch');assert.ok(app.emptyStart);
  const raw=await monitored('/usr/bin/curl',['-fsS','--max-time','100','-X','POST','-H','X-Cut-Studio: local',
   '-H','Content-Type: application/octet-stream','-H','X-Filename: EA1-0019.mp4','--data-binary','@'+input,app.info+'api/assets'],
   {stage:'source-import',timeout:110000,maxBytes:65536});
  const {asset}=JSON.parse(raw);assert.deepEqual([asset.width,asset.height,asset.hasAudio,!!asset.previewUrl],[1920,1080,true,false]);
  const imported=path.join(app.store,'media',asset.id+'.mp4');assert.equal(fs.statSync(imported).size,SIZE);assert.equal(await sha(imported),HASH);
  const project={id:'med10-continuous',name:'MED10 continuous external VFR',version:1,width:1280,height:720,fps:FPS,
   assets:[asset],tracks:[{id:'v',name:'V',type:'visual'}],clips:CUTS.map((c,i)=>({id:'cut'+i,kind:'video',trackId:'v',assetId:asset.id,...c}))};
  const saved=await post('save',project);assert.ok(saved.ok);
  await app.page.goto(app.info,{waitUntil:'domcontentloaded'});
  await app.page.evaluate(id=>localStorage.setItem('cutStudioLast',id),project.id);await app.page.reload({waitUntil:'domcontentloaded'});
  await app.page.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind="video"]').length===4,{timeout:12000});
  gate('render-submit');const submitted=await post('render',{...project,exportFormat:'mp4'});assert.ok(submitted.ok);
  const job=await submitted.json();assert.match(job.id,/^[A-Za-z0-9_-]{1,64}$/);pending=job.id;
  const start=performance.now();let state,last=-1;
  for(;;){
   gate('continuous-render');if(performance.now()-start>20*60_000)throw new guard.Deferred('continuous-render',['timeout']);
   state=await fetch(app.info+'api/render/'+pending,{signal:AbortSignal.timeout(4000)}).then(r=>r.json());
   if(state.percent!==last){last=state.percent;log('continuous-render',{percent:last});}
   if(['complete','failed','cancelled'].includes(state.state))break;await sleep(1000);
  }
  assert.equal(state.state,'complete',JSON.stringify(state));pending=null;
  assert.equal(path.basename(state.filename),state.filename);
  const out=path.join(app.store,'exports',state.filename);gate('verification');
  const result=await checkOutput(input,out,v.pts);
  assert.equal(await sha(input),HASH);assert.deepEqual(app.errors,[]);
  log('continuous-med10-evidence',{...result,seconds:SECONDS,cuts:CUTS.length,sourceBytesVerified:true,
    continuousExport:true,physicalCaptureSyncVerified:false,fullProgramDecodeVerified:false,independentSourceClock:true});
 }finally{
  if(pending){try{const r=await post('render-cancel',{id:pending});assert.ok(r.ok);}catch{
   const rows=processes(),ids=tree(rows,app.serverPid);
   for(const p of rows)if(ids.has(p.pid)&&['ffmpeg','ffprobe'].includes(p.name))try{process.kill(p.pid,'SIGKILL');}catch(e){if(e.code!=='ESRCH')throw e;}
  }}
  await app.cleanup();app=null;
 }
}
module.exports={CUTS,SECONDS,FRAMES,windows,audioWindows,clockIndex,matchFrame,corr};
if(require.main===module)(async()=>{
 const cli=process.argv.slice(2);
 if(cli.length===1&&cli[0]==='--plan'){
  log('plan',{seconds:SECONDS,frames:FRAMES,cuts:CUTS,videoWindows:windows(),audioWindows:audioWindows(),bounds:BOUNDS,noRender:true});return;
 }
 assert.equal(cli.length,2);assert.equal(cli[0],'--full');assert.ok(path.isAbsolute(cli[1]));
 const st=fs.lstatSync(cli[1]);assert.ok(st.isFile()&&!st.isSymbolicLink()&&st.size===SIZE);
 assert.ok(!process.env.CUT_STUDIO_QA_OFFLINE_MEDIA_BIN&&!process.env.CUT_STUDIO_QA_RELOCATED_ROOT);
 assert.equal(cmd('/usr/sbin/sysctl',['-n','machdep.cpu.brand_string']).trim(),'Apple M1');
 assert.equal(+cmd('/usr/sbin/sysctl',['-n','hw.memsize']),16*1024**3);
 for(const s of ['SIGINT','SIGTERM'])process.once(s,()=>{stopping=true;});
 const lease=guard.acquire();let complete=false;
 try{await guard.onlyWhenQuiet({sample:i=>gate('quiet-'+i,true),wait:sleep,work:()=>full(cli[1])});complete=true;}
 finally{lease.release({deferred:!complete});}
})().catch(e=>{if(e instanceof guard.Deferred){log('med10-deferred',{...e.report(),phase:'med10-deferred'});process.exitCode=75;}else{console.error(e);process.exitCode=1;}});
