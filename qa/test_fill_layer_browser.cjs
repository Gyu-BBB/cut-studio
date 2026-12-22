const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),p=c.page,ff='/opt/homebrew/bin/ffmpeg';
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.click('#project-new');
  await p.type('#new-project-form [name=name]','Fill fixture');await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  const set=(selector,value,event='change')=>p.$eval(selector,(e,v,ev)=>{e.value=String(v);e.dispatchEvent(new Event(ev,{bubbles:true}));},value,event);
  const finish=async()=>{await p.click('#fill-layer-save');await p.waitForFunction(()=>!document.querySelector('#fill-layer-dialog').open);};
  const expect=async(x,y,dominant)=>{
    await p.waitForFunction((x,y,i)=>{const d=document.querySelector('#viewer-canvas').getContext('2d').getImageData(x,y,1,1).data;return d[i]>200&&d[(i+1)%3]<50&&d[(i+2)%3]<50;},{},x,y,dominant);
  };
  const save=async()=>{
    await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
    return fs.readdirSync(path.join(c.store,'projects')).map(f=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',f)))).find(o=>o.name==='Fill fixture');
  };
  await p.click('#fill-layer-open');await set('#fill-layer-first','#00ff00','input');await finish();await expect(100,100,1);
  await p.click('#add-track');await p.click('#fill-layer-open');await p.select('#fill-layer-mode','gradient');
  const sample=await p.$eval('#fill-layer-preview',e=>{
    const d=e.getContext('2d');return [10, e.width-11].map(x=>[...d.getImageData(x,e.height/2,1,1).data]);
  });assert.ok(sample[0][0]>235&&sample[1][2]>235);
  await finish();await p.waitForSelector('#inspector [data-clip-field="maskShape"]');
  await p.select('#inspector [data-clip-field="maskShape"]','rectangle');
  await set('#inspector [data-clip-field="maskWidth"]',60);await set('#inspector [data-clip-field="maskHeight"]',50);
  const initial=await save(),old=initial.clips.find(q=>q.fillDocument.mode==='gradient');
  assert.equal(old.maskShape,'rectangle');assert.equal(old.maskWidth,.6);assert.equal(old.maskHeight,.5);
  await p.reload({waitUntil:'networkidle0'});const sel='.tl-clip[data-clip-id="'+old.id+'"]';
  await p.waitForSelector(sel);await p.click(sel);await p.click('#fill-layer-edit');
  assert.equal(await p.$eval('#fill-layer-mode',e=>e.value),'gradient');
  await p.select('#fill-layer-mode','checker');await set('#fill-layer-size',64,'input');await finish();
  const result=await save(),clip=result.clips.find(c=>c.id===old.id);
  assert.equal(clip.fillDocument.mode,'checker');assert.equal(clip.fillDocument.size,64);assert.notEqual(clip.assetId,old.assetId);
  for(const key of ['maskShape','maskX','maskY','maskWidth','maskHeight'])assert.equal(clip[key],old[key]);
  const toggle=async()=>{
    await p.click('#open-layers');await p.click('[data-layer-group="'+clip.trackId+'"] .layer-select');
    await p.click('#layers-visibility');await p.click('#layers-close');
  };
  await toggle();await expect(448,352,1);
  await toggle();await expect(448,352,0);await expect(520,352,2);await expect(40,352,1);
  const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.click('#export-frame-png');
  let file;
  for(let i=0;i<100&&!file;i++){file=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));if(!file)await new Promise(r=>setTimeout(r,100));}
  assert.ok(file);
  const raw=execFileSync(ff,['-v','error','-i',path.join(downloads,file),'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:1280*720*4+65536});
  const pix=(x,y)=>[...raw.subarray((y*1280+x)*4,(y*1280+x)*4+4)];
  assert.deepEqual(pix(448,352),[255,0,0,255]);assert.deepEqual(pix(520,352),[0,0,255,255]);assert.deepEqual(pix(40,352),[0,255,0,255]);
  assert.deepEqual(c.errors,[]);
  console.log('GFX-14 fill subset: Mac Chrome solid/gradient/checker, masked project save/reopen and mute/restore; actual frame PNG exact lower/background + masked checker pixels.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
