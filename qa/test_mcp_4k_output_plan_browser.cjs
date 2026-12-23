'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
(async()=>{
 const c=await launch(),p=c.page,py=process.env.CUT_STUDIO_MCP_PYTHON;
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const doc={id:'fixture',version:1,name:'Synthetic 720p portrait output plan',width:720,height:1280,fps:30,assets:[],
    tracks:[{id:'v1',type:'visual',name:'Title'}],clips:[{id:'title',trackId:'v1',kind:'text',start:0,duration:2,text:'Synthetic'}],exportRange:{in:.5,out:1.5}};
  const resp=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(doc)});
  assert.ok(resp.ok,await resp.clone().text());await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),doc.id);await p.reload({waitUntil:'networkidle0'});
  const dir=path.join(c.store,'projects'),file=path.join(dir,doc.id+'.cutstudio.json'),before=fs.readFileSync(file);fs.chmodSync(dir,0o700);
  const unexpected=[];p.on('request',r=>{if(new URL(r.url()).pathname.startsWith('/api/render'))unexpected.push(r.url());});
  await p.click('#export-format-open');await p.click('input[name=format][value=mp4]');await p.select('#export-output-size','3840x2160');await p.select('#export-output-fps','60');
  const choices=()=>p.evaluate(()=>({format:document.querySelector('input[name=format]:checked').value,outputSize:document.querySelector('#export-output-size').value,
    outputFps:Number(document.querySelector('#export-output-fps').value)}));
  const first=await choices();
  await p.click('#export-format-form button[type=submit]');await p.waitForFunction(()=>!document.querySelector('#export-format-dialog').open);
  await p.reload({waitUntil:'networkidle0'});await p.click('#export-format-open');assert.deepEqual(await choices(),first);
  const [marked,whole]=JSON.parse(cp.execFileSync(py,['-B',path.join(__dirname,'test_mcp_4k_output_plan.py'),'--browser',c.store,doc.id],
    {encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:40000}));
  assert.deepEqual(first,{format:marked.format,outputSize:marked.outputSize,outputFps:marked.outputFpsNumerator});
  assert.deepEqual([marked.projectWidth,marked.projectHeight,marked.startFrame,marked.endFrameExclusive,marked.outputFrameCount],[720,1280,15,45,60]);
  assert.deepEqual([marked.contentWidth,marked.contentHeight,marked.padLeft,marked.padRight],[1212,2160,1314,1314]);
  assert.equal(whole.outputFrameCount,60);assert.equal(marked.renderSubmitted,false);assert.equal(whole.filesVerified,false);
  assert.deepEqual(unexpected,[]);assert.ok(fs.readFileSync(file).equals(before));assert.deepEqual(c.errors,[]);
  console.log('PASS actual Mac 720p-only UI 3840x2160 MP4 / 60fps selection and reload; SDK exact marked/whole output geometry; zero render requests');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
