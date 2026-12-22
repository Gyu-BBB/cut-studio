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
  const post=async(endpoint,body,name)=>{
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const first=path.join(c.store,'private-first-origin.mp4'),second=path.join(c.store,'private-second-origin.mp4');
  run(['-f','lavfi','-i','color=red:s=160x90:r=30:d=0.5','-f','lavfi','-i','color=cyan:s=160x90:r=30:d=0.5',
   '-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]','-map','[v]','-an','-c:v','libx264','-threads','1','-pix_fmt','yuv420p',first]);
  run(['-f','lavfi','-i','color=lime:s=160x90:r=30:d=0.5','-an','-c:v','libx264','-threads','1','-pix_fmt','yuv420p',second]);
  const a=(await post('assets',fs.readFileSync(first),path.basename(first))).asset;
  const b=(await post('assets',fs.readFileSync(second),path.basename(second))).asset;
  assert.deepEqual([a.reverseSource.frames,b.reverseSource.frames],[30,15]);
  const project={id:'shot-assembly-qa',version:1,name:'MCP Shot Assembly QA',width:1280,height:720,fps:30,
   assets:[a,b],tracks:[{id:'v1',name:'Visual',type:'visual'}],clips:[]};
  await post('save',project);
  const projects=path.join(c.store,'projects'),file=path.join(projects,project.id+'.cutstudio.json');
  fs.chmodSync(projects,0o700);const original=fs.readFileSync(file);
  const shots=[{source_slot:1,source_in_frame:15,source_out_frame_exclusive:21},
   {source_slot:2,source_in_frame:3,source_out_frame_exclusive:9},
   {source_slot:1,source_in_frame:0,source_out_frame_exclusive:6}];
  const wire=execFileSync(py,['-B','qa/test_mcp_shot_assembly.py','--browser-bridge',c.store,project.id,JSON.stringify(shots)],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'});
  for(const value of [a.id,b.id,path.basename(first),path.basename(second),c.store]){
   assert.ok(!wire.includes(value),value);
  }
  const result=JSON.parse(wire);
  assert.equal(result.timelineOutFrameExclusive,21);
  const actual=JSON.parse(fs.readFileSync(path.join(projects,result.projectId+'.cutstudio.json')));
  assert.deepEqual(actual.clips.map(c=>[c.assetId,c.start,c.sourceIn,c.duration]),
    [[a.id,.1,.5,.2],[b.id,.3,.1,.2],[a.id,.5,0,.2]]);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),result.projectId);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForFunction(()=>document.querySelectorAll('.tl-clip').length===3);
  await p.click('#project-export');
  await p.waitForFunction(()=>!document.querySelector('#export-link').hidden||
    document.querySelector('#project-status').dataset.state==='error',{timeout:25000});
  if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#export-status',n=>n.textContent));
  const output=path.join(c.store,'exports',await p.$eval('#export-link',n=>n.download));
  const pixels=run(['-i',output,'-map','0:v:0','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','pipe:1']);
  assert.equal(pixels.length,21*3);
  const expected=[[0,0,0],[0,255,255],[0,255,0],[255,0,0]];
  for(const [n,k] of [[0,0],[2,0],[3,1],[8,1],[9,2],[14,2],[15,3],[20,3]]){
   const color=pixels.subarray(n*3,n*3+3);
   assert.ok(color.every((x,i)=>Math.abs(x-expected[k][i])<14),[n,...color]);
  }
  assert.deepEqual(fs.readFileSync(file),original);assert.deepEqual(c.errors,[]);
  console.log('PASS official MCP assembled fresh three-shot native project, then Mac Chrome decoded exactly 21 frames and cyan/green/red boundaries; old empty project unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
