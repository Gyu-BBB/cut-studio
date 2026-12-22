const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const run=args=>execFileSync(ff,['-v','error','-nostdin',...args],{timeout:12000});
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const file=path.join(c.store,'synthetic-marks-source.mp4');
  run(['-f','lavfi','-i','color=red:s=160x90:r=30:d=0.4','-f','lavfi','-i','color=cyan:s=160x90:r=30:d=0.4',
    '-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0[v]','-map','[v]','-an','-threads','1','-c:v','libx264','-pix_fmt','yuv420p',file]);
  const post=async(endpoint,body,name)=>{
   const r=await fetch(c.info+'api/'+endpoint,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':name?'application/octet-stream':'application/json',...(name?{'X-Filename':name}:{})},
    body:name?body:JSON.stringify(body)});
   assert.ok(r.ok,await r.clone().text());return r.json();
  };
  const asset=(await post('assets',fs.readFileSync(file),path.basename(file))).asset;
  const name='private-synthetic-mark-label';
  const project={id:'native-mark-range-proof',version:1,name:'MCP Export Marks QA',width:1280,height:720,fps:30,
   assets:[asset],tracks:[{id:'v1',name:'Video',type:'visual'}],
   clips:[{id:'main',trackId:'v1',kind:'video',assetId:asset.id,start:0,duration:.8,sourceIn:0}],
   markers:[{id:'mark-one',name,time:1/30}],exportRange:{in:1/30,out:2/30}};
  await post('save',project);
  const folder=path.join(c.store,'projects'),source=path.join(folder,project.id+'.cutstudio.json');
  fs.chmodSync(folder,0o700);
  const before=fs.readFileSync(source);
  const wire=execFileSync(py,['-B','qa/test_mcp_export_range_marks.py','--browser-bridge',c.store,project.id,'10','18'],
    {env:{...process.env,PYTHONPATH:'.:qa'},encoding:'utf-8'});
  for(const value of [name,'mark-one',c.store,asset.id])assert.ok(!wire.includes(value),value);
  const result=JSON.parse(wire);const copied=JSON.parse(fs.readFileSync(path.join(folder,result.projectId+'.cutstudio.json')));
  assert.deepEqual(copied.markers,JSON.parse(before).markers);
  assert.deepEqual(copied.exportRange,{in:10/30,out:18/30});
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),result.projectId);
  await p.reload({waitUntil:'networkidle0'});
  await p.waitForSelector('.tl-clip[data-clip-id=main]',{visible:true});
  await p.click('#sequence-marks');
  await p.waitForSelector('#marks-dialog[open]');
  const marks=await p.evaluate(()=>['in','out'].map(k=>document.querySelector('#range-'+k+'-value').textContent));
  assert.deepEqual(marks,['00:00:10','00:00:18']);
  assert.equal(await p.$eval('#marks-list input',e=>e.value),name);
  await p.click('#range-export');
  await p.waitForFunction(()=>!document.querySelector('#export-link').hidden||
   document.querySelector('#project-status').dataset.state==='error',{timeout:24000});
  if(await p.$eval('#export-link',n=>n.hidden))throw Error(await p.$eval('#export-status',n=>n.textContent));
  const out=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const rgb=run(['-i',out,'-map','0:v:0','-vf','scale=1:1','-pix_fmt','rgb24','-f','rawvideo','pipe:1']);
  assert.equal(rgb.length,8*3);
  for(let n=0;n<8;n++){
   const color=rgb.subarray(n*3,n*3+3),expected=n<2?[255,0,0]:[0,255,255];
   assert.ok(color.every((x,i)=>Math.abs(x-expected[i])<16),[n,...color]);
  }
  assert.deepEqual(fs.readFileSync(source),before);
  assert.deepEqual(c.errors,[]);
  console.log('PASS pinned MCP set native In/Out in new copy, Chrome reopened [10,18) and decoded exactly 8 frames with cut at relative frame 2; named markers and old project unchanged.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
