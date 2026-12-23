'use strict';
// Opt-in external camera-source proof. No downloads; explicit pinned local input.
const fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process'),assert=require('node:assert/strict');
const {createHash}=require('node:crypto');
assert.equal(process.argv.length,3,'Supply the explicitly acquired, pinned EA1-0019.mp4 local file');
assert.ok(path.isAbsolute(process.argv[2]),'Supply an absolute pathname');
const input=process.argv[2],st=fs.lstatSync(input);
const HASH='2d6f2319d2de9eeaeec3f0b2bb8bb605baf4d5a33e437ad1174eb5bb12ac6ead';
const SIZE=750139657;
assert.ok(st.isFile()&&!st.isSymbolicLink()&&st.size===SIZE);
assert.ok(!process.env.CUT_STUDIO_QA_OFFLINE_MEDIA_BIN&&!process.env.CUT_STUDIO_QA_RELOCATED_ROOT);
process.env.CUT_STUDIO_QA_LOOPBACK_ONLY='1';
process.env.CUT_STUDIO_QA_PARALLEL_SEATBELT='1';
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg';
let clock;
const sha=async file=>{const h=createHash('sha256');for await(const piece of fs.createReadStream(file))h.update(piece);return h.digest('hex');};
const expectedAt=t=>clock.findLastIndex(x=>x<=t+1e-8);
const post=(info,route,body)=>fetch(info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(body)});
const sumDiff=(a,b)=>{let d=0; for(let i=0;i<a.length;i++)d+=(a[i]-b[i])**2;return d/a.length;};
function ffRun(args,options={}){return execFileSync(ff,['-nostdin','-threads','1','-filter_threads','1',...args],{timeout:25000,maxBuffer:8*1024*1024,...options});}
const decode=(file,seek,duration)=>ffRun(['-v','error',...(seek===null?[]:['-ss',String(seek)]),'-i',file,'-t',String(duration),'-an','-vf','scale=32:18:flags=area','-pix_fmt','gray','-fps_mode','passthrough','-f','rawvideo','-']);
function audio(file,seek,duration){return ffRun(['-v','error',...(seek===null?[]:['-ss',String(seek)]),'-i',file,'-t',String(duration),'-vn','-ac','1','-ar','48000','-c:a','pcm_f32le','-f','f32le','-']);}
const framesOf=x=>{assert.equal(x.length%576,0);return Array.from({length:x.length/576},(_,i)=>x.subarray(i*576,(i+1)*576));};
function corr(a,b,max=1600){let best={corr:-2,lag:null};
 const n=Math.min(a.length,b.length)/4, guard=max+1024;
 for(let lag=-max;lag<=max;lag+=4){let ab=0,aa=0,bb=0;
 for(let i=guard;i<n-guard;i+=4){const x=a.readFloatLE(i*4),y=b.readFloatLE((i+lag)*4);ab+=x*y;aa+=x*x;bb+=y*y;}
 const v=ab/Math.sqrt(aa*bb);if(v>best.corr)best={corr:v,lag};
 }return best;
}
(async()=>{
 assert.equal(await sha(input),HASH,'Input must match the published source digest');
 const metadata=JSON.parse(execFileSync(process.env.PYTHON||'python3',['-B',path.join(__dirname,'..','mp4_source_clock.py'),input],{timeout:10000,maxBuffer:2000000}));
 const v=metadata.tracks.find(t=>t.handler==='vide'),a=metadata.tracks.find(t=>t.handler==='soun');
 assert.equal(metadata.movieTimescale,720000);assert.equal(metadata.movieDuration,310125888);
 assert.equal(v.mediaTimescale,90000);assert.equal(v.decodeSamples,12731);assert.equal(v.presentationSamples,12731);
 assert.deepEqual(v.edits,[[21600,-1],[310104288,0]]);assert.equal(v.gapTimes.length,7);
 assert.equal(a.mediaTimescale,48000);assert.equal(a.decodeSamples,20188);assert.equal(a.first,0);
 assert.deepEqual(a.decodePeriods,{'1024':20188});clock=v.pts;
 console.log(JSON.stringify({phase:'independent_timing',videoFrames:v.presentationSamples,initialVideoEditMs:30,audioPackets:a.decodeSamples,gaps:v.gapTimes}));
 const c=await launch(),p=c.page;
 try{
  // Stream native source into the isolated app's normal upload endpoint;
  // large CDP intercepted file upload is avoided; browser then opens the original.
  const raw=execFileSync('/usr/bin/curl',['-fsS','--max-time','70','-X','POST','-H','X-Cut-Studio: local',
   '-H','Content-Type: application/octet-stream','-H','X-Filename: EA1-0019.mp4','--data-binary','@'+input,c.info+'api/assets'],{timeout:80000,maxBuffer:65536});
  const {asset}=JSON.parse(raw);assert.equal(asset.width,1920);assert.equal(asset.height,1080);assert.equal(asset.hasAudio,true);assert.ok(!asset.previewUrl);
  console.log(JSON.stringify({phase:'import',duration:asset.duration,integerVfrSeek:asset.integerVfrSeek??false,originalClockPreview:asset.originalClockPreview??false,hasAudio:asset.hasAudio,previewDerivative:!!asset.previewUrl}));
  const imported=path.join(c.store,'media',asset.id+'.mp4');assert.equal(fs.statSync(imported).size,SIZE);
  assert.equal(await sha(imported),HASH);
  const stats=[];
  // three real gaps, spanning >327 seconds. 8-frame short render per gap.
  for(const at of [1641,6557,11473]){
   const id='real-'+at,start=at/30,n=8,duration=n/30;
   const project={id,name:id,version:1,width:1280,height:720,fps:30,assets:[asset],tracks:[{id:'v',name:'V',type:'visual'}],
    clips:[{id:'cut',kind:'video',trackId:'v',assetId:asset.id,start:0,sourceIn:start,duration}]};
   const save=await post(c.info,'save',project);assert.ok(save.ok,await save.clone().text());
   await p.goto(c.info,{waitUntil:'domcontentloaded'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'domcontentloaded'});
   await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{timeout:10000},id);
   await p.$eval('.asset-card[data-asset-id="'+asset.id+'"] .asset-info',e=>e.click());await p.waitForSelector('#source-overlay[open]');
   const t=(at+.05)/30;
   const shown=await p.$eval('#source-screen video',async(v,t)=>new Promise((resolve,reject)=>{
     const timer=setTimeout(()=>reject(Error('source frame unavailable')),5000);
     v.requestVideoFrameCallback((_,m)=>{clearTimeout(timer);resolve(m.mediaTime);});
     v.currentTime=t;
   }),t);
   await p.click('#source-close');await p.waitForFunction(()=>!document.querySelector('#source-overlay').open);
   const expected=clock[expectedAt(t)];
   const submit=await post(c.info,'render',{...project,exportFormat:'mp4'});
   assert.ok(submit.ok,await submit.clone().text());const job=await submit.json();
   let state;try{
    for(let i=0;i<150;i++){state=await fetch(c.info+'api/render/'+job.id,{signal:AbortSignal.timeout(4000)}).then(r=>r.json());if(['complete','failed'].includes(state.state))break;await new Promise(r=>setTimeout(r,200));}
   }finally{if(!['complete','failed'].includes(state?.state))await post(c.info,'render-cancel',{id:job.id});}
   console.log(JSON.stringify({phase:'job',at,state:state?.state,error:state?.error??null,shown,expected,offsetMs:1000*(shown-expected),adjustments:state?.heldFramePredecessorAdjustments??0}));
   assert.equal(state?.state,'complete',JSON.stringify(state));
   assert.ok(Math.abs(shown-expected)<0.000002,JSON.stringify({shown,expected}));
   const output=path.join(c.store,'exports',state.filename);
   const nearby=Math.floor(start)-1,span=3;
   const ref=framesOf(decode(input,nearby,span)),actual=framesOf(decode(output,null,1));
   // Independent clock map: ffmpeg accurate seek starts at first presented frame >= clock target.
   const baseIdx=clock.findIndex(x=>x>=nearby-1e-7);
   const matches=actual.map((a,i)=>{
     const idx=expectedAt(start+i/30), q=idx-baseIdx;
     let near=[];for(let k=Math.max(0,q-4);k<=Math.min(ref.length-1,q+4);k++)near.push({idx:baseIdx+k,mse:sumDiff(a,ref[k])});
     near.sort((x,y)=>x.mse-y.mse);
     return {expectedIndex:idx,bestIndex:near[0]?.idx,expectedMse:near.find(x=>x.idx===idx)?.mse,bestMse:near[0]?.mse};
   });
   assert.equal(actual.length,n);
   for(const match of matches){assert.equal(match.bestIndex,match.expectedIndex,JSON.stringify(match));assert.ok(match.expectedMse<=8,JSON.stringify(match));}
   const a=audio(input,start,duration),b=audio(output,null,duration);
   assert.equal(a.length,n*1600*4);assert.equal(b.length,n*1600*4);
   const correlation=corr(a,b);assert.ok(correlation.corr>.995&&correlation.lag===0,JSON.stringify(correlation));
   stats.push({start,shown,expected,expectedFrame:expectedAt(t),actualFrames:actual.length,matches,audioRefSamples:a.length/4,audioOutputSamples:b.length/4,audioCorrelation:correlation});
   console.log(JSON.stringify({phase:'compare',...stats.at(-1)}));
  }
  assert.deepEqual(c.errors,[]);
  assert.equal(stats.length,3);
  assert.ok(stats.at(-1).start-stats[0].start>=300);
  assert.equal(await sha(input),HASH);
  console.log(JSON.stringify({phase:'end',stats,sourceBytesVerified:true,sourceUnchanged:true,physicalContactGroundTruth:false,continuousFullRender:false}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
