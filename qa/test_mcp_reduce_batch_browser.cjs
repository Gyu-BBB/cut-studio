const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',probe=process.env.FFPROBE||'/opt/homebrew/bin/ffprobe';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  async function post(endpoint,body,name){
   const r=await fetch(c.info+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const src=path.join(c.store,'source.mp4'),red=[208,24,24],green=[24,208,24],raw=Buffer.alloc(64*36*3*30);
  for(let n=0;n<raw.length;n+=3)raw.set(n/(64*36*3)<15?red:green,n);
  execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgb24','-video_size','64x36','-framerate','30','-i','-',
    '-an','-c:v','libx264','-pix_fmt','yuv420p',src],{input:raw});
  const asset=(await post('api/assets',fs.readFileSync(src),'source.mp4')).asset;
  const clip=(id,start,sourceIn,duration)=>({id,kind:'video',assetId:asset.id,trackId:'v1',start,sourceIn,duration});
  const project={id:'reduce-copy-browser',version:1,name:'MCP Reduce Browser QA',width:1280,height:720,fps:30,
   tracks:[{id:'v1',name:'Visual',type:'visual'}],assets:[asset],clips:[clip('shorten',0,0,1),clip('omit',1,0,.5)]};
  await post('api/save',project);
  const projects=path.join(c.store,'projects'),file=path.join(projects,project.id+'.cutstudio.json');
  fs.chmodSync(projects,0o700);
  const original=fs.readFileSync(file);
  const edits=[{op:'trim',clip_id:'shorten',start_frame:15,end_frame_exclusive:30},{op:'delete',clip_id:'omit'}];
  const result=JSON.parse(execFileSync(py,['-B','qa/test_mcp_approved_reduce_batch_copy.py','--browser-bridge',
    c.store,project.id,JSON.stringify(edits)],{env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'}));
  assert.equal(result.plannedClipCount,1);
  assert.equal(result.plannedDurationFrames,30);
  assert.deepEqual(fs.readFileSync(file),original);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),result.projectId);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForSelector('.tl-clip[data-clip-id=shorten]',{visible:true});
  assert.equal(await p.$$('.tl-clip[data-clip-id=omit]').then(x=>x.length),0);
  await p.click('#project-export');
  await p.waitForFunction(()=>!document.querySelector('#export-link').hidden||
    document.querySelector('#project-status').dataset.state==='error',{timeout:30000});
  if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#export-status',n=>n.textContent));
  const out=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  const stream=JSON.parse(execFileSync(probe,['-v','error','-select_streams','v:0','-show_streams','-of','json',out])).streams[0];
  assert.equal(stream.codec_name,'h264');assert.equal(Number(stream.nb_frames),30);
  function rgb(at){
   return [...execFileSync(ff,['-v','error','-ss',String(at),'-i',out,'-frames:v','1',
     '-vf','format=rgb24,crop=1:1:640:360','-f','rawvideo','-'])];
  }
  const black=rgb(.24),visible=rgb(.74);
  assert.equal(black.length,3);assert.ok(black.every(x=>x<28),JSON.stringify(black));
  assert.equal(visible.length,3);assert.ok(visible.every((x,i)=>Math.abs(x-green[i])<18),JSON.stringify(visible));
  assert.deepEqual(fs.readFileSync(file),original);
  assert.deepEqual(c.errors,[]);
  console.log('PASS official MCP to native Chrome H.264: private copy shows one retained clip, 30 decoded frames, black then exact retained green source; original remains byte-identical.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
