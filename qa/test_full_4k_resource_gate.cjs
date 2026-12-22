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
