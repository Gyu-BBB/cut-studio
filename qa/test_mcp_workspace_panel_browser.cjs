'use strict';
const assert=require('node:assert/strict'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),p=c.page;
 const py=process.env.CUT_STUDIO_MCP_PYTHON;
 const sdk=reqs=>JSON.parse(execFileSync(py,['-B',path.join(__dirname,'test_mcp_workspace_panel.py'),'--browser',c.store],
   {input:JSON.stringify(reqs),encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'}}));
 const dims=()=>p.evaluate(()=>({viewport_width:innerWidth,viewport_height:innerHeight,deck_width:document.querySelector('.editing-deck').clientWidth,workspace_height:document.querySelector('.workspace').clientHeight}));
 const layout=()=>p.$$eval('.workspace-splitter',nodes=>Object.fromEntries(nodes.map(n=>[n.dataset.workspaceSizer,n.hidden?null:{min:+n.getAttribute('aria-valuemin'),max:+n.getAttribute('aria-valuemax'),value:+n.getAttribute('aria-valuenow')} ])));
 const drag=async(panel,delta)=>{
   const pt=await p.$eval('[data-workspace-sizer='+panel+']',e=>{const b=e.getBoundingClientRect();return {x:Math.floor(b.left+b.width/2),y:Math.floor(b.top+b.height/2)};});
   await p.mouse.move(pt.x,pt.y);await p.mouse.down();
   await p.mouse.move(pt.x+(panel==='timeline'?0:delta),pt.y+(panel==='timeline'?delta:0));
   await p.mouse.up();
 };
 try{
   await p.setViewport({width:1480,height:920});await p.goto(c.info,{waitUntil:'networkidle0'});
   let cases=[['color','media',-65],['color','media',150],['graphics','properties',500],['audio','timeline',-300],['audio','timeline',350]];
   for(const [preset,panel,delta] of cases){
     await p.select('#workspace-preset',preset);
     // Re-select same preset by first leaving it if needed.
     await p.select('#workspace-preset','edit');await p.select('#workspace-preset',preset);
     const prior=await p.evaluate(()=>localStorage.getItem('cutStudioWorkspaceSizingV1'));
     const [r]=sdk([{...await dims(),preset,panel,delta}]);
     assert.deepEqual(await layout(),r.before);
     assert.equal(await p.evaluate(()=>localStorage.getItem('cutStudioWorkspaceSizingV1')),prior);
     await drag(panel,delta);
     assert.deepEqual(await layout(),r.after,JSON.stringify({preset,panel,delta}));
   }
   await p.setViewport({width:1480,height:540});
   await p.waitForFunction(()=>document.querySelector('[data-workspace-sizer=timeline]').hidden);
   await p.select('#workspace-preset','color');
   const [short]=sdk([{...await dims(),preset:'color',panel:'timeline',delta:50}]);
   assert.equal(short.visible,false);assert.deepEqual(await layout(),short.before);
   await p.setViewport({width:390,height:750});
   await p.waitForFunction(()=>[...document.querySelectorAll('.workspace-splitter')].every(e=>e.hidden));
   const [narrow]=sdk([{...await dims(),preset:'color',panel:'media',delta:50}]);
   assert.equal(narrow.visible,false);assert.deepEqual(await layout(),narrow.before);
   assert.deepEqual(c.errors,[]);
   console.log('PASS native Mac Chrome pointer geometry parity: flipped media/properties, timeline, min/max, disabled compact/short layout');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
