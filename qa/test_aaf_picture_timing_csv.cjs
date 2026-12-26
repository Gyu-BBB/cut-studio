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

function audioOnly(){return {mode:'offline-cuts',audioOnly:true,fps:25,length:12,revision:digest,compositionStartFrame:375,
 tracks:{audio:{editRate:[48000,1],unit:1920,sourceTotal:48000,cuts:[
 {offset:3840,sourceStart:7680,length:5760},{offset:15360,sourceStart:19200,length:7680}]}}};}
const only=csv(audioOnly()).trimEnd().split('\r\n').map(r=>r.split(','));
assert.equal(only.length,3);
assert.deepEqual(only.slice(1).map(r=>[r[0],...r.slice(4,10).map(Number)]),[
 ['audio',3840,9600,7680,13440,5760,48000],['audio',15360,23040,19200,26880,7680,48000]]);
for(const mutate of [r=>delete r.audioOnly,r=>r.audioOnly=false,r=>r.fps=30,r=>r.tracks.video={},
 r=>r.tracks.audio.cuts[0].sourceStart++,r=>r.tracks.audio.cuts[0].linearGainPpm=500000,
 r=>r.tracks.audio.pairedStereo=true,r=>r.tracks.audio.cuts.push(r.tracks.audio.cuts[0])]){
 const bad=audioOnly();mutate(bad);assert.throws(()=>csv(bad),/structure/);
}
console.log('AAF audio-only timing CSV: two exact sample rows, no picture, unsupported variants refused');

function twoAudioOnly(){
 const r=audioOnly();r.length=20;
 const t=r.tracks.audio;delete t.sourceTotal;
 t.sources=[{key:'audio-1',sourceTotal:76800},{key:'audio-2',sourceTotal:48000}];
 t.cuts=[{offset:1920,sourceStart:9600,length:5760,sourceKey:'audio-1'},
 {offset:11520,sourceStart:3840,length:7680,sourceKey:'audio-2'},
 {offset:23040,sourceStart:38400,length:5760,sourceKey:'audio-1'},
 {offset:34560,sourceStart:19200,length:3840,sourceKey:'audio-2'}];return r;
}
const twoOnly=csv(twoAudioOnly()).trimEnd().split('\r\n').map(r=>r.split(','));
const sourceColumn=twoOnly[0].indexOf('source_key');
assert.deepEqual(twoOnly.slice(1).map(r=>[r[sourceColumn],...r.slice(4,12).map(Number)]),[
 ['audio-1',1920,7680,9600,15360,5760,76800,9600,61440],
 ['audio-2',11520,19200,3840,11520,7680,48000,3840,36480],
 ['audio-1',23040,28800,38400,44160,5760,76800,38400,32640],
 ['audio-2',34560,38400,19200,23040,3840,48000,19200,24960]]);
for(const mutate of [r=>r.tracks.audio.cuts[0].sourceKey='audio-2',r=>r.tracks.audio.cuts.forEach(c=>c.sourceKey='audio-1'),
 r=>r.tracks.audio.cuts[1].sourceStart=48000,r=>r.tracks.audio.sources[1].sourceBits=24,
 r=>r.tracks.audio.sources.pop(),r=>r.tracks.audio.sourceTotal=48000,r=>delete r.tracks.audio.cuts[0].sourceKey,
 r=>r.tracks.audio.sources[0].private='no',r=>r.tracks.audio.sourceId='mixed',
 r=>r.tracks.audio.cuts.push({offset:38400,sourceStart:0,length:1920,sourceKey:'audio-1'}),
 r=>r.tracks.audio.cuts[1].linearGainPpm=500000]){
 const bad=twoAudioOnly();mutate(bad);assert.throws(()=>csv(bad),/structure/);
}
console.log('AAF audio-only two-original timing CSV: exact distinct source keys and handles, four hard cuts');
