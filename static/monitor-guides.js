/* Program monitor display-only guides. Never draw on the video canvas. */
(() => {
  'use strict';
  const labels={
    ko:{safe:'안전 영역 (동작 5% · 제목 10%)',thirds:'3 × 3 구도선'},
    en:{safe:'Safe areas (action 5% · title 10%)',thirds:'3 × 3 composition grid'}
  };
  function geometry(stage,canvas,clientLeft=0,clientTop=0,scrollLeft=0,scrollTop=0){
    const numbers=[stage?.left,stage?.top,stage?.width,stage?.height,canvas?.left,canvas?.top,canvas?.width,canvas?.height,clientLeft,clientTop,scrollLeft,scrollTop];
    if(!numbers.every(Number.isFinite)||stage.width<=0||stage.height<=0||canvas.width<=0||canvas.height<=0||clientLeft<0||clientTop<0)return null;
    return {left:canvas.left-stage.left-clientLeft+scrollLeft,top:canvas.top-stage.top-clientTop+scrollTop,width:canvas.width,height:canvas.height};
  }
  function mount(doc,win){
    const stage=doc.getElementById('viewer-stage'),canvas=doc.getElementById('viewer-canvas'),
      overlay=doc.getElementById('monitor-guides'),controls={
        safe:doc.getElementById('monitor-safe-toggle'),
        thirds:doc.getElementById('monitor-thirds-toggle')
      },groups={
        safe:doc.getElementById('monitor-safe-guides'),
        thirds:doc.getElementById('monitor-thirds-guides')
      };
    if(!stage||!canvas||!overlay||!controls.safe||!controls.thirds||!groups.safe||!groups.thirds)return null;
    const active={safe:false,thirds:false};
    let extra=false;
    const refresh=()=>{
      const visible=active.safe||active.thirds||extra;
      let g=null;
      if(visible)g=geometry(stage.getBoundingClientRect(),canvas.getBoundingClientRect(),stage.clientLeft,stage.clientTop,stage.scrollLeft,stage.scrollTop);
      overlay.toggleAttribute('hidden',!g);
      if(g)for(const [key,value] of Object.entries(g))overlay.style[key]=value+'px';
      for(const key of Object.keys(active)){
        groups[key].toggleAttribute('hidden',!active[key]);
        controls[key].setAttribute('aria-pressed',String(active[key]));
      }
    };
    const label=()=>{
      const words=labels[doc.documentElement.lang.startsWith('en')?'en':'ko'];
      for(const key of Object.keys(active)){
        controls[key].textContent=words[key];
        controls[key].setAttribute('aria-label',words[key]);
        controls[key].setAttribute('title',words[key]);
      }
    };
    refresh();label();
    // Without ResizeObserver, panel or intrinsic aspect changes cannot be
    // tracked reliably. Keep the view-only controls disabled in that case.
    if(typeof win.ResizeObserver!=='function'){
      controls.safe.disabled=controls.thirds.disabled=true;
      win.addEventListener('cutstudio:language',label);
      return null;
    }
    for(const key of Object.keys(active))controls[key].addEventListener('click',()=>{active[key]=!active[key];refresh();});
    const observer=new win.ResizeObserver(refresh);
    observer.observe(stage);observer.observe(canvas);
    win.addEventListener('resize',refresh);
    stage.addEventListener('scroll',refresh);
    win.addEventListener('cutstudio:language',label);
    // Other view-only layers of this overlay (grid, custom lines) keep it visible as well.
    return Object.freeze({refresh,active:()=>({...active}),setExtra(on){extra=on===true;refresh();}});
  }
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze({geometry,mount});return;}
  window.CutStudioMonitorGuides=mount(document,window);
})();
