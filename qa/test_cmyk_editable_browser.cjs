'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {createHash}=require('node:crypto'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const py=process.env.PYTHON||'python3', ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const localICC='/System/Library/ColorSync/Profiles/sRGB Profile.icc';
const route='/api/color-proof-cmyk';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const file=path.join(c.store,'editable-chart.tiff');
  const reference=JSON.parse(execFileSync(py,['-B',path.join(__dirname,'cmyk_reference_fixture.py'),file],{encoding:'utf8'}));
  const raw=fs.readFileSync(file),media=path.join(c.store,'media');
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.click('#project-new');
  await p.select('#new-project-form [name=profile]','1280x720');
  await p.$eval('#new-project-form [name=name]',el=>el.value='CMYK editable reference');
  await p.click('#new-project-form button[type=submit]');
  const before=fs.readdirSync(media).sort();
  const selectProof=async()=>{
   await p.click('#cmyk-proof-open');
   assert.ok(await p.$eval('#cmyk-proof-import',e=>e.hidden));
   const proof=p.waitForResponse(r=>new URL(r.url()).pathname===route&&r.status()===200);
   await (await p.$('#cmyk-proof-input')).uploadFile(file);
   const response=await proof;
   await p.waitForSelector('#cmyk-proof-import:not([hidden])');
   return response;
  };
  await selectProof();await p.click('#cmyk-proof-close');
  assert.deepEqual(fs.readdirSync(media).sort(),before);
  assert.equal(await p.$$eval('.asset-card,.tl-clip',es=>es.length),0);
  const response=await selectProof();
  const proofPNG=await response.buffer(), revision=response.headers()['x-cut-revision'];
  assert.equal(revision,createHash('sha256').update(raw).digest('hex'));
  const reject=async(data,digest)=>{
   const r=await fetch(c.info+route.slice(1)+'/import',{method:'POST',body:data,headers:{
      'X-Cut-Studio':'local','Content-Type':'application/octet-stream',
      'X-Filename':'editable-chart.tiff','X-Cut-Revision':digest}});
   return [r.status,(await r.json()).reason];
  };
  assert.deepEqual(await reject(raw,'0'.repeat(64)),[409,'changed']);
  const entries=Array.from({length:raw.readUInt16LE(8)},(_,i)=>10+12*i);
  const tag=(data,n)=>entries.find(i=>data.readUInt16LE(i)===n);
  const badProfile=Buffer.from(raw);
  badProfile[badProfile.readUInt32LE(tag(badProfile,34675)+8)+84]^=1;
  const extraSamples=Buffer.from(raw);
  // Ordinary unsupported TIFF declares an extra-sample tag (not native CMYK-only).
  extraSamples.writeUInt16LE(338,tag(extraSamples,274));
  const compression=Buffer.from(raw);compression.writeUInt16LE(5,tag(compression,259)+8);
  for(const [data,reason] of [[badProfile,'unverified'],[extraSamples,'tiff'],[compression,'tiff']]){
   assert.deepEqual(await reject(data,createHash('sha256').update(data).digest('hex')),[422,reason]);
  }
  assert.deepEqual(fs.readdirSync(media).sort(),before);
  const success=p.waitForResponse(r=>new URL(r.url()).pathname===route+'/import'&&r.status()===201);
  await p.click('#cmyk-proof-import');await success;
  await p.waitForFunction(()=>document.querySelector('#cmyk-proof-status').textContent.includes('원본 TIFF는 그대로'));
  assert.ok(await p.$eval('#cmyk-proof-import',e=>e.hidden));
  await p.click('#cmyk-proof-close');
  const mediaAsset=await p.$eval('.asset-card',e=>e.dataset.assetId);
  const added=fs.readdirSync(media).filter(n=>!before.includes(n)).sort();
  assert.deepEqual(added,[mediaAsset+'.json',mediaAsset+'.png']);
  const stored=path.join(media,mediaAsset+'.png');
  assert.ok(fs.readFileSync(stored).equals(proofPNG),'registered PNG bytes must be actual displayed proof');
  const extracted=path.join(c.store,'registered.icc');
  execFileSync('/usr/bin/sips',['-x',extracted,stored]);
  assert.ok(fs.readFileSync(extracted).equals(fs.readFileSync(localICC)));
  const rgb=execFileSync(ff,['-v','error','-i',stored,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']);
  assert.equal(rgb.length,96*16*3);
  const decoded=reference.map((_,i)=>[...rgb.subarray(36*i+18,36*i+21)]);
  const delta=Math.max(...decoded.flatMap((pixel,i)=>pixel.map((v,j)=>Math.abs(v-reference[i][j]))));
  assert.ok(delta<=2,JSON.stringify({decoded,reference,delta}));
  await p.$eval('.asset-add',e=>e.click());
  const field='#inspector [data-clip-field="x"]';
  await p.$eval(field,e=>{e.value='56';e.dispatchEvent(new Event('change',{bubbles:true}));});
  assert.equal(await p.$eval(field,e=>Number(e.value)),56);
  await p.click('#project-save');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  await p.reload({waitUntil:'networkidle0'});
  await p.click('#project-open');
  await p.waitForFunction(()=>[...document.querySelectorAll('#project-list button')].some(e=>e.textContent.includes('CMYK editable reference')));
  await p.$$eval('#project-list button',es=>es.find(e=>e.textContent.includes('CMYK editable reference')).click());
  await p.waitForSelector('.tl-clip[data-kind=image]');
  await p.waitForFunction(()=>!document.querySelector('#open-overlay').open);
  await p.$eval('.tl-clip[data-kind=image]',e=>e.dispatchEvent(new KeyboardEvent('keydown',{key:'Enter',bubbles:true})));
  await p.waitForFunction(sel=>document.querySelector(sel)?.value==='56',{},field);
  assert.equal(await p.$eval(field,e=>Number(e.value)),56);
  await p.$eval('.asset-info',e=>e.click());
  await p.waitForFunction(()=>document.querySelector('#source-screen img')?.naturalWidth===96);
  const chromeRGB=await p.$eval('#source-screen img',im=>{
   const canvas=document.createElement('canvas');canvas.width=96;canvas.height=16;
   const ctx=canvas.getContext('2d',{colorSpace:'srgb'});ctx.drawImage(im,0,0);
   return Array.from({length:8},(_,i)=>[...ctx.getImageData(12*i+6,8,1,1).data]);
  });
  assert.deepEqual(chromeRGB,decoded.map(x=>[...x,255]));
  assert.ok(raw.equals(fs.readFileSync(file)));
  assert.deepEqual(c.errors,[]);
  console.log('CMYK editable source, exact proof PNG and sRGB ICC, max Little CMS Δ'+delta+', Chrome saved/reopened/edited image, no original changes.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
