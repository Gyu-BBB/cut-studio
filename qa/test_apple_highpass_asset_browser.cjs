'use strict';
// First explicitly build the fixed helper in the disposable checkout only.
const {launch}=require('./test_audio_meter_browser.cjs'),assert=require('node:assert/strict'),
 fs=require('node:fs'),path=require('node:path'),{execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const run=args=>execFileSync(ff,['-v','error','-nostdin','-xerror',...args],{timeout:12000});
(async()=>{
 const install=path.resolve(__dirname,'../.apple-highpass-local-v1');
 const receipt=path.join(install,'receipt.json'),good=fs.readFileSync(receipt);
 const c=await launch(),p=c.page;
 try{
  const file=path.join(c.store,'highpass-reference.wav'),peakFile=path.join(c.store,'peak-reference.wav');
  const hz=[20,80,120,250,1000],tone=(amp)=>hz.map(x=>amp+`*sin(2*PI*${x}*t)`).join('+');
  function create(target,expr){
   run(['-f','lavfi','-i',`aevalsrc=${expr}:s=48000:d=0.5`,'-c:a','pcm_s24le','-threads','1',target]);
  }
  create(file,tone(.04)+'|'+tone(.037));create(peakFile,'0.95*sin(2*PI*180*t)|0.95*sin(2*PI*180*t)');
  const send=(route,body,name)=>fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
   body:name?body:JSON.stringify(body)}), originals=[file,peakFile].map(x=>fs.readFileSync(x));
  async function asset(bytes,name){
   const r=await send('assets',bytes,name);assert.equal(r.status,201,await r.clone().text());return (await r.json()).asset;
  }
  const source=await asset(originals[0],path.basename(file)),peak=await asset(originals[1],path.basename(peakFile)),
        dir=path.join(c.store,'media'),id='audio-native-highpass',route='assets/apple-highpass';
  const project={id,name:id,version:1,width:1280,height:720,fps:30,assets:[source,peak],
   tracks:[{id:'a',type:'audio'}],clips:[{id:'a1',kind:'audio',trackId:'a',assetId:source.id,start:0,sourceIn:0,duration:.5}]};
  assert.equal((await send('save',project)).status,200);
  const saved=path.join(c.store,'projects',id+'.cutstudio.json'),before=fs.readFileSync(saved),baseline=fs.readdirSync(dir).sort();
  for(const patch of [{approve:false},{cutoffHz:'120'},{cutoffHz:100},{assetId:peak.id},{helper:'worker'}]){
   const r=await send(route,{assetId:source.id,approve:true,cutoffHz:120,...patch});assert.equal(r.status,400,await r.clone().text());
  }
  fs.writeFileSync(receipt,JSON.stringify({...JSON.parse(good),workerSize:1}));
  assert.deepEqual(await (await fetch(c.info+'api/'+route)).json(),{available:false});
  assert.equal((await send(route,{assetId:source.id,approve:true,cutoffHz:120})).status,400);
  assert.deepEqual(fs.readdirSync(dir).sort(),baseline);
  fs.writeFileSync(receipt,good);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===2);
  const decode=f=>run(['-i',f,'-f','f32le','-']),input=decode(path.join(dir,source.id+'.wav'));
  assert.ok(input.readFloatLE(8)!==Math.round(input.readFloatLE(8)*32768)/32768);
  const outputs=[];
  function amplitude(buf,f,ch){
   let re=0,im=0;
   for(let i=4800;i<24000;i++){
    const x=buf.readFloatLE(i*8+ch*4),phi=2*Math.PI*f*i/48000;
    re+=x*Math.cos(phi);im+=x*Math.sin(phi);
   }
   return Math.hypot(re,im);
  }
  for(const cutoffHz of [80,120,250]){
   await p.click('#apple-highpass-open');await p.select('#apple-highpass-source',source.id);
   await p.select('#apple-highpass-cutoff',String(cutoffHz));
   assert.equal(await p.$eval('#apple-highpass-create',n=>n.disabled),true);
   await p.click('#apple-highpass-approved');
   await p.waitForFunction(()=>!document.querySelector('#apple-highpass-create').disabled,{timeout:5000});
   const pending=p.waitForResponse(r=>r.url()===c.info+'api/'+route&&r.request().method()==='POST'&&r.ok());
   await p.click('#apple-highpass-create');
   const result=(await (await pending).json()).asset;
   await p.waitForFunction(()=>!document.querySelector('#apple-highpass-dialog').open);
   const {inputPcmSha256}=result.appleHighpass;
   assert.match(inputPcmSha256,/^[0-9a-f]{64}$/);
   assert.deepEqual(result.appleHighpass,{sourceId:source.id,recipeVersion:1,cutoffHz,resonanceDb:0,frames:24000,inputPcmSha256,unit:'aufx/hpas/appl'});
   const audio=path.join(dir,result.id+'.wav'),meta=JSON.parse(execFileSync(probe,['-v','error','-show_streams','-of','json',audio])).streams[0];
   assert.deepEqual([meta.codec_name,meta.channels,meta.sample_rate,meta.duration_ts],['pcm_s24le',2,'48000',24000]);
   const actual=decode(audio),reference=execFileSync(path.join(install,'worker'),['--frames','24000','--cutoff-hz',String(cutoffHz),'--render'],
                                                    {input,maxBuffer:300000,timeout:15000});
   for(let i=0;i<actual.length;i+=4)assert.ok(Math.abs(actual.readFloatLE(i)-reference.readFloatLE(i))<=.500001/(1<<23));
   for(let ch=0;ch<2;ch++){
    const db=f=>20*Math.log10(amplitude(actual,f,ch)/amplitude(input,f,ch));
    assert.ok(db(20)<-20&&Math.abs(db(1000))<.3,JSON.stringify([cutoffHz,ch,db(20),db(1000)]));
    assert.ok(Math.abs(db(cutoffHz))<.12);
   }
   outputs.push(result);
  }
  assert.deepEqual(fs.readFileSync(saved),before);
  await p.click('#apple-highpass-open');
  assert.equal(await p.$$eval('#apple-highpass-source option',(n,id)=>n.some(o=>o.value===id),outputs[0].id),false);
  await p.click('#apple-highpass-close');
  assert.equal((await send(route,{assetId:outputs[0].id,approve:true,cutoffHz:120})).status,400);
  assert.equal((await send('assets/apple-eq',{assetId:outputs[0].id,approve:true,gainDb:-6})).status,400);
  await p.click('#project-save');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.asset-card').length===5);
  const reload=JSON.parse(fs.readFileSync(saved));assert.equal(reload.clips[0].assetId,source.id);
  for(const asset of outputs)assert.deepEqual(reload.assets.find(x=>x.id===asset.id).appleHighpass,asset.appleHighpass);
  const replay={assetId:source.id,previousAssetId:outputs[1].id,approve:true};
  const inventory=()=>fs.readdirSync(dir).sort(),after=inventory(),afterSave=fs.readFileSync(saved);
  assert.equal((await send(route,{...replay,assetId:peak.id})).status,400);
  const registered=path.join(dir,source.id+'.wav');
  try{
   // Same container shape, rate, bit depth and sample count, different PCM.
   fs.writeFileSync(registered,originals[1]);
   const changed=await send(route,replay);assert.equal(changed.status,400);
   assert.match((await changed.json()).error,/원본 WAV의 샘플이 이전 사본/);
   assert.deepEqual(inventory(),after);assert.deepEqual(fs.readFileSync(saved),afterSave);
  }finally{fs.writeFileSync(registered,originals[0]);}
  await p.click('#apple-highpass-open');
  await p.select('#apple-highpass-previous',outputs[1].id);
  assert.equal(await p.$eval('#apple-highpass-source',n=>n.value),source.id);
  assert.equal(await p.$eval('#apple-highpass-cutoff',n=>n.value),'120');
  assert.equal(await p.$eval('#apple-highpass-create',n=>n.disabled),true);
  await p.click('#apple-highpass-approved');
  await p.waitForFunction(()=>!document.querySelector('#apple-highpass-create').disabled,{timeout:5000});
  const same=p.waitForResponse(r=>r.url()===c.info+'api/'+route&&r.request().method()==='POST'&&r.ok());
  await p.click('#apple-highpass-create');
  const repeated=(await (await same).json()).asset;
  await p.waitForFunction(()=>!document.querySelector('#apple-highpass-dialog').open);
  assert.deepEqual(repeated.appleHighpass,outputs[1].appleHighpass);
  assert.deepEqual(fs.readFileSync(path.join(dir,repeated.id+'.wav')),fs.readFileSync(path.join(dir,outputs[1].id+'.wav')));
  const fresh=await send(route,{...replay,cutoffHz:250});assert.equal(fresh.status,201);
  const renewed=(await fresh.json()).asset;
  assert.deepEqual(renewed.appleHighpass,outputs[2].appleHighpass);
  assert.deepEqual(fs.readFileSync(path.join(dir,renewed.id+'.wav')),fs.readFileSync(path.join(dir,outputs[2].id+'.wav')));
  assert.deepEqual(fs.readFileSync(saved),afterSave);
  assert.deepEqual([file,peakFile].map(x=>fs.readFileSync(x)),originals);
  assert.deepEqual(fs.readFileSync(path.join(dir,source.id+'.wav')),originals[0]);assert.deepEqual(c.errors,[]);
  console.log('Mac Chromium real Apple AUHiPass 80/120/250 Hz, measured bass attenuation and passband, exact stereo PCM clock and 24-bit rounding, safe no-overwrite, clipping refusal, exact saved-state replay, same-shape changed PCM refusal and recovery.');
 }finally{fs.writeFileSync(receipt,good);await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
