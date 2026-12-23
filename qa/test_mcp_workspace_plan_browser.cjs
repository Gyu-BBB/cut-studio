// Compare the actual native CSS overrides with official local MCP on synthetic context.
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const py=process.env.CUT_STUDIO_MCP_TEST_PYTHON||'/opt/homebrew/bin/python3';
(async()=>{
 const c=await launch(),p=c.page;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.waitForSelector('#workspace-preset');
  await p.click('#project-save');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const db=()=>Object.fromEntries(fs.readdirSync(path.join(c.store,'projects')).map(f=>[f,fs.readFileSync(path.join(c.store,'projects',f),'utf8')]));
  const before=db(), requests=[],native=[];
  const custom={flipped:true,media:3000,properties:500,timeline:3000};
  // Seed a completely synthetic custom proposal only in the isolated browser profile.
  await p.evaluate(custom=>localStorage.setItem('cutStudioWorkspacePresetsV1',JSON.stringify({active:'edit',custom})),custom);
  await p.reload({waitUntil:'networkidle0'});
  async function collect(preset){
   // Select by native picker, then inspect the actual native DOM override values.
   await p.select('#workspace-preset',preset);
   await p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r))));
   const {geometry,layout}=await p.evaluate(()=>{
    const deck=document.querySelector('.editing-deck'),workspace=document.querySelector('.workspace');
    const columns=deck.hasAttribute('data-workspace-sized'),rows=workspace.hasAttribute('data-workspace-sized');
    const val=(n,k)=>parseInt(n.style.getPropertyValue('--adjusted-'+k),10);
    return {geometry:{viewport_width:innerWidth,viewport_height:innerHeight,deck_width:deck.clientWidth,workspace_height:workspace.clientHeight},
      layout:{columns:!document.querySelector('[data-workspace-sizer=media]').hidden,
       rows:!document.querySelector('[data-workspace-sizer=timeline]').hidden,
       flipped:deck.hasAttribute('data-workspace-flipped'),
       columnOverrides:columns?{media:val(deck,'media'),properties:val(deck,'properties'),center:val(deck,'center')}:null,
       rowOverrides:rows?{timeline:val(workspace,'timeline'),upperMinimum:val(workspace,'upper-min')}:null}};
   });
   requests.push({preset,custom:preset==='custom'?custom:null,...geometry});native.push(layout);
  }
  for(const preset of ['edit','color','audio','graphics','custom'])await collect(preset);
  await p.setViewport({width:1000,height:750});await collect('custom');
  await p.setViewport({width:390,height:750});await collect('custom');
  const result=JSON.parse(execFileSync(py,['-B','-m','qa.test_mcp_workspace_plan','--browser',c.store],
    {input:JSON.stringify(requests),encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:35000}));
  for(let i=0;i<result.length;i++){
    const {preset,preferences,changesEditorState,declaredGeometryOnly,...actual}=result[i];
    assert.equal(changesEditorState,false);assert.equal(declaredGeometryOnly,true);
    assert.deepEqual(actual,native[i],JSON.stringify(requests[i]));
  }
  assert.ok(native.at(-1).columnOverrides===null&&native.at(-1).rowOverrides===null);
  assert.deepEqual(db(),before);assert.deepEqual(c.errors,[]);
  console.log('Actual Mac Chrome vs SDK workspace override parity:',requests.length,'preset/viewport combinations; no saved project changes.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
