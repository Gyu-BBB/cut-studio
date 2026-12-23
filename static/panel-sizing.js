(() => {
  'use strict';
  const shared=typeof module==='object'&&module.exports?require('./workspace-plan.js'):window.CutStudioWorkspacePlan;
  const {defaults,validCustom,plan:workspacePlan}=shared;
  const clamp=(n,min,max)=>Math.max(min,Math.min(max,n)), round=Math.round;
  const clampSize=(value,min,max)=>round(clamp(value,min,max));
  const dragDirection=(key,flipped)=>key==='timeline'?-1:(key==='media'?1:-1)*(flipped?-1:1);
  function geometry(vw,vh,width,height,prefs,breaks){
    const d=workspacePlan(prefs,{viewportWidth:vw,viewportHeight:vh,width,height},breaks);
    const {columns,rows,time}=d;
    const widths={media:d.media,properties:d.properties};
    return {d,columns,rows,widths,time,bounds:{
      media:[d.minMedia,Math.min(d.capMedia,d.space-widths.properties)],
      properties:[d.minProperties,Math.min(d.capProperties,d.space-widths.media)],
      timeline:[d.minTimeline,d.maxTimeline]}};
  }
  function plan(vw,vh,width,height,name,key,delta){
    const prefs=defaults[name],g=geometry(vw,vh,width,height,prefs);
    const visible=k=>k==='timeline'?g.rows:g.columns;
    const read=(geo,k)=>visible(k)?{min:geo.bounds[k][0],max:geo.bounds[k][1],value:k==='timeline'?geo.time:geo.widths[k]}:null;
    const before=Object.fromEntries(['media','properties','timeline'].map(k=>[k,read(g,k)]));
    const next={...prefs};
    const direction=dragDirection(key,g.columns&&prefs.flipped);
    if(visible(key))next[key]=clampSize(before[key].value+direction*delta,before[key].min,before[key].max);
    const afterGeo=geometry(vw,vh,width,height,next);
    const after=Object.fromEntries(['media','properties','timeline'].map(k=>[k,read(afterGeo,k)]));
    return {kind:'native_workspace_resize_preview',preset:name,panel:key,flipped:g.columns&&prefs.flipped,
      visible:visible(key),direction,before,after,readsLiveSettings:false,writesSettings:false};
  }
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze({plan});return;}
  const workspace=document.querySelector('.workspace'),deck=document.querySelector('.editing-deck'),
    media=document.querySelector('.media-panel'),properties=document.querySelector('.properties-panel'),
    timeline=document.querySelector('.timeline-panel'),tools=timeline?.querySelector('.timeline-toolbar');
  if(!workspace||!deck||!media||!properties||!timeline||!tools)return;
  const storage='cutStudioWorkspaceSizingV1', presetsStorage='cutStudioWorkspacePresetsV1', keys=['media','properties','timeline'];
  const text={
    ko:{media:'미디어 패널 너비',properties:'속성 패널 너비',timeline:'타임라인 높이',reset:'작업 공간 기본 배치',presets:'작업 공간 프리셋',save:'내 배치 저장',names:{edit:'편집',color:'색보정',audio:'오디오',graphics:'그래픽',custom:'내 배치'},instructions:'경계를 끌거나 방향키로 조절하세요. Shift와 방향키는 더 크게, 0은 초기화입니다.'},
    en:{media:'Media panel width',properties:'Properties panel width',timeline:'Timeline height',reset:'Reset workspace layout',presets:'Workspace presets',save:'Save my layout',names:{edit:'Editing',color:'Color',audio:'Audio',graphics:'Graphics',custom:'My layout'},instructions:'Drag or use arrow keys to resize. Press Shift for a larger step, or 0 to reset.'}
  };
  const wording=()=>text[document.documentElement.lang==='en'?'en':'ko'];
  const prefs={media:null,properties:null,timeline:null};
  let active='edit',custom=null;
  try{
    const p=JSON.parse(localStorage.getItem(presetsStorage)||'null');
    if(validCustom(p?.custom))custom={flipped:p.custom.flipped,...Object.fromEntries(keys.map(k=>[k,p.custom[k]]))};
    if(typeof p?.active==='string'&&(Object.hasOwn(defaults,p.active)||p.active==='custom'&&custom))active=p.active;
  }catch{}
  const flipped=()=>Boolean((active==='custom'?custom:defaults[active])?.flipped);
  function persistPresets(){try{localStorage.setItem(presetsStorage,JSON.stringify({active,custom}));}catch{}}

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
  const presetPicker=document.createElement('select');presetPicker.id='workspace-preset';
  for(const key of [...Object.keys(defaults),'custom']){
    const option=document.createElement('option');option.value=key;presetPicker.append(option);
  }
  const savePreset=document.createElement('button');savePreset.type='button';savePreset.id='workspace-preset-save';
  const group=document.createElement('div');group.className='tool-group workspace-sizing-control';
  group.append(presetPicker,savePreset,reset);tools.append(group);
  presetPicker.addEventListener('change',()=>applyPreset(presetPicker.value));
  savePreset.addEventListener('click',()=>{
    if(drag||group.hidden)return;
    custom={flipped:flipped(),...prefs};active='custom';persistPresets();label();
  });
  let layout=null, drag=null, frame=0, pointerWork=null;
  function draw(){
    const g=geometry(innerWidth,innerHeight,deck.clientWidth,workspace.clientHeight,{...prefs,flipped:flipped()},{
      narrow:matchMedia('(max-width:845px)').matches,mid:matchMedia('(max-width:1100px)').matches,
      short:matchMedia('(max-height:690px)').matches,compact:matchMedia('(max-width:819px)').matches});
    const {d,columns,rows,widths,time}=g;
    if(drag&&(drag.key==='timeline'?!rows:!columns)){prefs[drag.key]=drag.ori;finish(drag.id,true);return;}
    handles.media.hidden=handles.properties.hidden=!columns;
    handles.timeline.hidden=!rows;
    group.hidden=!columns&&!rows;
    const {swap,useColumns,useRows}=d;
    deck.toggleAttribute('data-workspace-flipped',swap);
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
      media:[...g.bounds.media,useColumns?widths.media:round(media.getBoundingClientRect().width)],
      properties:[...g.bounds.properties,useColumns?widths.properties:round(properties.getBoundingClientRect().width)],
      timeline:[...g.bounds.timeline,useRows?time:round(timeline.getBoundingClientRect().height)]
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
    presetPicker.setAttribute('aria-label',w.presets);presetPicker.title=w.presets;
    savePreset.textContent=w.save;savePreset.title=w.save;
    for(const option of presetPicker.options){
      option.textContent=w.names[option.value];option.disabled=option.value==='custom'&&!custom;
    }
    presetPicker.value=active;
    for(const k of keys){handles[k].setAttribute('aria-label',w[k]);handles[k].title=w[k]+' · '+w.instructions;}
  }
  function applyPreset(name){
    const spec=name==='custom'?custom:Object.hasOwn(defaults,name)?defaults[name]:null;
    if(!spec){presetPicker.value=active;return;}
    if(drag)finish(drag.id,true);
    active=name;for(const k of keys)prefs[k]=spec[k];
    draw();persist();persistPresets();label();
  }
  function change(key,value){
    if(handles[key].hidden||!layout)return;
    const [min,max]=layout[key];prefs[key]=clampSize(value,min,max);draw();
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
    const h=handles[key];
    const direction=()=>dragDirection(key,deck.hasAttribute('data-workspace-flipped'));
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
      const moved=direction()*(point(e,key)-drag.point);
      if(!moved&&prefs[key]==null&&!pointerWork)return;
      pointerWork=[key,drag.size+moved];schedule();
    });
    h.addEventListener('pointerup',e=>finish(e.pointerId,false));
    h.addEventListener('pointercancel',e=>finish(e.pointerId,true));
    h.addEventListener('lostpointercapture',e=>finish(e.pointerId,true));
    h.addEventListener('keydown',e=>{
      if(h.hidden||!layout||e.metaKey||e.ctrlKey||e.altKey)return;
      const [a,b,current]=layout[key], step=e.shiftKey?32:8;
      const arrows=key==='timeline'?{ArrowUp:step,ArrowDown:-step}:{ArrowLeft:-direction()*step,ArrowRight:direction()*step};
      if(!Object.hasOwn(arrows,e.key)&&!['Home','End','0'].includes(e.key))return;
      e.preventDefault();e.stopPropagation();
      if(e.key==='0'){resetPanel();return;}
      change(key,e.key==='Home'?a:e.key==='End'?b:current+arrows[e.key]);persist();
    });
  }
  reset.addEventListener('click',()=>applyPreset('edit'));
  new MutationObserver(label).observe(document.documentElement,{attributeFilter:['lang']});
  addEventListener('resize',schedule);
  label();draw();
})();
