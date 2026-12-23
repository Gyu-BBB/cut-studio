'use strict';
const assert=require('node:assert/strict'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),p=c.page;
 const py=process.env.CUT_STUDIO_MCP_PYTHON;
 const base={language:'ko',query:'분할',profile:'defaults',action:'split',proposed_key:'x',has_modifiers:false};
 const sdk=reqs=>JSON.parse(execFileSync(py,['-B',path.join(__dirname,'test_mcp_shortcut_profile.py'),'--browser',c.store],
   {input:JSON.stringify(reqs),encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'}}));
 const open=async()=>{await p.click('#shortcut-open');await p.waitForSelector('#shortcut-dialog[open]');};
 const close=async()=>{await p.click('#shortcut-close');await p.waitForSelector('#shortcut-dialog[open]',{hidden:true});};
 const rows=()=>p.$$eval('#shortcut-list li',nodes=>nodes.map(n=>({action:n.children[1].dataset.action,
   label:n.children[0].textContent,display:n.children[1].textContent,editable:n.children[2].tagName==='BUTTON'})));
 const stored=()=>p.evaluate(()=>JSON.parse(localStorage.getItem('cutStudioShortcuts-v1')));
 const status=()=>p.$eval('#shortcut-status',n=>n.textContent);
 try{
   await p.goto(c.info,{waitUntil:'networkidle0'});
   const [all,valid,conflict,blocked]=sdk([{...base,query:''},base,{...base,proposed_key:'j'},{...base,proposed_key:'Backspace'}]);
   assert.equal(await stored(),null);
   await open();assert.deepEqual(await rows(),all.rows);
   await p.type('#shortcut-search','분할');assert.deepEqual(await rows(),valid.rows);
   await p.click('[data-shortcut-action=split]');
   await p.keyboard.press('j');assert.equal(conflict.reason,'conflict');assert.match(await status(),/이미 사용 중/);assert.equal(await stored(),null);
   await p.keyboard.press('Backspace');assert.equal(blocked.reason,'invalid');assert.match(await status(),/수정키 없이/);assert.equal(await stored(),null);
   await p.keyboard.press('x');assert.equal(valid.reason,'accepted');assert.match(await status(),/저장/);
   assert.deepEqual(await stored(),valid.projectedProfile);
   await close();await p.reload({waitUntil:'networkidle0'});await p.select('#ui-language','en');await open();
   const profile=await stored();
   const [next]=sdk([{...base,language:'en',query:'split',profile,action:'forward',proposed_key:'x'}]);
   await p.type('#shortcut-search','split');assert.deepEqual(await rows(),next.rows);assert.equal(next.reason,'conflict');assert.equal(next.conflict,'split');
   assert.deepEqual(await stored(),profile);await close();assert.deepEqual(c.errors,[]);
   console.log('PASS native shortcut catalog rows, exact SDK proposal, conflict and reserved-key rejection, explicit profile and isolated Chrome persistence');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
