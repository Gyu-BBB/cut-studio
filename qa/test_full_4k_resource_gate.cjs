'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),os=require('node:os'),path=require('node:path');
const {test}=require('node:test');
const gate=require('./full_4k_resource_gate.cjs');
const bounds={freeStart:65,freeMin:45,rssMax:5500,bytesMax:256*1024**2};
const ready={freePercent:70,treeRssMiB:1300,bytes:0,otherCpu:160,otherFfmpeg:[],
  idleSeconds:500,nice:14,diskFreeGiB:50};

test('does no benchmark work when busy, with one observation and no retry',async()=>{
 let observations=0, waits=0, spawned=0;
 await assert.rejects(gate.onlyWhenQuiet({
  sample:()=>{observations++;return gate.checkFull('before fixtures',{...ready,otherCpu:217},bounds,true);},
  wait:()=>waits++,work:()=>spawned++,
 }),error=>error instanceof gate.Deferred&&error.report().reasonCodes.includes('outside-cpu')&&error.report().retryScheduled===false);
 assert.deepEqual([observations,waits,spawned],[1,0,0]);
});

test('requires three quiet checks and defers if user becomes active during preflight',async()=>{
 const reports=[];
 await assert.rejects(gate.onlyWhenQuiet({
  sample:i=>gate.checkFull('estimate',{...ready,idleSeconds:i?8:500},bounds,true),wait:()=>{},
  work:result=>reports.push(result),
 }),gate.Deferred);
 assert.equal(reports.length,0);
 let waits=0;
 await gate.onlyWhenQuiet({
  sample:()=>gate.checkFull('start',ready,bounds,true),wait:ms=>{waits++;assert.equal(ms,2000);},
  work:r=>reports.push(r),
 });
 assert.deepEqual([reports[0].length,waits],[3,2]);
 assert.throws(()=>gate.checkFull('during output',{...ready,idleSeconds:12,freePercent:41},bounds),error=>
  error.reasonCodes.includes('recent-input')&&error.reasonCodes.includes('memory'));
});

test('one full session, interrupted sessions defer until cooldown; check-only creates nothing',()=>{
 const base=fs.mkdtempSync(path.join(os.tmpdir(),'cut-full-guard-test-')),location=path.join(base,'gate');
 try{
  const now=111_000;
  gate.readReadiness(location,now);
  assert.equal(fs.existsSync(location),false);
  const first=gate.acquire(location,now);
  assert.throws(()=>gate.acquire(location,now),error=>error.reasonCodes.includes('other-full-run-or-unclean-stop'));
  first.release({deferred:true,now});
  assert.throws(()=>gate.readReadiness(location,now+100),error=>
   error.reasonCodes.includes('cooldown')&&error.sample.retryAfterSeconds===300);
  assert.throws(()=>gate.acquire(location,now+100),gate.Deferred);
  const resumed=gate.acquire(location,now+gate.COOLDOWN_MS);
  resumed.release();
  gate.readReadiness(location,now+gate.COOLDOWN_MS);
 }finally{fs.rmSync(base,{recursive:true,force:true});}
});

test('outside CPU classification uses same total, fixed labels and unknown aggregate',()=>{
 const rows=[
  {pid:101,name:'secret-owner-project',pcpu:999}, // inside, excluded as before
  {pid:102,name:'VTEncoderXPCService',pcpu:118.6},
  {pid:103,name:'VTDecoderXPCService',pcpu:27.4},
  {pid:104,name:'private-other-app',pcpu:65.1},
  {pid:105,name:'/private/never-log/WindowServer',pcpu:12.3}, // not an exact safe basename
  {pid:106,name:'WindowServer',pcpu:9.7},
  {pid:0,name:'kernel_task',pcpu:0}, // Darwin kernel process uses PID zero
 ];
 const out=gate.outsideCpuBreakdown(rows,new Set([101]),233);
 assert.deepEqual(out,{status:'classified',totalRounded:233,categories:[
  {category:'videotoolbox_encode',cpuPercent:118.6},
  {category:'unknown',cpuPercent:77.4},
  {category:'videotoolbox_decode',cpuPercent:27.4},
  {category:'system_display',cpuPercent:9.7},
 ],attribution:'basename_only_not_ownership'});
 const text=JSON.stringify(out);
 for(const name of ['secret-owner-project','private-other-app','never-log','VTEncoderXPCService','WindowServer','pid'])assert.ok(!text.includes(name));
 assert.throws(()=>gate.checkFull('render',{...ready,otherCpu:233,otherCpuBreakdown:out},bounds),
  error=>error.reasonCodes.includes('outside-cpu')&&error.report().sample.otherCpuBreakdown===out);
 assert.ok(!('otherCpuBreakdown' in gate.checkFull('quiet',{...ready,otherCpuBreakdown:out},bounds)));
});

test('malformed and discrepant categorization never changes the existing gate',()=>{
 const inside=new Set([1]),good={pid:2,name:'VTEncoderXPCService',pcpu:206.4};
 assert.deepEqual(gate.outsideCpuBreakdown([good],inside,207),{status:'unavailable',reason:'outside_total_discrepancy'});
 for(const row of [{...good,pcpu:NaN},{...good,pcpu:-1},{...good,name:null},{...good,pid:1.5}]){
  const d=gate.outsideCpuBreakdown([row],inside,206);assert.equal(d.reason,'malformed_process_row');
  assert.throws(()=>gate.checkFull('render',{...ready,otherCpu:206,otherCpuBreakdown:d},bounds),
   e=>e.reasonCodes.includes('outside-cpu'));
 }
 assert.equal(gate.outsideCpuBreakdown([good,good],inside,413).reason,'malformed_process_row');
 assert.equal(gate.outsideCpuBreakdown([],inside,NaN).reason,'missing_sample');
});
