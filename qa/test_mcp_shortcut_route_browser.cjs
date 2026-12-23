const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
(async()=>{
 const c=await launch(),p=c.page,requests=[],observations=[];
 try{
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.click('#project-new');await p.click('#new-project-form button[type=submit]');
   await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===0);
   await p.click('#add-text');await p.waitForSelector('.tl-clip');
   await p.evaluate(()=>{
     window.qaRoutes=[];
     // Capture native state BEFORE the actual global listener, observe prevented state afterward.
     window.addEventListener('keydown',e=>{
       if(['Shift','Meta','Control','Alt','Escape','Enter'].includes(e.key))return;
       const target=e.target,context={
        textEntry:!!(target?.isContentEditable||target?.closest('input,textarea,select,[role="textbox"],[role="combobox"]')),
        dialogOpen:!!document.querySelector('dialog[open]'),
        nativeSpace:!!target?.closest('button,a[href],summary,[role="checkbox"],[role="switch"],[role="menuitem"],[role="slider"],[role="separator"],[role="button"]:not(.tl-clip)'),
        nativeArrows:!!target?.closest('[role="slider"],[role="separator"],[role="menu"],[role="listbox"],[role="tablist"]'),
        selected:!!document.querySelector('.tl-clip.is-selected')
       };
       const event={key:e.key===' '?'Space':e.key,metaKey:e.metaKey,ctrlKey:e.ctrlKey,altKey:e.altKey,shiftKey:e.shiftKey,isComposing:e.isComposing,repeat:e.repeat,defaultPrevented:e.defaultPrevented,keyCode:e.keyCode===229?229:0};
       const row={request:{event,context}};window.qaRoutes.push(row);
       row.event=e;
     },true);
     window.addEventListener("keydown",e=>{const row=window.qaRoutes.at(-1);if(row?.event===e){row.prevented=e.defaultPrevented;delete row.event;}});
   });
   const count=()=>p.$$eval('.tl-clip',e=>e.length);
   async function hit(key,action,mods=[]){
     for(const m of mods)await p.keyboard.down(m);
     await p.keyboard.press(key);
     for(const m of mods.reverse())await p.keyboard.up(m);
     const row=await p.evaluate(()=>window.qaRoutes.at(-1));
     requests.push(row.request);observations.push({action,prevented:row.prevented});
   }
   await p.evaluate(()=>document.activeElement.blur());
   for(let i=0;i<12;i++)await hit('ArrowRight','next');
   assert.match(await p.$eval('#playhead-time',n=>n.textContent),/:12$/);
   await hit('d','split');await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
   await hit('z','undo',['Meta']);await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===1);
   await hit('z','redo',['Meta','Shift']);await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
   await p.focus('#project-name');await hit('d',null);assert.equal(await count(),2);
   await p.evaluate(()=>document.activeElement.blur());
   await hit('Delete',null,['Alt']);assert.equal(await count(),2);
   await p.click('#export-format-open');await p.waitForSelector('#export-format-dialog[open]');
   await hit('d',null);assert.equal(await count(),2);await p.keyboard.press('Escape');
   await p.focus('.tl-clip');await p.keyboard.press('Enter');await hit('Delete','remove');
   await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===1);
   await p.focus('#playback-toggle');await hit('Space',null);
   assert.notEqual(await p.$eval('#playback-rate',x=>x.dataset.direction),'stopped');
   await p.evaluate(()=>document.activeElement.blur());await hit('Space','play');
   assert.equal(await p.$eval('#playback-rate',x=>x.dataset.direction),'stopped');
   const python=process.env.CUT_STUDIO_MCP_TEST_PYTHON||'/opt/homebrew/bin/python3';
   const reports=JSON.parse(execFileSync(python,['-B','-m','qa.test_mcp_shortcut_route','--browser',c.store],{
      input:JSON.stringify(requests),encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:45000}));
   for(let i=0;i<reports.length;i++){
     assert.equal(reports[i].action,observations[i].action,JSON.stringify(requests[i]));
     assert.equal(reports[i].preventDefault,observations[i].prevented,JSON.stringify(requests[i]));
     assert.equal(reports[i].invoke,observations[i].action!==null);
     assert.equal(reports[i].executesCommands,false);
   }
   assert.equal(await count(),1);
   assert.deepEqual(c.errors,[]);
   console.log('UI05 SDK vs native keydown + actual split/undo/redo/delete/play state:',requests.length,'events');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
