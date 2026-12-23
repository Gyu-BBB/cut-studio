'use strict';
// No document, project state, localStorage or action runtime. Only fixed
// local native effect catalog search over the supplied synthetic context.
globalThis.window={};
require('../static/fx-stack.js');
const types=new Set(window.CutStudioFx.catalog().map(x=>x.type));
let chunks=[],size=0;
process.stdin.on('data',chunk=>{
  size+=chunk.length;
  if(size>2048){process.stdin.destroy();process.exitCode=1;return;}
  chunks.push(chunk);
});
process.stdin.on('end',()=>{
  try{
    const p=JSON.parse(Buffer.concat(chunks).toString('utf8'));
    if(!p||Object.keys(p).sort().join()!=='declared_favorites,favorites_only,language,query'||
      !['ko','en'].includes(p.language)||typeof p.query!=='string'||p.query.length>96||
      !Array.isArray(p.declared_favorites)||new Set(p.declared_favorites).size!==p.declared_favorites.length||
      !p.declared_favorites.every(t=>types.has(t))||typeof p.favorites_only!=='boolean')throw Error();
    process.stdout.write(JSON.stringify(window.CutStudioFx.searchCatalog(
      p.language,p.query,p.declared_favorites,p.favorites_only)));
  }catch{process.exitCode=1;}
});
