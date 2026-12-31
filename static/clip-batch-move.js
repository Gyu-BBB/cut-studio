/* KDL-CUT-01/02: select explicitly and move atomically on existing lanes. */
(()=>{
  'use strict';
  const kinds=new Set(['video','audio','image','text']);
  const own=(o,k)=>Object.hasOwn(o,k);
  const frame=(value,fps)=>{
    if(typeof value!=='number'||!Number.isFinite(value))return null;
    const n=Math.round(value*fps);
    return Number.isSafeInteger(n)&&Math.abs(value*fps-n)<1e-6?n:null;
  };
  const indexed=rows=>{
    if(!Array.isArray(rows))return null;
    const m=new Map();
    for(const row of rows){
      if(!row||typeof row.id!=='string'||!row.id||m.has(row.id))return null;
      m.set(row.id,row);
    }
    return m;
  };
  const intersects=(a,b)=>a.start<b.end&&b.start<a.end;
  function plan({clips,tracks,ids,delta,fps,maxFrame}){
    const error=error=>({error});
    if(![24,25,30,50,60].includes(fps)||!Number.isSafeInteger(maxFrame)||maxFrame<1||
       !Number.isSafeInteger(delta)||delta===0||Math.abs(delta)>maxFrame)return error('offset');
    const byId=indexed(clips),byTrack=indexed(tracks);
    if(!byId||!byTrack||clips.length>180||tracks.length>16||!Array.isArray(ids)||ids.length<2||
       ids.length>clips.length||new Set(ids).size!==ids.length||ids.some(id=>!byId.has(id)))return error('selection');
    const chosen=new Set(ids);
    // Reciprocal native A/V linkage has the same window and source. Add the
    // peer exactly once; don't silently repair broken links.
    for(const c of clips){
      if(!chosen.has(c.id)||!own(c,'avPeerId'))continue;
      const mate=byId.get(c.avPeerId);
      if(!mate||mate.avPeerId!==c.id||mate===c||new Set([c.kind,mate.kind]).size!==2)return error('link');
      const video=c.kind==='video'?c:mate,audio=c.kind==='audio'?c:mate;
      if(video.kind!=='video'||audio.kind!=='audio'||video.audioDetached!==true||audio.audioFromVideo!==true||
         audio.avOriginId!==video.id||typeof video.assetId!=='string'||video.assetId!==audio.assetId||
         ['start','duration','sourceIn'].some(k=>frame(video[k],fps)===null||frame(video[k],fps)!==frame(audio[k],fps)))return error('link');
      chosen.add(mate.id);
    }
    // Reject even an unselected malformed inbound link to this selection.
    if(clips.some(c=>own(c,'avPeerId')&&chosen.has(c.avPeerId)&&(!chosen.has(c.id)||byId.get(c.avPeerId)?.avPeerId!==c.id)))return error('link');
    const rows=[];
    for(const c of clips){
      const track=byTrack.get(c.trackId),start=frame(c.start,fps),length=frame(c.duration,fps);
      if(!track||start===null||length===null||start<0||length<1||start+length>maxFrame)return error('geometry');
      rows.push({c,track,start,end:start+length});
    }
    const selected=rows.filter(r=>chosen.has(r.c.id));
    for(const r of selected){
      const {c,track,start,end}=r;
      if(track.locked)return error('locked');
      if(!kinds.has(c.kind)||!['audio','visual'].includes(track.type)||(track.type==='audio')!==(c.kind==='audio')||
         track.role||track.psdRaster||c.multicamGroup||c.trackMatte||c.adjustmentLayer||
         clips.some(other=>other.trackMatte?.track===track.id))return error('special');
      if(start+delta<0||end+delta>maxFrame)return error('geometry');
    }
    if(clips.some(c=>['transition','audioCrossfade'].some(k=>c[k]&&(chosen.has(c.id)||chosen.has(c[k].fromId)))))return error('transition');
    // Strict no existing or new same-lane overlap. Selected clips are
    // moved together: their old locations aren't destination obstacles.
    for(const r of selected){
      const after={start:r.start+delta,end:r.end+delta};
      for(const q of rows){
        if(q===r||q.track.id!==r.track.id)continue;
        if(intersects(r,q)||(!chosen.has(q.c.id)&&intersects(after,q)))return error('overlap');
      }
    }
    return {changes:selected.map(r=>({id:r.c.id,trackId:r.track.id,beforeFrame:r.start,
      afterFrame:r.start+delta,start:(r.start+delta)/fps,linkedAdded:!ids.includes(r.c.id)}))};
  }

  /* Batch edits on a selection. A planner works on whole frames, checks the complete result and returns
     either {error,id} or a plan for apply(). Nothing is written before the whole plan is known to fit. */
  const MAX_CLIPS=180,MAX_GROUPS=90,JOINS=['transition','audioCrossfade'],FADES=['fadeIn','fadeOut','audioFadeIn','audioFadeOut'];
  const refuse=(error,id=null)=>({error,id});
  const index=rows=>new Map(rows.map(r=>[r.id,r]));
  // The same rounding as the editor's frameCount().
  const nearest=(seconds,fps)=>Math.floor(Number(seconds)*fps+.5+1e-8);
  const family=track=>track.type+(track.role==='caption'?'-caption':'');
  const editPlan=({changes=[],removed=[],plain=[],added=[],...rest})=>({changes,removed,plain,added,...rest});

  // One row per clip in project order: its lane, its first frame and the frame after its last one.
  function layout(project){
    const tracks=index(project.tracks),rows=[];
    for(const clip of project.clips){
      const track=tracks.get(clip.trackId),start=nearest(clip.start,project.fps),length=nearest(clip.duration,project.fps);
      if(!track||!Number.isSafeInteger(start)||!Number.isSafeInteger(length)||start<0||length<1)return null;
      rows.push({id:clip.id,clip,track,lane:track.id,start,end:start+length});
    }
    return rows;
  }
  const groupedIds=project=>new Set((project.clipGroups??[]).flatMap(g=>g.members.map(m=>m.clipId)));
  // The chosen clips and the other half of every linked picture and sound.
  function withLinks(rows,ids){
    const by=index(rows),out=new Set();
    for(const id of ids){
      const row=by.get(id);
      if(!row)return refuse('selection',id);
      out.add(id);
      if(row.clip.avPeerId==null)continue;
      if(by.get(row.clip.avPeerId)?.clip.avPeerId!==id)return refuse('link',id);
      out.add(row.clip.avPeerId);
    }
    return out.size?out:refuse('empty');
  }
  // Pairs held together by a transition or crossfade that is in effect: same lane and still overlapping.
  function joined(rows){
    const by=index(rows),pairs=[];
    for(const to of rows)for(const field of JOINS){
      const from=by.get(to.clip[field]?.fromId);
      if(from&&from.lane===to.lane&&from.start<to.start&&from.end>to.start)pairs.push({from:from.id,to:to.id,field});
    }
    return pairs;
  }
  const overlap=(a,b)=>a.lane===b.lane?Math.max(0,Math.min(a.end,b.end)-Math.max(a.start,b.start)):0;
  const moved=(a,b)=>a.start!==b.start||a.end!==b.end||a.lane!==b.lane;

  // A group keeps its inner distances, unless one of its clips is itself the target of the edit.
  function groupProblem(project,was,now,edited){
    for(const group of project.clipGroups??[]){
      const ids=group.members.map(m=>m.clipId),left=ids.filter(id=>now.has(id));
      if(!left.length||ids.some(id=>edited.has(id)))continue;
      const shift=now.get(left[0]).start-was.get(left[0]).start;
      const bad=left.find(id=>{const a=was.get(id),b=now.get(id);return b.start-a.start!==shift||b.end-a.end!==shift;});
      if(bad||left.length<ids.length)return refuse('group',bad??left[0]);
    }
    return null;
  }
  // Compares every lane before and after an edit and returns the first reason to refuse it.
  // `free` allows a single ordinary clip to land on another one, exactly as dragging it does.
  function problem(project,before,after,{maxFrame,edited=new Set(),free=false}){
    const was=index(before),now=index(after),locked=new Set(project.tracks.filter(t=>t.locked).map(t=>t.id));
    const grouped=groupedIds(project);
    const changed=after.filter(r=>moved(was.get(r.id),r));
    for(const r of changed){
      if(locked.has(was.get(r.id).lane))return refuse('locked',r.id);
      if(locked.has(r.lane))return refuse('lockedLane',r.id);
      if(r.start<0||r.end>maxFrame||r.end<=r.start)return refuse('range',r.id);
    }
    for(const r of changed){
      const mate=now.get(r.clip.avPeerId);
      if(mate&&(mate.start!==r.start||mate.end!==r.end))return refuse('link',r.id);
    }
    if(!free)for(const pair of joined(before)){
      const a=now.get(pair.from),b=now.get(pair.to);
      if(a&&b&&(overlap(a,b)!==overlap(was.get(a.id),was.get(b.id))||a.start>=b.start||a.end>b.end))return refuse('transition',pair.to);
    }
    const touched=new Set(changed.map(r=>r.id));
    for(const r of changed)for(const other of after){
      if(other===r||other.lane!==r.lane||free&&!grouped.has(r.id)&&!grouped.has(other.id))continue;
      const size=overlap(r,other);
      if(!size)continue;
      const a=was.get(r.id),b=was.get(other.id);
      if(size>overlap(a,b)||Math.sign(a.start-b.start)!==Math.sign(r.start-other.start))
        return refuse('overlap',touched.has(other.id)?r.id:other.id);
    }
    return groupProblem(project,was,now,edited);
  }

  // Moves clips by whole frames, and those on the lead clip's kind of track also by whole lanes.
  // The attempted rows are returned with a refusal too, so a drag can show where it would land.
  function planMove(project,{ids,delta=0,lane=0,lead=ids[0],maxFrame,edited,free=false}){
    const rows=layout(project);
    if(!rows)return refuse('geometry');
    const chosen=withLinks(rows,ids);
    if(chosen.error)return chosen;
    const kind=family((index(rows).get(lead)??rows.find(r=>chosen.has(r.id))).track);
    const lanes=project.tracks.filter(t=>family(t)===kind),mattes=new Set(project.clips.map(c=>c.trackMatte?.track));
    let bad=null;
    const after=rows.map(r=>{
      if(!chosen.has(r.id))return r;
      const next={...r,start:r.start+delta,end:r.end+delta};
      if(!lane||family(r.track)!==kind)return next;
      const target=lanes[lanes.indexOf(r.track)+lane];
      const joins=project.clips.some(c=>JOINS.some(k=>c[k]&&(c.id===r.id||c[k].fromId===r.id)));
      if(r.clip.avPeerId!=null)bad??=refuse('linkedLane',r.id);
      else if(!target)bad??=refuse('lane',r.id);
      else if(free&&joins)bad??=refuse('transitionLane',r.id);
      else if(!free&&[r.track,target].some(t=>t.psdRaster||mattes.has(t.id)))bad??=refuse('special',r.id);
      return target?{...next,lane:target.id}:next;
    });
    const attempt=after.filter(r=>chosen.has(r.id));
    bad??=problem(project,rows,after,{maxFrame,edited,free});
    if(bad)return {...bad,rows:attempt};
    const was=index(rows),given=new Set(ids);
    return editPlan({rows:attempt,changes:attempt.filter(r=>moved(was.get(r.id),r)).map(r=>({
      id:r.id,trackId:r.track.id,toTrackId:r.lane,beforeFrame:was.get(r.id).start,afterFrame:r.start,
      start:r.start/project.fps,linkedAdded:!given.has(r.id),patch:{start:r.start/project.fps,trackId:r.lane}
    }))});
  }
  // The same tolerant move for callers that pass their arguments like plan() does.
  function planKeeping({clips,tracks,ids,delta,fps,maxFrame}){
    if(!Number.isSafeInteger(delta)||delta===0)return refuse('offset');
    return planMove({clips,tracks,fps},{ids,delta,maxFrame});
  }

  // Deleting and copying act on exactly what is selected: half of a linked pair is refused.
  function whole(rows,ids){
    const by=index(rows),given=new Set(ids);
    for(const id of given){
      const row=by.get(id);
      if(!row)return refuse('selection',id);
      if(row.track.locked)return refuse('locked',id);
      if(row.clip.avPeerId!=null&&!given.has(row.clip.avPeerId))return refuse('linkedPair',id);
    }
    return given;
  }
  function planDelete(project,{ids=[],transitions=[],edited=new Set()}){
    const rows=layout(project);
    if(!rows)return refuse('geometry');
    if(!ids.length&&!transitions.length)return refuse('empty');
    const gone=whole(rows,ids);
    if(gone.error)return gone;
    const by=index(rows),plain=new Set();
    for(const id of transitions){
      const row=by.get(id);
      if(!row||!JOINS.some(k=>row.clip[k]))return refuse('selection',id);
      if(row.track.locked)return refuse('locked',id);
      if(!gone.has(id))plain.add(id);
    }
    const left=rows.filter(r=>!gone.has(r.id));
    const bad=groupProblem(project,by,index(left),edited);
    if(bad)return bad;
    for(const r of left)if(!r.track.locked&&JOINS.some(k=>gone.has(r.clip[k]?.fromId)))plain.add(r.id);
    return editPlan({removed:[...gone],plain:[...plain]});
  }

  // Shifts what lies behind each edited range by its change in length, so every gap keeps its size.
  // events: {lane,start,end,delta}. Tracks set to ripple in sync follow only where all edited lanes agree.
  function follow(project,rows,events){
    const lanes=new Map();
    for(const e of events)lanes.set(e.lane,[...lanes.get(e.lane)??[],e]);
    const synced=(row,list)=>{
      let sum=0;
      for(const e of list){
        if(row.start>=e.end)sum+=e.delta;
        else if(row.end>Math.min(e.end,e.end+e.delta))return null;
      }
      return sum;
    };
    const out=[];
    for(const row of rows){
      let shift=0;
      if(lanes.has(row.lane))shift=lanes.get(row.lane).reduce((sum,e)=>e.start<row.start?sum+e.delta:sum,0);
      else if(row.track.syncRipple&&lanes.size){
        const sums=new Set([...lanes.values()].map(list=>synced(row,list)));
        shift=sums.size===1?[...sums][0]:null;
        if(shift===null)return refuse('sync',row.id);
      }
      out.push(shift?{...row,start:row.start+shift,end:row.end+shift}:row);
    }
    return out;
  }
  // Removes clips and closes exactly the time they took on their own tracks.
  function planRippleDelete(project,{ids,maxFrame,edited=new Set()}){
    const cut=planDelete(project,{ids,edited});
    if(cut.error)return cut;
    const rows=layout(project),gone=new Set(cut.removed),events=[];
    for(const r of rows.filter(r=>gone.has(r.id)).sort((a,b)=>a.start-b.start)){
      const last=events.findLast(e=>e.lane===r.lane);
      if(last&&r.start<=last.end)last.end=Math.max(last.end,r.end);
      else events.push({lane:r.lane,start:r.start,end:r.end});
    }
    for(const e of events)e.delta=e.start-e.end;
    const left=rows.filter(r=>!gone.has(r.id));
    const hit=left.find(r=>events.some(e=>e.lane===r.lane&&r.start<e.end&&r.end>e.start));
    if(hit)return refuse('rippleOverlap',hit.id);
    const after=follow(project,left,events);
    if(after.error)return after;
    const bad=problem(project,left,after,{maxFrame,edited});
    if(bad)return bad;
    return editPlan({...cut,events,changes:startChanges(project,left,after)});
  }
  // The `ripple` steps of a plan for markers, in frames and from right to left. The lead clip's track
  // decides, and a step counts only when clips behind it move.
  function rippleSteps(project,{events=[],changes},trackId){
    const at=new Map(layout(project).map(r=>[r.id,r.start]));
    return events.filter(e=>e.lane===trackId&&changes.some(c=>c.patch.start!=null&&at.get(c.id)>=e.end))
      .sort((a,b)=>b.start-a.start).map(e=>({at:e.end,delta:e.delta}));
  }
  const startChanges=(project,before,after)=>after.filter((r,i)=>r.start!==before[i].start)
    .map(r=>({id:r.id,patch:{start:r.start/project.fps}}));

  // Copies keep their distances, lanes, links and transitions. They go right behind the selection,
  // or to frame `at`. A transition whose other clip is not copied is left out.
  function planDuplicate(project,{ids,newId,maxFrame,at=null,free=false}){
    const rows=layout(project);
    if(!rows)return refuse('geometry');
    if(!ids.length)return refuse('empty');
    const given=whole(rows,ids);
    if(given.error)return given;
    const chosen=rows.filter(r=>given.has(r.id)),names=new Map(chosen.map(r=>[r.id,newId()]));
    if(rows.length+chosen.length>MAX_CLIPS)return refuse('limit');
    const groups=project.clipGroups??[];
    if(groups.length+groups.filter(g=>g.members.every(m=>names.has(m.clipId))).length>MAX_GROUPS)return refuse('groupLimit');
    const first=Math.min(...chosen.map(r=>r.start)),shift=(at??Math.max(...chosen.map(r=>r.end)))-first;
    const copies=chosen.map(r=>({...r,start:r.start+shift,end:r.end+shift}));
    const outside=copies.find(r=>r.start<0||r.end>maxFrame);
    if(outside)return refuse('range',outside.id);
    const grouped=groupedIds(project);
    const hit=rows.find(r=>(!free||grouped.has(r.id))&&copies.some(copy=>overlap(r,copy)));
    if(hit)return refuse('copyOverlap',hit.id);
    return editPlan({pairs:[...names],added:copies.map(r=>copyOf(r.clip,names,r.start/project.fps))});
  }
  function copyOf(clip,names,start){
    const copy=JSON.parse(JSON.stringify(clip));
    copy.id=names.get(clip.id);copy.start=start;
    for(const k of JOINS)if(copy[k]){
      if(names.has(copy[k].fromId))copy[k].fromId=names.get(copy[k].fromId);else delete copy[k];
    }
    for(const k of ['avPeerId','avOriginId'])if(names.has(copy[k]))copy[k]=names.get(copy[k]);
    return copy;
  }

  // Writes a finished plan into the project. Call it inside one undo step.
  function apply(project,{changes,removed,plain,added}){
    const patches=new Map(changes.map(c=>[c.id,c.patch])),gone=new Set(removed),bare=new Set(plain);
    project.clips=project.clips.filter(c=>!gone.has(c.id));
    for(const clip of project.clips){
      if(bare.has(clip.id))for(const k of JOINS)delete clip[k];
      if(!patches.has(clip.id))continue;
      Object.assign(clip,patches.get(clip.id));
      for(const k of FADES)if(clip[k]!=null)clip[k]=Math.min(clip[k],clip.duration/2);
    }
    project.clips.push(...added);
  }

  // Why a clip's length cannot be changed directly. The same rules as the trim handles.
  function lengthBlock(clip){
    if(clip.speedCurve||clip.reverseVideo||clip.freezeAt!=null||(clip.ratePercent??100)!==100)return 'retime';
    if(clip.stabilization)return 'stabilization';
    if(clip.maskFrameEdits?.length||clip.maskSimilarity?.length||clip.maskShape==='polygon'&&clip.maskKeys?.length)return 'mask';
    return null;
  }
  // Frames of the source from its first one to the end of the file; pictures and titles have no end.
  function sourceFrames(project,clip){
    if(clip.kind!=='video'&&clip.kind!=='audio')return Infinity;
    const asset=project.assets.find(a=>a.id===clip.assetId);
    return asset?Math.max(1,Math.floor(asset.duration*project.fps+1e-6)):0;
  }

  const reasons=Object.freeze({
    empty:['먼저 타임라인에서 클립을 선택하세요.','Select a clip in the timeline first.'],
    selection:['선택한 클립을 찾지 못했어요. 다시 선택하세요.','The selected clips could not be found. Select them again.'],
    geometry:['프레임 위치가 올바르지 않은 클립이 있어요.','A clip has an invalid frame position.'],
    stale:['프로젝트가 바뀌어서 취소했어요. 다시 시도하세요.','The project changed, so this was cancelled. Try again.'],
    offset:['0이 아닌 정수 프레임을 입력하세요.','Enter a nonzero whole-frame offset.'],
    locked:['잠긴 트랙의 클립이 있어 아무것도 바꾸지 않았어요.','A clip is on a locked track. Nothing was changed.'],
    lockedLane:['대상 트랙이 잠겨 있어 편집하지 않았어요.','The target track is locked. No edit was made.'],
    lane:['그 방향에는 옮길 수 있는 트랙이 없어요.','There is no matching track in that direction.'],
    kind:['영상·이미지와 오디오는 각각 맞는 트랙에 놓으세요.','Place video and images on video tracks, and audio on audio tracks.'],
    caption:['자막 클립은 자막 트랙 안에서만 이동할 수 있어요.','Caption clips can only move inside caption tracks.'],
    outside:['타임라인 트랙 위에 놓으세요.','Drop on a timeline track.'],
    linkedLane:['링크된 클립은 원래 트랙에서만 함께 이동할 수 있어요.','Linked clips can only move together on their own tracks.'],
    link:['링크된 영상과 오디오가 어긋나게 되어 바꾸지 않았어요.','Linked video and audio would come apart. Nothing was changed.'],
    linked:['다른 편집을 하려면 먼저 영상·오디오 링크를 해제하세요.','Unlink video and audio before other edits.'],
    linkedPair:['링크된 영상과 오디오를 함께 선택하거나 먼저 링크를 해제하세요.','Select both linked video and audio, or unlink them first.'],
    transition:['전환으로 이어진 두 클립을 함께 선택하거나 전환을 먼저 지우세요.','Select both clips of the transition, or remove the transition first.'],
    transitionLane:['전환 또는 크로스페이드를 먼저 제거하고 다른 트랙으로 옮기세요.','Remove the transition or crossfade before moving to another track.'],
    overlap:['같은 트랙의 다른 클립과 겹쳐서 아무것도 바꾸지 않았어요.','It would overlap another clip on the same track. Nothing was changed.'],
    copyOverlap:['복제할 자리에 다른 클립이 있어요. 재생 위치로 복제하거나 자리를 비우세요.','Another clip is where the copy would go. Duplicate at the playhead or make room first.'],
    rippleOverlap:['리플 범위에 겹치는 클립이 있어 편집하지 않았어요.','A clip overlaps the ripple range. No edit was made.'],
    sync:['동기 트랙의 클립이 편집 구간에 걸쳐 있거나 서로 다르게 밀려서 바꾸지 않았어요.','A clip on a synced track crosses the edit or would shift unevenly. Nothing was changed.'],
    range:['시퀀스의 시작이나 30분 한계를 벗어나요.','This would leave the sequence start or its 30-minute limit.'],
    special:['PSD 레이어나 마스크로 쓰는 트랙에서는 다른 트랙으로 옮길 수 없어요.','Clips cannot change tracks where PSD layers or track mattes are used.'],
    group:['그룹 안의 간격이 달라져서 바꾸지 않았어요. 그룹 전체를 선택하거나 그룹을 해제하세요.','The distances inside a group would change. Select the whole group or ungroup it.'],
    single:['트림은 클립 하나를 선택했을 때만 할 수 있어요. 그룹은 클립 하나를 두 번 클릭해 여세요.','Select a single clip to trim. In a group, double-click one clip to open it.'],
    limit:['클립은 최대 180개까지 사용할 수 있어요.','You can use up to 180 clips.'],
    groupLimit:['클립 그룹은 최대 90개까지 사용할 수 있어요.','You can use up to 90 clip groups.'],
    retime:['속도나 정지 프레임을 바꾼 클립은 길이를 직접 바꿀 수 없어요.','A clip with changed speed or a freeze frame cannot be trimmed directly.'],
    stabilization:['구간이나 배속을 바꾸기 전에 안정화를 해제하세요.','Turn off stabilization before changing the range or speed.'],
    mask:['구간이나 마스크 모양을 변경하려면 프레임별 마스크 보정이나 마스크 추적을 먼저 지우세요.','Remove frame mask corrections or mask tracking before changing the range or mask shape.']
  });
  const explain=code=>reasons[code]??reasons.geometry;
  const words={
    ko:{title:'여러 클립 이동',close:'닫기',note:'이동할 클립을 고르고 정수 프레임을 입력하세요. 링크된 영상·오디오와 그룹은 함께 이동하고, 전환으로 이어진 두 클립을 함께 고르면 전환도 유지돼요. 트랙·길이·소스는 그대로이며, 하나라도 부딪히면 아무 클립도 이동하지 않아요.',
      select:'이동할 클립',offset:'이동량 (정수 프레임, 음수 = 왼쪽)',apply:'모두 이동',before:'이전',after:'이후',added:'링크로 자동 포함',groupAdded:'그룹으로 자동 포함',
      empty:'두 개 이상의 클립이 필요해요.',stale:'프로젝트가 바뀌었어요. 창을 닫고 다시 열어 주세요.',done:'선택한 클립을 함께 이동했어요. 한 번에 실행 취소할 수 있어요.',
      choose:'이동할 클립을 하나 이상 고르세요.'},
    en:{title:'Move multiple clips',close:'Close',note:'Choose the clips and enter a whole-frame offset. Linked video and audio and whole groups move together, and a transition is kept when both of its clips are chosen. Tracks, durations and sources stay unchanged; if any clip collides, nothing moves.',
      select:'Clips to move',offset:'Offset (whole frames, negative = left)',apply:'Move all',before:'Before',after:'After',added:'Linked peer included',groupAdded:'Group member included',
      empty:'At least two clips are required.',stale:'The project changed. Close and reopen this dialog.',done:'Selected clips moved together. One Undo reverses the move.',
      choose:'Choose at least one clip to move.'}
  };
  function mount({getProject,getSelection,getRevision,label,stop,busy,apply,notify,maxTime,language,planSelection=null,getSelected=()=>[getSelection()]}){
    const launch=document.getElementById('clip-batch-move');
    if(!launch)return;
    const text=()=>words[language()==='en-US'?'en':'ko'];
    const reason=code=>code==='stale'?text().stale:code==='empty'||code==='selection'?text().choose:explain(code)[language()==='en-US'?1:0];
    const node=(tag,parent,body)=>{
      const n=document.createElement(tag);if(body!=null)n.textContent=body;parent.append(n);return n;
    };
    const dialog=node('dialog',document.body);dialog.id='clip-batch-move-dialog';dialog.setAttribute('aria-labelledby','clip-batch-move-heading');
    const head=node('header',dialog);head.className='modal-head';
    const title=node('h2',head);title.id='clip-batch-move-heading';
    const close=node('button',head,'×');close.type='button';
    const form=node('form',dialog);
    const note=node('p',form);
    const list=node('fieldset',form);list.id='clip-batch-move-list';
    const legend=node('legend',list);
    const rows=node('div',list);rows.className='batch-move-rows';
    const offsetLabel=node('label',form),offsetText=node('span',offsetLabel);
    const offset=node('input',offsetLabel);offset.id='clip-batch-move-offset';offset.type='number';offset.step='1';offset.required=true;
    const status=node('p',form);status.setAttribute('role','status');status.setAttribute('aria-live','polite');status.id='clip-batch-move-status';
    const preview=node('div',form);preview.id='clip-batch-move-preview';
    const actions=node('div',form);actions.className='form-actions';
    const confirm=node('button',actions);confirm.type='submit';confirm.className='primary';confirm.id='clip-batch-move-apply';
    let session=null,previewPlan=null,checks=new Map();
    const context=()=>{
      const p=getProject();
      if(!session||p!==session.project||getRevision()!==session.revision||busy())return {p,result:{error:'stale'}};
      const ids=[...checks].filter(([,box])=>box.checked).map(([id])=>id);
      const args={clips:p.clips,tracks:p.tracks,ids,delta:offset.valueAsNumber,fps:p.fps,maxFrame:maxTime*p.fps};
      return {p,result:planSelection?planSelection(p,ids,args.delta,args.maxFrame):plan(args)};
    };
    function refresh(){
      if(!dialog.open)return;
      const w=text(),{p,result}=context();
      previewPlan=result.error?null:JSON.stringify(result);
      confirm.disabled=!!result.error;
      status.textContent=result.error?reason(result.error):'';
      preview.replaceChildren();
      for(const change of result.changes||[]){
        const c=p.clips.find(c=>c.id===change.id),part=node('section',preview);
        node('strong',part,label(c)+' · '+(p.tracks.find(t=>t.id===c.trackId)?.name||''));
        node('div',part,w.before+' '+change.beforeFrame+' → '+w.after+' '+change.afterFrame+(change.groupAdded?' · '+w.groupAdded:change.linkedAdded?' · '+w.added:''));
      }
    }
    function relabel(){
      const w=text();launch.textContent=w.title;title.textContent=w.title;close.setAttribute('aria-label',w.close);
      note.textContent=w.note;legend.textContent=w.select;offsetText.textContent=w.offset;confirm.textContent=w.apply;
      refresh();
    }
    launch.addEventListener('click',()=>{
      if(dialog.open||busy())return;
      const p=getProject();
      if(p.clips.length<2){notify(text().empty,true);return;}
      stop();session={project:p,revision:getRevision()};checks=new Map();rows.replaceChildren();
      const chosen=new Set(getSelected());
      for(const [i,c] of p.clips.entries()){
        const field=node('label',rows),box=node('input',field);box.type='checkbox';box.checked=chosen.has(c.id);
        box.dataset.clipId=c.id;checks.set(c.id,box);
        node('span',field,(i+1)+'. '+label(c)+' · '+(p.tracks.find(t=>t.id===c.trackId)?.name||'')+' · '+Math.round(c.start*p.fps)+'f');
        box.addEventListener('change',refresh);
      }
      offset.value='0';offset.min=String(-maxTime*p.fps);offset.max=String(maxTime*p.fps);
      dialog.showModal();relabel();checks.values().next().value.focus();
    });
    close.addEventListener('click',()=>dialog.close());
    dialog.addEventListener('close',()=>{session=null;previewPlan=null;checks=new Map();rows.replaceChildren();preview.replaceChildren();});
    offset.addEventListener('input',refresh);
    form.addEventListener('submit',event=>{
      event.preventDefault();
      const {result}=context();
      if(result.error||!previewPlan||JSON.stringify(result)!==previewPlan){refresh();return;}
      if(!apply(result.changes)){refresh();return;}
      dialog.close();notify(text().done,false);
    });
    window.addEventListener('cutstudio:language',relabel);relabel();
  }
  const api=Object.freeze({plan,mount,layout,withLinks,joined,problem,follow,startChanges,editPlan,planMove,planKeeping,planDelete,
    planRippleDelete,rippleSteps,planDuplicate,apply,lengthBlock,sourceFrames,nearest,family,explain});
  if(typeof window==='object')window.CutStudioClipBatchMove=api;
  if(typeof module==='object')module.exports=api;
})();
