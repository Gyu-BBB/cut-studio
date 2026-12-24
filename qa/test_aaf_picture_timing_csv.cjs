'use strict';
// Pure timing CSV validation for ordinary four-picture AAF; no DOM, browser,
// server, worker or media. The app's actual serializer is called directly.
const assert=require('node:assert/strict');
const fs=require('node:fs');
const path=require('node:path');
const vm=require('node:vm');
const context=vm.createContext({window:{}});
vm.runInContext(fs.readFileSync(path.resolve(__dirname,'../static/aaf-export.js'),'utf8'),context);
const csv=context.window.CutStudioAAFExport.timingCsv;
const picture=[[2,3,4,'video-1'],[8,5,3,'video-2'],[13,10,4,'video-1'],[19,6,5,'video-2']];
const sound=[[0,3840,7680,'audio-1'],[11520,15360,7680,'audio-2'],[23040,23040,7680,'audio-1'],[34560,30720,11520,'audio-2']];
const digest='a'.repeat(64);
function report(){
 const lane=(kind,rate,unit,totals,rows)=>({editRate:[rate,1],unit,
  sources:totals.map((sourceTotal,i)=>({key:`${kind}-${i+1}`,sourceTotal})),
  cuts:rows.map(([offset,sourceStart,length,sourceKey])=>({offset,sourceStart,length,sourceKey}))});
 return {mode:'offline-cuts',fps:25,length:24,revision:digest,tracks:{
  video:lane('video',25,1,[50,75],picture),audio:lane('audio',48000,1920,[96000,144000],sound)}};
}
const rows=csv(report()).trimEnd().split('\r\n').map(r=>r.split(','));
assert.equal(rows.length,9);
const header=rows[0];assert.equal(header.at(-1),'source_key');
for(let i=0;i<8;i++){
 const isVideo=i<4, [at,src,len,key]=(isVideo?picture:sound)[i%4];
 const row=Object.fromEntries(header.map((k,n)=>[k,rows[i+1][n]]));
 const total=(isVideo?[50,75]:[96000,144000])[Number(key.at(-1))-1];
 assert.equal(row.track,isVideo?'video':'audio');assert.equal(row.source_key,key);
 assert.deepEqual([row.timeline_start,row.timeline_end_exclusive,row.source_start,row.source_end_exclusive,row.duration,row.source_total,row.handle_before,row.handle_after]
  .map(Number),[at,at+len,src,src+len,len,total,src,total-src-len]);
 assert.equal(row.aaf_sha256,'sha256:'+digest);
}
for(const mutate of [r=>r.tracks.video.cuts.push({offset:0,sourceStart:0,length:1,sourceKey:'video-1'}),
 r=>{r.tracks.audio.pairedStereo=true;r.tracks.audio.sources.forEach(s=>s.sourceBits=16);},
 r=>r.tracks.video.cuts[1].offset=3,r=>r.tracks.video.cuts[1].sourceStart=75]){
 const bad=report();mutate(bad);assert.throws(()=>csv(bad),/structure/);
}
console.log('AAF timing CSV: eight exact rows, >4/paired/overlap/source overrun refused');
