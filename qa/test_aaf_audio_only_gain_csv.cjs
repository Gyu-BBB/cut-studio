'use strict';
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const context=vm.createContext({window:{}});
const root=path.resolve(__dirname,'..');
vm.runInContext(fs.readFileSync(path.join(root,'static/aaf-export.js'),'utf8'),context);
const csv=context.window.CutStudioAAFExport.timingCsv;
const cuts=[[1920,9600,5760,'audio-1',0],[11520,3840,7680,'audio-2',500000],[23040,38400,5760,'audio-1',2000000],[34560,19200,3840,'audio-2',undefined]];
function report(){return {mode:'offline-cuts',audioOnly:true,audioOnlyGain:true,fps:25,length:20,revision:'a'.repeat(64),compositionStartFrame:375,
 tracks:{audio:{editRate:[48000,1],unit:1920,sources:[{key:'audio-1',sourceTotal:76800},{key:'audio-2',sourceTotal:48000}],
 cuts:cuts.map(([offset,sourceStart,length,sourceKey,gain])=>({offset,sourceStart,length,sourceKey,...(gain===undefined?{}:{linearGainPpm:gain})}))}}};}
const data=csv(report()).trimEnd().split('\r\n').map(r=>r.split(',')),head=data[0];
assert.equal(data.length,5);assert.equal(head.at(-1),'linear_gain_ppm');
for(let i=0;i<cuts.length;i++){
 const [a,b,d,key,gain]=cuts[i],total=key==='audio-1'?76800:48000,row=Object.fromEntries(head.map((k,n)=>[k,data[i+1][n]]));
 assert.deepEqual([row.timeline_start,row.timeline_end_exclusive,row.source_start,row.source_end_exclusive,row.handle_before,row.handle_after].map(Number),[a,a+d,b,b+d,b,total-b-d]);
 assert.equal(row.source_key,key);assert.equal(row.linear_gain_ppm,gain===undefined?'':String(gain));assert.equal(row.composition_start_frame_ndf,'375');
}
for(const mutate of [r=>delete r.audioOnlyGain,r=>r.audioOnlyGain=false,r=>delete r.audioOnly,r=>r.tracks.audio.cuts.forEach(c=>delete c.linearGainPpm),
 r=>r.tracks.audio.cuts[0].linearGainPpm=1000000,r=>r.tracks.audio.cuts[0].linearGainPpm=2000001,r=>r.tracks.audio.cuts[0].linearGainPpm=true,
 r=>r.tracks.audio.trackGainPpm=500000,r=>r.tracks.audio.linearDissolveSamples=1920,r=>r.tracks.audio.cuts[0].sourceStart=76800]){
 const bad=report();mutate(bad);assert.throws(()=>csv(bad),/structure/);
}
const exportCode=fs.readFileSync(path.join(root,'static/aaf-export.js'),'utf8'),importCode=fs.readFileSync(path.join(root,'static/aaf-relink.js'),'utf8'),html=fs.readFileSync(path.join(root,'static/index.html'),'utf8');
for(const id of ['aaf-export-audio-only-gain','aaf-export-audio-only-gain-row','aaf-relink-audio-only-gain'])assert(html.includes('id="'+id+'"'));
assert(exportCode.includes('gain?{audioOnlyGain:true}:{}'));assert(exportCode.includes("latestGain?{'X-AAF-Audio-Only-Gain':'1'}:{}"));
assert(importCode.includes("gain?{'X-AAF-Audio-Only-Gain':'1'}:{}"));assert(importCode.includes("report.audioOnlyGain===true?{'X-AAF-Audio-Only-Gain':'1'}:{}"));
console.log('AAF gain CSV: 4 exact gain/handle rows and 10 invalid variants refused; static explicit mode contract');
