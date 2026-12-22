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
  const source=path.join(c.store,'private-synthetic-ripple.mp4');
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
  const project={id:'native-ripple-delete-proof',version:1,name:'MCP Ripple Delete QA',width:1280,height:720,fps:30,
   assets:[asset],tracks:[{id:'v1',name:'Visual',type:'visual'}],clips:['lead','remove','tail'].map((id,i)=>({
    id,kind:'video',trackId:'v1',assetId:asset.id,start:i*.4,duration:.4,sourceIn:i*.4}))};
  await post('save',project);
  const folder=path.join(c.store,'projects'),file=path.join(folder,project.id+'.cutstudio.json');
  fs.chmodSync(folder,0o700);const before=fs.readFileSync(file);
  async function open(id){
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=lead]',{visible:true});
  }
  const wire=execFileSync(py,['-B','qa/test_mcp_ripple_delete.py','--browser-bridge',c.store,project.id],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'});
  assert.ok(!wire.includes(asset.id));
  const result=JSON.parse(wire);
  const copyPath=path.join(folder,result.projectId+'.cutstudio.json');
  const expected=JSON.parse(before);expected.id=result.projectId;
  expected.clips.splice(1,1);expected.clips[1].start=.4;
  assert.deepEqual(JSON.parse(fs.readFileSync(copyPath)),expected);
  async function save(){
   const saved=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
   await p.click('#project-save');await saved;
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
  await open(result.projectId);await save();await open(result.projectId);
  assert.equal(await p.$('.tl-clip[data-clip-id=remove]'),null);
  const mcp=await decode();
  const manual='native-ripple-control';
  await post('save',{...project,id:manual});await open(manual);
  await p.$eval('.tl-clip[data-clip-id=remove]',n=>n.focus());await p.keyboard.press('Enter');
  const button=await p.waitForFunction(()=>Array.from(document.querySelectorAll('#inspector button'))
   .find(b=>b.textContent.trim()==='리플 삭제'&&!b.hidden));
  await button.asElement().click();
  await p.waitForFunction(()=>!document.querySelector('.tl-clip[data-clip-id=remove]'));
  await save();await open(manual);
  const actual=JSON.parse(fs.readFileSync(path.join(folder,manual+'.cutstudio.json')));
  assert.deepEqual(actual.clips.map(c=>[c.id,c.start,c.duration,c.sourceIn]),expected.clips.map(c=>[c.id,c.start,c.duration,c.sourceIn]));
  assert.deepEqual(await decode(),mcp);
  const near=(frame,target)=>assert.ok(mcp.video.subarray(frame*3,frame*3+3).every((x,i)=>Math.abs(x-target[i])<18));
  assert.equal(mcp.video.length,24*3);near(0,[255,0,0]);near(11,[255,0,0]);near(12,[0,255,255]);near(23,[0,255,255]);
  assert.ok(mcp.audio.some(Boolean));
  assert.deepEqual(fs.readFileSync(file),before);assert.deepEqual(c.errors,[]);
  console.log('CUT-06 Mac Chrome native Inspector parity: save/reopen; exact 24 decoded frames, red-to-cyan at frame 12, and identical PCM audio.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
