'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;assert.ok(python);
 const c=await launch(),p=c.page;
 try{
  const source={id:'solid-original',version:1,name:'Synthetic native solid fill',width:1280,height:720,fps:30,
    assets:[],tracks:[{id:'v1',name:'Fill',type:'visual'}],clips:[]};
  const file=id=>path.join(c.store,'projects',id+'.cutstudio.json');
  const read=id=>JSON.parse(fs.readFileSync(file(id)));
  const write=async project=>{
   const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
   assert.ok(r.ok,await r.clone().text());
  };
  await write(source);await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id,count){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((name,count)=>document.querySelector('#project-name').value===name&&
     document.querySelectorAll('.tl-clip').length===count,{},source.name,count);
  }
  async function recolor(button,color){
   await p.click(button);await p.waitForSelector('#fill-layer-dialog[open]');
   assert.equal(await p.$eval('#fill-layer-mode',n=>n.value),'solid');
   await p.$eval('#fill-layer-first',(n,v)=>{n.value=v;n.dispatchEvent(new Event('input',{bubbles:true}));},color);
   await p.click('#fill-layer-save');
   await p.waitForFunction(()=>!document.querySelector('#fill-layer-dialog').open);
   await p.waitForSelector('.tl-clip[data-kind=image]');
   const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
   await p.click('#project-save');await saved;
  }
  await open(source.id,0);await recolor('#fill-layer-open','#e02010');
  const original=fs.readFileSync(file(source.id)),before=read(source.id),old=before.assets[0].id;
  const assetFile=(id,ext)=>path.join(c.store,'media',id+'.'+ext);
  const originalPng=fs.readFileSync(assetFile(old,'png')),originalSidecar=fs.readFileSync(assetFile(old,'json'));
  fs.chmodSync(path.join(c.store,'projects'),0o700);fs.chmodSync(path.join(c.store,'media'),0o700);
  const reply=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_solid_fill_color','--browser-copy',c.store],
   {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:35000}));
  assert.equal(reply.targetColorHex,'#219bea');
  const edited=read(reply.projectId),generated=edited.assets[0].id;
  assert.notEqual(generated,old);
  const mcpAsset=fs.readFileSync(assetFile(generated,'png'));
  const mcpSidecar=JSON.parse(fs.readFileSync(assetFile(generated,'json')));
  assert.equal(mcpSidecar.filename,generated+'.png');
  const session=await p.createCDPSession();
  function decode(f){
   return cp.execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-threads','1','-i',f,'-frames:v','1','-pix_fmt','rgba',
      '-threads','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  }
  async function frame(){
   const out=fs.mkdtempSync(path.join(c.store,'fill-frame-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:out});
   await p.click('#export-frame-png');
   for(let i=0;i<120;i++){
    const found=fs.readdirSync(out).find(f=>f.endsWith('.png'));
    if(found)return decode(path.join(out,found));
    await new Promise(r=>setTimeout(r,45));
   }
   assert.fail('native PNG missing');
  }
  await open(source.id,1);const oldFrame=await frame();
  await open(reply.projectId,1);const mcpFrame=await frame();
  assert.ok(!mcpFrame.equals(oldFrame));
  assert.deepEqual([...mcpFrame.subarray(0,4)],[33,155,234,255]);
  assert.deepEqual([...oldFrame.subarray(0,4)],[224,32,16,255]);
  await write({...before,id:'solid-manual'});await open('solid-manual',1);
  await p.click('.tl-clip[data-kind=image]');await p.waitForSelector('#fill-layer-edit');
  await recolor('#fill-layer-edit','#219bea');
  const native=read('solid-manual'),aid=native.assets[0].id;
  const referenceAsset=JSON.parse(fs.readFileSync(assetFile(aid,'json')));
  for(const key of ['width','height','duration','type','hasAudio'])assert.equal(mcpSidecar[key],referenceAsset[key]);
  assert.deepEqual({...native.clips[0],assetId:generated},edited.clips[0]);
  assert.deepEqual(native.tracks,edited.tracks);
  assert.deepEqual(decode(assetFile(aid,'png')),decode(assetFile(generated,'png')));
  await open('solid-manual',1);assert.deepEqual(await frame(),mcpFrame);
  assert.ok(fs.readFileSync(assetFile(generated,'png')).equals(mcpAsset));
  assert.ok(fs.readFileSync(file(source.id)).equals(original));
  assert.ok(fs.readFileSync(assetFile(old,'png')).equals(originalPng));
  assert.ok(fs.readFileSync(assetFile(old,'json')).equals(originalSidecar));
  assert.deepEqual(c.errors,[]);
  console.log('GFX-14: native color dialog and private generated fill match complete decoded asset and reopened PNG; old native files unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
