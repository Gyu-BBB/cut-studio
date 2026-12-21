(() => {
  'use strict';
  const workspace=document.querySelector('.workspace'),deck=document.querySelector('.editing-deck'),
    media=document.querySelector('.media-panel'),properties=document.querySelector('.properties-panel'),
    timeline=document.querySelector('.timeline-panel'),tools=timeline?.querySelector('.timeline-toolbar');
  if(!workspace||!deck||!media||!properties||!timeline||!tools)return;
  const storage='cutStudioWorkspaceSizingV1', keys=['media','properties','timeline'];
  const text={
    ko:{media:'미디어 패널 너비',properties:'속성 패널 너비',timeline:'타임라인 높이',reset:'작업 공간 기본 배치',instructions:'경계를 끌거나 방향키로 조절하세요. Shift와 방향키는 더 크게, 0은 초기화입니다.'},
    en:{media:'Media panel width',properties:'Properties panel width',timeline:'Timeline height',reset:'Reset workspace layout',instructions:'Drag or use arrow keys to resize. Press Shift for a larger step, or 0 to reset.'}
  };
  const wording=()=>text[document.documentElement.lang==='en'?'en':'ko'];
  const prefs={media:null,properties:null,timeline:null};
  try{
    const stored=JSON.parse(localStorage.getItem(storage)||'null');
    if(stored)for(const k of keys)if(Number.isFinite(stored[k])&&stored[k]>=0&&stored[k]<=3072)prefs[k]=stored[k];
  }catch{}
  function persist(){
    try{
      if(keys.some(k=>prefs[k]!=null))localStorage.setItem(storage,JSON.stringify(prefs));
      else localStorage.removeItem(storage);
    }catch{}
  }
  const panes={media,properties,timeline}, handles={};
  for(const key of keys){
    const target=panes[key],handle=document.createElement('div');
    if(!target.id)target.id='workspace-pane-'+key;
    target.classList.add('workspace-resizable-pane');
    handle.className='workspace-splitter workspace-splitter-'+key;
    handle.dataset.workspaceSizer=key;handle.tabIndex=0;
    handle.setAttribute('role','separator');
    handle.setAttribute('aria-orientation',key==='timeline'?'horizontal':'vertical');
    handle.setAttribute('aria-controls',target.id);
    handle.setAttribute('aria-describedby','workspace-sizing-instructions');
    target.append(handle);handles[key]=handle;
  }
  const instructions=document.createElement('p');instructions.id='workspace-sizing-instructions';instructions.className='sr';
  workspace.append(instructions);
  const reset=document.createElement('button');
  reset.type='button';reset.id='reset-workspace-layout';
  const group=document.createElement('div');group.className='tool-group workspace-sizing-control';group.append(reset);tools.append(group);
  const clamp=(n,min,max)=>Math.max(min,Math.min(max,n)), round=Math.round;
  let layout=null, drag=null, frame=0, pointerWork=null;
  function preset(width,height){
    const narrow=matchMedia('(max-width:845px)').matches, mid=matchMedia('(max-width:1100px)').matches;
    const short=matchMedia('(max-height:690px)').matches;
    const center=narrow?215:mid?295:345;
    const minMedia=narrow?136:mid?152:160, minProperties=narrow?181:mid?185:190;
    const minUpper=short?275:290, minTimeline=short?186:209;
    return {
      width,height,center,minUpper,minTimeline,minMedia,minProperties,
      media:narrow?136:mid?178:Math.max(184, width*.2),
      properties:narrow?181:mid?215:Math.max(215,width*.24),
      timeline:Math.max(minTimeline,innerHeight*.33)
    };
  }
  function draw(){
    const d=preset(deck.clientWidth,workspace.clientHeight);
    const compact=matchMedia('(max-width:819px)').matches;
    const columns=!compact&&d.width>=d.center+d.minMedia+d.minProperties+2;
    const rows=!compact&&innerHeight>=580&&d.height>=d.minUpper+d.minTimeline+12;
    if(drag&&(drag.key==='timeline'?!rows:!columns)){prefs[drag.key]=drag.ori;finish(drag.id,true);return;}
    handles.media.hidden=handles.properties.hidden=!columns;
    handles.timeline.hidden=!rows;
    group.hidden=!columns&&!rows;
    const space=d.width-d.center-2, capMedia=Math.max(620,round(d.media)), capProperties=Math.max(650,round(d.properties));
    const maxMedia=Math.min(capMedia,space-d.minProperties);
    const widths={
      media:columns?round(clamp(prefs.media??d.media,d.minMedia,maxMedia)):0,
      properties:0
    };
    widths.properties=columns?round(clamp(prefs.properties??d.properties,d.minProperties,Math.min(capProperties,space-widths.media))):0;
    const maxTimeline=Math.min(Math.max(720,round(d.timeline)),d.height-d.minUpper-1);
    const time=rows?round(clamp(prefs.timeline??d.timeline,d.minTimeline,maxTimeline)):0;
    const useColumns=columns&&(prefs.media!=null||prefs.properties!=null);
    const useRows=rows&&prefs.timeline!=null;
    deck.toggleAttribute('data-workspace-sized',useColumns);
    workspace.toggleAttribute('data-workspace-sized',useRows);
    if(useColumns){
      deck.style.setProperty('--adjusted-media',widths.media+'px');
      deck.style.setProperty('--adjusted-properties',widths.properties+'px');
      deck.style.setProperty('--adjusted-center',d.center+'px');
    }else for(const v of ['--adjusted-media','--adjusted-properties','--adjusted-center'])deck.style.removeProperty(v);
    if(useRows){
      workspace.style.setProperty('--adjusted-timeline',time+'px');
      workspace.style.setProperty('--adjusted-upper-min',d.minUpper+'px');
    }else for(const v of ['--adjusted-timeline','--adjusted-upper-min'])workspace.style.removeProperty(v);
    layout={
      media:[d.minMedia,Math.min(capMedia,space-widths.properties),useColumns?widths.media:round(media.getBoundingClientRect().width)],
      properties:[d.minProperties,Math.min(capProperties,space-widths.media),useColumns?widths.properties:round(properties.getBoundingClientRect().width)],
      timeline:[d.minTimeline,maxTimeline,useRows?time:round(timeline.getBoundingClientRect().height)]
    };
    for(const k of keys){
      const h=handles[k];
      if(h.hidden)continue;
      const [min,max,value]=layout[k];
      h.setAttribute('aria-valuemin',String(Math.min(min,value)));
      h.setAttribute('aria-valuemax',String(Math.max(max,value)));
      h.setAttribute('aria-valuenow',String(value));h.setAttribute('aria-valuetext',value+' px');
    }
  }
  function label(){
    const w=wording();
    instructions.textContent=w.instructions;
    reset.textContent=w.reset;reset.title=w.reset;
    for(const k of keys){handles[k].setAttribute('aria-label',w[k]);handles[k].title=w[k]+' · '+w.instructions;}
  }
  function change(key,value){
    if(handles[key].hidden||!layout)return;
    const [min,max]=layout[key];prefs[key]=round(clamp(value,min,max));draw();
  }
  function schedule(){
    if(frame)return;
    frame=requestAnimationFrame(()=>{
      frame=0;
      if(pointerWork){
        const [key,value]=pointerWork;pointerWork=null;change(key,value);
      }else draw();
    });
  }
  function point(e,key){return key==='timeline'?e.clientY:e.clientX;}
  function finish(id,cancel){
    if(!drag||drag.id!==id)return;
    const {key,ori}=drag;drag=null;
    if(frame){cancelAnimationFrame(frame);frame=0;}
    if(cancel)prefs[key]=ori;
    else if(pointerWork){const [k,v]=pointerWork;change(k,v);}
    pointerWork=null;
    workspace.removeAttribute('data-workspace-dragging');
    const h=handles[key];
    if(h.hasPointerCapture(id))h.releasePointerCapture(id);
    if(!cancel)persist();
    draw();
  }
  for(const key of keys){
    const h=handles[key], direction=key==='media'?1:-1;
    const resetPanel=()=>{prefs[key]=null;draw();persist();};
    h.addEventListener('pointerdown',e=>{
      if(h.hidden||drag||e.button!==0||!layout)return;
      drag={id:e.pointerId,key,ori:prefs[key],point:point(e,key),size:layout[key][2]};
      h.focus({preventScroll:true});h.setPointerCapture(e.pointerId);
      workspace.setAttribute('data-workspace-dragging',key);
      e.preventDefault();
    });
    h.addEventListener('pointermove',e=>{
      if(drag?.id!==e.pointerId)return;
      const moved=direction*(point(e,key)-drag.point);
      if(!moved&&prefs[key]==null&&!pointerWork)return;
      pointerWork=[key,drag.size+moved];schedule();
    });
    h.addEventListener('pointerup',e=>finish(e.pointerId,false));
    h.addEventListener('pointercancel',e=>finish(e.pointerId,true));
    h.addEventListener('lostpointercapture',e=>finish(e.pointerId,true));
    h.addEventListener('keydown',e=>{
      if(h.hidden||!layout||e.metaKey||e.ctrlKey||e.altKey)return;
      const [a,b,current]=layout[key], step=e.shiftKey?32:8;
      const arrows=key==='timeline'?{ArrowUp:step,ArrowDown:-step}:{ArrowLeft:-direction*step,ArrowRight:direction*step};
      if(!Object.hasOwn(arrows,e.key)&&!['Home','End','0'].includes(e.key))return;
      e.preventDefault();e.stopPropagation();
      if(e.key==='0'){resetPanel();return;}
      change(key,e.key==='Home'?a:e.key==='End'?b:current+arrows[e.key]);persist();
    });
  }
  reset.addEventListener('click',()=>{for(const k of keys)prefs[k]=null;draw();persist();});
  new MutationObserver(label).observe(document.documentElement,{attributeFilter:['lang']});
  addEventListener('resize',schedule);
  label();draw();
})();
