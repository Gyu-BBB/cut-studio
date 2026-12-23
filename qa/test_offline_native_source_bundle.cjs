'use strict';
// Opt-in actual packaged native helper proof with preinstalled local tools.
const assert=require('node:assert/strict'), fs=require('node:fs'),path=require('node:path');
const {spawnSync}=require('node:child_process'),{createHash}=require('node:crypto');
const root=path.resolve(__dirname,'..');
const [python,media]=process.argv.slice(2);
assert.ok(python&&media&&path.isAbsolute(python)&&path.isAbsolute(media));
const temp=fs.mkdtempSync(path.join(fs.realpathSync('/tmp'),'cut-native-source-install-'));
const archive=path.join(temp,'source.zip'),dest=path.join(temp,'오프라인 Native Helper');
const hash=file=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
function run(executable,args,options={}){
 const result=spawnSync(executable,args,{cwd:root,encoding:'utf8',timeout:90000,...options});
 if(result.error)throw result.error;
 assert.equal(result.status,0,result.stdout+result.stderr);
 return result;
}
try{
 for(const args of [['build',archive],['check',archive],['install',archive,dest]]){
  const r=run(python,['-E','-B',path.join(root,'offline_source_package.py'),...args]);
  assert.equal(JSON.parse(r.stdout).format,'cut-studio-offline-source-v2');
  assert.equal(JSON.parse(r.stdout).bundledRuntime,false);
  assert.equal(JSON.parse(r.stdout).nativeHelperSources,true);
 }
 const manifest=JSON.parse(fs.readFileSync(path.join(dest,'OFFLINE_SOURCE_MANIFEST.json')));
 const helpers=['native/tone_copy.c','native/apple_offline_eq_worker.swift',
  'native/apple_offline_highpass_worker.swift','native/apple_offline_dynamics_worker.swift','native/frei0r_invert_worker.py'];
 for(const file of helpers){
  assert.equal(hash(path.join(dest,file)),manifest.files[file]);
  assert.equal(fs.statSync(path.join(dest,file)).mode&0o777,0o600);
 }
 const before=fs.readdirSync(path.join(dest,'native')).sort();
 assert.ok(before.every(f=>/\.(?:c|swift|py|cjs)$/.test(f)));
 assert.ok(!fs.existsSync(path.join(dest,'.native-tone-local-v1')));
 assert.ok(!fs.existsSync(path.join(dest,'data')));
 run(process.execPath,[path.join(__dirname,'test_native_tone_browser.cjs')],{
  env:{...process.env,PYTHON:python,FFMPEG:path.join(media,'ffmpeg'),
   CUT_STUDIO_QA_LOOPBACK_ONLY:'1',CUT_STUDIO_QA_PARALLEL_SEATBELT:'1',
   CUT_STUDIO_QA_OFFLINE_PYTHON:python,CUT_STUDIO_QA_OFFLINE_MEDIA_BIN:media,
   CUT_STUDIO_QA_RELOCATED_ROOT:dest},stdio:'inherit',timeout:120000
 });
 assert.equal(hash(path.join(dest,'native','tone_copy.c')),manifest.files['native/tone_copy.c']);
 assert.deepEqual(fs.readdirSync(path.join(dest,'native')).sort(),before);
 assert.ok(!fs.existsSync(path.join(dest,'.native-tone-local-v1')));
 assert.ok(!fs.existsSync(path.join(dest,'data')));
 console.log(JSON.stringify({actualInstalledSource:true,bundledRuntime:false,
  includedNativeSources:before.length,fixedWorkerSources:helpers.length,explicitLocalNativeToneBuild:true,
  actualNativeChromeOutput:true,decodedRgbaExact:true,sourceUnchanged:true,
  runtimeStillRequired:true}));
}finally{fs.rmSync(temp,{recursive:true,force:true});}
