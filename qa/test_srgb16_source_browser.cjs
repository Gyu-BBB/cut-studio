'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'), fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const p3='/System/Library/ColorSync/Profiles/Display P3.icc',srgb='/System/Library/ColorSync/Profiles/sRGB Profile.icc';
const reference=[
 [16000,32000,55555,32768],[60000,12000,8000,65535],[10000,25000,33333,0],
 [30000,45000,12000,40000],[32768,32768,32768,128],[0,0,65535,129],
 [40500,20800,40200,65260],[21003,30089,40217,47123],[32772,32772,32772,1]
];
const width=reference.length*8,height=3;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function make(file,profile,rgba,conflict=false){
 const code=String.raw`
import json,sys,struct,zlib
from pathlib import Path
from psd_layers import chunk
profile=Path(sys.argv[2]).read_bytes() if sys.argv[2] else None
pixels=json.loads(sys.argv[3]); channels=int(sys.argv[4])
with open(sys.argv[1],'wb') as f:
 f.write(bytes.fromhex('89504e470d0a1a0a'))
 chunk(f,b'IHDR',struct.pack('>IIBBBBB',8*len(pixels),3,16,6 if channels==4 else 2,0,0,0))
 if profile:chunk(f,b'iCCP',b'Input\0\0'+zlib.compress(profile))
 if sys.argv[5]=='true':chunk(f,b'gAMA',struct.pack('>I',100000))
 row=b''.join(struct.pack('>'+str(channels)+'H',*x[:channels])*8 for x in pixels)
 chunk(f,b'IDAT',zlib.compress((b'\0'+row)*3));chunk(f,b'IEND',b'')
 `;
 execFileSync('python3',['-B','-c',code,file,profile,JSON.stringify(reference),rgba?'4':'3',String(conflict)]);
}
function raw(file,rgba){
 return execFileSync(ff,['-v','error','-xerror','-i',file,'-frames:v','1','-pix_fmt',rgba?'rgba64be':'rgb48be','-f','rawvideo','-']);
}
function expected(p){
 const linear=p.slice(0,3).map(v=>{const x=v/65535;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;});
 return [[1.22494,-.22494,0],[-.042057,1.042057,0],[-.019638,-.078636,1.098274]].map(row=>{
  const x=Math.max(0,Math.min(1,row.reduce((n,k,i)=>n+k*linear[i],0)));
  return Math.round(65535*(x<=.0031308?12.92*x:1.055*x**(1/2.4)-.055));
 });
}
(async()=>{
 const c=await launch(),p=c.page,dir=path.join(c.store,'fixtures-16');fs.mkdirSync(dir);
 try{
  const fixtures=[
   ['p3-alpha.png',p3,true],['p3-opaque.png',p3,false],['srgb-alpha.png',srgb,true],
   ['unknown.png','/System/Library/ColorSync/Profiles/AdobeRGB1998.icc',false],['untagged.png','',true],['conflict.png',p3,false,true]
  ].map(([name,...args])=>{const file=path.join(dir,name);make(file,...args);return file;});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(...fixtures);
  await p.waitForFunction(n=>document.querySelectorAll('.asset-card').length===n,{},fixtures.length);
  const store=()=>fs.readdirSync(path.join(c.store,'media')).sort(),before=store();
  const cdp=await p.createCDPSession();
  async function download(name,rgba,success=true){
   const entry=await p.$$eval('.asset-card',(items,name)=>items.find(e=>e.querySelector('.asset-name')?.textContent===name).dataset.assetId,name);
   await p.$eval('.asset-card[data-asset-id="'+entry+'"] .asset-info',e=>e.click());
   await p.waitForSelector('#source-overlay[open]');
   await p.waitForSelector('#icc-proof-section:not([hidden])');
   await p.$eval('#icc-proof-section',d=>{d.open=true;});
   const dest=fs.mkdtempSync(path.join(c.store,'psd16-output-'));
   await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dest});
   const reply=p.waitForResponse(r=>new URL(r.url()).pathname.endsWith('/srgb16'));
   await p.click('#icc-proof-save16');
   const r=await reply;
   assert.equal(r.status(),success?200:422);
   if(success){
    const output=path.join(dest,'sRGB16-source-proof.png');
    for(let i=0;i<120&&!fs.existsSync(output);i++)await sleep(25);
    const d=fs.readFileSync(output);
    assert.equal(d[24],16,'actual PNG bit depth');
    assert.equal(d[25],rgba?6:2);
    execFileSync('/usr/bin/sips',['-x',output+'.icc',output]);
    assert.deepEqual(fs.readFileSync(output+'.icc'),fs.readFileSync(srgb));
    const real=JSON.parse(fs.readFileSync(path.join(c.store,'media',entry+'.json')));
    assert.deepEqual(fs.readFileSync(path.join(c.store,'media',real.filename)),fs.readFileSync(path.join(dir,name)));
    await p.click('#source-close');await p.waitForFunction(()=>!document.querySelector('#source-overlay').open&&document.querySelector('#icc-proof-section').hidden);
    return raw(output,rgba);
   }
   await p.click('#source-close');await p.waitForFunction(()=>!document.querySelector('#source-overlay').open&&document.querySelector('#icc-proof-section').hidden);
   assert.deepEqual(fs.readdirSync(dest),[]);
  }
  const rgba=await download('p3-alpha.png',true),rgb=await download('p3-opaque.png',false);
  const identity=await download('srgb-alpha.png',true);
  assert.deepEqual(identity,raw(fixtures[2],true));
  function px(d,x,c){return Array.from({length:c},(_,i)=>d.readUInt16BE((width+x)*2*c+i*2));}
  let max=0;
  for(const [i,input] of reference.entries()){
   const wanted=expected(input),straight=px(rgba,i*8+4,4),opaque=px(rgb,i*8+4,3);
   assert.deepEqual(straight.slice(0,3),opaque);
   assert.equal(straight[3],input[3]);
   for(let k=0;k<3;k++)max=Math.max(max,Math.abs(straight[k]-wanted[k]));
  }
  // Bound includes the Apple profile-vs-reference matrix/TRC residual,
  // not quantization: the low-word samples remain distinguishable.
  assert.ok(max<=128,JSON.stringify({max,first:px(rgba,4,4)}));
  assert.notDeepEqual(px(rgba,4*8+4,4).slice(0,3),px(rgba,8*8+4,4).slice(0,3));
  assert.ok(px(rgba,2*8+4,4).slice(0,3).some(v=>v!==0));
  for(const name of ['unknown.png','untagged.png','conflict.png'])await download(name,false,false);
  assert.deepEqual(store(),before);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),[]);
  assert.equal(await p.$$eval('.tl-clip',es=>es.length),0);
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({rgb16Patches:reference.length,worstP3WordError:max,alphaWordExact:true,identityRGBA16Exact:true,lowBitPrecision:true}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
