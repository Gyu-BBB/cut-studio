// Spacer: insert empty frames, remove one gap or all gaps, and drag to open or close
// space. Every edit is planned by the interval engine first and applied as one undo step.
(() => {
  'use strict';
  const testing=typeof module==='object'&&module.exports;
  const engine=testing?require('./region-extract.js'):window.CutStudioRegionExtract;
  const {MAX,editable,gapsOf,pieces,reshape,toFrames}=engine;
  const sameLane=(trackIds,lane)=>new Map(trackIds.map(id=>[id,lane]));

  // `cut` decides what happens to a clip across the position: 'split' cuts it and moves
  // its right side, 'stay' leaves it alone and moves only what starts later.
  function planInsert(p,{trackIds,at,length,cut='split',moveMarkers=false,...options}){
    const cap=MAX*p.fps;
    if(!Number.isInteger(length)||length<1||length>cap)return {error:'length'};
    const lane=pieces.shift(at,length,cap);
    return reshape(p,{...options,lanes:sameLane(trackIds,lane),cut,keepLinks:true,markerLane:moveMarkers?lane:null});
  }
  // Closes empty runs {trackIds,start,end}. Markers can follow only when all tracks move alike.
  function closeGaps(p,trackIds,gaps,{markers,...options}){
    const laneOf=rows=>pieces.close(rows.map(g=>[g.start,g.end]),MAX*p.fps);
    const lanes=new Map(trackIds.map(id=>[id,laneOf(gaps.filter(g=>g.trackIds.includes(id)))]));
    return reshape(p,{...options,lanes,cut:'empty',keepLinks:true,markerLane:markers?laneOf(gaps):null});
  }
  // The gap at a frame that all the tracks share, or only `length` frames of it.
  function planClose(p,{trackIds,at,length=null,moveMarkers=false,...options}){
    if(!trackIds.length)return {error:'target'};
    const gap=gapsOf(p,trackIds).find(g=>g.start<=at&&at<g.end);
    if(!gap)return {error:'no-gap'};
    const size=gap.end-gap.start,take=length??size;
    if(!Number.isInteger(take)||take<1)return {error:'length'};
    if(take>size)return {error:'short',size};
    const start=Math.min(at,gap.end-take);
    return closeGaps(p,trackIds,[{trackIds,start,end:start+take}],{...options,markers:moveMarkers});
  }
  const gapKey=gap=>gap.trackIds.join()+':'+gap.start+'-'+gap.end;
  // All gaps before the last clip, except the ones in `keep`.
  function planCloseAll(p,{trackIds,common=true,keep=new Set(),moveMarkers=false,...options}){
    if(!trackIds.length)return {error:'target'};
    const gaps=gapsOf(p,trackIds,common),chosen=gaps.filter(g=>!keep.has(gapKey(g)));
    if(!chosen.length)return {error:gaps.length?'none-chosen':'no-gaps'};
    return closeGaps(p,trackIds,chosen,{...options,markers:common&&moveMarkers});
  }
  // Everything on the tracks that starts at or after a frame, and how far it can move.
  function grab(p,trackIds,from){
    const ids=[];let at=Infinity,left=Infinity,right=Infinity;
    for(const trackId of trackIds){
      let end=0,first=Infinity,last=0;
      for(const c of p.clips)if(c.trackId===trackId){
        const start=toFrames(c.start,p.fps),stop=start+toFrames(c.duration,p.fps);
        if(start<from){end=Math.max(end,stop);continue;}
        ids.push(c.id);first=Math.min(first,start);last=Math.max(last,stop);
      }
      if(first===Infinity)continue;
      at=Math.min(at,first);left=Math.min(left,Math.max(0,first-end));right=Math.min(right,MAX*p.fps-last);
    }
    return ids.length?{ids,at,left,right}:null;
  }
  // Moves everything from `at` on. Leftwards the frames before `at` disappear.
  function planShift(p,{trackIds,at,delta,moveMarkers=false,...options}){
    const cap=MAX*p.fps,lane=pieces.shift(at,delta,cap),markerLane=delta<0?pieces.close([[at+delta,at]],cap):lane;
    return reshape(p,{...options,lanes:sameLane(trackIds,lane),cut:'stay',keepLinks:true,markerLane:moveMarkers?markerLane:null});
  }
  const api=Object.freeze({planInsert,planClose,planCloseAll,planShift,grab,gapKey});
  if(testing){module.exports=api;return;}

  const F=window.CutStudioFeatures,ui=F.ui;
  ui.style('timeline-spacer',`
.spacer-space{position:absolute;top:0;bottom:0;z-index:3;pointer-events:none;border-inline:1px solid var(--accent);background:repeating-linear-gradient(135deg,#a78bfa40 0 6px,#a78bfa18 6px 12px)}
.spacer-space span{position:sticky;top:30px;display:block;width:max-content;margin:30px auto 0;padding:2px 6px;border-radius:5px;background:#1e1f27;color:#fff;font:11px/1.4 var(--mono);border:1px solid var(--accent)}
.spacer-tracks{display:flex;flex-wrap:wrap;gap:6px 14px}
#timeline-spacer h3{margin:4px 0 0;font-size:12px}
#timeline-spacer ul{max-height:24vh}
`);
  F.register('timeline-spacer',host=>{
    const t=host.text;
    const words=pair=>t(...pair);
    const reasons={
      length:()=>['길이는 1 이상의 프레임 수로 적으세요.','Enter a length of at least one frame.'],
      'no-gap':()=>['재생 위치에 고른 트랙이 모두 비어 있는 공백이 없어요.','The chosen tracks share no gap at the playhead.'],
      short:problem=>['이 공백은 '+problem.size+'프레임이에요. 그 이하로 적으세요.','This gap has '+problem.size+' frames. Enter that or less.'],
      'no-gaps':()=>['고른 트랙에 없앨 공백이 없어요.','The chosen tracks have no gaps.'],
      'none-chosen':()=>['없앨 공백을 하나 이상 고르세요.','Choose at least one gap to remove.']
    };
    const naming={label:host.label,text:t};
    const explain=problem=>reasons[problem.error]?words(reasons[problem.error](problem)):engine.explain(host.project,problem,naming);
    const openTracks=()=>host.project.tracks.filter(editable).map(x=>x.id);
    const common=()=>({moveMarkers:engine.markersFollow(),adjustMarkers:engine.adjustMarkers(host.project)});
    const keptText=trackIds=>{
      const rows=engine.untouched(host.project,trackIds,t);
      return rows.length?t('그대로 두는 트랙: ','Unchanged tracks: ')+rows.join(', '):'';
    };
    const stale=()=>engine.explain(host.project,{error:'stale'},naming);
    function blocked(){
      if(host.busy)host.notify(t('진행 중인 작업이 끝난 뒤 다시 시도하세요.','Try again when the current task has finished.'),true);
      return host.busy;
    }
    const names={insert:['공백 넣기','Insert space'],close:['공백 없애기','Remove gap'],'close-all':['모든 공백 없애기','Remove all gaps']};

    // ---- Dialog -------------------------------------------------------------------
    let state=null,shown=null;
    function compute(){
      const options={...common(),trackIds:state.trackIds,newId:state.pool(),at:state.at};
      if(state.mode==='insert')return planInsert(host.project,{...options,length:state.length,cut:state.cut});
      if(state.mode==='close')return planClose(host.project,{...options,length:state.whole?null:state.length});
      return planCloseAll(host.project,{...options,common:state.common,keep:state.keep});
    }

    function build(body,dialog){
      const p=host.project,changes=ui.node('ul'),kept=ui.node('p'),gaps=ui.node('ul');
      const apply=ui.button(words(names[state.mode]),()=>applyShown(dialog),{primary:true});
      function preview(){
        const result=compute();
        shown=result.error?null:{project:p,revision:host.revision,text:JSON.stringify(result)};
        changes.replaceChildren(...(shown?engine.describe(p,result,naming):[]).map(line=>ui.node('li',null,line)));
        changes.hidden=!shown;apply.disabled=!shown;kept.textContent=keptText(state.trackIds);
        dialog.say(shown?t('바뀌는 항목 '+changes.children.length+'개를 확인한 뒤 적용하세요.',changes.children.length+' changes. Check them, then apply.'):explain(result),!shown);
      }
      function listGaps(){
        const rows=state.mode==='close-all'?gapsOf(p,state.trackIds,state.common):[];
        gaps.hidden=!rows.length;
        gaps.replaceChildren(...rows.map(gap=>{
          const key=gapKey(gap),input=ui.input('checkbox',!state.keep.has(key)),item=ui.node('li');
          const tracks=gap.trackIds.map(id=>p.tracks.find(x=>x.id===id).name).join(', ');
          input.addEventListener('change',()=>{if(input.checked)state.keep.delete(key);else state.keep.add(key);preview();});
          item.append(ui.field(gap.start+'–'+gap.end+' ('+(gap.end-gap.start)+t('프레임',' frames')+') · '+tracks,input,{inline:true}));
          return item;
        }));
      }
      const refresh=()=>{listGaps();preview();};
      const bind=(input,event,read)=>{input.addEventListener(event,()=>{read();refresh();});return input;};

      const mode=ui.select(Object.entries(names).map(([value,pair])=>[value,words(pair)]),state.mode);
      mode.addEventListener('change',()=>{state.mode=mode.value;dialog.refresh();body.querySelector('select').focus();});
      body.append(ui.field(t('작업','Operation'),mode));
      const length=ui.input('number',state.length,{min:1,max:MAX*p.fps,step:1});
      bind(length,'input',()=>{state.length=length.valueAsNumber;});
      if(state.mode!=='close-all')body.append(ui.node('p',null,t('재생 위치 ','Playhead ')+host.timecode(state.at/p.fps)+' · '+state.at+t('프레임',' frames')));
      if(state.mode==='insert'){
        const cut=ui.select([['split',t('나누고 뒤쪽을 밀기','Split it and move the right side')],['stay',t('그대로 두고 다음 클립부터 밀기','Leave it and move the next clips')]],state.cut);
        bind(cut,'change',()=>{state.cut=cut.value;});
        body.append(ui.field(t('넣을 길이 (프레임)','Length to insert (frames)'),length),ui.field(t('재생 위치에 걸친 클립','A clip across the playhead'),cut));
      }
      if(state.mode==='close'){
        const whole=ui.input('checkbox',state.whole);
        length.disabled=state.whole;
        bind(whole,'change',()=>{state.whole=whole.checked;length.disabled=state.whole;});
        body.append(ui.field(t('공백 전체를 없애기','Remove the whole gap'),whole,{inline:true}),ui.field(t('없앨 길이 (프레임)','Length to remove (frames)'),length));
      }

      const tracks=ui.node('fieldset'),boxes=ui.node('div','spacer-tracks'),inputs=new Map();
      function choose(ids){
        state.trackIds=ids;state.keep.clear();
        for(const [id,input] of inputs)input.checked=ids.includes(id);
        refresh();
      }
      for(const track of p.tracks){
        const status=engine.trackState(track,t),input=ui.input('checkbox',state.trackIds.includes(track.id),{disabled:!!status});
        input.addEventListener('change',()=>choose(openTracks().filter(id=>inputs.get(id).checked)));
        inputs.set(track.id,input);
        boxes.append(ui.field(track.name+(status?' ('+status+')':''),input,{inline:true}));
      }
      tracks.append(ui.node('legend',null,t('대상 트랙','Target tracks')),boxes,
        ui.actions(ui.button(t('모두 고르기','Select all'),()=>choose(openTracks())),ui.button(t('모두 해제','Clear all'),()=>choose([]))));
      body.append(tracks);

      const follow=ui.input('checkbox',engine.markersFollow());
      bind(follow,'change',()=>engine.setMarkersFollow(follow.checked));
      if(state.mode==='close-all'){
        const scope=ui.select([['common',t('고른 트랙이 모두 비어 있는 구간','Where all chosen tracks are empty')],['each',t('트랙마다 따로 (트랙끼리 어긋날 수 있고 마커는 그대로예요)','Each track alone (tracks can shift apart, markers stay)')]],state.common?'common':'each');
        follow.disabled=!state.common;
        bind(scope,'change',()=>{state.common=scope.value==='common';follow.disabled=!state.common;state.keep.clear();});
        body.append(ui.field(t('공백 기준','Which gaps'),scope));
      }
      body.append(ui.field(t('마커도 함께 옮기기','Move markers too'),follow,{inline:true}));
      if(state.mode==='close-all')body.append(ui.node('h3',null,t('없앨 공백','Gaps to remove')),gaps);
      body.append(ui.node('h3',null,t('미리보기','Preview')),changes,kept,ui.actions(ui.button(t('취소','Cancel'),dialog.close),apply));
      refresh();
    }
    function applyShown(dialog){
      if(!shown||blocked())return;
      const result=compute();
      if(host.project!==shown.project||host.revision!==shown.revision||JSON.stringify(result)!==shown.text){dialog.refresh();dialog.say(stale(),true);return;}
      if(!engine.commitPlan(host,result,names[state.mode])){dialog.say(host.groupNotice(),true);return;}
      const done={insert:[state.length+'프레임 공백을 넣었어요.','Inserted '+state.length+' frames of space.'],close:['공백을 없앴어요.','Removed the gap.'],'close-all':['고른 공백을 모두 없앴어요.','Removed all chosen gaps.']}[state.mode];
      dialog.close();
      host.notify(words(done)+' '+keptText(state.trackIds));
    }
    const dialog=ui.dialog({id:'timeline-spacer',ko:'공백 도구',en:'Spacer',wide:true,build,onClose(){shown=null;}});
    function open(mode){
      if(blocked())return;
      host.stop();
      state={mode,length:12,whole:true,cut:'split',common:true,trackIds:openTracks(),keep:new Set(),at:host.frameCount(host.playhead),pool:engine.idPool(host.uid)};
      dialog.open();
    }
    function closeAtPlayhead(){
      if(blocked())return;
      const trackIds=openTracks(),result=planClose(host.project,{...common(),trackIds,at:host.frameCount(host.playhead),newId:host.uid});
      if(result.error){host.notify(explain(result),true);return;}
      host.stop();
      if(!engine.commitPlan(host,result,names.close)){host.notify(host.groupNotice(),true);return;}
      host.notify(t('재생 위치의 공백을 없앴어요. ','Removed the gap at the playhead. ')+keptText(trackIds));
    }

    // ---- Edit tool ----------------------------------------------------------------
    let drag=null,swallowClick=false;
    const frameWidth=()=>host.zoom/host.project.fps;
    // Long timelines draw only the clips near the view, so the nodes can change during a drag.
    const shift=(ids,by)=>{for(const id of ids){const node=host.clipNode(id);if(node)node.style.transform=by;}};
    function draw(){
      const px=drag.delta*frameWidth(),from=drag.at+Math.min(0,drag.delta);
      shift(drag.ids,'translateX('+px+'px)');
      drag.space.style.left=host.HEADER+from*frameWidth()+'px';drag.space.style.width=Math.abs(px)+'px';
      drag.space.firstChild.textContent=(drag.delta>0?'+':drag.delta<0?'−':'')+Math.abs(drag.delta)+t('프레임',' frames');
    }
    function onMove(ev){
      if(ev.pointerId!==drag.pointerId)return;
      const distance=ev.clientX-drag.startX+host.$('timeline-scroll').scrollLeft-drag.scroll,fps=host.project.fps;
      if(!drag.moved&&Math.abs(distance)<3)return;
      if(!drag.moved){drag.moved=true;host.$('timeline').append(drag.space);}
      const target=host.snapPlan(drag.at/fps+distance/host.zoom,{exclude:drag.ids,bypass:ev.shiftKey}).frame;
      drag.delta=host.limit(target-drag.at,-drag.left,drag.right);
      draw();
    }
    // The click that ends a drag must not move the playhead.
    function swallow(){swallowClick=true;setTimeout(()=>{swallowClick=false;});}
    function onUp(ev){
      if(ev.pointerId!==drag.pointerId)return;
      if(drag.moved)swallow();
      finish(ev.type==='pointerup');
    }
    const onBlur=()=>finish(false);
    function cancel(){
      if(drag.moved)document.addEventListener('pointerup',swallow,{once:true});
      finish(false);
    }
    function onKey(ev){
      if(ev.key!=='Escape')return;
      ev.preventDefault();ev.stopPropagation();cancel();
    }
    // Escape reaches the tool switch first. Leaving the tool ends an open drag without a change.
    F.on('editTool',()=>{if(drag)cancel();});
    function listen(on){
      const change=on?'addEventListener':'removeEventListener';
      document[change]('pointermove',onMove);document[change]('pointerup',onUp);document[change]('pointercancel',onUp);
      document[change]('keydown',onKey,true);window[change]('blur',onBlur);
    }
    function finish(commit){
      const done=drag;
      drag=null;listen(false);
      shift(done.ids,'');
      done.space.remove();
      if(!commit||!done.delta)return;
      if(host.project!==done.project||host.revision!==done.revision){host.notify(stale(),true);return;}
      const {trackIds,at,delta}=done,result=planShift(host.project,{...common(),trackIds,at,delta,newId:host.uid});
      if(result.error){host.notify(explain(result),true);return;}
      if(!engine.commitPlan(host,result,delta>0?['공백 늘리기','Open space']:['공백 줄이기','Close space'])){host.notify(host.groupNotice(),true);return;}
      const length=Math.abs(delta);
      host.notify((delta>0?t(length+'프레임 공백을 넣었어요. ','Opened '+length+' frames of space. '):t(length+'프레임 공백을 줄였어요. ','Closed '+length+' frames of space. '))+keptText(trackIds));
    }
    function pointerDown({event,time,trackId,clip}){
      const p=host.project,track=p.tracks.find(x=>x.id===trackId);
      if(event.button!==0||drag||!track)return false;
      event.preventDefault();event.stopPropagation();
      const refuse=text=>{host.notify(text,true);return true;};
      if(blocked())return true;
      if(window.CutStudioTimelineViewZoom.overview(host.zoom,p.fps))return refuse(t('확대 후 타임라인에서 직접 편집하세요.','Zoom in, then edit on the timeline.'));
      if(!editable(track))return refuse(t('‘'+track.name+'’ 트랙은 편집할 수 없어요: ','Track "'+track.name+'" cannot be edited: ')+engine.trackState(track,t));
      const trackIds=event.altKey?[trackId]:openTracks(),grip=grab(p,trackIds,clip?toFrames(clip.start,p.fps):toFrames(time,p.fps));
      if(!grip)return refuse(t('누른 곳 뒤에 움직일 클립이 없어요.','There are no clips to move after this point.'));
      const tries=[1,-1].map(delta=>planShift(p,{trackIds,at:grip.at,delta,newId:host.uid}));
      if(tries.every(x=>x.error))return refuse(explain(tries[0]));
      host.stop();
      const space=ui.node('div','spacer-space');space.append(ui.node('span'));
      drag={...grip,project:p,revision:host.revision,trackIds,pointerId:event.pointerId,startX:event.clientX,scroll:host.$('timeline-scroll').scrollLeft,delta:0,moved:false,space};
      listen(true);
      return true;
    }
    F.on('timeline',()=>{if(drag)finish(false);});
    F.on('timelineWindow',()=>{if(drag?.moved)draw();});
    F.addFilter('laneClick',handled=>handled||swallowClick);
    F.addFilter('editTools',rows=>[...rows,{id:'spacer',ko:'공백',en:'Spacer',keys:'Shift+S',cursor:'ew-resize',pointerDown,
      hint:['누른 곳 뒤의 클립을 끌어요. 오른쪽은 공백 넣기, 왼쪽은 공백 줄이기. Alt: 누른 트랙만, Shift: 스냅 끄기, Esc: 취소',
        'Drag the clips after this point. Right opens space, left closes it. Alt: this track only, Shift: no snapping, Esc: cancel']}]);

    F.command({id:'spacer.close-gap',ko:'재생 위치의 공백 없애기',en:'Remove the gap at the playhead',group:'timeline',keywords:'gap ripple delete 공백 제거',run:closeAtPlayhead});
    F.command({id:'spacer.close-all-gaps',ko:'모든 공백 없애기…',en:'Remove all gaps…',group:'timeline',keywords:'gaps close 공백 전체 제거',run:()=>open('close-all')});
    F.command({id:'spacer.open',ko:'공백 도구…',en:'Spacer…',group:'timeline',keys:'Alt+Shift+S',keywords:'space insert gap 공백 삽입',run:()=>open('insert')});
  });
})();
