'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const ff='/opt/homebrew/bin/ffmpeg',w=1280,h=720;
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const wide=process.env.CUT_STUDIO_RGB16_P3==='1',multiply=process.env.CUT_STUDIO_RGB16_MULTIPLY==='1';
 assert.ok(!(wide&&multiply));
 const c=await launch(),p=c.page;
 try{
  let id='rgb16-edit';
  const source=path.join(c.store,'source.psd');
  cp.execFileSync('python3',['-B','qa/psd_rgb16_chart.py',source,...(wide?['p3']:[])]);
  const sourceBytes=fs.readFileSync(source);
  const send=(route,body)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(body)});
  const make=async()=>assert.ok((await send('save',{version:1,id,name:id,width:w,height:h,fps:30,assets:[],clips:[],tracks:[{id:'blank',name:'Blank',type:'visual'}]})).ok);
  await make();await p.goto(c.info,{waitUntil:'networkidle0'});
  async function reopen(n){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((id,n)=>document.querySelector('#project-name').value===id&&document.querySelectorAll('.tl-clip').length===n,{},id,n);
  }
  await reopen(0);
  async function load(file){
   await p.waitForSelector('#psd-rgb16-copy-button:not([disabled])');
   await (await p.$('#psd-rgb16-copy-input')).uploadFile(file);await p.waitForSelector('.psd-import-report[open]');
   await p.$eval('.psd-report-actions button:last-child',n=>n.focus());await p.keyboard.press('Enter');
   await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===3);
  }
  const save=async()=>{
   const saving=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/save'));
   await p.click('#project-save');assert.equal((await saving).status(),200);
   return JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  };
  await load(source);const before=await save();
  const mid=before.clips[1];
  await p.$eval('.tl-clip[data-clip-id="'+mid.id+'"]',n=>n.focus());await p.keyboard.press('Enter');
  await p.$eval('#inspector [data-clip-field=opacity]',n=>{n.value='60';n.dispatchEvent(new Event('input',{bubbles:true}));n.dispatchEvent(new Event('change',{bubbles:true}));});
  if(multiply)await p.select('#inspector [data-clip-field=blendMode]','multiply');
  let edited=await save();
  if(multiply)assert.equal(edited.clips[1].blendMode,'multiply');assert.equal(edited.clips[1].opacity,.6);
  assert.ok((await send('save',{...edited,tracks:edited.tracks.map(t=>t.id===mid.trackId?{...t,name:'정밀 RGB 레이어'}:t)})).ok);
  await reopen(3);edited=await save();
  assert.equal((await send('psd/rgb16-source',edited)).status,422);
  assert.equal((await send('psd/rgb16-edit-export',{...edited,clips:edited.clips.map(x=>x.id===mid.id?{...x,rotation:1}:x)})).status,422);
  assert.equal((await send('psd/rgb16-edit-export',{...edited,clips:edited.clips.map(x=>x.id===mid.id?{...x,opacity:.61}:x)})).status,422);
  assert.equal((await send('psd/rgb16-edit-export',{...edited,clips:edited.clips.map(x=>x.id===mid.id?{...x,blendMode:wide?'multiply':'screen'}:x)})).status,422);
  const cdp=await p.createCDPSession();
  const decode=file=>cp.execFileSync(ff,['-v','error','-threads','1','-i',file,'-frames:v','1','-pix_fmt','rgb48be','-threads','1','-f','rawvideo','-'],{maxBuffer:w*h*6+65536});
  const sample=(raw,x,y)=>[0,1,2].map(k=>raw.readUInt16BE(6*(w*y+x)+2*k));
  async function download(){
   const dir=fs.mkdtempSync(path.join(c.store,'rgb16-edit-'));
   await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
   await p.click('#psd-rgb16-edit-export');
   let out;
   for(let i=0;i<150&&!out;i++){out=fs.readdirSync(dir).find(n=>n.endsWith('.psd'));if(!out)await new Promise(r=>setTimeout(r,40));}
   assert.ok(out);const result=path.join(dir,out),png=path.join(dir,'independent.png');
   cp.execFileSync('/usr/bin/sips',['-s','format','png',result,'--out',png]);
   assert.equal(fs.readFileSync(png)[24],16);
   const raw=decode(png);assert.ok(raw.equals(decode(result)));
   return [result,raw];
  }
  const [result,raw]=await download();
  const base=[128,386,32767], upper=wide?[10000,25000,33333]:[65535,2570,53249], alpha=wide?0:32768;
  const expect=base.map((v,k)=>Math.round(v+((multiply?v*upper[k]/65535:upper[k])-v)*(alpha/65535)*.6));
  assert.deepEqual(sample(raw,0,0),base);
  assert.deepEqual(sample(raw,100,60),expect);
  assert.ok(expect.some(x=>x%257!==0));
  if(wide){
   assert.deepEqual(sample(raw,84,60),base.map((v,k)=>Math.round(v+([16000,32000,55555][k]-v)*(32768/65535)*.6)));
   assert.deepEqual(sample(raw,92,60),base.map((v,k)=>Math.round(v+([60000,12000,8000][k]-v)*.6)));
  }
  await p.click('[data-track-id="'+mid.trackId+'"] .tl-track-mute');
  const hidden=await save();assert.equal(hidden.tracks.find(t=>t.id===mid.trackId).muted,true);
  const [unseen,unseenPixels]=await download();
  assert.deepEqual(sample(unseenPixels,100,60),base);
  // Source file held by user remains byte-identical. Decode each archived PSD
  // channel record and compare it directly, including hidden RGB and PackBits.
  cp.execFileSync('python3',['-B','-c',`
from pathlib import Path
import sys
from psd_rgb16_copy import read
p,q,r=[Path(n).read_bytes() for n in sys.argv[1:]]
for i in range(3):
 a=read(p,3,(1280,720),original_layer=i)
 for out in (q,r):
  b=read(out,3,(1280,720),original_layer=i)
  assert a[:3]==b[:3] and a[-1]['bounds']==b[-1]['bounds']
  assert a[-1]['channels']==b[-1]['channels']
assert read(q,3,(1280,720),original_layer=1)[-1]['opacity']==153
assert not read(r,3,(1280,720),original_layer=1)[-1]['visible']
`,source,result,unseen]);
  assert.ok(fs.readFileSync(source).equals(sourceBytes));
  id='rgb16-reimport';await make();await reopen(0);await load(result);
  const reimport=await save();assert.equal(reimport.clips[1].opacity,.6);
  assert.equal(reimport.tracks.find(t=>t.id===reimport.clips[1].trackId).name,'정밀 RGB 레이어');
  await reopen(3);
  if(multiply)assert.equal(reimport.clips[1].blendMode,'multiply');
  const intact=await send('psd/rgb16-source',reimport);assert.equal(intact.status,200);
  assert.ok(Buffer.from(await intact.arrayBuffer()).equals(fs.readFileSync(result)));
  assert.deepEqual(c.errors,[]);
  console.log((multiply?'RGB16 Multiply PSD:':'RGB16 PSD:')+' precise channel records, visibility, Unicode name and edited opacity roundtrip; sips RGB16 composite and FFmpeg agree exactly.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
