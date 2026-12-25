'use strict';
// Owned static parser only. Input is a bounded tree constructed by the local
// guarded XML decoder, not executable JavaScript or arbitrary file paths.
const args=process.argv.slice(2);
if(args.length&&!(args.length===1&&args[0]==='--reference'))process.exit(1);
const reference=args.length===1;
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
   const data=JSON.parse(Buffer.concat(chunks).toString('utf8'));
   if(reference){
     if(!Array.isArray(data)||data.length!==2)throw Error();
     const before=node(data[0]);count=0;const after=node(data[1]);
     const value=api.compareTrees(before,after);
     // The local UI shows recorded fields; MCP returns only a bounded aggregate.
     // No labels, value lexemes, object identifiers or private fields cross it.
     process.stdout.write(JSON.stringify({kind:'approved_premiere_preset_reference',
       status:value.status,differenceCount:value.differenceCount,beforeCoverage:value.beforeCoverage,
       afterCoverage:value.afterCoverage,unrepresentedContent:value.unrepresentedContent,
       recordedFieldsOnly:value.recordedFieldsOnly,wholePresetEquivalenceVerified:value.wholePresetEquivalenceVerified,
       rawUnitsUnverified:value.rawUnitsUnverified,applied:value.applied,valuesReturned:false,
       pathsReturned:false,actualHostVerified:false}));
   }else{
     const root=node(data);
     process.stdout.write(JSON.stringify(api.summarize(api.parseTree(root))));
   }
 }catch{process.exitCode=1;}
});
