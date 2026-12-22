/* Independent scale/rotation/opacity curves, stored non-destructively per clip. */
(() => {
'use strict';
const limits={scale:[.05,4,1,100,'크기','Scale','%'],rotation:[-180,180,0,1,'회전','Rotation','°'],
              opacity:[0,1,1,100,'불투명도','Opacity','%'],brightness:[-.5,.5,0,100,'밝기','Brightness','%'],saturation:[0,2,1,100,'채도','Saturation','%'],softFocus:[0,1,0,100,'소프트 블러 강도','Soft blur strength','%']};
const modes={linear:['직선','Linear'],easeIn:['천천히 시작','Ease in'],easeOut:['천천히 끝','Ease out'],
             smooth:['부드럽게','Ease in/out'],hold:['유지','Hold']};
const MAX_KEYS=16;
const text=(ko,en)=>window.CutStudioLocale?.locale?.()==='en-US'?en:ko;
const clamp=(v,l,h,d)=>Number.isFinite(v)?Math.max(l,Math.min(h,v)):d;
const round=(v,n)=>Math.round(v*10**n)/10**n;
const fmt=(v)=>String(round(v,3));
function normalize(values){
 const result={};
 if(!values||typeof values!=='object')return result;
 for(const [prop,[lo,hi,def]] of Object.entries(limits)){
  if(!Array.isArray(values[prop]))continue;
  const keys=new Map();
  for(const item of values[prop].slice(0,MAX_KEYS)){
   if(!item||!Number.isFinite(item.t))continue;
   const t=round(clamp(item.t,0,1,0),8);
   const k={t,v:round(clamp(item.v,lo,hi,def),8),ease:Object.hasOwn(modes,item.ease)?item.ease:'linear'};
   const a=clamp(item.curveA,0,1,0),b=clamp(item.curveB,0,1,1);
   if(b-a>2e-8&&(a!==0||b!==1))Object.assign(k,{curveA:a,curveB:b});
   keys.set(t,k);
  }
  if(keys.size)result[prop]=[...keys.values()].sort((a,b)=>a.t-b.t);
 }
 return result;
}
function ease(kind,t){
 if(kind==='easeIn')return t*t;
 if(kind==='easeOut')return t*(2-t);
 if(kind==='smooth')return t*t*(3-2*t);
 return t;
}
function one(keys,t){
 if(t<=keys[0].t)return keys[0].v;
 for(let i=0;i<keys.length-1;i++){
  const a=keys[i],b=keys[i+1];
  if(t>=b.t-1e-8)continue;
  if(a.ease==='hold')return a.v;
  const u=clamp((t-a.t)/(b.t-a.t),0,1,0),lo=a.curveA??0,hi=a.curveB??1;
  const eo=ease(a.ease,lo),er=ease(a.ease,hi)-eo;
  const p=er>1e-12?(ease(a.ease,lo+(hi-lo)*u)-eo)/er:u;
  return a.v+(b.v-a.v)*p;
 }
 return keys.at(-1).v;
}
function sample(keys,t){
 const out={};
 if(!keys)return out;
 for(const prop of Object.keys(limits))if(keys[prop]?.length)out[prop]=one(keys[prop],t);
 return out;
}
function split(keys,u){
 const all=normalize(keys),out=[{},{}];
 if(!Object.keys(all).length||!window.CutStudioMotion)return null;
 for(const [prop,seq] of Object.entries(all)){
  const [lo,hi]=limits[prop],size=hi-lo;
  const pair=window.CutStudioMotion.split(seq.map(({v,...k})=>({...k,x:(v-lo)/size,y:(v-lo)/size})),u);
  if(!pair)return null;
  for(let i=0;i<2;i++)out[i][prop]=pair[i].map(({x,y,...k})=>({...k,v:x*size+lo}));
 }
 return out.map(normalize);
}
const elem=(tag,t)=>{const e=document.createElement(tag);if(t)e.textContent=t;return e;};
const button=(t,f)=>{const b=elem('button',t);b.type='button';b.addEventListener('click',f);return b;};
let active='scale';
function render(root,clip,getTime,update){
 if(!root)return;
 let section=root.querySelector('#transform-keyframes');
 if(!clip||clip.kind==='audio'){section?.remove();return;}
 if(!section){
  if(!document.getElementById('cut-transform-styles')){
   const style=elem('style');style.id='cut-transform-styles';
   style.textContent='#transform-keyframes .tfk-controls{display:flex;gap:4px;flex-wrap:wrap;margin:5px 0}#transform-keyframes .tfk-row{display:grid;grid-template-columns:minmax(44px,1fr) minmax(44px,1fr);gap:5px;border-top:1px solid var(--line);padding-top:5px;margin-top:5px}#transform-keyframes .tfk-row label{font-size:10px}#transform-keyframes .tfk-actions{display:flex;gap:5px;grid-column:1/-1}#transform-keyframes select{min-width:0;flex:1}';
   document.head.append(style);
  }
  section=elem('section');section.className='ceiSection';section.id='transform-keyframes';
  const anchor=root.querySelector('#motion-keyframes');
  if(anchor)anchor.after(section);else root.append(section);
 }
 const all=normalize(clip.transformKeys);
 const allowColor=['image','video'].includes(clip.kind);
 if(['brightness','saturation','softFocus'].includes(active)&&!allowColor)active='scale';
 const locale=window.CutStudioLocale?.locale?.();
 const signature=JSON.stringify([clip.id,locale,active,all,clip.scale,clip.rotation,clip.opacity,clip.brightness,clip.saturation,clip.duration]);
 if(section.dataset.signature===signature)return;
 section.dataset.signature=signature;
 const title=elem('h3',text('변형·효과 키프레임','Transform & effect keyframes'));
 const hint=elem('p',text('키가 있는 속성은 기본값 대신 키의 값을 사용합니다.','Properties with keys use the keys rather than the base value.'));hint.className='ceiHint';
 if(active==='softFocus')hint.textContent=text('0%는 적용 안 함, 100%는 고정 범위 흐림입니다. 기존 가우시안 블러의 반경은 바꾸지 않아요.','0% disables this fixed-width blur; 100% applies its full strength. Gaussian blur radius is unchanged.');
 const controls=elem('div');controls.className='tfk-controls';
 const prop=elem('select');prop.setAttribute('aria-label',text('편집 속성','Property to animate'));
 for(const [id,[,,,,ko,en]] of Object.entries(limits)){
  if(['brightness','saturation','softFocus'].includes(id)&&!allowColor)continue;
  const o=elem('option',text(ko,en)+(all[id]?.length?' ('+all[id].length+')':''));o.value=id;prop.append(o);
 }
 prop.id='transform-key-property';prop.value=active;
 prop.addEventListener('change',()=>{active=prop.value;render(root,clip,getTime,update);});
 const keys=all[active]??[];
 const [lo,hi,def,mul,ko,en,suffix]=limits[active];
 const replace=next=>update(clip.id,{transformKeys:normalize({...all,[active]:next})});
 const add=button(text('재생 위치에 키 추가','Add key at playhead'),()=>{
  const time=typeof getTime==='function'?getTime():getTime;
  const t=round(clamp((time-clip.start)/clip.duration,0,1,0),6);
  if(keys.some(k=>Math.abs(k.t-t)<1e-6))return;
  const base=clamp(clip[active],lo,hi,def);
  const next=[...keys,{t,v:keys.length?one(keys,t):base,ease:'linear'}];
  if(!keys.length){
   if(t!==0)next.push({t:0,v:base,ease:'linear'});
   if(t!==1)next.push({t:1,v:base,ease:'linear'});
  }
  replace(next);
 });
 add.id='transform-key-add';add.disabled=keys.length>=MAX_KEYS;
 controls.append(prop,add);
 if(keys.length)controls.append(button(text('이 속성 키 지우기','Clear property keys'),()=>replace([])));
 section.replaceChildren(title,hint,controls);
 keys.forEach((k,i)=>{
  const row=elem('div');row.className='tfk-row';
  const patch=change=>replace(keys.map((v,j)=>j===i?{...v,...change}:v));
  for(const [field,label,min,max,coef,step] of [['t',text('시간 %','Time %'),0,100,100,.1],['v',text(ko,en)+' ('+suffix+')',lo*mul,hi*mul,mul,.1]]){
   const labelNode=elem('label',label);
   const input=elem('input');input.type='number';input.min=String(min);input.max=String(max);
   input.step=String(step);input.value=fmt(k[field]*coef);
   input.dataset.transformIndex=String(i);input.dataset.transformField=field;
   input.addEventListener('change',()=>{
    if(!Number.isFinite(input.valueAsNumber)){input.value=fmt(k[field]*coef);return;}
    const v=round(clamp(input.valueAsNumber,min,max,k[field]*coef)/coef,6);
    if(field==='t'&&keys.some((other,j)=>i!==j&&Math.abs(other.t-v)<1e-6)){input.value=fmt(k[field]*coef);return;}
    patch({[field]:v});
   });
   labelNode.append(input);row.append(labelNode);
  }
  const actions=elem('div');actions.className='tfk-actions';
  const easeMenu=elem('select');easeMenu.setAttribute('aria-label',text('다음 키까지의 전환','Easing to next key'));easeMenu.dataset.transformEase=String(i);
  for(const [id,label] of Object.entries(modes)){const o=elem('option',text(...label));o.value=id;easeMenu.append(o);}
  easeMenu.value=k.ease;easeMenu.disabled=i===keys.length-1;
  easeMenu.addEventListener('change',()=>patch({ease:easeMenu.value,curveA:0,curveB:1}));
  actions.append(easeMenu,button(text('삭제','Remove'),()=>replace(keys.filter((_,j)=>j!==i))));
  row.append(actions);section.append(row);
 });
}
window.CutStudioTransformKeys=Object.freeze({normalize,sample,split,render});
})();
