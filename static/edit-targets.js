// Per-track edit switches that are saved with the project: "editing on" decides which
// tracks insert, overwrite, lift, extract, spacer and paste may change, and the source
// target decides where new video and audio go. Locked tracks never take part.
(() => {
  'use strict';
  const testing=typeof module==='object'&&module.exports;
  const engine=testing?require('./region-extract.js'):window.CutStudioRegionExtract;
  const {editable,pieces,reshape,toFrames,MAX}=engine;
  const RELATIONS=['transition','audioCrossfade'];
  const typeOf=kind=>kind==='audio'?'audio':'visual';
  const ordinary=t=>!t.role&&!t.psdRaster;
  const activeTracks=p=>p.tracks.filter(editable);
  const usesTargets=p=>p.tracks.some(t=>t.editOff===true||t.insertTarget===true);

  // The chosen source target of a media kind and why it cannot be used now, if so.
  function sourceTarget(p,kind){
    const track=p.tracks.find(t=>t.insertTarget===true&&t.type===typeOf(kind))??null;
    return {track,problem:!track?null:track.locked?'locked':track.editOff?'off':null};
  }
  // Where new material goes: the chosen target, else the automatic track unless its
  // editing is off. Titles are not source material, so they skip the chosen target.
  function receiver(p,kind,automatic){
    const {track,problem}=kind==='text'?{track:null}:sourceTarget(p,kind);
    if(track)return problem?null:track;
    if(automatic&&automatic.editOff!==true)return automatic;
    return activeTracks(p).find(t=>t.type===typeOf(kind)&&ordinary(t))??null;
  }
  function receiverProblem(p,kind,text){
    const {track,problem}=kind==='text'?{}:sourceTarget(p,kind);
    if(problem==='locked')return text('소스 대상 트랙 ‘'+track.name+'’이 잠겨 있어요. 잠금을 풀거나 다른 대상을 고르세요.','Source target "'+track.name+'" is locked. Unlock it or choose another target.');
    if(problem==='off')return text('소스 대상 트랙 ‘'+track.name+'’의 편집이 꺼져 있어요. 편집을 켜거나 다른 대상을 고르세요.','Editing is off on source target "'+track.name+'". Turn it on or choose another target.');
    if(!p.tracks.some(t=>t.type===typeOf(kind)&&ordinary(t)))return undefined;
    return kind==='audio'?text('편집할 수 있는 오디오 트랙이 없어요. 잠금을 풀거나 편집을 켜세요.','No audio track can be edited. Unlock one or turn its editing on.'):
      text('편집할 수 있는 영상 트랙이 없어요. 잠금을 풀거나 편집을 켜세요.','No video track can be edited. Unlock one or turn its editing on.');
  }
  function setEditing(p,trackId,on){
    const track=p.tracks.find(t=>t.id===trackId);
    if(on)delete track.editOff;else track.editOff=true;
  }
  function setTarget(p,trackId,on){
    const track=p.tracks.find(t=>t.id===trackId);
    for(const t of p.tracks)if(t.type===track.type)delete t.insertTarget;
    if(on)track.insertTarget=true;
  }

  const sameLane=(ids,lane)=>new Map([...ids].map(id=>[id,lane]));
  // Lift or extract the In/Out range on every track that takes part in edits.
  function planRange(p,mode,options){
    const range=engine.rangeFrames(p);
    if(!range)return {error:'range'};
    const lane=pieces[mode](range.start,range.end,MAX*p.fps);
    return reshape(p,{...options,lanes:sameLane(activeTracks(p).map(t=>t.id),lane),markerLane:mode==='extract'&&options.moveMarkers?lane:null});
  }
  const unchanged=ids=>({trackIds:[...ids],grouped:false,edits:[],relinks:[],drops:[],notes:[],markers:[]});
  // Space for new material: the target and all tracks that take part open at one frame.
  function planInsert(p,targetIds,at,length,options){
    if(at+length>MAX*p.fps)return {error:'outside'};
    const ids=new Set([...targetIds,...activeTracks(p).map(t=>t.id)]),lane=pieces.shift(at,length,MAX*p.fps);
    const plan=reshape(p,{...options,lanes:sameLane(ids,lane),keepLinks:true,markerLane:options.moveMarkers?lane:null});
    return plan.error==='empty'?unchanged(ids):plan;
  }

  // Whole clips and their tracks. A linked partner is always copied too.
  function copyClips(p,ids){
    const chosen=new Set(ids);
    for(const c of p.clips)if(chosen.has(c.id)&&c.avPeerId)chosen.add(c.avPeerId);
    const clips=p.clips.filter(c=>chosen.has(c.id));
    if(!clips.length)return null;
    const tracks=p.tracks.filter(t=>clips.some(c=>c.trackId===t.id)).map(t=>({id:t.id,type:t.type,role:t.role??null,psdRaster:!!t.psdRaster}));
    return JSON.parse(JSON.stringify({projectId:p.id,fps:p.fps,clips,tracks}));
  }
  // The first copied track of a type goes to the chosen source target, or to the active
  // track when that is another one, and the next copied tracks follow above it. Without
  // either of them every clip returns to its own track.
  function pasteTracks(p,board,activeId){
    const placed=new Map();
    for(const [type,kind] of [['visual','video'],['audio','audio']]){
      const from=board.tracks.filter(t=>t.type===type),loose=from.filter(ordinary);
      const open=activeTracks(p).filter(t=>t.type===type&&ordinary(t)),{track,problem}=sourceTarget(p,kind);
      if(loose.length&&problem)return {error:'target',kind};
      const base=track??open.find(t=>t.id===activeId&&!from.some(x=>x.id===t.id));
      const home=!base&&loose.every(t=>open.some(x=>x.id===t.id));
      for(const [i,t] of loose.entries()){
        const to=home?t:open[Math.max(0,open.indexOf(base))+i];
        if(!to)return {error:'tracks'};
        placed.set(t.id,to.id);
      }
      for(const t of from)if(!ordinary(t)){
        if(!activeTracks(p).some(x=>x.id===t.id))return {error:'tracks'};
        placed.set(t.id,t.id);
      }
    }
    return {placed};
  }
  function pastedClips(board,placed,at,newId){
    const fps=board.fps,first=Math.min(...board.clips.map(c=>toFrames(c.start,fps))),ids=new Map(board.clips.map(c=>[c.id,newId()]));
    return board.clips.map(source=>{
      const c=JSON.parse(JSON.stringify(source));
      Object.assign(c,{id:ids.get(source.id),trackId:placed.get(source.trackId),start:(toFrames(source.start,fps)-first+at)/fps});
      delete c.trackMatte;
      if(ids.has(c.avPeerId))c.avPeerId=ids.get(c.avPeerId);else delete c.avPeerId;
      if(ids.has(c.avOriginId))c.avOriginId=ids.get(c.avOriginId);
      for(const key of RELATIONS)if(c[key]){
        if(ids.has(c[key].fromId))c[key].fromId=ids.get(c[key].fromId);else delete c[key];
      }
      return c;
    });
  }
  // The pieces of a track that stay when the given spans are overwritten.
  function around(spans,cap){
    const lane=[];let from=0;
    for(const [start,end] of [...spans].sort((a,b)=>a[0]-b[0])){
      if(start>from)lane.push({from,to:start,delta:0});
      from=Math.max(from,end);
    }
    if(from<cap)lane.push({from,to:cap,delta:0});
    return lane;
  }
  // Overwrite clears exactly the frames that the pasted clips cover. Insert opens space.
  function planPaste(p,board,at,mode,{activeId,...options}){
    if(board.fps!==p.fps)return {error:'fps'};
    if(board.clips.some(c=>c.assetId&&!p.assets.some(a=>a.id===c.assetId)))return {error:'media'};
    const {placed,...problem}=pasteTracks(p,board,activeId);
    if(!placed)return problem;
    const clips=pastedClips(board,placed,at,options.newId),spans=new Map([...placed.values()].map(id=>[id,[]]));
    for(const c of clips){const start=toFrames(c.start,p.fps);spans.get(c.trackId).push([start,start+toFrames(c.duration,p.fps)]);}
    const end=Math.max(...[...spans.values()].flat().map(s=>s[1])),cap=MAX*p.fps,extra=clips.length;
    if(end>cap)return {error:'outside'};
    if(mode==='insert'){
      const plan=planInsert(p,[...spans.keys()],at,end-at,{...options,extra});
      return plan.error?plan:{plan,clips};
    }
    const plan=reshape(p,{...options,lanes:new Map([...spans].map(([id,rows])=>[id,around(rows,cap)])),extra});
    if(plan.error&&plan.error!=='empty')return plan;
    return {plan:plan.error?unchanged(spans.keys()):plan,clips};
  }

  const api=Object.freeze({editable,activeTracks,usesTargets,sourceTarget,receiver,receiverProblem,setEditing,setTarget,planRange,planInsert,copyClips,pasteTracks,planPaste});
  if(testing){module.exports=api;return;}

  const F=window.CutStudioFeatures,ui=F.ui;
  const RIPPLE_KEY='cutStudioInsertRipple';
  ui.style('edit-targets',`
.tl-target-toggle{display:inline-flex;align-items:center;justify-content:center;gap:3px}
.tl-target-toggle svg{width:10px;height:10px;flex:none;fill:none;stroke:currentColor;stroke-width:2.4;stroke-linecap:round;stroke-linejoin:round}
.tl-target-toggle[aria-pressed=true]{border-color:#8f7bd0;background:#393055;color:#efe6ff}
.tl-target-toggle[aria-pressed=false]{color:#a9adba}
.tl-target-toggle[data-control=edit][aria-pressed=false] span{text-decoration:line-through}
.tl-target-toggle:disabled{opacity:.5}
.tl-target-toggle:focus-visible{outline:2px solid var(--accent);outline-offset:-1px}
.tl-track[data-edit-off=true] .tl-line{opacity:.6}
.source-ripple{display:grid;gap:3px;font-size:11px;color:var(--muted)}
.source-ripple p{margin:0;line-height:1.5}
.source-ripple label{display:flex;align-items:center;gap:6px;color:var(--text)}
`);
  const ICONS={
    edit:'M4 20l1-4L16 5l3 3L8 19z',editOff:'M4 20l1-4L16 5l3 3L8 19zM3 3l18 18',
    target:'M12 3v11M7 10l5 5 5-5M4 20h16',targetOff:'M5 12h14'
  };
  function icon(path){
    const NS='http://www.w3.org/2000/svg',svg=document.createElementNS(NS,'svg'),line=document.createElementNS(NS,'path');
    svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');line.setAttribute('d',path);svg.append(line);
    return svg;
  }

  F.register('edit-targets',host=>{
    const t=host.text;
    const trackOf=id=>host.project.tracks.find(x=>x.id===id);
    const options=()=>({newId:host.uid,moveMarkers:engine.markersFollow(),adjustMarkers:engine.adjustMarkers(host.project)});
    const explain=problem=>engine.explain(host.project,problem,{label:host.label,text:t});
    const fail=message=>host.notify(message,true);
    function keptText(ids){
      const rows=engine.untouched(host.project,ids,t);
      return rows.length?' '+t('그대로 둔 트랙: ','Unchanged tracks: ')+rows.join(', '):'';
    }
    function busy(){
      if(host.busy)fail(t('진행 중인 작업이 끝난 뒤 다시 시도하세요.','Try again when the current task has finished.'));
      return host.busy;
    }

    function changeTrack(track,step,names){
      if(!track||busy())return false;
      if(track.locked){fail(t('잠긴 트랙은 편집과 소스 대상에서 빠져요. 먼저 잠금을 푸세요.','Locked tracks take no part in edits. Unlock the track first.'));return false;}
      host.mutate(()=>step(host.project),names);
      return true;
    }
    function toggleEditing(id){
      const track=trackOf(id),on=track?.editOff===true;
      if(!changeTrack(track,p=>setEditing(p,id,on),on?['트랙 편집 켜기','Turn track editing on']:['트랙 편집 끄기','Turn track editing off']))return;
      host.notify(on?t('‘'+track.name+'’ 트랙이 다시 편집에 들어가요.','"'+track.name+'" takes part in edits again.'):
        t('‘'+track.name+'’ 트랙은 삽입, 덮어쓰기, 들어내기, 추출, 공백, 붙여넣기에서 빠져요.','"'+track.name+'" is left out of insert, overwrite, lift, extract, space and paste.'));
    }
    function toggleTarget(id){
      const track=trackOf(id),on=track?.insertTarget!==true;
      if(!changeTrack(track,p=>setTarget(p,id,on),on?['소스 대상 트랙 지정','Set source target']:['소스 대상 트랙 해제','Clear source target']))return;
      host.notify(on?t('새 소스와 붙여넣은 클립은 ‘'+track.name+'’ 트랙에 들어가요.','New source material and pasted clips go to "'+track.name+'".'):
        t('소스 대상을 해제했어요. 새 소스는 활성 트랙에 들어가요.','Source target cleared. New source material goes to the active track.'));
    }

    // The timeline is rebuilt after an edit; keep the keyboard on the same control.
    function focusControl(id,kind){
      const row=[...document.querySelectorAll('.tl-track')].find(n=>n.dataset.trackId===id);
      row?.querySelector('[data-control="'+kind+'"]')?.focus({preventScroll:true});
    }
    // One of the two switches as a button, for the track header and for other panels.
    function button(track,kind,done=()=>focusControl(track.id,kind)){
      const edit=kind==='edit',on=edit?track.editOff!==true:track.insertTarget===true,b=ui.node('button','tl-target-toggle');
      const name=edit?t('편집에 포함','Takes part in edits'):track.type==='audio'?t('오디오 소스 대상','Audio source target'):t('영상 소스 대상','Video source target');
      b.type='button';b.dataset.control=kind;b.disabled=track.locked===true||!edit&&!ordinary(track);
      b.setAttribute('aria-pressed',String(on));b.setAttribute('aria-label',track.name+' · '+name);
      b.title=track.locked?t('잠긴 트랙은 편집과 소스 대상에서 빠져요.','Locked tracks take no part in edits.'):name+' · '+(on?t('켜짐','on'):t('꺼짐','off'));
      b.append(icon(ICONS[kind+(on?'':'Off')]),ui.node('span',null,edit?t('편집','Edit'):t('대상','Src')));
      b.addEventListener('click',()=>{if(edit)toggleEditing(track.id);else toggleTarget(track.id);done();});
      return b;
    }
    F.on('trackRow',({row,head,track})=>{
      row.dataset.editOff=String(track.editOff===true);
      row.dataset.sourceTarget=String(track.insertTarget===true);
      (head.querySelector('.tl-head-tools')??head).prepend(button(track,'edit'),button(track,'target'));
    },40);

    F.addFilter('insertTarget',(automatic,kind,place)=>{
      if(place!=='source')return receiver(host.project,kind,automatic);
      const {track,problem}=sourceTarget(host.project,kind);
      if(track)return problem?null:track;
      return automatic?.editOff?null:automatic;
    });
    F.addFilter('insertProblem',(message,kind)=>receiverProblem(host.project,kind,t));

    // Lift and extract over all tracks that take part, without opening the range dialog.
    function editRange(mode){
      if(busy())return;
      const plan=planRange(host.project,mode,options());
      if(plan.error){fail(plan.error==='target'?t('편집이 켜진 트랙이 없어요.','No track has editing turned on.'):explain(plan));return;}
      const {start,end}=engine.rangeFrames(host.project),kept=keptText(plan.trackIds),length=end-start;
      const broken=plan.notes.some(n=>RELATIONS.includes(n.kind))?' '+t('끊어진 전환은 해제했어요.','Broken transitions were removed.'):'';
      host.stop();
      if(!engine.commitPlan(host,plan,mode==='lift'?['구간 들어내기','Lift range']:['구간 추출','Extract range'])){fail(host.groupNotice());return;}
      host.notify((mode==='lift'?t(length+'프레임 구간을 들어냈어요. 뒤 클립은 그대로예요.','Lifted '+length+' frames. Later clips stay in place.'):
        t(length+'프레임 구간을 추출하고 뒤를 당겼어요.','Extracted '+length+' frames and closed the gap.'))+broken+kept);
    }

    let board=null;
    const canPaste=()=>board?.projectId===host.project.id;
    function copy(){
      const copied=copyClips(host.project,host.selectedIds());
      if(!copied)return;
      board=copied;
      host.notify(t('클립 '+board.clips.length+'개를 복사했어요.','Copied '+board.clips.length+' clips.')+
        (board.clips.some(c=>c.trackMatte)?' '+t('트랙 매트 연결은 붙여넣지 않아요.','Track matte links are not pasted.'):''));
    }
    const pasteErrors={
      fps:['프로젝트의 프레임 속도가 바뀌었어요. 클립을 다시 복사하세요.','The project frame rate has changed. Copy the clips again.'],
      media:['복사한 미디어가 이제 프로젝트에 없어요.','The copied media is no longer in the project.'],
      tracks:['붙여넣을 수 있는 트랙이 모자라요. 트랙을 추가하거나 편집을 켜세요.','Not enough tracks can receive the clips. Add tracks or turn their editing on.']
    };
    function paste(mode){
      if(busy())return;
      const result=planPaste(host.project,board,host.frameCount(host.playhead),mode,{...options(),activeId:host.activeTrack});
      if(result.error){
        const known=pasteErrors[result.error];
        fail(known?t(...known):result.error==='target'?receiverProblem(host.project,result.kind,t):explain(result));
        return;
      }
      const {plan,clips}=result,kept=mode==='insert'?keptText(plan.trackIds):'';
      host.stop();
      if(!engine.commitPlan(host,plan,mode==='insert'?['삽입하며 붙여넣기','Paste insert']:['붙여넣기','Paste'],p=>p.clips.push(...clips))){fail(host.groupNotice());return;}
      host.select(clips[0].id);
      host.notify(t('클립 '+clips.length+'개를 붙여넣었어요.','Pasted '+clips.length+' clips.')+kept);
    }

    // Source monitor: an insert can open the same space on the other tracks as well.
    const stored=()=>{try{return localStorage.getItem(RIPPLE_KEY);}catch{return null;}};
    const box=ui.node('div','source-ripple'),line=ui.node('label'),check=ui.input('checkbox',false,{id:'source-ripple-active'}),caption=ui.node('span'),detail=ui.node('p');
    line.append(check,caption);box.append(line,detail);box.hidden=true;
    host.$('source-edit-target').after(box);
    function refreshRipple(){
      const session=host.sourceSession;
      box.hidden=!session||host.$('source-insert').hidden;
      if(box.hidden)return;
      const p=host.project,ids=[...new Set([session.targetId,...activeTracks(p).map(x=>x.id)])];
      caption.textContent=t('삽입할 때 편집을 켠 트랙을 모두 함께 밀기','On insert, move all tracks with editing on together');
      detail.textContent=check.checked?t('함께 미는 트랙: ','Moved together: ')+p.tracks.filter(x=>ids.includes(x.id)).map(x=>x.name).join(', ')+keptText(ids):
        t('삽입은 대상 트랙의 뒤 클립만 밀어요. 덮어쓰기는 항상 대상 트랙만 바꿔요.','Insert moves later clips on the target track only. Overwrite always changes only the target track.');
    }
    check.addEventListener('change',()=>{try{localStorage.setItem(RIPPLE_KEY,check.checked?'1':'0');}catch{}refreshRipple();});
    host.$('source-target').addEventListener('change',refreshRipple);
    ui.onLanguage(refreshRipple);
    F.on('source',()=>{check.checked=stored()===null?usesTargets(host.project):stored()==='1';refreshRipple();});

    // Three-point editing starts on the chosen target and offers no track with editing off.
    let prepared=null;
    host.$('three-point-edit').addEventListener('toggle',()=>{
      const session=host.sourceSession,select=host.$('three-target');
      if(!session||!host.$('three-point-edit').open||prepared===session)return;
      prepared=session;
      for(const option of select.options){
        const track=trackOf(option.value);
        if(!track?.editOff||option.disabled)continue;
        option.disabled=true;option.textContent=track.name+' · '+t('편집 꺼짐','editing off');
      }
      const {track,problem}=sourceTarget(host.project,session.asset.type);
      if(track&&!problem)select.value=track.id;
    });

    F.addFilter('sourceEdit',(claimed,{mode,targetId,asset,at,src,length})=>{
      const p=host.project,fps=p.fps;
      if(trackOf(targetId).editOff)return {error:t('대상 트랙의 편집이 꺼져 있어요. 트랙 머리에서 편집을 켜거나 다른 트랙을 고르세요.','Editing is off on the target track. Turn it on in the track header or choose another track.')};
      if(mode!=='insert'||!check.checked)return claimed;
      const plan=planInsert(p,[targetId],at,length,{...options(),extra:1});
      if(plan.error)return {error:explain(plan)};
      const clip=host.normaliseClip({...host.baseClip(),id:host.uid(),trackId:targetId,assetId:asset.id,kind:asset.type,start:at/fps,sourceIn:src/fps,duration:length/fps});
      return {run(){
        const kept=keptText(plan.trackIds);
        if(!engine.commitPlan(host,plan,['삽입','Insert'],project=>project.clips.push(clip))){fail(host.groupNotice());return;}
        host.select(clip.id);host.setTime(at/fps);
        host.notify(t(length+'프레임을 삽입하고 트랙 '+plan.trackIds.length+'개를 함께 밀었어요.','Inserted '+length+' frames and moved '+plan.trackIds.length+' tracks together.')+kept);
      }};
    });

    window.CutStudioEditTargets=Object.freeze({...api,ICONS,icon,button,toggleEditing,toggleTarget,focusControl});

    const onActiveTrack=()=>!!trackOf(host.activeTrack);
    F.command({id:'track.toggle-editing',ko:'활성 트랙 편집 켜기/끄기',en:'Toggle editing on the active track',group:'timeline',keywords:'track active 편집 대상',enabled:onActiveTrack,run:()=>toggleEditing(host.activeTrack)});
    F.command({id:'track.toggle-target',ko:'활성 트랙을 소스 대상으로 지정/해제',en:'Set or clear the active track as source target',group:'timeline',keywords:'source patch insert 소스 대상',enabled:onActiveTrack,run:()=>toggleTarget(host.activeTrack)});
    F.command({id:'track.copy-clips',ko:'선택 클립 복사',en:'Copy selected clips',group:'edit',keywords:'copy clipboard 복사',enabled:()=>host.selectedIds().length>0,run:copy});
    F.command({id:'track.paste-clips',ko:'재생 위치에 붙여넣기 (덮어쓰기)',en:'Paste at playhead (overwrite)',group:'edit',keywords:'paste clipboard 붙여넣기',enabled:canPaste,run:()=>paste('overwrite')});
    F.command({id:'track.paste-insert-clips',ko:'재생 위치에 삽입하며 붙여넣기',en:'Paste at playhead (insert)',group:'edit',keywords:'paste insert ripple 붙여넣기 삽입',enabled:canPaste,run:()=>paste('insert')});
    F.command({id:'track.lift-range',ko:'구간 들어내기 (편집을 켠 트랙)',en:'Lift range (tracks with editing on)',group:'timeline',keys:'Alt+Shift+Z',keywords:'lift 들어내기 In Out',run:()=>editRange('lift')});
    F.command({id:'track.extract-range',ko:'구간 추출 (편집을 켠 트랙)',en:'Extract range (tracks with editing on)',group:'timeline',keys:'Alt+Shift+X',keywords:'extract ripple 추출 당기기',run:()=>editRange('extract')});
  });
})();
