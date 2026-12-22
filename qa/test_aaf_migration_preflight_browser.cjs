'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const run=args=>execFileSync(ff,['-v','error','-nostdin','-xerror',...args],{timeout:12000});
(async()=>{
 const tools=fs.mkdtempSync(path.join(os.tmpdir(),'cut-aaf-no-worker-')),worker=path.join(tools,'worker');
 const launched=worker+'.started';
 // This only catches an accidental execution. No pyaaf2 or external binary
 // is needed by preflight: a local executable's existence is not a codec proof.
 fs.writeFileSync(worker,'#!/bin/sh\nprintf run > "$0.started"\nexit 1\n',{mode:0o700});
 const prior=process.env.CUT_STUDIO_AAF_PYTHON;
 process.env.CUT_STUDIO_AAF_PYTHON=worker;
 let c;
 try{
  c=await launch();
  const p=c.page,files=['source-portrait.mp4','source-beep.wav','source-pair.wav'].map(n=>path.join(c.store,n));
  run(['-f','lavfi','-i','testsrc2=size=320x180:rate=25','-an','-t','0.60','-pix_fmt','yuv420p',
       '-field_order','progressive','-color_range','tv','-colorspace','bt709','-color_primaries','bt709','-color_trc','bt709',
       '-c:v','libx264','-bsf:v','h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1:video_full_range_flag=0','-threads','1',files[0]]);
  for(let i=1;i<=2;i++)run(['-f','lavfi','-i','sine=f=419:sample_rate=48000','-t','0.60','-ac',String(i),'-c:a','pcm_s16le',files[i]]);
  async function post(route,body,name){
   return fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?body:JSON.stringify(body)});
  }
  const assets=[];
  for(const f of files){
   const r=await post('api/assets',fs.readFileSync(f),path.basename(f));
   assert.equal(r.status,201,await r.clone().text());assets.push((await r.json()).asset);
  }
  const [v,mono,stereo]=assets;
  const project={version:1,id:'qa-aaf-mono',name:'Test private label',width:1280,height:720,fps:25,assets:[v,mono],
    tracks:[{id:'v1',type:'visual'},{id:'a1',type:'audio'}],clips:[
     {id:'cut1',trackId:'v1',kind:'video',assetId:v.id,start:2/25,sourceIn:3/25,duration:6/25},
     {id:'cut2',trackId:'a1',kind:'audio',assetId:mono.id,start:3/25,sourceIn:2/25,duration:5/25},
    ]};
  const paired={...project,id:'qa-aaf-stereo',name:'Test stereo',assets:[v,stereo],
    clips:[project.clips[0],{...project.clips[1],assetId:stereo.id}]};
  const limited={...project,id:'qa-aaf-effects',name:'Test effects',
    clips:[{...project.clips[0],brightness:.2},project.clips[1]]};
  for(const pr of [project,paired,limited])assert.equal((await post('api/save',pr)).status,200);
  const snapshot=()=>Object.fromEntries(['projects','media','exports'].flatMap(dir=>
    fs.readdirSync(path.join(c.store,dir)).sort().map(f=>[dir+'/'+f,fs.readFileSync(path.join(c.store,dir,f))])));
  const before=snapshot(),downloads=path.join(c.store,'qa-downloads');fs.mkdirSync(downloads);
  const cdp=await p.createCDPSession();await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(pr){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),pr.id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},pr.name);
   await p.click('#exchange-menu summary');
   await p.click('#exchange-preflight-open');
  }
  async function check(format){
   await p.select('#exchange-preflight-format',format);
   const [r]=await Promise.all([p.waitForResponse(x=>x.url().endsWith('/api/exchange/preflight')&&x.request().method()==='POST'),p.click('#exchange-preflight-run')]);
   assert.equal(r.status(),200,await r.text());
   await p.waitForFunction(()=>!document.querySelector('#exchange-preflight-run').disabled);
   const result=await r.json();assert.doesNotMatch(JSON.stringify(result),/Test private label|source-beep|source-portrait|\.mp4|\.wav|\/|\\/);
   return result;
  }
  const yes={status:'review',worker:'configured-not-tested',videoCuts:1,audioCuts:1,manualRelink:true};
  await open(project);
  assert.deepEqual(await check('aaf'),{format:'aaf',...yes});
  assert.match(await p.$eval('#exchange-preflight-status',e=>e.textContent),/작업기의 설정만 확인/);
  assert.match(await p.$eval('#exchange-preflight-warnings',e=>e.textContent),/수동으로 연결/);
  assert.deepEqual(await check('aaf-stereo'),{format:'aaf-stereo',status:'blocked',reason:'pairedStereo'});
  await p.click('#exchange-preflight-close');
  await open(paired);assert.deepEqual(await check('aaf-stereo'),{format:'aaf-stereo',...yes});
  await p.click('#exchange-preflight-close');
  await open(limited);assert.deepEqual(await check('aaf'),{format:'aaf',status:'blocked',reason:'unsupported'});
  const refused=await post('api/exchange/aaf/export-offline',{project:limited,acknowledgeOffline:true});
  assert.equal(refused.status,422);assert.deepEqual(await refused.json(),{reason:'unsupported'});
  await p.click('#exchange-preflight-close');
  await p.select('#ui-language','en');await open(project);
  fs.chmodSync(worker,0o600);
  assert.deepEqual(await check('aaf'),{format:'aaf',status:'blocked',reason:'parser',videoCuts:1,audioCuts:1,manualRelink:true});
  assert.match(await p.$eval('#exchange-preflight-status',e=>e.textContent),/not configured or executable/);
  assert.ok(!fs.existsSync(launched),'preflight must never execute the worker');
  assert.deepEqual(fs.readdirSync(downloads),[]);
  assert.deepEqual(snapshot(),before);
  assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome AAF preflight: mono/LR cut plans, genuine source metadata, unsupported plan matches confirmed export refusal, unavailable worker, no subprocess launch/download or project/media changes.');
 }finally{
  try{if(c)await c.cleanup();}
  finally{
   if(prior===undefined)delete process.env.CUT_STUDIO_AAF_PYTHON;else process.env.CUT_STUDIO_AAF_PYTHON=prior;
   fs.rmSync(tools,{recursive:true,force:true});
  }
 }
})().then(()=>process.exit(0)).catch(e=>{console.error(e);process.exit(1);});
