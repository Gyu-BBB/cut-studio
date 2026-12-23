'use strict';
const brush=require('../static/brush-tip.js');
let chunks=[],size=0;
process.stdin.on('data',b=>{size+=b.length;if(size>131072){process.stdin.destroy();process.exitCode=1;return;}chunks.push(b);});
process.stdin.on('end',()=>{try{const s=JSON.parse(Buffer.concat(chunks).toString('utf8'));process.stdout.write(JSON.stringify(brush.inspect(s)));}catch{process.exitCode=1;}});
