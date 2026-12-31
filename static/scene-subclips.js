/* Exact validation of bounded hard-cut reference-subclip suggestions. */
(function(root){
 'use strict';
 const fields=['assetId','fps','metadataSha256','sourceFrames','sourceSha256'];
 const id=/^[0-9a-f]{32}$/,hex=/^[0-9a-f]{64}$/,rowId=/^[A-Za-z0-9_-]{1,64}$/;
 const keys=(a,b)=>a&&typeof a==='object'&&!Array.isArray(a)&&Object.keys(a).sort().join(',')===b;
 // Native subclips use Python Unicode casefold. JS locale lowercasing
 // is NOT equivalent. Restrict this optional generator to ASCII printable
 // characters and precomposed Hangul syllables, whose casefold is exactly
 // ASCII A–Z lowering plus unchanged Hangul. Other existing names refuse.
 const safeFold=name=>typeof name==='string'&&/^[\x20-\x7e\uac00-\ud7a3]{1,48}$/.test(name)&&name===name.trim()&&name===name.normalize('NFC')?
   name.replace(/[A-Z]/g,c=>String.fromCharCode(c.charCodeAt(0)+32)):null;
 function existingNames(existing,assetId){
  if(!Array.isArray(existing)||existing.length>64)return null;
  const names=new Set(),ids=new Set();
  for(const r of existing){if(!r||r.assetId!==assetId||typeof r.id!=='string'||!rowId.test(r.id)||ids.has(r.id))return null;
   const name=safeFold(r.name);if(name===null||names.has(name))return null;
   names.add(name);ids.add(r.id);
  }
  return {names,ids};
 }
 const binding=(b,assetId,fps,max)=>keys(b,fields.join(','))&&id.test(b.assetId)&&b.assetId===assetId&&b.fps===fps&&[24,25,30,50,60].includes(fps)&&Number.isInteger(b.sourceFrames)&&b.sourceFrames>=2&&b.sourceFrames<=Math.min(240,8*fps,max)&&typeof b.sourceSha256==='string'&&hex.test(b.sourceSha256)&&typeof b.metadataSha256==='string'&&hex.test(b.metadataSha256);
 function proposal(plan,assetId,fps,maxFrames,existing,english){
  if(!keys(plan,'algorithm,binding,ranges,threshold')||plan.algorithm!=='rgb-mean-hard-cut-v1'||plan.threshold!==50||
     !Number.isSafeInteger(maxFrames)||!binding(plan.binding,assetId,fps,maxFrames)||!Array.isArray(plan.ranges)||
     plan.ranges.length>12)return null;
  const checked=existingNames(existing,assetId);if(!checked||plan.ranges.length+existing.length>64)return null;
  if(!plan.ranges.length)return {binding:{...plan.binding},rows:[]};
  if(plan.ranges.length<2)return null;
  const {names}=checked,rows=[];let end=0,seq=1;
  for(const r of plan.ranges){
   if(!keys(r,'inFrame,outFrame')||!Number.isInteger(r.inFrame)||!Number.isInteger(r.outFrame)||r.inFrame!==end||
      r.outFrame-r.inFrame<2||r.outFrame>plan.binding.sourceFrames)return null;
   let name;do{if(seq>76)return null;name=(english?'Scene ':'장면 ')+String(seq++).padStart(2,'0');}while(names.has(safeFold(name)));
   names.add(safeFold(name));rows.push({name,inFrame:r.inFrame,outFrame:r.outFrame});end=r.outFrame;
  }
  if(end!==plan.binding.sourceFrames)return null;
  return {binding:{...plan.binding},rows};
 }
 function finalize(p,fresh,existing,idFactory){
  if(!keys(p,'binding,rows')||!p.binding||!Array.isArray(p.rows)||!p.rows.length||!binding(fresh,p.binding.assetId,p.binding.fps,p.binding.sourceFrames)||!fields.every(k=>fresh[k]===p.binding[k])||
     typeof idFactory!=='function')return null;
  const checked=existingNames(existing,fresh.assetId);if(!checked||existing.length+p.rows.length>64)return null;
  const {ids:seen,names}=checked,rows=[];
  for(const r of p.rows){const name=safeFold(r.name);if(name===null||names.has(name))return null;const rid=idFactory();if(typeof rid!=='string'||!rowId.test(rid)||seen.has(rid))return null;
   seen.add(rid);names.add(name);rows.push({...fresh,id:rid,name:r.name,inFrame:r.inFrame,outFrame:r.outFrame});}
  return rows;
 }
 const api=Object.freeze({proposal,finalize});if(typeof module==='object'&&module.exports)module.exports=api;if(root)root.CutStudioSceneSubclips=api;
})(typeof window==='object'?window:null);
