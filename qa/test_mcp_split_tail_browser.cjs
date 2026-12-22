'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=args=>execFileSync(ff,['-v','error','-nostdin','-threads','1',...args],{maxBuffer:1024*1024,timeout:15000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const post=async(endpoint,body,name)=>{
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
     'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
     body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const file=path.join(c.store,'clock.mp4'), dir=path.join(c.store,'projects');fs.chmodSync(dir,0o700);
  run(['-f','lavfi','-i','testsrc2=s=128x72:r=30:d=1.2','-f','lavfi','-i','sine=f=733:r=48000:d=1.2',
       '-c:v','libx264','-threads','1','-c:a','aac','-shortest',file]);
  const bytes=fs.readFileSync(file);
  const {asset}=await post('assets',bytes,'clock.mp4');
  const orig={id:'tail-fixture',version:1,name:'Dependent Tail',width:1280,height:720,fps:30,
   assets:[asset],tracks:[{id:'v1',name:'Video',type:'visual'}],
   clips:[{id:'target',assetId:asset.id,trackId:'v1',kind:'video',start:0,duration:1,sourceIn:2/30}]};
  const {project:initial}=await post('save',orig);
  const saved=id=>path.join(dir,id+'.cutstudio.json');
  const original=fs.readFileSync(saved(orig.id));
  const cut=9,end=20;
  const receipt=JSON.parse(execFileSync(py,['-B','qa/test_mcp_split_tail_plan.py','--browser-bridge',c.store,orig.id,'target',String(cut),String(end)],{
   cwd:path.join(__dirname,'..'),env:{...process.env,PYTHONPATH:'.:qa'},timeout:20000,encoding:'utf8'}));
  const sdk=JSON.parse(fs.readFileSync(saved(receipt.projectId)));
  assert.deepEqual(receipt.steps.map(s=>s.after.map(row=>[row.sequenceInFrame,row.sequenceOutFrame,row.sourceInFrame,row.sourceOutFrame])),
                   [[[0,9,2,11],[9,30,11,32]],[[9,20,11,22]]]);
  const manualId='tail-manual';
  await post('save',{...initial,id:manualId,name:'Manual split and trim'});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(id,count){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(n=>document.querySelectorAll('.tl-clip').length===n,{},count);
  }
  await open(manualId,1);
  await p.focus('.tl-clip[data-clip-id=target]');await p.keyboard.press('Enter');
  const zoom=await p.$eval('#timeline-zoom',n=>Number(n.value));
  const xy=await p.$eval('.tl-ruler .tl-line',(e,x)=>{const r=e.getBoundingClientRect();return [r.left+x,r.top+r.height/2];},cut*zoom/30);
  await p.mouse.click(...xy);await p.click('#split-clip');
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  const right=await p.$eval('.tl-clip:not([data-clip-id=target])',e=>e.dataset.clipId);
  const edge=await p.$eval('.tl-clip[data-clip-id="'+right+'"] .tl-edge.end',e=>{
   const r=e.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2];
  });
  await p.keyboard.down('Shift');await p.mouse.move(...edge);await p.mouse.down();
  await p.mouse.move(edge[0]+(end-30)*zoom/30,edge[1],{steps:8});await p.mouse.up();await p.keyboard.up('Shift');
  const save=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
  await p.click('#project-save');await save;
  const manual=JSON.parse(fs.readFileSync(saved(manualId)));
  assert.deepEqual({...manual,id:sdk.id,name:sdk.name,clips:[manual.clips[0],{...manual.clips[1],id:receipt.rightClipId}]},sdk);
  const render=async snap=>{
   const job=await post('render',{...snap,exportFormat:'prores422'});
   const stop=Date.now()+18000;
   while(Date.now()<stop){
    const state=await(await fetch(c.info+'api/render/'+job.id)).json();
    if(state.state==='complete')return path.join(c.store,'exports',state.filename);
    assert.notEqual(state.state,'failed',JSON.stringify(state));await new Promise(r=>setTimeout(r,40));
   }
   throw Error('render timed out');
  };
  await open(receipt.projectId,2);
  await p.waitForSelector('.tl-clip[data-clip-id="'+receipt.rightClipId+'"]');
  const m=await render(manual),s=await render(sdk);
  const full=f=>run(['-i',f,'-an','-c:v','rawvideo','-pix_fmt','rgb24','-threads','1','-f','framehash','-']);
  assert.deepEqual(full(m),full(s));assert.equal(full(s).toString().split('\n').filter(l=>l&&!l.startsWith('#')).length,end);
  const audio=f=>run(['-i',f,'-vn','-c:a','pcm_s24le','-f','s24le','-']);
  assert.deepEqual(audio(m),audio(s));assert.equal(audio(s).length,end*1600*2*3);
  assert.deepEqual(fs.readFileSync(saved(orig.id)),original);
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',asset.id+'.mp4')),bytes);
  assert.deepEqual(c.errors,[]);
  console.log('PASS native Mac split and right-edge drag vs exact SDK copy: same saved cut spans, 20 full decoded video frames and all 32,000 stereo PCM samples; source unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
