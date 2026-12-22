(() => {
'use strict';
const text=(ko,en)=>document.documentElement.lang==='en'?en:ko;
const bound=4000000, cache=new WeakMap(), layer=document.createElement('canvas');
const sourceRefs=project=>new Set(project.clips.filter(c=>c.trackMatte).map(c=>c.trackMatte.track));
function png(project,trackId,c){
 const track=project.tracks.find(t=>t.id===trackId&&t.type==='visual'), rows=project.clips.filter(m=>m.trackId===trackId);
 if(!track||rows.length!==1||c.trackId===trackId)return null;
 const m=rows[0],a=project.assets.find(a=>a.id===m.assetId);
 return m.kind==='image'&&!m.trackMatte&&a?.name?.toLowerCase().endsWith('.png')&&a.width*a.height<=bound&&
   m.start<=c.start+1e-5&&m.start+m.duration>=c.start+c.duration-1e-5?m:null;
}
function coverage(img,mode){
 if(mode==='alpha')return img;
 if(cache.has(img))return cache.get(img);
 const c=document.createElement('canvas');c.width=img.naturalWidth;c.height=img.naturalHeight;
 if(c.width*c.height>bound)throw Error('Matte size');
 const g=c.getContext('2d',{willReadFrequently:true});g.drawImage(img,0,0);
 const px=g.getImageData(0,0,c.width,c.height);
 for(let i=0;i<px.data.length;i+=4)px.data[i+3]=Math.round(px.data[i+3]*(.2126*px.data[i]+.7152*px.data[i+1]+.0722*px.data[i+2])/255);
 g.putImageData(px,0,0);cache.set(img,c);return c;
}
function apply(input,img,mode,iw,ih,drawW,drawH){
 const ratio=Math.min(1,4096/Math.max(drawW,drawH),Math.sqrt(10000000/(drawW*drawH)));
 const w=Math.max(1,Math.round(drawW*ratio)),h=Math.max(1,Math.round(drawH*ratio));
 if(layer.width!==w)layer.width=w;if(layer.height!==h)layer.height=h;
 const g=layer.getContext('2d');g.globalCompositeOperation='source-over';g.clearRect(0,0,w,h);
 g.imageSmoothingEnabled=true;g.drawImage(input,0,0,iw,ih,0,0,w,h);
 g.globalCompositeOperation='destination-in';g.imageSmoothingEnabled=false;
 try{g.drawImage(coverage(img,mode),0,0,w,h);}finally{g.globalCompositeOperation='source-over';}
 return layer;
}
function render(root,project,c,update){
 const id='track-matte-controls',old=root.querySelector('#'+id);
 if(!c||!['image','video'].includes(c.kind)||!c.trackMatte&&sourceRefs(project).has(c.trackId)){old?.remove();return;}
 const choices=project.tracks.filter(t=>png(project,t.id,c));
 const signature=JSON.stringify([c.id,c.trackMatte,choices.map(t=>[t.id,t.name]),document.documentElement.lang]);
 if(old?.dataset.signature===signature)return;old?.remove();
 const el=(tag,parent,value)=>{const n=document.createElement(tag);if(value)n.textContent=value;parent?.append(n);return n;};
 const section=el('section',root);section.id=id;section.className='ceiSection';section.dataset.signature=signature;
 el('h3',section,text('트랙 매트','Track matte'));
 const grid=el('div',section);grid.className='ceiGrid';
 const label=el('label',grid);label.className='ceiField';el('span',label,text('매트 원본','Matte source'));
 const source=el('select',label);source.id='track-matte-source';
 const option=(select,value,label)=>{el('option',select,label).value=value;};
 option(source,'',text('없음','None'));
 for(const t of choices)option(source,t.id,t.name);
 if(c.trackMatte&&!choices.some(t=>t.id===c.trackMatte.track))
   option(source,c.trackMatte.track,text('매트 트랙을 확인하세요','Check matte track'));
 source.value=c.trackMatte?.track??'';
 const label2=el('label',grid);label2.className='ceiField';el('span',label2,text('매트 방식','Matte channel'));
 const mode=el('select',label2);mode.id='track-matte-mode';
 option(mode,'alpha',text('알파','Alpha'));option(mode,'luma',text('루마 × 알파','Luma × Alpha'));
 mode.value=c.trackMatte?.mode??'alpha';mode.disabled=!c.trackMatte;
 const hint=el('p',section,text('별도 트랙의 PNG 한 장을 대상 길이만큼 두세요. 매트 트랙 자체는 화면에서 숨겨져요. 색상 키는 효과 메뉴에서 선택할 수 있어요.','Place a single PNG on a separate track covering the target. The matte track itself is hidden. For chroma key, use Effects.'));
 hint.className='ceiHint';
 const commit=()=>update(c.id,{trackMatte:source.value?{track:source.value,mode:mode.value}:null});
 source.addEventListener('change',commit);mode.addEventListener('change',commit);
}
window.CutStudioTrackMatte=Object.freeze({sourceRefs,png,apply,render});
})();
