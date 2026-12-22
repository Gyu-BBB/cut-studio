// Test an explicit, preinstalled local runtime without distributing any executable.
const assert=require('node:assert/strict'), fs=require('node:fs'),path=require('node:path');
const {execFileSync,spawnSync}=require('node:child_process');
const root=path.resolve(__dirname,'..');
const [rawPython,rawMedia]=process.argv.slice(2);
assert.ok(rawPython&&rawMedia&&path.isAbsolute(rawPython)&&path.isAbsolute(rawMedia),
  'Supply the absolute paths of a prepared Python 3.10+ and media-tool directory.');
const python=fs.realpathSync(rawPython),media=fs.realpathSync(rawMedia);
const tmp=fs.mkdtempSync(path.join(fs.realpathSync('/tmp'),'cut-offline-prepared-'));
try{
 const copy=path.join(tmp,'Relocated 편집기 source only');
 fs.mkdirSync(copy,{mode:0o700});
 const tracked=execFileSync('git',['ls-files','-z'],{cwd:root}).toString().split('\0');
 for(const file of tracked){
  // App code and static resources only; never copy data, an external runtime,
  // Git metadata, Artifacts, SDKs, Node modules, user configuration or media.
  if(!(file.startsWith('static/')||file==='VERSION'||(!file.includes('/')&&/\.(py|command)$/.test(file))))continue;
  const src=path.join(root,file),dest=path.join(copy,file),st=fs.lstatSync(src);
  assert.ok(st.isFile()&&!st.isSymbolicLink(),file);
  fs.mkdirSync(path.dirname(dest),{recursive:true});fs.copyFileSync(src,dest);fs.chmodSync(dest,st.mode&0o755);
 }
 assert.ok(fs.existsSync(path.join(copy,'media_toolchain.py')));
 const firstHome=path.join(tmp,'diagnostic-home');
 fs.mkdirSync(firstHome,{mode:0o700});
 const launcher=path.join(copy,'컷 스튜디오 열기.command');
 const env={...process.env,HOME:firstHome,CFFIXED_USER_HOME:firstHome,
   PATH:'/usr/bin:/bin',PYTHONPATH:'',PYTHONDONTWRITEBYTECODE:'1'};
 const run=(bin,args,opts={})=>spawnSync(bin,args,{env,encoding:'utf8',cwd:copy,timeout:20000,...opts});
 const passed=run(launcher,['--offline-toolchain-check',python,media]);
 assert.equal(passed.status,0,passed.stdout+passed.stderr);
 assert.ok(passed.stdout.includes('[확인] ffmpeg: '+path.join(media,'ffmpeg')));
 assert.ok(passed.stdout.includes('[확인] ffprobe: '+path.join(media,'ffprobe')));
 assert.ok(passed.stdout.includes('32×32 H.264/AAC MP4'));
 const absent=path.join(tmp,'missing media pair');fs.mkdirSync(absent);
 const invalid=run(launcher,['--offline-toolchain-check',python,absent]);
 assert.notEqual(invalid.status,0);
 assert.match(invalid.stderr,/다른 폴더로 대체하지 않았어요/);
 assert.doesNotMatch(invalid.stdout,/\[확인\] ffmpeg/);
 assert.ok(!fs.existsSync(path.join(copy,'data')));
 const suite=spawnSync(process.execPath,[path.join(__dirname,'check_offline_workflows.cjs'),'--parallel-seatbelt'],{
   cwd:root,env:{...process.env,CUT_STUDIO_QA_OFFLINE_PYTHON:python,CUT_STUDIO_QA_OFFLINE_MEDIA_BIN:media,
    CUT_STUDIO_QA_RELOCATED_ROOT:copy},stdio:'inherit',timeout:180000
 });
 if(suite.error)throw suite.error;
 assert.equal(suite.status,0,'prepared-runtime isolated real-workflow suite');
 assert.ok(!fs.existsSync(path.join(copy,'data')));
 console.log('QA-04 prepared runtime passed: relocated app source, fresh home, actual media tools, no Homebrew FFmpeg process dependency.');
}finally{fs.rmSync(tmp,{recursive:true,force:true});}
