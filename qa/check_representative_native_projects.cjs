'use strict';
// The existing case drivers use real app controls and independent native
// FFmpeg readback. Run them serially: each owns short-lived Chrome/stores.
const {spawnSync}=require('node:child_process');
const path=require('node:path');
const cases=[
 ['Multitrack timeline, editable title and PCM','test_representative_package_browser.cjs',180000],
 ['Layered RGB16 artwork and verified original','test_rgb16_project_package_browser.cjs',120000],
 ['HDR10 source-safe master cut','test_hdr10_project_package_browser.cjs',150000],
];
for(const [label,entry,timeout] of cases){
 console.log('\n'+label);
 const run=spawnSync(process.execPath,[path.join(__dirname,entry)],{
  cwd:path.dirname(__dirname),stdio:'inherit',timeout,
  env:{...process.env,CUT_STUDIO_QA_LOOPBACK_ONLY:'1',CUT_STUDIO_QA_NATIVE_SERIAL:'1'},
 });
 if(run.status!==0){
  console.error(label+' failed',run.error||run.signal||run.status);
  process.exit(1);
 }
}
console.log('\n3/3 native synthetic workflows passed; no external host or user project exercised.');
