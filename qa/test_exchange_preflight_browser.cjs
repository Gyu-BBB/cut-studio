'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const source=path.join(c.store,'synthetic-cfr.mp4');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=red:s=320x180:r=30:d=1.2','-c:v','libx264','-threads','1','-pix_fmt','yuv420p',source]);
  const post=(route,body,name)=>fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
  const r=await post('api/assets',fs.readFileSync(source),'synthetic-cfr.mp4');assert.equal(r.status,201,await r.clone().text());
  const {asset}=await r.json(),cut={id:'v1',assetId:asset.id,kind:'video',trackId:'v',start:0,duration:.5};
  const audible=path.join(c.store,'synthetic-audio-cfr.mp4');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=blue:s=320x180:r=30:d=1.2',
    '-f','lavfi','-i','sine=frequency=670:sample_rate=48000:duration=1.2','-c:v','libx264','-c:a','aac',
    '-threads','1','-pix_fmt','yuv420p','-shortest',audible]);
  const audibleReply=await post('api/assets',fs.readFileSync(audible),'synthetic-audio-cfr.mp4');
  assert.equal(audibleReply.status,201);
  const {asset:av}=await audibleReply.json();assert.equal(av.hasAudio,true);
  const clean={version:1,id:'preflight-clean',name:'preflight-clean',width:1280,height:720,fps:30,tracks:[{id:'v',type:'visual',name:'Video A'}],assets:[asset],clips:[cut]};
  const warn={...clean,id:'preflight-review',name:'preflight-review',markers:[{id:'proof-marker',name:'Marker for test',time:.2}],exportRange:{in:0,out:.4},
    clips:[{...cut,brightness:.2},{id:'title',kind:'text',trackId:'v',start:.5,duration:.5,text:'Label for test'}]};
  const blocked={...clean,id:'preflight-blocked',name:'preflight-blocked',tracks:[...clean.tracks,{id:'v-alt',type:'visual',name:'Video B'}],
    clips:[cut,{...cut,id:'v2',trackId:'v-alt',start:.5}]};
  const muted={...clean,id:'preflight-edl-audio',name:'preflight-edl-audio',assets:[av],
    clips:[{...cut,assetId:av.id,volume:0,sourceIn:.1}]};
  const mixed={...muted,id:'preflight-edl-mix',name:'preflight-edl-mix',
    tracks:[{...clean.tracks[0],audioGainDb:-6}],clips:[{...muted.clips[0],volume:1}]};
  for(const doc of [clean,warn,blocked,muted,mixed]){
   const r=await post('api/save',doc);assert.equal(r.status,200,await r.text());
  }
  const projects=path.join(c.store,'projects'),exports=path.join(c.store,'exports');
  const snapshot=()=>Object.fromEntries(fs.readdirSync(projects).filter(f=>f.endsWith('.json')).map(f=>[f,fs.readFileSync(path.join(projects,f),'utf8')]));
  const original=snapshot(),existing=fs.readdirSync(exports);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function load(doc){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),doc.id);
   await p.reload({waitUntil:'networkidle0'});await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},doc.name);
   await p.click('#exchange-menu summary');await p.click('#exchange-preflight-open');
   await p.waitForSelector('#exchange-preflight-dialog[open]');
  }
  async function check(form){
   await p.select('#exchange-preflight-format',form);
   const [response]=await Promise.all([p.waitForResponse(r=>new URL(r.url()).pathname==='/api/exchange/preflight'&&r.request().method()==='POST'),p.click('#exchange-preflight-run')]);
   assert.equal(response.status(),200,await response.text());
   const result=await response.json();
   await p.waitForFunction(()=>!document.querySelector('#exchange-preflight-run').disabled&&document.querySelector('#exchange-preflight-status').textContent!=='');
   assert.equal(result.format,form);assert.equal(Object.hasOwn(result,'xml'),false);assert.equal(Object.hasOwn(result,'edl'),false);
   assert.doesNotMatch(JSON.stringify(result),/file:|synthetic-cfr\.mp4|\/var\/folders|Marker for test|Label for test/);
   return result;
  }
  await load(clean);
  assert.deepEqual(await check('fcpxml'),{status:'ready',format:'fcpxml',cuts:1,warnings:[]});
  await p.click('#exchange-preflight-close');await p.waitForSelector('#exchange-preflight-dialog[open]',{hidden:true});
  await load(warn);
  const fcp=await check('fcpxml');assert.equal(fcp.status,'review');
  assert.deepEqual(fcp.warnings.map(x=>x.code),['other-clips','video-effects','markers','export-range']);
  assert.match(await p.$eval('#exchange-preflight-warnings',n=>n.textContent),/마커/);
  const xml=await check('xml');assert.equal(xml.status,'review');
  assert.deepEqual(xml.warnings.filter(w=>w.code!=='title-layout').map(w=>w.code),['video-filter','export-range']);
  const actualXml=await post('api/exchange/export',warn);assert.equal(actualXml.status,200);
  const exported=await actualXml.json();
  assert.match(exported.xml,/file:\/\/\//);
  assert.equal(exported.omittedItems.markers,undefined);assert.match(exported.xml,/<marker>\s*<name>Marker for test<\/name>\s*<in>6<\/in>\s*<out>-1<\/out>/);assert.equal(exported.omittedItems['export-range'],1);
  const edl=await check('edl');assert.equal(edl.status,'review');
  assert.ok(edl.warnings.some(w=>w.code==='other-clips'));
  await p.click('#exchange-preflight-close');
  await load(blocked);
  const failure=await check('fcpxml');assert.equal(failure.status,'blocked');assert.match(failure.issue,/활성 영상 트랙 하나/);
  assert.match(await p.$eval('#exchange-preflight-status',n=>n.textContent),/내보낼 수 없어요/);
  await p.click('#exchange-preflight-close');
  await load(clean);
  assert.deepEqual(await check('edl'),{status:'ready',format:'edl',cuts:1,warnings:[]});
  await p.click('#exchange-preflight-close');
  await load(mixed);
  assert.deepEqual((await check('edl')).warnings,[{code:'source-audio',count:1},{code:'audio-edits',count:1}]);
  await p.click('#exchange-preflight-close');
  await load(muted);
  assert.deepEqual(await check('edl'),{status:'review',format:'edl',cuts:1,warnings:[{code:'audio-edits',count:1}]});
  assert.match(await p.$eval('#exchange-preflight-warnings',n=>n.textContent),/오디오 믹스·효과가 빠지는 컷: 1/);
  await p.click('#exchange-preflight-close');
  const downloads=path.join(c.store,'test-downloads');fs.mkdirSync(downloads);
  const cdp=await p.createCDPSession();await cdp.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  const dialogs=[];let accept=false;
  p.removeAllListeners('dialog');p.on('dialog',d=>{dialogs.push(d.message());return accept?d.accept():d.dismiss();});
  async function requestEdl(){
   await p.click('#exchange-menu summary');
   const target=await p.waitForSelector('::-p-text(영상 컷 EDL 내보내기)');
   await target.click();
   for(let i=0;i<100&&dialogs.length<(accept?2:1);i++)await new Promise(r=>setTimeout(r,25));
  }
  await requestEdl();assert.equal(dialogs.length,1);
  assert.match(dialogs[0],/오디오 믹스·효과가 빠지는 컷: 1/);
  assert.deepEqual(fs.readdirSync(downloads),[]);
  accept=true;await requestEdl();assert.equal(dialogs.length,2);
  let filename;
  for(let i=0;i<100&&!filename;i++){
   filename=fs.readdirSync(downloads).find(f=>f.endsWith('.edl'));
   if(!filename)await new Promise(r=>setTimeout(r,25));
  }
  assert.ok(filename);
  const bytes=fs.readFileSync(path.join(downloads,filename),'utf8');
  assert.match(bytes,/001 +R0000001 V +C +00:00:00:03 00:00:00:18 00:00:00:00 00:00:00:15/);
  assert.doesNotMatch(bytes,/^(?:[0-9]+ +[A-Z0-9]+ +A|.*file:\/\/)/im);
  await p.select('#ui-language','en');await p.click('#exchange-menu summary');await p.click('#exchange-preflight-open');
  assert.equal(await p.$eval('#exchange-preflight-heading',n=>n.textContent),'Project exchange preflight');
  const invalid=await post('api/exchange/preflight',{format:'prproj',project:clean});assert.equal(invalid.status,400);
  assert.deepEqual(snapshot(),original);assert.deepEqual(fs.readdirSync(exports),existing);
  assert.deepEqual(c.errors,[]);
  console.log('PASS real Mac Chrome exchange preflight: FCPXML clean, exact per-format warnings, blocked 2-track project, XML marker/range and precise before-download EDL audio loss, no preview output/mutation');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
