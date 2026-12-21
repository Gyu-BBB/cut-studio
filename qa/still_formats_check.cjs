const assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const cp=require('node:child_process');
async function settleDownload(dir,before){
 for(let n=0;n<120;n++){
  const found=fs.readdirSync(dir).filter(f=>!f.endsWith('.crdownload')&&!before.includes(f));
  if(found.length===1)return path.join(dir,found[0]);
  await new Promise(resolve=>setTimeout(resolve,100));
 }
 throw Error('Expected a single saved file');
}
const {encodeTIFF}=require('../static/still-formats.js');
const F=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg', P=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const w=1280,h=720;
function decode(file){
 const same=cp.execFileSync(P,['-v','error','-select_streams','v:0','-show_entries','stream=width,height,codec_name,pix_fmt','-of','json',file]);
 const stream=JSON.parse(same).streams[0];assert.equal(stream.width,w);assert.equal(stream.height,h);
 const pixels=cp.execFileSync(F,['-v','error','-i',file,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:w*h*4+65536});
 assert.equal(pixels.length,w*h*4);
 return {pixels,stream};
}
function at(pixels,x,y){const off=(y*w+x)*4;return [...pixels.subarray(off,off+4)];}
function source(file){
 const data=Buffer.alloc(w*h*4);
 const fill=(x0,y0,x1,y1,rgba)=>{
   for(let y=y0;y<y1;y++)for(let x=x0;x<x1;x++){
     const at=(y*w+x)*4;data[at]=rgba[0];data[at+1]=rgba[1];data[at+2]=rgba[2];data[at+3]=rgba[3];
   }
 };
 fill(100,100,500,320,[241,21,33,255]);
 fill(500,400,1100,635,[20,222,72,128]);
 fill(180,535,380,630,[2,50,233,255]);
 cp.execFileSync(F,['-v','error','-y','-f','rawvideo','-pix_fmt','rgba','-s',w+'x'+h,'-i','-','-frames:v','1','-threads','1',file],{input:data});
}
async function unit(){
 const b=Buffer.from(await encodeTIFF(2,1,new Uint8Array([10,20,30,0,40,50,60,128])).arrayBuffer());
 assert.equal(b.toString('ascii',0,2),'II');assert.equal(b.readUInt16LE(2),42);
 const entries={};const off=b.readUInt32LE(4);
 for(let i=0;i<b.readUInt16LE(off);i++){
   const x=off+2+i*12;entries[b.readUInt16LE(x)]=[b.readUInt16LE(x+2),b.readUInt32LE(x+4),b.readUInt32LE(x+8)];
 }
 assert.deepEqual(entries[338],[3,1,2]);assert.deepEqual(entries[273].slice(0,2),[4,1]);
 assert.deepEqual([...b.subarray(entries[273][2])],[10,20,30,0,40,50,60,128]);
 assert.throws(()=>encodeTIFF(3,1,new Uint8Array(8)),RangeError);
 assert.throws(()=>encodeTIFF(50000,1,new Uint8Array()),RangeError);
 assert.throws(()=>encodeTIFF(8192,8192,new Uint8Array()),RangeError);
 console.log('PASS: TIFF header, unassociated alpha tag, one-strip bytes, dimension caps.');
}
async function browser(){
 const o=fs.mkdtempSync(path.join(os.tmpdir(),'cut-still-export-qa-')),img=path.join(o,'Image alpha.png');source(img);
 const {launch}=require('./test_audio_meter_browser.cjs');
 const c=await launch(),p=c.page;
 c.downloads=fs.mkdtempSync(path.join(c.store,'still-exports-'));
 const session=await p.createCDPSession();
 await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:c.downloads});
 let files=[];
 const text=id=>p.$eval('#'+id,e=>e.textContent);
 const decoded=async fn=>{
   await fn();const file=await settleDownload(c.downloads,files);files.push(path.basename(file));return file;
 };
 const project=async name=>{
   await p.click('#project-new');await p.waitForSelector('#new-overlay[open]');
   await p.type('#new-project-form [name=name]',name);
   await p.select('#new-project-form [name=profile]','1280x720');
   await p.click('#new-project-form button[type=submit]');
 };
 const media=async(file, add=true)=>{
   await (await p.$('#media-input')).uploadFile(file);
   const name=path.basename(file);
   await p.waitForFunction(name=>[...document.querySelectorAll('.asset-card .asset-name')].some(n=>n.textContent===name),{timeout:20000},name);
   if(add){
     const id=await p.$$eval('.asset-card',(xs,n)=>xs.find(e=>e.querySelector('.asset-name')?.textContent===n).dataset.assetId,name);
     await p.click('.asset-card[data-asset-id="'+id+'"] .asset-add');
     await p.waitForSelector('.tl-clip[data-kind=image]');
     await p.waitForFunction(()=>{
       const cv=document.querySelector('#viewer-canvas');return cv.width===1280&&cv.getContext('2d').getImageData(200,200,1,1).data[0]>200;
     },{timeout:15000});
   }
 };
 const open=async format=>{
   await p.click('#open-still-formats');await p.waitForSelector('#still-format-dialog[open]');
   await p.select('#still-format-select',format);
 };
 try{
   await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('#open-still-formats');
   assert.equal(await text('open-still-formats'),'정지 이미지');
   await project('Transparent still QA');await media(img);
   const baseline=await decoded(()=>p.click('#export-frame-png'));
   assert.ok(baseline.endsWith('.png'));
   const png=decode(baseline);
   assert.deepEqual(at(png.pixels,10,10),[0,0,0,0]);
   assert.equal(at(png.pixels,800,520)[3],128);
   assert.equal(at(png.pixels,200,200)[3],255);
   await open('tiff');
   assert.match(await text('still-format-hint'),/투명도/);
   const tiff=await decoded(()=>p.click('#save-still-format'));
   const tif=decode(tiff);
   assert.ok(tiff.endsWith('.tiff'));assert.equal(tif.stream.codec_name,'tiff');
   assert.equal(Buffer.compare(tif.pixels,png.pixels),0,'TIFF and existing PNG decoded RGBA');
   await open('jpeg');
   assert.ok(!(await p.$eval('#still-jpeg-options',e=>e.hidden)));
   assert.equal(await p.$eval('#still-jpeg-matte',e=>e.value),'#ffffff');
   await p.$eval('#still-jpeg-matte',e=>{e.value='#154ab2';e.dispatchEvent(new Event('input',{bubbles:true}));});
   await p.$eval('#still-jpeg-quality',e=>{e.value='98';e.dispatchEvent(new Event('input',{bubbles:true}));});
   assert.equal(await text('still-jpeg-quality-value'),'98%');
   const jpg=await decoded(()=>p.click('#save-still-format'));
   const jpeg=decode(jpg);assert.ok(jpg.endsWith('.jpg'));assert.equal(jpeg.stream.codec_name,'mjpeg');
   const compare=(actual,want,tol=9)=>actual.forEach((v,i)=>assert.ok(Math.abs(v-want[i])<=tol,'pixel '+actual+' vs '+want));
   compare(at(jpeg.pixels,10,10),[21,74,178,255]);
   compare(at(jpeg.pixels,800,520),[20,148,125,255]);
   compare(at(jpeg.pixels,200,200),[241,21,33,255]);
   await p.select('#ui-language','en');assert.equal(await text('open-still-formats'),'Still');
   await open('jpeg');assert.equal(await text('still-formats-title'),'Still image format');
   assert.match(await text('still-format-hint'),/cannot retain transparency/);
   await p.click('#close-still-formats');
   await project('TIFF re-import QA');await media(tiff);await media(jpg,false);
   fs.renameSync(baseline,path.join(o,'baseline.png'));
   files=files.filter(f=>f!==path.basename(baseline));
   const roundtrip=await decoded(()=>p.click('#export-frame-png'));
   const fromTIFF=decode(roundtrip);
   assert.equal(Buffer.compare(fromTIFF.pixels,tif.pixels),0,'TIFF was read again by real Cut Studio, same alpha/RGB');
   await project('No still content');
   await open('tiff');await p.click('#save-still-format');
   await p.waitForFunction(()=>document.querySelector('#still-format-status').textContent.includes('nothing on the timeline'));
   assert.equal(await p.$eval('#still-format-dialog',e=>e.open),true);
   assert.deepEqual(fs.readdirSync(c.downloads).sort(),[...files].sort());
   assert.deepEqual(c.errors,[]);
   console.log('PASS: actual Mac Chrome importer/compositor, PNG vs TIFF RGBA bytes exact, JPEG matte/opacity/opaque samples, TIFF and JPEG re-imported, TIFF→PNG bytes exact, EN/KR UX.');
 }finally{await c.cleanup();fs.rmSync(o,{recursive:true,force:true});}
}
(async()=>{await unit();if(process.argv[2]!=='--unit')await browser();})().catch(err=>{console.error(err);process.exitCode=1;});