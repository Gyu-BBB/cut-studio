'use strict';
globalThis.window={};
require('../static/workspace-plan.js');
let chunks=[],size=0;
process.stdin.on('data',chunk=>{
  size+=chunk.length;if(size>1024){process.stdin.destroy();process.exitCode=1;return;}chunks.push(chunk);
});
process.stdin.on('end',()=>{
 try {
  const {preset,custom,viewport_width,viewport_height,deck_width,workspace_height}=JSON.parse(Buffer.concat(chunks).toString('utf8'));
  const {defaults,validCustom,plan}=window.CutStudioWorkspacePlan;
  const prefs=preset==='custom'?custom:defaults[preset];
  if(!validCustom(prefs)||!['edit','color','audio','graphics','custom'].includes(preset)||
     (preset!=='custom'&&custom!==null))throw Error();
  const result=plan(prefs,{viewportWidth:viewport_width,viewportHeight:viewport_height,width:deck_width,height:workspace_height});
  const {columns,rows,swap,useColumns,useRows,media,properties,time,center,minUpper}=result;
  process.stdout.write(JSON.stringify({preset,preferences:prefs,columns,rows,flipped:swap,columnOverrides:useColumns?
    {media,properties,center}:null,rowOverrides:useRows?{timeline:time,upperMinimum:minUpper}:null}));
 }catch{process.exitCode=1;}
});
