const {launch}=require('./test_audio_meter_browser.cjs');
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const cp=require('node:child_process'),assert=require('node:assert/strict');
(async()=>{
 const scratch=fs.mkdtempSync(path.join(os.tmpdir(),'cut-fcpxml-probe-'));
 const xml=fs.readFileSync(path.join(__dirname,'fixtures','fcpxml-basic.xml'),'utf8');
 const video=path.join(scratch,'Source A.mp4'), goodFile=path.join(scratch,'Info.fcpxml'), badFile=path.join(scratch,'invalid.fcpxml');
 fs.writeFileSync(goodFile,xml);fs.writeFileSync(badFile,xml.replace('<gap','<transition',1));
 cp.execFileSync(process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',['-v','error','-y','-f','lavfi','-i','color=c=red:s=1280x720:r=25:d=3',
   '-f','lavfi','-i','sine=frequency=320:sample_rate=48000:duration=3','-c:v','libx264','-pix_fmt','yuv420p','-c:a','aac','-shortest',video]);
 const c=await launch(),p=c.page;
 const requests=[];p.on('request',r=>requests.push(r.url()));
 const menu=async action=>{
   if(!await p.$eval('#exchange-menu',n=>n.open)){
     await p.$eval('#exchange-menu summary',n=>n.focus());await p.keyboard.press('Enter');
   }
   const b='[data-action="'+action+'"]';
   await p.waitForSelector(b,{visible:true});
   await p.$eval(b,n=>n.focus());await p.keyboard.press('Enter');
 };
 const dialogs=[];p.on('dialog',d=>dialogs.push(d.message()));
 try{
   await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('#exchange-menu');
   await p.click('#project-new');await p.waitForSelector('#new-overlay[open]');
   await p.type('#new-project-form [name=name]','Source Portfolio for FCPXML QA');
   await p.click('#new-project-form button[type=submit]');
   await p.waitForSelector('#new-overlay[open]',{hidden:true});
   await (await p.$('#media-input')).uploadFile(video);
   await p.waitForSelector('.asset-card');
   const posted=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');assert.equal((await posted).status(),200);
   await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
   const current=()=>p.evaluate(()=>localStorage.getItem('cutStudioLast'));
   const before=await current();assert.ok(before);
   const select=async file=>{
     await menu('import-fcpxml');
     await (await p.$('#exchange-menu input[accept^=".fcpxml"]')).uploadFile(file);
   };
   await select(badFile);
   await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('transition'));
   assert.equal(await current(),before);
   await select(goodFile);
   await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')!==id,{timeout:15000},before);
   const after=await current();assert.ok(after);
   const snap=id=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'),'utf8'));
   const a=snap(before),b=snap(after),timings=p=>p.clips.map(x=>[x.start,x.duration,x.sourceIn,x.volume]);
   assert.equal(a.clips.length,0);
   assert.deepEqual(timings(b),[[.08,.52,.48,0],[.8,.4,1.56,0]]);
   assert.equal(b.fps,25);assert.equal(b.width,1280);assert.equal(b.height,720);
   assert.equal(b.assets[0].id,a.assets[0].id);
   assert.ok(dialogs.some(d=>d.includes('무음')&&d.includes('소스 오디오를 제외한 컷: 1')&&d.includes('제외한 마커·메타데이터: 1')));
   assert.equal(await p.$$eval('.tl-clip[data-kind=video]',ls=>ls.length),2);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=video]').length===2);
   assert.equal(await current(),after);
   await p.select('#ui-language','en');
   assert.equal(await p.$eval('[data-action=import-fcpxml]',e=>e.textContent),'Import Final Cut video cuts');
   assert.ok(!requests.some(url=>url.includes('never-contact.invalid')));
   assert.deepEqual(c.errors,[]);
   console.log('PASS: Chrome picker rejects transition; actual FCPXML 1.14 import shows omissions; frame-accurate save/reopen, old project unchanged, no XML URL requests; EN UI');
 }finally{await c.cleanup();fs.rmSync(scratch,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1});