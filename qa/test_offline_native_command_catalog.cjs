'use strict';
// Run the packaged adapter itself against its installed parser dependencies;
// no SDK, editor session, project/media or bundled runtime is implied.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {spawnSync}=require('node:child_process'),{createHash}=require('node:crypto');
const root=path.resolve(__dirname,'..'),python=process.argv[2];
assert.ok(python&&path.isAbsolute(python));
const temp=fs.mkdtempSync(path.join(fs.realpathSync('/tmp'),'cut-offline-command-'));
const archive=path.join(temp,'source.zip'),dest=path.join(temp,'독립 명령 카탈로그');
const hash=p=>createHash('sha256').update(fs.readFileSync(p)).digest('hex');
function run(exe,args,options={}){
 const result=spawnSync(exe,args,{cwd:temp,encoding:'utf8',timeout:90000,...options});
 if(result.error)throw result.error;
 return result;
}
try{
 for(const args of [['build',archive],['check',archive],['install',archive,dest]]){
  const r=run(python,['-E','-B',path.join(root,'offline_source_package.py'),...args]);
  assert.equal(r.status,0,r.stdout+r.stderr);
  assert.equal(JSON.parse(r.stdout).format,'cut-studio-offline-source-v2');
  assert.equal(JSON.parse(r.stdout).bundledRuntime,false);
 }
 const manifest=JSON.parse(fs.readFileSync(path.join(dest,'OFFLINE_SOURCE_MANIFEST.json')));
 const sources=['native/command-catalog.cjs','mcp_command_catalog.py','static/command-search.js','static/fx-stack.js',
  'native/abr-layout.cjs','mcp_approved_abr_layout.py','static/abr-brush.js',
  'native/atn-posterize-inspect.cjs','mcp_approved_atn_posterize.py','static/atn-inspect.js'];
 for(const name of sources){
  const p=path.join(dest,name);
  assert.equal(hash(p),manifest.files[name]);
  assert.equal(fs.statSync(p).mode&0o777,0o600);
 }
 // Fixed local adapter from the freshly installed path. Enforce no external
 // network via a process-local sandbox, not an OS-wide firewall change.
 const exe='/usr/bin/sandbox-exec',guard='(version 1)(allow default)(deny network*)';
 const adapter=path.join(dest,'native','command-catalog.cjs');
 const base={language:'ko',query:'',available_controls:['project-save'],include_effects:true};
 function call(fields,expected){
  const r=run(exe,['-p',guard,process.execPath,adapter],{cwd:dest,env:{LANG:'en_US.UTF-8',PATH:'/usr/bin:/bin'},input:JSON.stringify({...base,...fields})});
  if(expected===null){assert.notEqual(r.status,0);assert.equal(r.stdout,'');return;}
  assert.equal(r.status,0,r.stderr);
  assert.deepEqual(JSON.parse(r.stdout),expected);
 }
 call({query:'ＢＬＯＯＭ'},[{id:'effect:highlightGlow',label:'효과 적용: 하이라이트 글로우'}]);
 call({query:'블룸',language:'en'},[{id:'effect:highlightGlow',label:'Apply effect: Highlight glow'}]);
 call({query:'save project'},[{id:'control:project-save',label:'프로젝트 저장'}]);
 call({query:'save project',available_controls:[]},[]);
 call({query:'bloom',include_effects:false},[]);
 call({query:'x'.repeat(97)},null);
 call({available_controls:['project-save','project-save']},null);
 call({language:'jp'},null);
 for(const name of sources)assert.equal(hash(path.join(dest,name)),manifest.files[name]);
 assert.ok(!fs.existsSync(path.join(dest,'data')));
 assert.ok(!fs.existsSync(path.join(dest,'native','premiere-cut-handoff')));
 console.log(JSON.stringify({actualInstalledSource:true,adapterClosure:sources.length,commandCatalogCases:8,
  dataOnlyAdapterExecutedOffline:true,sourceUnchanged:true,bundledRuntime:false,sdkNotTested:true}));
}finally{fs.rmSync(temp,{recursive:true,force:true});}
