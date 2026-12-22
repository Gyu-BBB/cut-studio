'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {launch}=require('./test_audio_meter_browser.cjs');
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 process.env.CUT_STUDIO_QA_LOOPBACK_ONLY='1';
 const c=await launch(),p=c.page;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.click('#project-new');await p.type('#new-project-form [name=name]','Enlarged native vector');
  await p.select('#new-project-form [name=profile]','3840x2160');
  await p.click('#new-project-form button[type=submit]');
  await p.click('#vector-layer');await p.select('#vector-kind','pen');await p.click('#vector-node-add');
  const set=(selector,value,event='change')=>p.$eval(selector,(e,v,ev)=>{e.value=String(v);e.dispatchEvent(new Event(ev,{bubbles:true}));},value,event);
  const coordinate=(row,key,value)=>set('.vector-node:nth-child('+row+') [data-node-field="'+key+'"]',value);
  for(const [row,coords] of [[1,[46,47]],[2,[54.23,47.62,48.67,43.67,51.51,44.31]],[3,[50.1,55.11]]])
   for(const [i,v] of coords.entries())await coordinate(row,i,v);
  await p.click('#vector-stroke-toggle');
  await set('#vector-stroke','#0000ff','input');await set('#vector-stroke-width',0.35,'input');
  await set('#vector-fill','#00ff00','input');
  await p.click('#vector-save');
  const finished=()=>p.waitForFunction(()=>!document.querySelector('#vector-dialog').open);
  await finished();
  const save=async()=>{
   const saving=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.request().method()==='POST');
   await p.click('#project-save');const response=await saving;assert.equal(response.status(),200,await response.text());
   const id=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
   return JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  };
  const original=await save();assert.equal(original.clips[0].vectorDocument.fill,'#00ff00');
  await p.reload({waitUntil:'networkidle0'});
  const sel='.tl-clip[data-clip-id="'+original.clips[0].id+'"]';
  await p.click(sel);await p.click('#vector-edit');
  assert.equal(await p.$eval('#vector-fill',e=>e.value),'#00ff00');
  assert.equal(await p.$eval('.vector-node:nth-child(2) [data-node-field="2"]',e=>e.value),'48.67');
  await coordinate(1,0,46.13);await set('#vector-fill','#ff0000','input');
  await p.click('#vector-save');await finished();await set('#inspector [data-clip-field="scale"]',300);
  const project=await save(),clip=project.clips[0],doc=clip.vectorDocument;
  assert.equal(clip.scale,3);
  assert.notEqual(clip.assetId,original.clips[0].assetId);
  assert.deepEqual([doc.width,doc.height,doc.fill,doc.stroke,doc.strokeWidth],[3840,2160,'#ff0000','#0000ff',.0035]);
  assert.deepEqual(doc.nodes[0].slice(0,2),[.4613,.47]);
  const asset=project.assets.find(a=>a.id===clip.assetId);
  const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
  await(await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  async function png(){
   const previous=new Set(fs.readdirSync(downloads));
   await p.click('#export-frame-png');
   for(let i=0;i<100;i++){
    const f=fs.readdirSync(downloads).find(k=>k.endsWith('.png')&&!previous.has(k));
    if(f){const file=path.join(downloads,f);const data=fs.readFileSync(file).toString('base64');fs.unlinkSync(file);return data;}
    await sleep(100);
   }
   throw Error('No PNG download');
  }
  const result=await png();
  const compare=async(data,rotate)=>p.evaluate(async(base64,asset,doc,rotate)=>{
   const load=async src=>{const image=new Image();image.src=src;await image.decode();return image;};
   const [exported,old]=await Promise.all([load('data:image/png;base64,'+base64),load(asset)]);
   const W=3840,H=2160,left=1200,top=500,w=1400,h=1120,scale=3;
   const ctx=()=>{
    const c=document.createElement('canvas');c.width=w;c.height=h;return c.getContext('2d',{willReadFrequently:true});
   };
   const actual=ctx();actual.drawImage(exported,-left,-top);
   const expected=ctx(),legacy=ctx(),nearest=ctx();
   for(const out of [expected,legacy,nearest]) {
    out.translate(W/2-left,H/2-top);out.rotate(rotate*Math.PI/180);out.translate(-W*scale/2,-H*scale/2);
   }
   const pos=(x,y)=>[x*W*scale,y*H*scale];
   // Independently describe the expected outline at final output size.
   const [a,b,d]=doc.nodes,v=new Path2D();
   v.moveTo(...pos(...a));v.bezierCurveTo(...pos(b[2],b[3]),...pos(b[4],b[5]),...pos(...b));v.lineTo(...pos(...d));v.closePath();
   expected.fillStyle='#ff0000';expected.fill(v);expected.strokeStyle='#0000ff';expected.lineJoin='round';expected.lineCap='round';
   expected.lineWidth=H*scale*.0035;expected.stroke(v);
   legacy.drawImage(old,0,0,W*scale,H*scale);
   nearest.imageSmoothingEnabled=false;nearest.drawImage(old,0,0,W*scale,H*scale);
   const alpha=c=>c.getImageData(0,0,w,h).data;
   const A=alpha(actual),E=alpha(expected),L=alpha(legacy),N=alpha(nearest);
   const delta=(x,y)=>{
    let sum=0,different=0;
    for(let i=3;i<x.length;i+=4){const d=Math.abs(x[i]-y[i]);sum+=d;if(d>=8)different++;}
    return {sum,different};
   };
   let red=0,blue=0,transparent=0;
   for(let i=0;i<A.length;i+=4){
    if(A[i]===255&&A[i+2]===0&&A[i+3]===255)red++;
    if(A[i]===0&&A[i+2]===255&&A[i+3]===255)blue++;
    if(A[i+3]===0)transparent++;
   }
   return {dimensions:[exported.width,exported.height],direct:delta(A,E),legacy:delta(A,L),nearest:delta(A,N),red,blue,transparent};
  },data,asset.url,doc,rotate);
  const sharp=await compare(result,0);
  assert.deepEqual(sharp.dimensions,[3840,2160]);
  assert.ok(sharp.red>100000&&sharp.blue>10000&&sharp.transparent>600000,JSON.stringify(sharp));
  assert.ok(sharp.direct.different<30&&sharp.legacy.different>1500&&sharp.nearest.different>1500,JSON.stringify(sharp));
  // Rotation is intentionally still the shared raster compositor. Test via
  // the real inspector and compare the exported alpha to the raster rule.
  await set('#inspector [data-clip-field="rotation"]',10);
  const rotated=await compare(await png(),10);
  assert.ok(rotated.legacy.different<30&&rotated.direct.different>1500,JSON.stringify(rotated));
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({sharp,rotated}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
