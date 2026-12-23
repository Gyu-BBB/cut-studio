'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{createHash}=require('node:crypto');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const source=path.join(c.store,'synthetic.wav');
  execFileSync(ff,['-v','error','-nostdin','-f','lavfi','-i','aevalsrc=0.1*sin(2*PI*1000*t)|0.05*sin(2*PI*1000*t):s=48000:d=0.5',
   '-c:a','pcm_s16le','-threads','1',source],{timeout:10000});
  const response=await fetch(c.info+'api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','X-Filename':'synthetic.wav','Content-Type':'application/octet-stream'},body:fs.readFileSync(source)});
  assert.equal(response.status,201);const {asset}=await response.json();
  assert.deepEqual(asset.appleEqPcmSource,{frames:24000,bits:16});
  const id='native-fixed-apple-au';
  assert.equal((await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
   body:JSON.stringify({id,name:id,version:1,width:1280,height:720,fps:30,assets:[asset],
    tracks:[{id:'a',type:'audio',name:'Audio'}],clips:[{id:'c',kind:'audio',trackId:'a',assetId:asset.id,start:0,sourceIn:0,duration:.5}]})})).status,200);
  const sdk=JSON.parse(execFileSync(py,['-B','qa/test_mcp_apple_au_capability.py','--browser-bridge',c.store,id],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:30000}));
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
  const inventory=()=>Object.fromEntries(['projects','media','exports'].map(dir=>[dir,fs.readdirSync(path.join(c.store,dir)).sort().map(n=>[n,createHash('sha256').update(fs.readFileSync(path.join(c.store,dir,n))).digest('hex')])]));
  const before=inventory();
  for(const effect of ['eq','highpass','dynamics']){
   const prefix='apple-'+effect,check=sdk[effect];
   assert.equal(check.eligibleSourceCount,1);assert.equal(check.workerExecuted,false);
   await p.$eval('#'+prefix+'-open',e=>e.click());
   await p.waitForSelector('#'+prefix+'-dialog[open]');
   await p.waitForFunction(prefix=>Boolean(document.querySelector('#'+prefix+'-capability').textContent),{},prefix);
   const shown=await p.$eval('#'+prefix+'-capability',e=>Object.assign({},e.dataset));
   assert.deepEqual(shown,{registration:check.registration,isolation:check.isolationPolicy,available:String(check.available),sourceCount:String(check.eligibleSourceCount)});
   const direct=await (await fetch(c.info+'api/assets/'+prefix)).json();
   for(const k of Object.keys(direct))assert.deepEqual(direct[k],check[k]);
   assert.equal(await p.$eval('#'+prefix+'-source',e=>e.options.length-1),check.eligibleSourceCount);
   assert.match(await p.$eval('#'+prefix+'-capability',e=>e.textContent),/실행 미검증/);
   // No worker in this disposable checkout; even explicit source selection/checkbox is insufficient.
   assert.equal(check.available,false);assert.equal(check.registration,'missing');
   await p.select('#'+prefix+'-source',asset.id);await p.click('#'+prefix+'-approved');
   assert.equal(await p.$eval('#'+prefix+'-create',e=>e.disabled),true);
   await p.click('#'+prefix+'-close');
   await p.waitForSelector('#'+prefix+'-dialog[open]',{hidden:true});
   assert.deepEqual(inventory(),before);
  }
  assert.deepEqual(c.errors,[]);
  console.log('Mac native fixed Apple EQ, HiPass and Dynamics dialogs match exact SDK policy/eligibility; unavailable workers prevent edits, all original bytes intact.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
