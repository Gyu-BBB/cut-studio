/* Native magnetic-edge geometry, separate from edit state and the browser toggle. */
((root)=>{
'use strict';
// What an edit may stick to. Every kind can be switched off; the sequence start always counts.
const KINDS=Object.freeze(['clips','playhead','markers','captions','range']);
function targets({clips=[],tracks=[],markers=[],range=null,playhead=0,exclude=[],kinds=KINDS}){
 const on=new Set(kinds),skip=new Set(exclude),rows=[{kind:'origin',position:0}];
 if(on.has('playhead'))rows.push({kind:'playhead',position:playhead});
 const captionTracks=new Set(tracks.filter(track=>track.role==='caption').map(track=>track.id));
 for(const clip of clips){
  const caption=captionTracks.has(clip.trackId),name=caption?'caption':'clip';
  if(skip.has(clip.id)||!on.has(caption?'captions':'clips'))continue;
  rows.push({kind:name+'_start',position:clip.start,clipId:clip.id},
            {kind:name+'_end',position:clip.start+clip.duration,clipId:clip.id});
 }
 if(on.has('markers'))for(const marker of markers??[])rows.push({kind:'marker',position:marker.time,markerId:marker.id});
 if(on.has('range'))for(const [key,kind] of [['in','range_in'],['out','range_out']])
  if(Number.isFinite(range?.[key]))rows.push({kind,position:range[key]});
 return rows;
}
// Clip edges and the playhead only, without the user's choice of kinds.
function candidates(clips,playhead,exclude=null,companion=null){
 return targets({clips,playhead,exclude:[exclude,companion],kinds:['clips','playhead']});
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
// A moved clip has two edges. The nearer snap wins and the leading edge keeps a tie.
function planMove(start,length,fps,zoom,enabled,bypass,rows){
 const finish=start+length/fps;
 const lead=plan(start,fps,zoom,enabled,bypass,rows),tail=plan(finish,fps,zoom,enabled,bypass,rows);
 const gap=(hit,at)=>hit.match?Math.abs(hit.match.position-at):Infinity;
 if(tail.frame>=length&&gap(tail,finish)<gap(lead,start)-1e-9)return {...tail,frame:tail.frame-length,edge:'end'};
 return {...lead,edge:lead.match?'start':null};
}
const api=Object.freeze({KINDS,targets,candidates,plan,planMove});
if(typeof module==='object'&&module.exports)module.exports=api;
else root.CutStudioTimelineSnap=api;
})(globalThis);
