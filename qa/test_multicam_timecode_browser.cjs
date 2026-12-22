const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const w=96,h=64,n=36;
function source(store,name,kind,start,timecode,fps='30'){
 const input=Buffer.alloc(w*h*n*3);
 for(let fr=0;fr<n;fr++){
   const level=25+4*(fr+start);
   const rgb=kind==='mov'?[level,0,0]:[0,level,0];
   for(let i=0;i<w*h;i++)input.set(rgb,(fr*w*h+i)*3);
 }
 const dest=path.join(store,name+'.'+kind);
 const opts=kind==='mov'?['-c:v','prores_ks','-pix_fmt','yuv422p10le']:['-c:v','mpeg2video','-pix_fmt','yuv422p','-g','1'];
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgb24','-video_size',w+'x'+h,'-framerate',fps,'-i','pipe:0',
  ...opts,'-threads','2',...(timecode?['-timecode',timecode]:[]),dest],{input});
 return dest;
}
(async()=>{
 const c=await launch(), p=c.page;
 try {
  const a=source(c.store,'A','mov',0,'10:11:12:00'), b=source(c.store,'B','mxf',6,'10:11:12:06');
  const untagged=source(c.store,'U','mov',0,null), wrong=source(c.store,'W','mov',0,'10:11:12:06','25');
  const distant=source(c.store,'D','mov',0,'10:12:00:00');
  await p.goto(c.info,{waitUntil:'networkidle0'}); await p.waitForSelector('.tl-clip');
  await p.click('#project-new');
  await p.$eval('#new-project-form [name=name]',e=>e.value='Multicam Timecode');
  await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(a,b,untagged,wrong,distant);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===5,{timeout:30000});
  const ids=await p.$$eval('.asset-card',cards=>Object.fromEntries(cards.map(card=>[card.querySelector('.asset-name').textContent,card.dataset.assetId])));
  assert.ok(ids['A.mov']&&ids['B.mxf']);
  const suggest=async(assetIds,fps=30)=>(await fetch(c.info+'api/multicam/timecode-sync',{method:'POST',
    headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify({assetIds,fps})})).json();
  const sync=await suggest([ids['A.mov'],ids['B.mxf']]);
  assert.deepEqual(sync,{ok:true,offsetFrames:[6,0],sourceEndFrames:[36,36],commonStartFrame:1100166});
  assert.deepEqual((await suggest([ids['B.mxf'],ids['A.mov']])).offsetFrames,[0,6]);
  assert.deepEqual(await suggest([ids['A.mov'],ids['B.mxf']],25),{ok:false,reason:'tcUnsupported'});
  assert.deepEqual(await suggest([ids['A.mov'],ids['W.mov']]),{ok:false,reason:'tcUnsupported'});
  assert.deepEqual(await suggest([ids['A.mov'],ids['D.mov']]),{ok:false,reason:'tcNoOverlap'});
  await p.click('#multicam-launch');
  await p.select('#multicam-source-0',ids['A.mov']); await p.select('#multicam-source-1',ids['B.mxf']);
  await p.click('#multicam-sync-timecode');
  await p.waitForFunction(()=>document.querySelector('#multicam-status').textContent.endsWith('10:11:12:06'));
  const offsets=()=>p.$$eval('.mc-angle input',xs=>xs.map(e=>Number(e.value)));
  assert.deepEqual(await offsets(),[.2,0]);
  const before=await p.$$eval('.tl-clip',clips=>clips.length);
  await p.select('#multicam-source-1',ids['U.mov']);
  await p.click('#multicam-sync-timecode');
  await p.waitForFunction(()=>document.querySelector('#multicam-status').textContent.includes('없는 앵글'));
  assert.deepEqual(await offsets(),[.2,0]);
  assert.equal(await p.$$eval('.tl-clip',clips=>clips.length),before);
  await p.select('#multicam-source-1',ids['B.mxf']);
  await p.click('#multicam-sync-timecode');
  await p.waitForFunction(()=>document.querySelector('#multicam-status').textContent.endsWith('10:11:12:06'));
  await p.$eval('#multicam-scrub',e=>{e.value='12';e.dispatchEvent(new Event('input',{bubbles:true}));});
  await p.waitForFunction(()=>[...document.querySelectorAll('.mc-angle video')].every(v=>v.readyState>=2));
  const seeks=await p.$$eval('.mc-angle video',vs=>vs.map(v=>v.currentTime));
  assert.ok(Math.abs(seeks[0]-.6)<.015&&Math.abs(seeks[1]-.4)<.015,JSON.stringify(seeks));
  await p.click('#multicam-cut-1');
  await p.click('#multicam-apply');
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=video]').length===2);
  await p.click('#project-save');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const saved=fs.readdirSync(path.join(c.store,'projects')).map(f=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',f))))
    .find(proj=>proj.name==='Multicam Timecode');
  const clips=saved.clips.sort((a,b)=>a.start-b.start);
  assert.deepEqual(clips.map(c=>[c.assetId,c.start,c.sourceIn,c.duration]),[[ids['A.mov'],0,.2,.4],[ids['B.mxf'],.4,.4,.6]]);
  await p.reload({waitUntil:'networkidle0'});
  await p.click('#project-open');await p.waitForSelector('#project-list button');
  await p.$$eval('#project-list button',xs=>xs.find(x=>x.textContent.includes('Multicam Timecode')).click());
  await p.waitForFunction(()=>!document.querySelector('#open-overlay').open&&document.querySelectorAll('.tl-clip[data-kind=video]').length===2);
  await p.click('#project-export'); await p.waitForSelector('#export-link:not([hidden])',{timeout:30000});
  const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const colors=[.2,.6].map(t=>[...execFileSync(ff,['-v','error','-ss',String(t),'-i',file,'-frames:v','1',
    '-vf','crop=2:2:640:360,format=rgb24','-f','rawvideo','-']).subarray(0,3)]);
  assert.ok(Math.abs(colors[0][0]-73)<=6&&colors[0][1]<6&&Math.abs(colors[1][1]-121)<=6&&colors[1][0]<6,JSON.stringify(colors));
  assert.deepEqual(c.errors,[]);
  console.log('CFR MOV/MXF, frame offsets and common seek, no-change failures, actual saved and reopened cuts, decoded output:',colors);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
