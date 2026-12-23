'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const py=process.env.CUT_STUDIO_MCP_PYTHON,ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');assert.ok(py);
 process.env.PYTHON=py;
 const c=await launch(),p=c.page;
 try{
  const id='owned-package-policy-fixture',name='Synthetic package policy';
  const img=path.join(c.store,'owned-rgb.png');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=c=red:s=96x96','-frames:v','1','-threads','1',img],{timeout:8000});
  async function post(route,data,filename){
   const r=await fetch(c.info+'api/'+route,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':filename?'application/octet-stream':'application/json',...(filename?{'X-Filename':filename}:{})},
    body:filename?data:JSON.stringify(data)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const asset=(await post('assets',fs.readFileSync(img),'owned-rgb.png')).asset;
  await post('save',{version:1,id,name,width:720,height:720,fps:24,tracks:[{id:'v',type:'visual'}],assets:[asset],
    clips:[{id:'test',kind:'image',assetId:asset.id,trackId:'v',start:0,duration:.5,sourceIn:0}]});
  const project=path.join(c.store,'projects',id+'.cutstudio.json'),prior=fs.readFileSync(project);
  const media=path.join(c.store,'media'),mediaNames=fs.readdirSync(media).sort(),mediaBytes=mediaNames.map(x=>fs.readFileSync(path.join(media,x)));
  const base=JSON.parse(fs.readFileSync(path.resolve(__dirname,'../examples/soft-mono.cutfx.json'),'utf8'));
  const missing=JSON.parse(JSON.stringify(base));missing.filters[0].type='MissingSyntheticFilter';
  const fixtures=[{...base,permissions:{network:['private.invalid']}},{...base,script:'never-run-this-synthetic-script'},
    {...base,path:'/synthetic/private-asset'},missing,{...base,version:2},base];
  const files=fixtures.map((sample,i)=>{
   const f=path.join(c.store,'viewer-'+i+'.cutfx.json');fs.writeFileSync(f,JSON.stringify(sample));return f;
  });
  const mcp=JSON.parse(execFileSync(py,['-B','qa/test_mcp_effect_package_policy.py','--browser-bridge',c.store],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:35000}));
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name&&document.querySelector('.tl-clip'),{},name);
  await p.$eval('.tl-clip',n=>n.focus());await p.keyboard.press('Enter');
  await p.waitForSelector('#effect-packages');
  await p.click('#effect-packages summary');
  let dialogs=0;p.removeAllListeners('dialog');p.on('dialog',d=>{dialogs++;void d.dismiss();});
  const actions=[];p.on('request',r=>{if(new URL(r.url()).pathname==='/api/effect-packages')actions.push(JSON.parse(r.postData()).action);});
  for(const [i,file] of files.entries()){
   const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/effect-packages'&&JSON.parse(r.request().postData()).action==='preflight');
   await (await p.$('#fxpkg-file')).uploadFile(file);
   const {report}=await (await response).json();assert.deepEqual(report,mcp[i]);
   await p.waitForFunction(reason=>document.querySelector('#fxpkg-preflight')?.dataset.reason===reason,{},report.reason);
   const label=await p.$eval('#fxpkg-preflight',e=>e.textContent);
   for(const forbidden of ['private.invalid','never-run-this','private-asset','MissingSyntheticFilter'])assert.ok(!label.includes(forbidden));
   // Wait for the native picker to finish and, on the corrected file, dismiss
   // its distinct explicit install confirmation rather than allowing a write.
   await p.waitForFunction(()=>!document.querySelector('#fxpkg-select').disabled);
   assert.equal(dialogs,report.accepted?1:0);
  }
  assert.equal(actions.filter(x=>x==='preflight').length,6);
  assert.ok(!actions.includes('install')&&!actions.includes('apply'));
  assert.equal(actions.filter(x=>x==='check').length,1);
  assert.ok(!fs.existsSync(path.join(c.store,'effect-packages-v1.json')));
  assert.deepEqual(fs.readFileSync(project),prior);assert.deepEqual(fs.readdirSync(media).sort(),mediaNames);
  assert.deepEqual(mediaNames.map(x=>fs.readFileSync(path.join(media,x))),mediaBytes);
  assert.deepEqual(c.errors,[]);
  console.log('PLG-05: native Mac picker refused five declarations/invalid recipes, corrected built-in recipe asks confirmation only; six official SDK reports match, no project/media/registry writes or execution.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
