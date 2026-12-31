// Dope sheet: every keyframe of the selected clips in one view, one lane per property.
// The pure functions plan an edit on a plain description of the clips (times in frames from the
// clip start); the panel below shows it and commits each plan as one undo step.
(() => {
  'use strict';
  const MAX_KEYS=16,MAX_CLIPS=24;
  const shared=typeof window==='object'?window:globalThis;
  const EASES=Object.freeze({linear:['직선','Linear'],easeIn:['천천히 시작','Ease in'],easeOut:['천천히 끝','Ease out'],
    smooth:['부드럽게','Ease in/out'],hold:['유지','Hold'],bezier:['베지어','Bézier']});
  const one=(ko,en,min,max,value,factor=100,unit='%')=>Object.freeze({ko,en,min,max,value,factor,unit,axes:Object.freeze(['v'])});
  const point=(ko,en)=>Object.freeze({ko,en,min:0,max:1,value:.5,factor:100,unit:'%',axes:Object.freeze(['x','y'])});
  const LANES=Object.freeze({
    position:point('위치','Position'),scale:one('크기','Scale',.05,4,1),rotation:one('회전','Rotation',-180,180,0,1,'°'),
    opacity:one('불투명도','Opacity',0,1,1),brightness:one('밝기','Brightness',-.5,.5,0),saturation:one('채도','Saturation',0,2,1),
    softFocus:one('소프트 블러','Soft blur',0,1,0),mask:point('마스크 위치','Mask position'),volume:one('볼륨','Volume',0,2,1)
  });
  const ERRORS=Object.freeze({
    nothing:['먼저 키를 고르세요.','Select some keys first.'],
    outside:['키가 클립 밖으로 나가요. 재생 위치나 간격을 바꾸세요.','Keys would leave the clip. Change the playhead or the spacing.'],
    close:['같은 속성의 키가 한 프레임에 겹쳐요. 간격을 더 넓히세요.','Two keys of one property would share a frame. Use a wider spacing.'],
    full:['속성마다 키는 16개까지 쓸 수 있어요.','Each property holds up to 16 keys.'],
    mixed:['같은 종류의 속성 키만 함께 바꿀 수 있어요.','Only keys of the same property type can be changed together.'],
    axes:['위치 키와 숫자 하나짜리 키는 서로 붙일 수 없어요.','Position keys and single-value keys cannot be pasted into each other.'],
    lane:['붙일 클립에 같은 속성이 없어요.','The target clip does not have this property.'],
    target:['재생 위치를 붙일 클립 안으로 옮기세요.','Move the playhead inside the clip you want to paste into.'],
    clips:['복사한 클립 수와 지금 고른 클립 수가 달라요.','The number of copied clips differs from the clips selected now.'],
    empty:['먼저 키를 복사하세요.','Copy some keys first.'],
    polygon:['다각형 마스크는 첫 키의 위치가 기준이에요. 첫 키의 위치는 그대로 두세요.','A polygon mask is measured from its first key. Keep the position of the first key.'],
    similarity:['회전·크기 추적은 클립 시작의 첫 키와 키 두 개 이상이 필요해요.','Rotation and size tracking needs its first key at the clip start and at least two keys.'],
    trackedSpeed:['속도를 바꾼 구간의 추적 키는 여기서 편집할 수 없어요.','Tracking keys of a retimed section cannot be edited here.'],
    retime:['곡선 속도, 프레임 보간 또는 Frei0r 반전 클립에는 키를 넣을 수 없어요.','Clips with a speed curve, frame interpolation or Frei0r inversion cannot hold keys.'],
    sound:['역재생·정지·곡선 속도 클립의 소리에는 볼륨 키를 쓸 수 없어요.','Reversed, frozen and speed-curve clips cannot use volume keys.'],
    locked:['잠긴 트랙의 클립은 편집할 수 없어요.','Clips on a locked track cannot be edited.'],
    group:['그룹에 든 클립은 그룹을 해제한 뒤 편집하세요.','Ungroup the clips before editing their keys.']
  });
  const round=v=>Math.round(v*1e8)/1e8;
  const limit=(v,min,max)=>Math.min(max,Math.max(min,v));
  const frames=(seconds,fps)=>Math.floor(seconds*fps+.5+1e-8);
  const fail=name=>({error:ERRORS[name]});

  // -- Clip data ------------------------------------------------------------
  function lanesOf(clip,asset){
    const lanes=[];
    if(clip.kind!=='audio')lanes.push('position','scale','rotation','opacity');
    if(clip.kind==='image'||clip.kind==='video')lanes.push('brightness','saturation','softFocus');
    if(clip.kind==='video'&&['rectangle','ellipse','polygon'].includes(clip.maskShape)&&!clip.maskCompound)lanes.push('mask');
    if(clip.kind==='audio'||clip.kind==='video'&&asset?.hasAudio&&!clip.audioDetached)lanes.push('volume');
    return lanes;
  }
  const read=(clip,lane)=>(lane==='position'?clip.motionKeys:lane==='mask'?clip.maskKeys:lane==='volume'?clip.volumeKeys:clip.transformKeys?.[lane])??[];
  // The value a property has at `fraction` of the clip, with or without keys.
  function valueAt(clip,lane,fraction,keys=read(clip,lane)){
    const {axes,value}=LANES[lane];
    if(axes.length===2){
      const found=shared.CutStudioMotion.sample(keys,fraction);
      if(found)return {x:found.x,y:found.y};
      if(lane==='mask')return {x:clip.maskX??value,y:clip.maskY??value};
      const x=clip.x??value,y=clip.y??value;
      return {x:x+((clip.endX??x)-x)*fraction,y:y+((clip.endY??y)-y)*fraction};
    }
    return {v:keys.length?shared.CutStudioTransformKeys.sample({opacity:keys},fraction).opacity:clip[lane]??value};
  }
  function blocks(clip){
    const out={},special=clip.speedCurve||clip.frameInterpolation||clip.frei0rStillInvert||clip.frei0rVideoInvert||clip.frei0rSeatbeltSourceSha256;
    if(special)for(const lane of Object.keys(LANES))if(lane!=='volume')out[lane]=ERRORS.retime;
    if(clip.speedCurve||clip.maskSourceSpan)out.mask=ERRORS.trackedSpeed;
    if(clip.reverseVideo||clip.speedCurve||clip.freezeAt!=null)out.volume=ERRORS.sound;
    return out;
  }
  // Rotation and size tracking is stored beside the mask keys with the same times, so the two
  // travel together as one key while a plan is made.
  function describe(clip,{fps,asset=null,locked=null}){
    const lanes=Object.fromEntries(lanesOf(clip,asset).map(lane=>[lane,read(clip,lane)]));
    const tracked=lanes.mask&&clip.maskSimilarity?.length?clip.maskSimilarity:null;
    if(tracked)lanes.mask=lanes.mask.map(key=>{
      const row=tracked.find(r=>Math.abs(r.t-key.t)<1e-7);
      return row?{...key,angle:row.angle,size:row.scale}:{...key};
    });
    return {id:clip.id,start:frames(clip.start,fps),length:Math.max(1,frames(clip.duration,fps)),lanes,tracked,
      polygon:clip.maskShape==='polygon',locked,blocked:blocks(clip),source:clip};
  }
  // Writes planned lanes into a clip. An empty lane leaves no field behind.
  function write(clip,change){
    const put=(target,key,rows)=>{if(rows?.length)target[key]=rows;else delete target[key];};
    for(const [lane,rows] of Object.entries(change.lanes)){
      if(lane==='position')put(clip,'motionKeys',rows);
      else if(lane==='mask')put(clip,'maskKeys',rows);
      else if(lane==='volume')put(clip,'volumeKeys',rows);
      else{
        const all={...clip.transformKeys};put(all,lane,rows);
        if(Object.keys(all).length)clip.transformKeys=all;else delete clip.transformKeys;
      }
    }
    if('similarity' in change)put(clip,'maskSimilarity',change.similarity);
    return clip;
  }

  // -- Planning -------------------------------------------------------------
  const keyId=(clip,lane,key)=>clip.id+'/'+lane+'/'+key.t;
  const local=(clip,key)=>key.t*clip.length;
  const sameFrame=(clip,a,b)=>Math.abs(a.t-b.t)*clip.length<.5;
  const place=(clip,key,frame)=>({...key,t:round(limit(frame/clip.length,0,1))});
  const inside=(clip,frame)=>frame>=-1e-6&&frame<=clip.length+1e-6;
  function picked(doc,ids){
    const rows=[];
    for(const clip of doc)for(const [lane,keys] of Object.entries(clip.lanes)){
      const chosen=keys.filter(key=>ids.has(keyId(clip,lane,key)));
      if(chosen.length)rows.push({clip,lane,keys,chosen});
    }
    return rows;
  }
  const allIds=doc=>doc.flatMap(clip=>Object.entries(clip.lanes).flatMap(([lane,keys])=>keys.map(key=>keyId(clip,lane,key))));
  function trackedRows(clip,rows){
    if(!rows.length)return [];
    const at=(t,name)=>{
      const next=clip.tracked.findIndex(r=>r.t>=t),b=clip.tracked[next<0?clip.tracked.length-1:next],a=clip.tracked[Math.max(0,next-1)]??b;
      return next<=0||b.t===a.t?b[name]:a[name]+(b[name]-a[name])*(t-a.t)/(b.t-a.t);
    };
    const similarity=rows.map(key=>({t:key.t,angle:key.angle??Number(at(key.t,'angle').toFixed(6)),scale:key.size??Number(at(key.t,'scale').toFixed(6))}));
    const first=similarity[0];
    if(rows.length<2||rows.length>15||first.t!==0||first.angle!==0||first.scale!==1)return null;
    return similarity;
  }
  // edits: [{clip,lane,next,placed}] with whole new lanes; placed keys become the selection.
  function finish(edits,more={}){
    const changes=new Map(),selection=[];
    for(const {clip,lane,next,placed} of edits){
      const reason=clip.locked??clip.blocked[lane];
      if(reason)return {error:reason};
      if(next.length>MAX_KEYS)return fail('full');
      let rows=[...next].sort((a,b)=>a.t-b.t);
      const change=changes.get(clip.id)??{lanes:{}},old=clip.lanes[lane];
      if(lane==='mask'&&clip.polygon&&old.length&&rows.length&&(rows[0].x!==old[0].x||rows[0].y!==old[0].y))return fail('polygon');
      if(lane==='mask'&&clip.tracked){
        change.similarity=trackedRows(clip,rows);
        if(!change.similarity)return fail('similarity');
      }
      if(lane==='mask')rows=rows.map(({angle,size,...key})=>key);
      change.lanes[lane]=rows;changes.set(clip.id,change);
      for(const key of placed)selection.push(keyId(clip,lane,key));
    }
    return {changes,selection,...more};
  }
  // A key that lands on the frame of another key of the same property replaces it.
  function overlay(clip,rest,placed){
    const kept=rest.filter(key=>!placed.some(p=>sameFrame(clip,key,p)));
    return {next:[...kept,...placed],replaced:rest.length-kept.length};
  }
  // The largest part of `delta` that keeps every chosen key inside its own clip.
  function limitMove(rows,delta){
    for(const {clip,chosen} of rows)for(const key of chosen)delta=limit(delta,-local(clip,key),clip.length-local(clip,key));
    return delta;
  }
  function move(doc,ids,delta,{copy=false}={}){
    const rows=picked(doc,ids);if(!rows.length)return fail('nothing');
    delta=limitMove(rows,delta);
    if(Math.abs(delta)<1e-6)return {unchanged:true,delta:0};
    let replaced=0;
    const edits=rows.map(({clip,lane,keys,chosen})=>{
      const placed=chosen.map(key=>place(clip,key,local(clip,key)+delta));
      const merged=overlay(clip,copy?keys:keys.filter(key=>!chosen.includes(key)),placed);replaced+=merged.replaced;
      return {clip,lane,next:merged.next,placed};
    });
    return finish(edits,{delta,replaced});
  }
  // Stretches the distances between the chosen keys around `pivot`, a programme frame.
  function scale(doc,ids,pivot,factor,whole=true){
    const rows=picked(doc,ids);if(!rows.length)return fail('nothing');
    if(!(factor>0))return fail('close');
    let replaced=0;const edits=[];
    for(const {clip,lane,keys,chosen} of rows){
      const placed=[];
      for(const key of chosen){
        const wanted=pivot+(clip.start+local(clip,key)-pivot)*factor-clip.start,frame=whole?Math.round(wanted):wanted;
        if(!inside(clip,frame))return fail('outside');
        const moved=place(clip,key,frame);
        if(placed.some(other=>sameFrame(clip,other,moved)))return fail('close');
        placed.push(moved);
      }
      const merged=overlay(clip,keys.filter(key=>!chosen.includes(key)),placed);replaced+=merged.replaced;
      edits.push({clip,lane,next:merged.next,placed});
    }
    return finish(edits,{replaced});
  }
  function remove(doc,ids){
    const rows=picked(doc,ids);if(!rows.length)return fail('nothing');
    return finish(rows.map(({clip,lane,keys,chosen})=>({clip,lane,next:keys.filter(key=>!chosen.includes(key)),placed:[]})),
      {removed:rows.reduce((n,row)=>n+row.chosen.length,0)});
  }
  function setValue(doc,ids,axis,value,{by=false}={}){
    const rows=picked(doc,ids);if(!rows.length)return fail('nothing');
    if(!by&&new Set(rows.map(row=>row.lane)).size>1)return fail('mixed');
    if(rows.some(row=>!LANES[row.lane].axes.includes(axis)))return fail('mixed');
    return finish(rows.map(({clip,lane,keys,chosen})=>{
      const {min,max,factor}=LANES[lane],placed=chosen.map(key=>({...key,[axis]:round(limit(by?key[axis]+value/factor:value/factor,min,max))}));
      return {clip,lane,next:[...keys.filter(key=>!chosen.includes(key)),...placed],placed};
    }));
  }
  const BEZIER=['bezier1','bezier2','bezierTime1','bezierTime2'];
  function setEase(doc,ids,ease){
    const rows=picked(doc,ids);if(!rows.length)return fail('nothing');
    if(!Object.hasOwn(EASES,ease)||ease==='bezier'&&rows.some(row=>LANES[row.lane].axes.length===1))return fail('mixed');
    return finish(rows.map(({clip,lane,keys,chosen})=>{
      const placed=chosen.map(key=>{
        const next={...key,ease};
        for(const name of ['curveA','curveB',...(ease==='bezier'?[]:BEZIER)])delete next[name];
        if(ease==='bezier'){next.bezier1??=.2;next.bezier2??=.8;}
        return next;
      });
      return {clip,lane,next:[...keys.filter(key=>!chosen.includes(key)),...placed],placed};
    }));
  }
  // Adds a key at a frame of the clip. Without `value` the curve keeps its shape; with one, an
  // existing key at that frame only gets the new value.
  function insert(doc,clipId,lane,frame,value=null){
    const clip=doc.find(c=>c.id===clipId);if(!clip||!clip.lanes[lane])return fail('lane');
    if(!inside(clip,frame))return fail('target');
    let keys=clip.lanes[lane];
    const at=round(limit(frame/clip.length,0,1)),{min,max,axes}=LANES[lane],started=keys.length>0;
    // Basic position motion (start and end point) becomes two keys, so recording does not drop it.
    if(!keys.length&&lane==='position'&&(clip.source.endX!=null||clip.source.endY!=null))
      keys=[0,1].map(t=>({t,...valueAt(clip.source,lane,t,[]),ease:'linear'}));
    const base=keys.find(key=>sameFrame(clip,key,{t:at}));
    if(base&&started&&!value)return {unchanged:true};
    const now=valueAt(clip.source,lane,at,keys),key={...(base??{t:at,ease:'linear'})};
    for(const axis of axes)key[axis]=round(limit(value?.[axis]??base?.[axis]??now[axis],min,max));
    let rest=keys.filter(other=>other!==base);
    const prior=rest.findLast(other=>other.t<at),next=rest.find(other=>other.t>at);
    if(!base&&prior&&next){
      key.ease=prior.ease;
      for(const name of BEZIER)if(prior[name]!=null)key[name]=prior[name];
      if(!value&&!['hold','linear'].includes(prior.ease)){
        const low=prior.curveA??0,high=prior.curveB??1,middle=round(low+(high-low)*(at-prior.t)/(next.t-prior.t));
        rest=rest.map(other=>other===prior?{...prior,curveA:low,curveB:middle}:other);
        Object.assign(key,{curveA:middle,curveB:high});
      }
    }
    return finish([{clip,lane,next:[...rest,key],placed:[key]}]);
  }
  // A key on every animated property at a programme frame, as one plan; null when there is none.
  function insertAll(doc,at){
    const changes=new Map(),selection=[];
    for(const clip of doc)for(const [lane,keys] of Object.entries(clip.lanes)){
      if(!keys.length||!inside(clip,at-clip.start))continue;
      const plan=insert(doc,clip.id,lane,at-clip.start);
      if(plan.error)return plan;
      if(plan.unchanged)continue;
      const change=changes.get(clip.id)??{lanes:{}},made=plan.changes.get(clip.id);
      Object.assign(change.lanes,made.lanes);if('similarity' in made)change.similarity=made.similarity;
      changes.set(clip.id,change);selection.push(...plan.selection);
    }
    return changes.size?{changes,selection}:null;
  }
  function copy(doc,ids,fps){
    const rows=picked(doc,ids);if(!rows.length)return null;
    const first=Math.min(...rows.flatMap(({clip,chosen})=>chosen.map(key=>clip.start+local(clip,key))));
    return {fps,count:rows.reduce((n,row)=>n+row.chosen.length,0),
      rows:rows.map(({clip,lane,chosen})=>({clip:clip.id,lane,keys:chosen.map(key=>({offset:clip.start+local(clip,key)-first,local:local(clip,key),key:{...key}}))}))};
  }
  // Values keep the number that is shown: 45° becomes 45 %, limited to the range of the property.
  function convert(key,from,to){
    const a=LANES[from],b=LANES[to],out={...key};let clipped=false;
    if(from===to)return {key:out,clipped};
    for(const axis of b.axes){
      const wanted=key[axis]*a.factor/b.factor;out[axis]=round(limit(wanted,b.min,b.max));
      clipped||=Math.abs(out[axis]-wanted)>1e-6;
    }
    delete out.angle;delete out.size;
    return {key:out,clipped};
  }
  // at: programme frame for the first copied key. active: {clip,lane} chosen as the target.
  // relative: keep the distance from the clip start instead of using the playhead.
  function paste(doc,board,{at,active=null,relative=false,fps}){
    if(!board?.rows.length)return fail('empty');
    const rate=fps/board.fps,sources=[...new Set(board.rows.map(row=>row.clip))],aim=doc.find(clip=>clip.id===active?.clip);
    let pairs;
    if(board.rows.length===1&&aim&&active.lane)pairs=[[board.rows[0],aim,active.lane]];
    else if(sources.length===1){
      const clips=aim?[aim]:relative?doc:doc.filter(clip=>inside(clip,at-clip.start));
      if(!clips.length)return fail('target');
      pairs=clips.flatMap(clip=>board.rows.map(row=>[row,clip,row.lane]));
    }else{
      const same=sources.every(id=>doc.some(clip=>clip.id===id));
      if(!same&&sources.length!==doc.length)return fail('clips');
      pairs=board.rows.map(row=>[row,same?doc.find(clip=>clip.id===row.clip):doc[sources.indexOf(row.clip)],row.lane]);
    }
    let replaced=0,clipped=0;const edits=[];
    for(const [row,clip,lane] of pairs){
      if(!clip.lanes[lane])return fail('lane');
      if(LANES[lane].axes.length!==LANES[row.lane].axes.length)return fail('axes');
      const placed=[];
      for(const item of row.keys){
        const wanted=relative?item.local*rate:at+item.offset*rate-clip.start,frame=rate===1?wanted:Math.round(wanted);
        if(!inside(clip,frame))return fail('outside');
        const made=convert(item.key,row.lane,lane),key=place(clip,made.key,frame);clipped+=made.clipped;
        if(placed.some(other=>sameFrame(clip,other,key)))return fail('close');
        placed.push(key);
      }
      const merged=overlay(clip,clip.lanes[lane],placed);replaced+=merged.replaced;
      edits.push({clip,lane,next:merged.next,placed});
    }
    return finish(edits,{replaced,clipped,placed:edits.reduce((n,edit)=>n+edit.placed.length,0)});
  }
  // The nearest target within `reach` frames, otherwise the nearest whole frame.
  function snap(frame,targets,reach){
    let best=null;
    for(const target of targets){
      const gap=Math.abs(target-frame);
      if(gap<=reach&&(best===null||gap<Math.abs(best-frame)))best=target;
    }
    return {frame:best??Math.round(frame),target:best};
  }
  // rows: [{top,bottom,keys:[{id,x}]}]
  const inBox=(rows,box)=>rows.flatMap(row=>row.bottom<box.top||row.top>box.bottom?[]:
    row.keys.filter(key=>key.x>=box.left&&key.x<=box.right).map(key=>key.id));
  // The closest key frame before or after a programme frame.
  function neighbour(doc,frame,step,lane=null){
    const all=doc.flatMap(clip=>Object.entries(clip.lanes).filter(([id])=>!lane||id===lane).flatMap(([,keys])=>keys.map(key=>Math.round(clip.start+local(clip,key)))));
    const found=step>0?all.filter(f=>f>frame):all.filter(f=>f<frame);
    return found.length?(step>0?Math.min(...found):Math.max(...found)):null;
  }
  const api=Object.freeze({MAX_KEYS,LANES,EASES,ERRORS,lanesOf,read,valueAt,describe,write,keyId,allIds,picked,limitMove,move,scale,remove,setValue,setEase,
    insert,insertAll,copy,paste,snap,inBox,neighbour,frames});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  window.CutStudioDopeSheet=api;

  // -- Panel ----------------------------------------------------------------
  const F=window.CutStudioFeatures;
  F.register('dope-sheet',host=>{
    const LABEL=196,PAD=14,HEIGHT_KEY='cutStudioDopeSheetHeight',{node,style}=F.ui;
    const t=pair=>host.text(...pair),word=(ko,en)=>host.text(ko,en);
    let doc=[],hiddenClips=0,ids=new Set(),active=null,board=null,drag=null,focusId=null,showAll=false,snapping=true,zoom=1,view={start:0,end:1,scale:1},back=null;
    style('dope-sheet',`
.dope-sheet{position:fixed;left:0;right:0;bottom:0;z-index:40;height:320px;min-height:190px;max-height:75dvh;display:grid;grid-template-rows:auto auto minmax(0,1fr) auto;background:#15171c;border-top:1px solid #57516b;box-shadow:0 -14px 40px #0008;font-size:12px;color:var(--text)}
.dope-sheet[hidden]{display:none}
.dope-size{position:absolute;top:-4px;left:0;right:0;height:9px;cursor:ns-resize;touch-action:none}
.dope-bar{display:flex;flex-wrap:wrap;align-items:center;gap:6px 8px;padding:6px 12px;background:#1b1d24;border-bottom:1px solid #30333c}
.dope-bar h2{margin:0 6px 0 0;font-size:13px}
.dope-bar .dope-count{color:var(--muted);font-size:11px;margin-right:auto}
.dope-bar label{display:inline-flex;align-items:center;gap:5px;font-size:11px;color:var(--muted)}
.dope-bar input[type=number]{width:74px}.dope-bar input[type=range]{width:96px;accent-color:var(--accent)}
.dope-bar :is(input[type=number],select){padding:4px 6px;background:#14151c;color:var(--text);border:1px solid #464454;border-radius:6px;font:inherit}
.dope-bar button{border:1px solid #464454;border-radius:7px;background:#2a2c36;color:var(--text);padding:4px 9px;font-size:12px}
.dope-bar button[aria-pressed=true]{background:#3b3159;border-color:#a48bf0}
.dope-bar :is(button,input,select):disabled{opacity:.45;cursor:default}
.dope-sheet :is(button,input,select,[tabindex]):focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.dope-scroll{position:relative;overflow:auto;background:#121418;scrollbar-color:#4f5060 #17191e}
.dope-grid{position:relative;min-width:100%;user-select:none;-webkit-user-select:none;touch-action:pan-y}
.dope-ruler{position:sticky;top:0;z-index:4;height:26px;background:#22252d;border-bottom:1px solid #3a3d49;cursor:pointer}
.dope-ruler .dope-corner{position:sticky;left:0;z-index:2;display:inline-block;width:${LABEL}px;height:25px;padding:6px 10px;background:#22252d;color:var(--muted);font-size:11px;border-right:1px solid #3a3d49}
.dope-tick{position:absolute;top:0;bottom:0;border-left:1px solid #444857;padding-left:4px;font:10px/24px var(--mono);color:var(--muted);pointer-events:none;white-space:nowrap}
.dope-clip,.dope-row{position:relative;height:26px;border-bottom:1px solid #23262e}
.dope-clip{background:#1c1f27}
.dope-label{position:sticky;left:0;z-index:3;display:flex;align-items:center;gap:6px;width:${LABEL}px;height:25px;padding:0 6px 0 10px;background:#191c23;border-right:1px solid #3a3d49;overflow:hidden;white-space:nowrap}
.dope-clip .dope-label{background:#20232c;font-weight:640;width:${LABEL}px}
.dope-label .dope-name{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis}
.dope-label small{color:var(--muted);font:10px var(--mono)}
.dope-label button{border:1px solid #464454;border-radius:5px;background:#2a2c36;color:var(--text);padding:0 6px;font-size:12px;line-height:18px}
.dope-row.is-active{background:#1d1a2b}.dope-row.is-active .dope-label{background:#2b2542;box-shadow:inset 3px 0 0 var(--accent)}
.dope-span{position:absolute;top:0;bottom:0;background:#ffffff09;border-inline:1px solid #ffffff24;pointer-events:none}
.dope-key{position:absolute;top:5px;width:14px;height:14px;margin-left:-7px;padding:0;border:1px solid #0b0c10;background:#b9bfd0;transform:rotate(45deg);border-radius:2px;cursor:grab;touch-action:none;z-index:1}
.dope-key[data-ease=hold]{transform:none}
.dope-key[aria-pressed=true]{background:#ffd166;border-color:#fff;box-shadow:0 0 0 2px #ffd16666;z-index:2}
.dope-row.is-locked .dope-key{background:#6c7180;cursor:not-allowed}
.dope-line{position:absolute;top:0;bottom:0;width:0;border-left:2px solid #ff7a6b;pointer-events:none;z-index:2}
.dope-line.is-guide{border-left:1px dashed #ffd166}
.dope-box{position:absolute;border:1px solid var(--accent);background:#b8a5ff2b;pointer-events:none;z-index:3}
.dope-range{position:absolute;top:17px;height:6px;background:#ffd16688;border-radius:3px;pointer-events:none}
.dope-grip{position:absolute;top:13px;width:10px;height:13px;margin-left:-5px;padding:0;border:1px solid #0b0c10;border-radius:3px;background:#ffd166;cursor:ew-resize;touch-action:none;z-index:2}
.dope-empty{margin:0;padding:18px 14px;color:var(--muted);line-height:1.6}
.dope-status{margin:0;min-height:24px;padding:4px 12px;font-size:11px;color:#cfc6ff;background:#1b1d24;border-top:1px solid #30333c}
.dope-status[data-state=error]{color:#ffbcae}
`);
    const root=node('section','dope-sheet');root.id='dope-sheet';root.hidden=true;root.setAttribute('aria-labelledby','dope-title');
    const size=node('div','dope-size'),bar=node('div','dope-bar'),tools=node('div','dope-bar'),scroller=node('div','dope-scroll'),grid=node('div','dope-grid'),status=node('p','dope-status');
    const title=node('h2'),count=node('span','dope-count'),line=node('div','dope-line'),guide=node('div','dope-line is-guide'),box=node('div','dope-box');
    title.id='dope-title';status.setAttribute('role','status');status.setAttribute('aria-live','polite');guide.hidden=box.hidden=true;
    size.tabIndex=0;size.setAttribute('role','separator');size.setAttribute('aria-orientation','horizontal');
    scroller.append(grid);root.append(size,bar,tools,scroller,status);document.body.append(root);

    const labels=[];
    const button=(target,pair,run,hint=null)=>{
      const b=node('button');b.type='button';b.addEventListener('click',run);target.append(b);
      labels.push(()=>{b.textContent=t(pair);if(hint)b.title=t(hint);});return b;
    };
    const field=(target,pair,input)=>{
      const wrap=node('label'),name=node('span');wrap.append(name,input);target.append(wrap);
      labels.push(()=>{name.textContent=t(pair);});return input;
    };
    const number=(step,extra={})=>Object.assign(node('input'),{type:'number',step,...extra});
    labels.push(()=>{title.textContent=word('도프시트','Dope sheet');size.setAttribute('aria-label',word('도프시트 높이','Dope sheet height'));grid.setAttribute('aria-label',word('선택한 클립의 키프레임','Keyframes of the selected clips'));});
    bar.append(title,count);
    button(bar,['◀ 이전 키','◀ Previous key'],()=>jump(-1));
    button(bar,['◆ 재생 위치에 키','◆ Key at playhead'],()=>addAtPlayhead(),['고른 속성에 키를 추가해요. 속성을 고르지 않았으면 움직이는 속성 모두에 추가해요.','Adds a key to the chosen property, or to every animated property when none is chosen.']);
    button(bar,['다음 키 ▶','Next key ▶'],()=>jump(1));
    const allButton=button(bar,['모든 속성','All properties'],()=>{showAll=!showAll;refresh();},['키가 없는 속성도 보여요.','Also shows properties without keys.']);
    const snapButton=button(bar,['맞추기','Snap'],()=>{snapping=!snapping;refresh();},['프레임, 재생 위치, 클립 경계, 마커와 다른 키에 맞춰요.','Snaps to frames, the playhead, clip edges, markers and other keys.']);
    const zoomInput=field(bar,['확대','Zoom'],Object.assign(node('input'),{type:'range',min:'1',max:'40',step:'0.5',value:'1'}));
    zoomInput.addEventListener('input',()=>setZoom(Number(zoomInput.value)));
    button(bar,['닫기','Close'],()=>close());
    const copyButton=button(tools,['복사','Copy'],()=>copyKeys()),cutButton=button(tools,['잘라내기','Cut'],()=>copyKeys(true));
    const pasteButton=button(tools,['붙이기','Paste'],()=>pasteKeys(),['색이 표시된 속성에 붙여요. 다른 속성 줄을 누르면 그 속성에 붙일 수 있어요.','Pastes into the highlighted property. Click another row to paste there.']);
    const pasteMode=field(tools,['붙일 위치','Paste at'],node('select'));
    const twinButton=button(tools,['복제','Duplicate'],()=>duplicate(),['고른 키를 재생 위치에 한 번 더 만들어요.','Repeats the selected keys at the playhead.']),deleteButton=button(tools,['삭제','Delete'],()=>run(remove(doc,ids),['키프레임 삭제','Delete keyframes'],r=>word(`키 ${r.removed}개를 지웠어요.`,`${r.removed} keys deleted.`)));
    const timeInput=field(tools,['첫 키 프레임','First key frame'],number('1',{min:'0'}));
    const valueInputs=['v','x','y'].map(axis=>[axis,field(tools,axis==='v'?['값','Value']:[axis.toUpperCase()+' %',axis.toUpperCase()+' %'],number('0.1'))]);
    const easeInput=field(tools,['다음 키까지','To next key'],node('select'));
    const spreadInput=field(tools,['간격 %','Spacing %'],number('1',{min:'1',max:'1000',value:'100'}));
    timeInput.addEventListener('change',()=>{
      const rows=picked(doc,ids),first=Math.min(...rows.flatMap(row=>row.chosen.map(key=>local(row.clip,key))));
      if(rows.length&&timeInput.value.trim()!==''&&Number.isFinite(timeInput.valueAsNumber))moveBy(timeInput.valueAsNumber-first);else drawTools();
    });
    for(const [axis,input] of valueInputs)input.addEventListener('change',()=>{
      if(input.value.trim()===''||!Number.isFinite(input.valueAsNumber)){drawTools();return;}
      run(setValue(doc,ids,axis,input.valueAsNumber),['키프레임 값 변경','Change keyframe value']);
    });
    easeInput.addEventListener('change',()=>{if(easeInput.value)run(setEase(doc,ids,easeInput.value),['키프레임 전환 변경','Change keyframe easing']);});
    spreadInput.addEventListener('change',()=>{
      const factor=spreadInput.valueAsNumber/100;spreadInput.value='100';
      if(Number.isFinite(factor)&&factor!==1)run(scale(doc,ids,bounds()[0],factor,snapping),['키프레임 간격 변경','Change keyframe spacing']);
    });

    const project=()=>host.project,fps=()=>project().fps,playFrame=()=>host.frameCount(host.playhead);
    const say=(text,error=false)=>{status.textContent=text;status.dataset.state=error?'error':'normal';};
    const xOf=frame=>LABEL+PAD+(frame-view.start)*view.scale,frameAt=x=>view.start+(x-LABEL-PAD)/view.scale;
    const lockReason=clip=>host.trackLocked(clip.trackId)?ERRORS.locked:host.groupOf(clip)?ERRORS.group:null;
    const describeClip=clip=>describe(clip,{fps:fps(),asset:host.sourceOf(clip),locked:lockReason(clip)});
    const bounds=()=>{const all=picked(doc,ids).flatMap(({clip,chosen})=>chosen.map(key=>clip.start+local(clip,key)));return [Math.min(...all),Math.max(...all)];};
    const shown=lane=>{const {factor,unit}=LANES[lane];return key=>LANES[lane].axes.map(axis=>Number((key[axis]*factor).toFixed(1))+unit).join(', ');};
    function build(){
      const chosen=new Set(host.selectedIds()),clips=project().clips.filter(clip=>chosen.has(clip.id)).sort((a,b)=>a.start-b.start);
      hiddenClips=Math.max(0,clips.length-MAX_CLIPS);
      return clips.slice(0,MAX_CLIPS).map(describeClip);
    }
    // One plan, one undo step. Nothing changes when the plan reports a reason.
    function run(plan,label,done=null){
      if(plan.error){say(t(plan.error),true);drawTools();return false;}
      if(plan.unchanged){drawTools();return false;}
      const before=ids;ids=new Set(plan.selection);
      try{host.mutate(()=>{for(const clip of project().clips){const change=plan.changes.get(clip.id);if(change)write(clip,change);}},label);}
      catch{ids=before;refresh();return false;}
      const notes=[done?.(plan)??t(label)+'.'];
      if(plan.replaced)notes.push(word(`같은 프레임에 있던 키 ${plan.replaced}개를 바꿨어요.`,`${plan.replaced} keys on the same frame were replaced.`));
      if(plan.clipped)notes.push(word(`범위를 넘는 값 ${plan.clipped}개는 한계값으로 맞췄어요.`,`${plan.clipped} values were limited to the property range.`));
      say(notes.join(' '));return true;
    }
    function moveBy(delta,copyMode=false){
      const plan=move(doc,ids,delta,{copy:copyMode});
      if(plan.unchanged&&delta)say(word('클립의 끝이라 더 옮길 수 없어요.','The keys are at the edge of the clip.'));
      return run(plan,copyMode?['키프레임 복제','Duplicate keyframes']:['키프레임 이동','Move keyframes'],
        r=>word(`키를 ${Number(r.delta.toFixed(2))}프레임 옮겼어요.`,`Keys moved by ${Number(r.delta.toFixed(2))} frames.`));
    }
    function copyKeys(cut=false){
      const next=copy(doc,ids,fps());if(!next){say(t(ERRORS.nothing),true);return;}
      board=next;
      if(cut)run(remove(doc,ids),['키프레임 잘라내기','Cut keyframes'],()=>word(`키 ${next.count}개를 잘라냈어요.`,`${next.count} keys cut.`));
      else{say(word(`키 ${next.count}개를 복사했어요.`,`${next.count} keys copied.`));drawTools();}
    }
    function pasteKeys(source=board,label=['키프레임 붙이기','Paste keyframes'],relative=pasteMode.value==='clip',target=active){
      run(paste(doc,source,{at:playFrame(),active:target,relative,fps:fps()}),label,r=>word(`키 ${r.placed}개를 붙였어요.`,`${r.placed} keys pasted.`));
    }
    // The copy stays on its own properties, so the active row does not redirect it.
    function duplicate(){
      const source=copy(doc,ids,fps());if(!source){say(t(ERRORS.nothing),true);return;}
      moveBy(playFrame()-bounds()[0],true);
    }
    function addAtPlayhead(clipId=null,lane=null,at=playFrame()){
      const target=clipId?{clip:clipId,lane}:active;
      if(target?.lane){
        const clip=doc.find(c=>c.id===target.clip);
        run(insert(doc,target.clip,target.lane,at-clip.start),['키프레임 추가','Add keyframe']);return;
      }
      const plan=insertAll(doc,at);
      if(plan)run(plan,['키프레임 추가','Add keyframes']);else say(word('재생 위치에 키를 추가할 움직이는 속성이 없어요. ‘모든 속성’을 켜고 + 단추를 누르세요.','No animated property at the playhead. Turn on All properties and use the + button.'),true);
    }
    function jump(step){
      const frame=neighbour(doc,playFrame(),step);
      if(frame===null){say(step>0?word('뒤에 키가 없어요.','No later key.'):word('앞에 키가 없어요.','No earlier key.'));return;}
      host.stop();host.setTime(frame/fps());
    }

    // -- Drawing --
    function measure(){
      const start=Math.min(...doc.map(clip=>clip.start)),end=Math.max(...doc.map(clip=>clip.start+clip.length));
      const room=Math.max(120,scroller.clientWidth-LABEL-2*PAD);
      view=doc.length?{start,end,scale:room/Math.max(1,end-start)*zoom}:{start:0,end:1,scale:1};
      grid.style.width=Math.max(scroller.clientWidth-2,LABEL+2*PAD+(view.end-view.start)*view.scale)+'px';
    }
    function drawRuler(){
      const ruler=node('div','dope-ruler'),corner=node('span','dope-corner',word('속성','Property'));ruler.append(corner);
      const steps=[1,2,5,10,fps()/2,fps(),2*fps(),5*fps(),10*fps(),30*fps(),60*fps(),300*fps(),600*fps()].map(Math.round),step=steps.find(n=>n*view.scale>=84)??steps.at(-1);
      for(let frame=Math.ceil(view.start/step)*step;frame<=view.end;frame+=step){const tick=node('span','dope-tick',host.timecode(frame/fps()));tick.style.left=xOf(frame)+'px';ruler.append(tick);}
      if(ids.size>1&&bounds()[1]>bounds()[0]){
        const [first,last]=bounds(),range=node('span','dope-range');range.style.left=xOf(first)+'px';range.style.width=(last-first)*view.scale+'px';ruler.append(range);
        for(const [side,frame,ko,en] of [['start',first,'선택한 키 간격 조절: 시작 쪽','Spacing of the selected keys: start'],['end',last,'선택한 키 간격 조절: 끝 쪽','Spacing of the selected keys: end']]){
          const grip=node('button','dope-grip');grip.type='button';grip.dataset.grip=side;grip.style.left=xOf(frame)+'px';grip.title=word(ko,en);grip.setAttribute('aria-label',grip.title);ruler.append(grip);
        }
      }
      return ruler;
    }
    function drawKey(clip,lane,key){
      const b=node('button','dope-key'),id=keyId(clip,lane,key),frame=clip.start+local(clip,key);
      b.type='button';b.dataset.key=id;b.dataset.ease=key.ease;b.style.left=xOf(frame)+'px';b.setAttribute('aria-pressed',String(ids.has(id)));b.tabIndex=-1;
      const text=[t([LANES[lane].ko,LANES[lane].en]),shown(lane)(key),host.timecode(frame/fps()),t(EASES[key.ease]??EASES.linear)].join(' · ');
      b.title=text;b.setAttribute('aria-label',text);return b;
    }
    function drawRows(){
      const parts=[drawRuler()];
      for(const clip of doc){
        const head=node('div','dope-clip'),name=node('div','dope-label'),span=node('span','dope-span');
        name.append(node('span','dope-name',host.label(clip.source)+(clip.locked?' · '+word('편집 잠김','Locked'):'')));name.title=clip.locked?t(clip.locked):host.label(clip.source);
        span.style.left=xOf(clip.start)+'px';span.style.width=clip.length*view.scale+'px';head.append(name,span);parts.push(head);
        const lanes=Object.entries(clip.lanes).filter(([,keys])=>showAll||keys.length);
        if(!lanes.length){const row=node('div','dope-row'),note=node('div','dope-label');note.append(node('small',null,word('키가 없어요','No keys')));row.append(note);parts.push(row);}
        for(const [lane,keys] of lanes){
          const row=node('div','dope-row'),label=node('div','dope-label'),area=node('span','dope-span'),on=active?.clip===clip.id&&active.lane===lane,reason=clip.locked??clip.blocked[lane];
          row.dataset.clip=clip.id;row.dataset.lane=lane;row.classList.toggle('is-active',on);row.classList.toggle('is-locked',!!reason);
          const title=t([LANES[lane].ko,LANES[lane].en]),add=node('button',null,'+');
          add.type='button';add.dataset.add='';add.disabled=!!reason;add.title=word('재생 위치에 키 추가: ','Add key at playhead: ')+title;add.setAttribute('aria-label',add.title);
          label.append(node('span','dope-name',(on?'▸ ':'')+title),node('small',null,String(keys.length)),add);if(reason)label.title=t(reason);
          area.style.left=xOf(clip.start)+'px';area.style.width=clip.length*view.scale+'px';
          row.append(label,area,...keys.map(key=>drawKey(clip,lane,key)));parts.push(row);
        }
      }
      if(!doc.length)parts.push(node('p','dope-empty',word('타임라인에서 클립을 고르면 위치, 크기, 회전, 불투명도, 밝기, 채도, 블러, 마스크, 볼륨 키가 여기에 모여요.','Select clips in the timeline to see their position, scale, rotation, opacity, brightness, saturation, blur, mask and volume keys here.')));
      else if(hiddenClips)parts.push(node('p','dope-empty',word(`한 번에 ${MAX_CLIPS}개 클립까지 보여요. ${hiddenClips}개는 표시하지 않았어요.`,`Up to ${MAX_CLIPS} clips are shown at once. ${hiddenClips} are not shown.`)));
      grid.replaceChildren(...parts,line,guide,box);
      const first=grid.querySelector(focusId?`[data-key="${CSS.escape(focusId)}"]`:'[data-key]')??grid.querySelector('[data-key]');
      if(first)first.tabIndex=0;
    }
    function drawTools(){
      const rows=picked(doc,ids),chosen=rows.reduce((n,row)=>n+row.chosen.length,0),total=allIds(doc).length,lanes=new Set(rows.map(row=>row.lane));
      count.textContent=word(`클립 ${doc.length}개 · 키 ${total}개 · 선택 ${chosen}개`,`${doc.length} clips · ${total} keys · ${chosen} selected`);
      allButton.setAttribute('aria-pressed',String(showAll));snapButton.setAttribute('aria-pressed',String(snapping));
      for(const control of [copyButton,cutButton,twinButton,deleteButton,timeInput,easeInput])control.disabled=!chosen;
      spreadInput.disabled=chosen<2;pasteButton.disabled=pasteMode.disabled=!board;
      const keep=pasteMode.value||'playhead';
      pasteMode.replaceChildren(...[['playhead',word('재생 위치','Playhead')],['clip',word('클립 안 같은 위치','Same place in clip')]].map(([value,text])=>Object.assign(node('option',null,text),{value})));pasteMode.value=keep;
      if(document.activeElement!==timeInput)timeInput.value=chosen?String(Number(Math.min(...rows.flatMap(row=>row.chosen.map(key=>local(row.clip,key)))).toFixed(2))):'';
      const lane=lanes.size===1?LANES[[...lanes][0]]:null,keys=rows.flatMap(row=>row.chosen);
      for(const [axis,input] of valueInputs){
        const usable=!!lane?.axes.includes(axis),values=usable?new Set(keys.map(key=>Number((key[axis]*lane.factor).toFixed(3)))):new Set();
        input.closest('label').hidden=axis==='v'?!!lane&&!usable:!usable;input.disabled=!usable;
        if(usable){input.min=String(lane.min*lane.factor);input.max=String(lane.max*lane.factor);}
        input.placeholder=values.size>1?word('여러 값','Mixed'):'';input.title=chosen&&!lane?t(ERRORS.mixed):'';
        if(document.activeElement!==input)input.value=values.size===1?String([...values][0]):'';
      }
      const eases=new Set(keys.map(key=>key.ease)),curves=lane?.axes.length===2;
      easeInput.replaceChildren(...[['',eases.size>1?word('여러 전환','Mixed'):'—'],...Object.entries(EASES).filter(([id])=>id!=='bezier'||curves).map(([id,pair])=>[id,t(pair)])].map(([value,text])=>Object.assign(node('option',null,text),{value})));
      easeInput.value=eases.size===1?[...eases][0]:'';
    }
    function movePlayhead(){line.hidden=!doc.length;line.style.left=xOf(playFrame())+'px';}
    function refresh(){
      if(root.hidden)return;
      const focused=grid.contains(document.activeElement)&&document.activeElement.dataset.key;
      drag=null;guide.hidden=box.hidden=true;doc=build();
      const existing=new Set(allIds(doc));ids=new Set([...ids].filter(id=>existing.has(id)));
      if(focusId&&!existing.has(focusId))focusId=[...ids][0]??null;
      if(active&&!doc.some(clip=>clip.id===active.clip&&clip.lanes[active.lane]))active=null;
      measure();drawRows();drawTools();movePlayhead();
      if(focused)grid.querySelector('[data-key][tabindex="0"]')?.focus({preventScroll:true});
    }
    function setZoom(value){
      const centre=playFrame();zoom=limit(value,1,40);zoomInput.value=String(zoom);refresh();
      scroller.scrollLeft=xOf(limit(centre,view.start,view.end))-LABEL-(scroller.clientWidth-LABEL)/2;
    }
    function open(){
      if(!root.hidden)return;
      back=document.activeElement instanceof HTMLElement?document.activeElement:null;
      root.hidden=false;say(word('빈 곳을 끌면 여러 키를 고르고, Alt를 누른 채 키를 끌면 복제해요.','Drag on empty space to select keys. Hold Alt while dragging keys to duplicate them.'));
      refresh();(grid.querySelector('[data-key]')??allButton).focus();
    }
    function close(){
      if(root.hidden)return;
      root.hidden=true;drag=null;if(back?.isConnected)back.focus();back=null;
    }

    // -- Pointer --
    const pointAt=ev=>{const r=grid.getBoundingClientRect();return {x:ev.clientX-r.left,y:ev.clientY-r.top};};
    const keyNode=id=>grid.querySelector(`[data-key="${CSS.escape(id)}"]`);
    const activate=target=>{active=target;};
    const targets=()=>[playFrame(),...doc.flatMap(clip=>[clip.start,clip.start+clip.length]),...(project().markers??[]).map(m=>host.frameCount(m.time)),
      ...doc.flatMap(clip=>Object.entries(clip.lanes).flatMap(([lane,keys])=>keys.filter(key=>!ids.has(keyId(clip,lane,key))).map(key=>clip.start+local(clip,key))))];
    function choose(id,add){
      if(add){if(ids.has(id))ids.delete(id);else ids.add(id);}
      else if(!ids.has(id))ids=new Set([id]);
      focusId=id;const [clip,lane]=id.split('/');activate({clip,lane});
    }
    function redrawSelection(){drawRows();drawTools();movePlayhead();}
    scroller.addEventListener('pointerdown',ev=>{
      if(ev.button!==0||drag)return;
      const key=ev.target.closest('[data-key]'),grip=ev.target.closest('[data-grip]'),row=ev.target.closest('.dope-row[data-lane]'),at=pointAt(ev);
      if(ev.target.closest('.dope-label')){
        if(row&&!ev.target.closest('button')){activate({clip:row.dataset.clip,lane:row.dataset.lane});redrawSelection();}
        return;
      }
      if(ev.target===scroller&&(ev.offsetX>scroller.clientWidth||ev.offsetY>scroller.clientHeight))return;
      if(key){
        choose(key.dataset.key,ev.shiftKey||ev.metaKey!==ev.ctrlKey);redrawSelection();keyNode(focusId)?.focus({preventScroll:true});
        if(!ids.has(focusId))return;
        const held=picked(doc,new Set([focusId]))[0],reason=picked(doc,ids).map(r=>r.clip.locked??r.clip.blocked[r.lane]).find(Boolean);
        if(reason){say(t(reason),true);return;}
        drag={kind:'move',from:at.x,origin:held.clip.start+local(held.clip,held.chosen[0]),delta:0,copy:ev.altKey};
      }else if(grip){
        const [first,last]=bounds(),end=grip.dataset.grip==='end';drag={kind:'scale',from:at.x,origin:end?last:first,pivot:end?first:last,factor:1};
      }else if(ev.target.closest('.dope-ruler')){drag={kind:'scrub'};host.stop();scrub(at.x);}
      else if(doc.length){drag={kind:'box',from:at,keep:ev.shiftKey?new Set(ids):new Set(),row:row&&{clip:row.dataset.clip,lane:row.dataset.lane}};}
      if(drag){drag.pointer=ev.pointerId;scroller.setPointerCapture(ev.pointerId);ev.preventDefault();}
    });
    function scrub(x){host.setTime(limit(Math.round(frameAt(x)),view.start,view.end)/fps());}
    function aim(frame,free){
      const found=snapping&&!free?snap(frame,targets(),7/view.scale):{frame,target:null};
      guide.hidden=found.target===null;if(found.target!==null)guide.style.left=xOf(found.target)+'px';
      return found.frame;
    }
    scroller.addEventListener('pointermove',ev=>{
      if(!drag||ev.pointerId!==drag.pointer)return;
      const at=pointAt(ev);
      if(drag.kind==='scrub')scrub(at.x);
      else if(drag.kind==='move'){
        if(!drag.moved&&Math.abs(at.x-drag.from)<3)return;
        drag.moved=true;drag.copy=ev.altKey;
        drag.delta=limitMove(picked(doc,ids),aim(drag.origin+(at.x-drag.from)/view.scale,ev.metaKey!==ev.ctrlKey)-drag.origin);
        for(const {clip,lane,chosen} of picked(doc,ids))for(const key of chosen){const n=keyNode(keyId(clip,lane,key));if(n)n.style.left=xOf(clip.start+local(clip,key)+drag.delta)+'px';}
        say((drag.copy?word('복제: ','Duplicate: '):'')+(drag.delta>0?'+':'')+Number(drag.delta.toFixed(2))+word('프레임 · ',' frames · ')+host.timecode((drag.origin+drag.delta)/fps()));
      }else if(drag.kind==='scale'){
        const wanted=aim(drag.origin+(at.x-drag.from)/view.scale,ev.metaKey!==ev.ctrlKey);
        drag.factor=Math.max(.01,(wanted-drag.pivot)/(drag.origin-drag.pivot));
        for(const {clip,lane,chosen} of picked(doc,ids))for(const key of chosen){const n=keyNode(keyId(clip,lane,key));if(n)n.style.left=xOf(drag.pivot+(clip.start+local(clip,key)-drag.pivot)*drag.factor)+'px';}
        say(word('간격 ','Spacing ')+(drag.factor*100).toFixed(1)+'%');
      }else if(drag.kind==='box'){
        const left=Math.min(drag.from.x,at.x),top=Math.min(drag.from.y,at.y),right=Math.max(drag.from.x,at.x),bottom=Math.max(drag.from.y,at.y);
        drag.moved||=right-left>3||bottom-top>3;if(!drag.moved)return;
        box.hidden=false;Object.assign(box.style,{left:left+'px',top:top+'px',width:right-left+'px',height:bottom-top+'px'});
        const base=grid.getBoundingClientRect().top;
        const rows=[...grid.querySelectorAll('.dope-row[data-lane]')].map(n=>{const r=n.getBoundingClientRect();return {top:r.top-base,bottom:r.bottom-base,keys:[...n.querySelectorAll('[data-key]')].map(k=>({id:k.dataset.key,x:parseFloat(k.style.left)}))};});
        ids=new Set([...drag.keep,...inBox(rows,{left,right,top,bottom})]);
        for(const n of grid.querySelectorAll('[data-key]'))n.setAttribute('aria-pressed',String(ids.has(n.dataset.key)));
      }
    });
    scroller.addEventListener('pointerup',ev=>{
      if(!drag||ev.pointerId!==drag.pointer)return;
      const done=drag;drag=null;guide.hidden=box.hidden=true;
      if(done.kind==='move'&&done.moved){if(!moveBy(done.delta,done.copy))redrawSelection();}
      else if(done.kind==='scale'&&done.factor!==1){if(!run(scale(doc,ids,done.pivot,done.factor,snapping),['키프레임 간격 변경','Change keyframe spacing']))redrawSelection();}
      else if(done.kind==='box'){
        if(!done.moved){ids=done.keep;if(done.row)active=done.row;}
        else{focusId=[...ids][0]??focusId;say(word(`키 ${ids.size}개를 골랐어요.`,`${ids.size} keys selected.`));}
        redrawSelection();if(ids.size)keyNode(focusId)?.focus({preventScroll:true});
      }
    });
    const cancelDrag=()=>{if(!drag)return;drag=null;guide.hidden=box.hidden=true;redrawSelection();};
    scroller.addEventListener('pointercancel',cancelDrag);
    scroller.addEventListener('dblclick',ev=>{
      // Pointer capture makes the scroller the target, so look the row up by position.
      const hit=document.elementFromPoint(ev.clientX,ev.clientY),row=hit?.closest('.dope-row[data-lane]');
      if(row&&!hit.closest('button,.dope-label'))addAtPlayhead(row.dataset.clip,row.dataset.lane,Math.round(frameAt(pointAt(ev).x)));
    });
    grid.addEventListener('click',ev=>{
      const row=ev.target.closest('.dope-row[data-lane]');
      if(ev.target.closest('[data-add]')){activate({clip:row.dataset.clip,lane:row.dataset.lane});addAtPlayhead(row.dataset.clip,row.dataset.lane);}
      else if(ev.detail===0&&ev.target.closest('[data-key]')){choose(ev.target.closest('[data-key]').dataset.key,true);redrawSelection();keyNode(focusId)?.focus();}
    });
    scroller.addEventListener('wheel',ev=>{
      if(ev.metaKey===ev.ctrlKey)return;
      ev.preventDefault();setZoom(zoom*(ev.deltaY<0?1.2:1/1.2));
    },{passive:false});

    // -- Keyboard --
    function step(target,key,extend){
      const rows=[...grid.querySelectorAll('.dope-row[data-lane]')].map(row=>[...row.querySelectorAll('[data-key]')]).filter(row=>row.length),at=rows.findIndex(row=>row.includes(target)),x=parseFloat(target.style.left);
      const across={ArrowLeft:-1,ArrowRight:1}[key],along={ArrowUp:-1,ArrowDown:1}[key];
      const near=row=>row?.reduce((a,b)=>Math.abs(parseFloat(b.style.left)-x)<Math.abs(parseFloat(a.style.left)-x)?b:a);
      const next=across?rows[at][rows[at].indexOf(target)+across]:near(rows[at+along]);
      if(!next)return;
      focusId=next.dataset.key;if(extend)ids.add(focusId);
      const [clip,lane]=focusId.split('/');activate({clip,lane});redrawSelection();keyNode(focusId)?.focus();keyNode(focusId)?.scrollIntoView({block:'nearest',inline:'nearest'});
    }
    root.addEventListener('keydown',ev=>{
      if(ev.isComposing||ev.target.closest('input,select'))return;
      const mod=ev.metaKey!==ev.ctrlKey,key=ev.target.closest('[data-key]'),arrow=/^Arrow/.test(ev.key),sideways=ev.key==='ArrowLeft'||ev.key==='ArrowRight',sign=ev.key==='ArrowLeft'||ev.key==='ArrowDown'?-1:1;
      const nudge=()=>{
        if(key&&!ids.size)ids.add(key.dataset.key);
        const amount=sign*(ev.shiftKey?10:1);
        if(sideways)moveBy(amount);
        else{
          const rows=picked(doc,ids),axis=rows.every(row=>LANES[row.lane].axes.length===2)?'y':'v';
          run(setValue(doc,ids,axis,amount,{by:true}),['키프레임 값 변경','Change keyframe value']);
        }
      };
      const grip=ev.target.closest('[data-grip]');
      const stretch=()=>{
        const [first,last]=bounds(),end=grip.dataset.grip==='end',pivot=end?first:last,from=end?last:first,side=grip.dataset.grip;
        run(scale(doc,ids,pivot,(from+sign*(ev.shiftKey?10:1)-pivot)/(from-pivot),snapping),['키프레임 간격 변경','Change keyframe spacing']);
        grid.querySelector(`[data-grip="${side}"]`)?.focus();
      };
      let action=null;
      if(mod&&!ev.altKey&&!ev.shiftKey)action={KeyA:()=>{ids=new Set(allIds(doc));redrawSelection();keyNode(focusId??[...ids][0])?.focus();},KeyC:()=>copyKeys(),KeyX:()=>copyKeys(true),KeyV:()=>pasteKeys(),KeyD:duplicate}[ev.code];
      else if(ev.key==='Delete'||ev.key==='Backspace')action=()=>deleteButton.click();
      else if(ev.key==='Escape')action=()=>{if(drag)cancelDrag();else if(ids.size){ids=new Set();redrawSelection();keyNode(focusId)?.focus();}else close();};
      else if(grip&&sideways&&!mod&&!ev.altKey)action=stretch;
      else if(key&&arrow&&!mod)action=ev.altKey?nudge:()=>step(key,ev.key,ev.shiftKey);
      if(!action)return;
      ev.preventDefault();ev.stopPropagation();action();
    });

    // -- Height --
    const setHeight=value=>{const h=Math.round(limit(value,190,innerHeight*.75));root.style.height=h+'px';size.setAttribute('aria-valuenow',String(h));size.setAttribute('aria-valuemin','190');size.setAttribute('aria-valuemax',String(Math.round(innerHeight*.75)));try{localStorage.setItem(HEIGHT_KEY,String(h));}catch{}};
    size.addEventListener('pointerdown',ev=>{if(ev.button===0){size.setPointerCapture(ev.pointerId);ev.preventDefault();}});
    size.addEventListener('pointermove',ev=>{if(size.hasPointerCapture(ev.pointerId))setHeight(innerHeight-ev.clientY);});
    size.addEventListener('keydown',ev=>{const by={ArrowUp:20,ArrowDown:-20}[ev.key];if(by){ev.preventDefault();ev.stopPropagation();setHeight(root.offsetHeight+by);}});
    try{const saved=Number(localStorage.getItem(HEIGHT_KEY));if(saved)setHeight(saved);}catch{}
    size.setAttribute('aria-valuenow',String(root.offsetHeight||320));

    const relabel=()=>{for(const label of labels)label();refresh();};
    F.ui.onLanguage(relabel);relabel();
    new ResizeObserver(()=>{if(!drag)refresh();}).observe(scroller);
    F.on('render',refresh);F.on('selection',refresh);F.on('time',()=>{if(!root.hidden)movePlayhead();});
    F.on('loaded',()=>{ids=new Set();active=null;refresh();});
    F.command({id:'dope-sheet.toggle',ko:'도프시트 열기/닫기',en:'Show or hide the dope sheet',group:'effects',keys:'Alt+Shift+K',keywords:'키프레임 keyframe dope sheet 애니메이션 animation',run:()=>root.hidden?open():close()});
  });
})();
