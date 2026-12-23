/* Native magnetic-edge geometry, separate from edit state and the browser toggle. */
((root)=>{
'use strict';
function candidates(clips,playhead,exclude=null,companion=null){
 const rows=[{kind:'origin',position:0},{kind:'playhead',position:playhead}];
 for(const clip of clips)if(clip.id!==exclude&&clip.id!==companion){
  rows.push({kind:'clip_start',position:clip.start,clipId:clip.id},
            {kind:'clip_end',position:clip.start+clip.duration,clipId:clip.id});
 }
 return rows;
}
function plan(target,fps,zoom,enabled,bypass,rows){
 const toleranceSeconds=Math.min(.17,8/zoom);
 let nearest=target,best=toleranceSeconds,match=null;
 if(enabled&&!bypass)for(const row of rows){
  const distance=Math.abs(row.position-target);
  if(distance<best){best=distance;nearest=row.position;match=row;}
 }
 return {frame:Math.floor(Math.max(0,nearest)*fps+.5+1e-8),match,toleranceSeconds};
}
const api=Object.freeze({candidates,plan});
if(typeof module==='object'&&module.exports)module.exports=api;
else root.CutStudioTimelineSnap=api;
})(globalThis);
