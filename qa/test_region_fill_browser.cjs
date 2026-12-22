const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),ff='/opt/homebrew/bin/ffmpeg';
 try{
  const p=c.page;await p.goto(c.info,{waitUntil:'networkidle0'});
  const encoded=await p.evaluate(()=>{const x=document.createElement('canvas');x.width=320;x.height=180;const g=x.getContext('2d');g.fillStyle='#00ee00';g.fillRect(0,0,272,180);g.fillStyle='rgba(0,238,0,.5)';g.fillRect(272,0,16,180);return x.toDataURL().split(',')[1];});
  const original=Buffer.from(encoded,'base64'), name=path.join(c.store,'selection-original.png');
  fs.writeFileSync(name,original);
  await p.click('#project-new');await p.type('#new-project-form [name=name]','Selection fixture');
  await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(name);await p.waitForSelector('.asset-card .asset-add');await p.click('.asset-card .asset-add');
  await p.waitForSelector('#region-edit');await p.click('#region-edit');await p.waitForFunction(()=>!document.querySelector('#region-save').disabled);
  const setColor=value=>p.$eval('#region-color',(e,v)=>{e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}));},value);
  const box=await (await p.$('#region-canvas')).boundingBox();
  const at=(x,y)=>[box.x+x*box.width,box.y+y*box.height];
  await setColor('#ff0000');await p.mouse.move(...at(.25,.25));await p.mouse.down();await p.mouse.move(...at(.75,.75),{steps:5});await p.mouse.up();
  await p.click('#region-save');await p.waitForFunction(()=>!document.querySelector('#region-dialog').open);
  const save=async()=>{
   await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
   return fs.readdirSync(path.join(c.store,'projects')).map(f=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',f)))).find(p=>p.name==='Selection fixture');
  };
  const first=await save(),clip=first.clips[0];assert.equal(clip.regionDocument.mode,'rectangle');
  assert.ok(clip.regionDocument.bounds.every((v,i)=>Math.abs(v-[.25,.25,.5,.5][i])<.015));assert.equal(clip.regionDocument.color,'#ff0000');
  assert.notEqual(clip.assetId,clip.regionDocument.originalId);
  await p.reload({waitUntil:'networkidle0'});const sel='.tl-clip[data-clip-id="'+clip.id+'"]';await p.waitForSelector(sel);await p.click(sel);await p.click('#region-edit');
  await p.waitForFunction(()=>!document.querySelector('#region-save').disabled);
  assert.equal(await p.$eval('#region-mode',e=>e.value),'rectangle');
  assert.equal(await p.$eval('#region-color',e=>e.value),'#ff0000');
  await p.select('#region-mode','lasso');
  for(const pt of [[.30,.30],[.70,.30],[.50,.78]])await p.mouse.click(...at(...pt));
  await p.click('#region-invert');await setColor('#0000ff');
  await p.click('#region-save');await p.waitForFunction(()=>!document.querySelector('#region-dialog').open);
  const result=await save(),d=result.clips[0].regionDocument;
  assert.equal(d.mode,'lasso');assert.equal(d.vertices.length,3);assert.ok(d.invert);
  assert.deepEqual(d.bounds,clip.regionDocument.bounds);assert.equal(d.color,'#0000ff');
  assert.ok(fs.readFileSync(path.join(c.store,'media',d.originalId+'.png')).equals(original));
  const output=path.join(c.store,'region-downloads');fs.mkdirSync(output);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:output});
  await p.click('#export-frame-png');
  let png;
  for(let i=0;i<100&&!png;i++){png=fs.readdirSync(output).find(n=>n.endsWith('.png'));if(!png)await new Promise(r=>setTimeout(r,100));}
  assert.ok(png);
  const raw=execFileSync(ff,['-v','error','-i',path.join(output,png),'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  const rgba=(x,y)=>[...raw.subarray((y*1280+x)*4,(y*1280+x)*4+4)];
  assert.deepEqual(rgba(640,300),[0,238,0,255]);assert.deepEqual(rgba(180,150),[0,0,255,255]);
  assert.equal(rgba(1175,300)[3],0);assert.equal(rgba(1120,300)[3],128);
  // Package roundtrip reassigns both the filled raster and its original source.
  const headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
  const pack=await fetch(c.info+'api/package/export',{method:'POST',headers,body:JSON.stringify(result)});
  assert.ok(pack.ok,await pack.clone().text());
  const copied=await fetch(c.info+'api/package/import',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/zip'},body:await pack.arrayBuffer()});
  assert.ok(copied.ok,await copied.clone().text());
  const round=(await copied.json()).project, k=round.clips[0].regionDocument.originalId;
  assert.notEqual(k,d.originalId);assert.ok(round.assets.some(a=>a.id===k));
  assert.ok(fs.readFileSync(path.join(c.store,'media',k+'.png')).equals(original));
  assert.deepEqual(c.errors,[]);
  console.log('GFX-12 real Mac Chrome rectangle and polygon, exact preserved selection, editable reopen, alpha-safe inverted fill and package remap.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
