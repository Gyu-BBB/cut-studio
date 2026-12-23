'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {createHash}=require('node:crypto'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const sdk=JSON.parse(execFileSync(py,['-B','qa/test_mcp_psd_structure.py','--browser-bridge',c.store],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:20000}));
  const file=path.join(c.store,'mcp-media-import','c'.repeat(32)+'.psd'),bytes=fs.readFileSync(file);
  const inventory=()=>Object.fromEntries(['projects','media','exports'].map(dir=>[dir,
   fs.readdirSync(path.join(c.store,dir)).sort().map(n=>[n,createHash('sha256').update(fs.readFileSync(path.join(c.store,dir,n))).digest('hex')])]));
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const id='native-psd-structure-test';
  assert.ok((await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
   body:JSON.stringify({version:1,id,name:id,width:1280,height:720,fps:30,assets:[],clips:[],tracks:[{id:'v1',name:'Raster',type:'visual'}]})})).ok);
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  const before=inventory();
  const open=async()=>{
   await (await p.$('#psd-layers-input')).uploadFile(file);
   await p.waitForSelector('.psd-import-report[open] .psd-structure-inventory');
  };
  await open();
  const report=await p.$$eval('.psd-structure-inventory li',els=>Object.fromEntries(els.map(e=>[e.dataset.psdStructure,Number(e.textContent.split(': ').pop())])));
  assert.deepEqual(report,Object.fromEntries(Object.entries(sdk.counts).filter(([,v])=>v)));
  assert.match(await p.$eval('.psd-import-report[open]',e=>e.textContent),/편집 가져오기 미지원/);
  assert.ok(!(await p.$$eval('.psd-report-actions button',els=>els.map(e=>e.textContent))).some(x=>x.includes('레이어 가져오기')));
  await p.click('.psd-report-actions button:first-child');
  await p.waitForFunction(()=>!document.querySelector('.psd-import-report[open]')&&!document.querySelector('#psd-layers-button').disabled);
  assert.deepEqual(inventory(),before);

  // This intentionally imports the existing merged raster, never marker payloads.
  await open();await p.click('.psd-report-actions button:last-child');
  await p.waitForSelector('.asset-card[data-asset-id] .asset-add');
  const assetId=await p.$eval('.asset-card[data-asset-id]',e=>e.dataset.assetId);
  const media=path.join(c.store,'media',assetId+'.png');
  const decoded=execFileSync(ff,['-v','error','-threads','1','-i',media,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-']);
  assert.deepEqual(decoded,Buffer.from([10,20,30,255,10,20,30,255,10,20,30,255,10,20,30,255]));
  await p.click('.tl-track[data-track-id=v1] .tl-track-name');
  await p.$eval('.asset-card[data-asset-id="'+assetId+'"] .asset-add',e=>e.click());
  await p.waitForSelector('.tl-clip[data-kind=image]');
  await p.$eval('.tl-clip[data-kind=image]',e=>e.focus());await p.keyboard.press('Enter');
  await p.waitForSelector('[data-clip-field=opacity]');
  await p.$eval('[data-clip-field=opacity]',e=>{e.value='50';e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));});
  const saved=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');assert.equal((await saved).status(),200);
  const project=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  assert.equal(project.clips.length,1);assert.equal(project.clips[0].kind,'image');
  assert.equal(project.clips[0].opacity,0.5);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForSelector('.tl-clip[data-kind=image]');
  const download=fs.mkdtempSync(path.join(c.store,'frame-'));
  const session=await p.createCDPSession();await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:download});
  await p.click('#export-frame-png');
  let png;
  for(let i=0;i<120&&!png;i++){png=fs.readdirSync(download).find(f=>f.endsWith('.png'));if(!png)await sleep(50);}
  assert.ok(png);
  const pixels=execFileSync(ff,['-v','error','-threads','1','-i',path.join(download,png),'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  assert.ok(pixels[(360*1280+640)*4+3]>=126&&pixels[(360*1280+640)*4+3]<=129);
  assert.deepEqual(fs.readFileSync(file),bytes);assert.deepEqual(c.errors,[]);
  console.log('Mac native PSD structural report counts match SDK; Cancel inert; confirmed merged composite only, editable opacity and PNG alpha after reopen.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
