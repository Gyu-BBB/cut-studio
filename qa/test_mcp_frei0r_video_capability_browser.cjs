'use strict';
// Disposable checkout only: create a local test receipt, never load Invert0r.
const {launch}=require('./test_audio_meter_browser.cjs');
const {execFileSync}=require('node:child_process');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const root=path.resolve(__dirname,'..'), dir=path.join(root,'.frei0r-invert0r-v1'), receipt=path.join(dir,'receipt.json');
(async()=>{
 assert.ok(!fs.existsSync(dir),'Use a disposable checkout without an existing worker registration');
 assert.ok(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY);
 const py=process.env.CUT_STUDIO_MCP_PYTHON;
 assert.ok(py);
 // Match the SDK process's explicit isolation policy; nothing changes on the workstation.
 process.env.CUT_STUDIO_FREI0R_REQUIRE_SEATBELT='0';
 process.env.PYTHON=py;
 const c=await launch(),p=c.page;
 let created=false;
 try{
  const file=path.join(c.store,'color.mp4');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=c=0xd23219:s=96x64:r=24:d=0.25',
   '-vf','setsar=1,setparams=range=limited:color_primaries=bt709:color_trc=bt709:colorspace=bt709',
   '-an','-c:v','libx264','-threads','1','-pix_fmt','yuv420p',file]);
  const post=async(route,body,binary=false)=>{
   const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':binary?'application/octet-stream':'application/json',...(binary?{'X-Filename':'color.mp4'}:{})},
    body:binary?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const source=fs.readFileSync(file),{asset}=await post('api/assets',source,true);
  const id='frei0r-capability-check';
  await post('api/save',{id,version:1,name:id,width:720,height:720,fps:24,
   tracks:[{id:'v',type:'visual'}],assets:[asset],clips:[]});
  const project=path.join(c.store,'projects',id+'.cutstudio.json');
  const projectBefore=fs.readFileSync(project),media=path.join(c.store,'media');
  const preMedia=fs.readdirSync(media).sort(),mediaBefore=preMedia.map(n=>fs.readFileSync(path.join(media,n)));
  const fired=[];
  p.on('request',r=>{if(/\/api\/(native-tone-copy|frei0r-still|frei0r-video)/.test(r.url()))fired.push(r.url());});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  async function inspect(word,english,enabled){
   await p.reload({waitUntil:'networkidle0'});
   const res=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/native-tone-capabilities');
   await p.$eval('[data-asset-id="'+asset.id+'"] .asset-info',e=>e.click());
   const {externalVideoCapability:status,externalInvert}=await (await res).json();
   await p.waitForSelector('#source-overlay[open]');await p.$eval('#native-tone-section summary',e=>e.click());
   await p.waitForSelector('#native-tone-capability',{visible:true});
   assert.match(await p.$eval('#native-tone-capability',e=>e.textContent),english);
   assert.equal(await p.$eval('#native-tone-create',e=>e.disabled),!enabled);
   assert.equal(status.registration,word);
   assert.equal(status.isolationPolicy,'process-only');
   assert.equal(externalInvert,enabled);assert.equal(status.preflightReady,enabled);
   // Native loopback and MCP use the same interpreter so even runtime prerequisites must match.
   const out=JSON.parse(execFileSync(py,['-B','qa/test_mcp_frei0r_video_capability.py',c.store,'0'],
     {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:15000}));
   assert.deepEqual(status,out);
   return status;
  }
  await inspect('missing',/등록이 없어요/,false);
  // Explicit fixture registration reads the exact existing pinned bundle: does not execute it.
  execFileSync(py,['-B','frei0r_local.py','--register'],{cwd:root});created=true;
  const valid=fs.readFileSync(receipt);
  await inspect('verified',/등록을 확인했어요.*샌드박스 모드는 꺼져 있어요/,true);
  fs.writeFileSync(receipt,'{"declaredOnly":"corrupt synthetic metadata"}',{mode:0o600});
  const invalid=fs.readFileSync(receipt);
  await inspect('rejected',/검증되지 않았어요/,false);
  assert.deepEqual(fs.readFileSync(receipt),invalid);
  fs.writeFileSync(receipt,valid);
  await inspect('verified',/등록을 확인했어요/,true);
  assert.deepEqual(fs.readFileSync(receipt),valid);
  assert.deepEqual(fs.readFileSync(project),projectBefore);
  assert.deepEqual(fs.readdirSync(media).sort(),preMedia);
  assert.deepEqual(preMedia.map(n=>fs.readFileSync(path.join(media,n))),mediaBefore);
  assert.deepEqual(fired,[]);assert.deepEqual(c.errors,[]);
  console.log('PLG-04 missing → verified → rejected → recovered matches actual native Chrome and MCP; no effect worker request, no project/media changes.');
 }finally{
  if(created){fs.unlinkSync(receipt);fs.rmdirSync(dir);}
  await c.cleanup();
 }
})().catch(e=>{console.error(e);process.exitCode=1;});
