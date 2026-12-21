/* Audio-only, same-track overlap transitions; do not modify source gain/FX or visuals. */
(() => {
'use strict';
const eps=.0001;
const label=(ko,en)=>window.CutStudioLocale?.locale?.()==='en-US'?en:ko;
const names={power:['동일 전력','Equal power'],gain:['동일 이득','Equal gain']};
const el=(tag,text)=>{const e=document.createElement(tag);if(text)e.textContent=text;return e;};
const button=(text,handler)=>{const e=el('button',text);e.type='button';e.addEventListener('click',handler);return e;};
function geometry(old,next,clips){
 if(old?.kind!=='audio'||next?.kind!=='audio'||next.trackId!==old.trackId)return null;
 const start=next.start,end=old.start+old.duration,duration=end-start;
 if(start<=old.start+eps||end>=next.start+next.duration-eps||duration<.016||duration>120+eps)return null;
 if(clips.some(c=>c.id!==old.id&&c.id!==next.id&&c.trackId===next.trackId&&c.start<end-eps&&c.start+c.duration>start+eps))return null;
 return {start,end,duration,fromId:old.id};
}
function configured(clip,clips,byId){
 const tr=clip.audioCrossfade;
 if(!tr||!Object.hasOwn(names,tr.kind)||!Number.isFinite(tr.duration))return null;
 const overlap=geometry(byId?.get(tr.fromId)??clips.find(x=>x.id===tr.fromId),clip,clips);
 if(!overlap||Math.abs(overlap.duration-tr.duration)>eps)return null;
 return {...overlap,kind:tr.kind};
}
function intervals(clips){
 const byId=new Map(clips.map(c=>[c.id,c])), map=new Map();
 const add=(id,fade)=>{if(!map.has(id))map.set(id,[]);map.get(id).push(fade);};
 for(const clip of clips){
  const tr=configured(clip,clips,byId);if(!tr)continue;
  add(clip.id,{...tr,direction:'in'});add(tr.fromId,{...tr,direction:'out'});
 }
 return map;
}
function envelope(fades,t){
 let gain=1;
 for(const f of fades??[]){
  const u=Math.min(1,Math.max(0,(t-f.start)/f.duration));
  const g=f.direction==='in'?u:1-u;
  gain*=f.kind==='power'?Math.sin(Math.PI*.5*g):g;
 }
 return gain;
}
function render(root,clip,clips,update){
 if(!root)return;
 let box=root.querySelector('#audio-crossfade-controls');
 if(clip?.kind!=='audio'){box?.remove();return;}
 if(!box){
  if(!document.getElementById('cut-audio-crossfade-style')){
   const style=el('style');style.id='cut-audio-crossfade-style';
   style.textContent='#audio-crossfade-controls .ax-row{display:flex;flex-wrap:wrap;align-items:center;gap:5px;margin:6px 0}#audio-crossfade-controls select{width:100%}';
   document.head.append(style);
  }
  box=el('section');box.id='audio-crossfade-controls';box.className='ceiSection';
  const anchor=root.querySelector('[data-clip-field="audioFadeIn"]')?.closest('.ceiSection');
  if(anchor)anchor.after(box);else root.append(box);
 }
 const tr=configured(clip,clips);
 const partner=clips.map(q=>geometry(q,clip,clips)).find(Boolean);
 const signature=JSON.stringify([clip.id,clip.audioCrossfade,partner,tr,window.CutStudioLocale?.locale?.()]);
 if(box.dataset.signature===signature)return;
 box.dataset.signature=signature;
 const hint=el('p');hint.className='ceiHint';
 hint.textContent=partner?label('겹친 구간: ','Overlap: ')+partner.duration.toFixed(2)+label('초. 화면에는 영향이 없어요.',' s. Picture is unchanged.')
  :label('같은 오디오 트랙에서 앞 음원의 끝과 뒤 음원의 시작만 겹치세요. 중첩된 세 번째 클립은 지원하지 않아요.',
         'Overlap the end of one audio clip with the start of the next on the same audio track. A third clip is not supported.');
 if(clip.audioCrossfade&&!tr)hint.textContent+=' '+label('배치가 바뀌어 기존 전환은 재생하지 않아요.','The previous transition is inactive because the overlap changed.');
 const menu=el('select');menu.id='audio-crossfade-kind';menu.disabled=!partner;menu.setAttribute('aria-label',label('오디오 크로스페이드 유형','Audio crossfade curve'));
 for(const [k,labels] of Object.entries(names)){const o=el('option',label(...labels));o.value=k;menu.append(o);}
 if(tr)menu.value=tr.kind;
 const actions=el('div');actions.className='ax-row';
 const apply=button(label('크로스페이드 적용','Apply crossfade'),()=>{
  if(!partner||!Object.hasOwn(names,menu.value))return;
  const def={fromId:partner.fromId,duration:Math.round(Math.min(120,partner.duration)*1e8)/1e8,kind:menu.value};
  if(!tr||tr.kind!==def.kind)update(clip.id,{audioCrossfade:def});
 });
 apply.id='audio-crossfade-apply';apply.disabled=!partner;
 actions.append(menu,apply);
 if(clip.audioCrossfade){
  const remove=button(label('크로스페이드 제거','Remove crossfade'),()=>update(clip.id,{audioCrossfade:null}));
  remove.id='audio-crossfade-remove';actions.append(remove);
 }
 box.replaceChildren(el('h3',label('오디오 크로스페이드','Audio crossfade')),hint,actions);
}
window.CutStudioAudioCrossfade=Object.freeze({intervals,envelope,render});
})();

