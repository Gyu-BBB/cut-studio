'use strict';
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',fp=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
function ffread(args){return execFileSync(ff,['-v','error','-threads','1',...args],{maxBuffer:500000,timeout:12000});}
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 assert.ok(process.env.CUT_STUDIO_MCP_PYTHON,'Set CUT_STUDIO_MCP_PYTHON to the official MCP environment.');
 const c=await launch(),p=c.page;
 try{
  const dirs=path.join(c.store,'projects');fs.chmodSync(dirs,0o700);
  const source=path.join(c.store,'fade-source.mp4');
  execFileSync(ff,['-v','error','-f','lavfi','-i','color=c=red:s=640x360:r=30:d=1.2',
   '-f','lavfi','-i','sine=f=661:r=48000:d=1.2','-map','0:v:0','-map','1:a:0','-c:v','libx264','-preset','ultrafast',
   '-c:a','aac','-pix_fmt','yuv420p','-threads','1','-shortest',source],{timeout:10000});
  const assetBytes=fs.readFileSync(source);
  const post=async(endpoint,body,name)=>{
   const r=await fetch(c.info+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',
    ...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const {asset}=await post('api/assets',assetBytes,'fade-source.mp4');
  const project={id:'picture-fade',name:'PRIVATE_SYNTHETIC_PICTURE_FADE',version:1,width:1280,height:720,fps:30,
   tracks:[{id:'v1',name:'Picture',type:'visual'}],assets:[asset],
   clips:[{id:'target',trackId:'v1',kind:'video',assetId:asset.id,start:0,duration:.6,sourceIn:0,
    opacity:1,fadeIn:.03,fadeOut:.06,audioFadeIn:0,audioFadeOut:0}]};
  const {project:initial}=await post('api/save',project);
  const savedId=id=>path.join(dirs,id+'.cutstudio.json');
  const unchanged=fs.readFileSync(savedId(project.id));
  const reply=JSON.parse(execFileSync(process.env.CUT_STUDIO_MCP_PYTHON,['-B',path.join(__dirname,'test_mcp_approved_video_fades_copy.py'),c.store,project.id],
   {cwd:path.join(__dirname,'..'),env:{...process.env,PYTHONPATH:path.join(__dirname,'..')+':'+__dirname},timeout:22000,encoding:'utf8'}));
  const restored=JSON.parse(fs.readFileSync(savedId(reply.projectId),'utf8'));
  assert.deepEqual(restored,{...initial,id:reply.projectId,clips:[{...initial.clips[0],fadeIn:.2,fadeOut:.2}]});
  await post('api/save',{...initial,id:'picture-fade-manual',name:'Manual fade inspector'});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(()=>localStorage.setItem('cutStudioLast','picture-fade-manual'));
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelector('#project-name').value==='Manual fade inspector');
  await p.$eval('.tl-clip',e=>e.focus());await p.keyboard.press('Enter');
  for(const field of ['fadeIn','fadeOut']){
   const q='[data-clip-field='+field+']';
   await p.waitForSelector(q,{visible:true});
   await p.$eval(q,e=>{e.value='0.2';e.dispatchEvent(new Event('change',{bubbles:true}));});
  }
  const saved=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.ok());
  await p.click('#project-save');await saved;
  const manual=JSON.parse(fs.readFileSync(savedId('picture-fade-manual'),'utf8'));
  assert.deepEqual(manual,{...restored,id:'picture-fade-manual',name:'Manual fade inspector'});
  const render=async(snapshot)=>{
   const job=await post('api/render', {...snapshot,exportFormat:'prores4444Alpha'});
   const stop=Date.now()+20000;
   while(Date.now()<stop){
    const s=await (await fetch(c.info+'api/render/'+job.id)).json();
    if(s.state==='complete')return path.join(c.store,'exports',s.filename);
    assert.notEqual(s.state,'error',JSON.stringify(s));
    await new Promise(r=>setTimeout(r,40));
   }
   throw Error('Native render not completed');
  };
  const sdk=await render(restored),gui=await render(manual);
  const getFrames=file=>ffread(['-i',file,'-an','-c:v','rawvideo','-pix_fmt','rgba64le','-threads','1','-f','framehash','pipe:1']);
  const frameHashes=getFrames(sdk);
  assert.deepEqual(frameHashes,getFrames(gui));
  assert.equal(frameHashes.toString().split('\n').filter(x=>x&&!x.startsWith('#')).length,18);
  const pcm=file=>ffread(['-i',file,'-vn','-f','s24le','pipe:1']);
  const wave=pcm(sdk);assert.equal(wave.length,18*1600*6);assert.deepEqual(wave,pcm(gui));assert.ok(wave.some(v=>v));
  const raw=ffread(['-i',sdk,'-vf','alphaextract,format=gray16le,crop=2:2:640:360','-threads','1','-an','-f','rawvideo','pipe:1']);
  const observed=Array.from({length:18},(_,i)=>raw.readUInt16LE(i*8));
  const wanted=Array.from({length:18},(_,i)=>Math.min(1,i/6,(18-i)/6)*65535);
  for(let i=0;i<18;i++)assert.ok(Math.abs(observed[i]-wanted[i])<=510,{i,wanted:wanted[i],observed:observed[i],all:observed});
  assert.ok(observed[0]<=257&&observed[6]>65000&&observed[12]>65000&&observed[17]>10000);
  const streams=JSON.parse(execFileSync(fp,['-v','error','-show_streams','-of','json',sdk])).streams;
  assert.deepEqual(streams.map(s=>s.codec_name),['prores','pcm_s24le']);
  assert.deepEqual(fs.readFileSync(source),assetBytes);
  assert.deepEqual(fs.readFileSync(savedId(project.id)),unchanged);
  assert.deepEqual(c.errors,[]);
  console.log('Mac Chrome manual fades vs approved SDK: 18 RGBA64 frame hashes identical, 28,800 stereo PCM samples identical, measured exact 6-frame fade-in/out alpha sequence.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
