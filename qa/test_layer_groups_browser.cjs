const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(), ff='/opt/homebrew/bin/ffmpeg';
 try{
  const p=c.page;
  async function post(url,body,headers={}){const r=await fetch(c.info+url,{method:'POST',headers:{'X-Cut-Studio':'local',...headers},body});const value=await r.json();assert.ok(r.ok,JSON.stringify(value));return value;}
  async function upload(color){
   const f=path.join(c.store,color+'.png');execFileSync(ff,['-v','error','-f','lavfi','-i','color='+color+':s=1280x720','-frames:v','1','-threads','1',f]);
   return (await post('api/assets',fs.readFileSync(f),{'Content-Type':'application/octet-stream','X-Filename':color+'.png'})).asset;
  }
  const [red,blue]=await Promise.all([upload('red'),upload('blue')]);
  const raw={version:1,id:'layers-fixture',name:'Layers fixture',width:1280,height:720,fps:30,assets:[red,blue],
     tracks:[{id:'r1',name:'Red lower',type:'visual'},{id:'b1',name:'Blue upper',type:'visual'}],
     clips:[{id:'rc',trackId:'r1',kind:'image',assetId:red.id,start:0,duration:0.5},
            {id:'bc',trackId:'b1',kind:'image',assetId:blue.id,start:0,duration:0.5}]};
  await post('api/save',JSON.stringify(raw),{'Content-Type':'application/json'});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.click('#project-open');await p.waitForSelector('#project-list button');await p.$$eval('#project-list button',buttons=>buttons.find(b=>b.textContent.includes('Layers fixture')).click());
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Layers fixture');
  async function pixel(color){
   await p.waitForFunction(color=>{
     const x=document.querySelector('#viewer-canvas').getContext('2d').getImageData(640,360,1,1).data;
     return color==='red'?x[0]>220&&x[2]<20:x[2]>220&&x[0]<20;
   },{},color);
  }
  await pixel('blue');
  await p.click('#open-layers');assert.deepEqual(await p.$$eval('[data-layer-group]',n=>n.map(r=>r.dataset.layerGroup)),['b1','r1']);
  await p.click('[data-layer-group=b1] .layer-children summary');
  assert.match(await p.$eval('[data-layer-group=b1] .layer-children',e=>e.textContent),/blue.png/);
  await p.$eval('[data-layer-group=b1] .layer-name',e=>{e.value='Renamed top';e.dispatchEvent(new Event('change',{bubbles:true}));});
  await p.click('[data-layer-group=b1] .layer-select');await p.click('[data-layer-group=r1] .layer-select');
  await p.click('#layers-duplicate');
  await p.waitForFunction(()=>document.querySelectorAll('[data-layer-group]').length===4);
  const chosen=await p.$$eval('.layer-select:checked',n=>n.map(x=>x.closest('[data-layer-group]').dataset.layerGroup));
  assert.equal(chosen.length,2);assert.ok(!chosen.includes('b1')&&!chosen.includes('r1'));
  await p.click('#layers-lock');await p.click('#layers-duplicate');
  assert.equal(await p.$$eval('[data-layer-group]',n=>n.length),4);assert.match(await p.$eval('#layers-status',e=>e.textContent),/잠긴/);
  const checked=await p.$$eval('.layer-select:checked',n=>n.map(x=>x.closest('[data-layer-group]').dataset.layerGroup));
  for(const id of checked)await p.click('[data-layer-group="'+id+'"] .layer-select');
  const topCopy=(await p.$$eval('[data-layer-group]',n=>n.map(r=>[r.dataset.layerGroup,r.querySelector('.layer-name').value]))).find(([id,name])=>id!=='b1'&&name.startsWith('Renamed'))[0];
  await p.click('[data-layer-group=b1] .layer-select');await p.click('[data-layer-group="'+topCopy+'"] .layer-select');
  await p.click('#layers-visibility');await p.click('#layers-close');
  await pixel('red');
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects','layers-fixture.cutstudio.json')));
  assert.equal(saved.tracks.length,4);assert.equal(saved.clips.length,4);
  assert.equal(saved.tracks.find(t=>t.id==='b1').name,'Renamed top');
  for(const id of chosen){assert.ok(saved.tracks.find(t=>t.id===id).locked);assert.ok(saved.clips.find(cl=>cl.trackId===id));}
  for(const id of ['b1',topCopy])assert.ok(saved.tracks.find(t=>t.id===id).muted);
  await p.reload({waitUntil:'networkidle0'});await pixel('red');
  await p.click('#open-layers');assert.match(await p.$eval('[data-layer-group="'+topCopy+'"] .layer-state',e=>e.textContent),/잠김.*숨김/);
  await p.click('#layers-close');
  await p.click('#project-export');await p.waitForSelector('#export-link:not([hidden])',{timeout:30000});
  const output=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const x=execFileSync(ff,['-v','error','-i',output,'-vf','crop=2:2:640:360,format=rgb24','-frames:v','1','-f','rawvideo','-']);
  assert.ok(x[0]>220&&x[2]<20,JSON.stringify([...x]));assert.deepEqual(c.errors,[]);
  console.log('GFX-11 real Mac Chrome: layer groups, child names, batch duplicate+lock, lock refusal, visibility/pixels, save and reopen.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
