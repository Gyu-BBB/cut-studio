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
  const source=path.join(c.store,'owned-prj03-source.mp4');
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
  const project={id:'native-draft-restore-proof',version:1,name:'Saved PRJ-03 original',width:1280,height:720,fps:30,
   assets:[asset],tracks:[{id:'v1',name:'Visual',type:'visual'}],clips:[{id:'video',kind:'video',trackId:'v1',
    assetId:asset.id,start:0,duration:1.1,sourceIn:0}]};
  await post('save',project);
  const folder=path.join(c.store,'projects'),file=path.join(folder,project.id+'.cutstudio.json');
  fs.chmodSync(folder,0o700);const before=fs.readFileSync(file);
  async function open(id){
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=video]',{visible:true});
  }
  const writer='a'.repeat(32),label='PRJ-03 owned autosave';
  const draft=structuredClone(JSON.parse(before));draft.name=label;
  Object.assign(draft.clips[0],{start:.2,sourceIn:.4,duration:.8});
  const {draft:record}=await post('recovery',{writer,project:draft});
  const slot=record.id,recovery=path.join(c.store,'recovery'),draftFile=path.join(recovery,slot+'.json');
  fs.chmodSync(recovery,0o700);fs.chmodSync(draftFile,0o600);
  const draftBytes=fs.readFileSync(draftFile);
  const wire=execFileSync(py,['-B','qa/test_mcp_native_recovery.py','--browser-bridge',c.store,project.id,slot],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8'});
  for(const privateValue of [slot,label,asset.id,c.store])assert.ok(!wire.includes(privateValue));
  const result=JSON.parse(wire);
  const read=id=>JSON.parse(fs.readFileSync(path.join(folder,id+'.cutstudio.json')));
  assert.deepEqual(read(result.projectId),{...JSON.parse(draftBytes).project,id:result.projectId,name:label+' (복구본)'});
  async function save(){
   const done=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
   await p.click('#project-save');await done;
   return p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  }
  async function decoded(){
   const prev=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:24000},prev);
   const out=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   return {video:run(['-i',out,'-map','0:v:0','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','pipe:1']),
           audio:run(['-i',out,'-map','0:a:0','-f','s16le','pipe:1'])};
  }
  await open(result.projectId);await save();await open(result.projectId);
  const mcp=await decoded();
  await p.click('#project-open');
  const recover=await p.waitForFunction(name=>[...document.querySelectorAll('#recovery-list .recovery-row')]
      .find(row=>row.querySelector('strong')?.textContent===name)?.querySelector('.recover-copy'),{},label);
  await recover.asElement().click();await p.waitForSelector('#open-overlay[open]',{hidden:true});
  const native=await save();
  assert.notEqual(native,project.id);assert.notEqual(native,result.projectId);
  await open(native);
  assert.deepEqual(read(native),{...read(result.projectId),id:native});
  assert.deepEqual(await decoded(),mcp);
  const near=(n,rgb)=>assert.ok(mcp.video.subarray(n*3,n*3+3).every((x,i)=>Math.abs(x-rgb[i])<18));
  assert.equal(mcp.video.length,30*3);
  near(5,[0,0,0]);near(6,[255,0,0]);near(17,[255,0,0]);near(18,[0,255,255]);
  assert.ok(mcp.audio.some(Boolean));
  assert.deepEqual(fs.readFileSync(file),before);assert.deepEqual(fs.readFileSync(draftFile),draftBytes);
  assert.deepEqual(c.errors,[]);
  console.log('PRJ-03 real Mac native recovery button: same reopened timeline and 30 decoded H.264 frames/PCM, original and autosave untouched.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
