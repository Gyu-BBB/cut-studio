const assert=require('node:assert/strict');
const {tone,verifyPresentationTicks}=require('./benchmark_media_volume.cjs');
for(let hz=490;hz<=580;hz+=10){
 const b=Buffer.alloc(48000*2);
 for(let i=0;i<48000;i++)b.writeInt16LE(Math.round(3000*Math.sin(2*Math.PI*hz*i/48000+.7)),i*2);
 assert.ok(Math.abs(tone(b,.5,hz)-3000)<1);
 assert.ok(tone(b,.5,hz-10)<1);
 assert.ok(tone(b,.5,hz+10)<1);
}
console.log('The coherent 0.20s window separates all 10 Hz-spaced fixture tones.');

const n=18000,step=512,clock={time_base:'1/15360'};
const pts=Array.from({length:n},(_,i)=>[i*step,step]);
[pts[1],pts[2]]=[pts[2],pts[1]]; // decode order is not presentation order
verifyPresentationTicks(clock,pts,n);
for(const bad of [[-step,step],[n*step,step],[2*step+1,step],[3*step,step],[0,step+1]]){
 const rows=pts.slice();rows[0]=bad;
 assert.throws(()=>verifyPresentationTicks(clock,rows,n));
}
assert.throws(()=>verifyPresentationTicks(clock,pts.slice(1),n));
assert.throws(()=>verifyPresentationTicks({time_base:'1/1000'},pts,n));
console.log('18,000 exact 4K timeline presentation ticks: alternate packet order allowed; gaps, duplicates and mismatched durations refused.');
