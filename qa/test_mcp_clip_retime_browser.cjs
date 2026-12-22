const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=args=>execFileSync(ff,['-v','error','-nostdin',...args],{timeout:13000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const source=path.join(c.store,'private-synthetic-retime.mp4');
  run(['-f','lavfi','-i','color=red:s=160x90:r=30:d=0.8','-f','lavfi','-i','color=cyan:s=160x90:r=30:d=1.7',
   '-f','lavfi','-i','sine=frequency=770:sample_rate=48000:duration=2.5','-filter_complex',
   '[0:v][1:v]concat=n=2:v=1:a=0[v]','-map','[v]','-map','2:a','-threads','1','-c:v','libx264',
   '-pix_fmt','yuv420p','-c:a','aac','-ac','2',source]);
  async function post(endpoint,body,file){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
    body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const asset=(await post('assets',fs.readFileSync(source),path.basename(source))).asset;
  assert.deepEqual(asset.reverseSource,{fps:30,frames:75});
  const project={id:'native-retime-proof',version:1,name:'MCP Retime Native QA',width:1280,height:720,fps:30,
   assets:[asset],tracks:[{id:'v1',name:'Visual',type:'visual'}],clips:[{id:'video',kind:'video',trackId:'v1',
    assetId:asset.id,start:0,duration:1.1,sourceIn:0}]};
  await post('save',project);
  const folder=path.join(c.store,'projects'),file=path.join(folder,project.id+'.cutstudio.json');
  fs.chmodSync(folder,0o700);const before=fs.readFileSync(file);
  async function decode(setting,key,value){
   const wire=execFileSync(py,['-B','qa/test_mcp_clip_retime_copy.py','--browser-bridge',c.store,project.id,JSON.stringify(setting)],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'});
   for(const secret of [c.store,asset.id,path.basename(source)])assert.ok(!wire.includes(secret),secret);
   const reply=JSON.parse(wire),saved=JSON.parse(fs.readFileSync(path.join(folder,reply.projectId+'.cutstudio.json')));
   const expected=JSON.parse(before);expected.id=reply.projectId;expected.clips[0][key]=value;
   assert.deepEqual(saved,expected);
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),reply.projectId);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=video]',{visible:true});
   const prev=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:24000},prev);
   const out=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   const video=run(['-i',out,'-map','0:v:0','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','pipe:1']);
   const audio=run(['-i',out,'-map','0:a:0','-f','s16le','pipe:1']);
   assert.equal(video.length,33*3);
   return {video,audio,reply};
  }
  const fast=await decode({mode:'speed',rate_percent:200},'ratePercent',200);
  const frozen=await decode({mode:'freeze',timeline_frame:28},'freezeAt',28/30);
  const red=[255,0,0],cyan=[0,255,255];
  const near=(buf,n,target)=>{
   const rgb=buf.subarray(n*3,n*3+3);
   assert.ok(rgb.every((x,i)=>Math.abs(x-target[i])<18),[n,...rgb]);
  };
  for(const [n,color] of [[0,red],[11,red],[12,cyan],[32,cyan]])near(fast.video,n,color);
  for(let n=0;n<33;n++)near(frozen.video,n,cyan);
  assert.ok(fast.audio.some(Boolean),'constant speed retains retimed audio');
  assert.ok(!frozen.audio.some(Boolean),'freeze produces exact silence');
  assert.equal(frozen.reply.freezeSourceFrame,28);
  assert.deepEqual(fs.readFileSync(file),before);
  assert.deepEqual(c.errors,[]);
  console.log('PASS isolated Mac Chrome MPEG-4 output via official MCP: 2× reached the source cut on frame 12 with audio; all 33 freeze frames held cyan and decoded audio was silent.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
