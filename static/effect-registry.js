// Catalogue of additional visual effects shared by the effect stack, the effect
// browser and the preview compositor. Loaded before fx-stack.js.
//
// register({
//   type, ko, en, aliases, category,
//   params: {key: {ko, en, min, max, step, value, unit}            // number (default)
//                 {ko, en, kind:'color', value:'#rrggbb'}
//                 {ko, en, kind:'toggle', value:false}
//                 {ko, en, kind:'select', value, choices:[[value, ko, en], …]}},
//   active(effect) -> boolean                                        // optional, default true
//   apply(input, effect, context) -> canvas | null                   // preview, see below
//   exact: false                                                     // preview is approximate
// })
//
// `apply` receives a canvas (straight alpha, width × height pixels) and returns a canvas of
// the same size. context: {width, height, sourceWidth, sourceHeight, scale, frame, fps, clip,
// scratch(name) -> reusable canvas}. Returning null means "cannot preview": the compositor
// then marks the frame incomplete instead of showing the unfiltered picture as final.
(typeof window==='object'?window:globalThis).CutStudioEffectRegistry=(()=>{
  'use strict';
  const rows=new Map(),scratch=new Map();
  const KINDS=new Set(['number','color','toggle','select']);
  function register(def){
    const {type,ko,en,params={},apply}=def??{};
    if(typeof type!=='string'||!/^[a-z][A-Za-z0-9]{2,40}$/.test(type)||rows.has(type)||!ko||!en||typeof apply!=='function')
      throw Error('Invalid effect definition: '+type);
    for(const [key,p] of Object.entries(params)){
      const kind=p.kind??'number';
      if(!/^[a-z][A-Za-z0-9]{0,40}$/.test(key)||['type','enabled','keys','range'].includes(key)||!KINDS.has(kind)||!p.ko||!p.en)throw Error('Invalid effect parameter: '+type+'.'+key);
      if(kind==='number'&&![p.min,p.max,p.value].every(Number.isFinite))throw Error('Invalid effect range: '+type+'.'+key);
    }
    rows.set(type,Object.freeze({category:'other',aliases:'',active:()=>true,exact:true,...def,params:Object.freeze({...params})}));
  }
  const clamp=(p,v)=>{
    const kind=p.kind??'number';
    if(kind==='toggle')return v===undefined?p.value:v===true;
    if(kind==='color')return typeof v==='string'&&/^#[0-9a-fA-F]{6}$/.test(v)?v.toLowerCase():p.value;
    if(kind==='select')return p.choices.some(([x])=>x===v)?v:p.value;
    if(!Number.isFinite(v))return p.value;
    const step=p.step??1,places=(String(step).split('.')[1]??'').length;
    return Number(Math.min(p.max,Math.max(p.min,Math.round(v/step)*step)).toFixed(places));
  };
  function normalize(effect){
    const def=rows.get(effect?.type);if(!def)return null;
    const out={...effect,enabled:effect.enabled!==false};
    for(const [key,p] of Object.entries(def.params))out[key]=clamp(p,effect[key]);
    return out;
  }
  const create=type=>{const def=rows.get(type);return def?normalize({type,enabled:true}):null;};
  const effective=f=>{const def=rows.get(f?.type);return !!def&&f.enabled!==false&&def.active(normalize(f))!==false;};
  function canvas(name,width,height){
    let c=scratch.get(name);if(!c){c=document.createElement('canvas');scratch.set(name,c);}
    if(c.width!==width)c.width=width;
    if(c.height!==height)c.height=height;
    const ctx=c.getContext('2d',{willReadFrequently:true});
    ctx.setTransform(1,0,0,1,0,0);ctx.globalAlpha=1;ctx.globalCompositeOperation='source-over';ctx.filter='none';ctx.clearRect(0,0,width,height);
    return c;
  }
  // Draws `input` into a bounded canvas, applies one registered effect and returns
  // the result, or null when the effect cannot be previewed.
  function apply(input,effect,{sourceWidth,sourceHeight,scale=1,frame=0,fps=30,clip=null,limit=1280}={}){
    const def=rows.get(effect.type);if(!def)return null;
    const iw=input.videoWidth||input.naturalWidth||input.width,ih=input.videoHeight||input.naturalHeight||input.height;
    if(!(iw>0&&ih>0))return null;
    const ratio=Math.min(1,limit/Math.max(iw,ih)),width=Math.max(1,Math.round(iw*ratio)),height=Math.max(1,Math.round(ih*ratio));
    const source=canvas('in-'+effect.type,width,height);source.getContext('2d').drawImage(input,0,0,width,height);
    const result=def.apply(source,normalize(effect),{width,height,sourceWidth:sourceWidth??iw,sourceHeight:sourceHeight??ih,scale,frame,fps,clip,
      scratch:(name,w=width,h=height)=>canvas(effect.type+'-'+name,w,h)});
    if(!result)return null;
    // The next effect may reuse the same scratch canvas, so hand back a stable copy.
    const out=canvas('out-'+(apply.turn=(apply.turn??0)+1)%4,width,height);out.getContext('2d').drawImage(result,0,0);
    return out;
  }
  const api={register,normalize,create,effective,apply,has:type=>rows.has(type),get:type=>rows.get(type),all:()=>[...rows.values()]};
  if(typeof module==='object'&&module.exports)module.exports=api;
  return Object.freeze(api);
})();
