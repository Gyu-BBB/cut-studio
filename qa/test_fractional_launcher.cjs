'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),os=require('node:os');
const {spawn,spawnSync}=require('node:child_process'),launcher=path.join(__dirname,'..','컷 스튜디오 열기.command');
const work=fs.mkdtempSync(path.join(os.tmpdir(),'fractional-launcher-')),foreign=fs.mkdtempSync(path.join(os.tmpdir(),'fractional-other-'));
const hidden=path.join(work,'.cut-studio-fractional');
const env={...process.env,CUT_STUDIO_DATA:foreign};
let active;
async function close(){
 if(active&&active.exitCode===null){
  const p=active;
  await new Promise(resolve=>{p.once('exit',resolve);p.kill('SIGINT');});
 }
 active=null;
}
async function open(){
 active=spawn('/bin/zsh',[launcher,'--fractional-workspace',work],{env});
 active.stderr.pipe(process.stderr);
 return new Promise((resolve,reject)=>{
  let so='';const alarm=setTimeout(()=>reject(Error('launcher timed out')),20000);
  active.once('exit',c=>{clearTimeout(alarm);reject(Error('launcher exited '+c));});
  active.stdout.on('data',chunk=>{
   so+=chunk;const m=so.match(/http:\/\/127\.0\.0\.1:(\d+)\//);
   if(m){clearTimeout(alarm);assert.notEqual(m[1],'8768');assert.notEqual(m[1],'18768');resolve(m[0]);}
  });
 });
}
(async()=>{
 try{
  assert.equal(spawnSync('/bin/zsh',[launcher,'--fractional-workspace','relative'],{env}).status,2);
  fs.symlinkSync(foreign,hidden);
  assert.equal(spawnSync('/bin/zsh',[launcher,'--fractional-workspace',work],{env}).status,2);
  fs.unlinkSync(hidden);
  fs.mkdirSync(hidden,{mode:0o755});fs.chmodSync(hidden,0o755);
  assert.equal(spawnSync('/bin/zsh',[launcher,'--fractional-workspace',work],{env}).status,2);
  assert.equal(fs.statSync(hidden).mode&0o777,0o755);
  fs.rmdirSync(hidden);
  fs.chmodSync(work,0o777);
  assert.equal(spawnSync('/bin/zsh',[launcher,'--fractional-workspace',work],{env}).status,2);
  assert.equal(fs.existsSync(hidden),false);
  fs.chmodSync(work,0o700);
  const url=await open();
  assert.deepEqual(await (await fetch(url+'api/fractional-capability')).json(),{enabled:true});
  const res=await fetch(url+'api/fractional/new',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
   body:JSON.stringify({name:'launcher persistence',width:320,height:180,frameRate:'60000/1001'})});
  assert.equal(res.status,201);const {project}=await res.json();
  assert.equal(fs.existsSync(path.join(hidden,'fractional-projects-v1',project.id+'.json')),true);
  assert.equal(fs.statSync(hidden).mode&0o077,0);
  assert.deepEqual(fs.readdirSync(foreign),[]);
  await close();
  const next=await open(),{projects}=await (await fetch(next+'api/fractional/projects')).json();
  assert.equal(projects[0].id,project.id);assert.equal(projects[0].frameRate,'60000/1001');
  console.log('Opt-in launcher refuses relative, symlink and shared roots; ephemeral port, private directory, persists across restarts and ignores inherited data path.');
 }finally{await close();fs.rmSync(work,{recursive:true,force:true});fs.rmSync(foreign,{recursive:true,force:true});}
})().catch(e=>{console.error(e);process.exitCode=1;});
