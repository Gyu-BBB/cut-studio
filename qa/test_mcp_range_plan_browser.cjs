const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFile}=require('node:child_process'),{promisify}=require('node:util');
const {launch}=require('./test_audio_meter_browser.cjs');
const run=promisify(execFile);
(async()=>{
 const cwd=path.resolve(__dirname,'..'), c=await launch(), p=c.page;
 const python=process.env.CUT_MCP_TEST_PYTHON||path.join(cwd,'.venv-mcp','bin','python');
 try{
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip[data-clip-id=c1]');
  const inventory=()=>Object.fromEntries(['projects','media','exports'].map(dir=>[dir,
    fs.readdirSync(path.join(c.store,dir)).sort().map(name=>{
      const {size,mtimeMs}=fs.statSync(path.join(c.store,dir,name));
      return {name,size,mtimeMs};
    })]));
  const before=inventory();
  const src=path.join(c.store,'projects','first-cut.cutstudio.json'), raw=fs.readFileSync(src), snapshot=JSON.parse(raw);
  const {stdout:rev}=await run(python,['-B','-c',
    'from pathlib import Path; from mcp_read_store import snapshot_revision; import json,sys; print(snapshot_revision(json.loads(Path(sys.argv[1]).read_bytes())))',src],{cwd});
  const args={project_id:snapshot.id,start_frame:1,end_frame_exclusive:2,preset:'mp4',expected_revision:rev.trim()};
  const {stdout}=await run(python,['-B','qa/test_mcp_range_plan.py','--browser-bridge',c.store,JSON.stringify(args)],{cwd});
  const out=JSON.parse(stdout);
  assert.equal(out.projectId,snapshot.id);
  assert.equal(out.revision,rev.trim());
  assert.deepEqual(out.range,{startFrame:1,endFrameExclusive:2,frameCount:1,duration:{numerator:1,denominator:snapshot.fps}});
  assert.equal(out.output.width,snapshot.width);
  assert.equal(out.potentialVisualClipCount,1);
  assert.equal(out.createdJob,false);
  assert.equal(out.readiness,'metadata_only');
  assert.deepEqual(inventory(),before);
  assert.deepEqual(fs.readFileSync(src),raw);
  assert.deepEqual(c.errors,[]);
  console.log('PASS real editor seed in isolated Mac Chrome + MCP one-frame plan; no file/export changes.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
