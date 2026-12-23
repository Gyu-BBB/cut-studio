const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const py=process.env.CUT_STUDIO_MCP_QA_PYTHON||'python3';
const base=fs.readFileSync(path.join(__dirname,'premiere_preset_diagnostic_synthetic.prfpset'),'utf8');
const inputs=[base,base.replaceAll('AE.ADBE Motion','Unknown PRIVATE-SYNTHETIC-FX'),
    base.replaceAll('VideoFilterComponent','AudioFilterComponent'),base.replace('Version="9" ObjectID="7"','Version="8" ObjectID="7"')];
(async()=>{
 const c=await launch(),p=c.page;
 try{
  for(const d of ['projects'])fs.chmodSync(path.join(c.store,d),0o700);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.click('#project-save');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const db=()=>Object.fromEntries(fs.readdirSync(path.join(c.store,'projects')).map(f=>[f,fs.readFileSync(path.join(c.store,'projects',f),'utf8')]));
  const before=db(),media=fs.readdirSync(path.join(c.store,'media')).sort();
  const reqs=[];p.on('request',r=>reqs.push(r.url()));
  await p.click('#prfpset-open');
  const native=[];
  for(let i=0;i<inputs.length;i++){
   const file=path.join(c.store,'synthetic-'+i+'.prfpset');fs.writeFileSync(file,inputs[i]);
   await p.$('#prfpset-file').then(n=>n.uploadFile(file));
   await p.waitForSelector('#prfpset-report .prfpset-diagnostic');
   const data=await p.$eval('#prfpset-report .prfpset-diagnostic',n=>({row:JSON.parse(n.dataset.diagnostic),text:n.textContent}));
   assert.match(data.text,/단위 미검증/);native.push(data.row);
   assert.equal(await p.$$('#prfpset-dialog button').then(n=>n.length),1);
  }
  const rejected=path.join(c.store,'bad.prfpset');fs.writeFileSync(rejected,base.replace('<PremiereData','<!DOCTYPE PremiereData><PremiereData'));
  await p.$('#prfpset-file').then(n=>n.uploadFile(rejected));
  await p.waitForFunction(()=>document.querySelector('#prfpset-status').textContent.includes('지원하지 않는'));
  assert.equal(await p.$('#prfpset-report .prfpset-diagnostic'),null);
  assert.deepEqual(reqs,[]);
  const result=JSON.parse(execFileSync(py,['-B','-m','qa.test_mcp_premiere_preset_diagnostic','--browser',c.store],
   {input:'',encoding:'utf8',env:{...process.env,PYTHONPATH:'.:qa'},timeout:30000}));
  assert.deepEqual(native,result);
  assert.deepEqual(db(),before);assert.deepEqual(fs.readdirSync(path.join(c.store,'media')).sort(),media);
  assert.deepEqual(c.errors,[]);
  console.log('PST-03 actual Mac native file picker and official MCP counts match across known, other, unsupported kind, unsupported parameter; no requests, no project/media changes.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
