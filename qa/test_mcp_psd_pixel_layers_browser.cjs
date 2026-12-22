'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=(...args)=>execFileSync(py,['-B','qa/test_mcp_psd_pixel_layers.py',...args],
 {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:75000});
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
const decode=file=>execFileSync(ff,['-v','error','-threads','1','-i',file,'-frames:v','1','-pix_fmt','rgba',
 '-threads','1','-f','rawvideo','-'],{maxBuffer:1280*720*5,timeout:10000});
const pixel=(b,w,x,y)=>Array.from(b.subarray((y*w+x)*4,(y*w+x)*4+4));
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  for(const d of ['projects','media'])fs.chmodSync(path.join(c.store,d),0o700);
  const staging=path.join(c.store,'mcp-media-import');fs.mkdirSync(staging,{mode:0o700});
  const downloads=fs.mkdtempSync(path.join(c.store,'download-'));
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  const fixture=path.join(staging,'b'.repeat(32)+'.psd');
  run('--fixture',fixture);
  const mcp=JSON.parse(run(c.store));
  const snap=JSON.parse(fs.readFileSync(path.join(c.store,'projects',mcp.projectId+'.cutstudio.json')));
  const tracks=['Base green','Top magenta'];
  assert.deepEqual(snap.tracks.map(t=>t.name),tracks);
  assert.deepEqual(snap.clips.map(x=>x.opacity),[1,128/255]);
  const sourceFiles=snap.clips.map(x=>decode(path.join(c.store,'media',x.assetId+'.png')));
  assert.deepEqual(pixel(sourceFiles[0],64,32,18),[20,180,70,255]);
  assert.deepEqual(pixel(sourceFiles[1],64,32,18),[210,30,130,255]);
  assert.deepEqual(pixel(sourceFiles[1],64,10,10),[0,0,0,0]);

  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')===id&&document.querySelectorAll('.tl-clip[data-kind=image]').length===2,{},id);
  }
  async function save(){
   const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.ok());
   await p.click('#project-save');await response;
  }
  async function frame(){
   for(const name of fs.readdirSync(downloads))if(name.endsWith('.png'))fs.unlinkSync(path.join(downloads,name));
   await p.click('#export-frame-png');
   for(let i=0;i<200;i++){
    const name=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));
    if(name)return decode(path.join(downloads,name));
    await sleep(50);
   }
   throw new Error('PNG download not completed');
  }
  async function waitCanvas(color){
   await p.waitForFunction(expected=>{
    const ctx=document.querySelector('#viewer-canvas').getContext('2d');
    const px=[...ctx.getImageData(640,360,1,1).data];
    return px.every((b,i)=>Math.abs(b-expected[i])<=1);
   },{timeout:12000},color);
  }
  const green=[20,180,70,255], blended=[115,105,100,255];
  await open(mcp.projectId);
  await waitCanvas(blended);
  const mcpFrame=await frame();
  assert.deepEqual(pixel(mcpFrame,1280,30,28),green);
  await p.click('.tl-track[data-track-id="'+snap.tracks[1].id+'"] .tl-track-mute');
  await waitCanvas(green);
  await save();await open(mcp.projectId);await waitCanvas(green);
  const hidden=await frame();
  assert.deepEqual(pixel(hidden,1280,640,360),green);

  await p.click('#project-new');await p.waitForSelector('#new-overlay[open]');
  await p.$eval('#new-project-form [name=name]',e=>e.value='Native PSD layer fixture');
  await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Native PSD layer fixture');
  const reply=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/psd/layers'&&r.ok());
  await (await p.$('#psd-layers-input')).uploadFile(fixture);
  assert.equal((await reply).status(),201);
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=image]').length===2);
  await waitCanvas(blended);await save();
  const native=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  await open(native); await waitCanvas(blended);
  const ordinary=JSON.parse(fs.readFileSync(path.join(c.store,'projects',native+'.cutstudio.json')));
  assert.deepEqual(ordinary.tracks.slice(-2).map(t=>t.name),tracks);
  ordinary.clips.forEach((clip,i)=>assert.deepEqual(decode(path.join(c.store,'media',clip.assetId+'.png')),sourceFiles[i]));
  assert.deepEqual(await frame(),mcpFrame);
  await p.click('.tl-track[data-track-id="'+ordinary.tracks.at(-1).id+'"] .tl-track-mute');
  await waitCanvas(green);
  assert.deepEqual(await frame(),hidden);
  assert.deepEqual(c.errors,[]);
  console.log('XCH-08: native two PSD raster layers and approved MCP project retained placement/order/opacity, editable visibility across save/reopen, exact decoded PNGs and PNG exports.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
