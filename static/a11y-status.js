// Keyboard panel focus and spoken status. One pair of live regions announces selection,
// edits, refusals, playback and finished jobs; the older status lines stay visible but silent,
// so that nothing is read twice.
(() => {
  'use strict';
  const LEVELS=Object.freeze(['all','important','off']);
  const REGIONS=Object.freeze([
    {id:'media',ko:'미디어',en:'Media',digit:1},{id:'source',ko:'소스 모니터',en:'Source monitor',digit:2},
    {id:'timeline',ko:'타임라인',en:'Timeline',digit:3},{id:'program',ko:'프로그램 모니터',en:'Program monitor',digit:4},
    {id:'properties',ko:'속성',en:'Properties',digit:5},{id:'effects',ko:'효과',en:'Effects',digit:7}
  ].map(Object.freeze));
  const CYCLE=Object.freeze(['media','source','program','timeline','properties','effects']);
  const nextRegion=(current,direction)=>{
    const at=CYCLE.indexOf(current);
    return at<0?CYCLE[direction>0?0:CYCLE.length-1]:CYCLE[(at+direction+CYCLE.length)%CYCLE.length];
  };
  // What one edit did, for edits without a name of their own. Returns [Korean, English].
  function describeEdit(before,after){
    const old=new Map(before.tracks.map(t=>[t.id,t]));
    for(const t of after.tracks){
      const was=old.get(t.id);
      if(!was)return ['트랙 추가: '+t.name,'Track added: '+t.name];
      for(const [key,on,off] of [['locked',['잠금','locked'],['잠금 해제','unlocked']],['muted',['끔','turned off'],['켬','turned on']],['audioSolo',['솔로 켬','solo on'],['솔로 끔','solo off']]])
        if(!!was[key]!==!!t[key]){const [ko,en]=t[key]?on:off;return ['트랙 '+t.name+' '+ko,'Track '+t.name+' '+en];}
    }
    if(after.tracks.length<before.tracks.length)return ['트랙 삭제','Track removed'];
    const clips=after.clips.length-before.clips.length;
    if(clips)return clips>0?['클립 '+clips+'개 추가','Clips added: '+clips]:['클립 '+-clips+'개 삭제','Clips deleted: '+-clips];
    const was=new Map(before.clips.map(c=>[c.id,c]));
    const moved=after.clips.filter(c=>{const o=was.get(c.id);return o&&(o.start!==c.start||o.trackId!==c.trackId)}).length;
    if(moved)return ['클립 '+moved+'개 이동','Clips moved: '+moved];
    const trimmed=after.clips.filter(c=>{const o=was.get(c.id);return o&&o.duration!==c.duration;}).length;
    if(trimmed)return ['클립 '+trimmed+'개 길이 변경','Clips trimmed: '+trimmed];
    const marks=(after.markers?.length??0)-(before.markers?.length??0);
    if(marks)return marks>0?['마커 추가','Marker added']:['마커 삭제','Marker deleted'];
    return ['편집 내용 변경','Edit applied'];
  }
  // Which kind of edit the undo lists show since the last look: 'edit', 'undo', 'redo' or null.
  function historyStep(seen,past,future){
    const last=past.at(-1)??null;
    if(future.length>seen.future)return 'undo';
    if(last===seen.last)return null;
    if(future.length===seen.future-1&&last&&last.at===seen.undoneAt)return 'redo';
    return past.length>=seen.past?'edit':null;
  }
  const historyMark=(past,future)=>({past:past.length,last:past.at(-1)??null,future:future.length,undoneAt:future.at(-1)?.at??null});
  // Progress is spoken once per quarter; every other job message is spoken as it is.
  function jobStep(text,quarter){
    const percent=/(\d{1,3})\s*%/.exec(text);
    if(!percent)return {say:text!=='',quarter:0};
    const now=Math.floor(Math.min(100,Number(percent[1]))/25);
    return {say:now>quarter,quarter:Math.max(now,quarter)};
  }
  // One sentence from everything that happened in the same short moment.
  function compose(parts){
    const p={...parts};
    if(p.undo){delete p.status;delete p.edit;}
    if(p.status)delete p.edit;
    const rows=['status','undo','edit','selection','playback','job'].map(k=>p[k]).filter(Boolean);
    return [...new Set(rows)].map(s=>s.replace(/[.\s]+$/,'')).join('. ');
  }
  const pure={LEVELS,REGIONS,CYCLE,nextRegion,describeEdit,historyStep,historyMark,jobStep,compose};
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze(pure);return;}

  const F=window.CutStudioFeatures,STORE='cutStudioAnnouncements';
  let level='all';
  try{const saved=localStorage.getItem(STORE);if(LEVELS.includes(saved))level=saved;}catch{}
  F.register('a11y-status',host=>{
    const {node}=F.ui,t=host.text,$=host.$;
    const position=f=>window.CutStudioRuler?.label(f)??host.timecode(f/host.project.fps);
    F.ui.style('a11y-status',`
.is-focused-panel{outline:2px solid var(--accent);outline-offset:-2px}
.is-focused-panel>.panel-head h2::before,.is-focused-panel>.timeline-toolbar h2::before{content:"▸ "}
.panel:focus,#fx-stack:focus{outline:3px solid var(--accent);outline-offset:-3px}`);

    // Spoken status
    const live=node('div','sr'),polite=node('div'),urgent=node('div');live.id='status-announcer';
    polite.setAttribute('role','status');polite.setAttribute('aria-live','polite');polite.setAttribute('aria-atomic','true');
    urgent.setAttribute('role','alert');urgent.setAttribute('aria-live','assertive');urgent.setAttribute('aria-atomic','true');
    live.append(polite,urgent);document.body.append(live);
    let parts={},timer=0,first=0,before=null;
    function speak(region,text){
      // Everything outside an open modal dialog is hidden from assistive technology.
      const home=[...document.querySelectorAll('dialog[open]')].at(-1)??document.body;
      if(live.parentNode!==home)home.append(live);
      region.textContent='';setTimeout(()=>{region.textContent=text;},60);
    }
    function flush(){
      clearTimeout(timer);timer=0;first=0;
      if(before){
        const label=before.label??describeEdit(before.project,host.project);
        parts.edit=t(...label);before=null;
      }
      const text=compose(parts);parts={};
      if(text)speak(polite,text);
    }
    function announce(kind,text){
      if(level==='off'||level==='important'&&['selection','playback'].includes(kind))return;
      parts[kind]=text;later();
    }
    function later(){
      const now=performance.now();first||=now;clearTimeout(timer);
      timer=setTimeout(flush,Math.max(0,Math.min(350,first+1000-now)));
    }
    const status=$('project-status'),job=$('export-status');
    let lastStatus=status?.textContent??'',lastJob=job?.textContent??'',quarter=0,silentUntil=0;
    for(const el of [status,job,$('playhead-time'),$('duration-time'),$('playback-rate')])el?.setAttribute('aria-live','off');
    if(status)new MutationObserver(()=>{
      const text=status.textContent,now=job?.textContent??'',jobChanged=now!==lastJob,same=text===lastStatus;
      lastStatus=text;lastJob=now;
      if(performance.now()<silentUntil)return;
      if(jobChanged){
        const step=jobStep(now,quarter);quarter=step.quarter;
        if(step.say)announce('job',now);
        if(same)return;
      }
      if(status.dataset.state==='error'){if(level!=='off')speak(urgent,text);}
      else announce('status',text);
    }).observe(status.parentNode,{childList:true,characterData:true,subtree:true});
    if(job)new MutationObserver(()=>{
      if(job.textContent===lastJob||performance.now()<silentUntil)return;
      lastJob=job.textContent;const step=jobStep(lastJob,quarter);quarter=step.quarter;if(step.say)announce('job',lastJob);
    }).observe(job,{childList:true,characterData:true,subtree:true});

    let seen=historyMark(host.past,host.future);
    F.on('history',({past,future})=>{
      const step=historyStep(seen,past,future);seen=historyMark(past,future);
      if(!step||level==='off')return;
      if(step==='edit'){before??=past.at(-1);later();return;}
      const label=(step==='undo'?future:past).at(-1)?.label,name=label?t(...label):'';
      announce('undo',step==='undo'?t('실행 취소','Undone')+(name?': '+name:''):t('다시 실행','Redone')+(name?': '+name:''));
    });
    F.on('loading',()=>{seen=historyMark([],[]);before=null;});
    const trackState=track=>[track.name,track.locked?t('잠김','locked'):'',track.muted?t('꺼짐','off'):''].filter(Boolean).join(', ');
    const kinds={video:['영상','Video'],image:['이미지','Image'],audio:['오디오','Audio'],text:['제목','Title']};
    function clipDetails(c){
      const track=host.project.tracks.find(x=>x.id===c.trackId);
      return [t(...kinds[c.kind]??['클립','Clip']),t('길이 ','length ')+position(host.frameCount(c.duration)),track?trackState(track):''].filter(Boolean).join(', ');
    }
    let chosen=new Set(host.selectedIds()),spoken=null;
    F.on('selection',({id,clip})=>{
      const ids=host.selectedIds();chosen=new Set(ids);
      for(const n of document.querySelectorAll('.tl-clip'))n.setAttribute('aria-pressed',String(chosen.has(n.dataset.clipId)));
      for(const n of document.querySelectorAll('.tl-track'))n.querySelector('.tl-track-name')?.setAttribute('aria-pressed',String(n.dataset.trackId===host.activeTrack));
      const key=[...ids].sort().join()+'|'+(id??host.activeTrack);
      if(key===spoken)return;
      spoken=key;
      if(clip){
        const count=ids.length>1?t('{n}개 선택, ','{n} selected, ').replace('{n}',ids.length):t('선택: ','Selected: ');
        announce('selection',count+host.label(clip)+', '+position(host.frameCount(clip.start))+', '+clipDetails(clip));
      }else{
        const track=host.project.tracks.find(x=>x.id===host.activeTrack);
        if(track)announce('selection',t('활성 트랙: ','Active track: ')+trackState(track));
      }
    });
    let transport='stop';
    F.on('transport',({playing,rate})=>{
      const next=playing?String(rate):'stop';
      if(next===transport)return;
      transport=next;
      const speed=Math.abs(rate)===1?'':' '+Math.abs(rate)+'×';
      if(playing)announce('playback',(rate<0?t('역재생','Reverse playback'):t('재생','Playing'))+speed);
      else setTimeout(()=>{if(!host.playing)announce('playback',t('정지, ','Stopped, ')+position(host.frameCount(host.playhead)));});
    });
    window.addEventListener('cutstudio:language',()=>{silentUntil=performance.now()+400;spoken=null;});

    // Names, roles and states inside the timeline
    F.on('ruler',()=>{chosen=new Set(host.selectedIds());});
    F.on('clipNode',({node:n,clip})=>{
      n.setAttribute('aria-pressed',String(chosen.has(clip.id)));n.setAttribute('aria-description',clipDetails(clip));
    });
    F.on('trackRow',({row,head,track})=>{
      row.setAttribute('role','group');row.setAttribute('aria-label',trackState(track));
      head.querySelector('.tl-track-name')?.setAttribute('aria-pressed',String(track.id===host.activeTrack));
      head.querySelector('.tl-track-name')?.setAttribute('aria-label',trackState(track));
      // The pressed state says on or off, so the name itself must not change with it.
      head.querySelector('.tl-track-mute')?.setAttribute('aria-label',track.name+' '+(track.type==='audio'?t('음소거','Mute'):t('숨기기','Hide')));
    });

    // Panels
    const visible=el=>!!el&&el.isConnected&&el.getClientRects().length>0;
    const pick=(...selectors)=>selectors.map(s=>document.querySelector(s)).find(visible)??null;
    const roots={
      media:()=>pick('.media-panel'),source:()=>pick('[data-panel="source"]','#source-overlay[open]'),
      program:()=>pick('.viewer-panel'),timeline:()=>pick('.timeline-panel'),properties:()=>pick('.properties-panel'),
      effects:()=>pick('[data-panel="effects"]','#fx-stack')
    };
    const entryPoints={
      media:['#asset-list .asset-info','#attach-approved-video'],source:['#source-content video','#source-close'],program:['#playback-toggle'],
      timeline:['.tl-clip.is-selected','.tl-track.is-active .tl-track-name'],properties:[],effects:['#fx-search','input','button']
    };
    const memory=new Map();
    let current=null,last=null;
    function regionOf(el){
      // Effects sit inside the properties panel, so the innermost region wins.
      return ['source','effects','media','program','timeline','properties'].find(id=>roots[id]()?.contains(el))??null;
    }
    function mark(id){
      if(id===current&&roots[id]?.()?.classList.contains('is-focused-panel'))return;
      document.querySelector('.is-focused-panel')?.classList.remove('is-focused-panel');
      current=id;
      if(id)roots[id]()?.classList.add('is-focused-panel');
    }
    function locate(el){
      const clip=el.closest('.tl-clip')?.dataset.clipId,track=el.closest('.tl-track')?.dataset.trackId,marker=el.dataset?.markerId;
      const inTrack=track&&'.tl-track[data-track-id="'+CSS.escape(track)+'"] ';
      return [clip&&'.tl-clip[data-clip-id="'+CSS.escape(clip)+'"]',marker&&'[data-marker-id="'+CSS.escape(marker)+'"]',
        el.id&&'#'+CSS.escape(el.id),el.name&&'[name="'+CSS.escape(el.name)+'"]',inTrack&&el.classList[0]&&inTrack+'.'+CSS.escape(el.classList[0]),inTrack&&inTrack+'.tl-track-name'].filter(Boolean);
    }
    document.addEventListener('focusin',ev=>{
      const id=regionOf(ev.target);
      last=id?{id,element:ev.target,paths:locate(ev.target)}:null;
      if(!id)return;
      memory.set(id,ev.target);mark(id);
    });
    document.addEventListener('pointerdown',ev=>{const id=regionOf(ev.target);if(id)mark(id);},true);
    function focusRoot(root){
      if(!root.hasAttribute('tabindex'))root.tabIndex=-1;
      root.focus({preventScroll:true});
    }
    function enter(id){
      const root=roots[id]();
      if(!root)return false;
      const usable=el=>visible(el)&&root.contains(el)&&!el.disabled&&el!==root;
      const target=[memory.get(id),...entryPoints[id].map(s=>root.querySelector(s))].find(usable);
      if(target)target.focus();
      if(!root.contains(document.activeElement))focusRoot(root);
      mark(id);return true;
    }
    // Drawing the timeline or the properties again removes the focused element from the page.
    function keepFocus(id){
      if(!last||last.id!==id||last.element.isConnected||document.querySelector('dialog[open]'))return;
      if(document.activeElement&&document.activeElement!==document.body)return;
      const root=roots[id]();
      if(!root)return;
      const next=last.paths.map(s=>root.querySelector(s)).find(el=>visible(el)&&!el.disabled);
      if(next)next.focus({preventScroll:true});else focusRoot(root);
    }
    F.on('timeline',()=>keepFocus('timeline'));
    F.on('inspector',()=>{keepFocus('properties');keepFocus('effects');});
    function showSource(){
      const clip=host.project.clips.find(c=>c.id===host.selected),id=clip&&host.sourceOf(clip)?.id;
      const asset=id??host.project.assets.at(0)?.id;
      if(!asset)return false;
      host.openSource(asset);return !!roots.source();
    }
    function showEffects(){
      if(roots.effects())return true;
      const at=host.playhead,visual=host.project.clips.filter(c=>c.kind==='video'||c.kind==='image');
      const clip=visual.find(c=>c.id===host.selected)??visual.find(c=>c.start<=at&&at<c.start+c.duration)??visual[0];
      if(clip&&clip.id!==host.selected)host.select(clip.id);
      return !!roots.effects();
    }
    const closeSource=then=>{
      const dialog=$('source-overlay');
      if(!dialog?.open){then();return;}
      dialog.addEventListener('close',then,{once:true});dialog.close();
    };
    function go(id){
      if(id==='source'){
        if(roots.source()||showSource())return enter('source');
        host.notify(t('소스 모니터에서 열 미디어가 없어요.','There is no media to open in the source monitor.'),true);return false;
      }
      closeSource(()=>{if(id==='effects')showEffects();if(!enter(id))host.notify(t('효과를 볼 영상·이미지 클립이 없어요.','There is no video or image clip with effects to show.'),true);});
      return true;
    }
    function cycle(direction){
      let id=current;
      for(let i=0;i<CYCLE.length;i++){
        id=nextRegion(id,direction);
        if(id==='source'&&!roots.source()&&!host.project.assets.length)continue;
        if(id==='effects'&&!showEffects())continue;
        if(go(id))return;
      }
    }
    // F6 also works inside text fields and inside the source monitor, where commands do not run.
    window.addEventListener('keydown',ev=>{
      if(ev.defaultPrevented||ev.isComposing||ev.keyCode===229||ev.metaKey||ev.ctrlKey||ev.altKey)return;
      const open=[...document.querySelectorAll('dialog[open]')],source=open.length===1&&open[0].id==='source-overlay';
      if(open.length&&!source)return;
      const typing=ev.target instanceof Element&&!!ev.target.closest('input,textarea,select,[contenteditable]');
      const digit=/^Digit([1-7])$/.exec(ev.code??'')?.[1],direct=source&&ev.shiftKey&&!typing&&REGIONS.find(r=>r.digit===Number(digit));
      if(ev.key==='F6'){ev.preventDefault();ev.stopPropagation();cycle(ev.shiftKey?-1:1);}
      else if(direct){ev.preventDefault();ev.stopPropagation();go(direct.id);}
    },true);
    const free=(...keys)=>window.CutStudioShortcuts?.freeKeys?.(...keys)??[];
    F.command({id:'panel.next',ko:'다음 패널로 포커스 이동 (F6)',en:'Focus the next panel (F6)',group:'view',keywords:'panel focus 패널 전환',keys:free('Mod+Shift+>'),run:()=>cycle(1)});
    F.command({id:'panel.previous',ko:'이전 패널로 포커스 이동 (Shift+F6)',en:'Focus the previous panel (Shift+F6)',group:'view',keywords:'panel focus 패널 전환',keys:free('Mod+Shift+<'),run:()=>cycle(-1)});
    for(const r of REGIONS)F.command({id:'panel.'+r.id,ko:r.ko+' 패널로 이동',en:'Go to '+r.en,group:'view',keywords:'panel focus 패널',keys:free('Shift+'+r.digit),run:()=>{go(r.id);}});
    window.CutStudioStatus=Object.freeze({...pure,announce:(text,error=false)=>{if(error){if(level!=='off')speak(urgent,text);}else announce('status',text);},
      focusPanel:go,get panel(){return current;},get level(){return level;},
      setLevel(next){if(!LEVELS.includes(next))return;level=next;try{localStorage.setItem(STORE,next);}catch{}}});
  },900);
})();
