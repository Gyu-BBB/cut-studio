/* Native J/K/L transport geometry, independent of the browser's clock or media. */
((root)=>{
'use strict';
const limit=(n,a,b)=>Math.min(b,Math.max(a,n));
const MAX_RATE=8;
function nextRate(playing,rate,direction){
 return direction*(playing&&Math.sign(rate)===direction?Math.min(MAX_RATE,Math.abs(rate)*2):1);
}
function start(at,end,rate,fps,replayFromEnd=false){
 let position=limit(at,0,end);
 if(rate>0&&position>=end-.00001){
  if(replayFromEnd)position=0;
  else return {position:end,playing:false};
 }
 if(rate<0){
  if(position<=.00001)return {position:0,playing:false};
  if(position>=end-.00001)position=Math.max(0,end-1/fps);
 }
 return {position,playing:true};
}
function advance(next,end,rate){
 return {position:limit(next,0,end),playing:!(next>=end||next<=0&&rate<0)};
}
function plan(frame,endFrame,fps,currentRate,key,elapsedMillis,nativeEndSeconds=endFrame/fps){
 const end=nativeEndSeconds,at=frame/fps,display=position=>Math.max(0,Math.round(position*fps));
 if(key==='k')return {startFrame:frame,keyRate:0,projectedFrame:frame,projectedRate:0,stoppedAtBoundary:false};
 const rate=nextRate(currentRate!==0,currentRate,key==='j'?-1:1);
 const started=start(at,end,rate,fps);
 if(!started.playing)return {startFrame:display(started.position),keyRate:0,projectedFrame:display(started.position),projectedRate:0,stoppedAtBoundary:true};
 const projected=advance(started.position+elapsedMillis/1000*rate,end,rate);
 return {startFrame:display(started.position),keyRate:rate,projectedFrame:display(projected.position),projectedRate:projected.playing?rate:0,stoppedAtBoundary:!projected.playing};
}
const api=Object.freeze({nextRate,start,advance,plan});
if(typeof module==='object'&&module.exports)module.exports=api;else root.CutStudioTimelineShuttle=api;
})(globalThis);
