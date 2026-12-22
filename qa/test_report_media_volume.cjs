'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict'),{report}=require('./report_media_volume.cjs');
const fixture=(full=true)=>{
 const seconds=full?600:120,count=seconds/12;
 const out=[
  {phase:'start',count:50,duration:600},
  {phase:'layout_and_save',clipCount:50,duration:600},
  {phase:'long_render',seconds,bytes:5537516,wallMs:179479,skippedFrames:full?0:8280,encoderPath:'videotoolbox-nosw',encoderCodec:'hevc_videotoolbox',renderFormat:'hevc'},
  {phase:'long_verify',seconds,frames:seconds*30,cutBoundaries:count-1,audioWindows:3*count,audioSamples:seconds*48000,
   signals:Array.from({length:count},(_,i)=>(full?250:490)+i*10),videoDecodeMs:200,audioDecodeMs:50},
  {phase:'result',observedBrowserErrors:0,observedHttpApiErrors:0,sampleCount:5},
  {phase:'qa03_complete',full,seconds,sources:50},
 ];
 if(full){
  out.splice(3,0,{phase:'full_timestamps',exactVideoPresentationTicks:18000,fps:30});
  out.unshift({phase:'full_ready',checkOnly:false,observations:[{},{},{}]});
 }
 return out;
};
const lines=x=>x.map(o=>JSON.stringify(o)).join('\n');

test('verified 120s metrics are not full acceptance; a complete 600s record needs its timestamp phase',()=>{
 const full=report(lines(fixture()));
 assert.equal(full.fullAccepted,true);
 assert.equal(full.frames,18000);
 assert.equal(full.audioWindows,150);
 const partial=report(lines(fixture(false)));
 assert.equal(partial.fullAccepted,false);
 assert.equal(partial.status,'verified');
 assert.equal(partial.seconds,120);
 assert.equal(partial.frames,3600);
 assert.equal(partial.audioWindows,30);
 assert.equal(report(lines(fixture().filter(r=>r.phase!=='full_timestamps'))).status,'inconsistent');
});

test('ready, deferred, no complete marker and mismatched route cannot claim full',()=>{
 assert.equal(report(lines([{phase:'full_ready',checkOnly:true,observations:[{},{},{}]}])).status,'ready-observed');
 assert.equal(report(lines([{phase:'full_deferred',stage:'quiet sample 1',reasonCodes:['outside-cpu']}])).retryScheduled,false);
 assert.equal(report(lines(fixture().slice(0,-1))).status,'incomplete');
 const bad=fixture();bad.find(r=>r.phase==='long_render').encoderPath='software';
 assert.equal(report(lines(bad)).status,'inconsistent');
 const moved=fixture();moved.splice(2,0,moved.pop());
 assert.equal(report(lines(moved)).status,'out-of-order');
});
