const {launch}=require('./test_audio_meter_browser.cjs');
async function settleDownload(dir,previous){
 for(let i=0;i<100;i++){
  const match=fs.readdirSync(dir).find(f=>!previous.includes(f)&&f.endsWith('.fcpxml'));
  if(match)return path.join(dir,match);
  await new Promise(r=>setTimeout(r,100));
 }
 throw Error('FCPXML download did not complete');
}
const fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const cp=require('node:child_process'),assert=require('node:assert/strict');
(async()=>{
 const q=fs.mkdtempSync(path.join(os.tmpdir(),'cut-fcpxml-export-qa-'));
 const xml=fs.readFileSync(path.join(__dirname,'fixtures','fcpxml-basic.xml'),'utf8');
 const video=path.join(q,'Source A.mp4'), xmlPath=path.join(q,'Info.fcpxml');
 fs.writeFileSync(xmlPath,xml);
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
 let cancelNext=false;
 const dialogs=[];
 p.removeAllListeners('dialog');
 p.on('dialog',async d=>{
   dialogs.push(d.message());
   if(cancelNext&&d.type()==='confirm'){cancelNext=false;await d.dismiss();}else await d.accept();
 });
 try{
   await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('#exchange-menu');
   await p.click('#project-new');await p.waitForSelector('#new-overlay[open]');
   await p.type('#new-project-form [name=name]','Origins for FCPXML export QA');
   await p.click('#new-project-form button[type=submit]');
   await p.waitForSelector('#new-overlay[open]',{hidden:true});
   await (await p.$('#media-input')).uploadFile(video);
   await p.waitForSelector('.asset-card');
   const posted=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');assert.equal((await posted).status(),200);
   await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
   const current=()=>p.evaluate(()=>localStorage.getItem('cutStudioLast'));
   const origin=await current();assert.ok(origin);
   const pick=async file=>{
     await menu('import-fcpxml');
     await (await p.$('#exchange-menu input[accept^=".fcpxml"]')).uploadFile(file);
   };
   const snapshot=id=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'),'utf8'));
   const dims=p=>[p.width,p.height,p.fps];
   const frames=p=>p.clips.map(c=>[c.assetId,Math.round(c.start*p.fps),Math.round(c.duration*p.fps),Math.round(c.sourceIn*p.fps),c.volume]);
   await pick(xmlPath);
   await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')!==id,{timeout:15000},origin);
   const before=await current();assert.ok(before);
   const saved=snapshot(before);
   assert.deepEqual(dims(saved),[1280,720,25]);
   assert.deepEqual(frames(saved).map(r=>r.slice(1)),[[2,13,12,0],[20,10,39,0]]);
   const originalBytes=fs.readFileSync(path.join(c.store,'projects',before+'.cutstudio.json'));
   // Exercise cancel separately: no XML bytes are downloaded when the local-URI prompt is dismissed.
   const clickExport=async()=>{await menu('export-fcpxml');};
   const downloads=path.join(q,'downloads');fs.mkdirSync(downloads);
   await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
   const prior=fs.readdirSync(downloads);
   const priorDialogs=dialogs.length;cancelNext=true;await clickExport();
   for(let i=0;i<100&&dialogs.length===priorDialogs;i++)await new Promise(r=>setTimeout(r,100));
   assert.ok(dialogs.at(-1).includes('로컬 파일 주소')&&dialogs.at(-1).includes('내장 오디오'));
   await new Promise(r=>setTimeout(r,250));
   assert.deepEqual(fs.readdirSync(downloads),prior);
   await clickExport();
   const download=await settleDownload(downloads,prior);
   assert.ok(download.endsWith('.fcpxml'));
   const doc=fs.readFileSync(download,'utf8');
   assert.match(doc,/<fcpxml version="1.14">/);
   assert.match(doc,/<gap name="Gap" offset="0s" start="0s" duration="2\/25s"/);
   assert.match(doc,/<gap name="Gap" offset="3\/5s" start="0s" duration="1\/5s"/);
   assert.equal((doc.match(/kind="original-media"/g)||[]).length,1);
   assert.match(doc,/<media-rep kind="original-media" src="file:\/\/\//);
   assert.doesNotMatch(doc,/proxy-media|never-contact\.invalid/);
   await pick(download);
   await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')!==id,{timeout:15000},before);
   const after=await current();assert.ok(after);
   const imported=snapshot(after);
   assert.deepEqual(dims(imported),dims(saved));
   assert.deepEqual(frames(imported),frames(saved));
   assert.deepEqual(fs.readFileSync(path.join(c.store,'projects',before+'.cutstudio.json')),originalBytes);
   assert.equal(snapshot(origin).clips.length,0);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=video]').length===2);
   assert.equal(await current(),after);
   await p.select('#ui-language','en');
   assert.equal(await p.$eval('[data-action=export-fcpxml]',e=>e.textContent),'Export Final Cut video cuts');
   assert.ok(!requests.some(url=>url.includes('never-contact.invalid')));
   assert.deepEqual(c.errors,[]);
   console.log('PASS: Chrome explicit cancel and local/media warnings; actual 1.14 download/reimport, frame positions and asset IDs identical, source projects byte-identical, reload and EN UI');
 }finally{await c.cleanup();fs.rmSync(q,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1});