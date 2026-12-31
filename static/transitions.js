/* Same-track wipes, color dips and spatial transitions. Non-destructive metadata only. */
(() => {
'use strict';
const kinds={wipeLeft:['왼쪽에서 와이프','Wipe from left'],wipeRight:['오른쪽에서 와이프','Wipe from right'],
             wipeUp:['아래에서 위로 와이프','Wipe upward'],wipeDown:['위에서 아래로 와이프','Wipe downward'],
             dipBlack:['검정으로 전환','Dip to black'],dipWhite:['흰색으로 전환','Dip to white'],matchMove:['모션 연결','Motion match'],dissolve:['교차 디졸브','Cross dissolve']};
const directions={Left:[-1,0,'왼쪽에서','from left'],Right:[1,0,'오른쪽에서','from right'],
                  Up:[0,1,'아래에서 위로','upward'],Down:[0,-1,'위에서 아래로','downward']};
for(const [d,[,,ko,en]] of Object.entries(directions)){
 kinds['push'+d]=[ko+' 푸시','Push '+en];
 kinds['slide'+d]=[ko+' 슬라이드','Slide '+en];
}
const spatial=kind=>typeof kind==='string'&&(/^(push|slide)(Left|Right|Up|Down)$/).test(kind);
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
 const total=item.overlapDuration??item.duration;
 return partner&&item.duration>=.016&&item.duration<=total&&Math.abs(partner.duration-total)<eps?item:null;
}
const orderOf=tracks=>Object.fromEntries(tracks.map((t,i)=>[t.id,{...t,order:i}]));
function lowerVisual(clip,transition,clips,tracks){
 const order=tracks?.[clip.trackId]?.order;
 const start=clip.start,end=start+transition.duration;
 return clips.some(c=>c.kind!=='audio'&&!tracks?.[c.trackId]?.muted&&tracks?.[c.trackId]?.order<order&&opaque(c)&&
   c.start<end-eps&&c.start+c.duration>start+eps);
}
function spatialAt(clips,t){
 return clips.some(c=>(spatial(c.transition?.kind)||c.transition?.kind==='matchMove')&&t>=c.start-eps&&t<c.start+c.transition.duration-eps&&active(c,clips));
}
let copyCanvas,copyCtx;
function shiftScene(draw,dx,dy,w,h,layer){
 if(!dx&&!dy)return;
 if(!copyCanvas){
  copyCanvas=document.createElement('canvas');copyCtx=copyCanvas.getContext('2d');
 }
 if(!copyCtx)return;
 if(copyCanvas.width!==w)copyCanvas.width=w;
 if(copyCanvas.height!==h)copyCanvas.height=h;
 copyCtx.clearRect(0,0,w,h);
 copyCtx.drawImage(draw.canvas,0,0,w,h);
 draw.save();
 if(layer)draw.clearRect(0,0,w,h);else{draw.fillStyle='#000';draw.fillRect(0,0,w,h);}
 draw.drawImage(copyCanvas,dx,dy);
 draw.restore();
}
function wash(draw, color, amount, w,h){
 if(amount<=0)return;
 draw.save();draw.globalAlpha=Math.min(1,amount);draw.fillStyle=color;draw.fillRect(0,0,w,h);draw.restore();
}
function begin(draw,clip,enabled,t,w,h,tracks,layer=false){
 const transition=active(clip,enabled);
 if(!transition || t<clip.start-eps||t>=clip.start+transition.duration)return null;
 const k=transition.kind,p=Math.max(0,Math.min(1,(t-clip.start)/transition.duration));
 if(k==='dissolve')return {opacityFactor:p};
 if(k==='matchMove')return {match:true,p,dx:transition.dx,dy:transition.dy};
 if(spatial(k)){
  if(lowerVisual(clip,transition,enabled,tracks))return null;
  const push=k.startsWith('push'),[dx,dy]=directions[k.slice(push?4:5)];
  if(push)shiftScene(draw,Math.round(-dx*w*p),Math.round(-dy*h*p),w,h,layer);
  return {offsetX:Math.round(dx*w*(1-p)),offsetY:Math.round(dy*h*(1-p))};
 }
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
function render(root,clip,clips,update,allTracks=[],fps=30,project){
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
 const maxFrames=choice?Math.floor((choice.duration+1e-8)*fps):0;
 const blocked=Boolean(choice&&lowerVisual(clip,choice,clips,orderOf(allTracks)));
 const matchApi=window.CutStudioMotionMatch;
 const matchOk=Boolean(project&&choice&&matchApi.supported(clip,clips.find(q=>q.id===choice.id),project)&&!blocked);
 const signature=JSON.stringify([matchOk,clip.id,clip.fadeIn,choice,clip.transition,locale,blocked,fps]);
 if(section.dataset.signature===signature)return;
 section.dataset.signature=signature;
 const current=active(clip,clips);
 const title=el('h3',word('전환 효과 라이브러리','Transition library'));
 const hint=el('p');hint.className='ceiHint';
 hint.textContent=!choice?word('같은 트랙의 앞 클립과 겹치세요. 겹침은 두 사진·영상만, 최대 8초입니다.','Overlap with one earlier clip on the same track, up to eight seconds.')
  :word('겹침 길이: ','Overlap: ')+choice.duration.toFixed(2)+word('초',' s');
 if(blocked)hint.textContent+=' '+word('아래 영상 트랙과 겹쳐 푸시·슬라이드를 사용할 수 없어요.','Push and slide are unavailable where a lower visual layer overlaps.');
 if(clip.transition&&!current)hint.textContent+=' '+word('기존 전환은 현재 배치에서 재생하지 않습니다.','The previous transition no longer matches this edit.');
 const row=el('div');row.className='trs-row';
 const select=el('select');select.id='cut-transition-kind';select.disabled=!choice;
 select.setAttribute('aria-label',word('전환 종류','Transition type'));
 const families={wipe:['와이프','Wipe'],push:['밀기','Push'],slide:['슬라이드','Slide'],dip:['색으로 전환','Dip to color'],match:['모션','Motion'],dissolve:['디졸브','Dissolve']};
 for(const [family,labels] of Object.entries(families)){
  const group=el('optgroup');group.label=word(...labels);
  for(const [kind,labels] of Object.entries(kinds)){
   if(!kind.startsWith(family))continue;
   const option=el('option',word(...labels));option.value=kind;option.disabled=blocked&&spatial(kind);group.append(option);
  }
  select.append(group);
 }
 const durationLabel=el('label',word('전환 길이 (프레임)','Transition duration (frames)'));
 const frames=el('input');frames.id='cut-transition-frames';frames.type='number';frames.min='1';frames.step='1';frames.max=String(maxFrames);
 frames.disabled=maxFrames<1;frames.value=maxFrames?String(Math.min(maxFrames,Math.max(1,Math.round((clip.transition?.duration??choice.duration)*fps)))):'';
 durationLabel.append(frames);
 const warn=el('p');warn.setAttribute('role','status');warn.className='ceiHint';
 if(current&&!(blocked&&spatial(current.kind)))select.value=current.kind;
 const controls=el('div');controls.className='trs-row';
 const field=(name,ko,en,value)=>{
  const l=el('label',word(ko,en)),n=el('input');
  n.id='cut-motion-'+name;n.type='number';n.min='-15';n.max='15';n.step='.1';n.value=String(value);
  l.append(n);controls.append(l);return n;
 };
 const dx=field('x','기준점 가로 차이 (%)','Landmark X change (%)',(current?.dx??0)*100);
 const dy=field('y','기준점 세로 차이 (%)','Landmark Y change (%)',(current?.dy??0)*100);
 const guide=el('p',word('같은 기준점의 다음 클립 위치에서 앞 클립 위치를 뺀 값을 입력하세요. 오른쪽·아래가 양수입니다. 가장자리는 늘어날 수 있어요.',
                          'Enter the same landmark’s incoming position minus its outgoing position. Right/down are positive. Edges may stretch.'));
 guide.className='ceiHint';controls.append(guide);
 const toggle=()=>{controls.hidden=select.value!=='matchMove';warn.textContent=!controls.hidden&&!matchOk?matchApi.warning():'';};
 select.addEventListener('change',toggle);toggle();
 const actions=el('div');actions.className='trs-actions';
 const apply=btn(word('선택한 전환 적용','Apply transition'),()=>{
  if(!choice||!Object.hasOwn(kinds,select.value)||blocked&&spatial(select.value))return;
  const requested=frames.valueAsNumber;
  if(!Number.isInteger(requested)||requested<1||requested>maxFrames){
   warn.textContent=word('전환 길이는 1~'+maxFrames+' 프레임으로 입력하세요.','Enter a transition duration from 1 to '+maxFrames+' frames.');
   return;
  }
  let match={};
  if(select.value==='matchMove'){
   if(!matchOk){warn.textContent=matchApi.warning();return;}
   const x=dx.valueAsNumber,y=dy.valueAsNumber;
   if(!Number.isFinite(x)||!Number.isFinite(y)||Math.max(Math.abs(x),Math.abs(y))>15||!(x||y)||requested/fps<.25||requested/fps>2){
    warn.textContent=word('기준점 차이는 ±15% 이내(0,0 제외), 길이는 0.25~2초로 지정하세요.','Use a nonzero offset within ±15% and a duration of 0.25–2 seconds.');return;
   }
   match={dx:x/100,dy:y/100};
  }
  warn.textContent='';
  const duration=Math.min(choice.duration,Math.round(requested/fps*1e8)/1e8);
  update(clip.id,{transition:{kind:select.value,fromId:choice.id,duration,...match,...(Math.abs(choice.duration-duration)<eps?{}:{overlapDuration:choice.duration})},fadeIn:0});
 });
 apply.id='cut-transition-apply';apply.disabled=maxFrames<1;
 actions.append(apply);
 if(clip.transition){
  const remove=btn(word('전환 제거','Remove transition'),()=>update(clip.id,{transition:null}));
  remove.id='cut-transition-remove';actions.append(remove);
 }
 row.append(select,durationLabel,controls,warn,actions);section.replaceChildren(title,hint,row);
}
window.CutStudioTransitions=Object.freeze({active,begin,end,render,spatialAt});
})();
