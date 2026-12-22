const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=args=>execFileSync(ff,['-v','error','-nostdin',...args],{timeout:15000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  async function post(endpoint,body,name){
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',
    headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',
     ...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  }
  const img=run(['-f','lavfi','-i','color=red:s=320x180','-frames:v','1','-threads','1','-c:v','png','-f','image2pipe','pipe:1']);
  const audio=run(['-f','lavfi','-i','sine=frequency=750:sample_rate=48000:duration=1','-c:a','pcm_s16le','-f','wav','pipe:1']);
  const picture=(await post('assets',img,'synthetic-visual.png')).asset,tone=(await post('assets',audio,'synthetic-tone.wav')).asset;
  const video={id:'picture',assetId:picture.id,kind:'image',trackId:'v1',start:0,duration:1,sourceIn:0};
  const sound={id:'tone',assetId:tone.id,kind:'audio',trackId:'a1',start:0,duration:1,sourceIn:0};
  const project={id:'property-batch-qa',version:1,name:'MCP Property Browser QA',width:1280,height:720,fps:30,
   clips:[video,sound],assets:[picture,tone],tracks:[{id:'v1',name:'Video',type:'visual'},{id:'a1',name:'Audio',type:'audio'}]};
  await post('save',project);
  const projects=path.join(c.store,'projects'),original=path.join(projects,project.id+'.cutstudio.json');
  fs.chmodSync(projects,0o700);const before=fs.readFileSync(original);
  const v={clip_id:'picture',track_id:'v1'},a={clip_id:'tone',track_id:'a1'};
  const edits=[{...v,op:'position',x_percent:25,y_percent:50},{...v,op:'scale',scale_percent:50},
   {...a,op:'audio_fades',fade_in_frames:9,fade_out_frames:6},{...v,op:'rotation',rotation_degrees:20},
   {...a,op:'volume',volume_percent:60},{...v,op:'opacity',opacity_percent:55}];
  const result=JSON.parse(execFileSync(py,['-B','qa/test_mcp_approved_property_batch.py','--browser-bridge',c.store,project.id,JSON.stringify(edits)],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'}));
  const out=path.join(projects,result.projectId+'.cutstudio.json');
  const expected=JSON.parse(before);
  expected.id=result.projectId;
  Object.assign(expected.clips[0],{x:.25,y:.5,scale:.5,rotation:20,opacity:.55});
  Object.assign(expected.clips[1],{audioFadeIn:.3,audioFadeOut:.2,volume:.6});
  assert.deepEqual(JSON.parse(fs.readFileSync(out)),expected);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),result.projectId);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  await p.click('#project-export');
  await p.waitForFunction(()=>!document.querySelector('#export-link').hidden||
    document.querySelector('#project-status').dataset.state==='error',{timeout:30000});
  if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#export-status',n=>n.textContent));
  const mp4=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  const pixel=x=>[...run(['-ss','0.5','-i',mp4,'-frames:v','1','-vf','format=rgb24,crop=1:1:'+x+':360','-f','rawvideo','pipe:1'])];
  const at= pixel(320), away=pixel(1000);
  assert.ok(at[0]>115&&at[0]<160&&at[1]<18&&at[2]<18,at);
  assert.ok(away.every(x=>x<18),away);
  const pcm=run(['-i',mp4,'-vn','-ar','48000','-ac','1','-f','s16le','pipe:1']);
  const rms=(start,end)=>{
   let sum=0;for(let i=start;i<end;i++){const x=pcm.readInt16LE(i*2);sum+=x*x;}
   return Math.sqrt(sum/(end-start));
  };
  assert.ok(Math.abs(rms(20000,25000)-(4096 * .6 / 2))<150,rms(20000,25000));
  assert.ok(rms(800,2200)<rms(20000,25000)*.35);
  assert.ok(rms(45500,46900)<rms(20000,25000)*.45);
  assert.deepEqual(fs.readFileSync(original),before);
  assert.deepEqual(c.errors,[]);
  console.log('PASS official MCP six-step mixed copy reopened in Mac Chrome: decoded H.264 shifted/scaled opacity and PCM tapered both ends; source unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
