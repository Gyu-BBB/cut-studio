// Transport: steps of N frames, jumps to cuts and markers, a loop zone, what the view does
// while playing, where the playhead rests after a stop, and the zoom bar under the timeline.
// These are view settings of this Mac: they live in localStorage, never in the project.
(() => {
  'use strict';
  const DEFAULTS=Object.freeze({step:5,afterStop:'stay',follow:'page'});
  const FOLLOW=Object.freeze(['off','page','center']),MAX_STEP=250,MAX_ZONES=50;
  const clamp=(n,lo,hi)=>Math.min(hi,Math.max(lo,n));
  function settingsFrom(raw){
    const v=raw&&typeof raw==='object'?raw:{};
    return {step:Number.isInteger(v.step)&&v.step>=1&&v.step<=MAX_STEP?v.step:DEFAULTS.step,
      afterStop:v.afterStop==='return'?'return':'stay',follow:FOLLOW.includes(v.follow)?v.follow:DEFAULTS.follow};
  }
  // Every clip edge as a whole frame, on one track or on all of them.
  function cutFrames(project,trackId=null){
    const at=t=>Math.floor(t*project.fps+.5+1e-8),found=new Set();
    for(const c of project.clips)if(trackId===null||c.trackId===trackId){found.add(at(c.start));found.add(at(c.start+c.duration));}
    return [...found].sort((a,b)=>a-b);
  }
  const markerFrames=project=>[...new Set((project.markers??[]).map(m=>Math.floor(m.time*project.fps+.5+1e-8)))].sort((a,b)=>a-b);
  const neighbour=(frames,at,direction)=>(direction<0?frames.filter(f=>f<at).at(-1):frames.find(f=>f>at))??null;
  // A stored zone in frames, or null. `out` is the first frame after the zone.
  function zoneFrom(raw,limit){
    if(!raw||!Number.isInteger(raw.in)||!Number.isInteger(raw.out)||raw.in<0||raw.out<=raw.in||raw.out>limit)return null;
    return {in:raw.in,out:raw.out,on:raw.on===true};
  }
  // The part of the zone that has something to play.
  function playableZone(zone,endFrame){
    if(!zone?.on||zone.in>=endFrame)return null;
    return {in:zone.in,out:Math.min(zone.out,endFrame)};
  }
  // Where playback continues at a zone edge. The next check comes only one display refresh
  // later, so the turn happens up to one frame early instead of sounding past the edge.
  function loopAdvance({next,rate,elapsed},zone,fps){
    if(!zone)return null;
    const start=zone.in/fps,end=zone.out/fps,ahead=Math.abs(rate)*clamp(elapsed,0,.1);
    const guard=Math.min(ahead,Math.abs(rate)/fps,(end-start)/2);
    if(rate>0&&(next>=end-guard||next<start-1e-6))return {position:start,playing:true,restart:true};
    if(rate<0&&(next<=start+guard||next>=end))return {position:end-1/fps,playing:true,restart:true};
    return null;
  }
  // The new horizontal scroll that keeps the playhead visible, or null to leave the view alone.
  // x is the playhead position in the scrolled content; the track names cover `header` pixels.
  function followScroll({mode,x,scroll,view,header,max,rate=0}){
    const width=view-header;
    if(width<=0||mode==='off')return null;
    let target=x-header-width/2;
    if(mode==='page'){
      if(x>=scroll+header&&x<=scroll+view-2)return null;
      if(rate)target=x-header-width*(rate>0?.08:.92);
    }
    target=clamp(Math.round(target),0,Math.max(0,max));
    return Math.abs(target-scroll)<1?null:target;
  }
  // Zoom bar: the visible part of the whole range as fractions, and the way back.
  function barFromView({scroll,view,header,zoom,extent}){
    const total=extent*zoom;
    if(!(total>0))return {from:0,to:1};
    return {from:clamp(scroll/total,0,1),to:clamp((scroll+view-header)/total,0,1)};
  }
  function viewFromBar({from,to},{view,header,extent}){
    const width=Math.max(1,view-header),seconds=Math.max((to-from)*extent,width/200);
    const zoom=clamp(Math.floor(width/seconds*100)/100,.05,200);
    return {zoom,scroll:Math.max(0,from*extent*zoom)};
  }
  const pure={DEFAULTS,FOLLOW,MAX_STEP,settingsFrom,cutFrames,markerFrames,neighbour,zoneFrom,playableZone,loopAdvance,followScroll,barFromView,viewFromBar};
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze(pure);return;}

  const F=window.CutStudioFeatures,STORE='cutStudioTransport-v1',ZONES='cutStudioLoopZones-v1';
  const read=key=>{try{return JSON.parse(localStorage.getItem(key));}catch{return null;}};
  const write=(key,value)=>{try{localStorage.setItem(key,JSON.stringify(value));}catch{}};
  F.register('transport-nav',host=>{
    const {node,button,field,select,input}=F.ui,t=host.text;
    const scroll=host.$('timeline-scroll');
    const free=(...keys)=>window.CutStudioShortcuts?.freeKeys?.(...keys)??[];
    let settings=settingsFrom(read(STORE));
    const stored=read(ZONES),zones=stored&&typeof stored==='object'&&!Array.isArray(stored)?stored:{};
    const fps=()=>host.project.fps,at=()=>host.frameCount(host.playhead);
    const endFrame=()=>host.frameCount(host.duration());
    const label=frame=>window.CutStudioRuler?.label(frame)??host.timecode(frame/fps());
    F.ui.style('transport-nav',`
.transport-nav{flex:none;display:flex;align-items:center;gap:4px;overflow:auto hidden;scrollbar-width:thin;padding:4px 10px;border-top:1px solid #2c2f37;background:#1a1c23}
.transport-nav button{flex:none;min-height:24px;min-width:24px;padding:2px 7px;font-size:10.5px}
.transport-nav button[aria-pressed=true]{border-color:#c5aeff;background:#3a2f58;box-shadow:inset 0 -2px 0 #c5aeff}
.tl-loop-zone{position:absolute;top:0;height:9px;background:#8fd6a5;opacity:.85;border-inline:2px solid #d9ffe5}
.tl-loop-zone:not(.is-on){background:transparent;border:1px dashed #8fd6a5}
.tl-loop-zone button{position:absolute;top:-1px;width:12px;height:24px;min-height:0;min-width:0;padding:0;border:0;border-radius:2px;background:#8fd6a5;cursor:ew-resize;touch-action:none;clip-path:polygon(0 0,100% 0,100% 45%,50% 60%,0 45%)}
.tl-loop-zone button:focus-visible{clip-path:none}
.tl-loop-zone .is-in{left:-6px}.tl-loop-zone .is-out{right:-6px}
.timeline-panel{display:flex;flex-direction:column}.timeline-panel>*{flex:none}.timeline-panel>.timeline-toolbar{min-height:40px}.timeline-panel>#timeline-scroll{flex:1 1 0}
.zoom-bar{position:relative;height:24px;margin:0 8px 0 136px;touch-action:none}
.zoom-bar::before{content:"";position:absolute;inset:9px 0;border-radius:4px;background:#2b2e37}
.zoom-bar-view{position:absolute;top:5px;height:14px;min-width:26px;border:1px solid #9d8fd0;border-radius:7px;background:#4a4368;cursor:grab}
.zoom-bar-view i{position:absolute;top:0;bottom:0;width:10px;cursor:ew-resize}
.zoom-bar-view i::after{content:"";position:absolute;top:3px;bottom:3px;left:4px;width:2px;background:#d9ccff}
.zoom-bar-view i:first-child{left:0}.zoom-bar-view i:last-child{right:0}`);

    // Moving
    const refuse=(ko,en)=>host.notify(t(ko,en),true);
    function goTo(frame){host.stop();host.setTime(frame/fps());reveal();}
    const step=count=>goTo(clamp(at()+count,0,1800*fps()));
    function jumpCut(direction,all=false){
      const track=host.project.tracks.find(x=>x.id===host.activeTrack);
      if(!all&&!track){refuse('활성 트랙을 먼저 선택하세요.','Choose an active track first.');return;}
      const found=neighbour(cutFrames(host.project,all?null:track.id),at(),direction);
      if(found===null){
        if(direction<0)refuse('이전 컷이 없어요.','There is no previous cut.');else refuse('다음 컷이 없어요.','There is no next cut.');
        return;
      }
      goTo(found);
    }
    function jumpMarker(direction){
      const found=neighbour(markerFrames(host.project),at(),direction);
      if(found===null){
        if(direction<0)refuse('이전 마커가 없어요.','There is no previous marker.');else refuse('다음 마커가 없어요.','There is no next marker.');
        return;
      }
      goTo(found);
    }

    // Loop zone, one per project
    const zone=()=>zoneFrom(zones[host.project.id],1800*fps());
    function setZone(next){
      const id=host.project.id;
      delete zones[id];
      if(next)zones[id]={in:next.in,out:next.out,on:next.on===true};
      for(const old of Object.keys(zones).slice(0,-MAX_ZONES))delete zones[old];
      write(ZONES,zones);drawZone();refresh();
      if(host.playing)enterZone();
    }
    function edge(name,frame=at()){
      const old=zone(),last=endFrame(),next={in:old?.in??0,out:old?.out??Math.max(last,frame+1),on:old?.on??true};
      next[name]=frame;
      if(next.out<=next.in){
        if(name==='in')next.out=Math.max(last,frame+1);else next.in=0;
      }
      if(next.out<=next.in){refuse('반복 구간의 끝은 시작보다 뒤여야 해요.','The loop end must come after its start.');return;}
      setZone(next);
      host.notify(t('반복 구간: {0}–{1}','Loop zone: {0}–{1}'),false,label(next.in),label(next.out));
    }
    function zoneFromSelection(){
      const ids=new Set(host.selectedIds()),clips=host.project.clips.filter(c=>ids.has(c.id));
      if(!clips.length){refuse('반복할 클립을 먼저 선택하세요.','Select the clips to loop first.');return;}
      setZone({in:host.frameCount(Math.min(...clips.map(c=>c.start))),out:host.frameCount(Math.max(...clips.map(c=>c.start+c.duration))),on:true});
    }
    function zoneFromRange(){
      if(!host.rangeOk()){refuse('마커·구간에서 구간 시작과 끝을 먼저 지정하세요.','Set the range in and out under Markers and range first.');return;}
      const range=host.project.exportRange;setZone({in:host.frameCount(range.in),out:host.frameCount(range.out),on:true});
    }
    function toggleLoop(){
      const old=zone();
      if(!old){
        if(!endFrame()){refuse('타임라인에 클립을 먼저 추가하세요.','Add a clip to the timeline first.');return;}
        setZone({in:0,out:endFrame(),on:true});return;
      }
      setZone({...old,on:!old.on});
    }
    function playZone(){
      const old=zone();
      if(!old||old.in>=endFrame()){refuse('재생할 내용이 있는 반복 구간을 먼저 지정하세요.','Set a loop zone that contains clips first.');return;}
      if(!old.on)setZone({...old,on:true});
      host.stop();host.setTime(old.in/fps());host.startTransport(1);
    }
    // Playback that begins outside an active zone starts at the zone instead.
    function enterZone(){
      const active=playableZone(zone(),endFrame()),now=at();
      if(active&&(now<active.in||now>=active.out))host.setTime((host.transportRate<0?active.out-1:active.in)/fps());
    }
    let lastTick=0;
    F.addFilter('advance',(value,{next,rate})=>{
      const now=performance.now(),elapsed=lastTick?(now-lastTick)/1000:1/60;lastTick=now;
      return loopAdvance({next,rate,elapsed},playableZone(zone(),endFrame()),fps())??undefined;
    });
    let band=null,ruler=null;
    F.on('ruler',({line,zoom})=>{ruler={line,zoom};band=null;drawZone();});
    function drawZone(){
      const z=zone();
      if(!ruler?.line)return;
      if(!z){band?.remove();band=null;return;}
      if(!band){
        band=node('span','tl-loop-zone');band.append(handle('in'),handle('out'));ruler.line.append(band);
      }
      band.classList.toggle('is-on',z.on);place(z);
    }
    function place(z){
      const px=ruler.zoom/fps();
      band.style.left=z.in*px+'px';band.style.width=(z.out-z.in)*px+'px';
      band.title=t('반복 구간 ','Loop zone ')+label(z.in)+'–'+label(z.out)+(z.on?t(' (켜짐)',' (on)'):t(' (꺼짐)',' (off)'));
      for(const [name,b] of [['in',band.firstChild],['out',band.lastChild]]){
        b.setAttribute('aria-label',name==='in'?t('반복 시작','Loop start'):t('반복 끝','Loop end'));
        b.setAttribute('aria-valuemin','0');b.setAttribute('aria-valuemax',String(1800*fps()));
        b.setAttribute('aria-valuenow',String(z[name]));b.setAttribute('aria-valuetext',label(z[name]));
      }
    }
    const moved=(z,name,frame)=>name==='in'?{...z,in:clamp(frame,0,z.out-1)}:{...z,out:clamp(frame,z.in+1,1800*fps())};
    function handle(name){
      const b=button('',()=>{});b.className='is-'+name;b.setAttribute('role','slider');
      b.addEventListener('pointerdown',ev=>{
        if(ev.button!==0)return;
        ev.preventDefault();ev.stopPropagation();b.focus();b.setPointerCapture(ev.pointerId);
        const line=ruler.line;let next=zone();
        const move=e=>{next=moved(next,name,host.frameCount(host.cutAt(e,line)));if(band)place(next);};
        const end=e=>{
          b.removeEventListener('pointermove',move);b.removeEventListener('pointerup',end);b.removeEventListener('pointercancel',end);
          if(e.type==='pointerup')setZone(next);else drawZone();
        };
        b.addEventListener('pointermove',move);b.addEventListener('pointerup',end);b.addEventListener('pointercancel',end);
      });
      b.addEventListener('keydown',ev=>{
        const direction={ArrowLeft:-1,ArrowRight:1}[ev.key];
        if(!direction||ev.metaKey||ev.ctrlKey||ev.altKey)return;
        ev.preventDefault();ev.stopPropagation();setZone(moved(zone(),name,zone()[name]+direction*(ev.shiftKey?settings.step:1)));
      });
      return b;
    }

    // Stop position and view
    let view={left:0,width:0,max:0},held=false,pressed=false,quiet=0,started=null,wasPlaying=false,lastTime=null;
    const measure=()=>{if(scroll)view={left:scroll.scrollLeft,width:scroll.clientWidth,max:scroll.scrollWidth-scroll.clientWidth};};
    function follow(mode,time,rate=0){
      const target=followScroll({mode,x:host.HEADER+time*host.zoom,scroll:view.left,view:view.width,header:host.HEADER,max:view.max,rate});
      if(target===null||!scroll)return;
      view.left=target;scroll.scrollLeft=target;
    }
    function reveal(){held=false;measure();follow(settings.follow==='center'?'center':'page',host.playhead);}
    F.on('time',({time,playing})=>{
      // Edits redraw the timeline without moving the playhead; the view must stay put then.
      if(time===lastTime)return;
      lastTime=time;
      if(!held&&!pressed)follow(settings.follow,time,playing?host.transportRate:0);
    });
    F.on('timeline',()=>{quiet=performance.now()+150;measure();drawBar();});
    scroll?.addEventListener('scroll',()=>{
      const expected=view.left;
      measure();drawBar();
      // Whoever scrolls during playback keeps that view until playback starts again.
      if(host.playing&&performance.now()>quiet&&Math.abs(view.left-expected)>2)held=true;
    },{passive:true});
    scroll?.addEventListener('pointerdown',()=>{pressed=true;},true);
    for(const name of ['pointerup','pointercancel','blur'])window.addEventListener(name,()=>{
      if(!pressed)return;
      pressed=false;if(settings.follow==='center'&&!host.playing&&!host.dragging)follow('center',host.playhead);
    });
    F.on('transport',({playing})=>{
      if(playing&&!wasPlaying){
        started={time:host.playhead,project:host.project.id};held=false;lastTick=0;
        wasPlaying=true;enterZone();
      }else if(!playing&&wasPlaying){
        wasPlaying=false;
        const from=started,revision=host.revision,rest=host.playhead;
        // Other actions stop playback first and then move the playhead themselves.
        if(settings.afterStop==='return'&&from?.project===host.project.id)queueMicrotask(()=>{
          if(host.playing||host.playhead!==rest||host.revision!==revision||host.project.id!==from.project)return;
          host.setTime(from.time);if(settings.follow!=='off')reveal();
        });
      }
      refresh();
    });

    // Zoom bar
    const bar=node('div','zoom-bar'),thumb=node('div','zoom-bar-view');bar.id='timeline-zoom-bar';
    thumb.tabIndex=0;thumb.setAttribute('role','scrollbar');thumb.setAttribute('aria-controls','timeline-scroll');thumb.setAttribute('aria-orientation','horizontal');
    thumb.setAttribute('aria-valuemin','0');thumb.setAttribute('aria-valuemax','100');
    thumb.append(node('i'),node('i'));bar.append(thumb);scroll?.after(bar);
    const extent=()=>host.desiredExtent();
    function drawBar(){
      const range=barFromView({scroll:view.left,view:view.width,header:host.HEADER,zoom:host.zoom,extent:extent()});
      thumb.style.left=range.from*100+'%';thumb.style.width=(range.to-range.from)*100+'%';
      const room=1-(range.to-range.from);
      thumb.setAttribute('aria-valuenow',String(room>0?Math.round(range.from/room*100):0));
      thumb.setAttribute('aria-valuetext',label(host.frameCount(range.from*extent()))+'–'+label(host.frameCount(range.to*extent())));
      return range;
    }
    function applyBar(range,whole){
      if(!scroll||host.dragging)return;
      const next=viewFromBar(range,{view:view.width,header:host.HEADER,extent:whole});
      if(next.zoom!==host.zoom)host.zoomAround(next.zoom);
      scroll.scrollLeft=next.scroll;
    }
    thumb.addEventListener('pointerdown',ev=>{
      if(ev.button!==0)return;
      ev.preventDefault();thumb.focus();thumb.setPointerCapture(ev.pointerId);measure();
      const range=drawBar(),whole=extent(),zoom=host.zoom,x=ev.clientX,width=bar.clientWidth||1,part=[...thumb.children].indexOf(ev.target);
      const move=e=>{
        const d=(e.clientX-x)/width;
        if(part<0){scroll.scrollLeft=clamp(range.from+d,0,1)*whole*zoom;return;}
        applyBar(part===0?{from:clamp(range.from+d,0,range.to-.002),to:range.to}:{from:range.from,to:clamp(range.to+d,range.from+.002,1)},whole);
      };
      const end=()=>{thumb.removeEventListener('pointermove',move);thumb.removeEventListener('pointerup',end);thumb.removeEventListener('pointercancel',end);};
      thumb.addEventListener('pointermove',move);thumb.addEventListener('pointerup',end);thumb.addEventListener('pointercancel',end);
    });
    thumb.addEventListener('dblclick',()=>host.fitTimeline(false));
    thumb.addEventListener('keydown',ev=>{
      if(ev.metaKey||ev.ctrlKey||ev.altKey||!scroll)return;
      const page={ArrowLeft:-.1,ArrowRight:.1,PageUp:-1,PageDown:1}[ev.key],grow={ArrowUp:1.25,ArrowDown:1/1.25}[ev.key];
      if(page)scroll.scrollLeft+=page*(view.width-host.HEADER);
      else if(grow)host.zoomAround(host.zoom*grow);
      else if(ev.key==='Home')scroll.scrollLeft=0;
      else if(ev.key==='End')scroll.scrollLeft=scroll.scrollWidth;
      else return;
      ev.preventDefault();ev.stopPropagation();
    });
    if(scroll&&window.ResizeObserver)new ResizeObserver(()=>{measure();drawBar();}).observe(scroll);

    // Buttons, settings and commands
    const strip=node('div','transport-nav');strip.setAttribute('role','group');
    const rows=[
      ['previousCut',()=>jumpCut(-1),['◀ 컷','◀ Cut'],['활성 트랙의 이전 컷으로','Previous cut on the active track']],
      ['nextCut',()=>jumpCut(1),['컷 ▶','Cut ▶'],['활성 트랙의 다음 컷으로','Next cut on the active track']],
      ['back',()=>step(-settings.step),null,null],['ahead',()=>step(settings.step),null,null],
      ['previousMarker',()=>jumpMarker(-1),['◀ 마커','◀ Marker'],['이전 마커로','Previous marker']],
      ['nextMarker',()=>jumpMarker(1),['마커 ▶','Marker ▶'],['다음 마커로','Next marker']],
      ['loop',toggleLoop,null,['반복 구간 켜기 또는 끄기','Turn the loop zone on or off']],
      ['loopIn',()=>edge('in'),['반복 시작','Loop in'],['현재 위치를 반복 시작으로','Set the loop start at the playhead']],
      ['loopOut',()=>edge('out'),['반복 끝','Loop out'],['현재 위치를 반복 끝으로','Set the loop end at the playhead']],
      ['options',()=>panel.open(),['재생 설정','Playback options'],['재생과 이동 설정','Playback and navigation options']]
    ];
    const buttons=Object.fromEntries(rows.map(([id,run])=>{const b=button('',run);b.dataset.transport=id;strip.append(b);return [id,b];}));
    document.querySelector('.viewer-panel>.transport')?.after(strip);
    function refresh(){
      for(const [id,,text,title] of rows){
        const b=buttons[id];
        if(text)b.textContent=t(...text);
        if(title){b.title=t(...title);b.setAttribute('aria-label',b.title);}
      }
      const n=settings.step;
      buttons.back.textContent='−'+n+'f';buttons.ahead.textContent='+'+n+'f';
      for(const [b,ko,en] of [[buttons.back,n+'프레임 뒤로','Back '+n+' frames'],[buttons.ahead,n+'프레임 앞으로','Forward '+n+' frames']]){b.title=t(ko,en);b.setAttribute('aria-label',b.title);}
      const z=zone();
      buttons.loop.textContent=z?.on?t('반복 켜짐','Loop on'):t('반복 꺼짐','Loop off');buttons.loop.setAttribute('aria-pressed',String(z?.on===true));
      if(z)buttons.loop.title+=' · '+label(z.in)+'–'+label(z.out);
      strip.setAttribute('aria-label',t('재생 위치 이동과 반복','Playhead navigation and loop'));
      thumb.setAttribute('aria-label',t('타임라인에 보이는 범위','Visible timeline range'));
      thumb.title=t('끌어서 이동, 양 끝을 끌어서 확대·축소, 두 번 눌러 전체 맞춤','Drag to scroll, drag an end to zoom, double-click to fit the project');
    }
    function change(patch){settings=settingsFrom({...settings,...patch});write(STORE,settings);refresh();}
    const panel=F.ui.dialog({id:'transport-options',ko:'재생과 이동 설정',en:'Playback and navigation options',build(body,ui){
      const count=input('number',settings.step,{min:1,max:MAX_STEP,step:1});
      count.addEventListener('change',()=>{
        const value=Number(count.value);
        if(!Number.isInteger(value)||value<1||value>MAX_STEP){ui.say(t('1~250 사이의 정수를 입력하세요.','Enter a whole number from 1 to 250.'),true);count.value=settings.step;return;}
        change({step:value});ui.say(t('저장했어요.','Saved.'));
      });
      const rest=select([['stay',t('멈춘 자리에 두기','Stay where playback stopped')],['return',t('재생을 시작한 자리로 돌아가기','Return to where playback started')]],settings.afterStop);
      rest.addEventListener('change',()=>change({afterStop:rest.value}));
      const mode=select([['page',t('화면을 벗어나면 넘기기','Turn the page at the edge')],['center',t('재생 헤드를 가운데에 고정','Keep the playhead centred')],['off',t('따라가지 않기','Do not follow')]],settings.follow);
      mode.addEventListener('change',()=>{change({follow:mode.value});if(settings.follow!=='off')reveal();});
      const z=zone(),state=node('p',null,z?t('반복 구간: ','Loop zone: ')+label(z.in)+'–'+label(z.out)+(z.on?t(' · 켜짐',' · on'):t(' · 꺼짐',' · off')):t('반복 구간이 없어요.','There is no loop zone.'));
      const redraw=run=>()=>{run();ui.refresh();};
      body.append(field(t('여러 프레임 이동의 크기','Frames per large step'),count),field(t('정지한 뒤 재생 헤드','Playhead after a stop'),rest),field(t('재생하는 동안 화면','View during playback'),mode),
        node('p',null,t('재생 중에 직접 스크롤하면 다시 재생할 때까지 그 화면을 유지해요.','If you scroll during playback, that view stays until playback starts again.')),state,
        F.ui.actions(button(t('선택한 클립으로','From selected clips'),redraw(zoneFromSelection)),button(t('내보내기 구간으로','From export range'),redraw(zoneFromRange)),
          button(z?.on?t('반복 끄기','Turn loop off'):t('반복 켜기','Turn loop on'),redraw(toggleLoop)),button(t('구간 지우기','Clear zone'),redraw(()=>setZone(null)),{disabled:!z})));
    }});
    F.ui.onLanguage(()=>{refresh();drawZone();drawBar();});
    F.on('loaded',refresh);
    const command=(id,ko,en,run,keys=[],repeat=false,keywords='')=>F.command({id:'transport.'+id,ko,en,group:'view',keywords,run,keys:free(...keys),repeat});
    command('step-back','여러 프레임 뒤로','Step back by the large step',()=>step(-settings.step),['Shift+ArrowLeft'],true,'프레임 이동 frame');
    command('step-ahead','여러 프레임 앞으로','Step forward by the large step',()=>step(settings.step),['Shift+ArrowRight'],true,'프레임 이동 frame');
    command('previous-cut','이전 컷으로 (활성 트랙)','Previous cut (active track)',()=>jumpCut(-1),['ArrowUp'],true,'편집점 edit point');
    command('next-cut','다음 컷으로 (활성 트랙)','Next cut (active track)',()=>jumpCut(1),['ArrowDown'],true,'편집점 edit point');
    command('previous-cut-all','이전 컷으로 (모든 트랙)','Previous cut (all tracks)',()=>jumpCut(-1,true),['Shift+ArrowUp'],true,'편집점 edit point');
    command('next-cut-all','다음 컷으로 (모든 트랙)','Next cut (all tracks)',()=>jumpCut(1,true),['Shift+ArrowDown'],true,'편집점 edit point');
    command('previous-marker','이전 마커로','Previous marker',()=>jumpMarker(-1),['Mod+Shift+M']);
    command('next-marker','다음 마커로','Next marker',()=>jumpMarker(1),['Shift+M']);
    command('loop','반복 구간 켜기/끄기','Turn the loop zone on or off',toggleLoop,['Shift+L'],false,'loop zone 구간 반복');
    command('loop-in','반복 시작을 현재 위치로','Set the loop start at the playhead',()=>edge('in'),['Shift+Alt+I']);
    command('loop-out','반복 끝을 현재 위치로','Set the loop end at the playhead',()=>edge('out'),['Shift+Alt+O']);
    command('loop-selection','선택한 클립을 반복 구간으로','Loop the selected clips',zoneFromSelection,['Shift+Alt+L']);
    command('loop-range','내보내기 구간을 반복 구간으로','Loop the export range',zoneFromRange);
    command('loop-play','반복 구간 재생','Play the loop zone',playZone);
    command('loop-clear','반복 구간 지우기','Clear the loop zone',()=>setZone(null));
    command('reveal','재생 헤드가 보이게 스크롤','Scroll to the playhead',reveal);
    command('options','재생과 이동 설정','Playback and navigation options',()=>panel.open(),[],false,'step follow return center 따라가기 복귀 가운데');
    measure();refresh();
    window.CutStudioTransport=Object.freeze({...pure,step,cut:jumpCut,marker:jumpMarker,reveal,
      loop:Object.freeze({get:zone,set:(from,to,on=true)=>{const z=zoneFrom({in:from,out:to,on},1800*fps());if(!z)return false;setZone(z);return true;},toggle:toggleLoop,play:playZone,clear:()=>setZone(null)})});
  },900);
})();
