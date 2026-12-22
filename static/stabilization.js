(() => {
'use strict';
const text=(ko,en)=>document.documentElement.lang==='en'?en:ko, planes=[120,72], cache=new WeakMap(), buffer=document.createElement('canvas');
function params(data){
 if(!cache.has(data)){
  const peaks=planes.map((size,j)=>Math.max(...data.offsets.map(p=>Math.abs(p[j]))));
  const safe=Math.max(...peaks.map((p,j)=>p?(p+2)/planes[j]:0));
  cache.set(data,[safe,safe]);
 }
 return cache.get(data);
}
function apply(input,data,t,aw,ah){
 const [mx,my]=params(data), idx=Math.min(data.offsets.length-1,Math.max(0,Math.floor(t*data.fps+1e-5)));
 const [dx,dy]=data.offsets[idx];
 if(!mx&&!my)return input;
 const w=2*Math.floor(aw*(1-2*mx)/2),h=2*Math.floor(ah*(1-2*my)/2);
 const x=Math.round((aw-w)/2+aw*dx/planes[0]),y=Math.round((ah-h)/2+ah*dy/planes[1]);
 const fit=Math.min(1,1280/Math.max(aw,ah));
 const bw=Math.max(2,Math.round(aw*fit)),bh=Math.max(2,Math.round(ah*fit));
 if(buffer.width!==bw)buffer.width=bw;if(buffer.height!==bh)buffer.height=bh;
 const g=buffer.getContext('2d');g.clearRect(0,0,bw,bh);g.drawImage(input,x,y,w,h,0,0,bw,bh);return buffer;
}
function render(root,c,fps,analyze,update){
 const old=root.querySelector('#stabilization-controls');
 if(c?.kind!=='video'){old?.remove();return;}
 const signature=JSON.stringify([c.id,fps,c.duration,c.ratePercent,c.freezeAt,c.reverseVideo,c.speedCurve,c.stabilization,document.documentElement.lang]);
 if(old?.dataset.signature===signature)return;old?.remove();
 const el=(t,p,label)=>{const n=document.createElement(t);if(label)n.textContent=label;p?.append(n);return n;};
 const box=el('section',root);box.id='stabilization-controls';box.className='ceiSection';box.dataset.signature=signature;
 el('h3',box,text('흔들림 안정화','Stabilization'));
 const hint=el('p',box,text('0.5~2초 단일 장면에서 카메라 이동 흔들림을 줄입니다. 필요하면 저장할 안전 영역만 자동으로 잘라냅니다.','Reduce translation jitter in a single 0.5–2 second shot. The clipped border is cropped to stay safe.'));hint.className='ceiHint';
 const grid=el('div',box);grid.className='ceiGrid';
 const button=el('button',grid,text('흔들림 분석·적용','Analyze and stabilize'));button.id='stabilization-analyze';button.type='button';
 button.disabled=!([24,25,30].includes(fps)&&c.duration>=.5&&c.duration<=2&&(c.ratePercent??100)===100&&c.freezeAt==null&&!c.reverseVideo&&!c.speedCurve);
 button.addEventListener('click',()=>analyze(c.id));
 if(c.stabilization){
  const [x,y]=params(c.stabilization).map(p=>Math.round(p*1000)/10);
  el('p',box,text('안전 크롭 (한쪽): 가로 '+x+'%, 세로 '+y+'%','Safe crop (per side): horizontal '+x+'%, vertical '+y+'%')).className='ceiHint';
  const clear=el('button',grid,text('안정화 해제','Clear stabilization'));clear.id='stabilization-clear';clear.type='button';
  clear.addEventListener('click',()=>update(c.id,{stabilization:null}));
 }
}
window.CutStudioStabilization=Object.freeze({apply,render});
})();
