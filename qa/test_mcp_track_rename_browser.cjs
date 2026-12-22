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
  const project={id:'native-track-rename-proof',version:1,name:'MCP Track Rename Native QA',width:1280,height:720,fps:30,
   assets:[asset],tracks:[{id:'v1',name:'private-original-label',type:'visual',locked:true}],clips:[{id:'video',kind:'video',trackId:'v1',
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
  const label='메인 영상 🎬';
  const wire=execFileSync(py,['-B','qa/test_mcp_track_rename.py','--browser-bridge',c.store,project.id],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'});
  assert.ok(!wire.includes(label)&&!wire.includes('private-original-label'));
  const result=JSON.parse(wire);
  const read=id=>JSON.parse(fs.readFileSync(path.join(folder,id+'.cutstudio.json')));
  const expected=JSON.parse(before);expected.id=result.projectId;expected.tracks[0].name=label;
  assert.deepEqual(read(result.projectId),expected);
  async function save(){
   const done=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
   await p.click('#project-save');await done;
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
  const row='.tl-track[data-track-id=v1].is-locked .tl-track-name';
  assert.equal(await p.$eval(row,n=>n.textContent),label);
  const mcp=await decode();
  const manual='track-rename-control';
  await post('save',{...project,id:manual});await open(manual);
  await p.click('#manage-tracks');
  const input='[data-track-settings=v1] .track-rename';
  await p.$eval(input,(el,value)=>{el.value=value;el.dispatchEvent(new Event('change',{bubbles:true}));},label);
  await p.click('#tracks-close');await save();await open(manual);
  assert.equal(await p.$eval(row,n=>n.textContent),label);
  assert.deepEqual(read(manual),{...read(result.projectId),id:manual});
  assert.deepEqual(await decode(),mcp);
  assert.equal(mcp.video.length,33*3);assert.ok(mcp.audio.some(Boolean));
  assert.deepEqual(fs.readFileSync(file),before);assert.deepEqual(c.errors,[]);
  console.log('CUT-12 real Mac native inspector: renamed a locked track, unchanged settings, save/reopen, exact 33 decoded frames and PCM parity.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
