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
  async function post(endpoint,body,name){
   const resp=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?body:JSON.stringify(body)});
   assert.ok(resp.ok,await resp.clone().text());return resp.json();
  }
  async function asset(name,ffargs){
   const f=path.join(c.store,name);run([...ffargs,f]);
   return (await post('assets',fs.readFileSync(f),name)).asset;
  }
  const red=await asset('red-cut.mp4',['-f','lavfi','-i','color=red:s=160x90:r=30:d=1.2','-an','-c:v','libx264','-threads','1','-pix_fmt','yuv420p']);
  const newCut=await asset('cyan-cut.mp4',['-f','lavfi','-i','color=yellow:s=160x90:r=30:d=0.2',
   '-f','lavfi','-i','color=cyan:s=160x90:r=30:d=0.2',
   '-f','lavfi','-i','color=blue:s=160x90:r=30:d=0.8',
   '-filter_complex','[0:v][1:v][2:v]concat=n=3:v=1:a=0[v]','-map','[v]','-an','-c:v','libx264','-threads','1','-pix_fmt','yuv420p']);
  const audio=await asset('unshifted-tone.wav',['-f','lavfi','-i','sine=frequency=530:sample_rate=48000:duration=1','-c:a','pcm_s16le', '-ac','2']);
  const id='source-insert-native';
  const doc={id,name:'CUT-19 source insert',version:1,width:1280,height:720,fps:30,assets:[red,newCut,audio],
   tracks:[{id:'v1',name:'Visual',type:'visual'},{id:'a1',name:'Separate',type:'audio',locked:true}],
   clips:[{id:'lead',kind:'video',assetId:red.id,trackId:'v1',start:0,duration:.4,sourceIn:0},
          {id:'tail',kind:'video',assetId:red.id,trackId:'v1',start:.4,duration:.4,sourceIn:.4},
          {id:'tone',kind:'audio',assetId:audio.id,trackId:'a1',start:0,duration:1,sourceIn:0}]};
  await post('save',doc);
  const folder=path.join(c.store,'projects');fs.chmodSync(folder,0o700);
  const file=ident=>path.join(folder,ident+'.cutstudio.json');
  const read=ident=>JSON.parse(fs.readFileSync(file(ident)));
  const before=fs.readFileSync(file(id));
  const wire=execFileSync(py,['-B','qa/test_mcp_three_point_insert.py','--browser-bridge',c.store,id],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8'});
  assert.ok(!wire.includes(newCut.id));
  const reply=JSON.parse(wire);
  assert.equal(reply.shiftByFrames,6);assert.equal(reply.computedMark,'source_in_frame');
  async function open(ident){
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.evaluate(v=>localStorage.setItem('cutStudioLast',v),ident);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=lead]',{visible:true});
  }
  async function save(){
   const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
   await p.click('#project-save');await saved;
  }
  function tuples(p){
   const keys=['start','duration','sourceIn'];
   return p.clips.filter(x=>x.trackId==='v1').sort((a,b)=>a.start-b.start)
     .map(x=>[x.assetId,...keys.map(k=>Math.round(x[k]*30))]);
  }
  async function decode(){
   const prev=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:24000},prev);
   const out=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   return {
    video:run(['-i',out,'-map','0:v:0','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','pipe:1']),
    audio:run(['-i',out,'-map','0:a:0','-f','s16le','pipe:1'])
   };
  }
  await open(reply.projectId);await save();await open(reply.projectId);
  const mcp=await decode(),mcpDoc=read(reply.projectId);
  assert.deepEqual(tuples(mcpDoc),[[red.id,0,12,0],[newCut.id,12,6,6],[red.id,18,12,12]]);
  assert.deepEqual(mcpDoc.clips.find(c=>c.id==='tone'),JSON.parse(before).clips[2]);
  const manual='actual-native-source-monitor';
  await post('save',{...doc,id:manual});await open(manual);
  await p.click('.tl-track[data-track-id=v1] .tl-track-name');
  const point=await p.$eval('.tl-ruler .tl-line',e=>{
   const r=e.getBoundingClientRect(),z=+document.querySelector('#timeline-zoom').value;
   return [r.left+.4*z,r.top+5];
  });
  await p.mouse.click(...point);
  await p.click('.asset-card[data-asset-id="'+newCut.id+'"] .asset-info');
  await p.waitForSelector('#source-overlay[open]');
  await p.waitForFunction(()=>document.querySelector('#source-screen video')?.readyState>=1);
  await p.click('#three-point-edit summary');
  await p.select('#three-mode','srcIn');
  await p.select('#three-target','v1');
  for(const [selector,value] of [['#three-srcOut',12],['#three-seqIn',12],['#three-seqOut',18]]){
   await p.$eval(selector,(e,v)=>{e.value=String(v);e.dispatchEvent(new Event('input',{bubbles:true}));},value);
  }
  assert.deepEqual(await p.$eval('#three-srcIn',e=>[e.value,e.readOnly]),['6',true]);
  await p.click('#three-insert');await p.waitForSelector('#source-overlay[open]',{hidden:true});
  await save();await open(manual);
  assert.deepEqual(tuples(read(manual)),tuples(mcpDoc));
  assert.deepEqual(await decode(),mcp);
  assert.equal(mcp.video.length,30*3);
  const near=(n,want)=>assert.ok(mcp.video.subarray(n*3,n*3+3).every((x,i)=>Math.abs(x-want[i])<18));
  for(const f of [0,11,18,29])near(f,[255,0,0]);
  for(const f of [12,17])near(f,[0,255,255]);
  assert.ok(mcp.audio.some(Boolean));
  assert.deepEqual(fs.readFileSync(file(id)),before);assert.deepEqual(c.errors,[]);
  console.log('CUT-19 Mac Chrome Source Monitor computed source-In parity: save/reopen, exact 30 decoded frames with cyan [12,18), identical unchanged audio track PCM.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
