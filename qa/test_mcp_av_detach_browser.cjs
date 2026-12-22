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
  const project={id:'native-av-detach-proof',version:1,name:'MCP Audio Detach Native QA',width:1280,height:720,fps:30,
   assets:[asset],tracks:[{id:'a-existing',name:'Existing audio',type:'audio'},{id:'v1',name:'Visual',type:'visual',audioGainDb:-6,audioSolo:true}],clips:[{id:'video',kind:'video',trackId:'v1',
    assetId:asset.id,start:.2,duration:1.1,sourceIn:.4,volume:.8}]};
  await post('save',project);
  const folder=path.join(c.store,'projects'),file=path.join(folder,project.id+'.cutstudio.json');
  fs.chmodSync(folder,0o700);const before=fs.readFileSync(file);
  async function open(id){
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=video]',{visible:true});
  }
  const wire=execFileSync(py,['-B','qa/test_mcp_av_detach.py','--browser-bridge',c.store,project.id],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf8'});
  assert.ok(!wire.includes(asset.id));
  const reply=JSON.parse(wire);
  const read=id=>JSON.parse(fs.readFileSync(path.join(folder,id+'.cutstudio.json')));
  async function save(){
   const response=p.waitForResponse(r=>r.ok()&&r.request().method()==='POST'&&r.url().endsWith('/api/save'));
   await p.click('#project-save');await response;
  }
  async function decode(){
   const prev=await p.$eval('#export-link',e=>e.getAttribute('href'));
   await p.click('#project-export');
   await p.waitForFunction(old=>{const e=document.querySelector('#export-link');return !e.hidden&&e.getAttribute('href')!==old;},{timeout:24000},prev);
   const out=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
   return {video:run(['-i',out,'-map','0:v:0','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','pipe:1']),
           audio:run(['-i',out,'-map','0:a:0','-f','s16le','pipe:1'])};
  }
  function describe(doc){
   const [video,audio]=doc.clips;
   const track=doc.tracks.find(t=>t.id===audio.trackId);
   assert.equal(video.audioDetached,true);assert.equal(audio.audioFromVideo,true);
   assert.equal(audio.avOriginId,video.id);assert.equal(audio.avPeerId,video.id);assert.equal(video.avPeerId,audio.id);
   assert.equal(audio.assetId,video.assetId);
   const geom=x=>[x.start,x.duration,x.sourceIn,x.volume];
   assert.deepEqual(geom(video),geom(audio));
   return [geom(video),doc.tracks.indexOf(track),track.name,Boolean(track.muted),track.audioGainDb,track.audioSolo];
  }
  await open(reply.projectId);await save();await open(reply.projectId);
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-av-linked=true]').length===2);
  const mcp=await decode(),fromMcp=read(reply.projectId);
  assert.deepEqual(describe(fromMcp),[[.2,1.1,.4,.8],1,'분리 오디오',false,-6,true]);
  await open(project.id);
  const baseline=await decode();
  assert.deepEqual(mcp,baseline); // PCM identity also excludes unintended double audio.
  const native='native-av-detach-control';
  await post('save',{...project,id:native});await open(native);
  await p.$eval('.tl-clip[data-clip-id=video]',e=>e.focus());await p.keyboard.press('Enter');
  await p.click('#av-detach');
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip[data-av-linked=true]').length===2);
  await save();await open(native);
  assert.deepEqual(describe(read(native)),describe(fromMcp));
  assert.deepEqual(await decode(),mcp);
  assert.equal(mcp.video.length,39*3);assert.ok(mcp.audio.some(Boolean));
  assert.deepEqual(fs.readFileSync(file),before);assert.deepEqual(c.errors,[]);
  console.log('CUT-20 Mac Chrome native Audio Detach parity: reciprocal linked windows after save/reopen; 39 decoded frames and PCM exactly match native and unsplit source.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
