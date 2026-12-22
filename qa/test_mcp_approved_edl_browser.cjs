'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const crypto=require('node:crypto');
const {launch}=require('./test_audio_meter_browser.cjs'),{execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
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
  const id='qa-mcp-edl-native';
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
  await p.click('#exchange-menu summary');await p.click('[data-action=export-edl]');
  let f;
  for(let i=0;i<75&&!f;i++){f=fs.readdirSync(dl).find(x=>x.endsWith('.edl'));if(!f)await new Promise(r=>setTimeout(r,80));}
  assert.ok(f);
  const native=fs.readFileSync(path.join(dl,f),'utf8');
  const wire=execFileSync(py,['-B','qa/test_mcp_approved_edl.py','--browser-bridge',c.store,id],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:15000});
  const receipt=JSON.parse(wire),output=fs.readFileSync(path.join(c.store,'mcp-package-output',receipt.artifactId+'.edl'),'utf8');
  const timing=s=>s.split(/\r?\n/).filter(line=>/^(FCM:|\* CUT STUDIO|\d{3}\s)/.test(line));
  assert.deepEqual(timing(output),timing(native));
  assert.equal(timing(output).filter(line=>/^\d{3}\s/.test(line)).length,2);
  assert.match(output,/001.*00:00:00:02 00:00:00:14 00:00:00:00 00:00:00:12/);
  assert.match(output,/002.*00:00:00:03 00:00:00:11 00:00:00:14 00:00:00:22/);
  assert.ok(native.includes('private'));assert.ok(!output.includes('private'));
  assert.doesNotMatch(wire,/\.edl|private|\.mp4|FROM CLIP NAME/i);
  assert.equal(crypto.createHash('sha256').update(output).digest('hex'),receipt.sha256);
  assert.deepEqual(fs.readFileSync(file),before);assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome native 25fps NDF EDL: native and private SDK result have identical 2 events, gaps, reels and timing; source/project labels redacted.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
