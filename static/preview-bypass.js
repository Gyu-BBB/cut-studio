// Session-only preview bypass (one effect, one scope, everything) and the before/after split.
// Nothing here is stored in the project, and exports never read it.
(() => {
  'use strict';
  const key=(scope,id,type='*',nth=0)=>[scope,id??'',type,nth].join('|');
  /** Effects that stay visible. An effect is known by its type and its place among equal types. */
  function kept(state,scope,id,effects){
    if(!effects?.length)return [];
    if(state.all||state.off.has(key(scope,id)))return [];
    const seen={};
    return effects.filter(fx=>{
      const nth=seen[fx.type]??0;seen[fx.type]=nth+1;
      return !state.off.has(key(scope,id,fx.type,nth));
    });
  }
  /** Captures and exports always get the authored stack; the "before" side gets none. */
  const visible=(state,scope,id,effects,snap)=>snap?(snap.before?[]:effects??[]):kept(state,scope,id,effects);
  const place=value=>Number.isFinite(value)?Math.max(0,Math.min(100,Math.round(value*10)/10)):50;
  const STEPS={ArrowLeft:-1,ArrowDown:-1,ArrowRight:1,ArrowUp:1,PageDown:-10,PageUp:10,Home:-100,End:100};
  const moved=(value,pressed,large)=>Object.hasOwn(STEPS,pressed)?place(value+STEPS[pressed]*(large?5:1)):null;
  const pure={key,kept,visible,place,moved};
  if(typeof module==='object'&&module.exports){module.exports=pure;return;}

  const F=window.CutStudioFeatures,state={all:false,off:new Set(),split:null};
  let changed=()=>{};
  const active=()=>state.all||state.off.size>0||state.split!=null;
  window.CutStudioPreviewBypass=Object.freeze({...pure,
    active,
    keep:(scope,id,effects,snap)=>visible(state,scope,id,effects,snap),
    /** Raw audio settings of a scope, or null while it is bypassed. */
    sound:(scope,id,raw)=>state.all||state.off.has(key(scope,id))?null:raw??null,
    isOff:(scope,id,type,nth)=>state.off.has(key(scope,id,type,nth)),
    toggle(scope,id,type,nth){const k=key(scope,id,type,nth);if(!state.off.delete(k))state.off.add(k);changed();},
    all:()=>state.all
  });

  F.register('preview-bypass',host=>{
    F.ui.style('preview-bypass-style','.fx-split{position:absolute;pointer-events:none;z-index:4}.fx-split canvas{position:absolute;inset:0;width:100%;height:100%}'+
      '.fx-split-handle{position:absolute;top:0;bottom:0;width:22px;margin-left:-11px;pointer-events:auto;cursor:ew-resize;touch-action:none}'+
      '.fx-split-handle::before{content:"";position:absolute;left:10px;top:0;bottom:0;width:2px;background:#fff;box-shadow:0 0 3px #000}'+
      '.fx-split-handle:focus-visible{outline:2px solid var(--accent,#b8a5ff)}.fx-split-tag{position:absolute;top:6px;padding:1px 6px;border-radius:4px;background:#000b;color:#fff;font-size:11px}'+
      '.fx-bypass-bar{display:flex;gap:5px;align-items:center;flex-wrap:wrap;padding:4px 8px;font-size:11px}.fx-bypass-bar [aria-pressed=true]{outline:2px solid var(--accent,#b8a5ff)}');
    const {node,button}=F.ui,bar=node('div','fx-bypass-bar');
    const status=node('span');status.setAttribute('role','status');
    const bypass=button('',()=>toggleAll()),compare=button('',()=>toggleSplit());
    bar.append(bypass,compare,status);
    host.$('viewer-stage')?.after(bar);
    let overlay=null,before=null,handle=null,tags=null;

    function labels(){
      bypass.textContent=host.text('효과 우회','Bypass effects');bypass.setAttribute('aria-pressed',String(state.all));
      compare.textContent=host.text('전/후 비교','Before/after');compare.setAttribute('aria-pressed',String(state.split!=null));
      status.textContent=state.all||state.off.size?host.text('미리보기에서만 효과를 껐어요. 내보내기에는 들어가요.','Effects are off in the preview only. The export keeps them.'):'';
      if(handle){
        handle.setAttribute('aria-label',host.text('전후 비교 위치','Before/after position'));
        handle.setAttribute('aria-valuenow',String(state.split));
        handle.setAttribute('aria-valuetext',host.text(`왼쪽 ${state.split}%가 효과 적용 전`,`Left ${state.split}% is before`));
        tags[0].textContent=host.text('전','Before');tags[1].textContent=host.text('후','After');
      }
    }
    changed=()=>{labels();host.redraw();};
    function toggleAll(){state.all=!state.all;changed();}
    function toggleSplit(){
      state.split=state.split==null?50:null;
      if(state.split==null){overlay?.remove();overlay=null;handle=null;}else build();
      changed();
    }
    function moveTo(value){state.split=place(value);position();labels();}
    function build(){
      overlay=node('div','fx-split');before=node('canvas');before.setAttribute('aria-hidden','true');
      handle=node('div','fx-split-handle');handle.tabIndex=0;handle.setAttribute('role','slider');
      handle.setAttribute('aria-valuemin','0');handle.setAttribute('aria-valuemax','100');handle.setAttribute('aria-orientation','horizontal');
      tags=[node('span','fx-split-tag'),node('span','fx-split-tag')];tags[0].style.left='6px';tags[1].style.right='6px';
      const at=ev=>{const box=overlay.getBoundingClientRect();moveTo(100*(ev.clientX-box.left)/Math.max(1,box.width));};
      handle.addEventListener('pointerdown',ev=>{handle.setPointerCapture(ev.pointerId);at(ev);ev.preventDefault();handle.focus();});
      handle.addEventListener('pointermove',ev=>{if(handle.hasPointerCapture(ev.pointerId))at(ev);});
      handle.addEventListener('keydown',ev=>{
        const next=moved(state.split,ev.key,ev.shiftKey);
        if(next!=null){ev.preventDefault();ev.stopPropagation();moveTo(next);}
      });
      overlay.append(before,...tags,handle);host.canvas.parentElement.append(overlay);
    }
    function position(){
      const c=host.canvas;
      Object.assign(overlay.style,{left:c.offsetLeft+'px',top:c.offsetTop+'px',width:c.offsetWidth+'px',height:c.offsetHeight+'px'});
      before.style.clipPath=`inset(0 ${100-state.split}% 0 0)`;handle.style.left=state.split+'%';
    }
    const media={get(id){const clip=host.project.clips.find(c=>c.id===id);return clip&&clip.kind!=='text'?host.sourceMedia(clip):null;}};
    F.on('frame',({time})=>{
      if(state.split==null)return;
      const {width,height}=host.canvas;
      if(before.width!==width)before.width=width;
      if(before.height!==height)before.height=height;
      host.composite(before.getContext('2d'),time,media,{before:true});
      position();
    });
    // A rendered cache already contains the effects, so it cannot show a bypass.
    F.addFilter('previewOverride',value=>active()?false:value,10000);
    // Before the pairing of mask effects (900), so that a bypassed half does not leave the other half alone.
    F.addFilter('clipEffects',(effects,clip,{snap})=>visible(state,'clip',clip.id,effects,snap),800);
    F.addFilter('clipAudio',(raw,clip)=>state.all||state.off.has(key('clip',clip.id))?null:raw);
    F.on('loaded',()=>{state.all=false;state.off.clear();if(state.split!=null)toggleSplit();else labels();});
    F.ui.onLanguage(labels);labels();
    F.command({id:'effects-bypass-all',ko:'미리보기 효과 전체 우회',en:'Bypass all effects in the preview',group:'effects',keys:'Mod+Alt+B',keywords:'bypass 우회 끄기 원본',run:toggleAll});
    F.command({id:'effects-split',ko:'효과 전/후 화면 비교',en:'Compare before and after effects',group:'effects',keys:'Mod+Alt+V',keywords:'split before after 비교 분할',run:toggleSplit});
  });
})();
