'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const FS=48000, DELAY=14400, FRAMES=FS*4;
let rng=173365;
const next=()=>{rng=(Math.imul(rng,1664525)+1013904223)>>>0;return rng/2**32;};
const envelope=Array.from({length:400},(_,i)=>(i%7===0?.08:(.04+next()*.58)));
const ref=(k)=>k<0||k>=FRAMES?0:Math.sin(2*Math.PI*400*k/FS)*envelope[Math.floor(k/480)];
function wave(delay,silent){
 const file=Buffer.alloc(44+FRAMES*2);
 file.write('RIFF');file.writeUInt32LE(file.length-8,4);file.write('WAVEfmt ',8);file.writeUInt32LE(16,16);
 file.writeUInt16LE(1,20);file.writeUInt16LE(1,22);file.writeUInt32LE(FS,24);
 file.writeUInt32LE(2*FS,28);file.writeUInt16LE(2,32);file.writeUInt16LE(16,34);
 file.write('data',36);file.writeUInt32LE(FRAMES*2,40);
 for(let i=0;i<FRAMES;i++)file.writeInt16LE(silent?0:Math.round(32767*ref(i-delay)),44+i*2);
 return file;
}
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const run=args=>execFileSync(ff,['-nostdin','-v','error',...args],{timeout:12000,maxBuffer:4*1024*1024});
  const source=[[0,'red',false],[DELAY,'blue',false],[0,'gray',true]].map(([delay,color,silent],i)=>{
   const file=path.join(c.store,'private-recording-'+i+'.mp4'),audio=path.join(c.store,'fixture-'+i+'.wav');
   fs.writeFileSync(audio,wave(delay,silent));
   const pattern='color='+color+':s=160x90:r=30:d=4'+(i===1?",drawbox=x=0:y=0:w=iw:h=ih:color=cyan:t=fill:enable='gte(t,1.4)'":'');
   run(['-f','lavfi','-i',pattern,'-i',audio,'-c:v','libx264','-threads','1','-preset','ultrafast','-pix_fmt','yuv420p','-c:a','aac','-b:a','128k',file]);
   return file;
  });
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.click('#project-new');await p.type('#new-project-form [name=name]','Independent audio alignment');
  await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(...source);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===3);
  const ids=await p.$$eval('.asset-card',cards=>Object.fromEntries(cards.map(card=>[card.querySelector('.asset-name').textContent,card.dataset.assetId])));
  const [a,b,silent]=source.map(f=>ids[path.basename(f)]);
  const save=async()=>{
   const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.request().method()==='POST');
   await p.click('#project-save');assert.ok((await response).ok());
  };
  await save();
  const folder=path.join(c.store,'projects'),name=fs.readdirSync(folder).find(n=>JSON.parse(fs.readFileSync(path.join(folder,n))).name==='Independent audio alignment');
  for(const sub of ['projects','media'])fs.chmodSync(path.join(c.store,sub),0o700);
  const projectFile=path.join(folder,name),before=fs.readFileSync(projectFile),draft=JSON.parse(before);
  const files=[a,b,silent].map(id=>path.join(c.store,'media',id+'.mp4')),originals=files.map(f=>fs.readFileSync(f));
  const tool=(angle,...failure)=>JSON.parse(execFileSync(py,['-B','qa/test_mcp_multicam_audio_sync_bridge.py',c.store,draft.id,a,angle,...failure],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:40000}));
  const result=tool(b);
  assert.deepEqual(result.offsetFrames,[0,9]);assert.equal(result.fps,30);assert.ok(result.confidence>.90);
  assert.equal(tool(silent,'MULTICAM_AUDIO_SYNC_SILENCE'),null);
  assert.deepEqual(fs.readFileSync(projectFile),before);
  assert.deepEqual(files.map(f=>fs.readFileSync(f)),originals);
  const set=(selector,value,event='change')=>p.$eval(selector,(el,v,t)=>{el.value=v;el.dispatchEvent(new Event(t,{bubbles:true}));},value,event);
  await p.click('#multicam-launch');
  await p.select('#multicam-source-0',a);await p.select('#multicam-source-1',b);
  const native=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/multicam/audio-sync'&&r.request().method()==='POST');
  await p.click('#multicam-sync');const reply=await (await native).json();
  assert.equal(reply.ok,true,JSON.stringify(reply));
  await p.waitForFunction(()=>document.querySelector('#multicam-status').textContent.includes('맞췄어요'));
  const uiOffsets=await p.$$eval('[id^="multicam-offset-"]',fields=>fields.map(f=>Math.round(Number(f.value)*30)));
  assert.deepEqual(uiOffsets,result.offsetFrames);assert.equal(reply.confidence[0],result.confidence);
  assert.deepEqual(reply.offsets,[0,DELAY/FS]);
  await set('#multicam-start','0');await set('#multicam-end','2.4');
  await set('#multicam-scrub','36','input');await p.click('#multicam-cut-1');await p.click('#multicam-apply');
  await p.waitForFunction(()=>!document.querySelector('#multicam-dialog')&&document.querySelectorAll('.tl-clip').length===2);
  await save();
  const after=JSON.parse(fs.readFileSync(projectFile));
  assert.deepEqual(after.clips.map(c=>c.sourceIn),[0,1.5]);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:25000});
  const out=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const video=run(['-i',out,'-an','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','pipe:1']);
  assert.equal(video.length,72*12);
  const red=[...video.subarray(32*12,32*12+3)],cyan=[...video.subarray(37*12,37*12+3)];
  assert.ok(red[0]>220&&red[1]<30&&cyan[0]<30&&cyan[1]>200&&cyan[2]>210,JSON.stringify([red,cyan]));
  const pcm=run(['-i',out,'-vn','-ac','1','-ar','48000','-f','f32le','pipe:1']);
  function compare(lo,hi,relativeClock){
   let xx=0,yy=0,xy=0;
   for(let i=lo;i<hi;i++){
    const actual=pcm.readFloatLE(i*4),expected=ref(i+relativeClock);
    xx+=actual*actual;yy+=expected*expected;xy+=actual*expected;
   }
   return xy/Math.sqrt(xx*yy);
  }
  for(const [lo,hi] of [[4800,52800],[62400,105600]]){
   assert.ok(compare(lo,hi,0)>.98 && compare(lo,hi,-DELAY)<.90,JSON.stringify([lo,hi,compare(lo,hi,0),compare(lo,hi,-DELAY)]));
  }
  assert.deepEqual(files.map(f=>fs.readFileSync(f)),originals);assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({result,decodedVideoFrames:video.length/12,outputSharedSignalCorrelation:[compare(4800,52800,0),compare(62400,105600,0)]}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
