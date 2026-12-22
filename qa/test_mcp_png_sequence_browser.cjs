'use strict';
const {launch}=require('./test_audio_meter_browser.cjs'),assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=(...a)=>execFileSync(py,['-B','qa/test_mcp_png_sequence.py',...a],{env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:45000});
const dec=(file,args=[])=>execFileSync(ff,['-v','error','-threads','1','-i',file,...args,'-pix_fmt','rgb24',
 '-threads','1','-f','rawvideo','-'],{maxBuffer:5*1024**2,timeout:12000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  for(const d of ['projects','media'])fs.chmodSync(path.join(c.store,d),0o700);
  const staged=path.join(c.store,'mcp-media-import');fs.mkdirSync(staged,{mode:0o700});run('--fixture',staged);
  const files=fs.readdirSync(staged).sort().map(f=>path.join(staged,f));
  const before=files.map(f=>fs.readFileSync(f)), expected=Buffer.concat(files.map(f=>dec(f)));
  const receipt=JSON.parse(run('--browser-bridge',c.store));
  assert.deepEqual([receipt.frames,receipt.fps,receipt.width,receipt.height],[3,24,160,90]);
  const gallery=path.join(c.store,'media'), original=path.join(gallery,receipt.id+'.mov');
  assert.deepEqual(dec(original),expected);
  for(const suffix of ['.mov','-preview.mp4','.json'])assert.equal(fs.statSync(path.join(gallery,receipt.id+suffix)).mode&0o777,0o600);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function make(name){
   await p.click('#project-new');await p.waitForSelector('#new-overlay[open]');
   await p.$eval('#new-project-form [name=name]',(e,name)=>e.value=name,name);
   await p.select('#new-project-form [name=profile]','1280x720');
   await p.select('#new-project-form [name=fps]','24');
   const wait=p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},name);
   await p.click('#new-project-form button[type=submit]');await wait;
  }
  async function place(card,verifySrc=false){
   await p.waitForSelector(card);
   if(verifySrc){
    await p.$eval(card+' .asset-info',e=>e.click());
    await p.waitForFunction(id=>{
     const v=document.querySelector('#source-screen video');
     return v?.readyState>=2&&new URL(v.currentSrc).pathname==='/preview/'+id&&v.videoWidth===160;
    },{timeout:12000},receipt.id);
    await p.click('#source-close');
   }
   await p.$eval(card+' .asset-add',e=>e.click());
   await p.waitForSelector('.tl-clip[data-kind=video]');
  }
  async function render(){
   const old=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:28000},old);
   const file=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   return dec(file,['-vf','scale=3:3']);
  }
  await make('Approved sequence QA');
  await p.click('#attach-approved-video');await p.waitForSelector('#attach-approved-dialog[open]');
  await p.select('#attach-approved-kind','video');await p.type('#attach-approved-id',receipt.id);
  await p.click('#attach-approved-submit');await place('.asset-card[data-asset-id="'+receipt.id+'"]',true);
  const saved=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');assert.equal((await saved).status(),200);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-kind=video]');
  const mcp=await render();assert.equal(mcp.length,3*3*3*3);
  for(let j=0;j<3;j++){const RGB=mcp.subarray(j*27,j*27+3);assert.ok(RGB[j]>170&&RGB[j]===Math.max(...RGB),JSON.stringify(RGB));}
  await make('Native sequence QA');
  await (await p.$('#image-sequence-input')).uploadFile(...files.slice().reverse());
  await place('.asset-card');
  const ordinary=await p.$eval('.asset-card',e=>e.dataset.assetId);
  assert.deepEqual(dec(path.join(gallery,ordinary+'.mov')),expected);
  assert.deepEqual(await render(),mcp);
  assert.deepEqual(files.map(f=>fs.readFileSync(f)),before);
  assert.deepEqual(c.errors,[]);
  console.log('MED-13: approved three numbered PNGs exact native pixels/order; Mac Chrome attach, preview, save/reopen, and rendered parity with reversed ordinary picker.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
