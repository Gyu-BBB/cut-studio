'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=(...args)=>execFileSync(py,['-B','qa/test_mcp_psd_composite.py',...args],
 {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:70000});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const decode=file=>execFileSync(ff,['-v','error','-threads','1','-i',file,'-frames:v','1','-pix_fmt','rgba',
 '-threads','1','-f','rawvideo','-'],{maxBuffer:1280*720*5,timeout:10000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  for(const d of ['projects','media'])fs.chmodSync(path.join(c.store,d),0o700);
  const staging=path.join(c.store,'mcp-media-import');fs.mkdirSync(staging,{mode:0o700});
  const downloads=fs.mkdtempSync(path.join(c.store,'download-'));
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  const fixture=path.join(staging,'d'.repeat(32)+'.psd'), rgba=path.join(c.store,'expected.rgba');
  run('--fixture',fixture,rgba);
  const mcp=JSON.parse(run(c.store));
  const expected=fs.readFileSync(rgba);
  assert.deepEqual(decode(path.join(c.store,'media',mcp.id+'.png')),expected);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function newProject(name){
   await p.click('#project-new');await p.waitForSelector('#new-overlay[open]');
   await p.$eval('#new-project-form [name=name]',(e,name)=>e.value=name,name);
   await p.select('#new-project-form [name=profile]','1280x720');
   await p.click('#new-project-form button[type=submit]');
   await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},name);
  }
  async function placeAndSave(id,name){
   const card='.asset-card[data-asset-id="'+id+'"]';
   await p.waitForSelector(card+' .asset-add');
   await p.click('.tl-track[data-track-id="v1"] .tl-track-name');
   await p.$eval(card+' .asset-add',e=>e.click());
   await p.waitForSelector('.tl-track[data-track-id=v1] .tl-clip[data-kind=image]');
   const save=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');assert.equal((await save).status(),200);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(n=>document.querySelector('#project-name').value===n&&document.querySelectorAll('.tl-clip[data-kind=image]').length===1,{},name);
   await p.waitForFunction(()=>{
    const v=document.querySelector('#viewer-canvas').getContext('2d');
    const b=[...v.getImageData(640,360,1,1).data];return b[3]===255&&b.slice(0,3).some(x=>x>100);
   },{timeout:12000});
   for(const n of fs.readdirSync(downloads))if(n.endsWith('.png'))fs.unlinkSync(path.join(downloads,n));
   await p.click('#export-frame-png');
   for(let i=0;i<200;i++){
    const name=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));
    if(name)return decode(path.join(downloads,name));
    await sleep(50);
   }
   throw new Error('PNG download not completed');
  }
  await newProject('Approved PSD composite');
  await p.click('#attach-approved-video');await p.waitForSelector('#attach-approved-dialog[open]');
  await p.select('#attach-approved-kind','image');await p.type('#attach-approved-id',mcp.id);
  await p.click('#attach-approved-submit');
  const mcpPng=await placeAndSave(mcp.id,'Approved PSD composite');
  await newProject('Native PSD composite');
  const psdResponse=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/psd/import'&&r.ok());
  await (await p.$('input[accept=".psd,.psb,image/vnd.adobe.photoshop"]')).uploadFile(fixture);
  assert.equal((await psdResponse).status(),201);
  await p.waitForSelector('.asset-card[data-asset-id]');
  const id=await p.$eval('.asset-card[data-asset-id]',e=>e.dataset.assetId);
  assert.notEqual(id,mcp.id);
  assert.deepEqual(decode(path.join(c.store,'media',id+'.png')),expected);
  const nativePng=await placeAndSave(id,'Native PSD composite');
  assert.equal(nativePng.length,1280*720*4);
  assert.deepEqual(nativePng,mcpPng);
  assert.deepEqual(c.errors,[]);
  console.log('XCH-06: source RGB planar oracle, both registered PNGs and 1280x720 preview exports exact after Mac Chrome save/reopen.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
