// Time ruler: frame, second and timecode graduations that follow the zoom, and a playhead
// field that accepts absolute, relative and frame entries. Drop-frame labels come from
// timecode-calculator.js, which loads after the editor and is therefore looked up when used.
(() => {
  'use strict';
  const MODES=Object.freeze(['auto','timecode','dropframe','frames','seconds']);
  const MAX_SECONDS=1800,MINOR_PX=5;
  const SECOND_STEPS=[1,2,5,10,15,30,60,120,300,600,1200];
  const FRAME_STEPS=[1,2,5,10,20,50,100,200,500,1000,2000,5000,10000,20000,50000];
  const dropMode=fps=>({30:'2997-df',60:'5994-df'})[fps]??null;
  const calculator=()=>typeof module==='object'&&module.exports?require('./timecode-calculator.js'):window.CutStudioTimecode;
  const pad=n=>String(n).padStart(2,'0');
  function nonDrop(frame,fps){
    const s=Math.floor(frame/fps);
    return [Math.floor(s/60),s%60,frame%fps].map(pad).join(':');
  }
  function dropLabel(frame,fps){
    const tool=calculator();
    return tool&&dropMode(fps)?tool.toLabel(frame,dropMode(fps)):nonDrop(frame,fps);
  }
  // The label of one position, for the readout and for spoken messages.
  function positionLabel(frame,fps,mode='auto'){
    if(mode==='frames')return String(frame);
    if(mode==='seconds')return (frame/fps).toFixed(3);
    return mode==='dropframe'?dropLabel(frame,fps):nonDrop(frame,fps);
  }
  function rulerLabel(frame,fps,mode,step){
    if(mode==='auto'&&step%fps===0)return nonDrop(frame,fps).slice(0,5);
    if(mode==='seconds')return String(Number((frame/fps).toFixed(3)));
    return positionLabel(frame,fps,mode);
  }
  // Allowed distances between labels, in whole frames. Seconds always stay on a label.
  function steps(fps,mode){
    if(mode==='frames')return FRAME_STEPS;
    const parts=mode==='seconds'?[10,5,2].map(n=>fps/n).filter(Number.isInteger)
      :Array.from({length:fps-1},(_,i)=>i+1).filter(n=>fps%n===0);
    return [...parts,...SECOND_STEPS.map(n=>n*fps)];
  }
  function labelWidth(fps,mode,step){
    if(mode==='auto')return step%fps===0?40:58;
    return {timecode:58,dropframe:76,frames:44,seconds:44}[mode];
  }
  // The closest labels that do not touch, and the finest graduation that is still readable.
  function plan(zoom,fps,mode='auto'){
    const px=zoom/fps,all=steps(fps,mode);
    const step=all.find(n=>n*px>=labelWidth(fps,mode,n))??all.at(-1);
    const minor=all.find(n=>step%n===0&&n*px>=MINOR_PX)??step;
    return {step,minor};
  }
  function ticks({step,minor},zoom,fps,from,to){
    const px=zoom/fps,labels=[],marks=[];
    for(let f=Math.max(0,Math.ceil(from/px/minor-1e-9))*minor;f*px<=to+1e-6;f+=minor){
      if(f%step===0)labels.push({frame:f,x:f*px});else marks.push(f*px);
    }
    return {labels,marks};
  }
  // [+|-] then HH:MM:SS:FF aligned to the right (1:00 is one second), a plain number (frames,
  // or seconds while the ruler shows seconds), 120f, #120, or 2.5s.
  function parseEntry(value,{fps,current=0,mode='auto'}){
    let text=String(value??'').normalize('NFKC').replace(/[−–—]/g,'-').replace(/\s+/g,'').toLowerCase();
    if(!text)return {error:'empty'};
    const sign=/^[+-]/.test(text)?text[0]:'';
    if(sign)text=text.slice(1);
    const whole=/^(#?)(\d{1,7})(f|frames?|프레임)?$/.exec(text),decimal=/^(\d{1,5}(?:\.\d{1,6})?)(s|sec|초)?$/.exec(text);
    let amount=null;
    if(whole&&(whole[1]||whole[3]||mode!=='seconds'))amount=Number(whole[2]);
    else if(decimal)amount=Math.floor(Number(decimal[1])*fps+.5+1e-8);
    else if(/^\d{1,5}(?:[:;]\d{1,2}){1,3}$/.test(text)){
      const drop=text.includes(';')||mode==='dropframe'?dropMode(fps):null;
      if(text.includes(';')&&!drop)return {error:'drop'};
      const parts=text.split(/[:;]/).map(Number),[h,m,s,f]=[0,0,0,...parts].slice(-4);
      if(f>=fps||parts.slice(1,-1).some(n=>n>59))return {error:'field'};
      const seconds=(h*60+m)*60+s,minutes=Math.floor(seconds/60);
      amount=seconds*fps+f;
      if(drop){
        const skipped=fps/15;
        if(!sign&&minutes%10&&seconds%60===0&&f<skipped)return {error:'skipped'};
        amount-=skipped*(minutes-Math.floor(minutes/10));
      }
    }
    if(amount===null)return {error:'format'};
    const frame=sign==='+'?current+amount:sign==='-'?Math.max(0,current-amount):amount;
    return frame>MAX_SECONDS*fps?{error:'range'}:{frame,relative:sign!==''};
  }
  const pure={MODES,dropMode,positionLabel,rulerLabel,steps,plan,ticks,parseEntry};
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze(pure);return;}

  const F=window.CutStudioFeatures,STORE='cutStudioRulerUnits';
  let mode='auto';
  try{const saved=localStorage.getItem(STORE);if(MODES.includes(saved))mode=saved;}catch{}
  const usable=fps=>mode==='dropframe'&&!dropMode(fps)?'timecode':mode;
  const api=Object.freeze({...pure,
    get mode(){return mode;},
    label:frame=>positionLabel(frame,F.host.project.fps,usable(F.host.project.fps))
  });
  window.CutStudioRuler=api;
  F.register('timeline-ruler',host=>{
    const scroll=host.$('timeline-scroll'),{node}=F.ui;
    F.ui.style('timeline-ruler',`
.tl-ruler .tl-line{background-image:none}
.tl-ruler-scale{position:absolute;inset:0;pointer-events:none;overflow:hidden}
.tl-ruler-scale svg{position:absolute;top:0;height:100%;width:auto;stroke-width:1;stroke-linecap:butt;shape-rendering:crispEdges;overflow:visible}
.tl-ruler-scale .is-major{stroke:#8f95ab}.tl-ruler-scale .is-minor{stroke:#5d6272}
.tl-ruler-scale .tl-tick{top:4px}
.tl-ruler .tl-label select{min-width:0;max-width:100%;flex:1;height:24px;padding:0 2px;font:10px var(--mono);color:var(--text);background:#1b1d24;border:1px solid #474957;border-radius:4px}
.transport .transport-readout #timecode-entry{width:92px;height:24px;padding:0 6px;text-align:right;font:700 11px/1 var(--mono);color:#d5c5ff;background:#14151c;border:1px solid #464454;border-radius:5px}
.transport .transport-readout #timecode-entry[aria-invalid=true]{border:2px dashed #ff9d8f}`);

    const readout=host.$('playhead-time'),length=host.$('duration-time');
    const entry=node('input');entry.id='timecode-entry';entry.type='text';entry.maxLength=20;entry.autocomplete='off';entry.spellcheck=false;
    if(readout){readout.before(entry);readout.classList.add('sr');readout.setAttribute('aria-hidden','true');}
    const units=node('select');units.id='timeline-ruler-units';
    const at=()=>host.frameCount(host.playhead);
    function showPosition(){
      const fps=host.project.fps,current=usable(fps);
      if(document.activeElement!==entry){entry.value=positionLabel(at(),fps,current);entry.removeAttribute('aria-invalid');}
      if(length&&!['auto','timecode'].includes(current))length.textContent=positionLabel(host.frameCount(host.duration()),fps,current);
    }
    const reasons={
      drop:['이 프로젝트의 프레임 속도에는 드롭프레임 타임코드가 없어요.','This project frame rate has no drop-frame timecode.'],
      skipped:['드롭프레임에서 건너뛰는 번호예요. 다음 프레임 번호를 입력하세요.','Drop-frame timecode skips this number. Enter the next frame number.'],
      field:['초와 분은 59까지, 프레임은 프레임 속도보다 작아야 해요.','Use up to 59 for minutes and seconds, and a frame number below the frame rate.'],
      range:['시퀀스는 30분까지예요.','A sequence can be up to 30 minutes long.'],
      format:['시간을 읽지 못했어요. 예: 01:10:00, +12, -1:00, 120f, 2.5s','Could not read the time. Examples: 01:10:00, +12, -1:00, 120f, 2.5s']
    };
    function commit(){
      const fps=host.project.fps,result=parseEntry(entry.value,{fps,current:at(),mode:usable(fps)});
      if(result.error==='empty'){entry.blur();showPosition();return;}
      if(result.error){entry.setAttribute('aria-invalid','true');host.notify(host.text(...reasons[result.error]),true);return;}
      entry.removeAttribute('aria-invalid');
      go(result.frame);
      entry.value=positionLabel(at(),fps,usable(fps));entry.select();
    }
    function go(frame){
      const fps=host.project.fps;
      host.stop();host.setTime(frame/fps);window.CutStudioTransport?.reveal();
      if(at()!==frame)host.notify(host.text('타임라인에 표시된 범위의 끝으로 이동했어요.','Moved to the end of the range shown in the timeline.'));
    }
    entry.addEventListener('focus',()=>entry.select());
    entry.addEventListener('blur',showPosition);
    entry.addEventListener('keydown',ev=>{
      if(ev.isComposing||ev.keyCode===229)return;
      const step={ArrowUp:1,ArrowDown:-1}[ev.key];
      if(ev.key==='Enter'){ev.preventDefault();commit();}
      else if(ev.key==='Escape'){ev.preventDefault();entry.value='';entry.blur();}
      else if(step&&!ev.metaKey&&!ev.ctrlKey&&!ev.altKey){
        ev.preventDefault();host.stop();host.setTime(Math.max(0,at()+step)/host.project.fps);
        entry.value=positionLabel(at(),host.project.fps,usable(host.project.fps));
      }
    });

    let current=null,drawn=null,pending=0;
    function draw(force=false){
      pending=0;
      if(!current?.line.isConnected||!scroll)return;
      const {layer,zoom,extent}=current,fps=host.project.fps,unit=usable(fps);
      const view=scroll.clientWidth,left=scroll.scrollLeft,margin=view/2;
      if(!force&&drawn&&Math.abs(left-drawn.left)<margin*.6&&view===drawn.view)return;
      const from=Math.max(0,left-margin),to=Math.min(extent*zoom,left+view+margin);
      const graduation=plan(zoom,fps,unit),{labels,marks}=ticks(graduation,zoom,fps,from,to);
      const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
      svg.style.left=from+'px';
      for(const [name,rows,top] of [['is-minor',marks,20],['is-major',labels.map(t=>t.x),0]]){
        const path=document.createElementNS('http://www.w3.org/2000/svg','path');
        path.setAttribute('class',name);path.setAttribute('d',rows.map(x=>'M'+(x-from+.5).toFixed(2)+' '+top+'V26').join(''));svg.append(path);
      }
      layer.replaceChildren(svg,...labels.map(t=>{
        const tick=node('span','tl-tick',rulerLabel(t.frame,fps,unit,graduation.step));
        tick.style.left=t.x+'px';tick.dataset.frame=t.frame;return tick;
      }));
      layer.dataset.step=graduation.step;drawn={left,view};
    }
    const later=()=>{pending||=requestAnimationFrame(()=>draw());};
    F.on('ruler',({line,zoom,extent})=>{
      for(const old of line.querySelectorAll('.tl-tick'))old.remove();
      const layer=node('div','tl-ruler-scale');layer.setAttribute('aria-hidden','true');line.prepend(layer);
      line.previousElementSibling?.replaceChildren(units);
      for(const o of units.options)if(o.value==='dropframe')o.disabled=!dropMode(host.project.fps);
      units.value=usable(host.project.fps);
      current={line,layer,zoom,extent};
    });
    F.on('timeline',()=>draw(true));
    F.on('time',showPosition);
    F.on('loading',()=>{if(document.activeElement===entry)entry.blur();});
    scroll?.addEventListener('scroll',later,{passive:true});
    if(scroll&&window.ResizeObserver)new ResizeObserver(later).observe(scroll);
    window.addEventListener('load',()=>{draw(true);showPosition();},{once:true});

    function choose(next){
      mode=next;try{localStorage.setItem(STORE,mode);}catch{}
      units.value=usable(host.project.fps);draw(true);
      if(length)length.textContent=host.timecode(host.duration());
      showPosition();
    }
    units.addEventListener('change',()=>choose(units.value));
    const names={auto:['자동 눈금','Auto units'],timecode:['타임코드 NDF','Timecode NDF'],dropframe:['타임코드 DF','Timecode DF'],frames:['프레임','Frames'],seconds:['초','Seconds']};
    function label(){
      units.replaceChildren(...MODES.map(id=>{const o=node('option',null,host.text(...names[id]));o.value=id;o.disabled=id==='dropframe'&&!dropMode(host.project.fps);return o;}));
      units.value=usable(host.project.fps);
      units.setAttribute('aria-label',host.text('시간 눈금 단위','Time ruler units'));units.title=units.getAttribute('aria-label');
      entry.setAttribute('aria-label',host.text('재생 헤드 위치','Playhead position'));
      entry.title=host.text('Enter로 이동: 01:10:00, 1:00(1초), +12, -1:00, 120f, 2.5s','Press Enter to move: 01:10:00, 1:00 (one second), +12, -1:00, 120f, 2.5s');
    }
    F.ui.onLanguage(label);label();showPosition();
    F.command({id:'transport.go-to-time',ko:'시간 입력으로 이동',en:'Go to time',group:'view',keywords:'timecode 타임코드 프레임 위치',keys:window.CutStudioShortcuts?.freeKeys?.('Shift+G')??[],
      run(){entry.focus();}});
  },900);
})();
