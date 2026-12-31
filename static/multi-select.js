// One selection for the whole editor: the primary clip (owned by editor.js) plus further clips and
// transitions. It is changed by click, box or keyboard; other modules read it through
// host.selectedIds() or window.CutStudioSelection.
(() => {
  'use strict';
  const batch=typeof module==='object'&&module.exports?require('./clip-batch-move.js'):window.CutStudioClipBatchMove;
  const unique=ids=>[...new Set(ids)];

  // Clips between two clips: the run between them on one track, or the block they span across tracks.
  function rangeIds(project,fromId,toId){
    const rows=batch.layout(project)??[],from=rows.find(r=>r.id===fromId),to=rows.find(r=>r.id===toId);
    if(!to)return [];
    if(!from)return [toId];
    const start=Math.min(from.start,to.start);
    if(from.lane===to.lane){
      const last=Math.max(from.start,to.start);
      return rows.filter(r=>r.lane===to.lane&&r.start>=start&&r.start<=last).map(r=>r.id);
    }
    const order=project.tracks.map(t=>t.id),[low,high]=[order.indexOf(from.lane),order.indexOf(to.lane)].sort((a,b)=>a-b);
    const end=Math.max(from.end,to.end),middle=r=>(r.start+r.end)/2;
    return rows.filter(r=>{
      const lane=order.indexOf(r.lane);
      return r===from||r===to||lane>=low&&lane<=high&&middle(r)>=start&&middle(r)<end;
    }).map(r=>r.id);
  }
  // What a box over some tracks and a stretch of time (in seconds) touches. A transition is named
  // by the later one of its two clips.
  function boxHits(project,{lanes,from,to}){
    const rows=(batch.layout(project)??[]).filter(r=>lanes.includes(r.lane)),by=new Map(rows.map(r=>[r.id,r]));
    const touches=(start,end)=>start<to*project.fps&&end>from*project.fps;
    return {
      clips:rows.filter(r=>touches(r.start,r.end)).map(r=>r.id),
      transitions:batch.joined(rows).filter(p=>touches(by.get(p.to).start,by.get(p.from).end)).map(p=>p.to)
    };
  }
  function describe(clips,transitions){
    const ko=[clips&&'클립 '+clips+'개',transitions&&'전환 '+transitions+'개'].filter(Boolean).join(' · ');
    const en=[clips&&clips+(clips===1?' clip':' clips'),transitions&&transitions+(transitions===1?' transition':' transitions')].filter(Boolean).join(' · ');
    return ko?[ko+' 선택됨',en+' selected']:['선택 없음','No selection'];
  }

  // The rules of the selection, without any drawing. `project` and `primary` are read each time,
  // `choose` changes the primary clip and `members` returns a clip together with its group.
  // Every changing function returns the clips it refused because their track is locked.
  function createSelection({project,primary,choose,members}){
    let picked=new Set(),joins=new Set(),anchor=null,opened=null;
    const clips=()=>project().clips;
    const whole=id=>id===opened?[id]:members(id);
    const shut=()=>{
      const tracks=new Set(project().tracks.filter(t=>t.locked).map(t=>t.id));
      return new Set(clips().filter(c=>tracks.has(c.trackId)).map(c=>c.id));
    };
    // Groups go in or stay out as a whole: one locked member keeps its group out.
    function accept(list){
      const locked=shut(),open=[],refused=[];
      for(const id of unique(list)){const group=whole(id);(group.some(one=>locked.has(one))?refused:open).push(...group);}
      return {open:unique(open),refused:unique(refused)};
    }
    function ids(id=primary()){
      if(!id)return [];
      const all=new Set((picked.has(id)?[...picked]:[id]).flatMap(whole));
      return clips().filter(c=>all.has(c.id)).map(c=>c.id);
    }
    const transitions=()=>clips().filter(c=>joins.has(c.id)&&(c.transition||c.audioCrossfade)).map(c=>c.id);
    // The primary clip stays the same for as long as it is part of the selection.
    function put(next,links=[],lead=primary()){
      picked=new Set(next);joins=new Set(links);
      const first=picked.has(lead)?lead:next[0]??null;
      if(picked.size!==1||first!==opened)opened=null;
      choose(first);
    }
    const known=id=>clips().some(c=>c.id===id);
    return Object.freeze({
      ids,transitions,opened:()=>opened,
      set(list,{transitions:links=[],lead}={}){
        const {open,refused}=accept(list.filter(known));
        anchor=null;put(open,links.filter(id=>!shut().has(id)),lead);return refused;
      },
      toggle(id){
        const now=ids(),group=whole(id);
        if(now.includes(id)){anchor=id;put(now.filter(x=>!group.includes(x)),transitions());return [];}
        const {open,refused}=accept([id]);
        if(refused.length)return refused;
        anchor=id;put([...accept(now).open,...open],transitions());return [];
      },
      toggleTransition(id,add=true){
        if(shut().has(id))return [id];
        const now=add?transitions():[];
        put(add?accept(ids()).open:[],now.includes(id)?now.filter(x=>x!==id):[...now,id]);return [];
      },
      range(id,add=false){
        const from=known(anchor)?anchor:primary()??id,{open,refused}=accept(rangeIds(project(),from,id));
        if(refused.includes(id))return refused;
        put(unique(add?[...accept(ids()).open,...open]:open),add?transitions():[],from);
        anchor=from;return refused;
      },
      // mode: replace, add or toggle.
      box(hits,mode='replace'){
        const locked=shut(),{open,refused}=accept(hits.clips),links=hits.transitions.filter(id=>!locked.has(id));
        const mix=(old,more)=>mode==='replace'?more:mode==='add'?unique([...old,...more])
          :[...old.filter(id=>!more.includes(id)),...more.filter(id=>!old.includes(id))];
        anchor=null;put(mix(accept(ids()).open,open),mix(transitions(),links));return refused;
      },
      clear(){anchor=null;put([]);},
      // The editor selected one clip, or `list`, by itself.
      reselect(id,list=id?[id]:[]){
        picked=new Set(list);joins.clear();anchor=id??null;
        if(opened!==id)opened=null;
      },
      // Opens one member of a group for single editing.
      open(id){
        if(members(id).length<2)return false;
        opened=id;put([id]);anchor=id;return true;
      },
      close(){
        if(!opened)return false;
        const id=opened;opened=null;put([id]);return true;
      },
      // After an edit or an undo the primary clip may be another one, or none.
      reconcile(){
        const id=primary();
        if(!id)picked.clear();else if(!picked.has(id)){picked=new Set([id]);joins.clear();anchor=id;}
        if(opened&&(opened!==id||members(opened).length<2))opened=null;
      }
    });
  }

  if(typeof module==='object'&&module.exports){module.exports=Object.freeze({rangeIds,boxHits,describe,createSelection});return;}
  const F=window.CutStudioFeatures,{node,style,button}=F.ui;
  const mac=/Mac|iPhone|iPad/.test(navigator.platform||'');
  // On a Mac, Control+click is the secondary click, so only Command adds to the selection there.
  const adds=ev=>mac?ev.metaKey:ev.ctrlKey||ev.metaKey;

  style('multi-select',`
.tl-clip.is-selected[data-clip-group]{outline:2px solid #d7c8ff;outline-offset:-1px}
#timeline .tl-clip.is-group-open{outline:2px dotted #ffd47f;outline-offset:-2px}
#timeline .tl-clip.is-refused{outline:2px dashed #ff9d8c;outline-offset:-2px;background-image:repeating-linear-gradient(45deg,transparent 0 5px,#0007 5px 9px)}
.tl-clip:focus-visible{box-shadow:0 0 0 2px #17191e,0 0 0 4px #ffd47f;z-index:3}
.tl-transition{position:absolute;bottom:3px;height:17px;min-height:0;padding:0;display:flex;align-items:center;justify-content:center;border:1px solid #f3e3a4;border-radius:4px;background:#3d3521d9;color:#ffe9a8;z-index:3}
.tl-transition::before{content:"";width:13px;height:9px;background:currentColor;clip-path:polygon(0 0,50% 42%,100% 0,100% 100%,50% 58%,0 100%)}
.tl-transition[aria-pressed=true]{background:#ffe9a8;color:#2a2413;border:2px solid #fff}
.tl-transition:focus-visible{outline:2px solid #ffd47f;outline-offset:2px}
.tl-box{position:absolute;z-index:5;border:1px dashed #d7c8ff;background:#b8a5ff2b;pointer-events:none}
.tl-box::after{content:attr(data-count);position:absolute;left:4px;top:3px;padding:1px 5px;border-radius:4px;background:#17191ee0;color:#f0e8ff;font-size:10px;white-space:nowrap}
#selection-box[aria-pressed=true]{border-color:#826ec8;background:#302748;color:#f0e8ff}
/* A fixed width, so the buttons behind it stay in place when the selection changes. */
#selection-count{min-width:94px;font-size:11px;color:#dcd2ff;white-space:nowrap}
#selection-panel .selection-actions{display:flex;flex-wrap:wrap;gap:5px;margin-top:6px}
#selection-panel button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
`);

  // Scrolls the timeline while the pointer rests near one of its edges.
  function edgeScroll(scroller,header,moved){
    let speed=[0,0],timer=0;
    const pace=(low,high,at,margin)=>at<low+margin?-Math.min(24,(low+margin-at)/2):at>high-margin?Math.min(24,(at-high+margin)/2):0;
    const step=()=>{
      const before=scroller.scrollLeft+scroller.scrollTop;
      scroller.scrollLeft+=speed[0];scroller.scrollTop+=speed[1];
      if(scroller.scrollLeft+scroller.scrollTop!==before)moved();
      timer=speed[0]||speed[1]?requestAnimationFrame(step):0;
    };
    return {
      at(x,y){
        const box=scroller.getBoundingClientRect();
        speed=[pace(box.left+header,box.right,x,28),pace(box.top,box.bottom,y,12)];
        if((speed[0]||speed[1])&&!timer)timer=requestAnimationFrame(step);
      },
      stop(){speed=[0,0];cancelAnimationFrame(timer);timer=0;}
    };
  }

  F.register('multi-select',host=>{
    const {text,notify}=host,root=host.$('timeline'),scroller=host.$('timeline-scroll'),groups=host.groups;
    const membersOf=id=>groups?.selectedIds(host.project,id)??[id];
    const selection=createSelection({project:()=>host.project,primary:()=>host.selected,choose:id=>host.select(id,true,true),members:membersOf});
    const maxFrame=()=>host.UPPER_TIME*host.project.fps,clipOf=id=>host.project.clips.find(c=>c.id===id);
    const edited=()=>new Set(selection.opened()?[selection.opened()]:[]);
    let boxing=false,skipClickUntil=0,focused=null;

    function flash(ids){
      const hit=new Set(ids);
      for(const n of root.querySelectorAll('.tl-clip'))if(hit.has(n.dataset.clipId)){
        n.classList.add('is-refused');setTimeout(()=>n.classList.remove('is-refused'),1400);
      }
    }
    // Shows why something was refused, in words and on the clip itself. A plan may bring its own message.
    const reason=plan=>plan.message?host.tr(plan.message):text(...batch.explain(plan.error));
    function refuse(plan){flash([plan.id]);notify(reason(plan),true);}
    function report(refused){
      if(!refused.length)return;
      flash(refused);
      notify(text('잠긴 트랙의 클립 '+refused.length+'개는 선택에 넣지 않았어요.',refused.length+(refused.length===1?' clip':' clips')+' on a locked track stayed out of the selection.'),true);
    }

    F.on('reselect',({id,ids})=>selection.reselect(id,ids));
    F.on('loading',()=>selection.reselect(null));
    F.addFilter('selectedIds',(_value,id)=>selection.ids(id));
    F.addFilter('selectedTransitions',()=>selection.transitions());
    F.addFilter('openedMember',()=>selection.opened());
    // The second half of a split member stays in the group.
    F.on('split',({clip,other})=>{if(selection.opened()===clip.id)groups.join(host.project,clip.id,other.id);});

    // ---- Pointer: Cmd/Ctrl+click, and a box from an empty part of a track ----
    F.addFilter('clipPointerDown',(taken,{event,clip})=>{
      if(taken||event.button!==0)return taken;
      if(mac&&event.ctrlKey){
        // This opens the context menu, which acts on the whole selection when the clip is part of it.
        if(!selection.ids().includes(clip.id))host.select(clip.id);
        return true;
      }
      if(!adds(event)||event.shiftKey)return taken;
      event.preventDefault();event.stopPropagation();report(selection.toggle(clip.id));return true;
    });
    F.addFilter('laneClick',(handled,{event})=>handled||performance.now()<skipClickUntil||event.shiftKey||adds(event));
    const lanesIn=(top,bottom)=>[...root.querySelectorAll('.tl-track')]
      .filter(row=>row.offsetTop<bottom&&row.offsetTop+row.offsetHeight>top).map(row=>row.dataset.trackId);
    function drawBox(ev,mode){
      const point=e=>{const r=root.getBoundingClientRect();return {x:Math.max(host.HEADER,e.clientX-r.left),y:e.clientY-r.top};};
      const start=point(ev),frame=node('div','tl-box'),edge=edgeScroll(scroller,host.HEADER,()=>update(last));
      let last=ev,hits=null;
      function update(e){
        const at=point(e);last=e;
        if(!hits&&Math.hypot(at.x-start.x,at.y-start.y)<4)return;
        const left=Math.min(at.x,start.x),right=Math.max(at.x,start.x),top=Math.min(at.y,start.y),bottom=Math.max(at.y,start.y);
        hits=boxHits(host.project,{lanes:lanesIn(top,bottom),from:(left-host.HEADER)/host.zoom,to:(right-host.HEADER)/host.zoom});
        frame.dataset.count=String(hits.clips.length+hits.transitions.length);
        Object.assign(frame.style,{left:left+'px',top:top+'px',width:right-left+'px',height:bottom-top+'px'});
        if(!frame.isConnected)root.append(frame);
      }
      const move=e=>{if(e.pointerId===ev.pointerId){update(e);if(hits)edge.at(e.clientX,e.clientY);}};
      const key=e=>{if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();finish(false);}};
      const up=e=>{if(e.pointerId===ev.pointerId)finish(e.type==='pointerup');};
      function finish(keep){
        document.removeEventListener('pointermove',move);document.removeEventListener('pointerup',up);
        document.removeEventListener('pointercancel',up);window.removeEventListener('keydown',key,true);
        edge.stop();frame.remove();
        if(!hits)return;
        skipClickUntil=performance.now()+150;
        if(keep)report(selection.box(hits,mode));
      }
      document.addEventListener('pointermove',move);document.addEventListener('pointerup',up);
      document.addEventListener('pointercancel',up);window.addEventListener('keydown',key,true);
    }
    root.addEventListener('pointerdown',ev=>{
      const line=ev.target.closest('.tl-track>.tl-line');
      if(!line||ev.button!==0||ev.defaultPrevented||host.dragging||ev.target.closest('.tl-clip,button'))return;
      const mode=adds(ev)?'toggle':ev.shiftKey?'add':boxing?'replace':null;
      if(mode){ev.preventDefault();drawBox(ev,mode);}
    });

    // ---- Keyboard on a focused clip ----
    root.addEventListener('keydown',ev=>{
      const at=ev.target.closest?.('.tl-clip');
      if(!at||ev.key!=='Enter'||ev.isComposing)return;
      const id=at.dataset.clipId;
      if(ev.altKey)openMember(id);
      else if(ev.shiftKey)report(selection.range(id,adds(ev)));
      else if(adds(ev))report(selection.toggle(id));
      else return;
      ev.preventDefault();ev.stopImmediatePropagation();
    },true);
    root.addEventListener('dblclick',ev=>{
      const at=ev.target.closest('.tl-clip');
      if(at&&!adds(ev)&&!ev.shiftKey&&membersOf(at.dataset.clipId).length>1)openMember(at.dataset.clipId);
    });
    window.addEventListener('keydown',ev=>{
      if(ev.key!=='Escape'||ev.defaultPrevented||document.querySelector('dialog[open]'))return;
      if(boxing)setBoxing(false);
      else if(selection.close())notify(text('그룹 전체를 다시 선택했어요.','The whole group is selected again.'));
      else return;
      ev.preventDefault();
    });
    // The timeline is rebuilt after every edit; give the keyboard focus back to the same clip.
    const focusKey=n=>{const at=n?.closest?.('.tl-clip,.tl-transition');return at?at.dataset.clipId??'transition '+at.dataset.transitionId:null;};
    const focusAgain=()=>[...root.querySelectorAll('.tl-clip,.tl-transition')].find(n=>focusKey(n)===focused)?.focus({preventScroll:true});
    document.addEventListener('focusin',ev=>{focused=focusKey(ev.target);});
    document.addEventListener('pointerdown',ev=>{if(!focusKey(ev.target))focused=null;},true);
    F.on('timeline',()=>{if(focused&&(!document.activeElement||document.activeElement===document.body))focusAgain();});

    // ---- Transitions as selectable parts of a track ----
    F.on('trackRow',({line,track,overview})=>{
      const own=host.project.clips.filter(c=>c.trackId===track.id);
      if(overview||!own.some(c=>c.transition||c.audioCrossfade))return;
      const rows=batch.layout({...host.project,clips:own})??[],by=new Map(rows.map(r=>[r.id,r])),chosen=new Set(selection.transitions());
      for(const pair of batch.joined(rows)){
        const from=by.get(pair.from),to=by.get(pair.to),b=node('button','tl-transition'),px=host.zoom/host.project.fps;
        const width=Math.max(20,(from.end-to.start)*px);
        b.type='button';b.dataset.transitionId=to.id;
        b.style.left=(from.end+to.start)/2*px-width/2+'px';b.style.width=width+'px';
        b.title=(pair.field==='transition'?text('전환','Transition'):text('오디오 크로스페이드','Audio crossfade'))+': '+host.label(from.clip)+' → '+host.label(to.clip)+' · '+host.timecode(to.clip.start);
        b.setAttribute('aria-label',b.title);b.setAttribute('aria-pressed',String(chosen.has(to.id)));
        b.addEventListener('click',ev=>{ev.stopPropagation();report(selection.toggleTransition(to.id,adds(ev)||ev.shiftKey));});
        line.append(b);
      }
    });
    F.on('clipNode',({node:n,clip})=>{
      n.setAttribute('aria-pressed',String(n.classList.contains('is-selected')));
      n.classList.toggle('is-group-open',selection.opened()===clip.id);
      if(membersOf(clip.id).length>1)n.title+=text(' · 그룹 (두 번 클릭: 하나만 편집)',' · Group (double-click: edit one clip)');
    });

    // ---- Visible state: count, buttons, properties panel ----
    const bar=node('div','tool-group'),boxButton=button('',()=>setBoxing(!boxing)),count=node('span');
    boxButton.id='selection-box';count.id='selection-count';count.setAttribute('role','status');count.setAttribute('aria-live','polite');
    bar.append(boxButton,count);host.$('delete-clip')?.closest('.tool-group')?.after(bar);
    function setBoxing(on){boxing=on;labels();}
    function labels(){
      boxButton.textContent=text('영역 선택','Box select')+(boxing?text(' 켜짐',' on'):'');
      boxButton.title=text('켜면 트랙의 빈 곳에서 드래그해 여러 클립을 선택해요. 꺼져 있을 때는 Shift나 ⌘(Ctrl)를 누른 채 드래그하세요.','When on, drag from an empty part of a track to select clips. When off, hold Shift or ⌘ (Ctrl) while dragging.');
      boxButton.setAttribute('aria-pressed',String(boxing));show();
    }
    function show(){
      const ids=new Set(selection.ids()),links=new Set(selection.transitions()),line=text(...describe(ids.size,links.size));
      if(count.textContent!==line)count.textContent=line;
      for(const n of root.querySelectorAll('.tl-transition'))n.setAttribute('aria-pressed',String(links.has(n.dataset.transitionId)));
      for(const n of root.querySelectorAll('.tl-clip'))n.classList.toggle('is-group-open',selection.opened()===n.dataset.clipId);
    }
    F.on('selection',show);
    F.on('render',()=>{selection.reconcile();show();});
    F.on('history',()=>{
      const remove=host.$('delete-clip'),ids=selection.ids();
      if(!remove?.disabled||ids.length<2&&!selection.transitions().length)return;
      remove.disabled=ids.some(id=>host.trackLocked(clipOf(id).trackId));
    });
    F.on('inspector',({root:panel,group})=>{
      panel.querySelector('#selection-panel')?.remove();
      const ids=selection.ids(),links=selection.transitions(),opened=selection.opened();
      if(ids.length<2&&!links.length&&!opened)return;
      const box=node('section','ceiSection'),actions=node('div','selection-actions');box.id='selection-panel';
      const act=(ko,en,id)=>actions.append(button(text(ko,en),()=>F.run(id)));
      box.append(node('h3',null,opened?text('그룹에서 이 클립만 편집 중','Editing one clip of a group'):text(...describe(ids.length,links.length))));
      if(opened){
        box.append(node('p','ceiHint',text('위치나 길이를 바꾸면 그룹 정보도 함께 맞춰져요. 다른 클립을 고르거나 Esc를 누르면 끝나요.','The group follows when you change its position or length. Select another clip or press Esc to finish.')));
        actions.append(button(text('그룹 전체 선택','Select whole group'),()=>selection.close()));
      }else{
        if(ids.length>1&&!group)box.append(node('p','ceiHint',text('아래 속성과 버튼은 ‘'+host.label(clipOf(host.selected))+'’에만 적용돼요.','The properties and buttons below apply only to “'+host.label(clipOf(host.selected))+'”.')));
        if(ids.length){
          act('키보드로 이동','Move by keyboard','clips.grab');act('복제','Duplicate','clips.duplicate');act('길이','Length','clips.duration');act('리플 삭제','Ripple delete','clips.ripple-delete');
          if(group){act('이 클립만 편집','Edit only this clip','group.open-member');act('그룹 해제','Ungroup','group.dissolve');}
          else if(ids.length>1)act('그룹 만들기','Group','group.create');
        }
        actions.append(button(text('삭제','Delete'),()=>host.removeClip(),{danger:true}));
      }
      box.append(actions);panel.prepend(box);
    });
    F.ui.onLanguage(labels);labels();

    // ---- Actions ----
    // Scrolls just far enough to show a stretch of time on a track.
    function showSpan(trackId,start,length){
      const left=start*host.zoom,right=left+length*host.zoom,view=scroller.clientWidth-host.HEADER;
      if(left<scroller.scrollLeft||left>scroller.scrollLeft+view)scroller.scrollLeft=Math.max(0,left-40);
      else if(right>scroller.scrollLeft+view&&right-left<view)scroller.scrollLeft=right-view+20;
      const row=[...root.querySelectorAll('.tl-track')].find(n=>n.dataset.trackId===trackId),ruler=root.querySelector('.tl-ruler').offsetHeight;
      scroller.scrollTop=host.limit(scroller.scrollTop,row.offsetTop+row.offsetHeight-scroller.clientHeight,row.offsetTop-ruler);
    }
    function reveal(id){
      if(clipOf(id))host.revealClip(id);
    }
    // The next or previous clip on the active track; without a selection, seen from the playhead.
    function stepClip(direction){
      const rows=(batch.layout(host.project)??[]).filter(r=>r.lane===host.activeTrack).sort((a,b)=>a.start-b.start);
      const at=rows.findIndex(r=>r.id===host.selected),now=host.frameCount(host.playhead);
      const next=at>=0?rows[at+direction]:direction>0?rows.find(r=>r.start>=now)??rows.at(-1):rows.findLast(r=>r.start<=now)??rows[0];
      if(!next){notify(text(rows.length?'그 방향에는 클립이 더 없어요.':'활성 트랙에 클립이 없어요.',rows.length?'There are no more clips in that direction.':'The active track has no clips.'));return;}
      host.select(next.id);reveal(next.id);
    }
    function addLinked(){
      const ids=selection.ids(),peers=ids.map(id=>clipOf(id).avPeerId).filter(id=>id&&!ids.includes(id));
      if(!peers.length){notify(text('선택에 더할 링크된 영상이나 오디오가 없어요.','There is no linked video or audio to add.'));return;}
      report(selection.set([...ids,...peers],{transitions:selection.transitions()}));
    }
    function rippleDelete(){
      const ids=selection.ids(),plan=batch.planRippleDelete(host.project,{ids,maxFrame:maxFrame(),edited:edited()});
      if(plan.error){refuse(plan);return;}
      const at=Math.min(...ids.map(id=>clipOf(id).start)),n=ids.length;
      const steps=batch.rippleSteps(host.project,plan,clipOf(host.selected)?.trackId);
      if(!host.editClips(()=>{batch.apply(host.project,plan);for(const step of steps)F.emit('ripple',step);host.releaseAll();},n>1?['클립 '+n+'개 리플 삭제','Ripple delete '+n+' clips']:['클립 리플 삭제','Ripple delete clip']))return;
      host.select(null);host.setTime(Math.min(at,host.duration()));
      notify(text('클립 '+n+'개를 지우고 빈 구간을 닫았어요.','Deleted '+n+(n===1?' clip':' clips')+' and closed the gap.'));
    }
    const lang=()=>host.locale()==='en-US'?1:0;
    function changeGroups(change,label){
      if(change.error){notify(groups.reason(host.project,change.error,lang()),true);return false;}
      try{return host.mutateGrouped(()=>groups.applyMetadata(host.project,change),true,label);}catch{return false;}
    }
    function createGroup(){
      const first=host.project.version===1;
      const change=groups.create(host.project,selection.ids(),host.uid());
      if(!changeGroups(change,['클립 그룹 만들기','Group clips']))return;
      notify(text('클립 '+change.memberIds.length+'개를 그룹으로 묶었어요.'+(first?' 전환·자막 트랙처럼 그룹과 함께 쓸 수 없는 기능은 모든 그룹을 해제한 뒤 사용하세요.':''),
        'Grouped '+change.memberIds.length+' clips.'+(first?' Features that cannot be combined with groups, such as transitions and caption tracks, need all groups dissolved first.':'')));
    }
    function dissolveGroup(){
      const group=groups.groupOf(host.project,host.selected);
      if(!group){notify(text('먼저 그룹을 선택하세요.','Select a group first.'),true);return;}
      const change=groups.dissolve(host.project,group.id);
      if(!changeGroups(change,['클립 그룹 해제','Ungroup clips']))return;
      selection.set(change.memberIds,{lead:host.selected});
      notify(text('그룹을 해제했어요. 클립은 그대로 선택되어 있어요.','The group is dissolved. Its clips are still selected.'));
    }
    function nextGroup(){
      const start=g=>Math.min(...g.members.map(m=>clipOf(m.clipId).start)),rows=[...host.project.clipGroups??[]].sort((a,b)=>start(a)-start(b));
      if(!rows.length){notify(text('이 프로젝트에는 클립 그룹이 없어요.','This project has no clip groups.'));return;}
      const current=rows.indexOf(groups.groupOf(host.project,host.selected)),id=rows[(current+1)%rows.length].members[0].clipId;
      host.select(id);reveal(id);
    }
    function openMember(id=host.selected){
      if(!id||!selection.open(id)){notify(text('그룹으로 묶인 클립을 먼저 선택하세요.','Select a grouped clip first.'),true);return;}
      notify(text('그룹에서 이 클립만 편집해요. Esc를 누르면 그룹 전체로 돌아가요.','Editing only this clip of the group. Press Esc to return to the whole group.'));
    }

    window.CutStudioSelection=Object.freeze({
      ids:()=>selection.ids(),transitions:()=>selection.transitions(),opened:()=>selection.opened(),
      set:(ids,options)=>selection.set(ids,options),toggle:id=>selection.toggle(id),clear:()=>selection.clear(),
      range:(id,add)=>report(selection.range(id,add)),open:openMember,adds,reason,refuse,reveal,showSpan,edgeScroll
    });
    const command=(id,ko,en,run,keys,group='timeline')=>F.command({id,ko,en,run,keys,group});
    command('select.all','모두 선택','Select all',()=>report(selection.box({clips:host.project.clips.map(c=>c.id),transitions:host.project.clips.map(c=>c.id)})),'Mod+A','edit');
    command('select.none','선택 해제','Select none',()=>selection.clear(),'Mod+Shift+A','edit');
    command('select.box','영역 선택 켜기·끄기','Box select on or off',()=>setBoxing(!boxing));
    command('select.previous','활성 트랙의 이전 클립 선택','Select previous clip on active track',()=>stepClip(-1),'Alt+J');
    command('select.next','활성 트랙의 다음 클립 선택','Select next clip on active track',()=>stepClip(1),'Alt+L');
    command('select.linked','링크된 영상·오디오도 선택','Add linked video and audio to selection',addLinked);
    command('clips.duplicate','선택 클립 복제','Duplicate selected clips',()=>host.duplicateClip(),'Mod+D','edit');
    command('clips.duplicate-at-playhead','선택 클립을 재생 위치에 복제','Duplicate selected clips at playhead',()=>host.duplicateClip(null,host.playhead),'Mod+Shift+D','edit');
    command('clips.ripple-delete','선택 클립 리플 삭제','Ripple delete selected clips',rippleDelete,['Shift+Delete','Shift+Backspace'],'edit');
    command('group.create','선택 클립을 그룹으로 묶기','Group selected clips',createGroup,'Mod+G');
    command('group.dissolve','선택 그룹 해제','Ungroup selected group',dissolveGroup,'Mod+Shift+G');
    command('group.next','다음 클립 그룹 선택','Select next clip group',nextGroup);
    command('group.open-member','그룹에서 이 클립만 편집','Edit only this clip of the group',()=>openMember());
  },50);
})();
