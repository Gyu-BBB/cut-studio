'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON;assert.ok(python);
 const c=await launch(),p=c.page,ff='/opt/homebrew/bin/ffmpeg';
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const encoded=await p.evaluate(()=>{
   const out=document.createElement('canvas');out.width=320;out.height=180;const g=out.getContext('2d');
   g.fillStyle='#0055bb';g.fillRect(0,0,320,180);g.fillStyle='#e01050';g.fillRect(52,62,56,56);
   return out.toDataURL().split(',')[1];
  });
  const original=Buffer.from(encoded,'base64');
  const r=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-Filename':'geometric-art.png'},body:original});
  assert.equal(r.status,201);const {asset}=await r.json();
  const source={id:'stamp-fixture',version:1,name:'Exact clone stamp artwork',width:1280,height:720,fps:30,assets:[asset],
    tracks:[{id:'v1',name:'Art',type:'visual'}],clips:[{id:'artclip',kind:'image',trackId:'v1',assetId:asset.id,start:0,duration:1}]};
  const file=id=>path.join(c.store,'projects',id+'.cutstudio.json'),read=id=>JSON.parse(fs.readFileSync(file(id)));
  async function write(doc){
   const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(doc)});
   assert.ok(r.ok,await r.clone().text());
  }
  await write(source);const sourceFile=fs.readFileSync(file(source.id)),saved=read(source.id);
  const assetFile=(id,ext='png')=>path.join(c.store,'media',id+'.'+ext);
  const side=fs.readFileSync(assetFile(asset.id,'json'));
  fs.chmodSync(path.join(c.store,'projects'),0o700);fs.chmodSync(path.join(c.store,'media'),0o700);
  const result=JSON.parse(cp.execFileSync(python,['-B','-m','qa.test_mcp_stamp_clone','--browser-copy',c.store],
   {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:35000}));
  const approved=read(result.projectId).clips[0];
  const session=await p.createCDPSession(),decode=f=>cp.execFileSync(ff,['-v','error','-threads','1','-i',f,'-frames:v','1','-pix_fmt','rgba','-threads','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  async function open(id){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id="artclip"]');await p.click('.tl-clip[data-clip-id="artclip"]');
  }
  async function png(){
   const out=fs.mkdtempSync(path.join(c.store,'stamp-frame-'));
   await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:out});
   await p.click('#export-frame-png');
   for(let i=0;i<150;i++){
    const n=fs.readdirSync(out).find(n=>n.endsWith('.png'));if(n)return decode(path.join(out,n));
    await new Promise(r=>setTimeout(r,50));
   }
   assert.fail('Expected PNG download');
  }
  async function save(){
   const s=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
   await p.click('#project-save');await s;
  }
  await open(result.projectId);const mcpFrame=await png();
  await write({...saved,id:'stamp-manual'});await open('stamp-manual');
  await p.click('#stamp-edit');await p.waitForSelector('#stamp-dialog[open]');
  await p.waitForFunction(()=>document.querySelector('#stamp-canvas').getContext('2d').getImageData(0,0,1,1).data[2]===187);
  const box=await (await p.$('#stamp-canvas')).boundingBox();
  for(const x of [80,240])await p.mouse.click(box.x+(x+.5)*box.width/320,box.y+90.5*box.height/180);
  assert.ok(await p.$eval('#stamp-points',e=>e.textContent.includes('80, 90')&&e.textContent.includes('240, 90')));
  await p.click('#stamp-save');await p.waitForFunction(()=>!document.querySelector('#stamp-dialog').open);
  await p.click('#stamp-layer-promote');await save();
  const native=read('stamp-manual').clips[0],nd=native.stampDocument,ad=approved.stampDocument;
  assert.deepEqual({...nd,rasterId:ad.rasterId,layer:{...nd.layer,id:ad.layer.id}},ad);
  assert.deepEqual({...native,assetId:approved.assetId,stampDocument:ad},approved);
  const actual=decode(assetFile(approved.assetId));assert.deepEqual(actual,decode(assetFile(native.assetId)));
  await open('stamp-manual');assert.deepEqual(await png(),mcpFrame);
  const px=(x,y)=>{const i=4*(y*320+x);return [...actual.subarray(i,i+4)]};
  assert.deepEqual(px(80,90),[224,16,80,255]);assert.deepEqual(px(240,90),[224,16,80,255]);
  assert.deepEqual(px(256,90),[224,16,80,255]);assert.deepEqual(px(257,90),[0,85,187,255]);
  await open(result.projectId);await p.click('#stamp-toggle');const reverted=await png();
  const center=4*(360*1280+960);assert.deepEqual([...reverted.subarray(center,center+4)],[0,85,187,255]);
  assert.deepEqual(fs.readFileSync(file(source.id)),sourceFile);
  assert.deepEqual(fs.readFileSync(assetFile(asset.id)),original);assert.deepEqual(fs.readFileSync(assetFile(asset.id,'json')),side);
  assert.deepEqual(c.errors,[]);
  console.log('GFX-08 isolated geometric clone: actual Mac Chrome native retouch layer vs SDK private copy decoded source + frame parity, exact circle and reversible layer.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
