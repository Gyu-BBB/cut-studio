const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const field=k=>'[data-clip-field="'+k+'"]';
(async()=>{
 const c=await launch(),p=c.page,downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
 try {
  const session=await p.createCDPSession();await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');
  await p.$eval('#new-project-form [name=name]',e=>e.value='Traveling title');await p.click('#new-project-form button[type=submit]');
  await p.click('#add-text');
  const set=(key,value)=>p.$eval(field(key),(e,v)=>{e.value=v;e.dispatchEvent(new Event('change',{bubbles:true}));},value);
  await set('text','WMWi Traveling Studio WWW');
  await set('fontSize','64');await set('duration','0.5');
  const save=async()=>{
   await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
   const id=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
   return path.join(c.store,'projects',id+'.cutstudio.json');
  };
  const original=await save();
  const authored=JSON.parse(fs.readFileSync(original));
  authored.clips[0].fontFamily='Portable Demo Serif';
  const external=Buffer.from(JSON.stringify(authored));
  fs.writeFileSync(original,external); // Synthetic fixture for a project authored on another Mac.
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('#preflight-overlay[open]');
  assert.match(await p.$eval('#preflight-items',e=>e.textContent),/Portable Demo Serif/);
  assert.match(await p.$eval('#preflight-continue',e=>e.textContent),/글꼴을 교체할 사본/);
  await p.click('#preflight-continue');await p.waitForSelector('#preflight-overlay[open]',{hidden:true});
  await p.waitForSelector(field('fontFamily')+' option[data-missing-font]');
  assert.equal(await p.$eval(field('fontFamily'),e=>e.value),'Portable Demo Serif');
  assert.match(await p.$eval('#inspector [role=status]',e=>e.parentElement.textContent),/임시 대체 글꼴/);
  const viewer=()=>p.$eval('#viewer-canvas',canvas=>canvas.toDataURL());
  await p.evaluate(()=>document.fonts.ready);const before=await viewer();
  await p.click('#export-frame-png');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('누락 글꼴'));
  assert.deepEqual(fs.readdirSync(downloads),[]);
  await p.click('#project-export');
  await p.waitForFunction(()=>document.querySelector('#export-status').textContent.includes('누락 글꼴'));
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),[]);
  const draft=await save();
  assert.notEqual(draft,original);
  assert.equal(JSON.parse(fs.readFileSync(draft)).clips[0].fontFamily,'Portable Demo Serif');
  await p.select(field('fontFamily'),'Georgia');
  await p.waitForFunction(()=>!document.querySelector('[data-missing-font]'));
  const after=await viewer();assert.notEqual(after,before,'Choosing replacement must redraw layout');
  const replaced=await save();assert.equal(JSON.parse(fs.readFileSync(replaced)).clips[0].fontFamily,'Georgia');
  assert.ok(fs.readFileSync(original).equals(external),'Opening/saving a repair copy must not mutate the original');
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForSelector('.tl-clip[data-kind=text]');
  await p.click('.tl-clip[data-kind=text]');
  assert.equal(await p.$eval(field('fontFamily'),e=>e.value),'Georgia');
  await p.click('#export-frame-png');
  for(let i=0;i<60&&!fs.readdirSync(downloads).some(f=>f.endsWith('.png'));i++) await new Promise(r=>setTimeout(r,100));
  const still=path.join(downloads,fs.readdirSync(downloads).find(f=>f.endsWith('.png'))||'missing');
  await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:30000});
  const clip=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const extent=(f,alpha)=>{
   const rgb=execFileSync(ff,['-v','error','-i',f,'-frames:v','1','-vf','format=rgba','-f','rawvideo','-'],{maxBuffer:4*1280*720+4096});
   assert.equal(rgb.length,4*1280*720);
   let min=1280,max=0,n=0;
   for(let i=0;i<rgb.length;i+=4)if(rgb[i+(alpha?3:0)]>180){const x=(i/4)%1280;min=Math.min(min,x);max=Math.max(max,x);n++;}
   assert.ok(n>100);return [min,max];
  };
  const png=extent(still,true),mp4=extent(clip,false);
  assert.ok(Math.abs((png[1]-png[0])-(mp4[1]-mp4[0]))<40,JSON.stringify({png,mp4}));
  await p.select('#ui-language','en');
  assert.match(await p.$eval(field('fontFamily'),e=>e.parentElement.textContent),/Title font/);
  assert.deepEqual(c.errors,[]);
  console.log('XCH-18 explicit local font substitution, original preserved, PNG/MP4 visible extents',JSON.stringify({png,mp4}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
