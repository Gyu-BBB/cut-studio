'use strict';
const native=require('../static/keyboard-shortcuts.js');
let chunks=[],size=0;
process.stdin.on('data',chunk=>{size+=chunk.length;if(size>4096){process.stdin.destroy();process.exitCode=1;return;}chunks.push(chunk);});
process.stdin.on('end',()=>{
  try{
    const p=JSON.parse(Buffer.concat(chunks).toString('utf8'));
    if(!['ko','en'].includes(p.language)||typeof p.query!=='string'||p.query.length>96||typeof p.has_modifiers!=='boolean')throw Error();
    const keys=p.profile==='defaults'?native.defaults:p.profile;
    if(!keys||Object.keys(keys).length!==native.editable.length||native.editable.some(a=>!native.allowed(keys[a]))||new Set(Object.values(keys)).size!==native.editable.length)throw Error();
    const event={key:p.proposed_key,code:p.proposed_key==='space'?'Space':'',shiftKey:p.has_modifiers};
    const result=native.validate(keys,p.action,event);
    process.stdout.write(JSON.stringify({kind:'native_shortcut_profile_preview',language:p.language,rows:native.rowsFor(keys,p.language,p.query),
      reason:result.reason,conflict:result.conflict,projectedProfile:result.next||null,readsLiveSettings:false,executesCommands:false}));
  }catch{process.exitCode=1;}
});
