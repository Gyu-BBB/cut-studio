'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const crypto=require('node:crypto');
const {launch}=require('./test_audio_meter_browser.cjs'),{execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 p.removeAllListeners('dialog');p.on('dialog',d=>d.accept());
 try{
  async function post(route,body,filename){
   const r=await fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},
    body:filename?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const assets=[];
  for(const hue of ['red','blue']){
   const filename='private-'+hue+'.mp4',f=path.join(c.store,filename);
   execFileSync(ff,['-v','error','-nostdin','-f','lavfi','-i','color='+hue+':s=320x180:r=25',
    '-frames:v','25','-threads','1','-pix_fmt','yuv420p','-c:v','libx264',f],{timeout:10000});
   const a=(await post('assets',fs.readFileSync(f),filename)).asset;
   assert.deepEqual(a.reverseSource,{fps:25,frames:25});assets.push(a);
  }
  const id='qa-mcp-fcpxml-native';
  await post('save',{version:1,id,name:'private-own-project',width:1280,height:720,fps:25,assets,
   tracks:[{id:'v',type:'visual',name:'private lane'}],clips:[
    {id:'first',kind:'video',assetId:assets[0].id,trackId:'v',start:0,duration:12/25,sourceIn:2/25},
    {id:'second',kind:'video',assetId:assets[1].id,trackId:'v',start:14/25,duration:8/25,sourceIn:3/25}]});
  for(const dir of ['projects','media'])fs.chmodSync(path.join(c.store,dir),0o700);
  fs.mkdirSync(path.join(c.store,'mcp-package-output'),{mode:0o700});
  const file=path.join(c.store,'projects',id+'.cutstudio.json'),before=fs.readFileSync(file);
  const session=await p.createCDPSession(),dl=path.join(c.store,'download');fs.mkdirSync(dl);
  await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:dl});
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(x=>localStorage.setItem('cutStudioLast',x),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-kind=video]').length===2);
  await p.click('#exchange-menu summary');await p.click('[data-action=export-fcpxml]');
  let f;
  for(let i=0;i<75&&!f;i++){f=fs.readdirSync(dl).find(x=>x.endsWith('.fcpxml'));if(!f)await new Promise(r=>setTimeout(r,80));}
  assert.ok(f);
  const native=fs.readFileSync(path.join(dl,f),'utf8');
  const wire=execFileSync(py,['-B','qa/test_mcp_approved_fcpxml.py','--browser-bridge',c.store,id],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:15000});
  const receipt=JSON.parse(wire),output=fs.readFileSync(path.join(c.store,'mcp-package-output',receipt.artifactId+'.fcpxml'),'utf8');
  // Compare every native structural attribute except display labels and deliberately absent real paths.
  const clean=s=>s.replace(/ (name|src)="[^"]*"/g,'');
  assert.equal(clean(output),clean(native));
  assert.match(output,/<fcpxml version="1\.14">/);
  assert.match(output,/<asset-clip .*offset="0s" start="2\/25s" duration="12\/25s"/);
  assert.match(output,/<gap .*offset="12\/25s" start="0s" duration="2\/25s"/);
  assert.match(output,/<asset-clip .*offset="14\/25s" start="3\/25s" duration="8\/25s"/);
  assert.match(output,/src="file:\/\/\/__cut_studio_offline_relink__\/SOURCE_001\.mp4"/);
  assert.match(native,/private/);assert.doesNotMatch(output,/private/);
  assert.ok(receipt.requiresManualRelink&&!receipt.physicalSourcesProbed);
  assert.ok(!wire.includes(c.store));
  assert.equal(crypto.createHash('sha256').update(output).digest('hex'),receipt.sha256);
  assert.deepEqual(fs.readFileSync(file),before);assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome native 25fps FCPXML 1.14: timing-only SDK output matches all structural fields for two cuts and the gap, with anonymous offline media refs.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
