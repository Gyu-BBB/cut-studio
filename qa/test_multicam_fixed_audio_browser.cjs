const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const python=process.env.CUT_STUDIO_MCP_QA_PYTHON;
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
function source(store,name,color,hz){
 const dest=path.join(store,name+(color?'.mp4':'.wav'));
 execFileSync(ff,['-v','error',...(color?['-f','lavfi','-i','color=c='+color+':s=96x64:r=30']:[]),
  '-f','lavfi','-i','sine=frequency='+hz+':sample_rate=48000','-t','1.6',
  ...(color?['-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac']:['-c:a','pcm_s16le']),dest]);
 return dest;
}
function tone(buffer,hz,a,b){
 let re=0,im=0;
 const lo=Math.round(a*48000),hi=Math.round(b*48000);
 for(let i=lo;i<hi;i++){const v=buffer.readFloatLE(i*4),phase=i*2*Math.PI*hz/48000;re+=Math.cos(phase)*v;im+=Math.sin(phase)*v;}
 return 2*Math.hypot(re,im)/(hi-lo);
}
(async()=>{
 const c=await launch(),p=c.page;
 try {
  const a=source(c.store,'Camera A','red',350),b=source(c.store,'Camera B','blue',550),rec=source(c.store,'Recorder',null,810);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.$eval('#new-project-form [name=name]',e=>e.value='Fixed audio test');
  await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(a,b,rec);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===3);
  const ids=await p.$$eval('.asset-card',cards=>Object.fromEntries(cards.map(x=>[x.querySelector('.asset-name').textContent,x.dataset.assetId])));
  const set=(sel,value,event='change')=>p.$eval(sel,(e,v,t)=>{e.value=v;e.dispatchEvent(new Event(t,{bubbles:true}));},value,event);
  const count=()=>p.$$eval('.tl-clip',clips=>clips.length);
  async function cuts(audio){
   await p.click('#multicam-launch');
   await p.select('#multicam-source-0',ids['Camera A.mp4']);await p.select('#multicam-source-1',ids['Camera B.mp4']);
   await set('#multicam-start','0');await set('#multicam-end','1.2');
   await p.select('#multicam-audio-source',audio);
   await set('#multicam-audio-in','.6');
   assert.equal(await p.$eval('#multicam-apply',e=>e.disabled),true);
   assert.match(await p.$eval('#multicam-status',e=>e.textContent),/덮지 않/);
   assert.equal(await count(),0);
   await set('#multicam-audio-in','.2');
   await set('#multicam-scrub','18','input');
   await p.click('#multicam-cut-1');await p.click('#multicam-apply');
   await p.waitForFunction(()=>!document.querySelector('#multicam-dialog')&&document.querySelectorAll('.tl-clip').length===3);
  }
  const save=async()=>{
   await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
   return fs.readdirSync(path.join(c.store,'projects')).map(f=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',f)))).find(q=>q.name==='Fixed audio test');
  };
  function expectMcpRoute(project,kind){
   if(!python)return;
   const vid=project.clips.find(q=>q.kind==='video'),audio=project.clips.find(q=>q.kind==='audio');
   const content=execFileSync(python,['-B','qa/test_mcp_multicam_fixed_audio.py','--browser-bridge',c.store,project.id,vid.multicamGroup.groupId,audio.id],
     {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:15000});
   const out=JSON.parse(content);
   assert.deepEqual(out,{kind:'approved_multicam_fixed_audio',fps:30,groupStartFrame:0,groupEndFrameExclusive:36,
      cutCount:2,sourceInFrame:6,sourceOutFrameExclusive:42,sourceKind:kind,basis:'saved_native_topology',
      pictureAudioMuted:true,mediaChecked:false});
   for(const secret of [c.store,audio.id,audio.assetId,vid.multicamGroup.groupId])
     assert.ok(!content.includes(secret));
  }
  async function render(hz,excluded){
   await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:30000});
   const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   const pcm=execFileSync(ff,['-v','error','-i',file,'-vn','-ac','1','-ar','48000','-f','f32le','-']);
   for(const [a,b] of [[.2,.3],[.55,.65],[.8,.9]]){assert.ok(tone(pcm,hz,a,b)>.045,[hz,a,b,tone(pcm,hz,a,b)]);for(const off of excluded)assert.ok(tone(pcm,off,a,b)<.003);}
   const colors=[.3,.8].map(t=>[...execFileSync(ff,['-v','error','-ss',String(t),'-i',file,'-frames:v','1','-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']).subarray(0,3)]);
   assert.ok(colors[0][0]>220&&colors[0][2]<20&&colors[1][2]>220&&colors[1][0]<20,JSON.stringify(colors));
  }
  const originalTracks=await p.$$eval('.tl-track',ts=>ts.length);
  await cuts(ids['Camera B.mp4']);
  let proj=await save(),audio=proj.clips.find(q=>q.kind==='audio');
  assert.deepEqual([audio.assetId,audio.sourceIn,audio.duration,audio.audioFromVideo],[ids['Camera B.mp4'],.2,1.2,true]);
  expectMcpRoute(proj,'video_audio');
  await render(550,[350,810]);
  await p.click('#undo');assert.equal(await count(),0);assert.equal(await p.$$eval('.tl-track',ts=>ts.length),originalTracks);
  await p.click('#redo');assert.equal(await count(),3);await p.click('#undo');
  await cuts(ids['Recorder.wav']);
  await p.click('#multicam-launch');await set('#multicam-start','0');await set('#multicam-end','1.2');
  await p.select('#multicam-audio-source',ids['Recorder.wav']);
  await p.click('#multicam-apply');
  assert.equal(await count(),3);
  assert.match(await p.$eval('#multicam-status',e=>e.textContent),/겹쳐/);
  await p.click('#multicam-dialog header button');
  proj=await save();audio=proj.clips.find(q=>q.kind==='audio');
  assert.deepEqual([audio.assetId,audio.sourceIn,audio.duration],[ids['Recorder.wav'],.2,1.2]);
  assert.deepEqual(proj.clips.filter(q=>q.kind==='video').map(q=>[q.start,q.volume]),[[0,0],[.6,0]]);
  await p.reload({waitUntil:'networkidle0'});await p.click('#project-open');await p.waitForSelector('#project-list button');
  await p.$$eval('#project-list button',xs=>xs.find(x=>x.textContent.includes('Fixed audio test')).click());
  await p.waitForFunction(()=>!document.querySelector('#open-overlay').open&&document.querySelectorAll('.tl-clip').length===3);
  expectMcpRoute(proj,'audio_asset');
  await render(810,[350,550]);assert.deepEqual(c.errors,[]);
  console.log('MC-05 Mac Chrome: camera or recorder tone before/during/after picture cuts, overlap and short-source rejection, undo/redo, save/reopen and decoded MP4.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
