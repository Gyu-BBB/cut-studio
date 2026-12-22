'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg',mac='/System/Library/ColorSync/Profiles';
const w=1280,h=720,step=160,edge=16,MAX=65535;
const lower=[
 [14000,28000,52000,57300],[25000,19000,44000,51000],[32500,23500,32111,43000],[36110,26138,8432,38000],
 [33231,18902,42111,0],[32768,32768,32768,128],[32772,32772,32772,129],[33333,22222,31111,65535]
];
const upper=[
 [65535,0,0,32768],[0,65535,0,26666],[40000,12000,55555,34878],[32000,38000,48000,65535],
 [13800,23000,37800,0],[40000,30000,19000,0],[41000,32000,17000,0],[15000,21000,65535,1]
];
const persistent=process.env.CUT_STUDIO_STILL_COLOR==='1';
const stacked=persistent||process.env.CUT_STUDIO_LINEAR_STACK==='1';
const middle=lower.map(([r,g,b,a],i)=>[g,b,r,i===4?0:i===7?1:32183]);
const top=upper.map(([r,g,b,a],i)=>[b,r,g,i===4?0:i===7?5:53921]);
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function dot(matrix,x){return matrix.map(r=>r.reduce((s,v,i)=>s+v*x[i],0));}
function rgb(p,p3){
 const v=p.slice(0,3).map(t=>t/MAX).map(x=>x<=.04045?x/12.92:((x+.055)/1.055)**2.4);
 if(!p3)return v;
 const xyz=dot([[608311/1250200,189793/714400,198249/1000160],[35783/156275,247089/357200,198249/2500400],
  [0,32229/714400,5220557/5000800]],v);
 return dot([[12831/3959,-329/214,-1974/3959],[-851781/878810,1648619/878810,36519/878810],
  [705/12673,-2585/12673,705/667]],xyz);
}
function clamp(x){return Math.min(1,Math.max(0,x));}
function oracle(b,f,early=false){
 const a=f[3]/MAX, behind=b[3]/MAX*(1-a), total=a+behind;
 if(total===0)return [0,0,0,0];
 let fg=rgb(f,true);
 if(early)fg=fg.map(clamp);
 const bg=rgb(b,false);
 const encoded=fg.map((x,i)=>clamp((x*a+bg[i]*behind)/total)).map(x=>Math.round(MAX*(x<=.0031308?x*12.92:1.055*x**(1/2.4)-.055)));
 return [...encoded,Math.round(total*MAX)];
}
function reference(i,early=false){
 if(!stacked)return oracle(lower[i],upper[i],early);
 const samples=[[lower[i],false,1],[upper[i],true,1],[middle[i],false,.37],[top[i],true,.43]];
 // Independent source-over expansion: each straight sample's weight is
 // its own effective alpha times every higher layer's transmittance.
 const alpha=samples.map(([p,,o])=>p[3]/MAX*o);
 const weights=alpha.map((a,k)=>alpha.slice(k+1).reduce((w,higher)=>w*(1-higher),a));
 const sum=weights.reduce((a,b)=>a+b,0);
 if(!sum)return [0,0,0,0];
 const values=samples.map(([p,p3])=>rgb(p,p3)).map(v=>early?v.map(clamp):v);
 return [0,1,2].map(c=>clamp(values.reduce((total,v,k)=>total+v[c]*weights[k],0)/sum))
  .map(x=>Math.round(MAX*(x<=.0031308?x*12.92:1.055*x**(1/2.4)-.055))).concat(Math.round(sum*MAX));
}
function png(file,profile,rows){
 execFileSync('python3',['-B','-c',String.raw`
import json,sys,struct,zlib
from pathlib import Path
from psd_layers import chunk
with open(sys.argv[1],'wb') as f:
 f.write(bytes.fromhex('89504e470d0a1a0a'))
 chunk(f,b'IHDR',struct.pack('>IIBBBBB',1280,720,16,6,0,0,0))
 if sys.argv[2]:chunk(f,b'iCCP',b'Chart profile\0\0'+zlib.compress(Path(sys.argv[2]).read_bytes()))
 row=b''.join(struct.pack('>4H',*v)*160 for v in json.loads(sys.argv[3]))
 chunk(f,b'IDAT',zlib.compress((b'\0'+row)*720))
 chunk(f,b'IEND',b'')
 `,file,profile,JSON.stringify(rows)]);
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const assets=[],originals=[];
  const request=(route,data,isFile)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':isFile?'application/octet-stream':'application/json',...(isFile?{'X-Filename':isFile}:{})},
    body:isFile?data:JSON.stringify(data)});
  for(const [name,profile,rows] of [['bottom.png','sRGB Profile.icc',lower],['front.png','Display P3.icc',upper],['untagged.png',null,upper],
     ...(stacked?[['middle.png','sRGB Profile.icc',middle],['top.png','Display P3.icc',top]]:[])] ){
   const f=path.join(c.store,name);png(f,profile?path.join(mac,profile):'',rows);const orig=fs.readFileSync(f);
   originals.push(orig);
   const r=await request('assets',orig,name);assert.equal(r.status,201,await r.clone().text());assets.push((await r.json()).asset);
  }
  const id='linear-frame-proof',label='Linear light proof',spec={version:1,id,name:label,width:w,height:h,fps:30,assets,
   tracks:[{id:'a',name:'sRGB',type:'visual'},{id:'b',name:'P3',type:'visual'}],
   clips:[{id:'lo',trackId:'a',kind:'image',assetId:assets[0].id,start:0,duration:1},
    {id:'hi',trackId:'b',kind:'image',assetId:assets[1].id,start:0,duration:1,x:.5+edge/w,y:.5+edge/h}]};
  if(stacked){
   for(const [name,asset,opacity] of [['middle',assets[3],.37],['top',assets[4],.43]]){
    spec.tracks.push({id:name,name,type:'visual'});
    spec.clips.push({id:name,trackId:name,kind:'image',assetId:asset.id,start:0,duration:1,
      x:.5+edge/w,y:.5+edge/h,opacity});
   }
  }
  assert.ok((await request('save',spec)).ok);
  const savedPath=path.join(c.store,'projects',id+'.cutstudio.json'),savedBefore=fs.readFileSync(savedPath);let saved=savedBefore;
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},label);
  const dir=path.join(c.store,'proof-download');fs.mkdirSync(dir);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
  await p.click('#open-still-formats');
  if(persistent){
   assert.equal(await p.$eval('#still-format-select',e=>e.value),'png');
   await p.click('#still-working-color');
   assert.equal(await p.$eval('#still-format-select',e=>e.value),'srgbLinear16');
   await p.click('#close-still-formats');await p.waitForFunction(()=>!document.querySelector('#still-format-dialog').open);
   const saving=p.waitForResponse(r=>r.url().endsWith('/api/save')&&r.ok());
   await p.click('#project-save');await saving;
   await p.waitForFunction(()=>!document.querySelector('#project-save').disabled);
   saved=fs.readFileSync(savedPath);assert.equal(JSON.parse(saved).stillWorkingColor,'srgb-linear-16');
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},label);
   await p.click('#open-still-formats');
   assert.ok(await p.$eval('#still-working-color',e=>e.checked));
   assert.ok(await p.$eval('#still-format-select',e=>e.disabled));
   assert.equal(await p.$eval('#still-format-select',e=>e.value),'srgbLinear16');
  }else await p.select('#still-format-select','srgbLinear16');
  assert.match(await p.$eval('#still-format-hint',x=>x.textContent),/선형광/);
  const rendered=p.waitForResponse(r=>r.url().endsWith('/api/srgb16-linear-frame'));
  await p.click('#preview-srgb16-linear');const result=await rendered;assert.equal(result.status(),200);
  await p.waitForSelector('#image-srgb16-linear-proof:not([hidden])');
  const screen=await p.$eval('#image-srgb16-linear-proof',image=>{
   const canvas=document.createElement('canvas');canvas.width=1280;canvas.height=720;
   const ctx=canvas.getContext('2d',{colorSpace:'srgb'});ctx.drawImage(image,0,0);
   return [...ctx.getImageData(3*160+80,360,1,1).data];
  });
  const visual=reference(3).map(x=>Math.round(x/257));
  assert.ok(screen.every((x,i)=>Math.abs(x-visual[i])<=1),JSON.stringify({screen,visual}));
  const visibleProof=await result.buffer();
  await p.click('#save-still-format');
  let file;
  for(let i=0;i<140&&!(file=fs.readdirSync(dir).find(x=>x.endsWith('-srgb16-linear.png')));i++)await sleep(50);
  assert.ok(file,await p.$eval('#still-format-status',e=>e.textContent));
  const output=path.join(dir,file), icc=path.join(dir,'proof.icc'), encoded=fs.readFileSync(output);
  assert.deepEqual([encoded[24],encoded[25]],[16,6]);
  assert.deepEqual(encoded,Buffer.from(visibleProof));
  execFileSync('/usr/bin/sips',['-x',icc,output]);
  assert.deepEqual(fs.readFileSync(icc),fs.readFileSync(path.join(mac,'sRGB Profile.icc')));
  const bytes=execFileSync(ff,['-v','error','-i',output,'-frames:v','1','-pix_fmt','rgba64be','-f','rawvideo','-'],{maxBuffer:8*1024*1024});
  const pixel=(x,y)=>Array.from({length:4},(_,j)=>bytes.readUInt16BE((y*w+x)*8+j*2));
  const measured=upper.map((_,i)=>pixel(i*step+80,360)),expected=upper.map((_,i)=>reference(i));
  let worst=0;
  for(let j=0;j<8;j++){
   assert.equal(measured[j][3],expected[j][3],'full alpha word');
   for(let k=0;k<3;k++)worst=Math.max(worst,Math.abs(measured[j][k]-expected[j][k]));
   assert.deepEqual(pixel(j*step+80,4),lower[j],'untouched sRGB-only row');
  }
  assert.ok(worst<=1,JSON.stringify({measured,expected,worst}));
  assert.ok(Math.abs(measured[0][0]-reference(0,true)[0])>(stacked?500:1200),'must clip only after linear blend');
  if(!stacked)assert.equal(measured[5][0]+4,measured[6][0],'sub-8-bit word differences must survive');
  assert.deepEqual(pixel(0,360),lower[0],'integer placement edge');
  assert.deepEqual(measured[4],[0,0,0,0],'undefined hidden overlap normalized');
  for(const patch of [{assetId:assets[2].id},{x:.5003},{rotation:5},{blendMode:'multiply'}]){
   const invalid={...spec,clips:[spec.clips[0],{...spec.clips[1],...patch}]};
   assert.equal((await request('srgb16-linear-frame',{project:invalid,frame:0})).status,400);
  }
  if(persistent){
   fs.unlinkSync(output);
   await p.click('#export-frame-png');
   for(let i=0;i<140&&!fs.existsSync(output);i++)await sleep(50);
   assert.deepEqual(fs.readFileSync(output),encoded,'ordinary Frame PNG honors project setting');
   const invalid={...spec,stillWorkingColor:'wide-unknown'};
   assert.equal((await request('save',invalid)).status,400);
   // Timelines may be saved with a source that the strict still compositor
   // cannot manage, but its ordinary quick command must not silently switch modes.
   const ineligible={...JSON.parse(saved),clips:spec.clips.map((c,i)=>i?c:{...c,assetId:assets[2].id})};
   assert.ok((await request('save',ineligible)).ok);fs.unlinkSync(output);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},label);
   const refused=p.waitForResponse(r=>r.url().endsWith('/api/srgb16-linear-frame')&&r.status()===400);
   await p.click('#export-frame-png');await refused;
   assert.deepEqual(fs.readdirSync(dir),['proof.icc']);
   assert.ok((await request('save',JSON.parse(saved))).ok);
  }
  assert.deepEqual(fs.readFileSync(savedPath),saved);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),[]);
  for(const [i,asset] of assets.entries())assert.deepEqual(fs.readFileSync(path.join(c.store,'media',asset.id+'.png')),originals[i]);
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({actualMacDownload:true,RGBA16:true,patches:8,worstCodeValue:worst,
    alphaWordsExact:true,proofClipsOnlyAtEnd:true,untouchedSRGBWords:true,screenMatchesSavedProof:true,stackLayers:stacked?4:2,projectWorkingColorSaved:persistent}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
