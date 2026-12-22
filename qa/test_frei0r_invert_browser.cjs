// Mac: in disposable checkout; already installed pinned Frei0r required.
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3';
const repo=path.resolve(__dirname,'..'),reg=path.join(repo,'.frei0r-invert0r-v1');
const raw=Buffer.from(Array.from({length:256},(_,i)=>i%4===3?[255,128,0,240][(i>>2)%4]:(i*31)%256));
const expected=Buffer.from(Array.from(raw,(x,i)=>i%4===3?x:255-x));
const args=['-B','-c','import sys,native_tone as m; width=int(sys.argv[1]); sys.stdout.buffer.write(m.encode(width,8,None,sys.stdin.buffer.read()))'];
function existing(p){try{fs.lstatSync(p);return true;}catch(e){if(e.code!=='ENOENT')throw e;return false;}}
(async()=>{
 assert.ok(!existing(reg),'Use a disposable checkout without any existing Invert0r registration');
 let created=false;
 const c=await launch(),p=c.page;
 try{
  const png=execFileSync(py,[...args,'8'],{cwd:repo,input:raw});
  const wrong=execFileSync(py,[...args,'7'],{cwd:repo,input:raw.subarray(0,7*8*4)});
  const send=async(route,value,name)=>{
   const response=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?value:JSON.stringify(value)});
   return {status:response.status,data:await response.json()};
  };
  const add=async (bytes,name)=>{const r=await send('api/assets',bytes,name);assert.equal(r.status,201);return r.data.asset;};
  const a=await add(png,'invert-source.png'), odd=await add(wrong,'wrong-size.png');
  const id='fixed-frei0r-test';
  assert.ok((await send('api/save',{version:1,id,name:id,width:1280,height:720,fps:30,
    tracks:[{id:'v',type:'visual',name:'Video'}],assets:[a,odd],clips:[]})).status<300);
  const project=path.join(c.store,'projects',id+'.cutstudio.json'),beforeProject=fs.readFileSync(project),media=()=>fs.readdirSync(path.join(c.store,'media')).sort();
  const before=media();
  const capabilities=async()=>await (await fetch(c.info+'api/native-tone-capabilities')).json();
  const copy=(asset,fields={})=>send('api/native-tone-copy',{assetId:asset.id,mode:'invert0r',...fields});
  assert.equal((await capabilities()).externalInvert,false);
  assert.equal((await copy(a)).data.reason,'externalUnavailable');
  assert.ok(!existing(reg));assert.deepEqual(media(),before);
  execFileSync(py,['-B','frei0r_local.py','--register'],{cwd:repo});created=true;
  assert.equal((await capabilities()).externalInvert,true);
  assert.equal((await copy(a,{plugin:'/opt/homebrew/lib/custom.so'})).data.reason,'mode');
  assert.equal((await copy(odd)).data.reason,'externalGeometry');
  const receipt=path.join(reg,'receipt.json'),savedReceipt=fs.readFileSync(receipt);
  try{
   fs.writeFileSync(receipt,JSON.stringify({...JSON.parse(savedReceipt),bundleSha256:'0'.repeat(64)}));
   assert.equal((await capabilities()).externalInvert,false);
   assert.equal((await copy(a)).data.reason,'externalUnavailable');
   assert.deepEqual(media(),before);assert.deepEqual(fs.readFileSync(project),beforeProject);
  }finally{fs.writeFileSync(receipt,savedReceipt);}
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.$eval('[data-asset-id="'+a.id+'"] .asset-info',e=>e.click());
  await p.waitForSelector('#source-overlay[open]');
  await p.$eval('#native-tone-section summary',e=>e.click());
  await p.waitForFunction(()=>!document.querySelector('#native-tone-mode').disabled);
  await p.select('#native-tone-mode','invert0r');
  assert.ok(await p.$eval('#native-tone-create',e=>!e.disabled));
  const [res]=await Promise.all([p.waitForResponse(r=>new URL(r.url()).pathname==='/api/native-tone-copy'),p.click('#native-tone-create')]);
  const result=await res.json();assert.equal(res.status(),201,JSON.stringify(result));
  await p.waitForFunction(()=>/새 미디어를 추가|Added a new media item/.test(document.querySelector('#native-tone-status').textContent));
  const bytes=async asset=>Buffer.from(await (await fetch(c.info.slice(0,-1)+asset.url)).arrayBuffer());
  const derived=await bytes(result.asset);
  assert.deepEqual(execFileSync(ff,['-v','error','-i','-','-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{input:derived}),expected);
  assert.deepEqual(await bytes(a),png);assert.deepEqual(fs.readFileSync(project),beforeProject);
  assert.equal(media().length,before.length+2);
  await p.$eval('#source-close',e=>e.click());await p.waitForFunction(()=>!document.querySelector('#source-overlay').open);
  const release=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await release;await p.reload({waitUntil:'networkidle0'});
  await p.$eval('[data-asset-id="'+result.asset.id+'"] .asset-add',e=>e.click());await p.waitForSelector('.tl-clip');
  assert.deepEqual(c.errors,[]);
  console.log('Frei0r real third-party ABI: registered pinned Invert0r, exact 64 RGBA pixels incl alpha, local Media/save/reopen/timeline; absent, mismatched receipt, dimensions and arbitrary plugin path refused.');
 }finally{
  try{await c.cleanup();}
  finally{if(created){fs.unlinkSync(path.join(reg,'receipt.json'));fs.rmdirSync(reg);}}
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
