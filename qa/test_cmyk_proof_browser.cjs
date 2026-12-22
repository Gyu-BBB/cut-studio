'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3';
const srgb='/System/Library/ColorSync/Profiles/sRGB Profile.icc';

(async()=>{
 const c=await launch(),p=c.page;
 try{
  const original=path.join(c.store,'profiled-reference.tif');
  const reference=JSON.parse(execFileSync(py,['-B',path.join(__dirname,'cmyk_reference_fixture.py'),original],{encoding:'utf8'}));
  const bytes=fs.readFileSync(original);
  assert.match(execFileSync('/usr/bin/sips',['-g','space','-g','profile',original],{encoding:'utf8'}),/space: CMYK\n\s+profile: Generic CMYK Profile/);
  const responsePath='/api/color-proof-cmyk';
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.click('#new-project-form button[type=submit]');
  const inventory=()=>Promise.all(['media','projects','exports'].map(d=>fs.promises.readdir(path.join(c.store,d)))).then(x=>x.map(a=>a.sort()));
  const before=await inventory();
  await p.click('#cmyk-proof-open');
  await p.waitForSelector('#cmyk-proof-dialog[open]');
  const [result]=await Promise.all([p.waitForResponse(r=>new URL(r.url()).pathname===responsePath&&r.status()===200),
    (await p.$('#cmyk-proof-input')).uploadFile(original)]);
  await p.waitForSelector('#cmyk-proof-image:not([hidden])');
  assert.match(await p.$eval('#cmyk-proof-status',e=>e.textContent),/Generic CMYK · 프루프: sRGB/);
  const dest=path.join(c.store,'proof.png');fs.writeFileSync(dest,await result.buffer());
  execFileSync('/usr/bin/sips',['-x',dest+'.icc',dest]);
  assert.deepEqual(fs.readFileSync(dest+'.icc'),fs.readFileSync(srgb));
  const rgb=execFileSync(ff,['-v','error','-xerror','-i',dest,'-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']);
  assert.equal(rgb.length,96*16*3);
  const samples=reference.map((_,i)=>[...rgb.subarray(36*i+18,36*i+21)]);
  const error=Math.max(...samples.flatMap((pixel,i)=>pixel.map((v,j)=>Math.abs(v-reference[i][j]))));
  assert.ok(error<=2,JSON.stringify({error,samples,reference}));
  const screen=await p.$eval('#cmyk-proof-image',img=>{
   const cv=document.createElement('canvas');cv.width=img.naturalWidth;cv.height=img.naturalHeight;
   const ctx=cv.getContext('2d',{colorSpace:'srgb'});ctx.drawImage(img,0,0);
   return Array.from({length:8},(_,i)=>[...ctx.getImageData(12*i+6,8,1,1).data]);
  });
  assert.deepEqual(screen,samples.map(x=>[...x,255]));
  await p.click('#cmyk-proof-close');
  await p.select('#ui-language','en');
  await p.click('#cmyk-proof-open');
  assert.match(await p.$eval('#cmyk-proof-detail',e=>e.textContent),/not a print or paper-white simulation/);
  const invalids=[];
  function entries(data){return Array.from({length:data.readUInt16LE(8)},(_,i)=>10+12*i);}
  const at=(data,tag)=>entries(data).find(i=>data.readUInt16LE(i)===tag);
  const jpeg=Buffer.from(bytes);jpeg.writeUInt16LE(7,at(jpeg,259)+8);invalids.push([jpeg,'Unsupported TIFF structure']);
  const noICC=Buffer.from(bytes);noICC.writeUInt16LE(305,at(noICC,34675));invalids.push([noICC,'Unsupported TIFF structure']);
  const ink=Buffer.from(bytes);ink.writeUInt16LE(2,at(ink,332)+8);invalids.push([ink,'Unsupported TIFF structure']);
  const changed=Buffer.from(bytes);changed[changed.readUInt32LE(at(changed,34675)+8)+84]^=1;invalids.push([changed,'does not match']);
  const multi=Buffer.from(bytes);multi.writeUInt32LE(8,10+12*entries(multi).length);invalids.push([multi,'Unsupported TIFF structure']);
  const bounds=Buffer.from(bytes);bounds.writeUInt32LE(2049,at(bounds,256)+8);invalids.push([bounds,'2048 pixels']);
  const alias=Buffer.from(bytes);alias.writeUInt32LE(alias.readUInt32LE(at(alias,34675)+8),at(alias,273)+8);invalids.push([alias,'structure could not be verified']);
  for(const [i,[bad,hint]] of invalids.entries()){
   const f=path.join(c.store,'invalid-'+i+'.tif');fs.writeFileSync(f,bad);
   const [res]=await Promise.all([p.waitForResponse(r=>new URL(r.url()).pathname===responsePath&&r.status()===422),
     (await p.$('#cmyk-proof-input')).uploadFile(f)]);
   assert.equal(res.status(),422);
   await p.waitForFunction(label=>document.querySelector('#cmyk-proof-status').textContent.includes(label),{},hint);
   assert.equal(await p.$eval('#cmyk-proof-image',e=>e.hidden),true);
  }
  assert.deepEqual(fs.readFileSync(original),bytes);
  assert.deepEqual(await inventory(),before);
  assert.equal(await p.$$eval('.asset-card,.tl-clip',items=>items.length),0);
  assert.deepEqual(c.errors,[]);
  console.log('ColorSync CMYK TIFF: exact sRGB ICC, browser and decoded samples equal, max independent Little CMS delta '+error+'/255, seven explicit refusals, no original/project/media mutation.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
