'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const py=process.env.CUT_STUDIO_MCP_PYTHON;assert.ok(py);
 const c=await launch(),p=c.page;
 try{
  const dir=path.join(c.store,'projects');fs.chmodSync(dir,0o700);
  const id='shuttle-plan',name='PRIVATE_SHUTTLE_CLOCK_TITLE';
  const fixture={id,name,version:1,width:1280,height:720,fps:30,assets:[],
   tracks:[{id:'v1',type:'visual',name:'Media'}],
   clips:[{id:'title',trackId:'v1',kind:'text',text:name,start:0,duration:10}]};
  const saved=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(fixture)});
  assert.ok(saved.ok,await saved.clone().text());
  const source=path.join(dir,id+'.cutstudio.json'),before=fs.readFileSync(source);
  // Freeze only the QA page's monotonic clock; requestAnimationFrame still runs
  // the actual app callbacks and native keyboard handler. No app/model mocks.
  await p.evaluateOnNewDocument(()=>{
   let clock=performance.now();
   const raf=window.requestAnimationFrame.bind(window);
   Object.defineProperty(performance,'now',{value:()=>clock});
   window.requestAnimationFrame=callback=>raf(()=>callback(clock));
   window.__qaAdvanceClock=ms=>{clock+=ms;};
  });
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},name);
  const plans=JSON.parse(execFileSync(py,['-B',path.join(__dirname,'test_mcp_shuttle_plan.py'),c.store],
    {cwd:path.join(__dirname,'..'),env:{...process.env,PYTHONPATH:path.join(__dirname,'..')+':'+__dirname},
     timeout:30000,encoding:'utf8'}));
  const state=async()=>p.evaluate(()=>{
   const [m,s,f]=document.querySelector('#playhead-time').textContent.split(':').map(Number);
   const badge=document.querySelector('#playback-rate');
   return {frame:(m*60+s)*30+f,rate:Number(badge.dataset.speed)*(badge.dataset.direction==='reverse'?-1:1)};
  });
  const waitState=(frame,rate)=>p.waitForFunction((expected,rate)=>{
   const [m,s,f]=document.querySelector('#playhead-time').textContent.split(':').map(Number);
   const badge=document.querySelector('#playback-rate');
   return (m*60+s)*30+f===expected&&Number(badge.dataset.speed)*(badge.dataset.direction==='reverse'?-1:1)===rate;
  },{timeout:2200},frame,rate);
  const seek=async f=>{
   const xy=await p.$eval('.tl-ruler .tl-line',(e,f)=>{
    const r=e.getBoundingClientRect();return [r.left+f/30*Number(document.querySelector('#timeline-zoom').value),r.top+r.height/2];
   },f);
   await p.mouse.click(...xy);await waitState(f,0);
  };
  let compared=0;
  for(const plan of plans){
   if(plan.previousRate===0&&(await state()).frame!==plan.inputFrame)await seek(plan.inputFrame);
   assert.deepEqual(await state(),{frame:plan.inputFrame,rate:plan.previousRate});
   await p.evaluate(()=>document.activeElement?.blur?.());
   await p.keyboard.press(plan.key);
   await waitState(plan.startFrame,plan.keyRate);
   await p.evaluate(ms=>window.__qaAdvanceClock(ms),plan.elapsedMillis);
   await waitState(plan.projectedFrame,plan.projectedRate);
   compared++;
  }
  assert.equal(compared,18);
  assert.deepEqual(fs.readFileSync(source),before);
  assert.deepEqual(c.errors,[]);
  console.log('CUT-13 actual Mac Chrome keyboard transport matched 18 official SDK clock steps exactly, including direction, rate cap, K, 0/end stops and reverse from exclusive end; frozen QA monotonic clock, original project unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
