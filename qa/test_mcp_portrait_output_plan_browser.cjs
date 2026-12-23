'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{createHash}=require('node:crypto');
const {launch}=require('./test_audio_meter_browser.cjs');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const requests=[];p.on('request',r=>requests.push(new URL(r.url()).pathname));
  for(const [width,height] of [[720,1280],[1280,720]]){
   const id='portrait-plan-'+width;
   assert.equal((await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
    body:JSON.stringify({id,name:id,version:1,width,height,fps:30,assets:[],
       tracks:[{id:'v',type:'visual',name:'Title'}],clips:[{id:'c',kind:'text',trackId:'v',text:'Synthetic profile',start:0,duration:.5}]})})).status,200);
   const sdk=JSON.parse(execFileSync(py,['-B','qa/test_mcp_portrait_output_plan.py','--browser-bridge',c.store,id],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8',timeout:30000}));
   await p.goto(c.info,{waitUntil:'networkidle0'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(id=>document.querySelector('#project-name').value===id,{},id);
   const inventory=()=>Object.fromEntries(['projects','media','exports'].map(dir=>[dir,fs.readdirSync(path.join(c.store,dir)).sort().map(n=>[n,createHash('sha256').update(fs.readFileSync(path.join(c.store,dir,n))).digest('hex')])]));
   const before=inventory();
   await p.click('#export-format-open');await p.waitForSelector('#export-format-dialog[open]');
   await p.select('#export-output-size','2160x3840');
   for(const [format,fps] of [['mp4',30],['hevc',60],['prores4444Alpha',60]]){
    await p.click('input[name=format][value="'+format+'"]');
    await p.select('#export-output-fps',String(fps));
    await p.waitForFunction((format,fps)=>{const value=document.querySelector('#portrait-output-plan').dataset.plan;return value&&JSON.parse(value).format===format&&JSON.parse(value).outputFps===fps;},{},format,fps);
    const actual=JSON.parse(await p.$eval('#portrait-output-plan',e=>e.dataset.plan));
    assert.deepEqual(actual,sdk[format+'-'+fps]);
    assert.equal(actual.outputFrames,fps/2);
    assert.match(await p.$eval('#portrait-output-plan',e=>e.textContent),/실제 출력 미검증/);
    assert.equal(actual.scaledHeight,width===720?3840:1212);
    assert.equal(actual.rendered,false);
   }
   await p.select('#export-output-size','1280x720');
   assert.equal(await p.$eval('#portrait-output-plan',e=>e.hidden),true);
   await p.click('#export-format-close');await p.waitForSelector('#export-format-dialog[open]',{hidden:true});
   assert.deepEqual(inventory(),before);
  }
  assert.ok(requests.includes('/api/export/portrait-profile-plan'));
  assert.ok(!requests.some(s=>s==='/api/render'||s==='/api/render-range'));
  assert.deepEqual(c.errors,[]);
  console.log('Mac native portrait 4K 30/60 MP4, HEVC, alpha MOV dialog plans match official SDK on portrait and landscape projects; no rendering or files changed.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
