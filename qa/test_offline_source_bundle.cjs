'use strict';
// Uses only caller-selected already installed local runtime. Never copies it.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {spawnSync}=require('node:child_process'),{createHash}=require('node:crypto');
const root=path.resolve(__dirname,'..');
const [python,media]=process.argv.slice(2);
assert.ok(python&&media&&path.isAbsolute(python)&&path.isAbsolute(media));
const temp=fs.mkdtempSync(path.join(fs.realpathSync('/tmp'),'cut-offline-source-install-'));
const sha=file=>createHash('sha256').update(fs.readFileSync(file)).digest('hex');
const tool=path.join(root,'offline_source_package.py');
const shell=(file,args,extra={})=>spawnSync(file,args,{cwd:root,encoding:'utf8',timeout:60000,...extra});
const query=(...args)=>shell(python,['-B',tool,...args]);
try{
 const a=path.join(temp,'first.zip'),b=path.join(temp,'second.zip'),destination=path.join(temp,'설치 Cut Studio source');
 for(const archive of [a,b]){
  const report=query('build',archive);assert.equal(report.status,0,report.stdout+report.stderr);
  assert.equal(JSON.parse(report.stdout).bundledRuntime,false);
 }
 assert.equal(sha(a),sha(b),'committed tree packages must be deterministic');
 const check=query('check',a);assert.equal(check.status,0,check.stdout+check.stderr);
 const install=query('install',a,destination);assert.equal(install.status,0,install.stdout+install.stderr);
 const manifest=JSON.parse(fs.readFileSync(path.join(destination,'OFFLINE_SOURCE_MANIFEST.json'),'utf8'));
 assert.ok(manifest.files['static/index.html']&&manifest.files['server.py']);
 assert.equal(Object.keys(manifest.files).some(k=>/^data\/|\.dylib$|\.app\/|(?:^|\/)ffmpeg(?:$|\.)/.test(k)),false);
 const sentinel=path.join(temp,'existing project');fs.mkdirSync(sentinel);fs.writeFileSync(path.join(sentinel,'marker'),'leave it alone');
 assert.notEqual(query('install',a,sentinel).status,0);assert.deepEqual(fs.readdirSync(sentinel),['marker']);
 assert.equal(fs.readFileSync(path.join(sentinel,'marker'),'utf8'),'leave it alone');
 const altered=path.join(temp,'modified source.zip');
 const patch=shell(python,['-B','-c',String.raw`
import sys,zipfile
with zipfile.ZipFile(sys.argv[1]) as i,zipfile.ZipFile(sys.argv[2],'w') as o:
 for z in i.infolist():
  body=i.read(z)
  o.writestr(z,body+(b'\n# local test modification\n' if z.filename=='server.py' else b''))
 `,a,altered]);
 assert.equal(patch.status,0,patch.stderr);
 const target=path.join(temp,'damaged should not install');
 assert.notEqual(query('install',altered,target).status,0);
 assert.equal(fs.existsSync(target),false);
 const launcher=path.join(destination,'컷 스튜디오 열기.command');
 assert.notEqual(shell(launcher,[]).status,0);
 for(const avoided of ['8768','18768','018768']){
  const no=shell(launcher,['--offline-workspace',avoided,python,media]);
  assert.notEqual(no.status,0);assert.match(no.stderr,/포트/);
 }
 let review=shell(launcher,['--offline-toolchain-check',python,media],
  {env:{...process.env,HOME:temp,CFFIXED_USER_HOME:temp,PATH:'/usr/bin:/bin'}});
 assert.equal(review.status,0,review.stdout+review.stderr);
 assert.match(review.stdout,/32×32 H\.264\/AAC/);
 const empty=path.join(temp,'no-media');fs.mkdirSync(empty);
 review=shell(launcher,['--offline-toolchain-check',python,empty]);
 assert.notEqual(review.status,0);assert.match(review.stderr,/다른 폴더로 대체하지 않았어요/);
 const suite=shell(process.execPath,[path.join(__dirname,'check_offline_workflows.cjs'),'--parallel-seatbelt'],
  {env:{...process.env,CUT_STUDIO_QA_OFFLINE_PYTHON:python,CUT_STUDIO_QA_OFFLINE_MEDIA_BIN:media,
   CUT_STUDIO_QA_RELOCATED_ROOT:destination},stdio:'inherit',timeout:180000});
 if(suite.error)throw suite.error;
 assert.equal(suite.status,0,'installed source, explicitly prepared runtime, private offline workflows');
 assert.equal(fs.existsSync(path.join(destination,'data')),false);
 console.log(JSON.stringify({actualInstalledSource:true,packagedFiles:Object.keys(manifest.files).length,
   bundledRuntime:false,exactSourceIntegrity:true,existingDestinationUnchanged:true,reservedPortsRefused:true,actualOfflineWorkflows:3}));
}finally{fs.rmSync(temp,{recursive:true,force:true});}
