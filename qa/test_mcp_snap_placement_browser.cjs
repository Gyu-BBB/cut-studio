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
  const id='snap-mcp',name='PRIVATE_SYNTHETIC_SNAP_PLAN';
  const project={id,name,version:1,width:1280,height:720,fps:30,assets:[],
   tracks:[{id:'v1',type:'visual',name:'Media'},{id:'v2',type:'visual',name:'Anchors'}],
   clips:[{id:'cursor',trackId:'v1',kind:'text',text:'cursor',start:2,duration:1},
    {id:'anchor',trackId:'v2',kind:'text',text:'anchor',start:5,duration:1},
    {id:'following',trackId:'v1',kind:'text',text:'following',start:7,duration:1}]};
  const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
  assert.ok(r.ok,await r.clone().text());
  const source=path.join(dir,id+'.cutstudio.json'),before=fs.readFileSync(source);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(name=>document.querySelector('#project-name').value===name,{},name);
  const zoom=await p.$eval('#timeline-zoom',n=>Number(n.value));
  const pressed=()=>p.$eval('#timeline-snap',b=>b.getAttribute('aria-pressed'));
  const storage=()=>p.evaluate(()=>localStorage.getItem('cutStudioTimelineSnap'));
  assert.equal(await pressed(),'true');const originalSettings=await storage();
  const plans=JSON.parse(execFileSync(py,['-B',path.join(__dirname,'test_mcp_snap_placement.py'),c.store,String(zoom)],
   {cwd:path.join(__dirname,'..'),env:{...process.env,PYTHONPATH:path.join(__dirname,'..')+':'+__dirname},timeout:15000,encoding:'utf8'}));
  assert.equal(await storage(),originalSettings,'tool must not alter the browser setting');
  assert.deepEqual(plans.map(r=>r.plannedStartFrame),[150,149,149]);
  assert.deepEqual(plans.map(r=>r.match?.kind||null),['clip_start',null,null]);
  const selector='.tl-clip[data-clip-id=cursor]';
  const current=()=>p.$eval(selector,(n,z)=>Math.round(parseFloat(n.style.left)*30/z),zoom);
  assert.equal(await current(),60);
  const drag=async shift=>{
   const [x,y]=await p.$eval(selector,e=>{const b=e.getBoundingClientRect();return [b.left+b.width/2,b.top+b.height/2];});
   if(shift)await p.keyboard.down('Shift');
   await p.mouse.move(x,y);await p.mouse.down();
   await p.mouse.move(x+89*zoom/30,y,{steps:8});await p.mouse.up();
   if(shift)await p.keyboard.up('Shift');
   await new Promise(f=>setTimeout(f,130));
   return current();
  };
  for(let i=0;i<3;i++){
   if(i>0)await p.click('#timeline-snap');
   assert.equal(await pressed(),String(plans[i].snapEnabled));
   assert.equal(await drag(i===2),plans[i].plannedStartFrame);
   await p.click('#undo');assert.equal(await current(),60);
  }
  assert.deepEqual(fs.readFileSync(source),before);
  assert.deepEqual(c.errors,[]);
  console.log('CUT-10 actual Mac Chrome pointer drag matches read-only plan: snap on/off/Shift → 150/149/149; original project bytes and tool-visible settings unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
