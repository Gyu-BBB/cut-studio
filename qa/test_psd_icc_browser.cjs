const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const srgbPath='/System/Library/ColorSync/Profiles/sRGB Profile.icc';
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function pngICC(file){
 const bytes=fs.readFileSync(file);let i=8;
 while(i<bytes.length){
  const size=bytes.readUInt32BE(i),type=bytes.toString('ascii',i+4,i+8);i+=8;
  if(type==='iCCP'){
   const payload=bytes.subarray(i,i+size),j=payload.indexOf(0);
   assert.ok(j>0&&payload[j+1]===0);
   return zlib.inflateSync(payload.subarray(j+2));
  }
  i+=size+4;
 }
 return null;
}
function psdICC(file){
 const src=fs.readFileSync(file);
 const resources=26+4+src.readUInt32BE(26),end=resources+4+src.readUInt32BE(resources);let pos=resources+4;
 while(pos<end){
  assert.equal(src.toString('ascii',pos,pos+4),'8BIM');
  const id=src.readUInt16BE(pos+4),name=src[pos+6];
  pos+=6+name+1+(name+1)%2;
  const length=src.readUInt32BE(pos);pos+=4;
  if(id===1039)return src.subarray(pos,pos+length);
  pos+=length+length%2;
 }
 return null;
}
(async()=>{
 const c=await launch(),p=c.page,downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
 try{
  const source=path.join(c.store,'icc-source.psd'),srgb=fs.readFileSync(srgbPath);
  execFileSync('/opt/homebrew/bin/python3',['-B','-c',`import psd_icc,psd_export_layers as p; from pathlib import Path; f=Path(r'${source}'); a=memoryview(bytes((34,88,143,255))*24*16); p.encode(f.open('wb'),24,16,a,[('Ink',a)], profile=psd_icc.srgb())`]);
  const fixture=fs.readFileSync(source);
  const session=await p.createCDPSession();await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  const files=()=>fs.readdirSync(path.join(c.store,'media')).filter(f=>f.endsWith('.png'));
  const before=new Set(files());
  const upload=async(picker,v,label)=>{
   await p.waitForSelector(picker);
   await (await p.$(picker)).uploadFile(v);
   await p.waitForSelector('.psd-import-report[open]');
   assert.match(await p.$eval('.psd-import-report',e=>e.innerText),label);
   await p.click('.psd-report-actions button:last-child');
   await p.waitForSelector('.psd-import-report[open]',{hidden:true});
  };
  await upload('#psd-import-button + input',source,/ICC: sRGB · v2.1 · RGB/);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===1);
  let derived=files().filter(x=>!before.has(x));
  assert.equal(derived.length,1);
  assert.ok(pngICC(path.join(c.store,'media',derived[0])).equals(srgb));
  await p.$eval('.asset-card .asset-info',n=>n.focus());
  await p.keyboard.press('Enter');
  await p.waitForSelector('#source-overlay[open] #source-screen img');
  const pix=await p.$eval('#source-screen img',async img=>{await img.decode();const c=document.createElement('canvas');c.width=c.height=1;const g=c.getContext('2d');g.drawImage(img,0,0,1,1);return [...g.getImageData(0,0,1,1).data];});
  assert.deepEqual(pix,[34,88,143,255]);await p.click('#source-close');await p.waitForSelector('#source-overlay[open]',{hidden:true});
  await upload('#psd-layers-input',source,/ICC: sRGB · v2.1 · RGB/);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2);
  derived=files().filter(x=>!before.has(x));
  assert.equal(derived.length,2);
  for(const f of derived)assert.ok(pngICC(path.join(c.store,'media',f)).equals(srgb));
  await p.waitForSelector('.tl-clip[data-kind=image]');
  await p.click('#psd-export-button');await p.click('#psd-layered-export');
  for(let i=0;i<150&&fs.readdirSync(downloads).filter(f=>f.endsWith('.psd')).length!==2;i++)await sleep(50);
  const outputs=fs.readdirSync(downloads).filter(f=>f.endsWith('.psd'));
  assert.equal(outputs.length,2);
  for(const f of outputs)assert.ok(psdICC(path.join(downloads,f)).equals(srgb));
  const corrupted=path.join(c.store,'invalid-profile.psd'), bad=Buffer.from(fixture);
  const offset=bad.indexOf(srgb);assert.ok(offset>26);
  bad[offset+36]=0;fs.writeFileSync(corrupted,bad);
  await upload('#psd-import-button + input',corrupted,/손상되었거나 읽을 수 없는 ICC/);
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===3);
  const added=files().filter(x=>!before.has(x)&&!derived.includes(x));
  assert.equal(added.length,1);
  assert.equal(pngICC(path.join(c.store,'media',added[0])),null);
  assert.ok(fs.readFileSync(source).equals(fixture));
  assert.deepEqual(c.errors,[]);
  console.log('XCH-17 Chrome: exact trusted sRGB bytes in composite and layer PNG, exact source-pixel RGB, flattened and layered PSD ICC output.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
