// macOS, from the checkout root: node qa/check_offline_workflows.cjs
const path=require('node:path');
const {spawnSync}=require('node:child_process');
const assert=require('node:assert/strict');
const parallel=process.argv.length===3&&process.argv[2]==='--parallel-seatbelt';
assert.ok(parallel||process.argv.length===2,'Usage: node qa/check_offline_workflows.cjs [--parallel-seatbelt]');
if(parallel)process.env.CUT_STUDIO_QA_PARALLEL_SEATBELT='1';
else delete process.env.CUT_STUDIO_QA_PARALLEL_SEATBELT;
process.env.CUT_STUDIO_QA_LOOPBACK_ONLY='1';
const {launch}=require('./test_audio_meter_browser.cjs');

(async()=>{
 const control=await launch({verifyNetworkGuard:true});
 try{assert.deepEqual(control.errors,[]);}
 finally{await control.cleanup();}
 console.log('QA-04 guard: external .invalid origin and different loopback port both intercepted and blocked');
 const checks=[
  ['edit, audio and MP4','benchmark_edit_workflow.cjs',{CUT_BENCH_REPEATS:'1'}],
  ['transparency and editable PSD','test_offline_transparent_psd_browser.cjs',{}],
  ['portable exchange and reopen','test_project_package_browser.cjs',{}]
 ];
 const summary=[];
 for(const [name,script,extras] of checks){
  const started=Date.now();
  const result=spawnSync(process.execPath,[path.join(__dirname,script)],{
   cwd:path.join(__dirname,'..'),env:{...process.env,...extras},stdio:'inherit',timeout:150000,
  });
  if(result.error)throw result.error;
  assert.equal(result.status,0,`QA-04 failed: ${name} (${result.signal||result.status})`);
  summary.push({name,elapsedMs:Date.now()-started});
 }
 console.log('QA-04 PASS '+JSON.stringify(summary));
})().catch(e=>{console.error(e);process.exitCode=1;});
