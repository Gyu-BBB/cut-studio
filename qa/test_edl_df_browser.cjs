// Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_edl_df_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const file=path.join(c.store,'legacy-edl-source.mp4');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=red:s=160x90:r=25:d=1','-c:v','libx264','-threads','1',file]);
  const post=async(route,body,filename)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},body:filename?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await post('api/assets',fs.readFileSync(file),'legacy-edl-source.mp4');
  const id='edl-quality-test',clip={id:'clip',kind:'video',trackId:'v',assetId:asset.id,start:4/25,sourceIn:2/25,duration:10/25,volume:0};
  await post('api/save',{version:1,id,name:id,width:1280,height:720,fps:25,tracks:[{id:'v',name:'Visual',type:'visual'}],assets:[asset],clips:[clip]});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  const headers='TITLE: Do not display /private/sensitive-title\nFCM: DROP FRAME\n';
  const event1='001 REEL V C 00:00:59;29 00:01:00;02 00:01:00;02 00:01:00;03\n* FROM FILE: /private/sensitive-file.mov\n';
  const event2='002 REEL V C 00:09:59;29 00:10:00;00 00:09:59;29 00:10:00;00\n';
  const pathFor=(name,text)=>{const f=path.join(c.store,name);fs.writeFileSync(f,text);return f;};
  const event3='077 BL V C 00:59:59;29 01:00:00;00 00:59:59;29 01:00:00;00\n';
  const inspect=pathFor('inspect.edl',headers+event1+event2+event3);
  const upload=async f=>{
   await p.click('#exchange-menu summary');await p.click('[data-action=import-edl]');
   await (await p.$('#exchange-menu input[accept=".edl,text/plain"]')).uploadFile(f);
  };
  const projects=path.join(c.store,'projects'), saved=path.join(projects,id+'.cutstudio.json');
  const before=fs.readFileSync(saved), keys=fs.readdirSync(projects).sort(),calls=[];
  p.on('request',r=>{if(r.method()==='POST')calls.push(new URL(r.url()).pathname);});
  await upload(inspect);await p.waitForSelector('#edl-df-report[open]');
  await p.waitForFunction(()=>document.querySelectorAll('#edl-df-rows tbody tr').length===3);
  assert.match(await p.$eval('#edl-df-report',d=>d.textContent),/읽기 전용.*가져오지 않았어요/);
  assert.doesNotMatch(await p.$eval('#edl-df-report',d=>d.textContent),/sensitive|\/private/);
  const rows=await p.$$eval('#edl-df-rows tbody tr',rs=>rs.map(r=>Array.from(r.cells,x=>x.textContent)));
  assert.deepEqual(rows.map(r=>r.slice(2)),[
   ['00:00:59;29 → 00:01:00;02 (1799 → 1800)','00:01:00;02 → 00:01:00;03 (1800 → 1801)','1'],
   ['00:09:59;29 → 00:10:00;00 (17981 → 17982)','00:09:59;29 → 00:10:00;00 (17981 → 17982)','1'],
   ['00:59:59;29 → 01:00:00;00 (107891 → 107892)','00:59:59;29 → 01:00:00;00 (107891 → 107892)','1']
  ]);
  const close=()=>p.click('#edl-df-report button:not(#edl-df-save-timing)');
  const dl=path.join(c.store,'downloads');fs.mkdirSync(dl);
  const cdp=await p.createCDPSession();await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dl});
  assert.deepEqual(fs.readdirSync(dl),[]);
  await p.click('#edl-df-save-timing');
  const canonical=path.join(dl,'cut-studio-df-timing-only.edl');
  for(let i=0;i<120&&!fs.existsSync(canonical);i++)await new Promise(r=>setTimeout(r,50));
  const timing=fs.readFileSync(canonical,'utf8');
  assert.match(timing,/\* CUT STUDIO FPS: 30000\/1001/);
  assert.match(timing,/077  BL V +C +00:59:59;29 01:00:00;00/);
  assert.doesNotMatch(timing,/sensitive|\/private|FROM FILE/);
  await close();await upload(canonical);
  await p.waitForFunction(()=>document.querySelectorAll('#edl-df-rows tbody tr').length===3);
  const copiedRows=await p.$$eval('#edl-df-rows tbody tr',rs=>rs.map(r=>Array.from(r.cells,x=>x.textContent)));
  assert.deepEqual(copiedRows.map(r=>r.slice(1)),rows.map(r=>r.slice(1)));
  await close();
  for(const [key,text,notice] of [
   ['track',event2.replace(' V C ',' A C '),'단일 영상 V 트랙'],
   ['transition',event2.replace(' V C ',' V D 10 '),'단일 영상 V 트랙'],
   ['mixed',event2.replace('00:10:00;00','00:10:00:00'),'섞인'],
   ['skipped',event2.replace('00:09:59;29','00:09:00;00'),'건너뛰는'],
  ]){
   await upload(pathFor(key+'.edl',headers+event1+text));
   await p.waitForFunction(needle=>document.querySelector('#edl-df-status').textContent.includes(needle),{},notice);
   assert.equal(await p.$$eval('#edl-df-rows tbody tr',x=>x.length),0);
   assert.equal(await p.$eval('#edl-df-rows',x=>x.hidden),true);
   assert.equal(await p.$eval('#edl-df-save-timing',x=>x.disabled),true);
   await close();
  }
  assert.deepEqual(fs.readdirSync(projects).sort(),keys);
  assert.deepEqual(fs.readFileSync(saved),before);
  assert.equal(await p.evaluate(()=>localStorage.getItem('cutStudioLast')),id);
  assert.deepEqual(calls,Array(6).fill('/api/exchange/edl/inspect-df'));

  // Legacy actual download and import as a new 25 fps project.
  await p.click('#exchange-menu summary');await p.click('[data-action=export-edl]');
  let exported;
  for(let i=0;i<120&&!exported;i++){
   exported=fs.readdirSync(dl).find(f=>f.endsWith('-cuts.edl'));
   if(!exported)await new Promise(r=>setTimeout(r,50));
  }
  assert.ok(exported);const ndf=path.join(dl,exported);
  assert.match(fs.readFileSync(ndf,'utf8'),/FCM: NON-DROP FRAME/);
  await upload(ndf);await p.waitForSelector('#edl-import-dialog[open]');
  await p.click('#edl-import-dialog button[type=submit]');
  await p.waitForFunction(before=>localStorage.getItem('cutStudioLast')!==before,{timeout:10000},id);
  const reopened=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  const restored=JSON.parse(fs.readFileSync(path.join(projects,reopened+'.cutstudio.json')));
  assert.equal(restored.fps,25);
  assert.deepEqual(restored.clips.map(x=>[x.assetId,x.start,x.sourceIn,x.duration]),[[asset.id,clip.start,clip.sourceIn,clip.duration]]);
  assert.deepEqual(fs.readFileSync(saved),before);
  assert.deepEqual(c.errors,[]);
  console.log('XCH-13: read-only 29.97 DF report and atomic rejection, exact minute/tenth-minute labels and no path disclosure; 25 fps NDF download/import unchanged');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
