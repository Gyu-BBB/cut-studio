'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const sweep=process.env.CUT_STUDIO_QA_APPLE_EQ_CENTERS==='1';
const pcm24=process.env.CUT_STUDIO_QA_APPLE_EQ_PCM24==='1';
const run=args=>execFileSync(ff,['-v','error','-nostdin','-xerror',...args],{timeout:15000});
(async()=>{
 const c=await launch(),p=c.page,receipt=path.resolve(__dirname,'../.apple-eq-local-v2/receipt.json');
 const goodReceipt=fs.readFileSync(receipt);
 try{
  const tiny=path.join(c.store,'wooden-synthetic.wav'),loud=path.join(c.store,'headroom-control.wav');
  function fixture(file,amp){
   const x=`${amp}*sin(2*PI*1000*t)`;
   run(['-f','lavfi','-i',`aevalsrc=${x}+0.025*sin(2*PI*250*t)|${x}+0.020*sin(2*PI*4000*t):s=48000:d=0.5`,
        '-c:a',pcm24?'pcm_s24le':'pcm_s16le','-threads','1',file]);
  }
  fixture(tiny,.1);fixture(loud,.74);
  const send=(route,body,name)=>fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
   body:name?body:JSON.stringify(body)});
  const sources=[];
  for(const f of [tiny,loud]){
   const r=await send('api/assets',fs.readFileSync(f),path.basename(f));
   assert.equal(r.status,201,await r.clone().text());sources.push((await r.json()).asset);
  }
  const [quiet,peak]=sources,id='qa-apple-fixed-eq',media=path.join(c.store,'media');
  assert.deepEqual(quiet.appleEqPcmSource,{frames:24000,bits:pcm24?24:16});
  assert.deepEqual(quiet.aafPcmSource,pcm24?undefined:{samples:24000});
  const original=fs.readFileSync(path.join(media,quiet.id+'.wav'));
  const project={id,name:id,version:1,width:1280,height:720,fps:30,assets:sources,
   tracks:[{id:'a',name:'Audio',type:'audio'}],
   clips:[{id:'a1',kind:'audio',trackId:'a',assetId:quiet.id,start:0,sourceIn:0,duration:.5}]};
  assert.equal((await send('api/save',project)).status,200);
  const saved=path.join(c.store,'projects',id+'.cutstudio.json'),before=fs.readFileSync(saved);
  const inventory=()=>fs.readdirSync(media).sort();
  const originalInventory=inventory();
  assert.equal((await send('api/assets/apple-eq',{assetId:quiet.id,gainDb:6,approve:false})).status,400);
  assert.equal((await send('api/assets/apple-eq',{assetId:quiet.id,gainDb:9,approve:true})).status,400);
  // An ordinary mismatched build receipt, not a replacement/exploit executable.
  fs.writeFileSync(receipt,JSON.stringify({...JSON.parse(goodReceipt),workerSize:1}));
  assert.equal((await (await fetch(c.info+'api/assets/apple-eq')).json()).available,false);
  assert.equal((await send('api/assets/apple-eq',{assetId:quiet.id,gainDb:6,approve:true})).status,400);
  assert.deepEqual(inventory(),originalInventory);
  fs.writeFileSync(receipt,goodReceipt);

  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2);
  await p.click('#apple-eq-open');await p.waitForFunction(()=>document.querySelectorAll('#apple-eq-source option').length===3);
  assert.equal(await p.$eval('#apple-eq-create',n=>n.disabled),true);
  await p.select('#apple-eq-source',peak.id);await p.select('#apple-eq-gain','6');await p.click('#apple-eq-approved');
  await p.click('#apple-eq-create');
  await p.waitForFunction(()=>document.querySelector('#apple-eq-status').textContent.includes('클리핑'));
  assert.deepEqual(inventory(),originalInventory);
  await p.select('#apple-eq-source',quiet.id);
  assert.equal(await p.$eval('#apple-eq-create',n=>n.disabled),true);
  await p.click('#apple-eq-approved');
  const done=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/assets/apple-eq')&&r.ok());
  await p.click('#apple-eq-create');
  const response=await done;assert.equal(response.status(),201);
  const {asset}=await response.json();assert.notEqual(asset.id,quiet.id);
  const {inputPcmSha256}=asset.appleEq;
  assert.match(inputPcmSha256,/^[0-9a-f]{64}$/);
  assert.deepEqual(asset.appleEq,{sourceId:quiet.id,recipeVersion:2,gainDb:6,centerHz:1000,bandwidthOctaves:.5,frames:24000,inputPcmSha256});
  await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===3);
  assert.deepEqual(fs.readFileSync(saved),before); // doesn't auto-save or retarget the clip
  const eqPath=path.join(media,asset.id+'.wav');
  const s=JSON.parse(execFileSync(probe,['-v','error','-show_streams','-of','json',eqPath],{encoding:'utf8'})).streams[0];
  assert.deepEqual([s.codec_name,s.channels,s.sample_rate,s.duration_ts],['pcm_s24le',2,'48000',24000]);
  const decode=file=>run(['-i',file,'-vn','-c:a','pcm_f32le','-f','f32le','-']);
  const source=decode(path.join(media,quiet.id+'.wav')),processed=decode(eqPath);
  assert.equal(source.length,processed.length);
  if(pcm24){
   assert.ok([...Array(256)].some((_,i)=>{
    const code=Math.round(source.readFloatLE(i*4)*(1<<23));
    return code%256!==0;
   }),'source deliberately exercises precision past PCM16');
   // Independent reference input decoding with FFmpeg, directly to the same fixed AU.
   // The point is the registered WAV read/quantization and boundary clock, not a new EQ algorithm.
   const executable=path.resolve(__dirname,'../.apple-eq-local-v2/worker');
   const ref=execFileSync(executable,['--frames','24000','--gain-db','6','--center-hz','1000','--render'],
                         {input:source,maxBuffer:300000,timeout:15000});
   assert.equal(ref.length,processed.length);
   for(const frame of [0,1,511,512,513,1023,1024,23998,23999]){
    for(let ch=0;ch<2;ch++){
     const i=frame*8+ch*4,expected=ref.readFloatLE(i),actual=processed.readFloatLE(i);
     assert.ok(Math.abs(actual-expected)<=.500001/(1<<23),JSON.stringify({frame,ch,actual,expected}));
    }
   }
  }
  const noStack=await send('api/assets/apple-eq',{assetId:asset.id,gainDb:6,approve:true});
  assert.equal(noStack.status,400);

  function amp(buf,hz,ch){
   let re=0,im=0;
   for(let i=4800;i<24000;i++){
    const v=buf.readFloatLE(i*8+ch*4),t=i*2*Math.PI*hz/48000;
    re+=v*Math.cos(t);im+=v*Math.sin(t);
   }
   return Math.hypot(re,im);
  }
  for(const [hz,ch,goal] of [[1000,0,6],[1000,1,6],[250,0,0],[4000,1,0]]){
   const db=20*Math.log10(amp(processed,hz,ch)/amp(source,hz,ch));
   assert.ok(Math.abs(db-goal)<.25,JSON.stringify({hz,ch,db}));
  }
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===3);
  const roundtrip=JSON.parse(fs.readFileSync(saved));assert.equal(roundtrip.clips[0].assetId,quiet.id);
  assert.deepEqual(roundtrip.assets.find(a=>a.id===asset.id).appleEq,asset.appleEq);
  assert.deepEqual(fs.readFileSync(path.join(media,quiet.id+'.wav')),original);
  const served=await fetch(c.info+'media/'+asset.id);assert.equal(served.status,200);
  assert.deepEqual(Buffer.from(await served.arrayBuffer()),fs.readFileSync(eqPath));
  const inventoryAfter=inventory(),req={assetId:quiet.id,previousAssetId:asset.id,gainDb:6,approve:true};
  assert.equal((await send('api/assets/apple-eq',{...req,assetId:peak.id})).status,400);
  const registered=path.join(media,quiet.id+'.wav');
  try{
   fs.writeFileSync(registered,fs.readFileSync(path.join(media,peak.id+'.wav')));
   const changed=await send('api/assets/apple-eq',req);assert.equal(changed.status,400);
   assert.match((await changed.json()).error,/샘플이 이전 사본/);
  }finally{fs.writeFileSync(registered,original);}
  assert.deepEqual(inventory(),inventoryAfter);
  async function reuse(gain,center=1000,prior=asset){
   await p.click('#apple-eq-open');
   assert.equal(await p.$eval('#apple-eq-source',(n,id)=>[...n.options].some(o=>o.value===id),asset.id),false);
   await p.select('#apple-eq-previous',prior.id);
   assert.equal(await p.$eval('#apple-eq-source',n=>n.value),quiet.id);
   assert.equal(await p.$eval('#apple-eq-gain',n=>n.value),String(prior.appleEq.gainDb));
   assert.equal(await p.$eval('#apple-eq-center',n=>n.value),String(prior.appleEq.centerHz));
   assert.equal(await p.$eval('#apple-eq-create',n=>n.disabled),true);
   if(gain!==prior.appleEq.gainDb)await p.select('#apple-eq-gain',String(gain));
   if(center!==prior.appleEq.centerHz)await p.select('#apple-eq-center',String(center));
   await p.click('#apple-eq-approved');
   const ready=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/assets/apple-eq')&&r.ok());
   await p.click('#apple-eq-create');
   const re=await ready;assert.equal(re.status(),201);
   const {asset:newAsset}=await re.json();
   await p.waitForSelector('#apple-eq-dialog[open]',{hidden:true});
   assert.equal(newAsset.appleEq.sourceId,quiet.id);
   assert.equal(newAsset.appleEq.inputPcmSha256,inputPcmSha256);
   assert.equal(newAsset.appleEq.gainDb,gain);assert.equal(newAsset.appleEq.centerHz,center);
   return newAsset;
  }
  const replay=await reuse(6);
  assert.deepEqual(fs.readFileSync(path.join(media,replay.id+'.wav')),fs.readFileSync(eqPath));
  const adjusted=await reuse(-6),readjusted=decode(path.join(media,adjusted.id+'.wav'));
  for(const [hz,ch,goal] of [[1000,0,-6],[1000,1,-6],[250,0,0],[4000,1,0]]){
   const db=20*Math.log10(amp(readjusted,hz,ch)/amp(source,hz,ch));
   assert.ok(Math.abs(db-goal)<.25,JSON.stringify({hz,ch,db}));
  }
  if(sweep){
   for(const [center,ch,gain] of [[250,0,6],[4000,1,-6]]){
    const copy=await reuse(gain,center);
    const mix=decode(path.join(media,copy.id+'.wav'));
    assert.equal(mix.length,source.length);
    const primary=20*Math.log10(amp(mix,center,ch)/amp(source,center,ch));
    const reference=20*Math.log10(amp(mix,1000,ch)/amp(source,1000,ch));
    assert.ok(Math.abs(primary-gain)<.25&&Math.abs(reference)<.25,JSON.stringify({center,ch,gain,primary,reference}));
    const replay=await reuse(gain,center,copy);
    assert.deepEqual(fs.readFileSync(path.join(media,replay.id+'.wav')),fs.readFileSync(path.join(media,copy.id+'.wav')));
   }
   const denied=await send('api/assets/apple-eq',{...req,centerHz:800});
   assert.equal(denied.status,400);
  }
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(n=>document.querySelectorAll('.asset-card').length===n,{},sweep?9:5);
  assert.equal(JSON.parse(fs.readFileSync(saved)).clips[0].assetId,quiet.id);
  assert.deepEqual(fs.readFileSync(registered),original);
  assert.deepEqual(c.errors,[]);
  console.log('Mac Apple AU EQ: validated optional helper, cloned registered WAV, actual PCM and unchanged original/timeline, bad receipt and peak refused; gain replay exact, adjusted copy uses the unchanged original.');
 }finally{fs.writeFileSync(receipt,goodReceipt);await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
