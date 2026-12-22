/* Non-destructive photo gallery; no project state change before Apply. */
(() => {
'use strict';
const kinds=['photoGray','posterize','photoEmboss','privacyMosaic'];
const labels=[['흑백','Black and white'],['포스터화','Posterize'],['엠보스','Emboss'],['픽셀화','Pixelate']];
const word=(ko,en)=>document.documentElement.lang==='en'?en:ko;
const node=(tag,parent,id,label)=>{const n=document.createElement(tag);if(id)n.id=id;if(label)n.textContent=label;parent?.append(n);return n;};
function render(root,c,getURL,update){
 const old=root.querySelector('#photo-filter-gallery');
 if(c?.kind!=='image'){old?.remove();return;}
 const existing=c.effects??[],signature=JSON.stringify([c.id,c.assetId,existing,document.documentElement.lang]);
 if(old?.dataset.signature===signature)return;
 const opened=Boolean(old?.open);old?.remove();
 const details=node('details',root,'photo-filter-gallery');details.dataset.signature=signature;details.className='ceiSection';
 node('summary',details,null,word('사진 필터 갤러리','Photo filter gallery'));
 const hint=node('p',details,null,word('선택한 사진의 효과 스택을 전후로 비교합니다. 마스크·LUT·기하 변형은 이 썸네일에 포함하지 않습니다.','Compare this photo’s effect stack before and after. Thumbnails omit masks, LUT, and geometric transforms.'));
 hint.className='ceiHint';
 const gate=node('p',details,'photo-filter-status');gate.className='ceiHint';gate.setAttribute('role','status');
 const grid=node('div',details);grid.className='ceiGrid';
 const compare=node('div',details);compare.className='ceiGrid';
 const displays=['before','after'].map((k,i)=>{
  const cell=node('div',compare);
  node('span',cell,null,i?word('후보 효과 후','After candidate'):word('현재 효과','Current effects'));
  const cv=node('canvas',cell,'photo-'+k);
  cv.style.cssText='width:100%;display:block;background:#101114';cv.width=180;cv.height=100;
  return cv;
 });
 const fx=window.CutStudioFx,image=new Image();
 let chosen=0,busy=false,loaded=false,candidate=null;
 const available=()=>existing.length<8&&fx;
 const add=node('button',details,'photo-filter-apply',word('선택한 필터 적용','Apply selected filter'));add.type='button';add.disabled=true;
 function letterbox(target,src){
  const ctx=target.getContext('2d');ctx.clearRect(0,0,target.width,target.height);
  const w=src.naturalWidth||src.width,h=src.naturalHeight||src.height,d=Math.min(target.width/w,target.height/h);
  ctx.imageSmoothingEnabled=false;
  ctx.drawImage(src,(target.width-w*d)/2,(target.height-h*d)/2,w*d,h*d);
 }
 function getFilter(i){
  const f=fx.create(kinds[i]);
  if(i===3)Object.assign(f,{mosaicSize:8,mosaicLeft:0,mosaicTop:0,mosaicWidth:100,mosaicHeight:100});
  return f;
 }
 function draw(target,chain){
  const output=fx.apply(image,image.naturalWidth,image.naturalHeight,1,chain);
  if(output===image&&chain.some(fx.effective)){
   target.getContext('2d').clearRect(0,0,target.width,target.height);
   return false;
  }
  letterbox(target,output);return true;
 }
 function show(){
  if(!loaded||!details.isConnected||!details.open)return;
  candidate=getFilter(chosen);
  const before=draw(displays[0],existing),after=draw(displays[1],[...existing,candidate]);
  add.disabled=!(before&&after&&available());
  gate.textContent=before&&after
   ?available()?'':word('효과는 최대 8개까지 적용할 수 있어요.','A clip supports up to eight effects.')
   :word('효과 미리보기를 표시하지 못했어요.','The effect preview is unavailable.');
  for(let i=0;i<buttons.length;i++)buttons[i].setAttribute('aria-pressed',String(i===chosen));
 }
 const canvases=[],buttons=labels.map((l,i)=>{
  const button=node('button',grid,'photo-pick-'+i);button.type='button';
  button.style.cssText='display:grid;gap:3px;min-width:0';
  const cv=node('canvas',button);cv.style.cssText='width:100%;display:block;background:#101114';cv.width=84;cv.height=48;canvases.push(cv);
  node('span',button,null,word(...l));button.setAttribute('aria-pressed',String(i===chosen));
  button.addEventListener('click',()=>{chosen=i;show();});return button;
 });
 function enter(){
  if(!details.isConnected||!details.open||busy||!fx)return;
  if(loaded){canvases.forEach((cv,i)=>draw(cv,[...existing,getFilter(i)]));show();return;}
  const href=getURL();
  if(!href){gate.textContent=word('사진을 찾지 못했어요.','Could not find the photo.');return;}
  busy=true;image.onload=()=>{
   busy=false;loaded=true;if(!details.isConnected||!details.open)return;
   canvases.forEach((cv,i)=>draw(cv,[...existing,getFilter(i)]));show();
  };
  image.onerror=()=>{busy=false;gate.textContent=word('사진을 읽을 수 없어요.','Could not read the photo.');};
  image.src=href;
 }
 add.addEventListener('click',()=>{if(!add.disabled&&candidate&&available())update(c.id,{effects:[...existing,candidate]});});
 details.addEventListener('toggle',enter);
 if(opened)details.open=true;
}
window.CutStudioPhotoGallery=Object.freeze({render});
})();
