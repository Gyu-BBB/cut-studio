// Badges that name the state of a clip, and the clip menu for the mouse and the keyboard.
(() => {
  'use strict';
  const count=value=>Array.isArray(value)?value.length:value&&typeof value==='object'?Object.values(value).reduce((n,row)=>n+(Array.isArray(row)?row.length:0),0):0;
  const keysOf=object=>Object.entries(object??{}).reduce((n,[name,value])=>n+(/keys$|keyframes$/i.test(name)?count(value):0),0);
  function effectCount(clip){
    const stack=clip.effects??[],audio=Object.values(clip.audioFX??{}).filter(part=>part?.enabled===true).length;
    return {on:stack.filter(effect=>effect.enabled!==false).length+audio+(clip.lutId?1:0)+(clip.stabilization?1:0),off:stack.filter(effect=>effect.enabled===false).length};
  }
  // The badges of a clip, the most important first: {id, mark, label}. Marks and labels are [Korean, English].
  function badgesFor({clip,track,asset,linked=false,grouped=false,missing=false,proxy=false}){
    const rows=[],add=(id,mark,label)=>rows.push({id,mark,label});
    if(missing)add('missing',['파일 없음','Missing'],['원본 파일을 찾을 수 없어요','The source file is missing']);
    if(track?.locked)add('locked',['잠금','Lock'],['잠긴 트랙이에요','The track is locked']);
    const sound=clip.kind==='audio'||clip.kind==='video'&&asset?.hasAudio&&!clip.audioDetached;
    if(track?.muted)add('off',['꺼짐','Off'],track.type==='audio'?['소리를 끈 트랙이에요','The track is muted']:['화면에서 끈 트랙이에요','The track is hidden']);
    else if(sound&&clip.volume===0)add('muted',['무음','Mute'],['클립 음량이 0이에요','The clip volume is zero']);
    if(linked)add('linked',['링크','Link'],['영상·오디오가 링크돼 함께 움직여요','Video and audio are linked and move together']);
    if(grouped)add('grouped',['그룹','Group'],['그룹에 묶여 있어요','Part of a group']);
    if(clip.speedCurve)add('speed',['곡선','Curve'],['속도 곡선이 적용됐어요','A speed curve is applied']);
    else if(clip.reverseVideo)add('speed',['역재생','Rev'],['거꾸로 재생해요','Plays in reverse']);
    else if(clip.freezeAt!=null)add('speed',['정지','Hold'],['정지 프레임이에요','A freeze frame']);
    else if((clip.ratePercent??100)!==100)add('speed',[clip.ratePercent/100+'×',clip.ratePercent/100+'×'],['속도 '+clip.ratePercent+'%','Speed '+clip.ratePercent+'%']);
    const effects=effectCount(clip);
    if(effects.on||effects.off)add('effects',['효과 '+effects.on,'fx '+effects.on],
      ['효과 '+effects.on+'개 사용'+(effects.off?', '+effects.off+'개 꺼짐':''),effects.on+' active effects'+(effects.off?', '+effects.off+' switched off':'')]);
    const keys=keysOf(clip)+(clip.effects??[]).reduce((n,effect)=>n+keysOf(effect),0);
    if(keys)add('keys',['◆'+keys,'◆'+keys],['키프레임 '+keys+'개',keys+' keyframes']);
    if(proxy)add('proxy',['프록시','Proxy'],['프록시로 미리 보고, 내보낼 때는 원본을 써요','Previews the proxy. Exports use the original']);
    return rows;
  }

  const WHY=Object.freeze({
    locked:['트랙이 잠겨 있어요','The track is locked'],
    grouped:['그룹에 묶여 있어요. 그룹을 먼저 해제하세요','In a group. Ungroup it first'],
    linked:['영상·오디오가 링크돼 있어요. 링크를 먼저 해제하세요','Video and audio are linked. Unlink them first'],
    retimed:['속도를 바꾼 클립이에요. 원래 속도로 되돌리세요','The speed was changed. Restore the normal speed first'],
    stabilized:['흔들림 안정화를 먼저 해제하세요','Remove the stabilization first'],
    masked:['프레임별 마스크가 있는 클립이에요','The clip has a mask per frame'],
    outside:['재생 위치가 이 클립 안에 없어요','The playhead is not inside this clip'],
    here:['이미 재생 위치에서 시작해요','Already starts at the playhead'],
    noTrack:['그쪽에는 맞는 트랙이 없어요','No matching track in that direction'],
    trackLocked:['그쪽 트랙이 잠겨 있어요','The track in that direction is locked'],
    bound:['전환이나 크로스페이드가 이어져 있어요','A transition or crossfade is attached'],
    title:['원본 파일이 없는 제목이에요','A title has no source file'],
    missing:['원본 파일을 찾을 수 없어요','The source file is missing'],
    clipLimit:['클립은 180개까지 쓸 수 있어요','The limit is 180 clips'],
    trackLimit:['트랙은 16개까지 쓸 수 있어요','The limit is 16 tracks'],
    timedOnly:['영상과 오디오에만 쓸 수 있어요','Only for video and audio'],
    noAudio:['소리가 없는 영상이에요','This video has no sound'],
    noMate:['같은 원본의 짝이 되는 클립이 없어요','No matching clip from the same source'],
    mateLocked:['링크된 클립의 트랙이 잠겨 있어요','The track of the linked clip is locked']
  });
  // The rows of the clip menu for a state. A row with a reason cannot run. Rows that make no sense
  // for the kind of clip are left out.
  function menuItems(s){
    const rows=[],first=(...checks)=>checks.find(([bad])=>bad)?.[1]??null;
    const add=(id,ko,en,reason=null)=>rows.push({id,ko,en,reason:reason&&(WHY[reason]??reason)});
    const fixed=[[s.locked,'locked'],[s.grouped,'grouped']],alone=[...fixed,[s.linked,'linked']];
    add('properties','속성 보기','Show properties',first([s.locked,'locked']));
    add('effects',s.kind==='audio'?'오디오 효과 보기':'효과 보기',s.kind==='audio'?'Show audio effects':'Show effects',first(...fixed));
    add('speed','속도 · 정지 프레임…','Speed and freeze frame…',first(...alone,[!s.timed,'timedOnly']));
    add('to-playhead','재생 위치로 이동','Move to the playhead',first(...fixed,[s.atPlayhead,'here']));
    add('track-up','위 트랙으로 이동','Move to the track above',first(...alone,[s.up,s.up]));
    add('track-down','아래 트랙으로 이동','Move to the track below',first(...alone,[s.down,s.down]));
    add('split','재생 위치에서 나누기','Split at the playhead',first(...alone,[s.retimed,'retimed'],[s.stabilized,'stabilized'],[s.masked,'masked'],[!s.inside,'outside']));
    add('duplicate','복제','Duplicate',first(...alone,[s.clips>=180,'clipLimit']));
    if(s.linked)add('unlink','영상·오디오 링크 해제','Unlink video and audio',first(...fixed,[s.mateLocked,'mateLocked']));
    else if(s.detached)add('relink','영상·오디오 다시 링크','Link video and audio again',first(...fixed,[!s.mate,'noMate']));
    else if(s.kind==='video')add('detach','오디오를 새 트랙으로 분리','Detach audio to a new track',
      first(...fixed,[!s.hasAudio,'noAudio'],[s.retimed,'retimed'],[s.tracks>=16,'trackLimit'],[s.clips>=180,'clipLimit']));
    add('group','클립 그룹…','Clip groups…');
    add('lock',s.locked?'이 트랙 잠금 해제':'이 트랙 잠그기',s.locked?'Unlock this track':'Lock this track');
    add('find','미디어 보관함에서 찾기','Find in the media bin',first([s.title,'title']));
    add('source','소스 모니터에서 열기','Open in the source monitor',first([s.title,'title'],[s.missing,'missing']));
    add('delete','삭제','Delete',first(...alone));
    add('ripple-delete','삭제하고 빈 구간 닫기','Delete and close the gap',first(...alone,[s.ripple,s.ripple]));
    return rows;
  }
  const pure=Object.freeze({badgesFor,effectCount,menuItems,WHY});
  if(typeof module==='object'&&module.exports){module.exports=pure;return;}

  const F=window.CutStudioFeatures,{node,pick}=F.ui,KEY='cutStudioClipBadges';
  F.ui.style('clip-badges',`
.tl-badges{position:absolute;top:1px;right:8px;z-index:1;display:flex;gap:2px;max-width:calc(100% - 16px);overflow:hidden;pointer-events:none}
.tl-badge{flex:none;padding:0 4px;border:1px solid #ffffff59;border-radius:3px;background:#15121ff2;color:#f3eeff;font-size:9px;font-weight:650;line-height:12px;white-space:nowrap}
.tl-badge[data-badge=missing]{border-color:#ff9b8a;border-style:dashed;color:#ffd2c9}
.tl-badge:is([data-badge=locked],[data-badge=off],[data-badge=muted]){border-color:#ffd47f;color:#ffe6b3}
.tl-clip>.clip-state{display:none}
#clip-menu button{align-items:baseline}
#clip-menu [aria-disabled=true]{color:var(--muted)}
#clip-menu [aria-disabled=true]>span:first-child{text-decoration:line-through;text-decoration-thickness:1px}
#clip-menu small{max-width:190px;text-align:end;font-size:10px;color:#ffd9a8;white-space:normal}
.asset-card.is-found{outline:3px solid #ffd47f;outline-offset:-2px}
`);

  F.register('clip-badges',host=>{
    let shown=true,missing=new Set(),asked='',askTimer=0;
    try{shown=localStorage.getItem(KEY)!=='0';}catch{}

    /* ---- Badges ---- */
    function decorate(box,clip){
      if(!box?.matches('.tl-clip'))return;
      box.querySelector('.tl-badges')?.remove();box.querySelector('.clip-state')?.remove();box.removeAttribute('aria-describedby');
      const track=host.project.tracks.find(t=>t.id===clip.trackId),asset=host.sourceOf(clip);
      const rows=badgesFor({clip,track,asset,linked:!!clip.avPeerId,grouped:!!host.groupOf(clip),missing:missing.has(clip.assetId),
        proxy:clip.kind==='video'&&!!asset&&host.previewSource(asset)!==(asset.previewUrl||asset.url)});
      const names=rows.map(row=>pick(row.label));
      box.title=host.label(clip)+' · '+host.timecode(clip.start)+(names.length?'\n'+names.join('\n'):'');
      if(!rows.length)return;
      const state=node('span','clip-state',names.join('. '));state.id='clip-state-'+clip.id;box.append(state);box.setAttribute('aria-describedby',state.id);
      const room=Math.floor((clip.duration*host.zoom-20)/34);
      if(!shown||room<1||box.classList.contains('tl-keyboard-only'))return;
      const bar=node('span','tl-badges');bar.setAttribute('aria-hidden','true');
      const visible=rows.length>room?rows.slice(0,Math.max(1,room-1)):rows;
      for(const row of visible){const badge=node('span','tl-badge',pick(row.mark));badge.dataset.badge=row.id;bar.append(badge);}
      if(visible.length<rows.length&&room>1)bar.append(node('span','tl-badge','+'+(rows.length-visible.length)));
      box.append(bar);
    }
    const redraw=()=>{for(const clip of host.project.clips)decorate(host.clipNode(clip.id),clip);};
    F.on('clipNode',({node:box,clip})=>decorate(box,clip));
    document.getElementById('proxy-mode')?.addEventListener('change',redraw);
    async function checkFiles(){
      askTimer=0;const project=host.project.id,assets=host.project.assets.map(asset=>asset.id);
      try{
        const result=assets.length?await host.json('/api/x/media-status',{assets}):{missing:[]};
        if(host.project.id!==project)return;
        const next=new Set(result.missing);
        if(next.size!==missing.size||[...next].some(id=>!missing.has(id))){missing=next;redraw();}
      }catch{asked='';}
    }
    function askFiles(){
      const now=JSON.stringify([host.project.id,host.project.assets.map(asset=>[asset.id,asset.url,asset.size])]);
      if(now===asked)return;
      asked=now;clearTimeout(askTimer);askTimer=setTimeout(checkFiles,300);
    }
    F.on('assets',()=>{askFiles();redraw();});
    window.addEventListener('focus',()=>{asked='';askFiles();});

    /* ---- What a clip allows right now ---- */
    function stateOf(clip){
      const p=host.project,index=p.tracks.findIndex(t=>t.id===clip.trackId),track=p.tracks[index],asset=host.sourceOf(clip),mate=host.peerOf(clip);
      const span=host.clipSpan(clip),now=host.frameCount(host.playhead),link=window.CutStudioAVLink,laneError=window.CutStudioDragUx.laneError;
      const bound=p.clips.some(x=>[x.transition,x.audioCrossfade].some(rule=>rule&&(x.id===clip.id||rule.fromId===clip.id)));
      const beside=step=>{
        for(let i=index+step;p.tracks[i];i+=step){
          const problem=laneError({track:p.tracks[i],kind:clip.kind,from:track,bound});
          if(problem==='type'||problem==='caption')continue;
          return {id:p.tracks[i].id,reason:problem==='locked'?'trackLocked':problem==='bound'?'bound':null};
        }
        return {id:null,reason:'noTrack'};
      };
      const above=beside(1),below=beside(-1);
      const video=clip.kind==='video'?clip:p.clips.find(c=>c.id===clip.avOriginId);
      const audio=clip.kind==='audio'?clip:p.clips.find(c=>!c.avPeerId&&c.avOriginId===clip.id&&link?.compatible(clip,c,p.fps));
      const pair=video&&audio&&!video.avPeerId&&!audio.avPeerId&&link?.compatible(video,audio,p.fps)&&!host.trackLocked(video.trackId)&&!host.trackLocked(audio.trackId)?{video,audio}:null;
      return {kind:clip.kind,timed:clip.kind==='video'||clip.kind==='audio',locked:!!track?.locked,grouped:!!host.groupOf(clip),linked:!!clip.avPeerId,
        detached:clip.kind==='video'&&clip.audioDetached===true||clip.audioFromVideo===true,hasAudio:!!asset?.hasAudio,retimed:!!host.retimed(clip),stabilized:!!clip.stabilization,
        masked:!!host.blockFrameMask(clip),title:!clip.assetId,missing:missing.has(clip.assetId),atPlayhead:now===span.start,
        inside:now>span.start&&now<span.start+span.length,up:above.reason,down:below.reason,above:above.id,below:below.id,
        clips:p.clips.length,tracks:p.tracks.length,mate:pair,mateLocked:!!mate&&host.trackLocked(mate.trackId),
        ripple:(error=>error&&[host.tr(error),host.tr(error)])(host.ripplePlan(clip,0).error)};
    }
    function show(selector,name){
      const field=document.querySelector(selector);
      if(!field){host.notify(pick(['이 클립에는 해당 설정이 없어요: ','This clip has no such setting: '])+name,true);return;}
      field.scrollIntoView({block:'center'});field.focus({preventScroll:true});
    }
    function toTrack(clip,trackId){
      host.stop();
      host.mutate(()=>{host.project.clips.find(c=>c.id===clip.id).trackId=trackId;host.setActiveTrack(trackId);},['다른 트랙으로 이동','Move to another track']);
      host.select(clip.id);host.notify(pick(['트랙을 옮겼어요: ','Moved to the track: '])+host.project.tracks.find(t=>t.id===trackId).name);
    }
    async function findInBin(id){
      const card=()=>document.querySelector('.asset-card[data-asset-id="'+CSS.escape(id)+'"]');
      if(!card()){
        // A search, a folder or a filter may hide the file.
        for(const [name,value,event] of [['media-bin-search','','input'],['media-bin-folder','all','change'],['media-bin-type','all','change'],['media-bin-usage','all','change']]){
          const field=document.getElementById(name);
          if(field&&field.value!==value){field.value=value;field.dispatchEvent(new Event(event,{bubbles:true}));}
        }
        await new Promise(done=>setTimeout(done,300));
      }
      const found=card();
      if(!found){host.notify(pick(['보관함의 현재 보기에서 이 파일을 찾지 못했어요. 검색과 폴더를 확인해 주세요.','The file is not in the current view of the bin. Check the search and the folder.']),true);return;}
      found.scrollIntoView({block:'nearest'});found.querySelector('.asset-info')?.focus({preventScroll:true});
      found.classList.add('is-found');setTimeout(()=>found.classList.remove('is-found'),2500);
    }
    // An action returns true when it moved the focus on purpose.
    const RUN={
      properties(){show('#inspector :is(input,select,textarea,button):not(:disabled)',pick(['속성','Properties']));return true;},
      effects(clip){show(clip.kind==='audio'?'#inspector [data-audio-fx]':'#fx-search',pick(['효과','Effects']));return true;},
      speed(){document.getElementById('clip-retime')?.click();return true;},
      'to-playhead':clip=>{host.updateClip(clip.id,{start:host.playhead});},
      'track-up':(clip,state)=>toTrack(clip,state.above),
      'track-down':(clip,state)=>toTrack(clip,state.below),
      split:()=>{host.splitClip();},
      duplicate:clip=>{host.duplicateClip(clip.id);},
      detach:clip=>{host.detachAudio(clip.id);},
      unlink:clip=>{host.unlinkAV(clip);},
      relink:(clip,state)=>{host.relinkAV(state.mate.video,state.mate.audio);},
      group(){document.getElementById('clip-groups-open')?.click();return true;},
      lock(clip){
        const lock=!host.trackLocked(clip.trackId);
        host.mutate(()=>{host.project.tracks.find(t=>t.id===clip.trackId).locked=lock;},lock?['트랙 잠그기','Lock track']:['트랙 잠금 해제','Unlock track']);
        host.notify(pick(lock?['트랙을 잠갔어요.','Track locked.']:['트랙 잠금을 풀었어요.','Track unlocked.']));
      },
      find(clip){void findInBin(clip.assetId);return true;},
      source(clip){host.openSource(clip.assetId);return true;},
      delete:clip=>{host.removeClip(clip.id);},
      'ripple-delete':clip=>{host.rippleDelete(clip.id);}
    };

    /* ---- The menu ---- */
    const menu=node('div','feature-menu');menu.id='clip-menu';menu.hidden=true;menu.setAttribute('role','menu');document.body.append(menu);
    let target=null,opened=0;
    const clipOf=id=>host.project.clips.find(c=>c.id===id);
    // Rows of other features: {id, ko, en, reason: null or text, run(clip)}.
    function rowsFor(clip){
      const own=menuItems(stateOf(clip)),rows=F.filter('clipMenu',own,{clip,track:host.project.tracks.find(t=>t.id===clip.trackId)});
      return (Array.isArray(rows)?rows:own).filter(row=>row&&typeof row.ko==='string'&&typeof row.en==='string'&&(Object.hasOwn(RUN,row.id)||typeof row.run==='function'));
    }
    const say=reason=>Array.isArray(reason)?pick(reason):String(reason);
    function close(focus=true){
      if(menu.hidden)return;
      menu.hidden=true;const id=target;target=null;
      if(focus)host.clipNode(id)?.focus({preventScroll:true});
    }
    function run(id){
      const clip=clipOf(target),state=clip&&stateOf(clip),row=clip&&rowsFor(clip).find(item=>item.id===id);
      if(!row){close();return;}
      // The project may have changed while the menu was open, so the reason is checked again here.
      if(row.reason){host.notify(pick([row.ko,row.en])+': '+say(row.reason),true);return;}
      close(false);host.select(clip.id);
      const moved=row.run?row.run(clip):RUN[row.id](clip,state);
      if(!moved)host.clipNode(clip.id)?.focus({preventScroll:true});
    }
    function open(clip,x,y){
      if(host.dragging)return;
      host.stop();
      if(!host.selectedIds().includes(clip.id))host.select(clip.id);
      target=clip.id;opened=performance.now();
      menu.setAttribute('aria-label',pick(['클립 메뉴: ','Clip menu: '])+host.label(clip));
      menu.replaceChildren(node('h3',null,host.label(clip).slice(0,60)));
      for(const row of rowsFor(clip)){
        const button=node('button');button.type='button';button.tabIndex=-1;button.setAttribute('role','menuitem');button.dataset.action=row.id;
        button.append(node('span',null,pick([row.ko,row.en])));
        if(row.reason){button.setAttribute('aria-disabled','true');button.append(node('small',null,say(row.reason)));}
        button.addEventListener('click',()=>run(row.id));menu.append(button);
      }
      menu.hidden=false;menu.style.left='0px';menu.style.top='0px';
      menu.style.left=Math.max(8,Math.min(innerWidth-menu.offsetWidth-8,x))+'px';menu.style.top=Math.max(8,Math.min(innerHeight-menu.offsetHeight-8,y))+'px';
      (menu.querySelector('button:not([aria-disabled=true])')??menu.querySelector('button'))?.focus({preventScroll:true});
    }
    function openAtClip(id){
      const clip=clipOf(id);if(!clip)return;
      if(!host.clipNode(id))host.revealClip(id);
      const box=(host.clipNode(id)??document.getElementById('timeline-scroll')).getBoundingClientRect(),view=document.getElementById('timeline-scroll').getBoundingClientRect();
      open(clip,Math.max(view.left+host.HEADER,box.left+8),box.bottom-4);
    }
    document.getElementById('timeline-scroll').addEventListener('contextmenu',event=>{
      const lane=event.target.closest?.('.tl-track>.tl-line'),id=event.target.closest?.('.tl-clip')?.dataset.clipId;
      if(!lane)return;
      if(host.dragging||!menu.hidden&&performance.now()-opened<300){event.preventDefault();return;}
      const time=host.cutAt(event,lane),trackId=lane.closest('.tl-track').dataset.trackId;
      const clip=clipOf(id)??host.project.clips.filter(c=>c.trackId===trackId&&c.start<=time&&time<c.start+c.duration).at(-1);
      if(!clip)return;
      event.preventDefault();
      // The menu key has no pointer. Browsers then report a place at the element or zero.
      if(event.button===0&&event.detail===0&&id)openAtClip(clip.id);else open(clip,event.clientX+2,event.clientY+2);
    });
    menu.addEventListener('keydown',event=>{
      const rows=[...menu.querySelectorAll('button')],at=rows.indexOf(document.activeElement),step={ArrowDown:1,ArrowUp:-1}[event.key];
      if(event.key==='Escape')close();
      else if(step)rows[(at+step+rows.length)%rows.length].focus();
      else if(event.key==='Home'||event.key==='End')rows.at(event.key==='Home'?0:-1).focus();
      else if(event.key==='Tab')close();
      else return;
      event.preventDefault();event.stopPropagation();
    });
    document.addEventListener('pointerdown',event=>{if(!menu.hidden&&!menu.contains(event.target))close(false);},true);
    window.addEventListener('blur',event=>{if(event.target===window)close(false);});
    for(const name of ['loading','dragEnd'])F.on(name,()=>close(false));
    F.ui.onLanguage(()=>close(false));

    const command={id:'timeline.clip-menu',ko:'클립 메뉴 열기',en:'Open the clip menu',group:'timeline',keywords:'context menu 우클릭 오른쪽 메뉴',
      enabled:()=>!!clipOf(document.activeElement?.closest?.('.tl-clip')?.dataset.clipId??host.selected),
      run:()=>openAtClip(document.activeElement?.closest?.('.tl-clip')?.dataset.clipId??host.selected)};
    // Another feature may already use one of the keys. The command then keeps the others.
    try{F.command({...command,keys:['Shift+F10','ContextMenu','Alt+Enter']});}catch{F.command(command);}

    window.CutStudioClipDisplay?.add(view=>{
      const box=node('fieldset');box.append(node('legend',null,pick(['상태 배지','State badges'])));
      const input=F.ui.input('checkbox',shown);input.id='clip-badges-shown';
      input.addEventListener('change',()=>{
        shown=input.checked;let saved=true;try{localStorage.setItem(KEY,shown?'1':'0');}catch{saved=false;}
        redraw();view.say(saved?pick(['저장했어요.','Saved.']):pick(['이 창에서만 적용돼요.','Applies to this window only.']));
      });
      box.append(F.ui.field(pick(['클립에 잠금·링크·효과 같은 상태 보기','Show states such as locked, linked and effects on clips']),input,{inline:true}));
      return box;
    },30);
    askFiles();redraw();
  });
})();
