'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process'),{launch}=require('./test_audio_meter_browser.cjs');
const ff='/opt/homebrew/bin/ffmpeg';
const rational=s=>{const [a,b='1']=s.split('/');return Number(a)/Number(b);};
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const py=process.env.CUT_STUDIO_MCP_PYTHON;assert.ok(py);
 const c=await launch(),p=c.page;
 try{
  for(const n of ['projects','media'])fs.chmodSync(path.join(c.store,n),0o700);
  const input=path.join(c.store,'tiny-vfr.mp4');
  execFileSync(ff,['-v','error','-nostdin','-f','lavfi','-i','testsrc2=s=160x90:r=30:d=3',
   '-f','lavfi','-i','sine=frequency=421:sample_rate=48000:duration=3',
   '-vf','select=not(eq(mod(n\\,5)\\,1))','-fps_mode','vfr','-c:v','libx264',
   '-preset','ultrafast','-threads','1','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',input],{timeout:12000});
  const raw=fs.readFileSync(input);
  const post=async(route,body,name)=>{const r=await fetch(c.info+'api/'+route,{method:'POST',
   headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
   body:name?body:JSON.stringify(body)});assert.ok(r.ok,await r.clone().text());return r.json();};
  const {asset}=await post('assets',raw,'tiny-vfr.mp4');
  const id='vfr-frame-map',project={id,name:'PRIVATE_SYNTHETIC_VFR',version:1,width:1280,height:720,fps:30,
   tracks:[{id:'v1',type:'visual'}],assets:[asset],clips:[{id:'cut',trackId:'v1',kind:'video',assetId:asset.id,start:2/30,sourceIn:3/30,duration:1}]};
  await post('save',project);
  const saved=path.join(c.store,'projects',id+'.cutstudio.json'),before=fs.readFileSync(saved);
  const report=JSON.parse(execFileSync(py,['-B',path.join(__dirname,'test_mcp_vfr_frame_map.py'),c.store],
   {cwd:path.join(__dirname,'..'),env:{...process.env,PYTHONPATH:path.join(__dirname,'..')+':'+__dirname},timeout:15000,encoding:'utf8'}));
  assert.equal(report.points.length,8);assert.equal(report.variableIntervals,true);
  assert.equal(report.mediaDecoded,false);assert.equal(report.audioSyncCertified,false);
  const distinct=report.points.filter((x,i,a)=>!i||x.sourceFrameIndex!==a[i-1].sourceFrameIndex);
  assert.ok(distinct.length<8&&distinct.length>=3);
  await p.goto(c.info,{waitUntil:'domcontentloaded'});await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);await p.reload({waitUntil:'domcontentloaded'});
  await p.waitForFunction(id=>document.querySelector('#project-name').value==='PRIVATE_SYNTHETIC_VFR',{},id);
  await p.$eval('.asset-card[data-asset-id="'+asset.id+'"] .asset-info',e=>e.click());await p.waitForSelector('#source-overlay[open]');
  const checked=[];
  for(const row of distinct){
   const time=rational(row.sourceTime)+0.0001;
   const shown=await p.$eval('#source-screen video',(v,t)=>new Promise((resolve,reject)=>{
    const timer=setTimeout(()=>reject(Error('source seek timeout')),3000);
    v.requestVideoFrameCallback((_,m)=>{clearTimeout(timer);resolve(m.mediaTime);});v.currentTime=t;
   }),time);
   assert.ok(Math.abs(shown-rational(row.videoPts))<.000002,JSON.stringify({shown,row}));
   checked.push(shown);
  }
  assert.deepEqual(fs.readFileSync(saved),before);assert.deepEqual(fs.readFileSync(path.join(c.store,'media',asset.id+'.mp4')),raw);
  assert.deepEqual(c.errors,[]);
  console.log(JSON.stringify({queryPoints:8,distinctNativeBrowserFrames:checked.length,heldFrameRepeated:true,mediaDecodedByMCP:false,physicalSyncCertified:false}));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
