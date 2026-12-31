/* KDL-CUT-07: exact half-open Extract on explicitly chosen ordinary tracks. */
(()=>{
'use strict';
const FPS=[24,25,30,50,60],MAX=1800,LIMIT=180;
const ROOT=new Set(['version','id','name','width','height','fps','assets','tracks','clips','markers','exportRange','mediaBin','projectMetadata','projectNotes','binEffects','masterEffects']);
// Fields of the feature modules do not take part in this edit.
const rootKeys=p=>p&&typeof p==='object'&&!Array.isArray(p)&&Object.keys(p).every(k=>ROOT.has(k)||globalThis.CutStudioFeatures?.rootFields.has(k)===true);
const TRACK=new Set(['id','name','type','muted','locked','syncRipple','audioGainDb','audioSolo','editOff','insertTarget','trackEffects']);
const CLIP=new Set(['id','trackId','kind','assetId','start','duration','sourceIn','x','y','scale','opacity','rotation','volume','brightness','contrast','saturation','cropLeft','cropRight','cropTop','cropBottom','maskShape','maskX','maskY','maskWidth','maskHeight','maskFeather','maskInvert','fadeIn','fadeOut','audioFadeIn','audioFadeOut','endX','endY','text','fontSize','fontFamily','textAlign','lineSpacing','color']);
const timed=c=>c.kind==='video'||c.kind==='audio';
const err=error=>({error});
const keys=(o,allowed)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).every(k=>allowed.has(k));
const id=s=>typeof s==='string'&&s.length>0&&s.length<=64&&!/[^A-Za-z0-9_-]/.test(s);
const frame=(x,fps)=>typeof x==='number'&&Number.isFinite(x)&&Math.abs(x*fps-Math.round(x*fps))<1e-6?Math.round(x*fps):null;
const intersect=(a,b,c,d)=>a<d&&c<b;
function plain(c){
 if(!keys(c,CLIP)||c.endX!=null||c.endY!=null||['fadeIn','fadeOut','audioFadeIn','audioFadeOut','maskFeather'].some(k=>Object.hasOwn(c,k)&&c[k]!==0)||
  Object.hasOwn(c,'maskShape')&&c.maskShape!=='none'||Object.hasOwn(c,'maskInvert')&&c.maskInvert!==false)return false;
 const bounds={x:[0,1],y:[0,1],scale:[.05,4],opacity:[0,1],rotation:[-180,180],volume:[0,2],brightness:[-.5,.5],contrast:[.5,1.5],saturation:[0,2],cropLeft:[0,.45],cropRight:[0,.45],cropTop:[0,.45],cropBottom:[0,.45],maskX:[0,1],maskY:[0,1],maskWidth:[.05,1],maskHeight:[.05,1]};
 for(const [k,[lo,hi]] of Object.entries(bounds))if(Object.hasOwn(c,k)&&!(typeof c[k]==='number'&&Number.isFinite(c[k])&&c[k]>=lo&&c[k]<=hi))return false;
 const textFields=['text','fontSize','fontFamily','textAlign','lineSpacing','color'];
 if(c.kind!=='text'&&textFields.some(k=>Object.hasOwn(c,k)))return false;
 if(c.kind==='text'){
  if(typeof c.text!=='string'||Array.from(c.text).length>240||/[\x00-\x08\x0b-\x1f\uD800-\uDFFF]/u.test(c.text))return false;
  if(Object.hasOwn(c,'fontSize')&&!(Number.isInteger(c.fontSize)&&c.fontSize>=16&&c.fontSize<=240))return false;
  if(Object.hasOwn(c,'lineSpacing')&&!(Number.isInteger(c.lineSpacing)&&c.lineSpacing>=0&&c.lineSpacing<=120))return false;
  if(Object.hasOwn(c,'textAlign')&&!['left','center','right'].includes(c.textAlign))return false;
  if(Object.hasOwn(c,'fontFamily')&&!(typeof c.fontFamily==='string'&&['Apple SD Gothic Neo','AppleGothic','AppleMyungjo','Arial','Georgia','Times New Roman'].includes(c.fontFamily)))return false;
  if(Object.hasOwn(c,'color')&&!(typeof c.color==='string'&&c.color.length===7&&/^#[0-9a-fA-F]{6}$/.test(c.color)))return false;
 }
 return true;
}
function plan(p,targetIds,newIds,mode='extract'){
 if(!['extract','insert-gap','remove-gap'].includes(mode))return err('mode');
 if(!rootKeys(p)||p.version!==1||!FPS.includes(p.fps)||!Array.isArray(p.tracks)||!Array.isArray(p.clips)||p.clips.length>LIMIT||p.tracks.length<1||p.tracks.length>16||!Array.isArray(p.assets)||p.assets.length>500)return err('special');
 const fps=p.fps,cap=MAX*fps,start=frame(p.exportRange?.in,fps),end=frame(p.exportRange?.out,fps);
 if(start===null||end===null||start<0||end<=start||end>cap)return err('range');
 const tracks=new Map(),assets=new Map(),seen=new Set(),rows=[];
 for(const t of p.tracks){if(!keys(t,TRACK)||!id(t.id)||tracks.has(t.id)||!['visual','audio'].includes(t.type)||Object.hasOwn(t,'locked')&&typeof t.locked!=='boolean')return err('special');tracks.set(t.id,t);}
 if(!Array.isArray(targetIds)||!targetIds.length||targetIds.length>16||new Set(targetIds).size!==targetIds.length||targetIds.some(t=>!tracks.has(t)))return err('target');
 const targets=new Set(targetIds);if(targetIds.some(t=>tracks.get(t).locked))return err('locked');
 for(const a of p.assets){if(!a||!id(a.id)||assets.has(a.id))return err('source');assets.set(a.id,a);}
 for(const c of p.clips){
  if(!plain(c)||!id(c.id)||seen.has(c.id))return err('special');seen.add(c.id);
  const t=tracks.get(c.trackId),a=frame(c.start,fps),d=frame(c.duration,fps),src=frame(c.sourceIn,fps);
  if(!t||!['video','image','audio','text'].includes(c.kind)||(t.type==='audio')!==(c.kind==='audio')||a===null||d===null||src===null||a<0||d<1||a+d>cap||src<0)return err('geometry');
  if(c.kind==='text'){if(Object.hasOwn(c,'assetId'))return err('source');}
  else{const asset=assets.get(c.assetId);if(!asset||asset.type!==c.kind)return err('source');if(timed(c)&&(!(typeof asset.duration==='number'&&Number.isFinite(asset.duration))||src+d>Math.floor(asset.duration*fps+1e-6)))return err('source');}
  if(!timed(c)&&src!==0)return err('geometry');rows.push({c,a,b:a+d,src});
 }
 if(!newIds||typeof newIds!=='object'||Array.isArray(newIds)||Object.keys(newIds).length!==targetIds.length||targetIds.some(t=>!Object.hasOwn(newIds,t)||!id(newIds[t])||seen.has(newIds[t]))||new Set(Object.values(newIds)).size!==targetIds.length)return err('identity');
 if((mode==='insert-gap'?start:end)>Math.max(0,...rows.map(r=>r.b)))return err('range');
 for(const t of targetIds){const lane=rows.filter(r=>r.c.trackId===t);if(lane.some((r,i)=>lane.slice(i+1).some(s=>intersect(r.a,r.b,s.a,s.b))))return err('overlap');}
 const changes=[],clips=[],split=new Set(),length=end-start;
 if(mode!=='extract'){
  // Explicit space operations never split or remove material. Fail the
  // whole edit on any checked lane with material in the affected boundary.
  for(const {c,a,b} of rows)if(targets.has(c.trackId)&&
    (mode==='insert-gap'?a<start&&start<b:intersect(a,b,start,end)))return err('occupied');
  const delta=mode==='insert-gap'?length:-length,threshold=mode==='insert-gap'?start:end;
  for(const {c,a,b,src} of rows){
   if(!targets.has(c.trackId)||a<threshold){clips.push(c);continue;}
   if(a+delta<0||b+delta>cap)return err('range');
   clips.push({...c,start:(a+delta)/fps});
   changes.push({id:c.id,trackId:c.trackId,before:[a,b],kept:[{id:c.id,start:a+delta,end:b+delta,sourceIn:src}]});
  }
  if(!changes.length)return err('empty');
  return {trackIds:targetIds.slice(),start,end,length,clips,changes,mode};
 }
 for(const r of rows){const {c,a,b,src}=r;
  if(!targets.has(c.trackId)||b<=start){clips.push(c);continue;}
  // Segments retain original source coordinates; only material at or after
  // the original Out moves left by the full removed duration.
  const parts=[];
  if(a<start)parts.push([a,start]);
  if(b>end)parts.push([Math.max(a,end),b]);
  if(parts.length===2){if(split.has(c.trackId))return err('overlap');split.add(c.trackId);}
  const kept=parts.map(([left,right],i)=>({...c,id:i?newIds[c.trackId]:c.id,start:(left>=end?left-length:left)/fps,duration:(right-left)/fps,sourceIn:timed(c)?(src+left-a)/fps:0}));
  clips.push(...kept);changes.push({id:c.id,trackId:c.trackId,before:[a,b],kept:parts.map(([left,right],i)=>({id:i?newIds[c.trackId]:c.id,start:left>=end?left-length:left,end:right-(left>=end?length:0),sourceIn:timed(c)?src+left-a:0}))});
 }
 if(!changes.length)return err('empty');if(clips.length>LIMIT)return err('limit');
 return {trackIds:targetIds.slice(),start,end,length,clips,changes};
}

// ---------------------------------------------------------------------------
// General interval engine, for every kind of clip and for several tracks.
// An edit is described per track by the pieces of the sequence that stay:
// {from,to,delta} in frames, sorted; whatever no piece covers is removed.
// reshape() only plans; applyPlan() is the only function that changes a project.
// ---------------------------------------------------------------------------
const LINKS=['transition','audioCrossfade'];
const toFrames=(seconds,fps)=>Math.floor(Number(seconds)*fps+.5+1e-8);
const solid=lane=>lane.filter(q=>q.from<q.to);
const pieces=Object.freeze({
  lift:(start,end,cap)=>solid([{from:0,to:start,delta:0},{from:end,to:cap,delta:0}]),
  extract:(start,end,cap)=>solid([{from:0,to:start,delta:0},{from:end,to:cap,delta:start-end}]),
  shift:(at,delta,cap)=>solid([{from:0,to:at,delta:0},{from:at,to:cap,delta}]),
  close(gaps,cap){
    const lane=[];let at=0,delta=0;
    for(const [start,end] of gaps){lane.push({from:at,to:start,delta});delta-=end-start;at=end;}
    lane.push({from:at,to:cap,delta});
    return solid(lane);
  }
});
const isWhole=row=>row.parts.length===1&&row.parts[0].from===row.start&&row.parts[0].to===row.end;
const isStill=row=>isWhole(row)&&row.parts[0].delta===0;
const startPart=row=>row.parts.find(q=>q.from===row.start);
const endPart=row=>row.parts.find(q=>q.to===row.end);
const sameParts=(a,b)=>a.parts.length===b.parts.length&&a.parts.every((q,i)=>q.from===b.parts[i].from&&q.to===b.parts[i].to&&q.delta===b.parts[i].delta);

// split: cut a clip wherever a piece ends. stay: a clip belongs to the piece that
// holds its first frame. empty: a clip outside or across the pieces is an error.
function partsOf(row,lane,cut){
  if(cut==='stay'){
    const home=lane.find(q=>q.from<=row.start&&row.start<q.to);
    return home?[{from:row.start,to:row.end,delta:home.delta}]:null;
  }
  const parts=solid(lane.map(q=>({from:Math.max(row.start,q.from),to:Math.min(row.end,q.to),delta:q.delta})));
  return cut==='empty'&&!isWhole({...row,parts})?null:parts;
}
function readRows(p,lanes,cut){
  const cap=MAX*p.fps,rows=new Map();
  for(const [order,clip] of p.clips.entries()){
    const start=toFrames(clip.start,p.fps),end=start+toFrames(clip.duration,p.fps),row={clip,order,start,end,parts:null};
    if(!Number.isInteger(start)||!Number.isInteger(end)||start<0||end<=start||end>cap)return {error:'geometry',id:clip.id};
    const lane=lanes.get(clip.trackId);
    row.parts=lane?partsOf(row,lane,cut):[{from:start,to:end,delta:0}];
    if(!row.parts)return {error:'occupied',id:clip.id};
    if(row.parts.some(q=>q.from+q.delta<0||q.to+q.delta>cap))return {error:'outside',id:clip.id};
    rows.set(clip.id,row);
  }
  return {rows};
}
// A constant speed keeps showing the same source frames after a cut only where the
// source position at the cut is a whole frame.
function rateProblem(row){
  const rate=row.clip.ratePercent??100;
  for(const at of row.parts.flatMap(q=>[q.from,q.to]).filter(at=>at>row.start&&at<row.end)){
    if((at-row.start)*rate%100===0)continue;
    const fits=[];
    for(let step=1;fits.length<2&&step<=100;step++)
      for(const near of [at-step,at+step])if(fits.length<2&&(near-row.start)*rate%100===0)fits.push(near);
    return {error:'rate',id:row.clip.id,rate,near:fits.sort((a,b)=>a-b)};
  }
  return null;
}
function cutProblem(row){
  const c=row.clip;
  if(isWhole(row)||!row.parts.length)return null;
  if(c.speedCurve||c.frameInterpolation||c.maskSourceSpan)return {error:'retimed',id:c.id};
  if(c.stabilization)return {error:'stabilized',id:c.id};
  if(c.maskFrameEdits?.length||c.maskSimilarity?.length||(c.maskShape==='polygon'&&c.maskKeys?.length))return {error:'mask',id:c.id};
  return rateProblem(row);
}
function groupProblem(p,rows){
  for(const group of p.clipGroups??[]){
    const members=group.members.map(m=>rows.get(m.clipId)).filter(Boolean);
    if(members.every(isStill))continue;
    if(!members.every(isWhole)||members.some(r=>r.parts[0].delta!==members[0].parts[0].delta))
      return {error:'group',id:members.find(r=>!isStill(r)).clip.id};
  }
  return null;
}
function linkProblem(rows){
  for(const row of rows.values()){
    const mate=rows.get(row.clip.avPeerId);
    if(mate&&!isStill(row)&&!sameParts(row,mate))return {error:'linked',id:row.clip.id,otherId:mate.clip.id,trackId:mate.clip.trackId};
  }
  return null;
}
// The earlier clip of a transition or audio crossfade that is in effect now, or null.
function partnerInEffect(row,key,rows){
  const link=row.clip[key],from=rows.get(link?.fromId);
  if(!from||from.clip.trackId!==row.clip.trackId||from.order>=row.order&&key==='transition')return null;
  if(from.start>=row.start||from.end<=row.start||from.end>row.end||key==='audioCrossfade'&&from.end===row.end)return null;
  const length=from.clip.start+from.clip.duration-row.clip.start;
  if(Math.abs(length-(link.overlapDuration??link.duration))>=1e-4)return null;
  for(const other of rows.values())
    if(other!==row&&other!==from&&other.clip.trackId===row.clip.trackId&&other.start<from.end&&row.start<other.end)return null;
  return from;
}
function overlapSurvives(row,from,key){
  const first=startPart(row),last=endPart(from);
  return !!first&&!!last&&first.delta===last.delta&&last.from<row.start&&(key==='audioCrossfade'?first.to>from.end:first.to>=from.end);
}
// Fade-in over an earlier overlapping picture clip is the app's older cross dissolve.
function dissolveProblem(rows){
  const visual=[...rows.values()].filter(r=>r.clip.kind!=='audio');
  for(const row of visual){
    if(!(row.clip.fadeIn>0)||!startPart(row))continue;
    const under=visual.find(r=>r.clip.trackId===row.clip.trackId&&r.order<row.order&&r.start<row.start&&row.start<r.end&&
      r.parts.every(q=>q.delta!==startPart(row).delta||q.to<=row.start||q.from>row.start));
    if(under)return {error:'transition',id:row.clip.id,otherId:under.clip.id};
  }
  return null;
}
function overlapProblem(rows,lanes){
  for(const trackId of lanes.keys()){
    const parts=[...rows.values()].filter(r=>r.clip.trackId===trackId).flatMap(r=>r.parts.map(q=>({id:r.clip.id,...q})));
    for(const [i,a] of parts.entries())for(const b of parts.slice(i+1)){
      const before=Math.min(a.to,b.to)-Math.max(a.from,b.from);
      const after=Math.min(a.to+a.delta,b.to+b.delta)-Math.max(a.from+a.delta,b.from+b.delta);
      if(after>Math.max(0,before))return {error:'overlap',id:a.id,otherId:b.id};
    }
  }
  return null;
}
// A matte picture has to be the only clip of its track and cover the clip it masks.
function matteProblem(rows){
  for(const row of rows.values()){
    const trackId=row.clip.trackMatte?.track,sources=[...rows.values()].filter(r=>r.clip.trackId===trackId),matte=sources[0];
    if(!trackId||sources.length!==1||!row.parts.length||matte.start>row.start||matte.end<row.end)continue;
    const cover=matte.parts[0];
    if(matte.parts.length!==1||row.parts.some(q=>q.from+q.delta<cover.from+cover.delta||q.to+q.delta>cover.to+cover.delta))
      return {error:'matte',id:row.clip.id,otherId:matte.clip.id,trackId};
  }
  return null;
}
function relinkPairs(rows){
  const relinks=[];
  for(const row of rows.values()){
    const mate=rows.get(row.clip.avPeerId);
    if(!mate)continue;
    for(const [i,part] of row.parts.entries()){
      if(!i)continue;
      relinks.push({id:part.id,key:'avPeerId',value:mate.parts[i].id});
      if(row.clip.kind==='audio')relinks.push({id:part.id,key:'avOriginId',value:mate.parts[i].id});
    }
  }
  return relinks;
}
function placeFrame(at,lane){
  const home=lane.find(q=>q.from<=at&&at<q.to);
  if(home)return at+home.delta;
  const next=lane.find(q=>q.from>at),last=lane.at(-1);
  return next?next.from+next.delta:last?last.to+last.delta:0;
}
function planMarkers(p,lane){
  return (p.markers??[]).filter(m=>m.fixed!==true).map(m=>{
    const before=toFrames(m.time,p.fps);
    return {id:m.id,before,after:placeFrame(before,lane),joined:!lane.some(q=>q.from<=before&&before<=q.to)};
  }).filter(r=>r.before!==r.after);
}
function shortensFade(row,fps){
  const c=row.clip;
  return !isWhole(row)&&row.parts.some(q=>{
    const half=(q.to-q.from)/fps/2;
    return q.from===row.start&&[c.fadeIn,c.audioFadeIn].some(v=>v>half)||q.to===row.end&&[c.fadeOut,c.audioFadeOut].some(v=>v>half);
  });
}
// Transitions and crossfades that are in effect and touched by the edit.
function touchedLinks(rows){
  return [...rows.values()].flatMap(row=>LINKS.map(key=>({row,key,from:partnerInEffect(row,key,rows)})))
    .filter(({row,from})=>from&&!(isStill(row)&&isStill(from)))
    .map(link=>({...link,survives:overlapSurvives(link.row,link.from,link.key)}));
}
// lanes: Map(trackId => pieces). markerLane: pieces that markers follow, or null.
// keepLinks: refuse an edit that breaks a transition instead of removing the transition.
// extra: how many clips the caller adds in the same step.
function reshape(p,{lanes,cut='split',keepLinks=false,markerLane=null,adjustMarkers=rows=>rows,newId,extra=0}){
  const tracks=new Map(p.tracks.map(t=>[t.id,t]));
  if(!lanes.size||[...lanes.keys()].some(t=>!tracks.has(t)))return err('target');
  for(const trackId of lanes.keys())if(tracks.get(trackId).locked)return {error:'locked',trackId};
  const read=readRows(p,lanes,cut);
  if(read.error)return read;
  const rows=read.rows,all=[...rows.values()];
  for(const row of all){const problem=cutProblem(row);if(problem)return problem;}
  const problem=groupProblem(p,rows)??linkProblem(rows)??(cut==='stay'?dissolveProblem(rows)??overlapProblem(rows,lanes):null)??matteProblem(rows);
  if(problem)return problem;
  if(all.reduce((n,r)=>n+r.parts.length,extra)>LIMIT)return err('limit');
  const links=touchedLinks(rows),broken=links.filter(l=>!l.survives);
  if(keepLinks&&broken.length)return {error:'transition',id:broken[0].row.clip.id,otherId:broken[0].from.clip.id};
  for(const row of all)for(const [i,part] of row.parts.entries())part.id=i?newId():row.clip.id;
  const drops=broken.filter(l=>startPart(l.row)).map(l=>({id:l.row.clip.id,key:l.key}));
  const relinks=[...relinkPairs(rows),...links.filter(l=>l.survives&&endPart(l.from).id!==l.from.clip.id)
    .map(l=>({id:l.row.clip.id,key:l.key,fromId:endPart(l.from).id}))];
  const notes=[...broken.filter(l=>l.row.parts.length).map(l=>({kind:l.key,id:l.row.clip.id})),
    ...all.filter(r=>shortensFade(r,p.fps)).map(r=>({kind:'fade',id:r.clip.id}))];
  const markers=markerLane?adjustMarkers(planMarkers(p,markerLane)):[];
  if(markers.some(m=>m.after<0||m.after>MAX*p.fps))return err('outside');
  const edits=all.filter(r=>!isStill(r)).map(r=>({id:r.clip.id,trackId:r.clip.trackId,before:[r.start,r.end],
    parts:r.parts.map(q=>({id:q.id,from:q.from,to:q.to,start:q.from+q.delta}))}));
  if(!edits.length&&!markers.length)return err('empty');
  const changed=new Set(edits.map(e=>e.id));
  const grouped=(p.clipGroups??[]).some(g=>g.members.some(m=>changed.has(m.clipId)));
  return {trackIds:[...lanes.keys()],grouped,edits,relinks,drops,notes,markers};
}

// First source frame of both sides of a cut, so that each keeps showing the frames
// that the whole clip showed at the same place.
function cutSources(c,leftFrames,rightFrames,fps){
  if(!timed(c))return [0,0];
  const source=toFrames(c.sourceIn,fps);
  return c.reverseVideo?[source+rightFrames,source]:[source,source+leftFrames*(c.ratePercent??100)/100];
}
function splitKeys(left,right,ratio){
  const motion=globalThis.CutStudioMotion,transform=globalThis.CutStudioTransformKeys;
  for(const [field,tool] of [['motionKeys',motion],['maskKeys',motion],['transformKeys',transform]]){
    const pair=tool?.split(left[field],ratio);
    if(pair)[left[field],right[field]]=pair;
  }
}
// Cuts one clip. `kept` names what survives: 'clip' (left side), 'other' (right side)
// or 'both'. A kept `c` stays the same object, so its ID and every field of other
// features survive; the opposite side is a copy with `id`, which is returned.
function divide(c,leftFrames,{fps,onSplit},id,kept){
  const start=toFrames(c.start,fps),length=toFrames(c.duration,fps),rightFrames=length-leftFrames,ratio=leftFrames/length;
  const copy=JSON.parse(JSON.stringify(c));copy.id=id;
  const [left,right]=kept==='other'?[copy,c]:[c,copy],[leftSource,rightSource]=cutSources(c,leftFrames,rightFrames,fps);
  Object.assign(right,{start:(start+leftFrames)/fps,duration:rightFrames/fps,sourceIn:rightSource/fps});
  if(left.endX!=null||left.endY!=null){
    right.x=left.x+((left.endX??left.x)-left.x)*ratio;right.y=left.y+((left.endY??left.y)-left.y)*ratio;
    left.endX=right.x;left.endY=right.y;
  }
  splitKeys(left,right,ratio);
  onSplit({clip:left,other:right,ratio,leftFrames,rightFrames,kept});
  Object.assign(left,{duration:leftFrames/fps,sourceIn:leftSource/fps});
  for(const [side,gone] of [[left,['fadeOut','audioFadeOut']],[right,['fadeIn','audioFadeIn']]])for(const k of gone)if(side[k])side[k]=0;
  for(const side of [left,right])for(const k of ['fadeIn','fadeOut','audioFadeIn','audioFadeOut'])
    if(side[k])side[k]=Math.min(side[k],side.duration/2);
  for(const key of LINKS)delete right[key];
  return copy;
}
function carve(c,edit,tools){
  const {before:[start,end],parts}=edit,out=[];
  let rest=c,at=start;
  for(const [i,part] of parts.entries()){
    if(part.from>at)divide(rest,part.from-at,tools,tools.newId(),'other');
    const piece=rest,next=parts[i+1];
    if(part.to<end)rest=divide(piece,part.to-part.from,tools,next?next.id:tools.newId(),next?'both':'clip');
    out.push({piece,start:part.start});at=part.to;
  }
  return out.map(row=>{row.piece.start=row.start/tools.fps;return row.piece;});
}
function applyPlan(p,result,{newId,onSplit=()=>{}}){
  const edits=new Map(result.edits.map(e=>[e.id,e])),tools={fps:p.fps,newId,onSplit};
  p.clips=p.clips.flatMap(c=>edits.has(c.id)?carve(c,edits.get(c.id),tools):[c]);
  const clips=new Map(p.clips.map(c=>[c.id,c]));
  for(const {id:target,key} of result.drops)delete clips.get(target)[key];
  for(const {id:target,key,value,fromId} of result.relinks){
    const c=clips.get(target);
    c[key]=fromId?{...c[key],fromId}:value;
  }
  const markers=new Map(result.markers.map(m=>[m.id,m]));
  for(const m of p.markers??[]){
    const row=markers.get(m.id);
    if(row)Object.assign(m,{time:row.after/p.fps},row.patch);
  }
  return p;
}
// One undo step. Groups are checked on a copy first, so a refused edit changes nothing.
function commitPlan(host,result,names,also){
  const F=window.CutStudioFeatures;
  const draft=applyPlan(host.clone(host.project),result,{newId:host.uid});
  if(result.grouped&&!host.groups.valid(draft))return false;
  const step=()=>{
    applyPlan(host.project,result,{newId:host.uid,onSplit:detail=>F.emit('split',detail)});
    also?.(host.project);
    if(host.selected&&!host.project.clips.some(c=>c.id===host.selected))host.select(null,false);
    host.releaseAll();
  };
  if(result.grouped)host.mutateGrouped(step,true,names);else host.mutate(step,names);
  host.refreshMarkers();
  return true;
}

// Empty runs before the last clip: common to all the tracks, or for each track alone.
function gapsOf(p,trackIds,common=true){
  return (common?[trackIds]:trackIds.map(t=>[t])).flatMap(ids=>{
    const spans=p.clips.filter(c=>ids.includes(c.trackId)).map(c=>{
      const start=toFrames(c.start,p.fps);return [start,start+toFrames(c.duration,p.fps)];
    }).sort((a,b)=>a[0]-b[0]);
    const gaps=[];let at=0;
    for(const [start,end] of spans){if(start>at)gaps.push({trackIds:ids,start:at,end:start});at=Math.max(at,end);}
    return gaps;
  });
}
function rangeFrames(p){
  const start=frame(p.exportRange?.in,p.fps),end=frame(p.exportRange?.out,p.fps);
  return start!==null&&end!==null&&start>=0&&start<end&&end<=MAX*p.fps?{start,end}:null;
}
// The preview and the confirmed edit have to use the same new IDs.
function idPool(makeId){
  const ids=[];
  return ()=>{let next=0;return ()=>{ids[next]??=makeId();return ids[next++];};};
}

const reasons={
  target:()=>['대상 트랙을 하나 이상 고르세요.','Choose at least one target track.'],
  range:()=>['정확한 프레임 경계의 시작·끝 구간을 지정하세요.','Set exact frame-aligned In/Out boundaries.'],
  empty:()=>['이 범위에는 바뀔 클립이 없어요.','Nothing changes in this range.'],
  limit:()=>['클립 수 한도('+LIMIT+'개)를 넘어요.','This exceeds the limit of '+LIMIT+' clips.'],
  outside:()=>['30분 범위를 벗어나는 클립이나 마커가 있어요.','A clip or marker would leave the 30-minute range.'],
  locked:n=>['‘'+n.track+'’ 트랙이 잠겨 있어 편집하지 않았어요.','Track "'+n.track+'" is locked. Nothing was changed.'],
  geometry:n=>['‘'+n.clip+'’ 클립의 프레임 위치를 확인하지 못했어요.','The frame position of "'+n.clip+'" is not valid.'],
  occupied:n=>['그 자리에 ‘'+n.clip+'’ 클립이 있어요. 클립을 자르거나 지우지 않았어요.','"'+n.clip+'" is in the way. No clip was cut or deleted.'],
  retimed:n=>['‘'+n.clip+'’ 클립은 속도 곡선이나 프레임 보간을 쓰고 있어 중간에서 나눌 수 없어요.','"'+n.clip+'" uses a speed curve or frame interpolation and cannot be cut.'],
  rate:n=>['‘'+n.clip+'’ 클립은 속도가 '+n.rate+'%라 이 프레임에서 정확히 나눌 수 없어요. '+n.near.join('프레임이나 ')+'프레임을 쓰세요.','"'+n.clip+'" plays at '+n.rate+'% and cannot be cut exactly here. Use frame '+n.near.join(' or ')+'.'],
  stabilized:n=>['‘'+n.clip+'’ 클립의 손떨림 보정을 먼저 해제하세요.','Remove stabilization from "'+n.clip+'" first.'],
  mask:n=>['‘'+n.clip+'’ 클립의 프레임별 마스크 보정이나 마스크 추적을 먼저 지우세요.','Remove per-frame mask edits or mask tracking from "'+n.clip+'" first.'],
  group:n=>['‘'+n.clip+'’ 클립의 그룹은 통째로 움직일 때만 함께 편집할 수 있어요. 그룹의 트랙을 모두 고르거나 그룹을 해제하세요.','The group of "'+n.clip+'" can only move as a whole. Include all of its tracks or ungroup it.'],
  linked:n=>['‘'+n.clip+'’ 클립은 ‘'+n.track+'’ 트랙의 클립과 연결돼 있어요. 두 트랙을 함께 고르거나 연결을 해제하세요.','"'+n.clip+'" is linked to a clip on track "'+n.track+'". Include both tracks or unlink them.'],
  overlap:n=>['‘'+n.clip+'’ 클립과 ‘'+n.other+'’ 클립이 겹치게 돼요.','"'+n.clip+'" and "'+n.other+'" would overlap.'],
  transition:n=>['‘'+n.other+'’ 클립과 ‘'+n.clip+'’ 클립 사이의 전환이 깨져요. 전환을 먼저 지우거나 위치를 바꾸세요.','The transition between "'+n.other+'" and "'+n.clip+'" would break. Remove it or choose another position.'],
  matte:n=>['‘'+n.clip+'’ 클립의 매트 트랙 ‘'+n.track+'’이 클립을 덮지 못하게 돼요.','The matte track "'+n.track+'" would no longer cover "'+n.clip+'".'],
  stale:()=>['프로젝트가 바뀌었어요. 다시 미리보기를 실행하세요.','Project changed. Preview again.']
};
function explain(p,problem,{label,text}){
  const clip=key=>{const c=p.clips.find(x=>x.id===key);return c?label(c):'';},track=p.tracks.find(t=>t.id===problem.trackId)?.name??'';
  return text(...reasons[problem.error]({...problem,clip:clip(problem.id),other:clip(problem.otherId),track}));
}
const span=(a,b)=>a+'–'+b;
const signed=n=>(n>0?'+':'−')+Math.abs(n);
// The strict results list {kept} without the original place of each piece.
function editsOf(result){
  if(result.edits)return result.edits;
  const moved=at=>!result.length?0:result.mode==='insert-gap'?result.length:result.mode||at>=result.start?-result.length:0;
  return result.changes.map(c=>({id:c.id,trackId:c.trackId??result.trackId,before:c.before,
    parts:c.kept.map(k=>({id:k.id,from:k.start-moved(k.start),to:k.end-moved(k.start),start:k.start}))}));
}
// Every change as one readable line, in frames.
function describe(p,result,{label,text}){
  const clips=new Map(p.clips.map(c=>[c.id,c])),names=new Map(p.tracks.map(t=>[t.id,t.name]));
  const lines=editsOf(result).map(e=>{
    const kept=e.parts.map(q=>span(q.start,q.start+q.to-q.from)+(q.start===q.from?'':' ('+signed(q.start-q.from)+')'));
    return names.get(e.trackId)+' · '+label(clips.get(e.id))+' · '+span(...e.before)+' → '+
      (kept.length?kept.join(' / '):text('제거','removed'))+(kept.length>1?' · '+text('나눔','split'):'');
  });
  const noteText={transition:['전환이 해제돼요','the transition is removed'],audioCrossfade:['오디오 크로스페이드가 해제돼요','the audio crossfade is removed'],
    fade:['페이드가 짧아져요','the fade gets shorter']};
  for(const n of result.notes??[])lines.push(label(clips.get(n.id))+' · '+text(...noteText[n.kind]));
  for(const m of result.markers??[])
    lines.push(text('마커','Marker')+' ‘'+p.markers.find(x=>x.id===m.id).name+'’ · '+m.before+' → '+m.after+
      (m.joined?' · '+text('사라진 구간에 있어 이어지는 지점으로 옮겨요','was inside the removed range, moves to the join'):''));
  return lines;
}
const editable=t=>t.locked!==true&&t.editOff!==true;
const trackState=(t,text)=>t.locked?text('잠김','locked'):t.editOff?text('편집 꺼짐','editing off'):'';
// Tracks that an edit leaves alone, each with the reason.
function untouched(p,trackIds,text){
  return p.tracks.filter(t=>!trackIds.includes(t.id)).map(t=>t.name+' ('+(trackState(t,text)||text('고르지 않음','not chosen'))+')');
}
const MARKER_KEY='cutStudioRippleMarkers';
const markersFollow=()=>{try{return localStorage.getItem(MARKER_KEY)!=='0';}catch{return true;}};
function setMarkersFollow(on){try{localStorage.setItem(MARKER_KEY,on?'1':'0');}catch{}}
const adjustMarkers=p=>rows=>window.CutStudioFeatures?.filter('rippleMarkers',rows,{project:p})??rows;

const words={
  ko:{title:'구간 추출 · 공백 (뒤 클립 이동)',operation:'범위 작업',extract:'구간 추출',insert:'공백 삽입',remove:'공백 제거',
    note:'선택한 트랙만 시작~끝 구간을 제거하고, 뒤의 클립은 구간 길이만큼 당겨요. 경계에 걸친 클립은 나눠요. 고르지 않은 트랙, 잠긴 트랙, 편집을 끈 트랙과 노트는 그대로예요.',
    insertNote:'구간 시작에 구간 길이만큼 공백을 삽입하고 선택한 트랙의 뒤 클립만 이동해요. 시작을 가로지르는 클립이 있으면 적용하지 않아요. 클립을 나누며 공백을 넣으려면 공백 도구를 쓰세요.',
    removeNote:'선택 트랙의 지정 구간이 완전히 비어 있을 때만 뒤 클립을 당겨요. 하나라도 클립이 겹치면 전체 작업을 거부해요.',
    track:'대상 트랙 (복수 선택)',markers:'마커도 함께 옮기기',preview:'미리보기',apply:'확인 후 추출',confirmInsert:'확인 후 공백 삽입',confirmRemove:'확인 후 공백 제거',cancel:'취소',
    kept:'그대로 두는 트랙: ',done:'선택한 트랙의 구간을 추출했어요.',insertDone:'공백을 삽입했어요.',removeDone:'공백을 제거했어요.',frames:'프레임'},
  en:{title:'Extract range and space (ripple)',operation:'Range operation',extract:'Extract range',insert:'Insert space',remove:'Remove space',
    note:'Remove the In/Out range only on checked tracks and shift later clips left by its length. Clips across a boundary are split. Unchecked, locked and editing-off tracks and notes stay fixed.',
    insertNote:'Insert the In/Out length at In and shift later clips on checked tracks only. Refuse any clip crossing In. Use the spacer tool to split clips while inserting space.',
    removeNote:'Shift later clips left only when the specified range is entirely empty on every checked track. Refuse the entire operation if any clip overlaps.',
    track:'Target tracks (multiple)',markers:'Move markers too',preview:'Preview',apply:'Confirm extract',confirmInsert:'Confirm insert space',confirmRemove:'Confirm remove space',cancel:'Cancel',
    kept:'Unchanged tracks: ',done:'Extracted the range on checked tracks.',insertDone:'Inserted space.',removeDone:'Removed space.',frames:'frames'}
};
const editNames={extract:['구간 추출','Extract range'],'insert-gap':['공백 삽입','Insert space'],'remove-gap':['공백 제거','Remove space']};
// The plan for the clips that the strict plan above does not cover.
function replan(p,trackIds,pool,mode,moveMarkers){
  const range=rangeFrames(p),cap=MAX*p.fps;
  if(!range)return err('range');
  const {start,end}=range;
  const lane=mode==='extract'?pieces.extract(start,end,cap):mode==='insert-gap'?pieces.shift(start,end-start,cap):pieces.close([[start,end]],cap);
  return reshape(p,{lanes:new Map(trackIds.map(t=>[t,lane])),cut:mode==='extract'?'split':'empty',keepLinks:mode!=='extract',
    markerLane:moveMarkers?lane:null,adjustMarkers:adjustMarkers(p),newId:pool()});
}
function mount({getProject,getRevision,busy,label,makeId,commit,locale}){
  const box=document.getElementById('region-extract');if(!box)return;
  const node=(tag,parent=box)=>{const x=document.createElement(tag);parent.append(x);return x;};
  const title=node('h3'),oplabel=node('label'),optext=node('span',oplabel),operation=node('select',oplabel),note=node('p');
  const fieldset=node('fieldset'),legend=node('legend',fieldset),tracks=node('div',fieldset);
  const followLabel=node('label'),follow=node('input',followLabel),followText=node('span',followLabel);
  const preview=node('button'),apply=node('button'),cancel=node('button'),status=node('p'),list=node('ol');
  title.id='region-extract-title';follow.type='checkbox';follow.checked=markersFollow();
  for(const b of [preview,apply,cancel])b.type='button';
  status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  let pending=null,message='',checks=new Map();
  const lang=()=>locale()==='en-US'?'en':'ko',word=()=>words[lang()],text=(ko,en)=>lang()==='en'?en:ko;
  for(const value of ['extract','insert-gap','remove-gap'])node('option',operation).value=value;
  const selected=()=>[...checks].filter(([,x])=>x.input.checked).map(([k])=>k);
  function labels(){
    const w=word(),mode=operation.value;
    title.textContent=w.title;optext.textContent=w.operation;
    for(const [i,key] of ['extract','insert','remove'].entries())operation.options[i].textContent=w[key];
    note.textContent=mode==='insert-gap'?w.insertNote:mode==='remove-gap'?w.removeNote:w.note;
    legend.textContent=w.track;followText.textContent=w.markers;preview.textContent=w.preview;cancel.textContent=w.cancel;
    apply.textContent=mode==='insert-gap'?w.confirmInsert:mode==='remove-gap'?w.confirmRemove:w.apply;
    for(const {caption,track} of checks.values()){const state=trackState(track,text);caption.textContent=track.name+(state?' ('+state+')':'');}
  }
  function show(){
    const w=word();labels();list.replaceChildren();
    status.textContent=message?.error?explain(getProject(),message,{label,text}):w[message]??'';
    if(pending){
      const {start,end}=rangeFrames(pending.p),kept=untouched(pending.p,pending.trackIds,text);
      status.textContent=span(start,end)+' ('+(end-start)+' '+w.frames+')'+(kept.length?' · '+w.kept+kept.join(', '):'');
      for(const line of describe(pending.p,pending.plan,{label,text}))node('li',list).textContent=line;
    }
    list.hidden=!pending;apply.disabled=!pending||busy();cancel.disabled=!pending;
  }
  function clear(next=''){pending=null;message=next;show();}
  function refresh(){
    tracks.replaceChildren();checks=new Map();follow.checked=markersFollow();
    for(const t of getProject().tracks){
      const row=node('label',tracks),input=node('input',row),caption=node('span',row);
      input.type='checkbox';input.checked=editable(t);input.disabled=!editable(t);
      checks.set(t.id,{input,caption,track:{name:t.name,locked:t.locked,editOff:t.editOff}});
      input.addEventListener('change',()=>clear());
    }
    clear();
  }
  operation.addEventListener('change',()=>clear());
  follow.addEventListener('change',()=>{setMarkersFollow(follow.checked);clear();});
  // Plain projects keep the strict plan. The general one takes over for everything
  // that it refuses, and when markers have to move as well.
  function choose(p,trackIds,newIds,pool,mode,moveMarkers){
    const strict=plan(p,trackIds,newIds,mode),general=!!strict.error||moveMarkers&&!!p.markers?.length;
    return {general,result:general?replan(p,trackIds,pool,mode,moveMarkers):strict};
  }
  preview.addEventListener('click',()=>{
    if(busy())return;
    const p=getProject(),rev=getRevision(),trackIds=selected(),newIds=Object.fromEntries(trackIds.map(t=>[t,makeId()])),pool=idPool(makeId),mode=operation.value,moveMarkers=follow.checked;
    const {general,result}=choose(p,trackIds,newIds,pool,mode,moveMarkers);
    if(result.error){clear(result);return;}
    pending={p,rev,trackIds,newIds,pool,mode,moveMarkers,general,base:JSON.stringify(p),plan:result};message='';show();
  });
  apply.addEventListener('click',()=>{
    const s=pending;
    if(!s||busy()||getProject()!==s.p||getRevision()!==s.rev||operation.value!==s.mode||follow.checked!==s.moveMarkers||JSON.stringify(selected())!==JSON.stringify(s.trackIds)||JSON.stringify(s.p)!==s.base){clear(err('stale'));return;}
    const result=s.general?replan(s.p,s.trackIds,s.pool,s.mode,s.moveMarkers):plan(s.p,s.trackIds,s.newIds,s.mode);
    if(result.error||JSON.stringify(result)!==JSON.stringify(s.plan)){clear(err('stale'));return;}
    if(!s.general)commit(result);
    else if(!commitPlan(window.CutStudioFeatures.host,result,editNames[s.mode])){clear({error:'group',id:result.edits[0].id});return;}
    clear(s.mode==='insert-gap'?'insertDone':s.mode==='remove-gap'?'removeDone':'done');
  });
  cancel.addEventListener('click',()=>clear());
  box.closest('dialog').addEventListener('close',()=>clear());
  window.addEventListener('cutstudio:language',show);
  show();
  return {refresh};
}
const api={plan,mount,MAX,pieces,reshape,applyPlan,commitPlan,gapsOf,placeFrame,rangeFrames,idPool,toFrames,explain,describe,untouched,editable,trackState,markersFollow,setMarkersFollow,adjustMarkers};
if(typeof module==='object')module.exports=api;if(typeof window==='object')window.CutStudioRegionExtract=api;
})();
