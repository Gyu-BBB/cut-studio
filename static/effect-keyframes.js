// Volume keyframes of audio and video clips. They use the same shape as the transform keys,
// {t,v,ease} with t from 0 to 1 over the clip, and replace the clip volume while they exist.
(() => {
  'use strict';
  const MAX_KEYS=16,MIN=0,MAX=2;
  const EASES=['linear','easeIn','easeOut','smooth','hold'];
  const shared=typeof window==='object'?window:globalThis;
  const round=v=>Math.round(v*1e8)/1e8;
  const unit=(v,fallback)=>Number.isFinite(v)?Math.min(1,Math.max(0,v)):fallback;
  function normalize(rows){
    if(!Array.isArray(rows))return [];
    const keys=new Map();
    for(const row of rows.slice(0,MAX_KEYS)){
      if(!Number.isFinite(row?.t)||!Number.isFinite(row.v))continue;
      const t=round(unit(row.t,0)),a=unit(row.curveA,0),b=unit(row.curveB,1);
      const key={t,v:round(Math.min(MAX,Math.max(MIN,row.v))),ease:EASES.includes(row.ease)?row.ease:'linear'};
      // A split keeps the part of the original curve that belongs to each side.
      if(b-a>2e-8&&(a!==0||b!==1))Object.assign(key,{curveA:round(a),curveB:round(b)});
      keys.set(t,key);
    }
    return [...keys.values()].sort((a,b)=>a.t-b.t);
  }
  // The interpolation of the transform keys does not depend on the property, so it is reused.
  const sample=(keys,fraction)=>keys?.length?shared.CutStudioTransformKeys.sample({opacity:keys},fraction).opacity:null;
  function split(keys,ratio){
    const pair=shared.CutStudioMotion.split(normalize(keys).map(({v,...key})=>({...key,x:v/MAX,y:v/MAX})),ratio);
    return pair&&pair.map(rows=>normalize(rows.map(({x,y,...key})=>({...key,v:x*MAX}))));
  }
  // Reversed, frozen and curved clips take other sound paths that these keys do not reach.
  const supported=clip=>!clip.reverseVideo&&!clip.speedCurve&&clip.freezeAt==null;
  const api=Object.freeze({MAX_KEYS,MIN,MAX,normalize,sample,split,supported});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  window.CutStudioVolumeKeys=api;
  const F=window.CutStudioFeatures;
  F.register('volume-keyframes',()=>{
    F.addFilter('clipVolume',(volume,clip,time)=>
      clip.volumeKeys?.length&&supported(clip)?sample(clip.volumeKeys,unit((time-clip.start)/clip.duration,0)):volume);
    F.on('split',({clip,other,ratio})=>{
      const pair=clip.volumeKeys?.length?split(clip.volumeKeys,ratio):null;
      if(pair)[clip.volumeKeys,other.volumeKeys]=pair;
    });
  });
})();
