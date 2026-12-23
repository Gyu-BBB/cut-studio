'use strict';
const assert=require('node:assert/strict'),path=require('node:path'),{execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),p=c.page,py=process.env.CUT_STUDIO_MCP_PYTHON;
 try{
   await p.setViewport({width:1480,height:920});await p.goto(c.info,{waitUntil:'networkidle0'});
   const cdp=await p.createCDPSession();const requests=[],native=[];
   const custom={flipped:true,media:200,properties:330,timeline:250};
   await p.evaluate(custom=>localStorage.setItem('cutStudioWorkspacePresetsV1',JSON.stringify({active:'edit',custom})),custom);
   await p.reload({waitUntil:'networkidle0'});
   const selectors={media:'.media-panel',monitor:'.viewer-panel',properties:'.properties-panel',timeline:'.timeline-panel'};
   for(const [w,h,preset,language] of [[1480,920,'edit','ko'],[1480,920,'color','en'],[1000,750,'audio','ko'],[1000,750,'custom','en'],[800,750,'graphics','ko'],[390,750,'color','en'],[1480,540,'graphics','ko']]){
     await p.setViewport({width:w,height:h});await p.select('#ui-language',language);await p.select('#workspace-preset',preset);
     await p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
     const data=await p.evaluate(selectors=>{
       const deck=document.querySelector('.editing-deck'),workspace=document.querySelector('.workspace');
       const nodes=Array.from(document.querySelectorAll('.workspace .panel')).filter(n=>Object.keys(selectors).some(k=>n.matches(selectors[k])));
       const panels=nodes.map(n=>{
         const id=Object.keys(selectors).find(k=>n.matches(selectors[k])),headingId=n.getAttribute('aria-labelledby'),b=n.getBoundingClientRect();
         return {id,headingId,label:document.getElementById(headingId).textContent,rendered:b.width>0&&b.height>0&&getComputedStyle(n).display!=='none',
              resizeSeparatorVisible:!!n.querySelector('.workspace-splitter:not([hidden])'),x:b.x,y:b.y};
       });
       const rows=[];
       panels.slice().sort((a,b)=>Math.abs(a.y-b.y)<1?a.x-b.x:a.y-b.y).forEach(n=>{
         const row=rows.at(-1);if(!row||Math.abs(row[0].y-n.y)>=1)rows.push([n]);else row.push(n);
       });
       return {geometry:{viewport_width:innerWidth,viewport_height:innerHeight,deck_width:deck.clientWidth,workspace_height:workspace.clientHeight},
         rows:rows.map(row=>row.map(n=>n.id)),panels:panels.map(({x,y,...n})=>n),oneWorkspace:document.querySelectorAll('main.workspace').length===1};
     },selectors);
     const root=(await cdp.send('DOM.getDocument')).root.nodeId;
     for(const panel of data.panels){
       const {nodeId}=await cdp.send('DOM.querySelector',{nodeId:root,selector:selectors[panel.id]});
       const ax=(await cdp.send('Accessibility.getPartialAXTree',{nodeId,fetchRelatives:false})).nodes[0];
       panel.role=ax.role.value;assert.equal(ax.name.value,panel.label);
     }
     requests.push({preset,custom:preset==='custom'?custom:null,language,...data.geometry});
     native.push({panels:data.panels,visualRows:data.rows,domOrder:data.panels.map(x=>x.id),oneWorkspace:data.oneWorkspace});
   }
   const actual=JSON.parse(execFileSync(py,['-B',path.join(__dirname,'test_mcp_workspace_topology.py'),'--browser',c.store],
    {input:JSON.stringify(requests),encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:40000}));
   for(let i=0;i<actual.length;i++){
     const {kind,language,readsLiveEditor,changesEditorState,...topology}=actual[i];
     assert.deepEqual(topology,native[i],JSON.stringify(requests[i]));
     assert.equal(readsLiveEditor,false);assert.equal(changesEditorState,false);
   }
   assert.deepEqual(c.errors,[]);
   console.log('PASS static topology vs actual Mac Chrome DOM, CSS visual row order and accessibility tree in seven wide/narrow/short/custom preset cases');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
