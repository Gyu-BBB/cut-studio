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
  const source=path.join(c.store,'private-synthetic-ripple-trim.mp4');
  run(['-f','lavfi','-i','color=red:s=160x90:r=30:d=0.8','-f','lavfi','-i','color=cyan:s=160x90:r=30:d=1.7',
   '-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]','-map','[v]','-threads','1','-c:v','libx264','-pix_fmt','yuv420p',source]);
  const tone=path.join(c.store,'owned-synthetic-sync-tone.wav');
  run(['-f','lavfi','-i','sine=frequency=770:sample_rate=48000:duration=0.4','-c:a','pcm_s16le',tone]);
  async function post(endpoint,body,file){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},
    body:file?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const asset=(await post('assets',fs.readFileSync(source),path.basename(source))).asset;
  assert.deepEqual(asset.reverseSource,{fps:30,frames:75});
  const audio=(await post('assets',fs.readFileSync(tone),path.basename(tone))).asset;
  const project={id:'native-sync-ripple-proof',version:1,name:'MCP Ripple Trim QA',width:1280,height:720,fps:30,
   assets:[asset,audio],tracks:[{id:'v1',name:'Visual',type:'visual'},{id:'a1',name:'Audio',type:'audio'}],clips:['lead','remove','tail'].map((id,i)=>({
    id,kind:'video',trackId:'v1',assetId:asset.id,start:i*.4,duration:.4,sourceIn:i*.4}))};
  project.clips.push({id:'sound',kind:'audio',trackId:'a1',assetId:audio.id,start:.8,duration:.4,sourceIn:0});
  await post('save',project);
  const folder=path.join(c.store,'projects'),file=path.join(folder,project.id+'.cutstudio.json');
  fs.chmodSync(folder,0o700);
  async function open(id){
   await p.goto(c.info,{waitUntil:'networkidle0'});
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),id);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForSelector('.tl-clip[data-clip-id=lead]',{visible:true});
  }
  async function enableSync(){
   await p.click('#manage-tracks');
   await p.click('[data-track-settings=a1] .track-sync-toggle');
   await p.click('#tracks-close');
   await save();
  }
  await open(project.id);
  await enableSync();
  await open(project.id);
  await p.click('#manage-tracks');
  assert.ok(await p.$eval('[data-track-settings=a1] .track-sync-toggle',n=>n.checked));
  await p.click('#tracks-close');
  const before=fs.readFileSync(file);
  const wire=execFileSync(py,['-B','qa/test_mcp_sync_ripple.py','--browser-bridge',c.store,project.id],
   {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'});
  assert.ok(!wire.includes(asset.id));
  const result=JSON.parse(wire);
  const copyPath=path.join(folder,result.projectId+'.cutstudio.json');
  const expected=JSON.parse(before);expected.id=result.projectId;
  expected.clips[1].duration=.2;expected.clips[2].start=.6;expected.clips[3].start=.6;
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
  assert.ok(await p.$('.tl-clip[data-clip-id=remove]'));
  assert.equal(JSON.parse(fs.readFileSync(copyPath)).clips[1].duration,.2);
  const mcp=await decode();
  const manual='native-ripple-control';
  await post('save',{...project,id:manual});await open(manual);
  await enableSync();
  await p.click('#ripple-trim');
  const zoom=await p.$eval('#timeline-zoom',n=>Number(n.value));
  const target='.tl-clip[data-clip-id=remove] .tl-edge.end';
  const handle=await p.$eval(target,e=>{const r=e.getBoundingClientRect();return [r.left+r.width/2,r.top+r.height/2];});
  await p.keyboard.down('Shift');
  await p.mouse.move(...handle);await p.mouse.down();
  await p.mouse.move(handle[0]-6*zoom/30,handle[1],{steps:8});
  await p.mouse.up();await p.keyboard.up('Shift');
  await p.waitForFunction((z)=>Math.abs(parseFloat(document.querySelector('.tl-clip[data-clip-id=tail]').style.left)/z-.6)<.0002,{},zoom);
  await save();await open(manual);
  const actual=JSON.parse(fs.readFileSync(path.join(folder,manual+'.cutstudio.json')));
  assert.deepEqual(actual.clips.map(c=>[c.id,c.start,c.duration,c.sourceIn]),expected.clips.map(c=>[c.id,c.start,c.duration,c.sourceIn]));
  assert.deepEqual(await decode(),mcp);
  const near=(frame,target)=>assert.ok(mcp.video.subarray(frame*3,frame*3+3).every((x,i)=>Math.abs(x-target[i])<18));
  assert.equal(mcp.video.length,30*3);near(0,[255,0,0]);near(17,[255,0,0]);near(18,[0,255,255]);near(29,[0,255,255]);
  const peak=(a,b)=>{
   let max=0;
   for(let i=a;i<b;i++)max=Math.max(max,Math.abs(mcp.audio.readInt16LE(i*4)));
   return max;
  };
  assert.ok(peak(0,27800)<10,peak(0,27800)); // allow only AAC edge near frame 18
  assert.ok(peak(29500,31000)>500,peak(29500,31000));
  assert.equal(actual.tracks[1].syncRipple,true);
  assert.deepEqual(fs.readFileSync(file),before);assert.deepEqual(c.errors,[]);
  console.log('CUT-08 Mac Chrome native toggle and sync ripple pointer drag parity: save/reopen; exact 30 decoded frames, red-to-cyan at frame 18, and identical PCM audio.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
