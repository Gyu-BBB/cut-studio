'use strict';
const n=require('../static/dirty-guard.js');
let chunks=[],length=0;
process.stdin.on('data',c=>{length+=c.length;if(length>4096){process.stdin.destroy();process.exitCode=1;return;}chunks.push(c);});
process.stdin.on('end',()=>{
 try{
   const events=JSON.parse(Buffer.concat(chunks).toString('utf8'));
   if(!Array.isArray(events)||events.length<1||events.length>32)throw Error();
   process.stdout.write(JSON.stringify(n.simulate(events)));
 }catch{process.exitCode=1;}
});
