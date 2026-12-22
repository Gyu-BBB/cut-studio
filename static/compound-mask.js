(() => {
'use strict';
const STEPS=8, word=(ko,en)=>document.documentElement.lang==='en'?en:ko;
const cached=new Map(), layer=document.createElement('canvas'), layerCtx=layer.getContext('2d');
const ops={union:['더하기','Add / union'],subtract:['빼기','Subtract'],intersect:['교차','Intersect']};
function ellipse(cx,cy,rx,ry){
 const m=.552285;return [[cx+rx,cy,cx+rx,cy-ry*m,cx+rx,cy+ry*m],
 [cx,cy+ry,cx+rx*m,cy+ry,cx-rx*m,cy+ry],
 [cx-rx,cy,cx-rx,cy+ry*m,cx-rx,cy-ry*m],
 [cx,cy-ry,cx-rx*m,cy-ry,cx+rx*m,cy-ry]];
}
const defaults=()=>[ellipse(.37,.5,.25,.33),ellipse(.63,.5,.25,.33)];
function flatten(path){
 const result=[];
 for(let j=0;j<path.length;j++){
  const a=path[j],b=path[(j+1)%path.length];
  for(let i=0;i<STEPS;i++){
   const t=i/STEPS,u=1-t;
   result.push([0,1].map(k=>u**3*a[k]+3*u*u*t*a[k+4]+3*u*t*t*b[k+2]+t**3*b[k]));
  }
 }
 return result;
}
function fill(ctx,path,w,h){
 ctx.beginPath();flatten(path).forEach(([x,y],i)=>ctx[i?'lineTo':'moveTo'](x*w,y*h));ctx.closePath();
 ctx.fillStyle='#fff';ctx.fill('evenodd');
}
function paint(out,d){
 const ctx=out.getContext('2d'), w=out.width,h=out.height;
 ctx.globalCompositeOperation='source-over';ctx.clearRect(0,0,w,h);fill(ctx,d.paths[0],w,h);
 if(d.op==='union')fill(ctx,d.paths[1],w,h);
 else{
  const other=document.createElement('canvas');other.width=w;other.height=h;fill(other.getContext('2d'),d.paths[1],w,h);
  ctx.globalCompositeOperation=d.op==='subtract'?'destination-out':'destination-in';ctx.drawImage(other,0,0);
 }
 ctx.globalCompositeOperation='source-over';
}
function apply(input,d,pw,ph,l,t,sw,sh,aw,ah){
 const ratio=Math.min(1,4096/Math.max(pw,ph),Math.sqrt(10000000/(pw*ph)));
 const w=Math.max(1,Math.round(pw*ratio)),h=Math.max(1,Math.round(ph*ratio));
 const k=JSON.stringify([w,h,d]);let matte=cached.get(k);
 if(!matte){
  matte=document.createElement('canvas');matte.width=w;matte.height=h;paint(matte,d);
  if(cached.size>=3)cached.delete(cached.keys().next().value);cached.set(k,matte);
 }
 if(layer.width!==w)layer.width=w;if(layer.height!==h)layer.height=h;
 const iw=input.naturalWidth||input.videoWidth||input.width,ih=input.naturalHeight||input.videoHeight||input.height;
 layerCtx.globalCompositeOperation='source-over';layerCtx.clearRect(0,0,w,h);
 layerCtx.drawImage(input,l*iw/aw,t*ih/ah,sw*iw/aw,sh*ih/ah,l*w/aw,t*h/ah,sw*w/aw,sh*h/ah);
 layerCtx.globalCompositeOperation='destination-in';layerCtx.drawImage(matte,0,0);layerCtx.globalCompositeOperation='source-over';
 return layer;
}
const format=path=>path.map(row=>row.map(v=>String(Math.round(v*1000000)/10000)).join(' ')).join('\n');
function parse(raw){
 if(typeof raw!=='string'||raw.length>1200)return null;
 const rows=raw.trim().split(/\n/).map(line=>line.trim().split(/\s+/));
 if(rows.length<3||rows.length>6||rows.some(row=>row.length!==6||row.some(v=>!/^\d{1,3}(?:\.\d{1,4})?$/.test(v)||Number(v)>100)))return null;
 const norm=rows.map(row=>row.map(x=>Number(x)/100));
 return new Set(norm.map(row=>row.slice(0,2).join(','))).size===rows.length?norm:null;
}
function render(root,c,update){
 const old=root.querySelector('#compound-mask-editor');
 if(!c||!['image','video'].includes(c.kind)){old?.remove();return;}
 const sig=JSON.stringify([c.id,c.maskCompound,document.documentElement.lang]);
 if(old?.dataset.signature===sig)return;
 const opened=Boolean(old?.open);old?.remove();
 const el=(tag,par,id,label)=>{const n=document.createElement(tag);if(id)n.id=id;if(label)n.textContent=label;par?.append(n);return n;};
 const section=el('details',root,'compound-mask-editor');section.dataset.signature=sig;section.className='ceiSection';
 el('summary',section,null,word('베지어 결합 마스크','Compound Bézier mask'));
 const hint=el('p',section,null,word('두 닫힌 곡선에 마스크를 더하거나 빼고 교차합니다. 0~100% 좌표를 한 줄에 6개씩 입력하세요 (점 X Y · 들어오는 핸들 X Y · 나가는 핸들 X Y).','Add, subtract or intersect two closed paths. Enter six coordinates per row, 0–100% (anchor X Y, incoming X Y, outgoing X Y).'));
 hint.className='ceiHint';
 const data=c.maskCompound??{op:'union',paths:defaults()};
 const grid=el('div',section);grid.className='ceiGrid';
 const fields=data.paths.map((points,i)=>{
  const lab=el('label',grid);lab.className='ceiField';el('span',lab,null,word('경로 ','Path ')+(i?'B':'A'));
  const n=el('textarea',lab,'compound-mask-'+(i?'b':'a'));n.rows=5;n.maxLength=1200;n.value=format(points);return n;
 });
 const lab=el('label',grid);lab.className='ceiField';el('span',lab,null,word('결합 방식','Combine mode'));
 const mode=el('select',lab,'compound-mask-op');
 for(const [value,names] of Object.entries(ops)){const o=el('option',mode,null,word(...names));o.value=value;}
 mode.value=data.op;
 const cv=el('canvas',section,'compound-mask-preview');cv.width=220;cv.height=124;
 cv.style.cssText='width:100%;max-width:260px;display:block;background:#131925;margin:6px 0';cv.setAttribute('aria-label',word('결합 알파 미리보기','Combined alpha preview'));
 const info=el('p',section,'compound-mask-status');info.className='ceiHint';info.setAttribute('role','status');
 const applyBtn=el('button',section,'compound-mask-apply',word('결합 마스크 적용','Apply compound mask'));applyBtn.type='button';
 const restore=el('button',section,'compound-mask-clear',word('결합 해제','Clear compound mask'));restore.type='button';restore.disabled=!c.maskCompound;
 function preview(){
  if(!section.open)return;
  const paths=fields.map(f=>parse(f.value));
  if(paths.some(p=>!p)||!Object.hasOwn(ops,mode.value)){
   info.textContent=word('각 경로에 서로 다른 점 3~6개와 유효한 좌표를 입력하세요.','Each path needs 3–6 distinct points with valid coordinates.');
   cv.getContext('2d').clearRect(0,0,cv.width,cv.height);applyBtn.disabled=true;return;
  }
  const d={op:mode.value,paths};
  info.textContent=word('활성화 시 기존 단일 마스크 대신 사용합니다. 결합 경로에는 페더나 추적을 적용하지 않습니다.','When active, overrides the single mask. Compound paths are not feathered or tracked.');
  applyBtn.disabled=false;paint(cv,d);return d;
 }
 for(const n of [...fields,mode])n.addEventListener('input',preview);
 mode.addEventListener('change',preview);section.addEventListener('toggle',preview);
 applyBtn.addEventListener('click',()=>{const d=preview();if(d)update(c.id,{maskCompound:d});});
 restore.addEventListener('click',()=>update(c.id,{maskCompound:null}));
 if(opened)section.open=true;
}
window.CutStudioCompoundMask=Object.freeze({render,apply});
})();
