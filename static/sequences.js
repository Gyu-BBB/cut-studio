// Several sequences in one project: tabs above the timeline, nesting, and the state of nested clips.
// The open sequence stays in the ordinary project fields; project.sequences names all of them in
// tab order and holds the content of the others. A nested clip shows a derived file that
// sequences.py renders; the server alone decides which file belongs to the present content.
(() => {
  'use strict';
  // What belongs to the whole project; the same list as PROJECT_FIELDS in sequences.py.
  const SHARED=new Set(['id','name','assets','mediaBin','projectMetadata','subclips','captionStyles','trackPaths','sourceMarkers','markerCategories','sequences']);
  const SILENT=new Set(['markers','exportRange','projectNotes','edlExchange','aafTimecode','aafReferenceBinding']);
  // The shared fields that change the picture or the sound of a sequence.
  const LOOKS=['binEffects','captionStyles'];
  const MAX_SEQUENCES=24,MAX_BYTES=2*1024*1024-32768,MAX_CLIPS=180,MAX_TRACKS=16,FIRST='main';
  const PLAIN_TRACK=new Set(['id','name','type','muted','locked','syncRipple','audioSolo','editOff','insertTarget']);
  // What project format 3 (referenced subclips) cannot hold; the same list as clip_groups.raw_scope.
  const FORMAT3={root:['clipGroups','trackGroups','trackAdjustment','trackColorAdjustment','schema'],track:['role','psdRaster'],
    clip:['angleGroup','multicamGroup','trackMatte','adjustmentLayer','transition','audioCrossfade','linkedSource','stampDocument',
      'fillDocument','regionDocument','brushDocument','vectorDocument']};
  const shared=key=>SHARED.has(key)||key.startsWith('bin');
  const copy=value=>JSON.parse(JSON.stringify(value));
  // The same cleaning as slug() in server.py, so that a saved name comes back unchanged.
  const cleanName=(text,fallback)=>String(text??'').trim().slice(0,80).replace(/[\x00-\x1f\x7f/\\:]/g,'_').replace(/^[ .]+|[ .]+$/g,'')||fallback;

  const list=p=>p.sequences?.list??[{id:FIRST,name:''}];
  const activeId=p=>p.sequences?.active??FIRST;
  const rowOf=(p,id)=>list(p).find(r=>r.id===id);
  function ensureState(p,name){return p.sequences??={active:FIRST,list:[{id:FIRST,name}]};}
  function extract(p){
    const data={};
    for(const [key,value] of Object.entries(p))if(!shared(key))data[key]=value;
    if(data.version===3)data.version=1;
    return data;
  }
  const contentOf=(p,id)=>id===activeId(p)?extract(p):rowOf(p,id)?.data;
  // Swap the open sequence with a stored one, in place. Not an edit.
  function activate(p,id){
    const state=p.sequences,to=state?.list.find(r=>r.id===id);
    if(!to?.data)return false;
    const from=state.list.find(r=>r.id===state.active),version=p.version,data=extract(p);
    for(const key of Object.keys(p))if(!shared(key))delete p[key];
    Object.assign(p,to.data);
    if(version===3)p.version=3;
    from.data=data;delete to.data;delete to.closed;state.active=id;
    return true;
  }
  // Project format 3 refuses special tracks and clips, so such a sequence cannot be the open one.
  function openProblem(p,id){
    if(p.version!==3)return null;
    const data=rowOf(p,id)?.data,has=(row,keys)=>keys.some(k=>Object.hasOwn(row,k));
    return data&&(has(data,FORMAT3.root)||data.tracks.some(t=>has(t,FORMAT3.track))||data.clips.some(c=>has(c,FORMAT3.clip)))?'format3':null;
  }
  function blank(p,makeId,names){
    return {version:1,width:p.width,height:p.height,fps:p.fps,clips:[],markers:[],exportRange:{},tracks:[
      {id:makeId(),name:names[0],type:'audio',muted:false},{id:makeId(),name:names[1],type:'visual',muted:false},
      {id:makeId(),name:names[2],type:'visual',muted:false}]};
  }

  // -- Nested clips ----------------------------------------------------------
  function sequenceOf(p,clip,assets){
    if(clip.sequenceId&&rowOf(p,clip.sequenceId))return clip.sequenceId;
    const id=(assets??p.assets).find(a=>a.id===clip.assetId)?.sequenceId;
    return id&&rowOf(p,id)?id:null;
  }
  function graph(p){
    const edges=new Map();
    for(const row of list(p)){
      const inside=new Set();
      for(const clip of contentOf(p,row.id).clips){const id=sequenceOf(p,clip);if(id)inside.add(id);}
      edges.set(row.id,inside);
    }
    return edges;
  }
  // Does `outer` contain `inner`, directly or through other sequences?
  function contains(edges,outer,inner,seen=new Set()){
    if(seen.has(outer))return false;
    seen.add(outer);
    return [...edges.get(outer)??[]].some(id=>id===inner||contains(edges,id,inner,seen));
  }
  const wouldCycle=(p,parent,child)=>{const edges=graph(p);return parent===child||contains(edges,child,parent);};
  const parentsOf=(p,id)=>[...graph(p)].filter(([,inside])=>inside.has(id)).map(([parent])=>parent);
  const looped=p=>{const edges=graph(p);return [...edges.keys()].some(id=>contains(edges,id,id));};
  const nestedIds=p=>new Set([...graph(p).values()].flatMap(ids=>[...ids]));

  function hash(text){
    let a=0xdeadbeef,b=0x41c6ce57;
    for(let i=0;i<text.length;i++){const c=text.charCodeAt(i);a=Math.imul(a^c,2654435761);b=Math.imul(b^c,1597334677);}
    a=Math.imul(a^(a>>>16),2246822507)^Math.imul(b^(b>>>13),3266489909);b=Math.imul(b^(b>>>16),2246822507)^Math.imul(a^(a>>>13),3266489909);
    return (b>>>0).toString(16).padStart(8,'0')+(a>>>0).toString(16).padStart(8,'0');
  }
  // Fingerprint of what a sequence shows, through all of its nested sequences. Only used to notice
  // a change in this window; the key of the rendered file is computed by the server.
  function prints(p){
    const done=new Map(),effects=LOOKS.map(k=>[k,p[k]]);
    function visit(id,path=[]){
      if(done.has(id))return done.get(id);
      if(path.includes(id))return 'cycle';
      const data=contentOf(p,id),body=Object.entries(data).filter(([k])=>!SILENT.has(k)&&k!=='clips'&&k!=='version').sort(([a],[b])=>a<b?-1:1);
      const clips=data.clips.map(c=>{const child=sequenceOf(p,c);return child?{...c,assetId:visit(child,[...path,id])}:c;});
      const value=hash(JSON.stringify([body,clips,effects]));
      done.set(id,value);return value;
    }
    for(const row of list(p))visit(row.id);
    return done;
  }

  // -- Nesting the selection --------------------------------------------------
  // Plans the replacement of the chosen clips by one nested clip that leaves the picture and the
  // sound of the outer timeline as they were, or explains why that is not possible.
  function nestPlan(p,ids){
    const chosen=new Set(ids),frames=t=>Math.round(t*p.fps),order=new Map(p.tracks.map((t,i)=>[t.id,i]));
    for(let size=-1;size!==chosen.size;){
      size=chosen.size;
      for(const c of p.clips)if(c.avPeerId&&chosen.has(c.id))chosen.add(c.avPeerId);
      for(const g of p.clipGroups??[])if(g.members.some(m=>chosen.has(m.clipId)))for(const m of g.members)chosen.add(m.clipId);
    }
    const inside=p.clips.filter(c=>chosen.has(c.id)),outside=p.clips.filter(c=>!chosen.has(c.id));
    if(!inside.length)return {error:'empty'};
    const track=c=>p.tracks[order.get(c.trackId)];
    if(inside.some(c=>track(c).locked))return {error:'locked'};
    if(p.stillWorkingColor)return {error:'linear'};
    const from=c=>frames(c.start),to=c=>frames(c.start)+frames(c.duration),meets=(a,b)=>from(a)<to(b)&&from(b)<to(a);
    const byId=new Map(p.clips.map(c=>[c.id,c]));
    for(const c of p.clips)for(const id of [c.transition?.fromId,c.audioCrossfade?.fromId])
      if(byId.has(id)&&chosen.has(c.id)!==chosen.has(id))return {error:'link'};
    const mattes=new Set(p.clips.map(c=>c.trackMatte?.track).filter(Boolean));
    for(const c of p.clips)if(c.trackMatte)for(const m of p.clips)
      if(m.trackId===c.trackMatte.track&&meets(c,m)&&chosen.has(c.id)!==chosen.has(m.id))return {error:'matte'};
    const shown=inside.filter(c=>!mattes.has(c.trackId));
    if(!shown.length)return {error:'matte'};
    const start=Math.min(...inside.map(from)),end=Math.max(...shown.map(to)),visual=shown.some(c=>c.kind!=='audio');
    const seen=c=>c.kind!=='audio'&&!track(c).muted&&!mattes.has(c.trackId),place=c=>order.get(c.trackId)+p.clips.indexOf(c)/1e4;
    const lower=shown.filter(seen),others=outside.filter(seen);
    if(lower.some(c=>c.blendMode&&c.blendMode!=='normal'&&others.some(o=>place(o)<place(c)&&meets(o,c))))return {error:'blend'};
    // The nested clip must keep its place between the clips that stay and any adjustment of lower tracks.
    const walls=[];
    for(const o of others)for(const c of lower)if(meets(o,c))walls.push([place(o),place(c)>place(o)]);
    for(const adjustment of [p.trackAdjustment,p.trackColorAdjustment])
      if(adjustment&&order.has(adjustment.ownerId))for(const c of lower)walls.push([order.get(adjustment.ownerId),order.get(c.trackId)>order.get(adjustment.ownerId)]);
    const keeps=at=>walls.every(([wall,above])=>above?at>wall:at<wall);
    const solo=inside.some(c=>track(c).audioSolo&&!track(c).muted),muted=inside.every(c=>track(c).muted);
    const free=t=>!outside.some(c=>c.trackId===t.id&&from(c)<end&&to(c)>start);
    // Reuse a track only when it adds nothing of its own; its gain or effects would apply twice.
    const neutral=t=>!t.locked&&!mattes.has(t.id)&&!!t.muted===muted&&!!t.audioSolo===solo&&
      Object.entries(t).every(([k,v])=>PLAIN_TRACK.has(k)||!v||Array.isArray(v)&&!v.length);
    const used=[...new Set(shown.filter(c=>(c.kind!=='audio')===visual).map(c=>c.trackId))].map(id=>order.get(id)).sort((a,b)=>b-a);
    const at=used.find(i=>neutral(p.tracks[i])&&free(p.tracks[i])&&keeps(i+.5));
    const slot={start:start/p.fps,duration:(end-start)/p.fps,visual};
    if(at!==undefined)slot.trackId=p.tracks[at].id;
    else{
      if(!keeps(used[0]+.99))return {error:'order'};
      if(p.tracks.length>=MAX_TRACKS)return {error:'tracks'};
      slot.insertAt=used[0]+1;slot.track={type:visual?'visual':'audio',muted,...(solo?{audioSolo:true}:{})};
    }
    const keep=new Set([...inside.map(c=>c.trackId),...inside.map(c=>c.trackMatte?.track)]),moved=(p.clipGroups??[]).filter(g=>g.members.some(m=>chosen.has(m.clipId)));
    const data={version:moved.length?2:1,width:p.width,height:p.height,fps:p.fps,tracks:copy(p.tracks.filter(t=>keep.has(t.id))),
      clips:inside.map(c=>({...copy(c),start:(from(c)-start)/p.fps})),markers:[],exportRange:{}};
    if(moved.length)data.clipGroups=copy(moved);
    return {ids:inside.map(c=>c.id),data,slot,groups:moved.map(g=>g.id)};
  }
  // Applies a plan inside one edit. `asset` is the derived file of the new sequence.
  function applyNest(p,plan,{sequence,clip,track,asset}){
    const gone=new Set(plan.ids),{slot}=plan,trackId=slot.trackId??track.id;
    if(!slot.trackId)p.tracks.splice(slot.insertAt,0,{id:track.id,name:track.name,...slot.track});
    p.sequences.list.push({...sequence,data:plan.data});
    if(!p.assets.some(a=>a.id===asset.id))p.assets.push(asset);
    const at=p.clips.findIndex(c=>gone.has(c.id));
    p.clips.splice(at,0,{...clip,kind:slot.visual?'video':'audio',trackId,assetId:asset.id,sequenceId:sequence.id,start:slot.start,sourceIn:0,
      duration:slot.duration,...(slot.visual?{}:{audioFromVideo:true,avOriginId:clip.id})});
    p.clips=p.clips.filter(c=>!gone.has(c.id));
    if(p.clipGroups)p.clipGroups=p.clipGroups.filter(g=>!plan.groups.includes(g.id));
  }
  // Point every nested clip at the present derived files. Returns how many clips became shorter.
  function relink(p,assets){
    let changed=false,shortened=0;const before=p.assets,dropped=new Map();
    for(const row of list(p))for(const c of (row.id===activeId(p)?p:row.data).clips){
      const id=sequenceOf(p,c,before),asset=assets[id];
      if(!asset||c.assetId===asset.id&&c.sequenceId===id)continue;
      const fps=(row.id===activeId(p)?p:row.data).fps,length=Math.max(1,Math.floor(asset.duration*fps+1e-6));
      const start=Math.min(Math.round(c.sourceIn*fps),length-1),room=length-start,want=Math.round(c.duration*fps);
      dropped.set(c.assetId,asset.id);
      Object.assign(c,{assetId:asset.id,sequenceId:id});changed=true;
      if(start/fps!==c.sourceIn)c.sourceIn=start/fps;
      if(want>room&&!c.speedCurve&&!c.ratePercent){c.duration=room/fps;shortened++;}
      // A clip group repeats the source window of its members.
      for(const g of (row.id===activeId(p)?p:row.data).clipGroups??[])for(const m of g.members)if(m.clipId===c.id)
        Object.assign(m,{assetId:c.assetId,sourceInFrame:Math.round(c.sourceIn*fps),durationFrames:Math.round(c.duration*fps)});
    }
    for(const asset of Object.values(assets))if([...dropped.values()].includes(asset.id)&&!p.assets.some(a=>a.id===asset.id))p.assets=[...p.assets,asset];
    const used=usedAssets(p);
    for(const [old,next] of dropped)if(!used.has(old)&&old!==next){
      p.assets=p.assets.filter(a=>a.id!==old);
      const bin=p.mediaBin?.assignments;
      if(bin&&Object.hasOwn(bin,old)){bin[next]??=bin[old];delete bin[old];}
      globalThis.CutStudioEffectScopes?.moveSource(p,old,next);
    }
    return {changed,shortened};
  }
  // Every asset any sequence refers to, for the media bin.
  function usedAssets(p){
    const known=new Set(p.assets.map(a=>a.id)),used=new Set();
    const walk=value=>{
      if(typeof value==='string'){if(known.has(value))used.add(value);}
      else if(value&&typeof value==='object')for(const v of Object.values(value))walk(v);
    };
    walk(p.clips);for(const row of list(p))walk(row.data?.clips);
    return used;
  }
  const byteLength=value=>new TextEncoder().encode(JSON.stringify(value)).length;
  const api=Object.freeze({SHARED,MAX_SEQUENCES,MAX_BYTES,shared,cleanName,list,activeId,extract,contentOf,ensureState,activate,openProblem,blank,
    sequenceOf,graph,contains,wouldCycle,looped,parentsOf,nestedIds,prints,nestPlan,applyNest,relink,usedAssets,byteLength});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}

  const F=window.CutStudioFeatures,{ui}=F,ROUTE='/api/x/sequences/refresh';
  F.declareRootField('sequences');
  F.register('sequences',host=>{
    const t=(ko,en)=>host.text(ko,en),$=id=>document.getElementById(id),wait=ms=>new Promise(done=>setTimeout(done,ms));
    const views=new Map();                 // sequence ID -> playhead, zoom, scroll, selection
    let shown=null,trail=[],known=null,job=null,failure=null,timer=0,rename=null,savedPrints=null,playhead=0;
    const label=row=>row.name||t('시퀀스 1','Sequence 1');
    const nameOf=id=>{const row=rowOf(host.project,id);return row?label(row):'';};
    const commit=(step,names)=>host.project.version===2?host.mutateGrouped(step,true,names):host.mutate(step,names);
    const refuse=(ko,en)=>{host.notify(t(ko,en),true);return false;};
    const nextName=()=>{
      const used=new Set(list(host.project).map(label));
      for(let n=1;;n++){const name=t('시퀀스 ','Sequence ')+n;if(!used.has(name))return name;}
    };
    function settled(){
      const field=document.activeElement;
      if(field?.matches?.('input,textarea')&&field.closest('#inspector'))field.blur();
      if(host.saving||host.dragging)return refuse('저장이나 드래그가 끝난 뒤 다시 시도하세요.','Wait until saving or dragging has finished.');
      return true;
    }
    function fits(p){
      if(byteLength(p)<=MAX_BYTES)return true;
      return refuse('프로젝트가 저장할 수 있는 크기(2MB)를 넘어요. 쓰지 않는 시퀀스를 지운 뒤 다시 시도하세요.','The project would exceed the 2 MB limit. Delete sequences you do not need and try again.');
    }
    function room(){
      return list(host.project).length<MAX_SEQUENCES||refuse('시퀀스는 최대 24개까지 만들 수 있어요.','A project can hold up to 24 sequences.');
    }

    // -- Opening a sequence -------------------------------------------------
    function rememberView(id){
      const scroll=$('timeline-scroll');
      views.set(id,{playhead:host.playhead,zoom:host.zoom,left:scroll?.scrollLeft??0,top:scroll?.scrollTop??0,clip:host.selected,track:host.activeTrack,
        ids:[...window.CutStudioSelection?.ids?.()??[]]});
    }
    function applyView(view){
      if(view.zoom&&view.zoom!==host.zoom)host.zoomAround(view.zoom);
      host.setTime(view.playhead??0);
      const scroll=$('timeline-scroll');
      if(scroll&&view.left!=null){scroll.scrollLeft=view.left;scroll.scrollTop=view.top??0;}
      if(view.ids?.length>1)window.CutStudioSelection?.set?.(view.ids);
    }
    function open(id,{path=[],view=null}={}){
      const p=host.project;
      if(!rowOf(p,id)||id===activeId(p)||!settled())return false;
      if(openProblem(p,id))return refuse('서브클립이 있는 프로젝트에서는 전환·그룹·자막 트랙 같은 특수 편집이 있는 시퀀스를 열 수 없어요. 서브클립을 모두 지운 일반 사본에서 여세요.',
        'A project with referenced subclips cannot open a sequence that uses transitions, groups or caption tracks. Open it in an ordinary copy without subclips.');
      host.stop();rememberView(activeId(p));
      const next={...views.get(id),...view};
      trail=path;shown=id;
      host.adopt(()=>activate(host.project,id),{clip:next.clip??null,track:next.track??null});
      applyView(next);
      return true;
    }
    function openNested(clip){
      const p=host.project,id=clip&&sequenceOf(p,clip);
      if(!id)return refuse('중첩 시퀀스 클립을 먼저 선택하세요.','Select a nested sequence clip first.');
      const inside=host.playhead>=clip.start&&host.playhead<clip.start+clip.duration;
      host.select(clip.id);
      const view=inside&&!clip.speedCurve&&!clip.ratePercent&&!clip.reverseVideo?{playhead:clip.sourceIn+host.playhead-clip.start}:null;
      return open(id,{path:[...trail,{id:activeId(p),clip:clip.id}],view});
    }
    function openParent(index=trail.length-1){
      const step=trail[index];
      if(!step)return refuse('돌아갈 상위 시퀀스가 없어요.','There is no parent sequence to return to.');
      return open(step.id,{path:trail.slice(0,index),view:{clip:step.clip}});
    }
    function step(direction){
      const rows=list(host.project).filter(r=>!r.closed),at=rows.findIndex(r=>r.id===activeId(host.project));
      if(rows.length>1)open(rows[(at+direction+rows.length)%rows.length].id);
    }

    // -- Editing the list ---------------------------------------------------
    const ready=p=>ensureState(p,t('시퀀스 1','Sequence 1'));
    function create(){
      if(!room()||!settled())return;
      const id=host.uid(),name=nextName(),data=blank(host.project,host.uid,[t('오디오 1','Audio 1'),t('영상 1','Video 1'),t('그래픽 1','Graphics 1')]);
      commit(()=>ready(host.project).list.push({id,name,data}),['새 시퀀스','New sequence']);
      open(id);
    }
    function duplicate(id){
      const p=host.project,data=contentOf(p,id);
      if(!data||!room()||!settled())return;
      const row={id:host.uid(),name:cleanName(nameOf(id).slice(0,70)+t(' 사본',' copy')),data:copy(data)};
      if(!fits([p,row]))return;
      commit(()=>{const state=ready(host.project);state.list.splice(state.list.findIndex(r=>r.id===id)+1,0,row);},['시퀀스 복제','Duplicate sequence']);
      open(row.id);
    }
    function setName(id,text){
      const name=cleanName(text,nameOf(id));
      if(name===nameOf(id))return;
      commit(()=>{
        ready(host.project).list.find(r=>r.id===id).name=name;
        for(const a of host.project.assets)if(a.sequenceId===id)a.name=name;
      },['시퀀스 이름 바꾸기','Rename sequence']);
    }
    function move(id,direction,target=null){
      const rows=list(host.project),from=rows.findIndex(r=>r.id===id);
      const to=target===null?from+direction:rows.findIndex(r=>r.id===target);
      if(from<0||to<0||to>=rows.length||from===to)return;
      commit(()=>{const state=ready(host.project);state.list.splice(to,0,...state.list.splice(from,1));},['시퀀스 순서 바꾸기','Reorder sequences']);
    }
    function neighbour(id){
      const rows=list(host.project).filter(r=>!r.closed||r.id===id),at=rows.findIndex(r=>r.id===id);
      return rows[at+1]??rows[at-1];
    }
    function close(id){
      if(id===activeId(host.project)){
        const next=neighbour(id);
        if(!next)return refuse('마지막 시퀀스 탭은 닫을 수 없어요.','The last sequence tab cannot be closed.');
        if(!open(next.id))return;
      }
      commit(()=>{ready(host.project).list.find(r=>r.id===id).closed=true;},['시퀀스 탭 닫기','Close sequence tab']);
      host.notify(t('탭을 닫았어요. 시퀀스 목록에서 다시 열 수 있어요.','Closed the tab. Reopen it from the sequence list.'));
    }
    function remove(id){
      const p=host.project,parents=parentsOf(p,id);
      if(parents.length)return refuse('다른 시퀀스에 들어 있어서 지울 수 없어요. 먼저 중첩 클립을 지우세요: '+parents.map(nameOf).join(', '),
        'It is nested in another sequence. Delete the nested clips first: '+parents.map(nameOf).join(', '));
      if(list(p).length<2)return refuse('시퀀스가 하나 이상 있어야 해요.','A project needs at least one sequence.');
      if(id===activeId(p)&&!open((neighbour(id)??list(p).find(r=>r.id!==id)).id))return;
      commit(()=>{
        const q=host.project,used=usedAssets(q),gone=q.assets.filter(a=>a.sequenceId===id&&!used.has(a.id));
        q.sequences.list=q.sequences.list.filter(r=>r.id!==id);
        q.assets=q.assets.filter(a=>!gone.includes(a));
        for(const a of gone){delete q.mediaBin?.assignments?.[a.id];window.CutStudioEffectScopes?.moveSource(q,a.id,null);}
      },['시퀀스 삭제','Delete sequence']);
      host.notify(t('시퀀스를 지웠어요. 실행 취소로 되돌릴 수 있어요.','Deleted the sequence. Undo brings it back.'));
    }

    // -- Derived files --------------------------------------------------------
    // Asks the server for the derived files of `project` and waits while missing ones are rendered.
    async function rendered(project,want,title){
      if(job)throw Error(t('다른 중첩 시퀀스를 만드는 중이에요. 끝난 뒤 다시 시도하세요.','Another nested sequence is being rendered. Try again when it has finished.'));
      const own=job={title,percent:0,id:null,cancelled:false};
      draw();
      try{
        const reply=await host.json(ROUTE,{project,want,render:true});
        own.id=reply.id??null;
        while(own.id){
          await wait(400);
          const row=await host.api('/api/render/'+own.id);
          if(row.state==='complete')return {...reply,assets:{...reply.assets,...row.sequenceAssets}};
          if(row.state==='cancelled')throw Error(t('중첩 시퀀스 렌더를 취소했어요.','Cancelled rendering the nested sequence.'));
          if(row.state==='failed')throw Error(row.error);
          own.percent=row.percent??0;draw();
        }
        return reply;
      }finally{job=null;draw();}
    }
    async function cancelJob(){
      if(!job?.id)return;
      job.cancelled=true;
      try{await host.json('/api/render-cancel',{id:job.id});}catch(error){host.alertError(error);}
    }
    // One timeline drawing asks for every nested clip, so the fingerprints are kept for each revision.
    let cached=null,cachedFor='';
    function current(){
      const now=host.generation+':'+host.revision;
      if(cachedFor!==now){cached=prints(host.project);cachedFor=now;}
      return cached;
    }
    // ready: the clip shows the present content. outdated: it shows an older picture or none.
    function status(clip,now=current()){
      const id=sequenceOf(host.project,clip);
      if(!id)return null;
      return known&&known.prints.get(id)===now.get(id)&&known.assets[id]?.id===clip.assetId?'ready':'outdated';
    }
    function adoptFiles(){
      const probe={sequences:host.project.sequences&&copy(host.project.sequences),clips:copy(host.project.clips),tracks:host.project.tracks,fps:host.project.fps,assets:[...host.project.assets],
        ...(host.project.mediaBin?{mediaBin:copy(host.project.mediaBin)}:{})};
      if(!relink(probe,known.assets).changed)return;
      let result;
      host.adopt(()=>{result=relink(host.project,known.assets);});
      if(result.shortened)host.notify(t('안쪽 시퀀스가 짧아져서 중첩 클립 '+result.shortened+'개를 그 길이에 맞췄어요.','The nested sequence became shorter, so '+result.shortened+' nested clip(s) were trimmed to fit.'));
    }
    function schedule(delay=250){clearTimeout(timer);timer=setTimeout(()=>void refresh(),delay);}
    // Brings the nested clips up to date: first with files that already exist, then by rendering.
    // Waits until the open sequence shows one, so that editing inside a sequence renders nothing.
    async function refresh(force=false){
      const p=host.project,edges=graph(p),needed=[...nestedIds(p)].filter(id=>contains(edges,activeId(p),id));
      if(!needed.length)return;
      if(host.saving||host.dragging||host.playing||job){schedule(600);return;}
      const now=prints(p),same=id=>known?.prints.get(id)===now.get(id)&&known.assets[id];
      if(needed.every(same)){adoptFiles();draw();return;}
      const signature=needed.sort().map(id=>now.get(id)).join();
      if(failure?.signature===signature&&!force)return;
      const generation=host.generation;failure=null;
      try{
        const reply=await rendered(p,[],t('중첩 시퀀스 갱신','Refreshing nested sequences'));
        if(generation!==host.generation)return;
        known={prints:now,assets:reply.assets};
        const later=prints(host.project);
        if(needed.every(id=>later.get(id)===now.get(id)))adoptFiles();
        else schedule();
      }catch(error){
        if(generation!==host.generation)return;
        failure={signature,message:error.message};host.alertError(error);
      }
      draw();
    }

    // -- Nesting --------------------------------------------------------------
    const reasons={
      empty:['묶을 클립을 먼저 선택하세요.','Select the clips to nest first.'],
      locked:['잠긴 트랙의 클립은 묶을 수 없어요. 잠금을 풀고 다시 시도하세요.','Clips on a locked track cannot be nested. Unlock the track first.'],
      linear:['16비트 선형 색상 프로젝트에서는 클립을 묶을 수 없어요.','Clips cannot be nested in a 16-bit linear colour project.'],
      link:['전환이나 크로스페이드가 선택하지 않은 클립과 이어져 있어요. 이어진 클립도 함께 선택하세요.','A transition or crossfade reaches an unselected clip. Select the connected clips as well.'],
      matte:['트랙 매트로 연결된 클립을 함께 선택하세요.','Select the clips connected by a track matte together.'],
      blend:['혼합 모드 클립 아래에 선택하지 않은 클립이 있어 묶으면 색이 달라져요. 아래 클립도 함께 선택하세요.','A blend mode reaches unselected clips below it, so nesting would change the colours. Select those clips as well.'],
      order:['선택한 클립 사이의 트랙에 선택하지 않은 클립이 있어 묶으면 겹침 순서가 달라져요. 사이의 클립도 함께 선택하세요.','Unselected clips lie between the selected tracks, so nesting would change the stacking order. Select them as well.'],
      tracks:['중첩 클립을 놓을 빈 트랙이 없고 트랙은 16개까지만 만들 수 있어요.','There is no free track for the nested clip, and a sequence can hold only 16 tracks.']
    };
    async function nest(){
      const p=host.project,plan=nestPlan(p,[...host.selectedIds()]);
      if(plan.error)return refuse(...reasons[plan.error]);
      if(!room()||!settled())return;
      const id=host.uid(),name=nextName(),generation=host.generation,before=JSON.stringify(extract(p)),candidate=copy(p);
      ready(candidate).list.push({id,name,data:plan.data});
      if(!fits(candidate))return;
      const seen=prints(candidate);
      host.stop();
      let reply;
      try{reply=await rendered(candidate,[id],t('선택 클립 묶기','Nesting the selected clips'));}
      catch(error){if(generation===host.generation)host.alertError(error);return;}
      if(generation!==host.generation)return;
      if(JSON.stringify(extract(host.project))!==before||!settled())
        return refuse('묶는 동안 타임라인이 바뀌어 적용하지 않았어요. 다시 실행하세요.','The timeline changed while nesting, so nothing was applied. Run it again.');
      const clip={...host.baseClip(),id:host.uid()},track={id:host.uid(),name:t('중첩','Nested')};
      // The files belong to the content that was sent; a later change is noticed by its fingerprint.
      known={prints:seen,assets:reply.assets};
      commit(()=>{
        ready(host.project);
        applyNest(host.project,plan,{sequence:{id,name},clip,track,asset:{...reply.assets[id],name}});
      },['선택 클립을 시퀀스로 묶기','Nest selected clips']);
      host.select(clip.id);draw();
      host.notify(t('선택한 클립을 “'+name+'”로 묶었어요. 두 번 누르면 안을 편집할 수 있어요.','Nested the selection as “'+name+'”. Double-click it to edit inside.'));
    }
    async function insert(id){
      const p=host.project,parent=activeId(p);
      if(wouldCycle(p,parent,id))return refuse('시퀀스를 자기 자신이나 자신을 포함한 시퀀스 안에 넣을 수 없어요.','A sequence cannot be placed inside itself or inside a sequence it contains.');
      if(p.clips.length>=MAX_CLIPS)return refuse('클립은 최대 180개까지 사용할 수 있어요.','A sequence can hold up to 180 clips.');
      if(!settled())return;
      const generation=host.generation,at=host.frame(host.playhead),seen=prints(p);
      let reply;
      try{reply=await rendered(p,[id],nameOf(id));}
      catch(error){if(generation===host.generation)host.alertError(error);return;}
      if(generation!==host.generation||activeId(host.project)!==parent||!settled())return;
      const now=host.project,asset={...reply.assets[id],name:nameOf(id)},range=rangeOf(now,id,asset);
      const free=x=>x.type==='visual'&&!x.locked&&!x.muted&&x.role!=='caption'&&!now.clips.some(c=>c.trackId===x.id&&c.start<at+range.duration-1e-6&&c.start+c.duration>at+1e-6);
      const track=now.tracks.find(x=>x.id===host.activeTrack&&free(x))??now.tracks.find(free);
      if(!track&&now.tracks.length>=MAX_TRACKS)return refuse(...reasons.tracks);
      const clip={...host.baseClip(),id:host.uid(),kind:'video',assetId:asset.id,sequenceId:id,start:at,sourceIn:range.start,duration:range.duration};
      known={prints:seen,assets:reply.assets};
      commit(()=>{
        const q=host.project;let trackId=track?.id;
        if(!trackId){trackId=host.uid();q.tracks.push({id:trackId,name:t('중첩','Nested'),type:'visual',muted:false});}
        if(!q.assets.some(a=>a.id===asset.id))q.assets.push(asset);
        q.clips.push(host.normaliseClip({...clip,trackId}));
      },['시퀀스 넣기','Insert sequence']);
      host.select(clip.id);draw();
    }
    // In and Out of a sequence limit what its nested clips show.
    function rangeOf(p,id,asset){
      const marks=contentOf(p,id).exportRange??{},fps=p.fps,length=Math.max(1,Math.floor(asset.duration*fps+1e-6));
      const start=Math.min(Math.round((marks.in??0)*fps),length-1),end=marks.out>(marks.in??0)?Math.min(Math.round(marks.out*fps),length):length;
      return {start:start/fps,duration:Math.max(1,end-start)/fps};
    }
    function fitToMarks(clipId){
      const p=host.project,clip=p.clips.find(c=>c.id===clipId),id=clip&&sequenceOf(p,clip),asset=clip&&host.sourceOf(clip);
      if(!id||!asset||host.clipLocked(clip))return;
      if(status(clip)!=='ready')return refuse('중첩 시퀀스를 갱신한 뒤 다시 시도하세요.','Refresh the nested sequence first.');
      if(clip.avPeerId||host.retimed(clip))return refuse('링크하거나 속도를 바꾼 클립에는 쓸 수 없어요.','This does not work on linked or retimed clips.');
      const range=rangeOf(p,id,asset),end=clip.start+range.duration;
      if(p.clips.some(c=>c.id!==clip.id&&c.trackId===clip.trackId&&c.start<end-1e-6&&c.start+c.duration>clip.start+1e-6))
        return refuse('늘어난 길이가 같은 트랙의 다음 클립과 겹쳐요.','The new length would overlap another clip on the track.');
      commit(()=>{const c=host.project.clips.find(x=>x.id===clipId);c.sourceIn=range.start;c.duration=range.duration;host.normaliseClip(c);},['시퀀스 In/Out에 맞추기','Fit to sequence In/Out']);
    }

    // -- Tabs -----------------------------------------------------------------
    ui.style('sequences',`
.timeline-panel{display:flex;flex-direction:column}
.timeline-panel>.timeline-toolbar{flex:0 0 40px}
.timeline-panel>#timeline-scroll{flex:1 1 auto;min-width:0;min-height:0}
.sequence-bar{flex:0 0 auto;display:flex;align-items:center;gap:6px;padding:3px 10px;background:#1b1d24;border-bottom:1px solid #383b45;font-size:12px;min-width:0}
.sequence-tabs{display:flex;gap:3px;min-width:0;overflow:auto hidden;scrollbar-width:thin}
.sequence-tab{display:flex;align-items:center;border:1px solid #3a3d49;border-radius:7px 7px 3px 3px;background:#22242d;white-space:nowrap}
.sequence-tab.is-open{background:#3a3158;border-color:#a48bf0}
.sequence-tab button{border:0;background:transparent;color:var(--text);padding:4px 9px;font:inherit}
.sequence-tab.is-open [role=tab]{font-weight:680;text-decoration:underline;text-underline-offset:3px}
.sequence-tab .sequence-close{padding:4px 7px;color:var(--muted)}
.sequence-tab.is-target{outline:2px dashed var(--accent)}
.sequence-tab input{width:150px;margin:2px 5px;padding:2px 5px;background:#14151c;color:var(--text);border:1px solid #a48bf0;border-radius:5px;font:inherit}
.sequence-bar>button,.sequence-path button{border:1px solid #464454;border-radius:6px;background:#2a2c36;color:var(--text);padding:3px 9px;font:inherit;white-space:nowrap}
.sequence-bar button:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.sequence-path{display:flex;align-items:center;gap:5px;color:var(--muted);white-space:nowrap}
.sequence-status{margin-inline-start:auto;color:#cfc6ff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.sequence-status[data-state=error]{color:#ffbcae}
.sequence-badge{position:absolute;right:5px;bottom:2px;max-width:calc(100% - 10px);overflow:hidden;padding:0 5px;border-radius:5px;background:#120f1ecc;color:#e9e2ff;font-size:10px;line-height:15px;white-space:nowrap;pointer-events:none}
.tl-clip.is-nested{border-style:double;border-width:3px}
.tl-clip.is-outdated{background-image:repeating-linear-gradient(-45deg,#ffb74d55 0 6px,transparent 6px 12px)}
.sequence-note{display:grid;gap:7px;margin:8px 0;padding:9px 10px;border:1px solid #5b4f86;border-radius:8px;font-size:12px}
.sequence-note p{margin:0;line-height:1.45}
.sequence-note div{display:flex;flex-wrap:wrap;gap:6px}
.sequence-note button{border:1px solid #464454;border-radius:7px;background:#2a2c36;color:var(--text);padding:5px 9px;font:inherit}
.sequence-note button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.sequence-row-name{width:auto!important;flex:1;min-width:120px}`);
    const bar=ui.node('div','sequence-bar'),tabs=ui.node('div','sequence-tabs'),add=ui.button('+',create),all=ui.button('',()=>dialog.open());
    const path=ui.node('nav','sequence-path'),state=ui.node('span','sequence-status'),cancel=ui.button('',()=>void cancelJob());
    state.setAttribute('role','status');tabs.setAttribute('role','tablist');
    bar.append(tabs,add,all,path,state,cancel);
    $('timeline-scroll')?.before(bar);
    // The first click of a double click may already have redrawn the tabs.
    tabs.addEventListener('dblclick',ev=>{const id=!ev.target.closest?.('.sequence-close')&&ev.target.closest?.('.sequence-tab')?.dataset.sequenceId;if(id){rename=id;draw(true);}});
    let dragged=null,drawn='';
    function tab(row,index,rows,p,unsaved){
      const open_=row.id===activeId(p),holder=ui.node('div','sequence-tab'+(open_?' is-open':''));holder.dataset.sequenceId=row.id;
      if(rename===row.id){
        const input=ui.input('text',label(row),{maxLength:80});input.setAttribute('aria-label',t('시퀀스 이름','Sequence name'));
        const finish=(keep,back)=>{if(rename!==row.id)return;rename=null;if(keep)setName(row.id,input.value);draw(true);if(back)focusTab(row.id);};
        input.addEventListener('keydown',ev=>{ev.stopPropagation();if(ev.isComposing)return;if(ev.key==='Enter')finish(true,true);else if(ev.key==='Escape')finish(false,true);});
        input.addEventListener('blur',()=>finish(true));
        holder.append(input);queueMicrotask(()=>{input.focus();input.select();});
        return holder;
      }
      const b=ui.button((unsaved?'● ':'')+label(row),()=>open(row.id)),x=ui.button('×',()=>close(row.id));
      b.setAttribute('role','tab');b.setAttribute('aria-selected',String(open_));b.tabIndex=open_?0:-1;b.dataset.sequenceId=row.id;
      b.title=t('두 번 누르거나 F2로 이름을 바꾸고, 끌거나 Alt+←/→로 순서를 바꿔요.','Double-click or press F2 to rename. Drag or press Alt+←/→ to reorder.')+(unsaved?t(' 저장하지 않은 변경이 있어요.',' It has unsaved changes.'):'');
      if(unsaved)b.setAttribute('aria-label',label(row)+t(' · 저장하지 않은 변경 있음',' · unsaved changes'));
      b.addEventListener('keydown',ev=>{
        const direction={ArrowLeft:-1,ArrowRight:1}[ev.key];
        if(ev.key==='F2')rename=row.id;
        else if(direction&&ev.altKey)move(row.id,0,rows[index+direction]?.id??'');
        else if(direction){const next=rows[(index+direction+rows.length)%rows.length];open(next.id);focusTab(next.id);}
        else if(ev.key==='Delete')close(row.id);
        else return;
        ev.preventDefault();ev.stopPropagation();draw(true);if(ev.key!=='F2'&&direction&&ev.altKey)focusTab(row.id);
      });
      holder.draggable=true;
      holder.addEventListener('dragstart',ev=>{dragged=row.id;ev.dataTransfer.effectAllowed='move';ev.dataTransfer.setData('application/x-cut-sequence',row.id);});
      holder.addEventListener('dragend',()=>{dragged=null;draw(true);});
      holder.addEventListener('dragover',ev=>{if(dragged&&dragged!==row.id){ev.preventDefault();holder.classList.add('is-target');}});
      holder.addEventListener('dragleave',()=>holder.classList.remove('is-target'));
      holder.addEventListener('drop',ev=>{if(!dragged)return;ev.preventDefault();const id=dragged;dragged=null;move(id,0,row.id);});
      holder.append(b);
      if(rows.length>1){x.className='sequence-close';x.title=t('탭 닫기','Close tab');x.setAttribute('aria-label',label(row)+' '+x.title);holder.append(x);}
      return holder;
    }
    const focusTab=id=>[...tabs.querySelectorAll('[role=tab]')].find(b=>b.dataset.sequenceId===id)?.focus();
    function message(){
      if(job?.id)return {text:job.title+' · '+job.percent+'%'};
      if(failure)return {text:failure.message,error:true};
      return {text:''};
    }
    function draw(force=false){
      const p=host.project,every=list(p),rows=every.filter(r=>!r.closed),now=host.dirty&&rows.length>1&&savedPrints?current():null,note=message();
      if(state.textContent!==note.text)state.textContent=state.title=note.text;
      state.dataset.state=note.error?'error':'normal';
      cancel.textContent=t('취소','Cancel');cancel.hidden=!job?.id;cancel.disabled=!!job?.cancelled;
      const unsaved=new Set(now?rows.filter(r=>savedPrints.get(r.id)!==now.get(r.id)).map(r=>r.id):[]);
      const key=JSON.stringify([host.locale(),activeId(p),every.map(r=>[r.id,label(r),!!r.closed,unsaved.has(r.id)]),trail,rename]);
      if(key===drawn&&!force)return;
      drawn=key;
      tabs.setAttribute('aria-label',t('시퀀스 탭','Sequence tabs'));
      if(!dragged)tabs.replaceChildren(...rows.map((row,i)=>tab(row,i,rows,p,unsaved.has(row.id))));
      add.title=t('새 시퀀스','New sequence');add.setAttribute('aria-label',add.title);
      all.textContent=t('시퀀스 목록','Sequences');all.setAttribute('aria-haspopup','dialog');
      path.setAttribute('aria-label',t('상위 시퀀스','Parent sequences'));path.hidden=!trail.length;
      path.replaceChildren(...trail.flatMap((s,i)=>[ui.button('↑ '+nameOf(s.id),()=>openParent(i)),ui.node('span',null,'›')]),ui.node('span',null,nameOf(activeId(p))));
      if(dialog.isOpen)dialog.refresh();
    }

    // -- Sequence list --------------------------------------------------------
    const dialog=ui.dialog({id:'sequence-list',ko:'시퀀스 목록',en:'Sequences',wide:true,build(body,box){
      const p=host.project,rows=list(p),ul=ui.node('ul');
      const act=(text,run,options)=>ui.button(text,()=>{run();if(box.isOpen)box.refresh();},options);
      body.append(ui.node('p',null,t('한 프로젝트에 시퀀스를 24개까지 둘 수 있어요. 닫은 탭도 여기에서 다시 열 수 있어요.','A project holds up to 24 sequences. Closed tabs can be reopened here.')));
      rows.forEach((row,i)=>{
        const li=ui.node('li'),name=ui.input('text',label(row),{maxLength:80,className:'sequence-row-name'}),here=row.id===activeId(p),data=contentOf(p,row.id);
        name.setAttribute('aria-label',t('시퀀스 이름','Sequence name')+' '+label(row));
        name.addEventListener('change',()=>{setName(row.id,name.value);box.refresh();});
        const end=Math.max(0,...data.clips.map(c=>c.start+c.duration));
        li.append(name,ui.node('span',null,data.width+'×'+data.height+' · '+data.fps+'fps · '+host.shortTime(end)+' · '+(here?t('편집 중','open'):row.closed?t('닫힘','closed'):t('탭 열림','tab'))));
        li.append(act(t('열기','Open'),()=>{box.close();open(row.id);},{disabled:here}),
          act(t('현재 위치에 넣기','Insert at playhead'),()=>{box.close();void insert(row.id);},{disabled:here||wouldCycle(p,activeId(p),row.id)||!data.clips.length}),
          act(t('복제','Duplicate'),()=>{box.close();duplicate(row.id);}),
          act(t('내보내기','Export'),()=>{box.close();if(here||open(row.id))void host.exportProject();},{disabled:!data.clips.length}),
          act('↑',()=>move(row.id,-1),{disabled:!i}),act('↓',()=>move(row.id,1),{disabled:i===rows.length-1}),
          act(t('삭제','Delete'),()=>{const at=activeId(host.project)===row.id;if(at)box.close();remove(row.id);},{danger:true,disabled:rows.length<2}));
        li.querySelectorAll('button').forEach(b=>{if('↑↓'.includes(b.textContent))b.setAttribute('aria-label',label(row)+' '+(b.textContent==='↑'?t('위로','up'):t('아래로','down')));});
        ul.append(li);
      });
      body.append(ul,ui.actions(ui.button(t('새 시퀀스','New sequence'),()=>{box.close();create();},{primary:true})));
    }});

    // -- Clips and inspector ----------------------------------------------------
    F.on('clipNode',({node,clip,pointer})=>{
      const id=sequenceOf(host.project,clip);
      if(!id)return;
      const old=status(clip)!=='ready',text=old?t('갱신 필요','Outdated'):t('시퀀스','Sequence');
      node.classList.add('is-nested');node.classList.toggle('is-outdated',old);
      const name=node.querySelector('.tl-clip-label');if(name)name.textContent=nameOf(id);
      node.setAttribute('aria-label',nameOf(id)+' '+host.timecode(clip.start)+' · '+t('중첩 시퀀스','nested sequence')+(old?' · '+text:''));
      node.append(ui.node('span','sequence-badge','⧉ '+text));
      if(pointer)node.addEventListener('dblclick',ev=>{ev.stopPropagation();openNested(host.project.clips.find(c=>c.id===clip.id));});
    });
    F.on('inspector',({root,clip})=>{
      $('sequence-note')?.remove();        // the inspector root is kept between drawings
      const id=clip&&sequenceOf(host.project,clip);
      if(!root||!id)return;
      const box=ui.node('section','sequence-note'),row=ui.node('div'),old=status(clip)!=='ready',opaque=host.sourceOf(clip)?.previewOpaque;
      box.id='sequence-note';box.setAttribute('aria-label',t('중첩 시퀀스','Nested sequence'));
      box.append(ui.node('strong',null,'⧉ '+nameOf(id)),ui.node('p',null,old?
        t('안쪽 시퀀스가 바뀌어 지금 보이는 그림은 예전 것이에요. 갱신하면 최신으로 바뀌고, 내보내기는 항상 최신 내용으로 만들어요.','The sequence inside has changed and this picture is outdated. Refresh it to see the present content; an export always uses the present content.'):
        t('안쪽 시퀀스의 최신 내용이에요.','This shows the present content of the sequence.')));
      if(opaque)box.append(ui.node('p',null,t('이 컴퓨터의 FFmpeg에 VP9 인코더가 없어 미리보기에는 투명한 부분이 검게 보여요. 내보내기에는 투명도가 유지돼요.','FFmpeg on this computer has no VP9 encoder, so transparent parts look black in the preview. The export keeps them transparent.')));
      row.append(ui.button(t('시퀀스 열기','Open sequence'),()=>openNested(host.project.clips.find(c=>c.id===clip.id))),
        ui.button(t('지금 갱신','Refresh now'),()=>void refresh(true),{disabled:!old||!!job}),
        ui.button(t('시퀀스 In/Out에 맞추기','Fit to sequence In/Out'),()=>fitToMarks(clip.id)));
      box.append(row);root.prepend(box);
    });
    // The bin offers a nested sequence only where it cannot contain itself.
    F.addFilter('assets',rows=>{
      const p=host.project;
      return p.sequences?rows.filter(a=>!a.sequenceId||!rowOf(p,a.sequenceId)||!wouldCycle(p,activeId(p),a.sequenceId)):rows;
    });

    // -- Following the project ------------------------------------------------
    function reset(){views.clear();trail=[];known=null;failure=null;rename=null;shown=activeId(host.project);savedPrints=prints(host.project);}
    F.on('loading',reset);
    F.on('loaded',()=>{reset();draw(true);schedule();});
    F.on('saved',()=>{savedPrints=prints(host.project);draw();});
    F.on('time',({time})=>{if(shown===activeId(host.project))playhead=time;});
    F.on('render',()=>{
      const p=host.project,id=activeId(p);
      if(id!==shown){
        // Undo or redo reopened the sequence in which the edit was made.
        if(shown&&rowOf(p,shown))views.set(shown,{...views.get(shown),playhead});
        shown=id;trail=[];
        const view=views.get(id);
        if(view)queueMicrotask(()=>{if(activeId(host.project)===id)applyView({...view,clip:undefined,ids:undefined});});
      }
      trail=trail.filter(s=>rowOf(p,s.id));
      if(p.sequences){
        if(looped(p)){
          // Pasting a nested clip into the sequence it shows is the one edit that can still make a cycle.
          // The same edit may be drawn twice, so look again before undoing.
          queueMicrotask(()=>{if(!looped(host.project))return;host.undo();refuse('시퀀스가 자기 자신을 포함하게 되는 편집이라 되돌렸어요.','Undid the edit because the sequence would have contained itself.');});
        }else if(nestedIds(p).size)schedule();
      }
      draw();
    });
    ui.onLanguage(()=>draw(true));
    shown=activeId(host.project);draw(true);

    const selectedNested=()=>{const p=host.project,c=p.clips.find(x=>x.id===host.selected);return c&&sequenceOf(p,c)?c:null;};
    const group='timeline';
    F.command({id:'sequences.list',ko:'시퀀스 목록',en:'Sequence list',group,run:()=>dialog.open(),keywords:'sequence tab 시퀀스 탭'});
    F.command({id:'sequences.new',ko:'새 시퀀스',en:'New sequence',group,run:create,keywords:'sequence'});
    F.command({id:'sequences.duplicate',ko:'현재 시퀀스 복제',en:'Duplicate this sequence',group,run:()=>duplicate(activeId(host.project)),keywords:'sequence copy'});
    F.command({id:'sequences.nest',ko:'선택 클립을 시퀀스로 묶기',en:'Nest selected clips',group,keys:'Alt+Shift+N',run:nest,enabled:()=>!!host.selectedIds().length&&!job,keywords:'nest compound 중첩'});
    F.command({id:'sequences.open-nested',ko:'중첩 시퀀스 열기',en:'Open nested sequence',group,keys:'Alt+Shift+O',run:()=>openNested(selectedNested()),enabled:()=>!!selectedNested(),keywords:'nest'});
    F.command({id:'sequences.parent',ko:'상위 시퀀스로 돌아가기',en:'Return to parent sequence',group,keys:'Alt+Shift+P',run:()=>openParent(),enabled:()=>!!trail.length,keywords:'nest breadcrumb'});
    F.command({id:'sequences.next',ko:'다음 시퀀스 탭',en:'Next sequence tab',group,keys:'Alt+PageDown',run:()=>step(1),enabled:()=>list(host.project).filter(r=>!r.closed).length>1});
    F.command({id:'sequences.previous',ko:'이전 시퀀스 탭',en:'Previous sequence tab',group,keys:'Alt+PageUp',run:()=>step(-1),enabled:()=>list(host.project).filter(r=>!r.closed).length>1});
  });
  window.CutStudioSequences=api;
})();
