'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
function ffread(args){return execFileSync(ff,['-v','error','-threads','1',...args],{maxBuffer:500000,timeout:15000});}
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.ok(process.env.CUT_STUDIO_MCP_PYTHON);
 const c=await launch(),p=c.page;
 try{
  const dirs=path.join(c.store,'projects');fs.chmodSync(dirs,0o700);
  const post=async(endpoint,body,name)=>{
   const r=await fetch(c.info+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',
     ...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const assets=[], originals=[];
  for(const [color,hz] of [['red',440],['blue',550]]){
   const filename=color+'.mp4',file=path.join(c.store,filename);
   ffread(['-f','lavfi','-i','color=c='+color+':s=640x360:r=30:d=0.6',
    '-f','lavfi','-i','sine=f='+hz+':r=48000:d=0.6','-map','0:v','-map','1:a','-c:v','libx264',
    '-threads','1','-preset','ultrafast','-c:a','aac','-shortest',file]);
   const bytes=fs.readFileSync(file);
   originals.push([file,bytes]);
   assets.push((await post('api/assets',bytes,filename)).asset);
  }
  const project={id:'wipe-source',name:'PRIVATE_SYNTHETIC_WIPE',version:1,width:1280,height:720,fps:30,
    tracks:[{id:'v1',name:'Picture',type:'visual'}],assets,
    clips:['out','in'].map((id,i)=>({id,kind:'video',trackId:'v1',assetId:assets[i].id,sourceIn:0,start:i*.2,duration:.4,opacity:1}))};
  const {project:initial}=await post('api/save',project);
  const savedId=id=>path.join(dirs,id+'.cutstudio.json'),unchanged=fs.readFileSync(savedId(project.id));
  const reply=JSON.parse(execFileSync(process.env.CUT_STUDIO_MCP_PYTHON,['-B',path.join(__dirname,'test_mcp_approved_wipe_copy.py'),c.store],
   {cwd:path.join(__dirname,'..'),env:{...process.env,PYTHONPATH:path.join(__dirname,'..')+':'+__dirname},timeout:20000,encoding:'utf8'}));
  const restored=JSON.parse(fs.readFileSync(savedId(reply.projectId),'utf8'));
  assert.deepEqual(restored,{...initial,id:reply.projectId,clips:[initial.clips[0],{...initial.clips[1],
    fadeIn:0,transition:{kind:'wipeLeft',fromId:'out',duration:.13333333,overlapDuration:.2}}]});
  await post('api/save',{...initial,id:'wipe-manual',name:'Manual wipe inspector'});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(()=>localStorage.setItem('cutStudioLast','wipe-manual'));
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Manual wipe inspector');
  const clips=await p.$$('.tl-clip');
  assert.equal(clips.length,2);await clips[1].focus();await p.keyboard.press('Enter');
  await p.waitForSelector('#cut-transition-apply',{visible:true});
  await p.select('#cut-transition-kind','wipeLeft');
  await p.$eval('#cut-transition-frames',e=>e.value='4');
  await p.click('#cut-transition-apply');
  const saved=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.ok());
  await p.click('#project-save');await saved;
  const manual=JSON.parse(fs.readFileSync(savedId('wipe-manual'),'utf8'));
  assert.deepEqual(manual,{...restored,id:'wipe-manual',name:'Manual wipe inspector'});
  const render=async(snapshot)=>{
   const job=await post('api/render',{...snapshot,exportFormat:'prores422'});
   const stop=Date.now()+22000;
   while(Date.now()<stop){
    const s=await (await fetch(c.info+'api/render/'+job.id)).json();
    if(s.state==='complete')return path.join(c.store,'exports',s.filename);
    assert.notEqual(s.state,'error',JSON.stringify(s));
    await new Promise(r=>setTimeout(r,40));
   }
   throw Error('Native render not completed');
  };
  const sdk=await render(restored),gui=await render(manual),base=await render(initial);
  const getFrames=file=>ffread(['-i',file,'-an','-c:v','rawvideo','-pix_fmt','rgba','-threads','1','-f','framehash','pipe:1']);
  const hashes=getFrames(sdk);assert.deepEqual(hashes,getFrames(gui));
  assert.equal(hashes.toString().split('\n').filter(x=>x&&!x.startsWith('#')).length,18);
  const pcm=file=>ffread(['-i',file,'-vn','-f','s24le','pipe:1']);
  const wave=pcm(sdk);
  assert.equal(wave.length,18*1600*6);assert.deepEqual(wave,pcm(gui));assert.deepEqual(wave,pcm(base));assert.ok(wave.some(v=>v));
  const samples=[];
  for(const x of [160,480,800,1120]){
   const raw=ffread(['-i',sdk,'-vf','crop=2:2:'+x+':360,format=rgba','-threads','1','-an','-f','rawvideo','pipe:1']);
   assert.equal(raw.length,18*16);
   samples.push(Array.from({length:18},(_,frame)=>Array.from(raw.subarray(frame*16,frame*16+4))));
  }
  for(let frame=0;frame<18;frame++)for(let sample=0;sample<4;sample++){
   const [r,g,b,a]=samples[sample][frame];
   const incoming=frame>=10||(frame>=7&&sample<frame-6);
   assert.ok(a===255&&g<20&&(incoming?r<20&&b>230:r>230&&b<20),{frame,sample,incoming,rgba:samples[sample][frame]});
  }
  assert.deepEqual(fs.readFileSync(savedId(project.id)),unchanged);
  for(const [file,bytes] of originals)assert.deepEqual(fs.readFileSync(file),bytes);
  assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome wipe vs approved official SDK: 18 identical decoded RGBA SHA-256 frames, exact 4-frame left-to-right spatial wipe at frame 6, opaque endpoints and 28,800 identical stereo PCM samples vs native manual and no effect.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
