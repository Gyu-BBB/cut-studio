'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{inflateSync}=require('node:zlib');
const w=1280,h=720,ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const points=[[5,5],[100,60],[300,300]];
const top=[65535,2570,53249,32768], bottom=[128,386,32767,65535];
const q=p=>p.map(n=>Math.round(n/257));
const expected=(o)=>points.map(([x])=>x===100?q(bottom).slice(0,3).map((v,i)=>Math.round(v+(q(top)[i]-v)*q(top)[3]/255*o)).concat(255):q(bottom));
const approx=(a,b,max)=>a.forEach((px,i)=>px.forEach((x,j)=>assert.ok(Math.abs(x-b[i][j])<=max,JSON.stringify({a,b,max}))));
function pixels(file,format='rgba'){
 const raw=execFileSync(ff,['-v','error','-i',file,'-frames:v','1','-pix_fmt',format,'-f','rawvideo','-'],{maxBuffer:w*h*8+65536});
 const words=format==='rgba64be';
 return points.map(([x,y])=>Array.from({length:4},(_,c)=>words?raw.readUInt16BE(8*(y*w+x)+2*c):raw[4*(y*w+x)+c]));
}
function profile(file){
 const raw=fs.readFileSync(file);for(let k=8;k+12<=raw.length;){
  const n=raw.readUInt32BE(k),tag=raw.toString('ascii',k+4,k+8),b=raw.subarray(k+8,k+8+n);
  if(tag==='iCCP')return inflateSync(b.subarray(b.indexOf(0)+2));
  k+=n+12;
 }return null;
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const original=path.join(c.store,'rgb16.psd'),bad=path.join(c.store,'unknown16.psd');
  for(const file of [original,bad])execFileSync('python3',['qa/psd_rgb16_chart.py',file,...(file===bad?['bad']:[])]);
  const input=fs.readFileSync(original);
  // Independent decoding of the original 16-bit composite proves values and
  // nontrivial sub-byte bits survived in the source before any app conversion.
  const orig=pixels(original,'rgba64be');
  const f=top[3]/65535*191/255;
  assert.deepEqual(orig,[bottom,bottom.slice(0,3).map((v,i)=>Math.round(v+(top[i]-v)*f)).concat(65535),bottom]);
  const id='rgb16-layers',name='RGB16 layer copy';
  assert.ok((await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
   body:JSON.stringify({version:1,id,name,width:w,height:h,fps:30,tracks:[{id:'v',type:'visual',name:'Blank'}],assets:[],clips:[]})})).ok);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(n){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction((name,n)=>document.querySelector('#project-name').value===name&&document.querySelectorAll('.tl-clip').length===n,{},name,n);
  }
  await open(0);
  const media=path.join(c.store,'media');
  const before=fs.readdirSync(media).sort();
  async function choose(file,apply){
   await p.waitForFunction(()=>!document.querySelector('#psd-rgb16-copy-button').disabled);

   await (await p.$('#psd-rgb16-copy-input')).uploadFile(file);
   await p.waitForSelector('.psd-import-report[open]');
   const buttons=await p.$$eval('.psd-report-actions button',buttons=>buttons.map(b=>b.textContent));
   assert.equal(buttons.length,file===bad?1:2);
   if(file!==bad)assert.match(await p.$eval('.psd-import-report',e=>e.textContent),/8비트로 반올림/);
   await p.$eval('.psd-report-actions button:'+(apply?'last':'first')+'-child',n=>n.focus());
   await p.keyboard.press('Enter');
   await p.waitForFunction(()=>!document.querySelector('.psd-import-report[open]'));
  }
  await choose(bad,false);await choose(original,false);
  assert.deepEqual(fs.readdirSync(media).sort(),before);
  assert.ok(!fs.existsSync(path.join(c.store,'psd-rgb16-sources')));
  await choose(original,true);
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===3);
  async function save(){
   const r=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await r;
   return JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json')));
  }
  const saved=await save(),tracks=saved.tracks.slice(1),clips=tracks.map(t=>saved.clips.find(q=>q.trackId===t.id));
  assert.deepEqual(tracks.map(t=>t.name),['Background','Gradient checkpoint','Hidden']);
  assert.equal(tracks[2].muted,true);assert.deepEqual(clips.map(c=>c.opacity),[1,191/255,1]);
  const local=fs.readFileSync('/System/Library/ColorSync/Profiles/sRGB Profile.icc');
  for(const [i,clip] of clips.entries()){
   const record=JSON.parse(fs.readFileSync(path.join(media,clip.assetId+'.json')));
   const file=path.join(media,record.filename);
   assert.deepEqual(profile(file),local);
   const clear=[0,0,0,0];
   assert.deepEqual(pixels(file),i===0?points.map(()=>q(bottom)):[clear,q(i===1?top:[65535,65535,0,65535]),clear]);
  }
  const cdp=await p.createCDPSession();
  async function download(){
   const dir=fs.mkdtempSync(path.join(c.store,'frame-'));
   await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
   await p.click('#export-frame-png');
   for(let i=0;i<100;i++){
    const name=fs.readdirSync(dir).find(n=>n.endsWith('.png'));
    if(name)return pixels(path.join(dir,name));
    await new Promise(r=>setTimeout(r,25));
   }
   throw Error('PNG missing');
  }
  const dir=fs.mkdtempSync(path.join(c.store,'original-download-'));
  await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dir});
  const response=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/psd/rgb16-source'));
  await p.click('#psd-rgb16-source-button');
  const originalResult=await response;
  if(originalResult.status()!==200)assert.fail(await originalResult.text());
  assert.match(originalResult.headers()['content-disposition'],/^attachment/);
  const downloaded=path.join(dir,'cut-studio-original-rgb16.psd');
  for(let i=0;i<120&&!fs.existsSync(downloaded);i++)await new Promise(r=>setTimeout(r,25));
  assert.deepEqual(fs.readFileSync(downloaded),input);
  await open(3);
  const requestSource=project=>fetch(c.info+'api/psd/rgb16-source',{method:'POST',
   headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
  let result=await requestSource(saved);
  assert.equal(result.status,200);
  assert.deepEqual(Buffer.from(await result.arrayBuffer()),input);
  const archiveFile=path.join(c.store,'psd-rgb16-sources',clips[0].assetId+'.source');
  const intact=fs.readFileSync(archiveFile),damaged=Buffer.from(intact);
  damaged[damaged.length-1]^=1;
  fs.writeFileSync(archiveFile,damaged);
  assert.equal((await requestSource(saved)).status,422);
  fs.writeFileSync(archiveFile,intact);
  const other={...saved,id:'another-project'};
  assert.equal((await requestSource(other)).status,422);
  const moved={...saved,clips:saved.clips.map(c=>c.id===clips[1].id?{...c,start:1/30}:c)};
  assert.equal((await requestSource(moved)).status,422);
  const swapped={...saved,tracks:[saved.tracks[0],tracks[1],tracks[0],tracks[2]]};
  assert.equal((await requestSource(swapped)).status,422);
  const hidden={...saved,tracks:saved.tracks.map(t=>t.id===tracks[1].id?{...t,muted:true}:t)};
  assert.equal((await requestSource(hidden)).status,422);
  approx(await download(),expected(191/255),2);
  approx(await download(),orig.map(q),2);
  await p.$eval('.tl-clip[data-clip-id="'+clips[1].id+'"]',n=>n.focus());await p.keyboard.press('Enter');
  const field='#inspector [data-clip-field=opacity]';
  await p.waitForSelector(field);
  await p.$eval(field,n=>{n.value='25';n.dispatchEvent(new Event('input',{bubbles:true}));n.dispatchEvent(new Event('change',{bubbles:true}));});
  const revised=await save();
  assert.equal(revised.clips.find(r=>r.id===clips[1].id).opacity,.25);
  await open(3);
  approx(await download(),expected(.25),2);
  assert.equal((await requestSource(revised)).status,422);
  const refused=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/psd/rgb16-source'));
  await p.click('#psd-rgb16-source-button');
  assert.equal((await refused).status(),422);
  assert.deepEqual(input,fs.readFileSync(original));
  assert.deepEqual(c.errors,[]);
  console.log('PSD RGB16 Lr16 raw + PackBits, independent FFmpeg 16-bit composite, exact per-layer RGBA8 and ICC, PNG parity editable opacity after reopening, byte-exact archived source download and changed-state refusals.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
