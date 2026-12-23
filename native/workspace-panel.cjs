'use strict';
const native=require('../static/panel-sizing.js');
let chunks=[],size=0;
process.stdin.on('data',chunk=>{size+=chunk.length;if(size>2048){process.stdin.destroy();process.exitCode=1;return;}chunks.push(chunk);});
process.stdin.on('end',()=>{
 try{
   const p=JSON.parse(Buffer.concat(chunks).toString('utf8'));
   if(!['color','audio','graphics'].includes(p.preset)||!['media','properties','timeline'].includes(p.panel))throw Error();
   for(const k of ['viewport_width','viewport_height','deck_width','workspace_height','delta'])if(!Number.isInteger(p[k]))throw Error();
   process.stdout.write(JSON.stringify(native.plan(p.viewport_width,p.viewport_height,p.deck_width,p.workspace_height,p.preset,p.panel,p.delta)));
 }catch{process.exitCode=1;}
});
