// Track view: height, collapsing and the thumbnail and waveform choice of each track, and
// headers that stay in place. These are view preferences: they are kept per project in
// this browser, outside the project file and its undo history.
(() => {
  'use strict';
  const testing=typeof module==='object'&&module.exports;
  const NOMINAL={compact:34,normal:52,expanded:92},STEPS=Object.keys(NOMINAL),MIN=28,MAX=200,PROJECT_LIMIT=24,TRACK_LIMIT=32;
  const DEFAULTS=Object.freeze({height:'normal',collapsed:false,thumbs:true,wave:true});
  const validHeight=value=>STEPS.includes(value)||Number.isInteger(value)&&value>=MIN&&value<=MAX;

  // Keeps known fields that differ from the default.
  function cleanView(raw){
    const view={};
    if(raw===null||typeof raw!=='object')return view;
    if(validHeight(raw.height)&&raw.height!==DEFAULTS.height)view.height=raw.height;
    for(const key of ['collapsed','thumbs','wave'])if(typeof raw[key]==='boolean'&&raw[key]!==DEFAULTS[key])view[key]=raw[key];
    return view;
  }
  function readPairs(list,limit,read){
    const rows=Array.isArray(list)?list.filter(row=>Array.isArray(row)&&typeof row[0]==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(row[0])):[];
    return new Map(rows.slice(-limit).map(([key,value])=>[key,read(value)]));
  }
  // Stored as [[projectId,[[trackId,view],…]],…]. The project used last comes last.
  function parse(text){
    try{return readPairs(JSON.parse(text),PROJECT_LIMIT,tracks=>readPairs(tracks,TRACK_LIMIT,cleanView));}
    catch{return new Map();}
  }
  const format=prefs=>JSON.stringify([...prefs].map(([projectId,tracks])=>[projectId,[...tracks]]));
  const viewOf=(prefs,projectId,trackId)=>({...DEFAULTS,...prefs.get(projectId)?.get(trackId)});
  function change(prefs,projectId,trackIds,patch){
    const next=new Map(prefs),tracks=new Map(prefs.get(projectId));
    for(const trackId of trackIds){
      const view=cleanView({...viewOf(prefs,projectId,trackId),...patch});
      tracks.delete(trackId);
      if(Object.keys(view).length)tracks.set(trackId,view);
    }
    next.delete(projectId);
    if(tracks.size)next.set(projectId,new Map([...tracks].slice(-TRACK_LIMIT)));
    return new Map([...next].slice(-PROJECT_LIMIT));
  }
  const api=Object.freeze({MIN,MAX,PROJECT_LIMIT,TRACK_LIMIT,parse,format,viewOf,change});
  if(testing){module.exports=api;return;}

  const F=window.CutStudioFeatures,ui=F.ui;
  const KEY='cutStudioTrackView';
  ui.style('track-view',`
#timeline-scroll{scroll-padding:30px 12px 8px calc(var(--track-label) + 8px)}
#timeline .tl-ruler{position:sticky;top:0;z-index:5}
#timeline .tl-ruler .tl-label{padding:0 6px;gap:4px}
#timeline .tl-ruler .tl-label button:first-of-type{margin-left:auto}
#timeline .tl-playhead{z-index:7}
#timeline .tl-playhead.is-behind-labels{visibility:hidden}
#timeline .tl-playhead::before{position:sticky;display:block;left:auto;margin-left:-4px}
.tl-track[data-track-height][data-collapsed=true]{height:22px}
.tl-track[data-track-height][data-collapsed=true] .tl-clip{top:2px;bottom:2px;font-size:9px}
.tl-track[data-track-height] .tl-label{display:grid;align-content:center;gap:2px;padding:0 6px;overflow:hidden;z-index:3;container:track-head/size}
.tl-track.is-active[data-track-height] .tl-label{padding-left:4px}
.tl-head-main,.tl-head-tools{display:flex;align-items:center;gap:3px;min-width:0;height:clamp(16px,40cqh,22px)}
.tl-track .tl-label :is(button,select){min-height:0;height:100%;padding:0 3px;line-height:1;border-radius:4px}
.tl-track .tl-label button svg,.tl-ruler .tl-label button svg,.tl-head-state svg{width:12px;height:12px;flex:none;fill:none;stroke:currentColor;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.tl-ruler .tl-label button{min-height:0;height:20px;padding:0 4px}
.tl-label :is(button,select):focus-visible,.tl-head-resize:focus-visible{outline:2px solid var(--accent);outline-offset:-1px}
.tl-track[data-track-height] .tl-label .tl-track-name{justify-content:flex-start;text-align:start}
.tl-track[data-track-height] .tl-label .tl-head-fold{border-color:transparent;background:transparent;padding:0}
.tl-head-type{flex:none;min-width:15px;padding:1px 3px;border-radius:3px;font:700 9px/1.3 var(--mono);text-align:center;background:#4d3a81;color:#f5eeff}
.tl-track[data-track-type=audio] .tl-head-type{background:#27514a;color:#dff8f1}
.tl-head-state{display:none;gap:2px;color:#ffd47f}
.tl-track .tl-label .tl-head-toggle[aria-pressed=true]{border-color:#6d6890;background:#312c44;color:#efe6ff}
.tl-track .tl-label .tl-head-toggle[aria-pressed=false]{color:#a9adba}
.tl-track .tl-label :is([data-control=lock],[data-control=mute])[aria-pressed=true]{border-color:#c9974a;background:#4a3515;color:#ffd47f}
.tl-track .tl-head-tools .tl-target-toggle{flex:1 1 38px;min-width:0;overflow:hidden}
.tl-track .tl-head-tools .tl-track-height{flex:0 0 32px;width:32px;padding:0;appearance:none;text-align:center;text-align-last:center}
.tl-head-resize{position:absolute;inset:auto 0 0;height:4px;cursor:ns-resize;touch-action:none}
.tl-head-resize:hover{background:#b8a5ff66}
.tl-track[data-muted=true] .tl-clip{opacity:.5}
.tl-track[data-show-wave=false] :is(.cs-clip-wave,.cs-wave-label){display:none}
@container track-head (max-height:35px){.tl-head-tools{display:none}.tl-head-state{display:inline-flex}}
.track-view-all,.track-view-row{display:flex;flex-wrap:wrap;align-items:center;gap:8px 12px}
.track-view-row .tl-target-toggle{padding:4px 8px}
#track-view .feature-body .track-view-row :is(select,input[type=number]){width:auto}
#track-view .feature-body .track-view-row input[type=number]{width:6em}
`);
  const ICONS={
    fold:'M6 9l6 6 6-6',unfold:'M9 6l6 6-6 6',foldAll:'M6 4l6 5 6-5M6 20l6-5 6 5',unfoldAll:'M6 9l6-5 6 5M6 15l6 5 6-5',
    settings:'M4 7h16M4 12h16M4 17h16M9 5v4M15 10v4M8 15v4',
    locked:'M6 11h12v9H6zM9 11V7a3 3 0 0 1 6 0v4',unlocked:'M6 11h12v9H6zM9 11V7a3 3 0 0 1 5.6-1.5',
    seen:'M3 12s3.5-6 9-6 9 6 9 6-3.5 6-9 6-9-6-9-6zM12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5',
    heard:'M4 10v4h4l5 4V6l-5 4zM16 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11',silent:'M4 10v4h4l5 4V6l-5 4zM16 9.5l5 5M21 9.5l-5 5',
    thumbs:'M4 5h16v14H4zM4 15l5-5 4 4 3-3 4 4',wave:'M3 11v2M7 8v8M11 4v16M15 8v8M19 10v4',slash:'M3 3l18 18'
  };
  ICONS.hidden=ICONS.seen+ICONS.slash;ICONS.thumbsOff=ICONS.thumbs+ICONS.slash;ICONS.waveOff=ICONS.wave+ICONS.slash;

  F.register('track-view',host=>{
    const t=host.text,targets=window.CutStudioEditTargets,icon=targets.icon;
    let prefs=new Map(),stored=true;
    function load(){
      try{const text=localStorage.getItem(KEY);if(text!==null)prefs=parse(text);}catch{stored=false;}
    }
    function save(){
      try{localStorage.setItem(KEY,format(prefs));stored=true;}catch{stored=false;}
    }
    load();
    const view=trackId=>viewOf(prefs,host.project.id,trackId);
    const allTracks=()=>host.project.tracks.map(x=>x.id);
    const trackOf=id=>host.project.tracks.find(x=>x.id===id);
    const allCollapsed=()=>allTracks().every(id=>view(id).collapsed);
    // Another tab may have saved its own project, so the stored state is read again first.
    function update(trackIds,patch,focus){
      if(host.dragging)return;
      load();prefs=change(prefs,host.project.id,trackIds,patch);save();
      host.renderTimeline();
      F.emit('trackView',{trackIds});
      focus?.();
    }
    const heights=()=>[['compact',t('좁게','S')],['normal',t('기본','M')],['expanded',t('넓게','L')]];
    const heightNames=()=>[['compact',t('좁게','Small')],['normal',t('기본','Normal')],['expanded',t('넓게','Large')]];

    // ---- Track header --------------------------------------------------------------
    function headButton(kind,path,label,run,pressed){
      const b=ui.button('',run);
      b.className='tl-head-toggle';b.dataset.control=kind;b.title=label;b.setAttribute('aria-label',label);
      if(pressed!==undefined)b.setAttribute('aria-pressed',String(pressed));
      b.append(icon(path));
      return b;
    }
    function toggleLock(trackId){
      const locked=trackOf(trackId).locked===true,selected=host.project.clips.find(c=>c.id===host.selected);
      host.mutate(()=>{trackOf(trackId).locked=!locked;},locked?['트랙 잠금 해제','Unlock track']:['트랙 잠금','Lock track']);
      if(!locked&&selected?.trackId===trackId)host.select(null);
      targets.focusControl(trackId,'lock');
    }
    function showHeight(row,look){
      const custom=Number.isInteger(look.height);
      row.dataset.trackHeight=custom?'custom':look.height;
      row.dataset.collapsed=String(look.collapsed);
      row.style.height=custom&&!look.collapsed?look.height+'px':'';
    }
    function heightSelect(select,head,track,look){
      select.replaceChildren(...heights().map(([value,text])=>{const o=ui.node('option',null,text);o.value=value;return o;}));
      if(Number.isInteger(look.height)){const o=ui.node('option',null,String(look.height));o.value='custom';select.append(o);}
      select.value=Number.isInteger(look.height)?'custom':look.height;
      select.dataset.control='height';
      select.title=t('트랙 높이. 이 프로젝트의 보기 설정으로 이 브라우저에 저장돼요.','Track height. Saved in this browser as a view setting of this project.');
      head.addEventListener('change',ev=>{
        if(ev.target!==select)return;
        ev.stopPropagation();
        update([track.id],{height:select.value,collapsed:false},()=>targets.focusControl(track.id,'height'));
      },true);
    }
    function resizeGrip(row,track,look){
      const grip=ui.node('div','tl-head-resize'),focus=()=>targets.focusControl(track.id,'resize');
      grip.dataset.control='resize';grip.tabIndex=0;
      grip.setAttribute('role','separator');grip.setAttribute('aria-orientation','horizontal');
      grip.setAttribute('aria-label',track.name+' · '+t('높이 조절 (위아래 화살표)','Height (up and down arrows)'));
      grip.setAttribute('aria-valuemin',MIN);grip.setAttribute('aria-valuemax',MAX);
      // Reading the size of every row while the timeline is being built would be slow.
      grip.setAttribute('aria-valuenow',look.height>0?look.height:NOMINAL[look.height]);
      grip.addEventListener('focus',()=>grip.setAttribute('aria-valuenow',host.limit(row.offsetHeight,MIN,MAX)));
      grip.title=t('끌어서 높이 조절 · 두 번 눌러 기본 높이','Drag to change the height, double-click for the normal height');
      const resize=height=>update([track.id],{height:host.limit(height,MIN,MAX),collapsed:false},focus);
      grip.addEventListener('dblclick',()=>update([track.id],{height:'normal',collapsed:false},focus));
      grip.addEventListener('keydown',ev=>{
        const to={ArrowUp:row.offsetHeight-4,ArrowDown:row.offsetHeight+4,Home:MIN,End:MAX}[ev.key];
        if(to===undefined)return;
        ev.preventDefault();ev.stopPropagation();resize(to);
      });
      grip.addEventListener('pointerdown',ev=>{
        if(ev.button!==0||host.dragging)return;
        ev.preventDefault();ev.stopPropagation();grip.focus();grip.setPointerCapture(ev.pointerId);
        const from=row.offsetHeight;let height=from;
        const move=e=>{height=host.limit(Math.round(from+e.clientY-ev.clientY),MIN,MAX);row.style.height=height+'px';};
        const end=e=>{
          for(const type of ['pointerup','pointercancel'])grip.removeEventListener(type,end);
          grip.removeEventListener('pointermove',move);
          if(e.type==='pointerup'&&height!==from)resize(height);else showHeight(row,view(track.id));
        };
        grip.addEventListener('pointermove',move);
        for(const type of ['pointerup','pointercancel'])grip.addEventListener(type,end);
      });
      return grip;
    }
    // Compact rows have no room for the second line, so they show what is not normal.
    function stateBadge(track){
      const badge=ui.node('span','tl-head-state'),rows=[];
      if(track.editOff)rows.push(['editOff',t('편집 꺼짐','editing off')]);
      if(track.insertTarget)rows.push(['target',t('소스 대상','source target')]);
      badge.append(...rows.map(([name])=>icon(targets.ICONS[name])));
      badge.title=rows.map(row=>row[1]).join(' · ');
      if(rows.length){badge.setAttribute('role','img');badge.setAttribute('aria-label',badge.title);}
      return badge;
    }
    function typeChip(track){
      const audio=track.type==='audio',caption=track.role==='caption',chip=ui.node('span','tl-head-type',audio?'A':caption?'T':'V');
      chip.title=audio?t('오디오 트랙','Audio track'):caption?t('자막 트랙','Caption track'):t('영상 트랙','Video track');
      chip.setAttribute('role','img');chip.setAttribute('aria-label',chip.title);
      return chip;
    }
    F.on('trackRow',({row,head,track})=>{
      const look=view(track.id),name=head.querySelector('.tl-track-name'),mute=head.querySelector('.tl-track-mute'),select=head.querySelector('.tl-track-height');
      const audio=track.type==='audio',main=ui.node('div','tl-head-main'),tools=ui.node('div','tl-head-tools');
      const toggle=(key,label,path)=>headButton(key,path+(look[key]?'':ICONS.slash),track.name+' · '+label+' · '+(look[key]?t('켜짐','on'):t('꺼짐','off')),()=>update([track.id],{[key]:!look[key]},()=>targets.focusControl(track.id,key)),look[key]);
      showHeight(row,look);
      row.dataset.muted=String(track.muted===true);
      row.dataset.showThumbs=String(!audio&&look.thumbs&&!look.collapsed);
      row.dataset.showWave=String(look.wave&&!look.collapsed);

      const fold=headButton('collapse',look.collapsed?ICONS.unfold:ICONS.fold,track.name+' · '+(look.collapsed?t('펼치기','Expand'):t('접기','Collapse'))+' '+t('(Shift: 모든 트랙)','(Shift: all tracks)'),
        ev=>update(ev.shiftKey?allTracks():[track.id],{collapsed:!look.collapsed},()=>targets.focusControl(track.id,'collapse')));
      fold.classList.add('tl-head-fold');fold.setAttribute('aria-expanded',String(!look.collapsed));
      const lock=headButton('lock',track.locked?ICONS.locked:ICONS.unlocked,track.name+' · '+(track.locked?t('잠김. 눌러서 잠금 해제','Locked. Press to unlock'):t('잠그기','Lock')),()=>toggleLock(track.id),track.locked===true);
      mute.dataset.control='mute';
      mute.title=audio?(track.muted?t('음소거됨. 눌러서 소리 켜기','Muted. Press to unmute'):t('음소거','Mute')):(track.muted?t('숨김. 눌러서 보이기','Hidden. Press to show'):t('숨기기','Hide'));
      mute.setAttribute('aria-label',track.name+' · '+mute.title);
      mute.replaceChildren(icon(audio?(track.muted?ICONS.silent:ICONS.heard):(track.muted?ICONS.hidden:ICONS.seen)));
      mute.addEventListener('click',()=>targets.focusControl(track.id,'mute'));

      main.append(fold,typeChip(track),name,stateBadge(track),lock,mute);
      if(!audio)tools.append(toggle('thumbs',t('썸네일','Thumbnails'),ICONS.thumbs));
      tools.append(toggle('wave',t('파형','Waveform'),ICONS.wave));
      if(select){heightSelect(select,head,track,look);tools.append(select);}
      head.append(main,tools,resizeGrip(row,track,look));
    },10);

    // ---- Ruler corner and playhead -------------------------------------------------
    const focusCorner=kind=>document.querySelector('.tl-ruler [data-control="'+kind+'"]')?.focus({preventScroll:true});
    F.on('ruler',({line})=>{
      const folded=allCollapsed();
      line.parentElement.querySelector('.tl-label').append(
        headButton('collapse-all',folded?ICONS.unfoldAll:ICONS.foldAll,folded?t('모든 트랙 펼치기','Expand all tracks'):t('모든 트랙 접기','Collapse all tracks'),()=>update(allTracks(),{collapsed:!folded},()=>focusCorner('collapse-all'))),
        headButton('track-view',ICONS.settings,t('트랙 보기…','Track view…'),()=>dialog.open()));
    });
    const scroller=host.$('timeline-scroll');
    let playhead=null,scrolled=scroller.scrollLeft;
    const hidePlayhead=()=>playhead?.classList.toggle('is-behind-labels',host.playhead*host.zoom<scrolled-1);
    scroller.addEventListener('scroll',()=>{scrolled=scroller.scrollLeft;hidePlayhead();},{passive:true});
    F.on('timeline',({root})=>{playhead=root.querySelector('.tl-playhead');scrolled=scroller.scrollLeft;hidePlayhead();});
    F.on('time',hidePlayhead);

    // ---- Dialog for one track or all tracks ----------------------------------------
    function build(body,dialog){
      const ids=allTracks();
      // Keeps the keyboard on the control that was used when the list is drawn again.
      const redraw=key=>{
        dialog.refresh();
        [...body.querySelectorAll('[data-key]')].find(n=>n.dataset.key===key)?.focus();
        dialog.say(stored?'':t('이 브라우저에 저장할 수 없어서 창을 닫을 때까지만 유지돼요.','This browser cannot store the settings, so they last until the window closes.'),!stored);
      };
      const set=(trackIds,patch,key)=>update(trackIds,patch,()=>redraw(key));
      const keyed=(node,key)=>{node.dataset.key=key;return node;};
      const box=(text,value,run,key)=>{
        const input=keyed(ui.input('checkbox',value),key);
        input.addEventListener('change',()=>run(input.checked));
        return ui.field(text,input,{inline:true});
      };
      body.append(ui.node('p',null,t('높이, 접기, 썸네일, 파형은 보기 설정이에요. 프로젝트별로 이 브라우저에 저장하고 실행 취소에는 넣지 않아요. ‘편집’과 ‘대상’은 프로젝트에 저장돼요.','Height, collapsing, thumbnails and waveforms are view settings. They are stored in this browser for each project and are not part of undo. "Edit" and "Src" are saved in the project.')));

      const all=ui.node('fieldset'),row=ui.node('div','track-view-all'),height=keyed(ui.select([['',t('높이 고르기','Choose a height')],...heightNames()],''),'all-height');
      height.addEventListener('change',()=>{if(height.value)set(ids,{height:height.value,collapsed:false},'all-height');});
      const every=key=>ids.every(id=>view(id)[key]);
      row.append(ui.field(t('모든 트랙 높이','Height of all tracks'),height,{inline:true}),
        box(t('모두 접기','Collapse all'),every('collapsed'),on=>set(ids,{collapsed:on},'all-collapsed'),'all-collapsed'),
        box(t('썸네일 모두 켜기','All thumbnails'),every('thumbs'),on=>set(ids,{thumbs:on},'all-thumbs'),'all-thumbs'),
        box(t('파형 모두 켜기','All waveforms'),every('wave'),on=>set(ids,{wave:on},'all-wave'),'all-wave'),
        keyed(ui.button(t('모두 기본값으로','Reset all'),()=>set(ids,DEFAULTS,'all-reset')),'all-reset'));
      all.append(ui.node('legend',null,t('모든 트랙','All tracks')),row);body.append(all);

      const list=ui.node('ul');
      for(const track of [...host.project.tracks].reverse()){
        const look=view(track.id),item=ui.node('li','track-view-row'),name=ui.node('span','grow',track.name+(track.locked?' ('+t('잠김','locked')+')':'')+(track.muted?' ('+(track.type==='audio'?t('음소거','muted'):t('숨김','hidden'))+')':''));
        const key=kind=>track.id+':'+kind,step=keyed(ui.select([...heightNames(),...(Number.isInteger(look.height)?[['custom',t('직접 조절','Custom')]]:[])],Number.isInteger(look.height)?'custom':look.height),key('height'));
        const pixels=keyed(ui.input('number',Number.isInteger(look.height)?look.height:'',{min:MIN,max:MAX,step:1,placeholder:MIN+'–'+MAX}),key('pixels'));
        step.setAttribute('aria-label',track.name+' · '+t('높이','Height'));pixels.setAttribute('aria-label',track.name+' · '+t('높이 (픽셀)','Height (pixels)'));
        step.addEventListener('change',()=>set([track.id],{height:step.value,collapsed:false},key('height')));
        pixels.addEventListener('change',()=>{
          if(validHeight(pixels.valueAsNumber))set([track.id],{height:pixels.valueAsNumber,collapsed:false},key('pixels'));
          else dialog.say(t('높이는 '+MIN+'~'+MAX+' 픽셀 사이의 정수로 적으세요.','Enter a whole height from '+MIN+' to '+MAX+' pixels.'),true);
        });
        item.append(typeChip(track),name,box(t('접기','Collapse'),look.collapsed,on=>set([track.id],{collapsed:on},key('collapsed')),key('collapsed')),step,pixels);
        if(track.type!=='audio')item.append(box(t('썸네일','Thumbnails'),look.thumbs,on=>set([track.id],{thumbs:on},key('thumbs')),key('thumbs')));
        item.append(box(t('파형','Waveform'),look.wave,on=>set([track.id],{wave:on},key('wave')),key('wave')),
          ...['edit','target'].map(kind=>keyed(targets.button(track,kind,()=>redraw(key(kind))),key(kind))));
        list.append(item);
      }
      body.append(list);
    }
    const dialog=ui.dialog({id:'track-view',ko:'트랙 보기',en:'Track view',wide:true,build});

    window.CutStudioTrackView=Object.freeze({...api,get:view,set:(trackIds,patch)=>update(trackIds,patch)});
    F.command({id:'track-view.open',ko:'트랙 보기…',en:'Track view…',group:'timeline',keywords:'height collapse 높이 접기 썸네일 파형',run:dialog.open});
    F.command({id:'track-view.collapse-all',ko:'모든 트랙 접기',en:'Collapse all tracks',group:'timeline',keywords:'fold height 접기',enabled:()=>!allCollapsed(),run:()=>update(allTracks(),{collapsed:true})});
    F.command({id:'track-view.expand-all',ko:'모든 트랙 펼치기',en:'Expand all tracks',group:'timeline',keywords:'unfold height 펼치기',enabled:()=>allTracks().some(id=>view(id).collapsed),run:()=>update(allTracks(),{collapsed:false})});
  });
})();
