const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),ff='/opt/homebrew/bin/ffmpeg';
 try{
  const p=c.page;
  const result=path.join(c.store,'background.png');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=0x00ff00:s=320x180','-frames:v','1','-threads','1',result]);
  const originals=fs.readFileSync(result);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.click('#project-new');
  await p.type('#new-project-form [name=name]','Brush persistence');await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Brush persistence'&&!document.querySelector('#new-project-form').closest('dialog')?.open);
  await (await p.$('#media-input')).uploadFile(result);
  await p.waitForSelector('.asset-card .asset-add');
  await p.$eval('.asset-card .asset-add',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForSelector('.tl-clip[data-kind=image]');await p.click('#add-track');await p.click('#paint-layer');
  const ink=await p.$('#paint-ink'); const box=await ink.boundingBox();assert.ok(box?.width&&box?.height);
  const coords=[[.24,.40],[.72,.59]];
  for(const [i,color] of ['#ff0000','#0000ff'].entries()){
   await p.$eval('#paint-color',(e,v)=>{e.value=v;},color);
   await p.mouse.click(box.x+box.width*coords[i][0],box.y+box.height*coords[i][1]);
  }
  assert.equal(await p.$$eval('#paint-strokes li',rows=>rows.length),2);
  await p.click('#paint-add');await p.waitForFunction(()=>!document.querySelector('#paint-dialog').open&&document.querySelectorAll('.tl-clip[data-kind=image]').length===2);
  const save=async()=>{
   const sent=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');assert.equal((await sent).status(),200);await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
   return fs.readdirSync(path.join(c.store,'projects')).map(f=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',f)))).find(o=>o.name==='Brush persistence');
  };
  const saved=await save(),old=saved.clips.find(c=>c.brushDocument);assert.ok(old);
  assert.deepEqual(old.brushDocument.strokes.map(s=>s.color),['#ff0000','#0000ff']);
  const oldFile=path.join(c.store,'media',old.assetId+'.png'),oldBytes=fs.readFileSync(oldFile);
  const originalAsset=saved.assets.find(a=>a.name==='background.png');
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id="'+old.id+'"]');
  await p.click('.tl-clip[data-clip-id="'+old.id+'"]');await p.click('#paint-edit');
  assert.equal(await p.$$eval('#paint-strokes li',rows=>rows.length),2);
  if(!await p.$eval('#paint-stroke-sheet',n=>n.open))await p.click('#paint-stroke-sheet summary');
  await p.$eval('#paint-strokes li:first-child button',n=>n.focus());await p.keyboard.press('Enter');
  assert.equal(await p.$$eval('#paint-strokes li',rows=>rows.length),1);
  await p.click('#paint-add');await p.waitForFunction(()=>!document.querySelector('#paint-dialog').open);
  const updated=await save(),revised=updated.clips.find(c=>c.id===old.id);assert.notEqual(revised.assetId,old.assetId);
  assert.deepEqual(revised.brushDocument.strokes,[old.brushDocument.strokes[1]]);
  assert.ok(fs.readFileSync(oldFile).equals(oldBytes));assert.ok(fs.readFileSync(path.join(c.store,'media',originalAsset.id+'.png')).equals(originals));
  const pixels=await p.waitForFunction(coords=>{
    const cn=document.querySelector('#viewer-canvas'),g=cn.getContext('2d');
    const rgb=coords.map(([x,y])=>[...g.getImageData(Math.round(cn.width*x),Math.round(cn.height*y),1,1).data].slice(0,3));
    return rgb[0][1]>220&&rgb[0][0]<20&&rgb[1][2]>220&&rgb[1][0]<20&&rgb[1][1]<20;
  },{},coords);assert.ok(pixels);
  // The same immutable edited raster used by the timeline is baked into the exported frame.
  const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.click('#export-frame-png');
  let png;
  for(let i=0;i<100&&!png;i++){png=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));if(!png)await new Promise(r=>setTimeout(r,100));}
  assert.ok(png);
  const rgb=coords.map(([x,y])=>[...execFileSync(ff,['-v','error','-i',path.join(downloads,png),'-vf','crop=1:1:'+Math.round(1280*x)+':'+Math.round(720*y)+',format=rgb24','-frames:v','1','-f','rawvideo','-'])]);
  assert.ok(rgb[0][1]>220&&rgb[0][0]<20&&rgb[1][2]>220&&rgb[1][0]<20&&rgb[1][1]<20,JSON.stringify(rgb));assert.deepEqual(c.errors,[]);
  console.log('GFX-05 Mac Chrome: save/reopen native brush strokes, delete first only, unchanged originals and prior raster, editor + downloaded PNG retain second.',rgb);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
