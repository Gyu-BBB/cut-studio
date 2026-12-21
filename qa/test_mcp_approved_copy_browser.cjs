const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFile}=require('node:child_process'),{promisify}=require('node:util');
const {launch}=require('./test_audio_meter_browser.cjs');
const run=promisify(execFile);
(async()=>{
 const cwd=path.resolve(__dirname,'..'), c=await launch(), p=c.page;
 const python=process.env.CUT_MCP_TEST_PYTHON||path.join(cwd,'.venv-mcp','bin','python');
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=c1]');
  const folder=path.join(c.store,'projects'), source=path.join(folder,'first-cut.cutstudio.json');
  const raw=fs.readFileSync(source), base=JSON.parse(raw);
  const {stdout:rev}=await run(python,['-B','-c',
    'from pathlib import Path; from mcp_read_store import snapshot_revision; import json,sys; print(snapshot_revision(json.loads(Path(sys.argv[1]).read_bytes())))',source],{cwd});
  const args={project_id:base.id,clip_id:'c1',at_frame:45,expected_revision:rev.trim()};
  const {stdout}=await run(python,['-B','qa/test_mcp_approved_copy.py','--browser-bridge',c.store,JSON.stringify(args)],{cwd});
  const {preview,copy}=JSON.parse(stdout), right=copy.changes[1], left=copy.changes[0];
  assert.equal(copy.sourceProjectId,base.id);
  assert.equal(copy.sourceRevision,args.expected_revision);
  assert.deepEqual(copy.before,preview.before);
  assert.deepEqual(copy.changes,[preview.changes[0],{...preview.changes[1],clipId:right.clipId}]);
  const native=path.join(folder,copy.projectId+'.cutstudio.json'), stored=JSON.parse(fs.readFileSync(native));
  assert.equal(stored.clips.length,base.clips.length+1);
  assert.deepEqual(stored.assets,base.assets);
  assert.deepEqual(stored.tracks,base.tracks);
  assert.deepEqual(fs.readFileSync(source),raw);
  assert.equal(stored.clips.find(x=>x.id===right.clipId).start*stored.fps,right.sequenceInFrame);
  assert.equal(stored.clips.find(x=>x.id===right.clipId).sourceIn*stored.fps,right.sourceInFrame);
  assert.equal(Math.round(stored.clips.find(x=>x.id==='c1').duration*stored.fps),left.sequenceOutFrame-left.sequenceInFrame);
  // Existing app entry point: select the native file from the actual project picker in Mac Chrome.
  async function open(id){
   const order=await p.evaluate(()=>fetch('/api/projects').then(r=>r.json()).then(r=>r.projects.map(x=>x.id)));
   const ix=order.indexOf(id);assert.ok(ix>=0,id);
   await p.click('#project-open');await p.waitForSelector('#open-overlay[open]');
   await p.$$eval('#project-list .project-open-item',(a,i)=>a[i].click(),ix);
   await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')===id&&!document.querySelector('#open-overlay').open,{timeout:6500},id);
  }
  await open(copy.projectId);
  await p.waitForSelector('.tl-clip[data-clip-id="'+right.clipId+'"][data-kind=video]');
  assert.equal(await p.$$eval('.tl-clip',els=>els.length),base.clips.length+1);
  await open(base.id);
  assert.equal(await p.$$eval('.tl-clip',els=>els.length),base.clips.length);
  assert.deepEqual(fs.readFileSync(source),raw);
  assert.deepEqual(c.errors,[]);
  console.log('PASS SDK scoped action atomically created native file; existing Mac Chrome project picker opened exact split and intact original.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
