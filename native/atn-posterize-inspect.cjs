'use strict';
// Reuse the local browser parser without mounting UI or dispatching actions.
globalThis.window={};
require('../static/atn-inspect.js');
const MAX=4096;
const fail=()=>{throw Error('UNSUPPORTED_ACTION');};

function inspect(bytes){
  const {version,actions}=window.CutStudioATN.parse(bytes);
  if(version!==16||actions.length!==1)fail();
  const {steps,plan}=actions[0];
  if(steps.length!==1||!plan||plan.length!==1)fail();
  const step=steps[0],effect=plan[0];
  if(!['Pstr','posterization'].includes(step.id)||step.enabled!==true||step.dialog!==false||step.descriptor!==true||
     effect.type!=='posterize'||effect.enabled!==true||!Number.isInteger(effect.levels)||effect.levels<2||effect.levels>32)fail();
  return {kind:'approved_atn_posterize_preflight',version:16,nativeEffect:'posterize',levels:effect.levels,applied:false};
}

const chunks=[];let size=0;
process.stdin.on('data',chunk=>{
  size+=chunk.length;
  if(size>MAX){process.stdin.destroy();process.exitCode=1;return;}
  chunks.push(chunk);
});
process.stdin.on('end',()=>{
  try{process.stdout.write(JSON.stringify(inspect(Buffer.concat(chunks))));}
  catch{process.exitCode=1;}
});
