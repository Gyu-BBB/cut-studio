/* Same-track, screen-space wipes and color dips. Non-destructive metadata only. */
(() => {
'use strict';
const kinds={wipeLeft:['왼쪽에서 와이프','Wipe from left'],wipeRight:['오른쪽에서 와이프','Wipe from right'],
             wipeUp:['아래에서 위로 와이프','Wipe upward'],wipeDown:['위에서 아래로 와이프','Wipe downward'],
             dipBlack:['검정으로 전환','Dip to black'],dipWhite:['흰색으로 전환','Dip to white']};
const opaque=(c)=>c.opacity>0||c.opacity==null||c.transformKeys?.opacity?.length;
const visual=(c)=>c&&['image','video'].includes(c.kind);
const eps=.0001;
const word=(ko,en)=>window.CutStudioLocale?.locale?.()==='en-US'?en:ko;
function overlap(clip, clips, old){
 if(!visual(clip)||!visual(old)||!opaque(old)||clip.trackId!==old.trackId||
    clips.findIndex(c=>c.id===old.id)>=clips.findIndex(c=>c.id===clip.id)) return null;
 const start=clip.start,end=old.start+old.duration,duration=end-start;
 if(old.start>=start-eps||duration<.016||duration>8+eps||end>start+clip.duration+eps) return null;
 if(clips.some(c=>c.trackId===clip.trackId&&c.id!==clip.id&&c.id!==old.id&&c.start<end-eps&&c.start+c.duration>start+eps))
  return null;
 return {id:old.id,duration:Math.round(duration*1e8)/1e8};
}
function active(clip,clips){
 const item=clip?.transition;
 if(!item||!Object.hasOwn(kinds,item.kind)||!Number.isFinite(item.duration))return null;
 const partner=overlap(clip,clips,clips.find(c=>c.id===item.fromId));
 return partner&&Math.abs(partner.duration-item.duration)<eps?item:null;
}
function wash(draw, color, amount, w,h){
 if(amount<=0)return;
 draw.save();draw.globalAlpha=Math.min(1,amount);draw.fillStyle=color;draw.fillRect(0,0,w,h);draw.restore();
}
function begin(draw,clip,enabled,t,w,h){
 const transition=active(clip,enabled);
 if(!transition || t<clip.start-eps||t>=clip.start+transition.duration)return null;
 const k=transition.kind,p=Math.max(0,Math.min(1,(t-clip.start)/transition.duration));
 if(k.startsWith('wipe')){
  draw.save();draw.beginPath();
  if(k==='wipeLeft')draw.rect(0,0,w*p,h);
  else if(k==='wipeRight')draw.rect(w*(1-p),0,w*p,h);
  else if(k==='wipeDown')draw.rect(0,0,w,h*p);
  else draw.rect(0,h*(1-p),w,h*p);
  draw.clip();
  return {clipped:true};
 }
 const color=k==='dipBlack'?'#000':'#fff';
 if(p<.5){wash(draw,color,2*p,w,h);return {skip:true};}
 return {color,amount:2*(1-p)};
}
function end(draw,state,w,h){
 if(state?.clipped) draw.restore();
 else if(state?.color) wash(draw,state.color,state.amount,w,h);
}
const el=(tag,s)=>{const n=document.createElement(tag);if(s)n.textContent=s;return n;};
const btn=(s,f)=>{const n=el('button',s);n.type='button';n.addEventListener('click',f);return n;};
function render(root,clip,clips,update){
 if(!root)return;
 let section=root.querySelector('#cut-transitions');
 if(!visual(clip)){section?.remove();return;}
 if(!section){
  if(!document.getElementById('cut-trans-style')){
   const style=el('style');style.id='cut-trans-style';
   style.textContent='#cut-transitions .trs-row{display:grid;gap:5px;margin:6px 0}#cut-transitions select{min-width:0;width:100%}#cut-transitions .trs-actions{display:flex;gap:4px;flex-wrap:wrap}';
   document.head.append(style);
  }
  section=el('section');section.id='cut-transitions';section.className='ceiSection';
  const anchor=root.querySelector('[data-clip-field="fadeIn"]')?.closest('.ceiSection');
  if(anchor)anchor.after(section);else root.append(section);
 }
 const choice=clips.map(c=>overlap(clip,clips,c)).find(Boolean);
 const locale=window.CutStudioLocale?.locale?.();
 const signature=JSON.stringify([clip.id,clip.fadeIn,choice,clip.transition,locale]);
 if(section.dataset.signature===signature)return;
 section.dataset.signature=signature;
 const current=active(clip,clips);
 const title=el('h3',word('와이프·디프 전환','Wipe & dip transitions'));
 const hint=el('p');hint.className='ceiHint';
 hint.textContent=!choice?word('같은 트랙의 앞 클립과 겹치세요. 겹침은 두 사진·영상만, 최대 8초입니다.','Overlap with one earlier clip on the same track, up to eight seconds.')
  :word('겹침 길이: ','Overlap: ')+choice.duration.toFixed(2)+word('초',' s');
 if(clip.transition&&!current)hint.textContent+=' '+word('기존 전환은 현재 배치에서 재생하지 않습니다.','The previous transition no longer matches this edit.');
 const row=el('div');row.className='trs-row';
 const select=el('select');select.id='cut-transition-kind';select.disabled=!choice;
 select.setAttribute('aria-label',word('전환 종류','Transition type'));
 for(const [kind,labels] of Object.entries(kinds)){
  const option=el('option',word(...labels));option.value=kind;select.append(option);
 }
 if(current)select.value=current.kind;
 const actions=el('div');actions.className='trs-actions';
 const apply=btn(word('선택한 전환 적용','Apply transition'),()=>{
  if(!choice||!Object.hasOwn(kinds,select.value))return;
  update(clip.id,{transition:{kind:select.value,fromId:choice.id,duration:choice.duration},fadeIn:0});
 });
 apply.id='cut-transition-apply';apply.disabled=!choice;
 actions.append(apply);
 if(clip.transition){
  const remove=btn(word('전환 제거','Remove transition'),()=>update(clip.id,{transition:null}));
  remove.id='cut-transition-remove';actions.append(remove);
 }
 row.append(select,actions);section.replaceChildren(title,hint,row);
}
window.CutStudioTransitions=Object.freeze({active,begin,end,render});
})();
