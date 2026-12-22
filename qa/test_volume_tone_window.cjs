const assert=require('node:assert/strict');
const {tone}=require('./benchmark_media_volume.cjs');
for(let hz=490;hz<=580;hz+=10){
 const b=Buffer.alloc(48000*2);
 for(let i=0;i<48000;i++)b.writeInt16LE(Math.round(3000*Math.sin(2*Math.PI*hz*i/48000+.7)),i*2);
 assert.ok(Math.abs(tone(b,.5,hz)-3000)<1);
 assert.ok(tone(b,.5,hz-10)<1);
 assert.ok(tone(b,.5,hz+10)<1);
}
console.log('The coherent 0.20s window separates all 10 Hz-spaced fixture tones.');
