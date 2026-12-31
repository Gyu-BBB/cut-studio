// Moves and trims selected clips by keyboard, and drags several clips with the pointer. Both run as one
// session that shows where the clips would land and writes nothing until it is confirmed.
(() => {
  'use strict';
  const batch=typeof module==='object'&&module.exports?require('./clip-batch-move.js'):window.CutStudioClipBatchMove;
  const fit=(value,low,high)=>Math.min(high,Math.max(low,value));

  // The smallest and the largest offset at which all rows stay inside the sequence.
  const moveRange=(rows,maxFrame)=>[0-Math.min(...rows.map(r=>r.start)),maxFrame-Math.max(...rows.map(r=>r.end))];

  // A clip after one of its edges moved by `delta` frames, with the limits of the trim handles: the source,
  // one frame of length and the sequence. With ripple the first frame stays where it is on the timeline.
  function trimmed({start,end,source,available},{edge,delta,ripple=false,maxFrame}){
    const still=available===Infinity;
    if(edge==='end'){
      const to=fit(end+delta,start+1,Math.min(maxFrame,start+available-source));
      return {start,end:to,source,delta:to-end};
    }
    if(ripple){
      const cut=fit(delta,still?end-maxFrame:-source,end-start-1);
      return {start,end:Math.min(maxFrame,end-cut),source:still?0:source+cut,delta:cut};
    }
    const to=fit(start+delta,still?0:Math.max(0,start-source),end-1);
    return {start:to,end,source:still?0:source+to-start,delta:to-start};
  }
  const windowOf=(project,row)=>({start:row.start,end:row.end,source:batch.nearest(row.clip.sourceIn??0,project.fps),available:batch.sourceFrames(project,row.clip)});
  function trimRange(project,row,options){
    return [-Infinity,Infinity].map(delta=>trimmed(windowOf(project,row),{...options,delta}).delta);
  }
  // Trims one clip. `followers(clip,length)` is the editor's ripple rule; without it nothing else moves.
  function planTrim(project,{id,edge,delta,maxFrame,edited,followers=null}){
    const rows=batch.layout(project),row=rows?.find(r=>r.id===id);
    if(!row)return {error:'selection',id,rows:[]};
    const refuse=(error,more={})=>({error,id,rows:[row],delta:0,...more});
    if(row.track.locked)return refuse('locked');
    if(row.clip.avPeerId!=null)return refuse('linked');
    const block=batch.lengthBlock(row.clip);
    if(block)return refuse(block);
    const next=trimmed(windowOf(project,row),{edge,delta,ripple:!!followers,maxFrame}),shifted=new Map();
    const at={rows:[{...row,start:next.start,end:next.end}],delta:next.delta};
    if(followers){
      const result=followers(row.clip,next.end-next.start);
      if(result.error)return {...refuse('ripple'),...at,message:result.error};
      for(const [clip,start] of result.changes)shifted.set(clip.id,batch.nearest(start,project.fps));
    }
    const after=rows.map(r=>r===row?at.rows[0]:shifted.has(r.id)?{...r,start:shifted.get(r.id),end:shifted.get(r.id)+r.end-r.start}:r);
    const bad=batch.problem(project,rows,after,{maxFrame,edited,free:true});
    if(bad)return {...bad,...at};
    const fps=project.fps,own=next.delta?[{id,patch:{start:next.start/fps,duration:(next.end-next.start)/fps,sourceIn:next.source/fps}}]:[];
    return batch.editPlan({delta:next.delta,rows:after.filter((r,i)=>r!==rows[i]),changes:[...own,...batch.startChanges(project,rows,after).filter(c=>c.id!==id)]});
  }
  // The step that brings one of the edges onto the next snap point in a direction (1 or -1), or null.
  function nextSnap(points,edges,direction,[low,high]){
    const steps=points.flatMap(point=>edges.map(edge=>point-edge)).filter(step=>step*direction>0&&step>=low&&step<=high);
    return steps.length?Math.min(...steps.map(Math.abs))*direction:null;
  }

  if(typeof module==='object'&&module.exports){module.exports=Object.freeze({moveRange,trimmed,trimRange,planTrim,nextSnap});return;}
  const F=window.CutStudioFeatures,{node,style,button}=F.ui;

  style('grab-move',`
.tl-clip.is-moving{opacity:.4}
.tl-ghost{position:absolute;top:6px;bottom:6px;box-sizing:border-box;z-index:3;padding:3px 6px;overflow:hidden;white-space:nowrap;border:2px solid #d7c8ff;border-radius:6px;background:#6b57a6cc;color:#fff;font-size:10px;pointer-events:none}
.tl-ghost.is-refused{border:2px dashed #ff9d8c;background:repeating-linear-gradient(45deg,#6d302acc 0 6px,#401d1acc 6px 12px)}
.tl-ghost.is-refused::before{content:"✕ "}
.grab-hud{position:fixed;z-index:55;transform:translateX(-50%);display:grid;gap:5px;max-width:min(680px,calc(100vw - 24px));padding:9px 13px;background:#1e1f27f5;color:var(--text);border:1px solid #6b5c9c;border-radius:10px;box-shadow:0 12px 40px #000a;font-size:12px}
.grab-hud[hidden]{display:none}
.grab-hud.is-pointer{pointer-events:none}
.grab-hud.is-pointer :is(.grab-hint,.feature-actions){display:none}
.grab-hud p{margin:0}
.grab-hud [role=status]{font-variant-numeric:tabular-nums}
.grab-hud .grab-why{color:#ffbcae}
.grab-hud .grab-why:empty{display:none}
.grab-hud .grab-hint{color:var(--muted);font-size:11px}
.grab-hud button{border:1px solid #464454;border-radius:7px;background:#2a2c36;color:var(--text);padding:5px 11px;font-size:12px}
.grab-hud button.primary{background:var(--accent-strong);border-color:#a48bf0;color:#fff}
.grab-hud button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
`);

  F.register('grab-move',host=>{
    const {text,notify}=host,root=host.$('timeline'),scroller=host.$('timeline-scroll');
    const selection=window.CutStudioSelection,snap=window.CutStudioTimelineSnap;
    const mac=/Mac|iPhone|iPad/.test(navigator.platform||''),ghosts=new Map();
    const maxFrame=()=>host.UPPER_TIME*host.project.fps,rowsOf=ids=>(batch.layout(host.project)??[]).filter(r=>ids.has(r.id));
    const lanesLike=track=>host.project.tracks.filter(t=>batch.family(t)===batch.family(track));
    // What the session started from. If this changes meanwhile, the session is no longer valid.
    const origin=moving=>JSON.stringify([host.project.id,rowsOf(moving).map(r=>[r.id,r.lane,r.start,r.end,r.clip.sourceIn])]);
    let session=null,skipClickUntil=0;

    // Checks that the clips can be edited at all and collects what the session needs. mode: move, start, end.
    function prepare(mode,ids,lead){
      const rows=batch.layout(host.project);
      if(!rows)return {error:'geometry'};
      const moving=batch.withLinks(rows,ids);
      if(moving.error)return moving;
      const shut=rows.find(r=>moving.has(r.id)&&r.track.locked),row=rows.find(r=>r.id===lead);
      if(shut)return {error:'locked',id:shut.id};
      const s={mode,ids,lead,moving,delta:0,lane:0,before:origin(moving),free:moving.size===1,
        edited:new Set(selection.opened()?[selection.opened()]:[]),ripple:mode!=='move'&&!!host.$('ripple-trim')?.checked};
      if(mode==='move')return {...s,limits:moveRange(rowsOf(moving),maxFrame())};
      if(ids.length>1)return {error:'single'};
      if(host.groupOf(row.clip))return {error:'group',id:lead,message:host.groupNotice()};
      const plan=planTrim(host.project,{id:lead,edge:mode,delta:0,maxFrame:maxFrame(),edited:s.edited});
      return plan.error?plan:{...s,limits:trimRange(host.project,row,{edge:mode,ripple:s.ripple,maxFrame:maxFrame()})};
    }
    function evaluate(s){
      if(origin(s.moving)!==s.before)return {error:'stale',rows:[]};
      const plan=s.mode==='move'
        ?batch.planMove(host.project,{ids:s.ids,delta:s.delta,lane:s.lane,lead:s.lead,free:s.free,edited:s.edited,maxFrame:maxFrame()})
        :planTrim(host.project,{id:s.lead,edge:s.mode,delta:s.delta,edited:s.edited,maxFrame:maxFrame(),followers:s.ripple?host.ripplePlan:null});
      return s.refused?{...plan,error:s.refused}:plan;
    }
    // One undo step for the whole plan. The primary clip's track becomes the active one.
    function write(s,plan){
      const n=s.moving.size,ko=n>1?'클립 '+n+'개 이동':'클립 이동',en=n>1?'Move '+n+' clips':'Move clip';
      const name={move:[ko,en],start:['시작점 트림','Trim start'],end:['끝점 트림','Trim end']}[s.mode];
      // Markers that follow ripple edits move in the same undo step, when later clips moved.
      const own=rowsOf(new Set([s.lead]))[0],next=plan.rows.find(r=>r.id===s.lead),grown=next?next.end-next.start-own.end+own.start:0;
      const ripple=s.ripple&&grown&&plan.changes.some(c=>c.id!==s.lead)?{at:s.mode==='start'?own.start+Math.max(0,-grown):own.end,delta:grown}:null;
      if(!host.editClips(()=>{batch.apply(host.project,plan);if(ripple)F.emit('ripple',ripple);host.releaseAll();},name))return;
      host.select(host.selected,true,true);
      notify(s.mode!=='move'?text('클립 길이를 바꿨어요.','Clip length changed.'):n>1?text('클립 '+n+'개를 함께 이동했어요.','Moved '+n+' clips together.'):text('클립을 이동했어요.','Clip moved.'));
    }

    // ---- What the session shows ----
    const hud=node('section','grab-hud'),line=node('p'),why=node('p','grab-why'),hint=node('p','grab-hint');
    const live=node('div'),apply=button('',()=>commit(),{primary:true}),drop=button('',()=>cancel());
    live.setAttribute('role','status');live.setAttribute('aria-live','polite');live.append(line,why);
    hud.hidden=true;hud.append(live,hint,F.ui.actions(drop,apply));document.body.append(hud);
    function labels(){
      const [alt,shift]=mac?['⌥','⇧']:['Alt+','Shift+'];
      hud.setAttribute('aria-label',text('클립 이동과 트림','Move and trim clips'));
      apply.textContent=text('적용 (Enter)','Apply (Enter)');drop.textContent=text('취소 (Esc)','Cancel (Esc)');
      hint.textContent=text(`←/→ 1프레임 · ${alt}←/→ 5프레임 · ${shift}←/→ 10프레임 · [ ] 이전/다음 스냅점 · ↑/↓ 트랙 · M 이동 · I 시작점 · O 끝점`,
        `←/→ 1 frame · ${alt}←/→ 5 frames · ${shift}←/→ 10 frames · [ ] previous/next snap point · ↑/↓ track · M move · I start · O end`);
      if(session)draw();
    }
    function draw(){
      const {mode,lead,moving,delta,plan}=session,px=host.zoom/host.project.fps,shown=new Set(plan.rows.map(r=>r.id));
      const lanes=new Map([...root.querySelectorAll('.tl-track')].map(n=>[n.dataset.trackId,n.querySelector('.tl-line')]));
      for(const n of root.querySelectorAll('.tl-clip'))n.classList.toggle('is-moving',shown.has(n.dataset.clipId));
      for(const r of plan.rows){
        const ghost=ghosts.get(r.id)??node('div','tl-ghost',host.label(r.clip)),lane=lanes.get(r.lane);
        ghosts.set(r.id,ghost);ghost.setAttribute('aria-hidden','true');ghost.classList.toggle('is-refused',!!plan.error);
        ghost.style.left=r.start*px+'px';ghost.style.width=Math.max(3,(r.end-r.start)*px)+'px';
        if(lane&&ghost.parentNode!==lane)lane.append(ghost);
      }
      for(const [id,ghost] of ghosts)if(!shown.has(id)){ghost.remove();ghosts.delete(id);}
      const at=plan.rows.find(r=>r.id===lead)??rowsOf(new Set([lead]))[0],time=frame=>host.timecode(frame/host.project.fps);
      const change=(delta>0?'+':delta<0?'−':'')+Math.abs(delta),track=host.project.tracks.find(t=>t.id===at.lane)?.name??'';
      const title={move:moving.size>1?text('클립 '+moving.size+'개 이동','Moving '+moving.size+' clips'):text('클립 이동','Moving clip'),
        start:text('시작점 트림','Trimming start'),end:text('끝점 트림','Trimming end')}[mode]+(session.ripple?text(' (리플)',' (ripple)'):'');
      line.textContent=[title,change+text('프레임',Math.abs(delta)===1?' frame':' frames'),time(at.start)+' – '+time(at.end),
        mode==='move'?track:text('길이 '+(at.end-at.start)+'프레임',at.end-at.start+' frames long')].join(' · ');
      why.textContent=plan.error?'✕ '+selection.reason(plan):session.stopped?text('한계에 닿았어요.','That is the limit.'):'';
      // By keyboard the view follows the clip, or the edge that is being trimmed.
      if(!session.pointer)selection.showSpan(at.lane,(mode==='end'?at.end:at.start)/host.project.fps,mode==='move'?(at.end-at.start)/host.project.fps:0);
      const panel=scroller.closest('.timeline-panel').getBoundingClientRect();
      hud.classList.toggle('is-pointer',!!session.pointer);live.setAttribute('aria-live',session.pointer?'off':'polite');hud.hidden=false;
      hud.style.left=panel.left+panel.width/2+'px';hud.style.bottom=innerHeight-panel.top+8+'px';
    }

    // ---- Life of a session ----
    function begin(s){session=s;update({});}
    function update(change){
      Object.assign(session,change);
      const plan=session.plan=evaluate(session);
      if(plan.error==='stale'){finish();selection.refuse(plan);return;}
      draw();
    }
    function finish(){
      session=null;hud.hidden=true;
      for(const ghost of ghosts.values())ghost.remove();ghosts.clear();
      for(const n of root.querySelectorAll('.tl-clip.is-moving'))n.classList.remove('is-moving');
    }
    function cancel(){
      if(!session)return;
      finish();notify(text('취소했어요. 바뀐 내용은 없어요.','Cancelled. Nothing was changed.'));
    }
    function commit(){
      const s=session,plan=evaluate(s);
      if(plan.error){
        if(s.pointer||plan.error==='stale'){finish();selection.refuse(plan);}
        else{s.plan=plan;draw();}
        return;
      }
      finish();
      if(plan.changes.length)write(s,plan);
    }
    const slide=delta=>{const to=fit(delta,...session.limits);update({delta:to,stopped:to!==delta});};
    F.on('timeline',()=>{if(session)update({});});
    F.on('loading',()=>{if(session)finish();});
    F.on('selection',()=>{
      const ids=host.selectedIds();
      if(session&&(ids.length!==session.ids.length||ids.some(id=>!session.ids.includes(id))))cancel();
    });
    F.ui.onLanguage(labels);labels();

    // ---- Keyboard ----
    function grab(mode){
      const ids=host.selectedIds(),s=ids.length?prepare(mode,ids,host.selected):{error:'empty'};
      if(s.error){selection.refuse(s);return;}
      host.stop();begin(s);selection.reveal(s.lead);
    }
    function changeMode(mode){
      if(mode===session.mode)return;
      if(session.delta||session.lane){notify(text('먼저 Enter로 적용하거나 Esc로 취소하세요.','Press Enter to apply or Esc to cancel first.'),true);return;}
      const next=prepare(mode,session.ids,session.lead);
      if(next.error)selection.refuse(next);else begin(next);
    }
    function changeLane(step){
      if(session.mode!=='move')return;
      const track=rowsOf(new Set([session.lead]))[0].track,lanes=lanesLike(track),lane=session.lane+step;
      if(lanes[lanes.indexOf(track)+lane])update({lane,stopped:false});else update({stopped:true});
    }
    function toSnapPoint(direction){
      const {mode,lead,moving,delta,limits:[low,high]}=session,row=rowsOf(new Set([lead]))[0];
      const p=host.project,points=snap.targets({clips:p.clips,tracks:p.tracks,markers:p.markers,range:p.exportRange,playhead:host.playhead,
        exclude:[...moving],kinds:window.CutStudioDragUx.snapKinds()}).map(row=>host.frameCount(row.position));
      const edges={move:[row.start,row.end],start:[row.start],end:[row.end]}[mode].map(edge=>edge+delta);
      const step=nextSnap(points,edges,direction,[low-delta,high-delta]);
      if(step===null)update({stopped:true});else update({delta:delta+step,stopped:false});
    }
    function onKey(ev){
      if(!session||ev.isComposing||document.querySelector('dialog[open]'))return;
      const onButton=hud.contains(ev.target)&&(ev.key==='Enter'||ev.code==='Space');
      if(ev.metaKey||ev.ctrlKey||onButton||/^(Tab|Shift|Alt|Meta|Control|F\d+)$/.test(ev.key)||session.pointer&&ev.key!=='Escape')return;
      ev.preventDefault();ev.stopImmediatePropagation();
      const step={ArrowLeft:-1,ArrowRight:1}[ev.key],lane={ArrowUp:1,ArrowDown:-1}[ev.key];
      const jump={BracketLeft:-1,BracketRight:1}[ev.code],mode={KeyM:'move',KeyI:'start',KeyO:'end'}[ev.code];
      if(step)slide(session.delta+step*(ev.shiftKey?10:ev.altKey?5:1));
      else if(ev.key==='Escape')cancel();
      else if(ev.repeat)return;
      else if(lane)changeLane(lane);
      else if(jump)toSnapPoint(jump);
      else if(mode)changeMode(mode);
      else if(ev.key==='Enter')commit();
    }
    window.addEventListener('keydown',onKey,true);
    document.addEventListener('pointerdown',ev=>{if(session&&!session.pointer&&!hud.contains(ev.target))cancel();},true);
    // The direct form: every press is one finished edit.
    function nudge(delta,lane=0){
      const ids=host.selectedIds(),s=ids.length?prepare('move',ids,host.selected):{error:'empty'};
      if(s.error){selection.refuse(s);return;}
      Object.assign(s,{delta:fit(delta,...s.limits),lane});
      const plan=!s.delta&&!lane?{error:'range',id:s.lead}:evaluate(s);
      if(plan.error)selection.refuse(plan);else write(s,plan);
    }
    function moveActiveTrack(step){
      const tracks=host.project.tracks,to=tracks[tracks.findIndex(t=>t.id===host.activeTrack)+step];
      if(!to){notify(text('그 방향에는 트랙이 더 없어요.','There are no more tracks in that direction.'));return;}
      host.setActiveTrack(to.id);notify(text('활성 트랙: ','Active track: ')+to.name);
    }
    function toActiveTrack(){
      const home=rowsOf(new Set([host.selected]))[0]?.track,to=host.project.tracks.find(t=>t.id===host.activeTrack);
      if(!home){selection.refuse({error:'empty'});return;}
      if(batch.family(home)!==batch.family(to)){selection.refuse({error:home.role||to.role?'caption':'kind',id:host.selected});return;}
      const lanes=lanesLike(home),step=lanes.indexOf(to)-lanes.indexOf(home);
      if(step)nudge(0,step);
    }

    // ---- Pointer: several clips, a group, or one opened member of a group ----
    F.addFilter('laneClick',handled=>handled||performance.now()<skipClickUntil);
    // Any other press on one clip belongs to the editor's own drag. This one comes after the tool modes.
    F.addFilter('clipPointerDown',(taken,{event,clip})=>{
      if(taken||event.button!==0||host.dragging||session)return taken;
      const side=event.target.closest('.tl-edge'),mode=!side?'move':side.classList.contains('start')?'start':'end';
      const ids=side?[clip.id]:host.selectedIds(clip.id);
      if(!event.shiftKey&&selection.opened()!==clip.id&&ids.length<2)return taken;
      press(event,clip.id,ids,mode);return true;
    },200);
    function press(down,id,ids,mode){
      const x=e=>e.clientX-root.getBoundingClientRect().left,from=x(down),zoom=host.zoom,home=rowsOf(new Set([id]))[0];
      const base=(mode==='end'?home.end:home.start)/host.project.fps,edge=selection.edgeScroll(scroller,host.HEADER,()=>follow(last));
      let last=down,used=false;
      down.preventDefault();down.stopPropagation();host.stop();
      if(!down.shiftKey&&!host.selectedIds().includes(id))host.select(id);
      function start(){
        used=true;
        if(mode!=='move'||!host.selectedIds().includes(id))host.select(id);
        const s=prepare(mode,ids,id);
        if(s.error)selection.refuse(s);else begin({...s,pointer:true});
      }
      // The lane under the pointer, counted from the lane of the pressed clip.
      function laneOffset(e){
        const over=document.elementFromPoint(e.clientX,e.clientY)?.closest('.tl-track')?.dataset.trackId;
        const to=host.project.tracks.find(t=>t.id===over),lanes=lanesLike(home.track);
        if(!to)return {lane:0,refused:'outside'};
        if(batch.family(to)!==batch.family(home.track))return {lane:0,refused:to.role||home.track.role?'caption':'kind'};
        return {lane:lanes.findIndex(t=>t.id===to.id)-lanes.findIndex(t=>t.id===home.lane),refused:null};
      }
      function snapped(seconds,bypass){
        if(seconds<0)return host.frameCount(seconds);
        if(session.moving.size===1)return host.frameCount(host.snapTo(seconds,id,bypass));
        return host.snapPlan(seconds,{exclude:[...session.moving],bypass}).frame;
      }
      function follow(e){
        last=e;
        if(!used){
          const near=mode==='move'?3:Math.min(3,zoom/host.project.fps/2);
          if(Math.abs(e.clientX-down.clientX)<near&&Math.abs(e.clientY-down.clientY)<5)return;
          start();
        }
        if(!session){edge.stop();return;}
        if(host.zoom!==zoom){edge.stop();cancel();return;}
        const place=mode==='move'?laneOffset(e):{};
        const delta=snapped(base+(x(e)-from)/zoom,e.shiftKey)-host.frameCount(base);
        update({...place,delta:fit(delta,...session.limits)});
        if(session)edge.at(e.clientX,e.clientY);
      }
      const move=e=>{if(e.pointerId===down.pointerId)follow(e);};
      const up=e=>{
        if(e.pointerId!==down.pointerId)return;
        end();
        if(session){if(e.type==='pointerup')commit();else cancel();}
        else if(!used&&e.type==='pointerup'&&rowsOf(new Set([id])).length){
          if(down.shiftKey)selection.range(id,selection.adds(down));else host.select(id);
        }
      };
      function end(){
        edge.stop();skipClickUntil=performance.now()+150;
        document.removeEventListener('pointermove',move);document.removeEventListener('pointerup',up);document.removeEventListener('pointercancel',up);
      }
      document.addEventListener('pointermove',move);document.addEventListener('pointerup',up);document.addEventListener('pointercancel',up);
    }

    const command=(id,ko,en,run,keys)=>F.command({id,ko,en,run,keys,group:'timeline',keywords:'grab nudge trim 그랩 이동 트림'});
    command('clips.grab','키보드로 선택 클립 이동','Move selected clips by keyboard',()=>grab('move'),'Shift+G');
    command('clips.trim-start','키보드로 시작점 트림','Trim clip start by keyboard',()=>grab('start'));
    command('clips.trim-end','키보드로 끝점 트림','Trim clip end by keyboard',()=>grab('end'));
    command('clips.nudge-left','선택 클립 1프레임 왼쪽으로','Nudge selection 1 frame left',()=>nudge(-1),'Alt+ArrowLeft');
    command('clips.nudge-right','선택 클립 1프레임 오른쪽으로','Nudge selection 1 frame right',()=>nudge(1),'Alt+ArrowRight');
    command('clips.nudge-left-5','선택 클립 5프레임 왼쪽으로','Nudge selection 5 frames left',()=>nudge(-5),'Shift+Alt+ArrowLeft');
    command('clips.nudge-right-5','선택 클립 5프레임 오른쪽으로','Nudge selection 5 frames right',()=>nudge(5),'Shift+Alt+ArrowRight');
    command('clips.track-up','선택 클립을 위 트랙으로','Move selection up one track',()=>nudge(0,1),'Alt+ArrowUp');
    command('clips.track-down','선택 클립을 아래 트랙으로','Move selection down one track',()=>nudge(0,-1),'Alt+ArrowDown');
    command('clips.to-active-track','선택 클립을 활성 트랙으로','Move selection to active track',toActiveTrack);
    command('track.active-up','활성 트랙을 위로','Active track up',()=>moveActiveTrack(1),'Shift+Alt+ArrowUp');
    command('track.active-down','활성 트랙을 아래로','Active track down',()=>moveActiveTrack(-1),'Shift+Alt+ArrowDown');
  });
})();
