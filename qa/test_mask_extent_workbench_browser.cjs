'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ffmpeg=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const model=require('../static/mask-extent-workbench.js');
(async()=>{
 process.env.CUT_STUDIO_EXPERIMENTAL_MASK_EXTENT='1';
 const c=await launch(),p=c.page;
 try{
   const fixture=path.join(c.store,'extent-ui-fixture.png'),width=320,height=180;
   execFileSync(ffmpeg,['-v','error','-f','lavfi','-i','color=red:size=320x180','-frames:v','1','-threads','1',fixture]);
   const before=await fetch(c.info+'api/projects').then(r=>r.json()),assetBytes=fs.readFileSync(fixture);
   await p.goto(c.info+'mask-extent-workbench.html',{waitUntil:'networkidle0'});
   const set=async(id,val)=>p.$eval('#extent-'+id,(e,v)=>{e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}));},String(val));
   const click=id=>p.click('#extent-'+id);
   const ready=id=>p.waitForFunction(id=>!document.getElementById('extent-'+id).disabled,{},id);
   await p.waitForSelector('#extent-source-check');
   assert.equal(await p.$eval('#extent-language',n=>n.value),'ko');
   assert.equal(await p.$eval('#extent-create',n=>n.disabled),true);
   const file=await p.$('#extent-file');await file.uploadFile(fixture);
   await ready('register');await click('register');await ready('create');
   const assetId=await p.$eval('#extent-asset',n=>n.value);assert.ok(assetId);
   await click('source-check');await ready('create');
   await set('duration',11);await click('create');await p.waitForSelector('#extent-editor:not([hidden])');await ready('preview');
   const id=await p.$eval('#extent-id',n=>n.value);assert.match(id,/^[a-f0-9]{32}$/);
   const edit=async(frame,field,val)=>{
     await p.$eval(`tr[data-key-frame="${frame}"] input[data-field="${field}"]`,(n,v)=>{n.value=v;n.dispatchEvent(new Event('change',{bubbles:true}));},String(val));
   };
   await edit(0,'width',.2);await edit(0,'height',.6);await edit(10,'width',.8);await edit(10,'height',.2);
   assert.equal(await p.$eval('#extent-preview',n=>n.disabled),true);
   await set('frame',5);await click('add');
   assert.equal(Number(await p.$eval('tr[data-key-frame="5"] input[data-field="width"]',n=>n.value)),.5);
   assert.ok(Math.abs(Number(await p.$eval('tr[data-key-frame="5"] input[data-field="height"]',n=>n.value))-.4)<1e-12);
   await edit(5,'height',.3);
   await click('save');await ready('preview');
   const loaded=await fetch(c.info+'api/mask-extent/projects/'+id).then(r=>r.json()),doc=loaded.project.document;
   assert.equal(doc.keys.length,3);assert.deepEqual(model.sample(doc,5),{x:.5,y:.5,width:.5,height:.3});
   await set('frame',5);await click('preview');await p.waitForFunction(()=>document.querySelector('#extent-canvas').dataset.frame==='5');
   const witness=()=>p.$eval('#extent-canvas',c=>{const {data}=c.getContext('2d').getImageData(0,0,c.width,c.height);let opaque=0,transparent=0;
      for(let i=3;i<data.length;i+=4){opaque+=data[i]===255;transparent+=data[i]===0;}
      return {opaque,transparent,center:data[(Math.floor(c.height/2)*c.width+Math.floor(c.width/2))*4+3],corner:data[3]};});
   const expected=shape=>{const k=model.sample(doc,5);let n=0;for(let y=0;y<height;y++)for(let x=0;x<width;x++){const dx=((x+.5)/width-k.x)/(k.width/2),dy=((y+.5)/height-k.y)/(k.height/2);if(shape==='rectangle'?Math.abs(dx)<=1&&Math.abs(dy)<=1:dx*dx+dy*dy<=1)n++;}return {opaque:n,transparent:width*height-n,center:255,corner:0};};
   assert.deepEqual(await witness(),expected('rectangle'));
   await p.select('#extent-language','en');assert.match(await p.$eval('h1',e=>e.textContent),/Mask extent keyframes/);
   await set('shape','ellipse');await click('save');await ready('preview');
   await set('frame',5);await click('preview');await p.waitForFunction(()=>document.querySelector('#extent-canvas').dataset.frame==='5');
   assert.deepEqual(await witness(),expected('ellipse'));
   await p.reload({waitUntil:'networkidle0'});await set('id',id);await click('open');await p.waitForSelector('#extent-editor:not([hidden])');
   assert.equal(await p.$eval('#extent-shape',n=>n.value),'ellipse');
   assert.equal(Number(await p.$eval('tr[data-key-frame="5"] input[data-field="height"]',n=>n.value)),.3);
   await set('frame',5);await click('preview');await p.waitForFunction(()=>document.querySelector('#extent-canvas').dataset.frame==='5');
   assert.deepEqual(await witness(),expected('ellipse'));
   // A silent H264 source uses the selected source offset, not project frame zero.
   const video=path.join(c.store,'extent-ui-fixture.mp4');
   execFileSync(ffmpeg,['-v','error','-f','lavfi','-i','color=red:size=320x180:rate=30:duration=0.2','-f','lavfi','-i','color=blue:size=320x180:rate=30:duration=0.2','-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[out]','-map','[out]','-c:v','libx264','-pix_fmt','yuv420p','-r','30','-movflags','+faststart',video]);
   const videoBytes=fs.readFileSync(video),vf=await p.$('#extent-file');await vf.uploadFile(video);
   await ready('register');await click('register');await ready('create');await set('source-in',4);await set('duration',8);
   await click('create');await ready('preview');assert.notEqual(await p.$eval('#extent-id',n=>n.value),id);
   await set('frame',5);await click('preview');await p.waitForFunction(()=>document.querySelector('#extent-canvas').dataset.frame==='5');
   const center=await p.$eval('#extent-canvas',c=>[...c.getContext('2d').getImageData(c.width/2,c.height/2,1,1).data]);
   assert.ok(center[2]>200&&center[0]<50&&center[3]===255,JSON.stringify(center));assert.ok(videoBytes.equals(fs.readFileSync(video)));
   assert.deepEqual(await fetch(c.info+'api/projects').then(r=>r.json()),before);
   assert.ok(assetBytes.equals(fs.readFileSync(fixture)));assert.deepEqual(c.errors,[]);
   console.log('PASS protected extent native UI: actual rectangle/ellipse alpha witnesses, independent widths/heights, saved/reopened exact keys, ordinary store unchanged');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
