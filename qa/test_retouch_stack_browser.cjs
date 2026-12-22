const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const pause=()=>new Promise(r=>setTimeout(r,100));
(async()=>{
 const c=await launch(),p=c.page,headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
 const firstTarget=[224,16,80,255], healedTarget=[20,105,207,255], defect=[112,95,125,255], base=[0,85,187,255];
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const rgb={
   encode:await p.evaluate(()=>{
     const a=document.createElement('canvas');a.width=320;a.height=180;const g=a.getContext('2d');
     g.fillStyle='#0055bb';g.fillRect(0,0,320,180);
     g.fillStyle='#e01050';g.fillRect(52,62,56,56);
     g.fillStyle='#207838';g.fillRect(110,35,56,56);
     g.fillStyle='#348c4c';g.fillRect(128,59,20,11);
     g.fillStyle='#705f7d';g.fillRect(254,119,13,13);
     g.clearRect(300,20,10,25);g.fillStyle='rgba(16,32,64,.5)';g.fillRect(300,20,5,25);
     return a.toDataURL().split(',')[1];
   })
  };
  const original=Buffer.from(rgb.encode,'base64'),input=path.join(c.store,'retouch-original.png');fs.writeFileSync(input,original);
  await p.click('#project-new');await p.type('#new-project-form [name=name]','Retouch stack fixture');
  await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(input);await p.waitForSelector('.asset-card .asset-add');await p.click('.asset-card .asset-add');
  await p.click('#stamp-edit');await p.waitForSelector('#stamp-dialog[open]');
  await p.waitForFunction(()=>document.querySelector('#stamp-canvas').getContext('2d').getImageData(0,0,1,1).data[2]===187);
  const hit=async(x,y)=>{
   const rect=await (await p.$('#stamp-canvas')).boundingBox();await p.mouse.click(rect.x+x*rect.width/320,rect.y+y*rect.height/180);
  };
  const modal=()=>p.$eval('#stamp-canvas',c=>[[240,90],[260,125]].map(([x,y])=>[...c.getContext('2d').getImageData(x,y,1,1).data]));
  await hit(80,90);await hit(240,90);
  assert.deepEqual(await modal(),[firstTarget,defect]);await p.click('#stamp-operation-add');
  assert.equal(await p.$eval('#stamp-save',e=>e.disabled),true);
  await p.select('#stamp-mode','healing');await hit(138,64);await hit(260,125);
  assert.deepEqual(await modal(),[firstTarget,healedTarget]);
  await p.click('#stamp-before');assert.deepEqual(await modal(),[base,defect]);await p.click('#stamp-before');
  await p.click('#stamp-operation-up');assert.match(await p.$eval('#stamp-operation option',e=>e.textContent),/힐링/);
  await p.click('#stamp-operation-down');assert.deepEqual(await modal(),[firstTarget,healedTarget]);
  await p.click('#stamp-save');await p.waitForFunction(()=>!document.querySelector('#stamp-dialog').open);
  const save=async()=>{
   const response=p.waitForResponse(r=>r.url().endsWith('/api/save')&&r.request().method()==='POST');
   await p.click('#project-save');assert.ok((await response).ok());await p.waitForFunction(()=>!document.querySelector('#project-save').disabled);
   return fs.readdirSync(path.join(c.store,'projects')).map(f=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',f)))).find(d=>d.name==='Retouch stack fixture');
  };
  const both=await save(),clip=both.clips[0],doc=clip.stampDocument;
  assert.equal(doc.version,3);assert.deepEqual(doc.operations.map(op=>[op.mode,op.enabled]),[['clone',true],['healing',true]]);
  assert.equal(doc.rasterId,clip.assetId);
  const sel='.tl-clip[data-clip-id="'+clip.id+'"]';await p.reload({waitUntil:'networkidle0'});await p.waitForSelector(sel);await p.click(sel);
  async function preview(wanted){
    await p.waitForFunction((a,b)=>JSON.stringify([[960,360],[1040,500]].map(([x,y])=>[...document.querySelector('#viewer-canvas').getContext('2d').getImageData(x,y,1,1).data]))===JSON.stringify([a,b]),{},firstTarget,wanted);
  }
  await preview(healedTarget);
  await p.click('#stamp-edit');await p.waitForFunction(()=>!document.querySelector('#stamp-save').disabled);
  await p.select('#stamp-operation','1');await p.click('#stamp-operation-enabled');
  assert.deepEqual(await modal(),[firstTarget,defect]);await p.click('#stamp-save');
  await p.waitForFunction(()=>!document.querySelector('#stamp-dialog').open);await preview(defect);
  const onlyFirst=await save();assert.deepEqual(onlyFirst.clips[0].stampDocument.operations.map(op=>op.enabled),[true,false]);
  assert.notEqual(onlyFirst.clips[0].assetId,clip.assetId);
  await p.click('#undo');await preview(healedTarget);await p.click('#redo');await preview(defect);await save();
  const output=path.join(c.store,'retouch-download');fs.mkdirSync(output);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:output});await p.click('#export-frame-png');
  let png;
  for(let i=0;i<100&&!png;i++){png=fs.readdirSync(output).find(n=>n.endsWith('.png'));if(!png)await pause();}
  assert.ok(png);
  const raw=execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-i',path.join(output,png),'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  const pixel=(x,y)=>[...raw.subarray((y*1280+x)*4,(y*1280+x)*4+4)];
  assert.deepEqual(pixel(960,360),firstTarget);assert.deepEqual(pixel(1040,500),defect);assert.equal(pixel(1210,120)[3],128);assert.equal(pixel(1229,120)[3],0);
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',doc.originalId+'.png')),original);
  const b=await fetch(c.info+'api/package/export',{method:'POST',headers,body:JSON.stringify(onlyFirst)});assert.ok(b.ok,await b.clone().text());
  const copy=await fetch(c.info+'api/package/import',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/zip'},body:await b.arrayBuffer()});
  assert.ok(copy.ok,await copy.clone().text());
  const importedProject=(await copy.json()).project,imported=importedProject.clips[0].stampDocument;
  assert.deepEqual(imported.operations,onlyFirst.clips[0].stampDocument.operations);
  assert.notEqual(imported.rasterId,onlyFirst.clips[0].assetId);
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',imported.originalId+'.png')),original);
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),importedProject.id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector(sel);await p.click(sel);await preview(defect);
  await p.click('#stamp-edit');await p.waitForFunction(()=>!document.querySelector('#stamp-save').disabled);
  await p.select('#stamp-operation','1');assert.equal(await p.$eval('#stamp-operation-enabled',e=>e.checked),false);
  await p.click('#stamp-operation-enabled');
  await p.select('#stamp-operation','0');await p.click('#stamp-operation-enabled');
  assert.deepEqual(await modal(),[base,healedTarget]);await p.click('#stamp-operation-remove');
  assert.equal(await p.$$eval('#stamp-operation option',options=>options.length),1);
  assert.deepEqual(await modal(),[base,healedTarget]);await p.click('#stamp-close');
  assert.deepEqual(c.errors,[]);console.log('GFX-08 retouch stack: Mac Chrome clone/heal, individual visibility, ordering, original and alpha unchanged, undo/redo, native and ZIP, decoded PNG.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
