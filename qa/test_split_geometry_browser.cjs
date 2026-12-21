const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const field=k=>'[data-clip-field="'+k+'"]';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const video=path.join(c.store,'split-fixture.mp4');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=c=red:s=320x180:r=30:d=4','-c:v','libx264','-preset','ultrafast',video]);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.select('#new-project-form [name=fps]','30');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(video);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===1);
  await p.click('.tl-track[data-track-id=v1] .tl-track-name');await p.click('.asset-card .asset-add');
  const set=(k,v)=>p.$eval(field(k),(e,v)=>{e.value=String(v);e.dispatchEvent(new Event('change',{bubbles:true}));},v);
  await set('duration',2);await set('start',.5);await set('sourceIn',.3);
  await p.$eval(field('positionMotion'),e=>e.click());
  await set('endX',90);
  const seek=async t=>{
   const xy=await p.$eval('.tl-ruler .tl-line',(e,t)=>{const r=e.getBoundingClientRect(),z=+document.getElementById('timeline-zoom').value;return [r.left+t*z,r.top+5];},t);
   await p.mouse.click(...xy);
  };
  const count=()=>p.$$eval('.tl-clip[data-kind=video]',a=>a.length);
  await seek(.5);await p.click('#split-clip');
  assert.equal(await count(),1);
  assert.match(await p.$eval('#project-status',e=>e.textContent),/클립 안/);
  await seek(1);await p.click('#split-clip');
  assert.equal(await count(),2);
  const save=async()=>{
   await p.click('#project-save');await p.waitForFunction(()=>!document.querySelector('#project-save').disabled&&document.querySelector('#project-status').textContent.includes('저장했어요'));
   const id=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
   return JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'),'utf8'));
  };
  const both=await save(), [left,right]=both.clips;
  const f=p=>[p.start,p.duration,p.sourceIn].map(n=>Math.round(n*30));
  assert.deepEqual(f(left),[15,15,9]);assert.deepEqual(f(right),[30,45,24]);
  assert.equal(left.assetId,right.assetId);assert.equal(left.trackId,right.trackId);
  assert.ok(Math.abs(left.endX-.6)<1e-10&&Math.abs(right.x-.6)<1e-10&&Math.abs(right.endX-.9)<1e-10);
  await p.click('#undo');assert.equal(await count(),1);
  await p.click('#redo');assert.equal(await count(),2);
  assert.deepEqual(c.errors,[]);
  console.log('PASS actual Mac Chrome split UI: boundary refused, original video/source frames retained, animated X junction 0.6 preserved, save and undo/redo.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
