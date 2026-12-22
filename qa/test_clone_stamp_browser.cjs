const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),p=c.page;
 try{
   await p.goto(c.info,{waitUntil:'networkidle0'});
   const encoded=await p.evaluate(()=>{
     const out=document.createElement('canvas');out.width=320;out.height=180;const g=out.getContext('2d');
     g.fillStyle='#0055bb';g.fillRect(0,0,320,180);g.fillStyle='#e01050';g.fillRect(52,62,56,56);
     return out.toDataURL().split(',')[1];
   });
   const original=Buffer.from(encoded,'base64'),imagePath=path.join(c.store,'clone-synthetic.png');fs.writeFileSync(imagePath,original);
   await p.click('#project-new');await p.type('#new-project-form [name=name]','Clone stamp fixture');
   await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
   await (await p.$('#media-input')).uploadFile(imagePath);await p.waitForSelector('.asset-card .asset-add');await p.click('.asset-card .asset-add');
   await p.click('#stamp-edit');await p.waitForSelector('#stamp-dialog[open]');
   await p.waitForFunction(()=>document.querySelector('#stamp-canvas').getContext('2d').getImageData(0,0,1,1).data[2]===187);
   const bounds=await (await p.$('#stamp-canvas')).boundingBox(), hit=(x,y)=>p.mouse.click(bounds.x+x*bounds.width/320,bounds.y+y*bounds.height/180);
   await hit(80,90);await hit(240,90);
   const modal=async()=>p.$eval('#stamp-canvas',e=>[...e.getContext('2d').getImageData(240,90,1,1).data]);
   assert.deepEqual(await modal(),[224,16,80,255]);await p.click('#stamp-before');
   assert.deepEqual(await modal(),[0,85,187,255]);
   await p.click('#stamp-save');await p.waitForFunction(()=>!document.querySelector('#stamp-dialog').open);
   const save=async()=>{
     const response=p.waitForResponse(r=>r.url().endsWith('/api/save')&&r.request().method()==='POST');
     await p.click('#project-save');assert.ok((await response).ok());
     await p.waitForFunction(()=>!document.querySelector('#project-save').disabled&&document.querySelector('#project-status').textContent.includes('저장했어요'));
     return fs.readdirSync(path.join(c.store,'projects')).map(f=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',f)))).find(p=>p.name==='Clone stamp fixture');
   };
   const result=await save(),clip=result.clips[0],doc=clip.stampDocument;assert.equal(clip.assetId,doc.rasterId);
   assert.ok(doc.enabled&&doc.radius===16&&doc.source.every((v,i)=>Math.abs(v-[80,90][i])<=1)&&doc.target.every((v,i)=>Math.abs(v-[240,90][i])<=1));
   assert.deepEqual(fs.readFileSync(path.join(c.store,'media',doc.originalId+'.png')), original);
   await p.reload({waitUntil:'networkidle0'});
   const sel='.tl-clip[data-clip-id="'+clip.id+'"]';await p.waitForSelector(sel);await p.click(sel);
   const pixels=async wanted=>p.waitForFunction(w=>JSON.stringify([...document.querySelector('#viewer-canvas').getContext('2d').getImageData(960,360,1,1).data])===JSON.stringify(w),{timeout:4000},wanted);
   await pixels([224,16,80,255]);
   await p.click('#stamp-toggle');await pixels([0,85,187,255]);
   const off=await save();assert.equal(off.clips[0].assetId,doc.originalId);assert.deepEqual(off.clips[0].stampDocument,{...doc,enabled:false});
   await p.reload({waitUntil:'networkidle0'});await p.waitForSelector(sel);await p.click(sel);
   await pixels([0,85,187,255]);
   for(let i=0;i<2;i++){
     await p.click('#stamp-toggle');await pixels([224,16,80,255]);
     await p.click('#stamp-toggle');await pixels([0,85,187,255]);
   }
   await p.click('#stamp-toggle');await pixels([224,16,80,255]);
   const on=await save();assert.equal(on.clips[0].assetId,doc.rasterId);
   const folder=path.join(c.store,'stamp-download');fs.mkdirSync(folder);
   await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:folder});
   await p.click('#export-frame-png');let out;
   for(let i=0;i<100&&!out;i++){out=fs.readdirSync(folder).find(n=>n.endsWith('.png'));if(!out)await new Promise(r=>setTimeout(r,100));}
   assert.ok(out);
   const raw=execFileSync('/opt/homebrew/bin/ffmpeg',['-v','error','-i',path.join(folder,out),'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
   const rgba=(x,y)=>[...raw.subarray((y*1280+x)*4,(y*1280+x)*4+4)];
   assert.deepEqual(rgba(320,360),[224,16,80,255]);assert.deepEqual(rgba(960,360),[224,16,80,255]);assert.deepEqual(rgba(1080,360),[0,85,187,255]);
   const pack=await fetch(c.info+'api/package/export',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(off)});
   assert.ok(pack.ok,await pack.clone().text());
   const copy=await fetch(c.info+'api/package/import',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/zip'},body:await pack.arrayBuffer()});
   assert.ok(copy.ok,await copy.clone().text());const revived=(await copy.json()).project.clips[0];
   assert.equal(revived.assetId,revived.stampDocument.originalId);assert.notEqual(revived.stampDocument.rasterId,doc.rasterId);
   assert.deepEqual(fs.readFileSync(path.join(c.store,'media',revived.assetId+'.png')),original);assert.deepEqual(c.errors,[]);
   console.log('GFX-08 native clone stamp: Mac Chrome before/after toggle, save/reopen, PNG decode and disabled package round trip.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
