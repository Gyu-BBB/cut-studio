// Edit tools of the timeline: select, ripple trim, roll, slip, slide, razor, and the tools
// that other features add through the filter `editTools`. One tool is active at a time.
(() => {
  'use strict';
  const TOOLS=Object.freeze([
    {id:'select',ko:'선택',en:'Select',keys:['V'],cursor:'',hint:['클립을 골라 옮기거나 가장자리를 끌어 길이를 바꿔요.','Select and move clips, or drag an edge to trim.']},
    {id:'ripple',ko:'리플',en:'Ripple',keys:['B'],cursor:'col-resize',hint:['클립의 앞이나 뒤 가장자리를 끌면 뒤 클립이 함께 이동해요.','Drag the start or end of a clip. Later clips move along.']},
    {id:'roll',ko:'롤',en:'Roll',keys:['N'],cursor:'ew-resize',hint:['맞닿은 두 클립 사이의 컷을 끌어요. 전체 길이는 그대로예요.','Drag the cut between two touching clips. Their total length stays.']},
    {id:'slip',ko:'슬립',en:'Slip',keys:['Y'],cursor:'grab',hint:['클립을 끌면 위치는 그대로 두고 보이는 소스 구간만 바꿔요.','Drag a clip to change which part of the source it shows.']},
    {id:'slide',ko:'슬라이드',en:'Slide',keys:['U'],cursor:'move',hint:['클립을 끌면 앞뒤 이웃의 길이가 맞춰져요.','Drag a clip and its neighbours trim to fit.']},
    {id:'razor',ko:'자르기',en:'Razor',keys:['C'],cursor:'crosshair',hint:['클립에서 자를 곳을 눌러요.','Press a clip where it should be split.']}
  ]);
  const BUILT_IN=new Set(TOOLS.map(tool=>tool.id));
  const pair=value=>Array.isArray(value)&&value.length===2&&value.every(text=>typeof text==='string');
  // Rows of other features are checked, so that one bad row cannot break the switch.
  function cleanTools(rows){
    const seen=new Set();
    return (Array.isArray(rows)?rows:TOOLS).filter(row=>{
      const ok=row&&/^[a-z][a-z0-9-]{1,30}$/.test(row.id)&&!seen.has(row.id)&&typeof row.ko==='string'&&typeof row.en==='string'&&
        (BUILT_IN.has(row.id)||typeof row.pointerDown==='function');
      if(ok)seen.add(row.id);
      return ok;
    }).map(row=>({...row,keys:[row.keys??[]].flat().slice(0,1),hint:pair(row.hint)?row.hint:['',''],cursor:typeof row.cursor==='string'?row.cursor:''}));
  }
  // The edge under a press inside a clip of `width` pixels. Narrow clips keep a middle part.
  function edgeAt(x,width){
    const zone=Math.min(width/3,24);
    return x<zone?'start':x>width-zone?'end':null;
  }
  // What a built-in tool does with a press on a clip, or null when it does nothing there.
  function pressAction(tool,x,width){
    const edge=edgeAt(x,width);
    if(tool==='ripple')return edge&&'ripple-'+edge;
    if(tool==='roll')return edge&&(edge==='start'?'roll-in':'roll-out');
    return tool==='slip'||tool==='slide'?tool:tool==='razor'?'cut':null;
  }
  // The largest step up to `max` that is allowed, when every smaller step is allowed too.
  function reach(allowed,max){
    let low=0,high=1;
    while(high<=max&&allowed(high)){low=high;high*=2;}
    high=Math.min(high,max+1);
    while(high-low>1){const middle=Math.floor((low+high)/2);if(allowed(middle))low=middle;else high=middle;}
    return low;
  }
  const pure=Object.freeze({TOOLS,cleanTools,edgeAt,pressAction,reach});
  if(typeof module==='object'&&module.exports){module.exports=pure;return;}

  const F=window.CutStudioFeatures,{node,pick}=F.ui,ux=window.CutStudioDragUx;
  F.ui.style('timeline-tools',`
#timeline-tools button[aria-pressed=true]{background:#5b4a94;border-color:#d7c8ff;color:#fff;font-weight:700;text-decoration:underline;text-underline-offset:3px}
#timeline-tool-status{flex:none;max-width:210px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:11px;color:#cfc6ff}
#timeline-tool-status[data-active=true]{color:#ffd47f}
#timeline-scroll[data-edit-tool]{box-shadow:inset 0 2px 0 #ffd47f}
#timeline-scroll[data-edit-tool] .tl-track :is(.tl-line,.tl-clip,.tl-edge){cursor:var(--tool-cursor,default)}
#timeline-scroll[data-edit-tool][data-tool-idle] .tl-track :is(.tl-line,.tl-clip,.tl-edge){cursor:not-allowed}
`);

  F.register('timeline-tools',host=>{
    const scroll=document.getElementById('timeline-scroll'),mac=/Mac|iPhone|iPad/.test(navigator.platform||'');
    const tools=cleanTools(F.filter('editTools',[...TOOLS])),keys=new Map();
    let tool=tools[0],frame=0;
    const group=node('div','tool-group'),status=node('output');group.id='timeline-tools';group.setAttribute('role','group');status.id='timeline-tool-status';
    for(const row of tools){
      const button=node('button');button.type='button';button.dataset.tool=row.id;button.addEventListener('click',()=>setTool(row.id));group.append(button);
    }
    group.append(status);
    document.querySelector('.timeline-toolbar .timeline-title')?.after(group);

    // Another feature may already use a key. The command then stays in the menu without it.
    function command(spec){
      try{F.command(spec);return spec.keys;}catch{F.command({...spec,keys:undefined});return undefined;}
    }
    function label(){
      group.setAttribute('aria-label',pick(['편집 도구 선택','Edit tool']));
      for(const button of group.querySelectorAll('button')){
        const row=tools.find(t=>t.id===button.dataset.tool),key=keys.get(row.id);
        button.textContent=pick([row.ko,row.en]);button.setAttribute('aria-pressed',String(row===tool));
        button.title=pick([row.ko,row.en])+(key?' ('+key+')':'')+' · '+pick(row.hint);
        if(key)button.setAttribute('aria-keyshortcuts',key);
      }
      const active=tool.id!=='select';
      status.dataset.active=String(active);status.title=pick(tool.hint);
      status.textContent=pick(['도구: ','Tool: '])+pick([tool.ko,tool.en])+(active?pick([' · Esc로 끝내기',' · Esc to leave']):'');
    }
    function setTool(id){
      const next=tools.find(row=>row.id===id),dragging=ux.active;
      if(!next||next===tool)return;
      ux.clear();tool=next;
      if(tool.id==='select'){delete scroll.dataset.editTool;delete scroll.dataset.toolIdle;}
      else{scroll.dataset.editTool=tool.id;scroll.style.setProperty('--tool-cursor',tool.cursor||'default');}
      label();
      // A drag of the previous tool ends without a change, and that is what the message says.
      if(dragging)dragging.cancel('escape');
      else host.notify(pick([tool.ko,tool.en])+pick([' 도구: ',' tool: '])+pick(tool.hint));
      F.emit('editTool',{id:tool.id});
    }

    // The clip under a press. A very short clip has no pointer area of its own, so its time decides.
    function hitAt(event){
      const lane=event.target.closest?.('#timeline .tl-track>.tl-line');
      if(!lane||event.target.closest('button,input,select,textarea,a[href]'))return null;
      const trackId=lane.closest('.tl-track').dataset.trackId,time=host.cutAt(event,lane);
      const id=event.target.closest('.tl-clip')?.dataset.clipId;
      const clip=host.project.clips.find(c=>c.id===id)??host.project.clips.filter(c=>c.trackId===trackId&&c.start<=time&&time<c.start+c.duration).at(-1)??null;
      const x=clip?event.clientX-lane.getBoundingClientRect().left-clip.start*host.zoom:0;
      return {trackId,time,clip,action:clip&&pressAction(tool.id,x,clip.duration*host.zoom)};
    }
    const overview=()=>window.CutStudioTimelineViewZoom.overview(host.zoom,host.project.fps);
    const cutPlan=(event,hit)=>host.snapPlan(hit.time,{exclude:[hit.clip.id],bypass:event.shiftKey});

    function press(event){
      if(tool.id==='select'||event.button!==0||mac&&event.ctrlKey)return;
      let hit=hitAt(event);if(!hit)return;
      event.preventDefault();event.stopImmediatePropagation();
      if(ux.active)return;
      if(overview()){host.notify('확대 후 타임라인에서 직접 편집하세요.',true);return;}
      // The focus commits a value that is still being typed. Look the clip up again after that.
      if(hit.clip){host.clipNode(hit.clip.id)?.focus({preventScroll:true});hit={...hit,clip:host.project.clips.find(c=>c.id===hit.clip.id)??null};}
      if(tool.pointerDown){tool.pointerDown({event,time:hit.time,trackId:hit.trackId,clip:hit.clip});return;}
      host.stop();
      if(hit.clip)host.select(hit.clip.id);
      if(!hit.clip||!hit.action){host.notify(pick(tool.hint));return;}
      if(hit.action==='cut'){ux.clear();host.splitClip(hit.clip.id,cutPlan(event,hit).frame);return;}
      if(!window.CutStudioTimelineViewZoom.interaction(host.zoom,host.project.fps,hit.clip.duration).pointer){
        host.notify(pick(['클립이 너무 짧게 보여요. 확대한 뒤 끌어 주세요.','The clip is too narrow here. Zoom in, then drag.']),true);return;
      }
      if(hit.action.startsWith('ripple-'))host.dragClip(event,hit.clip.id,{mode:hit.action.slice(7),ripple:true});
      else precise(event,hit.clip,hit.action);
    }

    const EDITS={
      'roll-in':{mode:'roll',label:['롤 편집','Roll edit'],done:['컷을 옮겼어요.','Moved the cut.']},
      'roll-out':{mode:'roll',label:['롤 편집','Roll edit'],done:['컷을 옮겼어요.','Moved the cut.']},
      slip:{mode:'slip',label:['슬립 편집','Slip edit'],done:['클립의 소스 구간을 바꿨어요.','Changed the source range of the clip.']},
      slide:{mode:'slide',label:['슬라이드 편집','Slide edit'],done:['클립을 옮기고 앞뒤 이웃의 길이를 맞췄어요.','Moved the clip and trimmed its neighbours.']}
    };
    // Roll, slip and slide use the planner of the precision dialog, so both give the same frames.
    function precise(event,clip,action){
      const {plan,reason}=window.CutStudioPrecisionEdit,{mode,label:name,done}=EDITS[action],fps=host.project.fps,maxFrame=host.UPPER_TIME*fps;
      const at=delta=>plan({clips:host.project.clips,tracks:host.project.tracks,assets:host.project.assets,clipId:clip.id,mode:action,delta,fps,maxFrame});
      const ahead=at(1),back=at(-1),possible=ahead.changes??back.changes;
      if(!possible){host.notify(reason(ahead.error),true);return;}
      const ids=possible.map(change=>change.id),find=id=>host.project.clips.find(c=>c.id===id);
      if(ids.some(id=>host.clipLocked(find(id))))return;
      const most=reach(delta=>!at(delta).error,maxFrame),least=-reach(delta=>!at(-delta).error,maxFrame),span=host.clipSpan(clip);
      const edge=action==='roll-out'?span.start+span.length:span.start;
      let delta=0;
      ux.session({event,ids,grow:host.growTimeline,cursor:mode==='slip'?'grabbing':tool.cursor,passed:dx=>Math.abs(dx)>=Math.min(3,host.zoom/fps/2),
        update(point){
          // Pulling a clip to the right in a slip shows an earlier part of the source.
          const hit=mode==='slip'?null:host.snapPlan(edge/fps+point.dx/host.zoom,{exclude:ids,bypass:point.shift,length:mode==='slide'?span.length:0});
          const wanted=hit?hit.frame-edge:-Math.round(point.dx/host.zoom*fps);
          delta=Math.min(most,Math.max(least,wanted));
          const changes=delta?at(delta).changes:possible.map(change=>({...change,after:change.before}));
          for(const {id,before,after} of changes){
            const box=host.clipNode(id);if(!box)continue;
            box.classList.add('is-trimming');box.style.left=after.start/fps*host.zoom+'px';box.style.width=after.length/fps*host.zoom+'px';
            box.style.setProperty('--trim-shift',(before.source-after.source)/fps*host.zoom+'px');
          }
          const rows=changes.map(change=>({...change,trackId:clip.trackId,ghost:mode==='slide'&&change.id===clip.id}));
          host.showEdit(point,{mode,rows,delta,hit:wanted===delta?hit:null,at:mode==='roll'?edge+delta:null,
            notes:wanted===delta?[]:[reason(at(delta+Math.sign(wanted)).error)]});
        },
        finish(ok,{moved,reason:why}){
          const result=ok&&delta?at(delta):{};
          if(!result.changes){
            if(moved){host.renderTimeline();if(!ok)host.notify(pick(ux.CANCELLED[why]??ux.CANCELLED.escape));}
            return;
          }
          host.mutate(()=>{for(const change of result.changes)Object.assign(find(change.id),change.patch);host.releaseAll();},name);
          host.notify(pick(done)+' Δ '+(delta>0?'+':'')+delta);
        }});
    }

    // Before a press: the cut line of the razor, and a cursor that says when a press does nothing.
    function hover(event){
      frame=0;
      if(tool.id==='select'||ux.active||!BUILT_IN.has(tool.id))return;
      const hit=scroll.matches(':hover')?hitAt(event):null;
      scroll.toggleAttribute('data-tool-idle',!!hit&&(!hit.action||overview()));
      if(tool.id!=='razor')return;
      if(!hit?.clip||overview()){ux.guide(null);return;}
      const cut=cutPlan(event,hit),target=ux.snapLabel(cut.match);
      ux.guide(host.HEADER+cut.frame/host.project.fps*host.zoom,host.timecode(cut.frame/host.project.fps)+(target?' · '+target:''),'cut');
    }
    const quiet=event=>{if(tool.id!=='select'&&hitAt(event)){event.preventDefault();event.stopImmediatePropagation();}};
    window.addEventListener('pointerdown',press,true);
    // The press did the work. The click that follows must not move the playhead or the selection.
    for(const name of ['click','dblclick'])window.addEventListener(name,quiet,true);
    scroll.addEventListener('pointermove',event=>{if(!frame&&tool.id!=='select')frame=requestAnimationFrame(()=>hover(event));},{passive:true});
    scroll.addEventListener('pointerleave',()=>{if(tool.id==='razor'&&!ux.active)ux.guide(null);});
    window.addEventListener('keydown',event=>{
      if(event.key!=='Escape'||tool.id==='select'||event.isComposing||document.querySelector('dialog[open]')||event.target.closest?.('[role=menu],[role=listbox],input:not([type=checkbox]):not([type=range]),textarea,select,[contenteditable=true]'))return;
      event.preventDefault();event.stopImmediatePropagation();setTool('select');
    },true);

    for(const row of tools){
      const bound=command({id:'tool.'+row.id,ko:'도구: '+row.ko,en:'Tool: '+row.en,group:'timeline',keywords:'edit tool mode 편집 도구 모드',keys:row.keys.length?row.keys:undefined,run:()=>setTool(row.id)});
      if(bound)keys.set(row.id,bound[0]);
    }
    command({id:'timeline.snap-toggle',ko:'경계 스냅 켜기·끄기',en:'Toggle snapping',group:'timeline',keys:['S'],keywords:'magnet 자석',run:()=>document.getElementById('timeline-snap')?.click()});
    const step=factor=>()=>host.zoomAround(host.zoom*factor);
    command({id:'timeline.zoom-in',ko:'타임라인 확대',en:'Zoom in on the timeline',group:'timeline',keys:['='],repeat:true,run:step(1.25)});
    command({id:'timeline.zoom-out',ko:'타임라인 축소',en:'Zoom out of the timeline',group:'timeline',keys:['-'],repeat:true,run:step(1/1.25)});
    command({id:'timeline.fit-all',ko:'타임라인 전체 맞춤',en:'Fit the whole timeline',group:'timeline',keys:['Shift+Z'],run:()=>host.fitTimeline(false)});
    command({id:'timeline.fit-selection',ko:'선택한 클립에 맞춤',en:'Fit the selection',group:'timeline',keys:['Alt+Z'],enabled:()=>host.selectedIds().length>0,run:()=>host.fitTimeline(true)});
    // `current` gives the name of the active tool as [Korean, English] for the status bar.
    window.CutStudioTimelineTools=Object.freeze({...pure,setTool,get active(){return tool.id;},current:()=>[tool.ko,tool.en],tools:()=>tools.map(row=>row.id)});
    label();F.ui.onLanguage(label);
  },900);
})();
