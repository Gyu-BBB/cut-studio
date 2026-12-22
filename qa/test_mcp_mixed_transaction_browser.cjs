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
   const response=await fetch(c.info+'api/'+endpoint,{method:'POST',
    headers:{'X-Cut-Studio':'local','Content-Type':name?'application/octet-stream':'application/json',
      ...(name?{'X-Filename':name}:{})},body:name?body:JSON.stringify(body)});
   assert.ok(response.ok,await response.clone().text());return response.json();
  }
  const green=path.join(c.store,'synthetic-green.mp4'),red=path.join(c.store,'synthetic-red.mp4');
  for(const [color,file] of [['red',red],['lime',green]]){
   run(['-f','lavfi','-i','color='+color+':s=160x90:r=30:d=0.6','-an','-c:v','libx264','-threads','1','-pix_fmt','yuv420p',file]);
  }
  const a=(await post('assets',fs.readFileSync(red),path.basename(red))).asset;
  const b=(await post('assets',fs.readFileSync(green),path.basename(green))).asset;
  const clip=(id,asset,start,duration)=>({id,assetId:asset.id,trackId:'v1',kind:'video',start,duration,sourceIn:0});
  const project={id:'mixed-browser-qa',version:1,name:'MCP Mixed Browser QA',width:1280,height:720,fps:30,
   assets:[a,b],tracks:[{id:'v1',name:'Video',type:'visual'}],clips:[clip('picture',a,0,.6),clip('shorten',b,.6,.6),clip('omit',a,1.2,.3)]};
  await post('save',project);
  const projects=path.join(c.store,'projects'),source=path.join(projects,project.id+'.cutstudio.json');
  fs.chmodSync(projects,0o700);const original=fs.readFileSync(source);
  const plan={cuts:[{op:'trim',clip_id:'shorten',start_frame:24,end_frame_exclusive:36},{op:'delete',clip_id:'omit'}],
   properties:[{op:'position',clip_id:'picture',track_id:'v1',x_percent:25,y_percent:50},
    {op:'scale',clip_id:'picture',track_id:'v1',scale_percent:50},
    {op:'opacity',clip_id:'picture',track_id:'v1',opacity_percent:55}]};
  const result=JSON.parse(execFileSync(py,['-B','qa/test_mcp_approved_mixed_transaction.py','--browser-bridge',c.store,project.id,JSON.stringify(plan)],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'}));
  assert.equal(result.stepCount,5);
  const expected=JSON.parse(original);
  expected.id=result.projectId;
  Object.assign(expected.clips[0],{x:.25,y:.5,scale:.5,opacity:.55});
  Object.assign(expected.clips[1],{start:.8,duration:.4,sourceIn:.2});expected.clips.pop();
  assert.deepEqual(JSON.parse(fs.readFileSync(path.join(projects,result.projectId+'.cutstudio.json'))),expected);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),result.projectId);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===2);
  assert.equal(await p.$$('.tl-clip[data-clip-id=omit]').then(x=>x.length),0);
  await p.click('#project-export');
  await p.waitForFunction(()=>!document.querySelector('#export-link').hidden||
     document.querySelector('#project-status').dataset.state==='error',{timeout:30000});
  if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#export-status',n=>n.textContent));
  const out=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  const frames=JSON.parse(execFileSync('/opt/homebrew/bin/ffprobe',['-v','error','-select_streams','v:0',
    '-show_entries','stream=nb_frames','-of','json',out])).streams[0].nb_frames;
  assert.equal(Number(frames),36);
  const sample=(t,x)=>[...run(['-ss',String(t),'-i',out,'-frames:v','1','-vf','format=rgb24,crop=1:1:'+x+':360','-f','rawvideo','pipe:1'])];
  const picture=sample(.3,320),outer=sample(.3,1050),empty=sample(.7,640),tail=sample(1,640);
  assert.ok(picture[0]>120&&picture[0]<160&&picture[1]<10&&picture[2]<10,picture);
  assert.ok([...outer,...empty].every(x=>x<20)&&outer.length===3&&empty.length===3,[outer,empty]);
  assert.ok(tail[1]>232&&tail[0]<12&&tail[2]<12,tail);
  assert.deepEqual(fs.readFileSync(source),original);assert.deepEqual(c.errors,[]);
  console.log('PASS official MCP mixed transaction to isolated Chrome H.264: transformed early picture, trimmed black gap, retained green window, omitted tail and exact 36-frame output; original unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
