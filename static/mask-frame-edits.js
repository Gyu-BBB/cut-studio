(() => {
'use strict';
const MAX=32;
const text=(ko,en)=>document.documentElement.lang==='en'?en:ko;
const frame=(t,fps)=>Math.round((t||0)*fps);
const available=c=>c?.kind==='video'&&['rectangle','ellipse'].includes(c.maskShape)&&
 (!c.ratePercent||c.ratePercent===100)&&c.freezeAt==null&&!c.reverseVideo&&!c.speedCurve;
function at(c,t,fps){
 if(!c.maskFrameEdits?.length||!available(c))return null;
 const n=Math.floor((t-c.start)*fps+1e-6);
 return c.maskFrameEdits.find(r=>r.frame===n)??null;
}
function render(root,c,fps,getTime,update){
 const id='mask-frame-corrections', section=root.querySelector('#'+id);
 if(!available(c)){section?.remove();return;}
 const signature=JSON.stringify([c.id,c.start,c.duration,c.maskFrameEdits,c.maskKeys,fps,document.documentElement.lang]);
 if(section?.dataset.signature===signature)return;
 section?.remove();
 const el=(tag,parent,id,val)=>{const n=document.createElement(tag);if(id)n.id=id;if(val)n.textContent=val;parent?.append(n);return n;};
 const box=el('section',root,id);box.dataset.signature=signature;box.className='ceiSection';
 el('h3',box,null,text('프레임별 마스크 보정','Frame mask corrections'));
 el('p',box,null,text('클립 상대 프레임(0부터, 끝 포함)의 중심만 보정합니다. 원래 추적 키는 바뀌지 않습니다.','Override just the center on these clip-relative frames (zero-based, end included). Original tracking keys stay unchanged.')).className='ceiHint';
 const grid=el('div',box);grid.className='ceiGrid';
 const last=frame(c.duration,fps)-1;
 const initial=Math.max(0,Math.min(last,frame(getTime()-c.start,fps)));
 function input(label,id,max,initial,step){
  const l=el('label',grid);l.className='ceiField';el('span',l,null,label);
  const n=el('input',l,id);n.type='number';n.min='0';n.max=String(max);n.step=String(step);n.value=String(initial);
  return n;
 }
 const first=input(text('시작 프레임','Start frame'),'mask-fix-first',last,initial,1);
 const end=input(text('끝 프레임','End frame'),'mask-fix-last',last,initial,1);
 const initialCenter=(i)=>at(c,c.start+i/fps,fps)??window.CutStudioMotion?.sample(c.maskKeys,Math.min(1,i/(last+1)))??{x:c.maskX,y:c.maskY};
 const base=initialCenter(initial);
 const x=input(text('중심 X (%)','Center X (%)'),'mask-fix-x',100,Math.round((base.x??.5)*1000)/10,.1);
 const y=input(text('중심 Y (%)','Center Y (%)'),'mask-fix-y',100,Math.round((base.y??.5)*1000)/10,.1);
 const status=el('p',box,'mask-fix-status');status.className='ceiHint'; status.role='status';
 const count=c.maskFrameEdits?.length??0;
 status.textContent=text(count+'개 보정 프레임 / 최대 '+MAX+'개',count+' corrected frames / '+MAX+' maximum');
 function button(id,ko,en,click){const b=el('button',grid,id,text(ko,en));b.type='button';b.addEventListener('click',click);return b;}
 button('mask-fix-playhead','재생 위치에서 선택','Use playhead',()=>{
  const i=frame(getTime()-c.start,fps);
  if(i<0||i>last){status.textContent=text('재생 위치가 이 클립 밖입니다.','Playhead is outside this clip.');return;}
  first.value=end.value=String(i);
  const b=initialCenter(i);x.value=String(Math.round(b.x*1000)/10);y.value=String(Math.round(b.y*1000)/10);
 });
 function edit(remove){
  const a=first.valueAsNumber,b=end.valueAsNumber;
  if(!Number.isInteger(a)||!Number.isInteger(b)||a<0||b<a||b>last||b-a>=MAX){
   status.textContent=text('클립 안의 연속 프레임을 최대 32개 선택하세요.','Choose up to 32 consecutive frames inside the clip.');return;
  }
  const u=x.valueAsNumber/100,v=y.valueAsNumber/100;
  if(!remove&&(!Number.isFinite(u)||u<0||u>1||!Number.isFinite(v)||v<0||v>1)){
   status.textContent=text('중심 좌표는 0~100%이어야 합니다.','Center coordinates must be 0–100%.');return;
  }
  const rows=(c.maskFrameEdits??[]).filter(r=>r.frame<a||r.frame>b);
  if(!remove){
   if(rows.length+b-a+1>MAX){status.textContent=text('이 클립은 보정 프레임을 최대 32개 저장할 수 있어요.','This clip can store up to 32 corrected frames.');return;}
   for(let i=a;i<=b;i++)rows.push({frame:i,x:u,y:v});
  }
  rows.sort((a,b)=>a.frame-b.frame);
  if(JSON.stringify(rows)!==JSON.stringify(c.maskFrameEdits??[]))update(c.id,{maskFrameEdits:rows});
 }
 button('mask-fix-apply','보정 적용','Apply correction',()=>edit(false));
 button('mask-fix-clear','선택 범위 보정 지우기','Clear selected corrections',()=>edit(true)).disabled=!count;
 button('mask-fix-clear-all','보정 모두 지우기','Clear all corrections',()=>update(c.id,{maskFrameEdits:[]})).disabled=!count;
}
window.CutStudioMaskFrames=Object.freeze({at,render});
})();
