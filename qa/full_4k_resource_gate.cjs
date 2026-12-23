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

// Static basename categories only. Never serialize process identifiers,
// command lines, paths, or unknown basenames. A label is not authenticated
// process ownership or proof that an XPC worker belongs to this rendering job.
const CPU_CATEGORIES=Object.freeze({
  VTDecoderXPCService:'videotoolbox_decode',VTEncoderXPCService:'videotoolbox_encode',
  videotoolboxd:'videotoolbox_service',VTCompressionSession:'videotoolbox_service',
  mediaanalysisd:'system_media',mediaremoted:'system_media',mediaserverd:'system_media',
  photoanalysisd:'system_media',coreaudiod:'system_audio',audiomxd:'system_audio',
  WindowServer:'system_display',kernel_task:'system_kernel',launchd:'system_launch',
  mds:'system_indexing',mds_stores:'system_indexing',mdworker:'system_indexing',
  mdworker_shared:'system_indexing',
  ffmpeg:'outside_media_tool',ffprobe:'outside_media_tool',
});

function outsideCpuBreakdown(rows,inside,reportedRounded){
  const fail=reason=>({status:'unavailable',reason});
  if(!Array.isArray(rows)||!(inside instanceof Set)||!Number.isFinite(reportedRounded))
    return fail('missing_sample');
  const seen=new Set(),groups=new Map();
  let total=0;
  for(const row of rows){
    if(!row||!Number.isSafeInteger(row.pid)||row.pid<0||seen.has(row.pid)||
       !Number.isFinite(row.pcpu)||row.pcpu<0||typeof row.name!=='string'||!row.name)
      return fail('malformed_process_row');
    seen.add(row.pid);
    if(inside.has(row.pid))continue;
    total+=row.pcpu;
    const category=Object.hasOwn(CPU_CATEGORIES,row.name)?CPU_CATEGORIES[row.name]:'unknown';
    groups.set(category,(groups.get(category)||0)+row.pcpu);
  }
  if(!Number.isFinite(total)||Math.round(total)!==reportedRounded)
    return fail('outside_total_discrepancy');
  return {status:'classified',totalRounded:reportedRounded,
    categories:[...groups].filter(([,cpu])=>cpu>0)
      .sort((a,b)=>b[1]-a[1]||a[0].localeCompare(b[0]))
      .map(([category,cpu])=>({category,cpuPercent:Math.round(cpu*10)/10})),
    attribution:'basename_only_not_ownership'};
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
 const {otherCpuBreakdown:unused,...ready}=r;
 return ready;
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
module.exports={LIMITS,Deferred,checkFull,onlyWhenQuiet,readReadiness,acquire,COOLDOWN_MS,outsideCpuBreakdown};
