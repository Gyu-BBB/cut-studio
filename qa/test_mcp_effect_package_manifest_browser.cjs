'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3',ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const id='owned-effect-package-mcp',name='Synthetic package metadata QA';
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
  const packagePath=path.resolve(__dirname,'../examples/soft-mono.cutfx.json');
  const manifest=JSON.parse(fs.readFileSync(packagePath,'utf8'));
  function inspect(enabled){
   const wire=execFileSync(py,['-B','qa/test_mcp_effect_package_manifest.py','--browser-bridge',c.store,manifest.id],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:15000});
   assert.ok(!wire.includes(manifest.id)&&!wire.includes(manifest.name)&&!wire.includes(c.store));
   const report=JSON.parse(wire);
   assert.equal(report.enabled,enabled);assert.equal(report.executed,false);return report;
  }
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const reopen=async()=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(n=>document.querySelector('#project-name').value===n&&document.querySelector('.tl-clip'),{},name);
  };
  await reopen();await p.click('.tl-clip');await p.click('#effect-packages summary');
  p.removeAllListeners('dialog');p.on('dialog',d=>d.accept());
  await (await p.$('#fxpkg-file')).uploadFile(packagePath);
  const notice=s=>p.waitForFunction(s=>document.querySelector('#project-status').textContent.includes(s),{timeout:10000},s);
  await notice('패키지를 설치했어요');
  assert.deepEqual(inspect(false).filters,['photoGray','gaussianBlur']);
  await p.click('#fxpkg-enable');await p.waitForFunction(()=>!document.querySelector('#fxpkg-apply').disabled);
  const report=inspect(true),control=report.integerControls[0];
  assert.deepEqual(await p.$eval('#fxpkg-controls input',e=>[Number(e.min),Number(e.max),Number(e.value)]),
    [control.min,control.max,control.default]);
  await p.click('#fxpkg-apply');await notice('내장 효과를 추가했어요');
  const save=p.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/api/save')&&r.ok());
  await p.click('#project-save');await save;await reopen();
  const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects',id+'.cutstudio.json'))).clips[0];
  assert.deepEqual(saved.effects.map(x=>x.type),report.filters);
  assert.deepEqual(saved.effects[1],{type:'gaussianBlur',enabled:true,x:control.default,y:control.default});
  const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  await p.click('#export-frame-png');
  let file;for(let i=0;i<90&&!file;i++){file=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));if(!file)await new Promise(r=>setTimeout(r,100));}
  assert.ok(file);
  const px=[...execFileSync(ff,['-v','error','-i',path.join(downloads,file),'-vf','format=rgb24,crop=1:1:360:360',
   '-frames:v','1','-threads','1','-f','rawvideo','-'],{timeout:8000})];
  assert.equal(px.length,3);assert.ok(Math.max(...px)-Math.min(...px)<=2&&px[0]>15&&px[0]<180,JSON.stringify(px));
  assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome native approved package installed disabled, then enabled: exact inspector bindings match MCP, applied native effect saves and reopens with grayscale PNG.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
