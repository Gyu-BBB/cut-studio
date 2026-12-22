'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3';
const pyMcp=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const {createHash}=require('node:crypto');
const colors=[[205,49,113],[40,195,115],[96,130,147],[221,24,24],[100,100,100]];
const mac='/System/Library/ColorSync/Profiles';
function make(file,profile,colorType=2,signal=false){
 execFileSync(py,['-B','-c',`
import struct,zlib,sys
from pathlib import Path
from psd_layers import chunk
payload=Path(sys.argv[2]).read_bytes() if sys.argv[2] else None
colors=[(205,49,113),(40,195,115),(96,130,147),(221,24,24),(100,100,100)]
rgba=int(sys.argv[3])==6
scan=b''.join(bytes(rgb+(255,) if rgba else rgb)*12 for rgb in colors)
with Path(sys.argv[1]).open('wb') as f:
 f.write(b'\\x89PNG\\r\\n\\x1a\\n')
 chunk(f,b'IHDR',struct.pack('>IIBBBBB',60,16,8,int(sys.argv[3]),0,0,0))
 if payload:chunk(f,b'iCCP',b'Demonstration\\0\\0'+zlib.compress(payload))
 if sys.argv[4]=='1':chunk(f,b'sRGB',bytes(1))
 chunk(f,b'IDAT',zlib.compress((bytes(1)+scan)*16))
 chunk(f,b'IEND',b'')
`,file,profile,String(colorType),signal?'1':'0']);
}
function rgb(file){
 return execFileSync(ff,['-v','error','-xerror','-i',file,'-an','-frames:v','1','-pix_fmt','rgb24','-f','rawvideo','-']);
}
function pix(data,x,y=8){return [...data.subarray((y*60+x)*3,(y*60+x)*3+3)];}
function matrix(p){
 // W3C CSS Color 4 Display P3→XYZ→sRGB, combined D65 linear matrix.
 const l=p.map(x=>{x/=255;return x<=.04045?x/12.92:((x+.055)/1.055)**2.4;});
 const a=[[1.22494,-.22494,0],[-.042057,1.042057,0],[-.019638,-.078636,1.098274]];
 return a.map(row=>row.reduce((s,k,i)=>s+k*l[i],0)).map(x=>{
  x=Math.max(0,Math.min(1,x));return Math.round(255*(x<=.0031308?12.92*x:1.055*x**(1/2.4)-.055));
 });
}
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const dir=path.join(c.store,'chart-fixtures');fs.mkdirSync(dir);
  const stock=name=>path.join(mac,name);
  const files=[
   ['p3.png',stock('Display P3.icc')],['srgb.png',stock('sRGB Profile.icc')],
   ['unknown.png',stock('AdobeRGB1998.icc')],['untagged.png',''],
   ['alpha.png',stock('Display P3.icc'),6],['signal.png',stock('Display P3.icc'),2,true],
  ].map(([name,...args])=>{const f=path.join(dir,name);make(f,...args);return f;});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.type('#new-project-form [name=name]','MCP native ICC proof');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(...files);
  await p.waitForFunction(n=>document.querySelectorAll('.asset-card').length===n,{},files.length);
  const save=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.request().method()==='POST');
  await p.click('#project-save');assert.ok((await save).ok());
  const sub=path.join(c.store,'projects'),file=fs.readdirSync(sub).find(name=>JSON.parse(fs.readFileSync(path.join(sub,name))).name==='MCP native ICC proof');
  const saved=path.join(sub,file),originalProject=fs.readFileSync(saved),doc=JSON.parse(originalProject);
  for(const dir of ['projects','media'])fs.chmodSync(path.join(c.store,dir),0o700);
  const lookup=name=>doc.assets.find(a=>a.name===name).id;
  const sdk=(name,...code)=>JSON.parse(execFileSync(pyMcp,['-B','qa/test_mcp_icc_proof_bridge.py',c.store,doc.id,lookup(name),...code],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:40000}));
  const store=()=>fs.readdirSync(path.join(c.store,'media')).sort();
  const before=store();
  const open=async name=>{
   const entry=await p.$$eval('.asset-card',(els,name)=>els.find(e=>e.querySelector('.asset-name').textContent===name).dataset.assetId,name);
   await p.$eval('.asset-card[data-asset-id="'+entry+'"] .asset-info',e=>e.click());
   await p.waitForSelector('#source-overlay[open]');
   await p.waitForSelector('#icc-proof-section:not([hidden])');
   await p.$eval('#icc-proof-section',d=>{d.open=true;});
   await p.$eval('#icc-proof-start',e=>e.focus());await p.keyboard.press('Enter');
   return entry;
  };
  const close=async()=>{
   await p.click('#source-close');
   await p.waitForFunction(()=>!document.querySelector('#source-overlay').open&&document.querySelector('#icc-proof-section').hidden);
  };
  async function proof(name,profile){
   const [entry,response]=await Promise.all([open(name),
     p.waitForResponse(r=>new URL(r.url()).pathname.startsWith('/api/color-proof/')&&new URL(r.url()).pathname.endsWith('/srgb')&&r.status()===200)]);
   await p.waitForSelector('#icc-proof-image:not([hidden])');
   const msg=await p.$eval('#icc-proof-status',e=>e.textContent);
   assert.ok(msg.includes(profile),msg);
   const original=JSON.parse(fs.readFileSync(path.join(c.store,'media',entry+'.json')));
   assert.deepEqual(fs.readFileSync(path.join(c.store,'media',original.filename)),fs.readFileSync(path.join(dir,name)));
   const pixel=await p.$eval('#icc-proof-image',img=>{
    const c=document.createElement('canvas');c.width=img.naturalWidth;c.height=img.naturalHeight;
    const ctx=c.getContext('2d',{colorSpace:'srgb'});ctx.drawImage(img,0,0);
    return [...ctx.getImageData(6,8,1,1).data];
   });
   const written=path.join(dir,'proof-'+name);
   const actualProof=await response.buffer();
   fs.writeFileSync(written,actualProof);
   const mcp=sdk(name);
   assert.deepEqual(mcp,{kind:'approved_still_icc_proof',sourceProfile:profile,destinationProfile:'sRGB',
    width:60,height:16,bitDepth:8,nativeIntent:profile==='sRGB'?'identity':'relative_colorimetric',
    proofSha256:createHash('sha256').update(actualProof).digest('hex')});
   execFileSync('/usr/bin/sips',['-x',written+'.icc',written]);
   assert.deepEqual(fs.readFileSync(written+'.icc'),fs.readFileSync(stock('sRGB Profile.icc')));
   assert.deepEqual(pixel.slice(0,3),pix(rgb(written),6));
   assert.equal(pixel[3],255);
   await close();return rgb(written);
  }
  const p3=await proof('p3.png','Display P3');
  const original=rgb(files[0]);
  assert.notDeepEqual(original,p3);
  for(const x of [6,18,30,42,54]){
   const from=pix(original,x),actual=pix(p3,x),expected=matrix(from);
   assert.deepEqual(from,colors[(x-6)/12]);
   assert.ok(actual.every((v,i)=>Math.abs(v-expected[i])<=2),JSON.stringify({x,from,actual,expected}));
  }
  assert.deepEqual(await proof('srgb.png','sRGB'),rgb(files[1]));
  await p.select('#ui-language','en');
  for(const [name,hint] of [
   ['unknown.png','unknown ICC'],['untagged.png','No embedded ICC'],
   ['alpha.png','transparent'],['signal.png','Conflicting'],
  ]){
   await open(name);await p.waitForFunction(x=>document.querySelector('#icc-proof-status').textContent.includes(x),{},hint);
   assert.equal(await p.$eval('#icc-proof-image',e=>e.hidden),true);
   await close();
  }
  for(const [name,code] of [['unknown.png','ICC_PROOF_PROFILE_UNVERIFIED'],['untagged.png','ICC_PROOF_PROFILE_MISSING'],
                            ['alpha.png','ICC_PROOF_SOURCE_UNSUPPORTED'],['signal.png','ICC_PROOF_CONFLICTING_SIGNAL']]){
   assert.equal(sdk(name,code),null);
  }
  assert.deepEqual(fs.readFileSync(saved),originalProject);
  assert.equal(await p.$$eval('.tl-clip',es=>es.length),0);
  assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')),[]);
  assert.deepEqual(store(),before);
  assert.deepEqual(c.errors,[]);
  console.log('COL-11: Chrome native workbench proof PNG hashes match official SDK; exact Mac sRGB ICC, 5 independent Display P3 patches within two codes, sRGB identity, negatives, no source/project/media mutation.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
