'use strict';
// Fixed local modules only; no project/browser/localStorage reads, no mount
// or action execution. Stdin contains only a typed search and static context.
globalThis.window={};
require('../static/fx-stack.js');
require('../static/command-search.js');
const controls=new Set(['project-save','project-open','project-new','playback-toggle','undo','redo','split-clip','export-format-open']);
let chunks=[],size=0;
process.stdin.on('data',chunk=>{
  size+=chunk.length;
  if(size>2048){process.stdin.destroy();process.exitCode=1;return;}
  chunks.push(chunk);
});
process.stdin.on('end',()=>{
  try{
    const p=JSON.parse(Buffer.concat(chunks).toString('utf8'));
    if(!p||Object.keys(p).sort().join()!=='available_controls,include_effects,language,query'||
       !['ko','en'].includes(p.language)||typeof p.query!=='string'||p.query.length>96||
       !Array.isArray(p.available_controls)||new Set(p.available_controls).size!==p.available_controls.length||
       !p.available_controls.every(c=>controls.has(c))||typeof p.include_effects!=='boolean')throw Error();
    const results=window.CutStudioCommands.searchStatic(p.language,p.query,p.available_controls,
       p.include_effects?window.CutStudioFx.catalog():[]);
    process.stdout.write(JSON.stringify(results));
  }catch{process.exitCode=1;}
});
