const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=args=>execFileSync(ff,['-v','error','-nostdin',...args],{timeout:13000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const source=path.join(c.store,'private-synthetic-retime.mp4');
  run(['-f','lavfi','-i','color=red:s=160x90:r=30:d=0.8','-f','lavfi','-i','color=cyan:s=160x90:r=30:d=1.7',
   '-f','lavfi','-i','sine=frequency=770:sample_rate=48000:duration=2.5','-filter_complex',
   '[0:v][1:v]concat=n=2:v=1:a=0[v]','-map','[v]','-map','2:a','-threads','1','-c:v','libx264',
   '-pix_fmt','yuv420p','-c:a','aac','-ac','2',source]);
  async function post(endpoint,body,file){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
    body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const asset=(await post('assets',fs.readFileSync(source),path.basename(source))).asset;
  assert.deepEqual(asset.reverseSource,{fps:30,frames:75});
  const project={id:'native-cross-track-proof',version:1,name:'MCP Cross Track Native QA',width:1280,height:720,fps:30,
   assets:[asset],tracks:[{id:'v1',name:'From',type:'visual'},{id:'v2',name:'To',type:'visual'}],clips:[{id:'clip-video',kind:'video',trackId:'v1',
    assetId:asset.id,start:0,duration:1.1,sourceIn:.4}]};
  await post('save',project);
  const folder=path.join(c.store,'projects'),file=path.join(folder,project.id+'.cutstudio.json');
  fs.chmodSync(folder,0o700);const before=fs.readFileSync(file);
  async function open(id){
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=clip-video]',{visible:true});
  }
  const wire=execFileSync(py,['-B','qa/test_mcp_cross_track_move.py','--browser-bridge',c.store,project.id],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'});
  assert.ok(!wire.includes(c.store));
  assert.ok(!wire.includes(asset.id));
  const reply=JSON.parse(wire);
  const copyPath=path.join(folder,reply.projectId+'.cutstudio.json');
  const saved=JSON.parse(fs.readFileSync(copyPath)),expected=JSON.parse(before);
  expected.id=reply.projectId;
  expected.clips[0].trackId='v2';expected.clips[0].start=.3;
  assert.deepEqual(saved,expected);
  await open(reply.projectId);
  const selector='.tl-track[data-track-id=v2] .tl-clip[data-clip-id=clip-video]';
  await p.waitForSelector(selector,{visible:true});
  await p.click('#project-save');
  await p.waitForFunction(()=>!document.querySelector('#project-save').disabled);
  await open(reply.projectId);
  await p.waitForSelector(selector,{visible:true});
  const persisted=JSON.parse(fs.readFileSync(copyPath)).clips[0];
  assert.deepEqual([persisted.trackId,persisted.start,persisted.sourceIn,persisted.duration],['v2',.3,.4,1.1]);
  const prev=await p.$eval('#export-link',e=>e.getAttribute('href'));
  await p.click('#project-export');
  await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:24000},prev);
  const out=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const video=run(['-i',out,'-map','0:v:0','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','pipe:1']);
  const audio=run(['-i',out,'-map','0:a:0','-ac','1','-f','s16le','pipe:1']);
  assert.equal(video.length,42*3);
  const near=(n,target)=>assert.ok(video.subarray(n*3,n*3+3).every((x,i)=>Math.abs(x-target[i])<18),video.subarray(n*3,n*3+3));
  near(0,[0,0,0]);near(8,[0,0,0]);near(9,[255,0,0]);near(20,[255,0,0]);near(21,[0,255,255]);near(41,[0,255,255]);
  const peak=(a,b)=>{let m=0;for(let i=a;i<b;i++)m=Math.max(m,Math.abs(audio.readInt16LE(i*2)));return m;};
  assert.ok(peak(0,13200)<12);
  assert.ok(peak(17000,20000)>500);
  assert.deepEqual(fs.readFileSync(file),before);
  assert.deepEqual(c.errors,[]);
  console.log('PASS CUT-03 isolated Mac Chrome: cross-track copy save/reopen, exact black/red/cyan frame boundaries 9/21, retained audio after gap.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
