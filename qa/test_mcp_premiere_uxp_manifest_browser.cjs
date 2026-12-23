'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const reply=execFileSync(py,['-B','qa/test_mcp_premiere_uxp_manifest.py','--browser-bridge',c.store],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:15000});
  const mcp=JSON.parse(reply),staged=path.join(c.store,'mcp-media-import','c'.repeat(32)+'.uxp-manifest.json');
  const before=fs.readFileSync(staged);
  const foreign=path.join(c.store,'photoshop-fixture.json');
  const bad=JSON.parse(before);bad.host.app='PS';fs.writeFileSync(foreign,JSON.stringify(bad));
  assert.ok(!reply.includes('Private')&&!reply.includes('never-load')&&!reply.includes('private-fixture'));
  const inventory=()=>Object.fromEntries(['projects','media','exports'].map(dir=>[dir,
   fs.readdirSync(path.join(c.store,dir)).sort().map(f=>[f,fs.statSync(path.join(c.store,dir,f)).size])]));
  const initial=inventory();
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const sent=[];p.on('request',r=>sent.push(new URL(r.url()).pathname));
  await p.click('#exchange-menu summary');await p.waitForSelector('#premiere-uxp-assess',{visible:true});
  await (await p.$('#premiere-uxp-manifest-file')).uploadFile(staged);
  await p.waitForFunction(()=>document.querySelector('#premiere-uxp-status').dataset.result==='unsupported');
  assert.deepEqual(await p.$$eval('#premiere-uxp-report li',els=>Object.fromEntries(els.map(e=>[e.dataset.key,e.dataset.value]))),
   Object.fromEntries(['minimumHostVersion','panelCount','commandCount','localFilesDeclared','networkDeclared','listedDomainCount','alternative'].map(k=>[k,String(mcp[k])])));
  const text=await p.$eval('#premiere-uxp-dialog',e=>e.textContent);
  assert.match(text,/직접 실행은 지원하지/);
  assert.doesNotMatch(text,/Private|never-load|private-fixture/);
  await p.click('#premiere-uxp-close');
  await (await p.$('#premiere-uxp-manifest-file')).uploadFile(foreign);
  await p.waitForFunction(()=>document.querySelector('#premiere-uxp-status').dataset.result==='rejected');
  assert.deepEqual(await p.$$eval('#premiere-uxp-report li',els=>els.map(e=>e.textContent)),[]);
  assert.deepEqual(sent,['/api/exchange/premiere-uxp/assess','/api/exchange/premiere-uxp/assess']);
  assert.deepEqual(inventory(),initial);assert.deepEqual(fs.readFileSync(staged),before);assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome native Premiere-only manifest inspector matches official MCP, redacts all labels/domains, rejects Photoshop and executes nothing.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
