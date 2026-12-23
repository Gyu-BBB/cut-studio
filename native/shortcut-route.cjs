'use strict';
const n=require('../static/keyboard-shortcuts.js');
let chunks=[],length=0;
process.stdin.on('data',c=>{length+=c.length;if(length>4096){process.stdin.destroy();process.exitCode=1;return;}chunks.push(c);});
process.stdin.on('end',()=>{
 try{
   const p=JSON.parse(Buffer.concat(chunks).toString('utf8'));
   const event={...p.event,key:p.event.key==='Space'?' ':p.event.key,code:p.event.key==='Space'?'Space':''};
   process.stdout.write(JSON.stringify(n.route(n.defaults,event,p.context)));
 }catch{process.exitCode=1;}
});
