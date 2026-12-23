const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
(async()=>{
 const c=await launch(),p=c.page,observed=[],seen=[];
 let respond='dismiss';
 p.removeAllListeners('dialog');
 p.on('dialog',async d=>{seen.push({type:d.type(),message:d.message()});await d[respond]().catch(()=>{});});
 const dirty=()=>p.evaluate(()=>document.title.startsWith('●'));
 const count=()=>p.$$eval('.tl-clip',e=>e.length);
 async function record(event,warning=false,mayProceed=null){observed.push({event,dirty:await dirty(),warning,mayProceed});}
 async function save(){
   await p.click('#project-save');await p.waitForFunction(()=>!document.title.startsWith('●')&&!document.querySelector('#project-save').disabled);
   await record('save_current_success');
 }
 try{
   await p.goto(c.info,{waitUntil:'networkidle0'});
   assert.equal(await dirty(),false);
   await p.click('#project-new');await p.waitForSelector('#new-overlay[open]');
   assert.equal(seen.length,0);await record('change_confirmed',false,true);
   await p.click('#new-project-form button[type=submit]');
   await p.waitForFunction(()=>document.title.startsWith('●'));
   await record('new_project_created');await save();
   assert.equal(await count(),0);
   await p.click('#add-text');assert.equal(await count(),1);await record('edit');
   await p.click('#undo');assert.equal(await count(),0);await record('undo_applied');
   assert.equal(await dirty(),true,'undo to matching saved clip count remains dirty');
   await p.click('#project-new');assert.equal(seen.length,1);assert.match(seen[0].message,/저장하지 않은 변경/);
   assert.equal(await p.$('#new-overlay[open]'),null);await record('change_cancelled',true,false);
   await p.click('#redo');assert.equal(await count(),1);await record('redo_applied');
   await p.click('#undo');assert.equal(await count(),0);await record('undo_applied');
   await p.reload({waitUntil:'domcontentloaded',timeout:2200}).catch(e=>{if(!/timeout|ERR_ABORTED/i.test(e.message))throw e});
   assert.equal(seen.length,2);assert.equal(seen[1].type,'beforeunload');
   assert.equal(await count(),0);await record('reload_requested',true,null);
   await save();
   await p.reload({waitUntil:'networkidle0',timeout:6000});assert.equal(seen.length,2);
   await record('reload_requested',false,true);await record('open_success');
   await p.click('#add-text');assert.equal(await count(),1);await record('edit');
   respond='accept';
   await p.click('#project-new');assert.equal(seen.length,3);await p.waitForSelector('#new-overlay[open]');
   // Confirmation only allows a later replacement; the old project remains dirty.
   await record('change_confirmed',true,true);
   await p.click('#close-project-new');assert.equal(await count(),1);assert.equal(await dirty(),true);
   const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON||'/opt/homebrew/bin/python3';
   const r=JSON.parse(execFileSync(python,['-B','-m','qa.test_mcp_dirty_guard','--browser',c.store],{
      input:JSON.stringify(observed.map(x=>x.event)),encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:45000}));
   assert.deepEqual(r.steps,observed);assert.equal(r.readsLiveState,false);assert.equal(r.changesProjects,false);
   assert.equal(await dirty(),true);assert.equal(await count(),1);
   await save();
   assert.deepEqual(c.errors,[]);
   console.log('PRJ02 native dirty latch vs SDK:',r.steps.length,'events, undo-to-baseline warning, cancel, dirty/clean reload and confirmed change retains state until replacement.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
