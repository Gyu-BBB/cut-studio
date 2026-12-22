'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{inflateSync}=require('node:zlib');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',w=1280,h=720;
const coords=Array.from({length:8},(_,i)=>[84+i*8,60]);
const top=[
 [16000,32000,55555,32768],[60000,12000,8000,65535],[10000,25000,33333,0],
 [30000,45000,12000,40000],[32768,32768,32768,128],[0,0,65535,129],
 [40500,20800,40200,65260],[21003,30089,40217,47123]
],bottom=[128,386,32767,65535];
const linear=v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4;
const encode=x=>x<=.0031308?12.92*x:1.055*x**(1/2.4)-.055;
const expected=rgba=>{
 const linearRgb=rgba.slice(0,3).map(v=>linear(v/65535));
 const matrix=[[1.22494,-.22494,0],[-.042057,1.042057,0],[-.019638,-.078636,1.098274]];
 return matrix.map(row=>Math.round(255*encode(Math.max(0,Math.min(1,row.reduce((sum,v,i)=>sum+v*linearRgb[i],0)))))).concat(Math.round(rgba[3]/257));
};
const pngProfile=file=>{
 const d=fs.readFileSync(file);
 for(let off=8;off+12<=d.length;){
  const n=d.readUInt32BE(off),tag=d.toString('ascii',off+4,off+8),b=d.subarray(off+8,off+8+n);
  if(tag==='iCCP')return inflateSync(b.subarray(b.indexOf(0)+2));
  off+=n+12;
 }
};
function read(file,points){
 const raw=execFileSync(ff,['-v','error','-i',file,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:w*h*4+65536});
 return points.map(([x,y])=>[...raw.subarray(4*(y*w+x),4*(y*w+x)+4)]);
}
function send(c,route,body,file=false){
 return fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':file?'application/zip':'application/json'},body:file?body:JSON.stringify(body)});
}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 const a=await launch(),b=await launch();
 try{
  const p=a.page,file=path.join(a.store,'p3-16.psd'),id='p3-source',name='Display P3 to sRGB';
  execFileSync('python3',['qa/psd_rgb16_chart.py',file,'p3']);
  const original=fs.readFileSync(file);
  assert.ok((await send(a,'api/save',{version:1,id,name,width:w,height:h,fps:30,
   tracks:[{id:'blank',name:'Blank',type:'visual'}],assets:[],clips:[]})).ok);
  await p.goto(a.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},name);
  await (await p.$('#psd-rgb16-copy-input')).uploadFile(file);
  await p.waitForSelector('.psd-import-report[open]');
  assert.match(await p.$eval('.psd-import-report',n=>n.textContent),/Display P3 → sRGB.*ColorSync/s);
  await p.$eval('.psd-report-actions button:last-child',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===3);
  const saving=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/save'));
  await p.click('#project-save');assert.equal((await saving).status(),200);
  const project=JSON.parse(fs.readFileSync(path.join(a.store,'projects',id+'.cutstudio.json')));
  const clip=project.clips.find(c=>c.trackId===project.tracks.find(t=>t.name==='Gradient checkpoint').id);
  assert.equal(clip.opacity,191/255);
  const dest=path.join(a.store,'media',clip.assetId+'.png');
  assert.deepEqual(pngProfile(dest),fs.readFileSync('/System/Library/ColorSync/Profiles/sRGB Profile.icc'));
  const wanted=top.map(expected),actual=read(dest,coords);
  const maxError=Math.max(...actual.flatMap((p,i)=>p.slice(0,3).map((x,k)=>Math.abs(x-wanted[i][k]))));
  assert.ok(maxError<=1,JSON.stringify({actual,wanted,maxError}));
  assert.deepEqual(actual.map(p=>p[3]),wanted.map(p=>p[3]));
  assert.ok(actual[2].slice(0,3).some(Boolean),'hidden RGB must survive separately from zero alpha');
  assert.notDeepEqual(actual[0],top[0].map(v=>Math.round(v/257)),'must not merely attach sRGB ICC');
  const dir=fs.mkdtempSync(path.join(a.store,'frame-'));
  const cdp=await p.createCDPSession();await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
  await p.click('#export-frame-png');
  let fileName;
  for(let i=0;i<100&&!(fileName=fs.readdirSync(dir).find(x=>x.endsWith('.png')));i++)await sleep(25);
  const base=expected(bottom),program=read(path.join(dir,fileName),coords),
    comp=wanted.map(px=>base.slice(0,3).map((v,i)=>Math.round(v+(px[i]-v)*(px[3]/255)*(191/255))).concat(255));
  assert.ok(program.every((px,i)=>px.every((x,k)=>Math.abs(x-comp[i][k])<=2)),JSON.stringify({program,comp}));
  await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.$eval('.tl-clip[data-clip-id="'+clip.id+'"]',n=>n.focus());await p.keyboard.press('Enter');
  const proofDir=fs.mkdtempSync(path.join(a.store,'precise-layer-'));
  await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:proofDir});
  const proofReply=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/psd/rgb16-layer-proof');
  await p.click('#psd-rgb16-layer-proof');const proofResponse=await proofReply;
  if(!proofResponse.ok())throw Error(await proofResponse.text());
  const proof=path.join(proofDir,'cut-studio-original-rgb16-layer.png');
  for(let i=0;i<180&&!fs.existsSync(proof);i++)await sleep(25);
  assert.ok(fs.existsSync(proof));
  assert.deepEqual(pngProfile(proof),fs.readFileSync('/System/Library/ColorSync/Profiles/Display P3.icc'));
  const bytes=fs.readFileSync(proof);
  assert.equal(bytes.readUInt32BE(16),64);assert.equal(bytes.readUInt32BE(20),64);assert.equal(bytes[24],16);
  assert.ok(bytes.includes(Buffer.from('PSDSourceRectangle\0'+'80,40,64,64;1280,720')));
  assert.ok(bytes.includes(Buffer.from('PSDSourceLayerOpacity\0'+'191/255')));
  const rgba=execFileSync(ff,['-v','error','-i',proof,'-frames:v','1','-pix_fmt','rgba64be','-f','rawvideo','-']);
  assert.equal(rgba.length,64*64*8);
  for(let y=0;y<64;y++)for(let x=0;x<64;x++)for(let k=0;k<4;k++){
   assert.equal(rgba.readUInt16BE((y*64+x)*8+2*k),top[Math.floor(x/8)][k]);
  }
  const altered={...project,clips:project.clips.map(x=>x.id===clip.id?{...x,opacity:.1}:x)};
  const refuse=await send(a,'api/psd/rgb16-layer-proof',{project:altered,clipId:clip.id});
  assert.equal(refuse.status,422);
  const wrong=await send(a,'api/psd/rgb16-layer-proof',{project,clipId:'not-a-layer'});
  assert.equal(wrong.status,422);
  const bundle=await send(a,'api/package/export-rgb16',project);assert.equal(bundle.status,200);
  const imported=await send(b,'api/package/import',Buffer.from(await bundle.arrayBuffer()),true);
  assert.equal(imported.status,201,await imported.clone().text());
  const {project:reopened}=await imported.json();
  const restored=await send(b,'api/psd/rgb16-source',reopened);assert.equal(restored.status,200);
  assert.deepEqual(Buffer.from(await restored.arrayBuffer()),original);
  const restoredClip=reopened.clips.find(c=>c.trackId===reopened.tracks.find(t=>t.name==='Gradient checkpoint').id);
  const restoredProof=await send(b,'api/psd/rgb16-layer-proof',{project:reopened,clipId:restoredClip.id});
  if(!restoredProof.ok)throw Error(await restoredProof.text());
  assert.deepEqual(Buffer.from(await restoredProof.arrayBuffer()),bytes);
  assert.deepEqual(fs.readFileSync(file),original);
  assert.deepEqual(a.errors,[]);assert.deepEqual(b.errors,[]);
  console.log(JSON.stringify({patches:coords.length,MaxRGB8Error:maxError,alpha:actual.map(px=>px[3]),
    taggedICC:true,actualMacPNG:true,portableOriginalByteExact:true}));
 }finally{await Promise.all([a.cleanup(),b.cleanup()]);}
})().catch(e=>{console.error(e);process.exitCode=1;});
