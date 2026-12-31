// Direct manipulation on the timeline: one pointer session for every drag, scrolling at the
// edges, guides and readouts, source frames while trimming, and the choice of snap targets.
(() => {
  'use strict';
  const limit=(n,a,b)=>Math.min(b,Math.max(a,n));

  // Scroll speed in px/s along one axis. It starts at the inner edge of the zone and keeps
  // growing outside the view, so a longer reach scrolls faster.
  function edgeSpeed(position,low,high,{zone=56,max=1800}={}){
    const size=Math.min(zone,(high-low)/4);
    if(!(size>0))return 0;
    const depth=position<low+size?position-low-size:position>high-size?position-high+size:0;
    return depth?Math.sign(depth)*Math.min(max,90+500*(depth/size)**2):0;
  }
  // Why a clip or asset may not go on a track, or null. `from` is the track it leaves.
  function laneError({track,kind,from=null,bound=false}){
    if(!track)return 'none';
    if(track.locked)return 'locked';
    if((track.type==='audio')!==(kind==='audio'))return 'type';
    if((track.role==='caption')!==(from?from.role==='caption':kind==='text'&&track.role==='caption'))return from?'caption':'media';
    return bound&&from&&from.id!==track.id?'bound':null;
  }
  const LANE_ERRORS=Object.freeze({
    none:'타임라인 트랙 위에 놓으세요.',locked:'대상 트랙이 잠겨 있어 편집하지 않았어요.',
    type:'영상·이미지와 오디오는 각각 맞는 트랙에 놓으세요.',caption:'자막 클립은 자막 트랙 안에서만 이동할 수 있어요.',
    bound:'전환 또는 크로스페이드를 먼저 제거하고 다른 트랙으로 옮기세요.',
    media:['자막 트랙에는 자막만 놓을 수 있어요.','Only captions can go on a caption track.']
  });

  // Spans are {start,length,source} in whole sequence frames.
  const endOf=span=>span.start+span.length;
  // One edge of `before` moved to the frame `wanted`. `available` is the source length, or null for
  // images and text. A ripple trim keeps the start in place and takes frames from the source instead.
  function trimSpan({side,before,wanted,max,available=null,ripple=false}){
    const right=endOf(before),free=available===null;
    if(side==='end')
      return {...before,length:limit(wanted,before.start+1,free?max:Math.min(max,before.start+available-before.source))-before.start};
    const lowest=ripple?before.start-Math.min(free?Infinity:before.source,max-right):free?0:Math.max(0,before.start-before.source);
    const removed=limit(wanted,lowest,right-1)-before.start;
    return {start:ripple?before.start:before.start+removed,length:before.length-removed,source:free?0:before.source+removed};
  }
  function overlaps(span,neighbours){
    return neighbours.map(n=>({...n,frames:Math.min(endOf(span),endOf(n))-Math.max(span.start,n.start)})).filter(n=>n.frames>0);
  }
  // Why an edge stopped before the frame the pointer asked for. `available` is null without a source clock.
  function stopReason({side,wanted,actual,after,available=null}){
    if(wanted===actual)return null;
    if(side==='start'){
      if(wanted>actual)return 'shortest';
      return available!==null&&after.source===0?'sourceStart':'sequenceStart';
    }
    if(wanted<actual)return 'shortest';
    return available!==null&&after.source+after.length>=available?'sourceEnd':'sequenceEnd';
  }
  const STOPS=Object.freeze({
    shortest:['1프레임보다 짧게 줄일 수 없어요','A clip keeps at least one frame'],
    sourceStart:['원본의 첫 프레임이에요','First frame of the source'],
    sourceEnd:['원본의 마지막 프레임이에요','Last frame of the source'],
    sequenceStart:['시퀀스의 시작이에요','Start of the sequence'],
    sequenceEnd:['시퀀스의 최대 길이예요','Maximum sequence length']
  });
  const CANCELLED=Object.freeze({
    escape:['편집을 취소했어요. 바뀐 내용은 없어요.','Edit cancelled. Nothing changed.'],
    lost:['포인터가 창을 벗어나 편집을 취소했어요. 바뀐 내용은 없어요.','The pointer left the window, so the edit was cancelled. Nothing changed.'],
    replaced:['다른 편집이 먼저 적용되어 드래그를 취소했어요.','Another edit was applied first, so the drag was cancelled.']
  });
  const signed=n=>(n>0?'+':n<0?'-':'±')+Math.abs(n);
  // Readout text for an edit. `time(frame)` formats a sequence position and `text(ko,en)` picks the language.
  // `rows` holds {name,timed,before,after} for every changed clip, in track order.
  function editLines({mode,rows,delta=0,time,text}){
    const at=(ko,en,frame,change)=>text(ko,en)+' '+time(frame)+' · '+text('프레임 ','frame ')+frame+(change===undefined?'':' · Δ '+signed(change));
    const length=row=>text('길이','Length')+' '+time(row.after.length)+' · '+text(row.after.length+'프레임',row.after.length+' frames')+' · Δ '+signed(row.after.length-row.before.length);
    const source=row=>text('소스 첫 프레임 ','Source first frame ')+row.after.source+text(' · 마지막 ',' · last ')+(row.after.source+row.after.length-1);
    const [first]=rows,last=rows.at(-1),lines=[];
    if(mode==='start'||mode==='end'){
      lines.push(mode==='start'?at('시작','Start',first.after.start,first.after.start-first.before.start):
        at('끝','End',endOf(first.after),endOf(first.after)-endOf(first.before)),length(first));
      if(first.timed)lines.push(source(first));
    }else if(mode==='move'){
      lines.push(at('시작','Start',first.after.start,first.after.start-first.before.start),at('끝','End',endOf(first.after)));
    }else if(mode==='slip'){
      lines.push(text('소스 이동','Source moved')+' · Δ '+signed(delta),source(first));
    }else if(mode==='slide'){
      const middle=rows[1];
      lines.push(at('시작','Start',middle.after.start,delta),
        text('앞 클립 끝 소스 ','Previous clip ends at source ')+(last&&first.timed?first.after.source+first.after.length-1:'–')+
        text(' · 뒤 클립 첫 소스 ',' · next clip starts at source ')+(last.timed?last.after.source:'–'),
        text('앞 클립 ','Previous ')+first.after.length+text('프레임 · 뒤 클립 ',' frames · next ')+last.after.length+text('프레임',' frames'));
    }else{
      lines.push(at('컷','Cut',last.after.start,delta),
        text('앞 클립 끝 소스 ','Previous clip ends at source ')+(first.timed?first.after.source+first.after.length-1:'–')+
        text(' · 뒤 클립 첫 소스 ',' · next clip starts at source ')+(last.timed?last.after.source:'–'));
    }
    return lines;
  }
  // Which source frames the monitor shows for an edit: both sides of every cut that moves.
  function editFrames({mode,rows}){
    const [first]=rows,last=rows.at(-1);
    const pane=(row,side,ko,en)=>row.timed?[{id:row.id,frame:side==='first'?row.after.source:row.after.source+row.after.length-1,ko,en}]:[];
    if(mode==='start')return pane(first,'first','시작 프레임','First frame');
    if(mode==='end')return pane(first,'last','마지막 프레임','Last frame');
    if(mode==='slip')return [...pane(first,'first','시작 프레임','First frame'),...pane(first,'last','마지막 프레임','Last frame')];
    if(mode==='move')return [];
    return [...pane(first,'last','앞 클립의 마지막 프레임','Last frame of the previous clip'),...pane(last,'first','뒤 클립의 첫 프레임','First frame of the next clip')];
  }
  const KIND_NAMES=Object.freeze({
    clips:['클립 경계','Clip edges'],playhead:['재생 위치','Playhead'],markers:['마커','Markers'],
    captions:['자막 경계','Caption edges'],range:['구간 시작·끝 (In/Out)','Range In/Out']
  });
  const cleanKinds=raw=>Array.isArray(raw)?Object.keys(KIND_NAMES).filter(kind=>raw.includes(kind)):Object.keys(KIND_NAMES);
  // Name of the thing an edge sticks to, as a [Korean, English] pair.
  function snapName(match,{clip=()=>'',marker=()=>''}={}){
    if(!match)return null;
    const quoted=match.clipId?clip(match.clipId):match.markerId?marker(match.markerId):'';
    return {
      origin:['시퀀스 시작','Sequence start'],playhead:['재생 위치','Playhead'],
      clip_start:['클립 ‘'+quoted+'’ 시작','Start of “'+quoted+'”'],clip_end:['클립 ‘'+quoted+'’ 끝','End of “'+quoted+'”'],
      caption_start:['자막 ‘'+quoted+'’ 시작','Start of caption “'+quoted+'”'],caption_end:['자막 ‘'+quoted+'’ 끝','End of caption “'+quoted+'”'],
      marker:['마커 ‘'+quoted+'’','Marker “'+quoted+'”'],range_in:['구간 시작 (In)','Range In'],range_out:['구간 끝 (Out)','Range Out']
    }[match.kind]??null;
  }
  const pure={edgeSpeed,laneError,LANE_ERRORS,trimSpan,overlaps,stopReason,STOPS,CANCELLED,editLines,editFrames,cleanKinds,snapName,KIND_NAMES};
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze(pure);return;}

  const F=window.CutStudioFeatures,{node,pick}=F.ui;
  // The width of the track headers belongs to the editor, so it is read there every time.
  const header=()=>F.host.HEADER,DWELL=160,TOP=26,SNAP_KEY='cutStudioTimelineSnapKinds',MONITOR_KEY='cutStudioTrimMonitor';
  F.ui.style('timeline-drag-ux',`
.tl-drag-layer{position:absolute;left:0;top:0;width:0;height:0;pointer-events:none}
.tl-ghost{position:absolute;z-index:1;overflow:hidden;padding:1px 5px;border:1px dashed #f3e3a4;border-radius:5px;background:repeating-linear-gradient(45deg,transparent 0 5px,#f3e3a42e 5px 7px);color:#f3e3a4;font-size:9px;line-height:1.3;white-space:nowrap}
.tl-ghost[data-kind=incoming]{border-color:#7fe3ff;background:#7fe3ff2e;color:#d8f7ff}
.tl-ghost[data-kind=refused]{border:2px dashed #ff9b8a;background:repeating-linear-gradient(-45deg,transparent 0 5px,#ff9b8a40 5px 8px);color:#ffd2c9}
.tl-snap-line{position:absolute;z-index:3;top:0;width:0;border-left:2px dashed #7fe3ff}
.tl-snap-line[data-kind=cut]{border-left-style:solid;border-color:#ffd47f}
.tl-snap-line>span{position:absolute;left:5px;padding:1px 6px;border:1px solid #7fe3ff;border-radius:4px;background:#0d2d3a;color:#d8f7ff;font-size:10px;line-height:1.4;white-space:nowrap}
.tl-snap-line.is-flipped>span{left:auto;right:5px}
.tl-clip.is-trimming{min-width:9px}
.tl-line.is-drop{box-shadow:inset 0 0 0 2px #bca5ff}
.tl-line.is-refused{box-shadow:inset 0 0 0 2px #ff9b8a;background-image:repeating-linear-gradient(-45deg,transparent 0 7px,#ff9b8a3d 7px 10px)}
.tl-line[data-drop-text]::after{content:attr(data-drop-text);position:sticky;left:calc(var(--track-label) + 8px);z-index:3;display:inline-block;margin:3px 0 0;padding:1px 7px;border:1px solid currentColor;border-radius:4px;background:#14151c;color:#dccfff;font-size:10px;line-height:1.4;pointer-events:none}
.tl-line.is-refused[data-drop-text]::after{color:#ffbcae;border-style:dashed}
.tl-drag-tip{position:fixed;z-index:70;left:0;top:0;max-width:min(380px,72vw);padding:6px 10px;border:1px solid #6d5fa8;border-radius:8px;background:#14151cf5;color:#f2eeff;box-shadow:0 8px 26px #000a;font-size:11px;line-height:1.5;font-variant-numeric:tabular-nums;pointer-events:none}
.tl-drag-tip>span{display:block}
.tl-drag-tip[data-state=refused]{border:1px dashed #ff9b8a;color:#ffd2c9}
.tl-drag-tip .is-note{color:#ffd47f}
.tl-trim-monitor{position:absolute;inset:0;z-index:3;display:flex;gap:6px;align-items:center;justify-content:center;padding:10px;background:#0c0d11}
.tl-trim-monitor figure{flex:1 1 0;min-width:0;height:100%;margin:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:5px}
.tl-trim-monitor video{max-width:100%;min-height:0;flex:0 1 auto;max-height:calc(100% - 24px);background:#000}
.tl-trim-monitor figcaption{font-size:11px;color:#f3e3a4;text-align:center}
#timeline-snap-options{gap:4px}
`);

  /* ---- Guides that stay in place while the timeline below them is redrawn ---- */
  let layer=null,line=null,tipNode=null,tipText='',tipSize=[0,0],marked=new Map();
  function guides(){
    const scroll=document.getElementById('timeline-scroll');
    if(!layer){
      layer=node('div','tl-drag-layer');layer.setAttribute('aria-hidden','true');
      line=node('div','tl-snap-line');line.hidden=true;line.append(node('span'));layer.append(line);
    }
    if(layer.parentNode!==scroll)scroll.append(layer);
    return scroll;
  }
  // Boxes in timeline content coordinates: {left,top,width,height,text,kind}.
  function ghosts(rows){
    guides();
    for(const old of [...layer.querySelectorAll('.tl-ghost')])old.remove();
    for(const row of rows){
      const box=node('div','tl-ghost',row.text);box.dataset.kind=row.kind??'origin';
      Object.assign(box.style,{left:row.left+'px',top:row.top+'px',width:Math.max(2,row.width)+'px',height:row.height+'px'});layer.append(box);
    }
  }
  // The place of a clip node in the same coordinates.
  function placeOf(clip){
    const scroll=guides(),outer=scroll.getBoundingClientRect(),r=clip.getBoundingClientRect();
    return {left:r.left-outer.left-scroll.clientLeft+scroll.scrollLeft,top:r.top-outer.top-scroll.clientTop+scroll.scrollTop,width:r.width,height:r.height};
  }
  function guide(x,text='',kind='snap'){
    const scroll=guides(),shown=x!==null&&x>=scroll.scrollLeft+header()-1;
    line.hidden=!shown;if(!shown)return;
    line.dataset.kind=kind;line.style.left=x+'px';line.style.height=Math.max(scroll.clientHeight,document.getElementById('timeline').offsetHeight)+'px';
    line.classList.toggle('is-flipped',x-scroll.scrollLeft>scroll.clientWidth-170);
    line.firstChild.textContent=text;line.firstChild.hidden=!text;line.firstChild.style.top=scroll.scrollTop+TOP+2+'px';
  }
  // Mark lanes as a valid or refused target. Text and pattern repeat what the colour says.
  function lanes(rows){
    const next=new Map(rows.map(row=>[row.line,row]));
    for(const old of marked.keys())if(!next.has(old)){old.classList.remove('is-drop','is-refused');delete old.dataset.dropText;}
    for(const [lane,{ok,text}] of next){
      lane.classList.toggle('is-drop',ok);lane.classList.toggle('is-refused',!ok);
      if(lane.dataset.dropText!==text)lane.dataset.dropText=text;
    }
    marked=next;
  }
  function tip(x,y,lines,state='normal'){
    if(!tipNode){tipNode=node('div','tl-drag-tip');tipNode.setAttribute('aria-hidden','true');document.body.append(tipNode);}
    const text=state+'\n'+lines.map(row=>row.text??row).join('\n');
    if(text!==tipText){
      tipText=text;tipNode.dataset.state=state;
      tipNode.replaceChildren(...lines.map(row=>node('span',row.note?'is-note':null,row.text??row)));
      tipNode.hidden=false;tipSize=[tipNode.offsetWidth,tipNode.offsetHeight];
    }
    const left=x+18+tipSize[0]>innerWidth-8?x-14-tipSize[0]:x+18,top=y+20+tipSize[1]>innerHeight-8?y-14-tipSize[1]:y+20;
    tipNode.style.transform='translate('+Math.round(Math.max(6,left))+'px,'+Math.round(Math.max(6,top))+'px)';
  }
  function clear(){
    layer?.remove();
    if(layer)for(const old of [...layer.querySelectorAll('.tl-ghost')])old.remove();
    if(line)line.hidden=true;
    lanes([]);tipNode?.remove();tipNode=null;tipText='';monitor.hide();
  }

  /* ---- Source frames in the monitor while a cut moves ---- */
  const monitor=(()=>{
    let root=null,panes=[];
    // A seek a few microseconds after the frame boundary shows that frame for every source rate.
    function seek(pane){
      const {video}=pane;
      if(pane.want===null||pane.want===pane.shown||video.readyState<1||video.seeking)return;
      pane.shown=pane.want;
      video.currentTime=limit(pane.want+.00002,0,Math.max(0,(Number.isFinite(video.duration)?video.duration:pane.want+1)-.001));
    }
    function createPane(){
      const box=node('figure'),video=node('video'),caption=node('figcaption'),pane={box,video,caption,src:'',want:null,shown:null,title:''};
      video.muted=true;video.playsInline=true;video.preload='auto';
      for(const name of ['loadedmetadata','seeked'])video.addEventListener(name,()=>seek(pane));
      video.addEventListener('error',()=>{if(pane.src)caption.textContent=pane.title+' · '+pick(['미리보기를 읽지 못했어요','Preview could not be read']);});
      box.append(video,caption);return pane;
    }
    const enabled=()=>{try{return localStorage.getItem(MONITOR_KEY)!=='0';}catch{return true;}};
    // rows: {asset,frame,ko,en}
    function show(rows,fps){
      const host=F.host,stage=document.getElementById('viewer-stage'),wanted=rows.filter(row=>row.asset?.type==='video');
      if(!host||!stage||!wanted.length||!enabled()){hide();return;}
      if(!root){root=node('div','tl-trim-monitor');root.setAttribute('aria-hidden','true');}
      if(root.parentNode!==stage)stage.append(root);
      while(panes.length<wanted.length)panes.push(createPane());
      if(root.childElementCount!==wanted.length)root.replaceChildren(...panes.slice(0,wanted.length).map(pane=>pane.box));
      wanted.forEach((row,i)=>{
        const pane=panes[i],src=host.previewSource(row.asset);
        if(pane.src!==src){pane.src=src;pane.shown=null;pane.video.src=src;}
        pane.title=pick([row.ko,row.en]);pane.caption.textContent=pane.title+' · '+pick(['소스 프레임 ','source frame '])+row.frame;
        pane.want=row.frame/fps;seek(pane);
      });
    }
    function hide(){
      root?.remove();
      for(const pane of panes)if(pane.src){pane.src='';pane.want=pane.shown=null;pane.video.removeAttribute('src');pane.video.load();}
    }
    return Object.freeze({show,hide,enabled,get visible(){return !!root?.isConnected;}});
  })();

  /* ---- The pointer session ---- */
  let current=null;
  // `finish(ok,{moved,reason})` runs exactly once after every start, also when the pointer is
  // cancelled, the window loses the focus or a callback throws. Distances include scrolling.
  // `ids` names the clips that keep their node while the view scrolls away from them.
  function session({event,ids=[],passed,start=()=>{},update,finish,grow=null,cursor='grabbing'}){
    const scroll=document.getElementById('timeline-scroll');
    if(current||!scroll||!F.host)return null;
    const id=event.pointerId,x0=event.clientX,y0=event.clientY,left0=scroll.scrollLeft,top0=scroll.scrollTop;
    const listeners=[],rest={x:0,y:0},carry={x:0,y:0};
    let x=x0,y=y0,shift=event.shiftKey,moved=false,over=false,dirty=false,fresh=false,worked=false,last=0,loop=0,view=null;
    const where=()=>({clientX:x,clientY:y,shift,dx:x-x0+scroll.scrollLeft-left0,dy:y-y0+scroll.scrollTop-top0});
    const listen=(target,name,fn,options)=>{target.addEventListener(name,fn,options);listeners.push([target,name,fn,options]);};
    function stop(ok,reason){
      if(over)return;
      over=true;current=null;F.host.setDrag(null);cancelAnimationFrame(loop);
      for(const [target,name,fn,options] of listeners)target.removeEventListener(name,fn,options);
      try{if(scroll.hasPointerCapture(id))scroll.releasePointerCapture(id);}catch{}
      scroll.style.cursor='';clear();
      try{finish(ok&&moved,{moved,reason});}finally{F.emit('dragEnd',{ok:ok&&moved,moved,reason});}
    }
    const guarded=fn=>{try{fn(where());}catch(error){stop(false,'error');throw error;}};
    function run(){dirty=false;worked=true;guarded(update);}
    function begin(){
      moved=true;
      // Capture only now: a plain click or double click must still reach the clip itself.
      try{scroll.setPointerCapture(id);}catch{}
      const r=scroll.getBoundingClientRect();
      view={left:r.left+scroll.clientLeft+header(),right:r.left+scroll.clientLeft+scroll.clientWidth,top:r.top+scroll.clientTop+TOP,bottom:r.top+scroll.clientTop+scroll.clientHeight};
      scroll.style.cursor=cursor;guarded(start);
      if(!over){last=performance.now();loop=requestAnimationFrame(tick);}
    }
    // Scroll once the pointer went towards that side and stayed there for a moment.
    function aim(axis,at,from,speed,now){
      if(!speed||Math.sign(at-from)!==Math.sign(speed)||Math.abs(at-from)<8){rest[axis]=0;carry[axis]=0;return 0;}
      rest[axis]||=now;
      return now-rest[axis]<DWELL?0:speed;
    }
    function autoScroll(dt,now){
      const sx=aim('x',x,x0,edgeSpeed(x,view.left,view.right),now),sy=aim('y',y,y0,edgeSpeed(y,view.top,view.bottom,{zone:20,max:600}),now);
      if(!sx&&!sy)return false;
      if(sx>0&&scroll.scrollLeft+scroll.clientWidth>=scroll.scrollWidth-2)grow?.();
      const left=scroll.scrollLeft,top=scroll.scrollTop;
      carry.x+=sx*dt;carry.y+=sy*dt;
      const stepX=Math.trunc(carry.x),stepY=Math.trunc(carry.y);carry.x-=stepX;carry.y-=stepY;
      if(stepX)scroll.scrollLeft=left+stepX;
      if(stepY)scroll.scrollTop=top+stepY;
      return scroll.scrollLeft!==left||scroll.scrollTop!==top;
    }
    function tick(now){
      loop=requestAnimationFrame(tick);
      if(worked)window.CutStudioTimelinePerformance?.note('drag',now-last);
      worked=false;const dt=limit((now-last)/1000,0,.05);last=now;fresh=false;
      if(autoScroll(dt,now)||dirty)run();
    }
    function read(e){x=e.clientX;y=e.clientY;shift=e.shiftKey;}
    listen(window,'pointermove',e=>{
      if(e.pointerId!==id)return;
      // The button came up outside the window and no event told us.
      if(e.isTrusted&&e.buttons===0){stop(false,'lost');return;}
      read(e);
      if(!moved){if(!passed(x-x0,y-y0))return;begin();if(over)return;}
      dirty=true;if(!fresh){fresh=true;run();}
    },true);
    listen(window,'pointerup',e=>{
      if(e.pointerId!==id)return;
      read(e);
      if(!moved&&passed(x-x0,y-y0))begin();
      if(moved&&!over)run();
      stop(true,'drop');
    },true);
    listen(window,'pointercancel',e=>{if(e.pointerId===id)stop(false,'lost');},true);
    listen(window,'blur',e=>{if(e.target===window)stop(false,'lost');});
    listen(document,'visibilitychange',()=>{if(document.hidden)stop(false,'lost');});
    listen(scroll,'scroll',()=>{if(moved)dirty=true;},{passive:true});
    listen(window,'keydown',e=>{
      if(e.key==='Shift'){shift=true;dirty=moved;return;}
      if(['Control','Alt','Meta'].includes(e.key))return;
      // Undo, save or delete in the middle of a drag would work on a half-made edit.
      e.preventDefault();e.stopImmediatePropagation();
      if(e.key==='Escape')stop(false,'escape');
    },true);
    listen(window,'keyup',e=>{if(e.key==='Shift'){shift=false;dirty=moved;}},true);
    current=Object.freeze({cancel:(reason='replaced')=>stop(false,reason),refresh:()=>{if(moved&&!over)run();},get moved(){return moved;}});
    F.host.setDrag({ids});
    return current;
  }

  /* ---- Media dragged in from the bin ---- */
  let bin={id:null,refused:null,x:0,y:0,seen:0,loop:0,last:0,since:0,draw:null};
  const word=message=>Array.isArray(message)?pick(message):F.host.tr(message);
  function endAsset(){
    cancelAnimationFrame(bin.loop);
    Object.assign(bin,{loop:0,draw:null,since:0});
    if(!current)clear();
  }
  function assetTick(now){
    const scroll=document.getElementById('timeline-scroll');
    // The browser keeps repeating dragover while the pointer rests. Silence means it left.
    if(!bin.draw||now-bin.seen>700){endAsset();return;}
    bin.loop=requestAnimationFrame(assetTick);
    const r=scroll.getBoundingClientRect(),dt=limit((now-bin.last)/1000,0,.05);bin.last=now;
    const speed=edgeSpeed(bin.x,r.left+header(),r.right);
    if(!speed){bin.since=0;return;}
    bin.since||=now;
    if(now-bin.since<DWELL*2)return;
    const left=scroll.scrollLeft;scroll.scrollLeft=left+Math.sign(speed)*Math.max(1,Math.abs(speed)*dt);
    if(scroll.scrollLeft!==left)bin.draw();
  }
  // Feedback for one dragover on a lane. Returns whether a drop would be accepted.
  function assetOver(event,track,lane,overview=false){
    const host=F.host;if(!host)return true;
    const asset=host.project.assets.find(a=>a.id===bin.id),{clientX,clientY,shiftKey}=event;
    const error=overview?'확대 후 타임라인에서 직접 편집하세요.':LANE_ERRORS[laneError({track,kind:asset?.type??(track.type==='audio'?'audio':'video')})]??null;
    const draw=()=>{
      const hit=host.assetSnap(asset,host.cutAt({clientX},lane),shiftKey),start=hit.frame/host.project.fps;
      const length=asset?asset.type==='image'?4:asset.duration:0,place=placeOf(lane),left=place.left+start*host.zoom;
      const name=asset?.name??pick(['미디어','Media']),label=snapName(hit.match,names(host));
      ghosts(length||error?[{left,top:place.top+4,width:length*host.zoom,height:place.height-8,text:name,kind:error?'refused':'incoming'}]:[]);
      lanes([{line:lane,ok:!error,text:pick(error?['여기에는 놓을 수 없어요','Cannot drop here']:['여기에 놓기','Drop here'])}]);
      guide(error?null:header()+(hit.match?.position??start)*host.zoom,label?pick(label):'',label?'snap':'cut');
      tip(clientX,clientY,error?[pick(['놓을 수 없어요: ','Cannot drop: '])+word(error)]:
        [pick(['시작 ','Start '])+host.timecode(start)+pick([' · 프레임 ',' · frame '])+hit.frame,track.name],error?'refused':'normal');
    };
    Object.assign(bin,{refused:error,x:clientX,y:clientY,seen:performance.now(),draw});
    draw();
    if(!bin.loop){bin.last=performance.now();bin.loop=requestAnimationFrame(assetTick);}
    return !error;
  }
  document.addEventListener('dragstart',ev=>{
    bin.id=ev.target.closest?.('.asset-card[data-asset-id]')?.dataset.assetId??null;bin.refused=null;
  },true);
  document.addEventListener('dragover',ev=>{if(bin.draw&&!ev.target.closest?.('.tl-track>.tl-line')){bin.refused=null;endAsset();}});
  document.addEventListener('drop',()=>{bin.refused=null;endAsset();},true);
  document.addEventListener('dragend',()=>{
    const refused=bin.refused;bin.id=bin.refused=null;endAsset();
    if(refused)F.host?.notify(word(refused),true);
  },true);
  const names=host=>({
    clip:id=>{const clip=host.project.clips.find(c=>c.id===id);return clip?host.label(clip).slice(0,28):'';},
    marker:id=>host.project.markers?.find(m=>m.id===id)?.name??''
  });

  /* ---- Snap targets ---- */
  let kinds=cleanKinds(null);
  try{kinds=cleanKinds(JSON.parse(localStorage.getItem(SNAP_KEY)));}catch{}
  const api=Object.freeze({...pure,session,ghosts,guide,lanes,tip,clear,placeOf,monitor,assetOver,
    snapLabel:match=>{const label=F.host&&snapName(match,names(F.host));return label?pick(label):'';},
    word,snapKinds:()=>kinds,get active(){return current;}});
  window.CutStudioDragUx=api;

  F.register('timeline-drag-ux',host=>{
    const toggle=document.getElementById('timeline-snap');
    const open=node('button');open.id='timeline-snap-options';open.type='button';open.setAttribute('aria-haspopup','dialog');
    function summary(){
      const total=Object.keys(KIND_NAMES).length;
      if(!kinds.length)return pick(['시작점만','Start only']);
      return kinds.length===total?pick(['전체','All']):kinds.map(kind=>pick(KIND_NAMES[kind]).split(' ')[0]).join('·');
    }
    function label(){
      open.textContent=pick(['스냅 대상: ','Snap to: '])+summary();
      open.title=pick(['드래그와 트림이 붙을 대상을 골라요.','Choose what drags and trims stick to.']);
    }
    const dialog=F.ui.dialog({id:'timeline-snap-dialog',ko:'스냅 대상',en:'Snap targets',build(body,view){
      const box=node('fieldset');box.append(node('legend',null,pick(['붙을 대상','Stick to'])));
      for(const [kind,label_] of Object.entries(KIND_NAMES)){
        const input=F.ui.input('checkbox',kinds.includes(kind));input.dataset.snapKind=kind;
        input.addEventListener('change',()=>{
          kinds=cleanKinds(input.checked?[...kinds,kind]:kinds.filter(k=>k!==kind));
          try{localStorage.setItem(SNAP_KEY,JSON.stringify(kinds));view.say(pick(['스냅 대상을 저장했어요.','Snap targets saved.']));}
          catch{view.say(pick(['이 창에서만 적용돼요. 브라우저에 저장하지 못했어요.','Applies to this window only; the browser did not save it.']),true);}
          label();
        });
        box.append(F.ui.field(pick(label_),input,{inline:true}));
      }
      const frames=F.ui.input('checkbox',monitor.enabled());
      frames.addEventListener('change',()=>{try{localStorage.setItem(MONITOR_KEY,frames.checked?'1':'0');}catch{}});
      body.append(box,node('p',null,pick(['시퀀스 시작(0)은 항상 포함돼요. 끌면서 Shift를 누르면 잠시 붙지 않아요.','The sequence start always counts. Hold Shift while dragging to ignore snapping.'])),
        F.ui.field(pick(['트림하는 동안 모니터에 소스 프레임 보기','Show source frames in the monitor while trimming']),frames,{inline:true}));
    }});
    open.addEventListener('click',()=>dialog.open());
    toggle?.after(open);label();F.ui.onLanguage(label);
    F.command({id:'timeline.snap-targets',ko:'스냅 대상 선택',en:'Choose snap targets',group:'timeline',keywords:'snap magnet 자석 붙기',run:()=>dialog.open()});
    F.on('timeline',()=>current?.refresh());
    F.on('loading',()=>current?.cancel());
  });
})();
