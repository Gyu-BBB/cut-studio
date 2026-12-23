'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const py=process.env.CUT_STUDIO_MCP_PYTHON;assert.ok(py);
 const c=await launch(),p=c.page;
 try{
  fs.chmodSync(path.join(c.store,'projects'),0o700);
  const post=async(route,body,name)=>{const r=await fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
   'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();};
  const assets=[];
  for(const [color,hz] of [['red',431],['blue',719]]){
   const file=path.join(c.store,color+'.mp4');
   execFileSync(ff,['-v','error','-nostdin','-f','lavfi','-i','color='+color+':s=320x180:r=30:d=1',
    '-f','lavfi','-i','sine=frequency='+hz+':sample_rate=48000:duration=1','-c:v','libx264',
    '-threads','1','-pix_fmt','yuv420p','-c:a','aac',file],{timeout:8000});
   assets.push((await post('assets',fs.readFileSync(file),color+'.mp4')).asset);
  }
  const id='migration-requirements';
  await post('save',{version:1,id,name:'PRIVATE_SYNTHETIC_MIGRATION',width:1280,height:720,fps:30,
    assets,tracks:[{id:'v',type:'visual'}],
    clips:[{id:'c1',kind:'video',trackId:'v',assetId:assets[0].id,start:0,duration:.3,sourceIn:.1,brightness:.2},
           {id:'c2',kind:'video',trackId:'v',assetId:assets[1].id,start:.4,duration:.3,sourceIn:.2}],
    markers:[{id:'m1',name:'PRIVATE_MARKER',time:.2}]});
  const original=path.join(c.store,'projects',id+'.cutstudio.json'),originalBytes=fs.readFileSync(original);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='PRIVATE_SYNTHETIC_MIGRATION');
  await p.click('#exchange-menu summary');await p.click('#exchange-preflight-open');await p.waitForSelector('#exchange-preflight-dialog[open]');
  await p.select('#exchange-preflight-format','edl');
  const [resp]=await Promise.all([p.waitForResponse(r=>new URL(r.url()).pathname==='/api/exchange/preflight'&&r.request().method()==='POST'),
    p.click('#exchange-preflight-run')]);assert.equal(resp.status(),200);
  const native=await resp.json();assert.equal(native.status,'review');
  assert.deepEqual(native.warnings,[{code:'video-effects',count:1},{code:'source-audio',count:2},{code:'markers',count:1}]);
  await p.click('#exchange-preflight-close');
  await p.waitForSelector('#exchange-preflight-dialog[open]',{hidden:true});
  // Actual native export with the same warnings, followed by actual UI import.
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='PRIVATE_SYNTHETIC_MIGRATION');
  const dl=path.join(c.store,'test-dl');fs.mkdirSync(dl);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dl});
  await p.click('#exchange-menu summary');await p.click('[data-action=export-edl]');
  let exported;
  for(let i=0;i<100&&!exported;i++){exported=fs.readdirSync(dl).find(x=>x.endsWith('.edl'));if(!exported)await new Promise(r=>setTimeout(r,80));}
  assert.ok(exported);
  await p.click('#exchange-menu summary');await p.click('[data-action=import-edl]');
  await (await p.$('#exchange-menu input[accept=".edl,text/plain"]')).uploadFile(path.join(dl,exported));
  await p.waitForSelector('#edl-import-dialog[open]');await p.click('#edl-import-dialog button[type=submit]');
  await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')!==id&&document.querySelectorAll('.tl-clip[data-kind=video]').length===2,{},id);
  const reopenedID=await p.evaluate(()=>localStorage.getItem('cutStudioLast')),reopened=path.join(c.store,'projects',reopenedID+'.cutstudio.json');
  const reopenedBytes=fs.readFileSync(reopened);
  await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=video]').length===2);
  const checklist=path.join(c.store,'checklist.json');
  fs.writeFileSync(checklist,JSON.stringify({version:1,format:'edl',expectedCuts:2,expectedSources:2,expectedEffectCuts:1,
   requiredLossesAbsent:['video-effects','source-audio','markers']}));
  const report=JSON.parse(execFileSync(py,['-B',path.join(__dirname,'test_mcp_migration_acceptance.py'),c.store,checklist,original,reopened],
   {cwd:path.join(__dirname,'..'),env:{...process.env,PYTHONPATH:path.join(__dirname,'..')+':'+__dirname},timeout:15000,encoding:'utf8'}));
  assert.deepEqual(report.unsupportedLosses,native.warnings);assert.equal(report.nativePreflightStatus,native.status);
  assert.deepEqual(report.counts,{originalCuts:2,reopenedCuts:2,originalSources:2,reopenedSources:2,originalEffectCuts:1,reopenedEffectCuts:0});
  assert.ok(report.cutTimingAndSourceBindingMatch&&report.registeredSourceMetadataMatch);
  assert.equal(report.decision,'requirements_missing');assert.equal(report.userAcceptanceRecorded,false);
  assert.deepEqual(report.missingRequirements,['effect_cut_count','required_loss_absence']);
  assert.deepEqual(fs.readFileSync(original),originalBytes);assert.deepEqual(fs.readFileSync(reopened),reopenedBytes);
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({nativePreflightMatches:true,sourceCount:2,cutCount:2,droppedEffectCount:1,warningCount:3,userAcceptanceRecorded:false,externalHostVerified:false}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
