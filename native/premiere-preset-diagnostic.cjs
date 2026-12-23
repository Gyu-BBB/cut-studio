'use strict';
// Owned static parser only. Input is a bounded tree constructed by the local
// guarded XML decoder, not executable JavaScript or arbitrary file paths.
globalThis.window={};
require('../static/premiere-preset-inspect.js');
let size=0,chunks=[];
process.stdin.on('data',chunk=>{size+=chunk.length;if(size>512*1024){process.stdin.destroy();process.exitCode=1;return;}chunks.push(chunk);});
process.stdin.on('end',()=>{
 try{
   let count=0;
   function node(x,depth=0){
     if(++count>512||depth>16)throw Error();
     const attrs=x.attrs;
     return {tagName:x.tag,namespaceURI:x.ns,attributes:Object.keys(attrs),textContent:x.text,
       children:x.children.map(y=>node(y,depth+1)),hasAttribute:k=>Object.hasOwn(attrs,k),
       getAttribute:k=>Object.hasOwn(attrs,k)?attrs[k]:null};
   }
   const api=window.CutStudioPremierePreset;
   const root=node(JSON.parse(Buffer.concat(chunks).toString('utf8')));
   process.stdout.write(JSON.stringify(api.summarize(api.parseTree(root))));
 }catch{process.exitCode=1;}
});
