'use strict';
// QA only. Never starts a browser, fixture, renderer, or background retry.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const LIMITS=Object.freeze({niceMin:12,startIdle:90,minIdle:15,otherCpuMax:200,diskMinGiB:2});
const COOLDOWN_MS=5*60*1000;
const root=()=>path.join(os.tmpdir(),'cut-studio-qa03-full-'+String(process.getuid()));

class Deferred extends Error{
 constructor(stage,reasonCodes,sample){
  super('Full QA-03 deferred: '+reasonCodes.join(', '));this.stage=stage;this.reasonCodes=reasonCodes;this.sample=sample;
 }
 report(){return {phase:'full_deferred',stage:this.stage,reasonCodes:this.reasonCodes,
  ...(this.sample?{sample:this.sample}:{}),retryScheduled:false};}
}

function checkFull(stage,r,bounds,starting=false){
 const reasons=[];
 const threshold=(key,ok,code)=>{
  if(!Number.isFinite(r[key]))reasons.push('unavailable-'+key);
  else if(!ok(r[key]))reasons.push(code);
 };
 threshold('freePercent',x=>x>=(starting?bounds.freeStart:bounds.freeMin),'memory');
 threshold('treeRssMiB',x=>x<=bounds.rssMax,'isolated-rss');
 threshold('bytes',x=>x<=bounds.bytesMax,'output-size');
 threshold('idleSeconds',x=>x>=(starting?LIMITS.startIdle:LIMITS.minIdle),'recent-input');
 threshold('nice',x=>x>=LIMITS.niceMin,'priority');
 threshold('diskFreeGiB',x=>x>=LIMITS.diskMinGiB,'scratch-space');
 threshold('otherCpu',x=>x<=LIMITS.otherCpuMax,'outside-cpu');
 if(!Array.isArray(r.otherFfmpeg))reasons.push('unavailable-media-workers');
 else if(r.otherFfmpeg.length)reasons.push('outside-media-worker');
 if(reasons.length)throw new Deferred(stage,reasons,r);
 return r;
}
async function onlyWhenQuiet({sample,wait,work,count=3}){
 // Stop on the first failed sample rather than wait or retry on a busy Mac.
 const reports=[];
 for(let i=0;i<count;i++){
  if(i)await wait(2000);
  reports.push(await sample(i));
 }
 return work(reports);
}

function settings(location,create=false){
 if(create){
  try{fs.mkdirSync(location,{mode:0o700});}
  catch(e){if(e.code!=='EEXIST')throw e;}
 }
 let s;
 try{s=fs.lstatSync(location);}catch(e){if(e.code==='ENOENT')return null;throw e;}
 if(!s.isDirectory()||s.isSymbolicLink()||s.uid!==process.getuid()||(s.mode&0o077)!==0)
  throw new Deferred('lease',['unsafe-state-directory']);
 return {lock:path.join(location,'active'),cooldown:path.join(location,'cooldown.json')};
}
function readCooldown(state,now){
 if(!state)return;
 let s;
 try{s=fs.lstatSync(state.cooldown);}catch(e){if(e.code==='ENOENT')return;throw e;}
 if(!s.isFile()||s.isSymbolicLink()||s.size>512||s.uid!==process.getuid())
  throw new Deferred('lease',['unsafe-cooldown']);
 let until;
 try{until=JSON.parse(fs.readFileSync(state.cooldown,'utf8')).until;}
 catch{throw new Deferred('lease',['invalid-cooldown']);}
 if(!Number.isSafeInteger(until)||until<0||until>now+COOLDOWN_MS)
  throw new Deferred('lease',['invalid-cooldown']);
 if(until>now)throw new Deferred('lease',['cooldown'],{retryAfterSeconds:Math.ceil((until-now)/1000)});
}
function readReadiness(location=root(),now=Date.now()){
 const state=settings(location);
 if(state&&fs.existsSync(state.lock))throw new Deferred('lease',['other-full-run-or-unclean-stop']);
 readCooldown(state,now);
}
function acquire(location=root(),now=Date.now()){
 const state=settings(location,true);
 try{fs.mkdirSync(state.lock,{mode:0o700});}
 catch(e){if(e.code==='EEXIST')throw new Deferred('lease',['other-full-run-or-unclean-stop']);throw e;}
 try{readCooldown(state,now);}
 catch(e){fs.rmdirSync(state.lock);throw e;}
 let closed=false;
 return {release({deferred=false,now=Date.now()}={}){
  if(closed)return;
  if(deferred){
   const marker=path.join(state.lock,'next.json');
   fs.writeFileSync(marker,JSON.stringify({until:now+COOLDOWN_MS}),{flag:'wx',mode:0o600});
   fs.renameSync(marker,state.cooldown);
  }
  fs.rmdirSync(state.lock);closed=true;
 }};
}
module.exports={LIMITS,Deferred,checkFull,onlyWhenQuiet,readReadiness,acquire,COOLDOWN_MS};
