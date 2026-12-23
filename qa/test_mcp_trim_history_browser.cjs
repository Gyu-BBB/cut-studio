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
  const file=path.join(c.store,'clock.mp4'),dir=path.join(c.store,'projects');fs.chmodSync(dir,0o700);
  run(['-f','lavfi','-i','testsrc2=s=128x72:r=30:d=1.2','-f','lavfi','-i','sine=f=733:r=48000:d=1.2',
       '-c:v','libx264','-threads','1','-c:a','aac','-shortest',file]);
  const source=fs.readFileSync(file);
  const {asset}=await post('assets',source,'clock.mp4');
  const orig={id:'manual-history',version:1,name:'Trim history',width:1280,height:720,fps:30,
   assets:[asset],tracks:[{id:'v1',name:'Video',type:'visual'}],
   clips:[{id:'target',assetId:asset.id,trackId:'v1',kind:'video',start:0,duration:1,sourceIn:2/30}]};
  const {project:initial}=await post('save',orig);
  const saved=id=>path.join(dir,id+'.cutstudio.json');
  const read=id=>JSON.parse(fs.readFileSync(saved(id)));
  await post('save',{...initial,id:'trim-before'});
  const beforeBytes=fs.readFileSync(saved('trim-before'));
  await p.goto(c.info,{waitUntil:'networkidle0'});
  const open=async id=>{
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=target]');
  };
  await open(orig.id);
  await p.focus('.tl-clip[data-clip-id=target]');await p.keyboard.press('Enter');
  const zoom=await p.$eval('#timeline-zoom',n=>Number(n.value));
  const edge=await p.$eval('.tl-clip[data-clip-id=target] .tl-edge.end',e=>{const r=e.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2];});
  const end=19;
  await p.keyboard.down('Shift');await p.mouse.move(...edge);await p.mouse.down();
  await p.mouse.move(edge[0]+(end-30)*zoom/30,edge[1],{steps:8});await p.mouse.up();await p.keyboard.up('Shift');
  const save=async()=>{const ack=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/save');
   await p.click('#project-save');await ack;return read(orig.id);};
  const after=await save();
  assert.equal(Math.round(after.clips[0].duration*30),end);
  await post('save',{...after,id:'trim-after'});
  const afterBytes=fs.readFileSync(saved('trim-after'));
  await p.click('#undo');await p.waitForFunction(()=>!document.querySelector('#redo').disabled);
  const undone=await save();assert.deepEqual({...undone,id:'trim-before'},read('trim-before'));
  await p.click('#redo');await p.waitForFunction(()=>!document.querySelector('#undo').disabled);
  const redone=await save();assert.deepEqual({...redone,id:'trim-after'},read('trim-after'));
  const [undoReceipt,redoReceipt]=JSON.parse(execFileSync(py,['-B','qa/test_mcp_trim_history.py','--browser-bridge',
     c.store,'trim-before','trim-after','target','v1'],{cwd:path.join(__dirname,'..'),
      env:{...process.env,PYTHONPATH:'.:qa'},timeout:20000,encoding:'utf8'}));
  const undoCopy=read(undoReceipt.projectId),redoCopy=read(redoReceipt.projectId);
  assert.deepEqual({...undoCopy,id:orig.id},undone);assert.deepEqual({...redoCopy,id:orig.id},redone);
  const render=async snap=>{
   const job=await post('render',{...snap,exportFormat:'prores422'});
   const stop=Date.now()+18000;
   while(Date.now()<stop){const state=await(await fetch(c.info+'api/render/'+job.id)).json();
    if(state.state==='complete')return path.join(c.store,'exports',state.filename);
    assert.notEqual(state.state,'failed',JSON.stringify(state));await new Promise(r=>setTimeout(r,40));}
   throw Error('render timed out');
  };
  const full=f=>run(['-i',f,'-an','-c:v','rawvideo','-pix_fmt','rgb24','-threads','1','-f','framehash','-']);
  const audio=f=>run(['-i',f,'-vn','-c:a','pcm_s24le','-f','s24le','-']);
  for(const [native,copy,frames] of [[undone,undoCopy,30],[redone,redoCopy,end]]){
   await open(copy.id);
   const m=await render(native),s=await render(copy);
   const decoded=full(s);assert.deepEqual(full(m),decoded);
   assert.equal(decoded.toString().split('\n').filter(l=>l&&!l.startsWith('#')).length,frames);
   assert.deepEqual(audio(m),audio(s));assert.equal(audio(s).length,frames*1600*2*3);
  }
  assert.deepEqual(fs.readFileSync(saved('trim-before')),beforeBytes);
  assert.deepEqual(fs.readFileSync(saved('trim-after')),afterBytes);
  assert.deepEqual(fs.readFileSync(path.join(c.store,'media',asset.id+'.mp4')),source);
  assert.deepEqual(c.errors,[]);
  console.log('CUT-09: native Mac right trim/Undo/Redo and exact saved-pair SDK copies match full 30/19 decoded frames and all corresponding PCM; original snapshots and source unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
