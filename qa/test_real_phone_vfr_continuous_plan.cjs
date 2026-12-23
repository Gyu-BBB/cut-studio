'use strict';
const {test}=require('node:test'),assert=require('node:assert/strict');
const {CUTS,SECONDS,FRAMES,windows,audioWindows,clockIndex,matchFrame,corr}=require('./check_real_phone_vfr_continuous.cjs');
test('uninterrupted program uses four distinct nonsequential cuts and both sides of each seam',()=>{
 assert.equal(SECONDS,315);assert.equal(FRAMES,9450);
 assert.equal(CUTS.length,4);let last=0;
 for(const c of CUTS){assert.equal(c.start,last);last+=c.duration;assert.ok(c.sourceIn+c.duration<430.7);}
 assert.equal(last,SECONDS);assert.equal(windows().length,8);assert.equal(audioWindows().length,8);
 for(let i=1;i<CUTS.length;i++){
   assert.equal(windows()[2*i-1].programFrame+8,windows()[2*i].programFrame);
   assert.equal(audioWindows()[2*i-1].programStart+1,audioWindows()[2*i].programStart);
 }
 assert.equal(windows().at(-1).programFrame+8,FRAMES);
 assert.equal(audioWindows().at(-1).programStart+1,SECONDS);
 assert.equal(windows()[2].sourceFrame,6557);
});
test('independent clock predecessor survives long frame hold',()=>{
 const pts=[0,.033,.066,.16,.2],ref=[0,16,32,48,64].map(v=>Buffer.alloc(576,v));
 assert.equal(clockIndex(pts,.1),2);
 const result=matchFrame(pts,3,ref,0,ref[2]);
 assert.equal(result.expectedIndex,2);assert.equal(result.bestIndex,2);assert.equal(result.sourceTimeError,0);
});
test('PCM correlation recovers both signs of sample delay',()=>{
 const a=Buffer.alloc(48000*4),b=Buffer.alloc(a.length);
 let x=17;for(let i=0;i<48000;i++){x=(1664525*x+1013904223)>>>0;a.writeFloatLE(x/2**31-1,i*4);}
 a.copy(b,800*4,0,a.length-800*4);
 const r=corr(a,b);assert.equal(r.lag,800);assert.ok(r.corr>.9999);
 assert.equal(corr(b,a).lag,-800);
});
