const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),ff='/opt/homebrew/bin/ffmpeg';
 try{
  const p=c.page;await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.click('#project-new');await p.type('#new-project-form [name=name]','Editable pen fixture');await p.select('#new-project-form [name=profile]','1280x720');
  await p.click('#new-project-form button[type=submit]');
  await p.click('#vector-layer');
  const kinds=await p.$$eval('#vector-kind option',el=>el.map(x=>x.value));assert.deepEqual(kinds,['rectangle','ellipse','pen']);
  await p.select('#vector-kind','ellipse');
  assert.ok(await p.$eval('#vector-canvas',e=>e.getContext('2d').getImageData(e.width/2,e.height/2,1,1).data[3]>200));
  await p.select('#vector-kind','pen');await p.click('#vector-node-add');
  const set=async(selector,value,event='change')=>p.$eval(selector,(e,v,ev)=>{e.value=String(v);e.dispatchEvent(new Event(ev,{bubbles:true}));},value,event);
  const coordinate=(row,key,value)=>set('.vector-node:nth-child('+row+') [data-node-field="'+key+'"]',value);
  for(const [row,nodes] of [[1,[39,42]],[2,[61,42,44,36,56,36]],[3,[50,66]]]){
    for(const [k,value] of nodes.entries())await coordinate(row,k,value);
  }
  await p.click('#vector-stroke-toggle');await set('#vector-stroke','#0000ff','input');
  await set('#vector-fill','#00ff00','input');await p.click('#vector-save');
  await p.waitForFunction(()=>!document.querySelector('#vector-dialog').open&&document.querySelector('.tl-clip[data-kind=image]'));
  const save=async()=>{
   await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
   return fs.readdirSync(path.join(c.store,'projects')).map(f=>JSON.parse(fs.readFileSync(path.join(c.store,'projects',f)))).find(o=>o.name==='Editable pen fixture');
  };
  const initial=await save(),old=initial.clips[0];assert.equal(old.vectorDocument.kind,'pen');
  assert.equal(old.vectorDocument.width,2560);assert.equal(old.vectorDocument.height,1440);
  assert.deepEqual(old.vectorDocument.nodes[1],[.61,.42,.44,.36,.56,.36,true]);
  assert.equal(old.vectorDocument.fill,'#00ff00');assert.equal(old.vectorDocument.stroke,'#0000ff');
  await p.reload({waitUntil:'networkidle0'});
  const selector='.tl-clip[data-clip-id="'+old.id+'"]';await p.waitForSelector(selector);await p.click(selector);await p.click('#vector-edit');
  assert.equal(await p.$eval('#vector-fill',n=>n.value),'#00ff00');
  assert.equal(await p.$eval('.vector-node:nth-child(2) [data-node-field="2"]',n=>n.value),'44');
  await coordinate(1,0,42);await set('#vector-fill','#ff0000','input');
  await p.click('#vector-save');await p.waitForFunction(()=>!document.querySelector('#vector-dialog').open);
  await set('#inspector [data-clip-field="scale"]',200);
  const changed=await save(),clip=changed.clips[0];assert.equal(clip.scale,2);
  assert.equal(clip.vectorDocument.nodes[0][0],.42);assert.equal(clip.vectorDocument.fill,'#ff0000');
  assert.equal(clip.vectorDocument.stroke,'#0000ff');assert.notEqual(clip.assetId,old.assetId);
  assert.ok(fs.existsSync(path.join(c.store,'media',old.assetId+'.png')));
  const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.click('#export-frame-png');
  let png;
  for(let i=0;i<100&&!png;i++){png=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));if(!png)await new Promise(r=>setTimeout(r,100));}
  assert.ok(png);
  const rgba=(x,y)=>[...execFileSync(ff,['-v','error','-i',path.join(downloads,png),'-vf','crop=1:1:'+x+':'+y+',format=rgba','-frames:v','1','-f','rawvideo','-'])];
  const inner=rgba(640,360),edge=rgba(820,360),outer=rgba(925,360);
  assert.ok(inner[0]>220&&inner[1]<20&&inner[3]>220&&edge[2]>220&&edge[0]<20&&edge[3]>220&&outer[3]===0,JSON.stringify({inner,edge,outer}));
  assert.deepEqual(c.errors,[]);
  console.log('GFX-13 Mac Chrome: editable pen control points, distinct fill/stroke, 2× output working raster and downloaded alpha frame; native save/reopen.',inner,edge,outer);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
