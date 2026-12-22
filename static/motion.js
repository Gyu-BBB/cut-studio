/* Non-destructive position keyframes, identical normalized easing in the export. */
(() => {
  'use strict';
  const MAX_KEYS=16,TIME1=1/3,TIME2=2/3,EPS=1e-8,BISECTIONS=30;
  const modes={linear:['직선','Linear'],easeIn:['천천히 시작','Ease in'],easeOut:['천천히 끝','Ease out'],smooth:['부드럽게','Ease in/out'],hold:['유지','Hold'],bezier:['베지어 (위치)','Bézier (position)']};
  const word=(ko,en)=>window.CutStudioLocale?.locale?.()==='en-US'?en:ko;
  const unit=(x,f=0)=>Number.isFinite(x)?Math.min(1,Math.max(0,x)):f;
  function normalize(rows) {
    if(!Array.isArray(rows))return [];
    const out=new Map();
    for(const k of rows.slice(0,MAX_KEYS)) {
      if(!k||!Number.isFinite(k.t)) continue;
      const t=Math.round(unit(k.t)*1e8)/1e8;
      const a=unit(k.curveA,0), b=unit(k.curveB,1);
      const p={t,x:unit(k.x,.5),y:unit(k.y,.5),ease:Object.hasOwn(modes,k.ease)?k.ease:'linear'};
      if(p.ease==='bezier'){
        const bounded=(v,f)=>Number.isFinite(v)?Math.round(unit(v)*1e8)/1e8:f;
        p.bezier1=bounded(k.bezier1,.2);p.bezier2=Math.max(p.bezier1,bounded(k.bezier2,.8));
        const x1=bounded(k.bezierTime1,TIME1),x2=Math.max(x1,bounded(k.bezierTime2,TIME2));
        if(Math.abs(x1-TIME1)>EPS||Math.abs(x2-TIME2)>EPS)Object.assign(p,{bezierTime1:x1,bezierTime2:x2});
      }
      if(b-a>2e-8&&(a!==0||b!==1))Object.assign(p,{curveA:a,curveB:b});
      out.set(t,p);
    }
    return [...out.values()].sort((a,b)=>a.t-b.t);
  }
  const cubic=(t,p1,p2)=>t*(3*p1+t*(3*p2-6*p1+t*(1+3*p1-3*p2)));
  function easing(kind,t,p1=.2,p2=.8,x1=TIME1,x2=TIME2) {
    if(kind==='bezier'){
      if(t<=0||t>=1)return unit(t);
      if(Math.abs(x1-TIME1)>EPS||Math.abs(x2-TIME2)>EPS){
        let lo=0,hi=1;
        for(let i=0;i<BISECTIONS;i++){
          const mid=(lo+hi)/2;
          if(cubic(mid,x1,x2)<t)lo=mid;else hi=mid;
        }
        t=(lo+hi)/2;
      }
      return cubic(t,p1,p2);
    }
    if(kind==='easeIn')return t*t;
    if(kind==='easeOut')return t*(2-t);
    if(kind==='smooth')return t*t*(3-2*t);
    return t;
  }
  function sample(keys,t) {
    if(!keys?.length)return null;
    if(t<=keys[0].t)return keys[0];
    for(let i=0;i<keys.length-1;i++){
      const a=keys[i],b=keys[i+1];
      if(t>=b.t)continue;
      if(a.ease==='hold')return a;
      const u=unit((t-a.t)/(b.t-a.t)),lo=a.curveA??0,hi=a.curveB??1;
      const progress=v=>easing(a.ease,v,a.bezier1,a.bezier2,a.bezierTime1,a.bezierTime2);
      const eo=progress(lo),er=progress(hi)-eo;
      const p=er>1e-12?(progress(lo+(hi-lo)*u)-eo)/er:u;
      return {x:a.x+(b.x-a.x)*p,y:a.y+(b.y-a.y)*p};
    }
    return keys.at(-1);
  }
  function copyBezier(target,source){
    if(source?.ease!=='bezier')return;
    for(const key of ['bezier1','bezier2','bezierTime1','bezierTime2'])
      if(source[key]!=null)target[key]=source[key];
  }
  function split(rows,u){
    const keys=normalize(rows);
    if(!keys.length||u<=0||u>=1)return null;
    let prior=keys.findLast(k=>k.t<u),next=keys.find(k=>k.t>u);
    const exact=keys.find(k=>Math.abs(k.t-u)<1e-8);
    const middle=exact||sample(keys,u);
    const first=keys.filter(k=>k.t<u-1e-8).map(k=>({...k,t:k.t/u}));
    const second=keys.filter(k=>k.t>u+1e-8).map(k=>({...k,t:(k.t-u)/(1-u)}));
    let head={t:0,x:middle.x,y:middle.y,ease:exact?.ease??'linear'};
    copyBezier(head,exact);
    if(exact&&exact.curveA!=null)Object.assign(head,{curveA:exact.curveA,curveB:exact.curveB});
    if(!exact&&prior&&next){
      const lo=prior.curveA??0, hi=prior.curveB??1;
      const v=lo+(hi-lo)*(u-prior.t)/(next.t-prior.t);
      if(prior.ease==='hold')head.ease='hold';
      else{
        Object.assign(first.at(-1),{curveA:lo,curveB:v});
        Object.assign(head,{ease:prior.ease,curveA:v,curveB:hi});
        copyBezier(head,prior);
      }
    }
    first.push({t:1,x:middle.x,y:middle.y,ease:'linear'});
    second.unshift(head);
    return [normalize(first),normalize(second)];
  }
  const elem=(tag,text)=>{let e=document.createElement(tag);if(text)e.textContent=text;return e;};
  const makeButton=(text,cb)=>{const b=elem('button',text);b.type='button';b.addEventListener('click',cb);return b;};
  function render(root,clip,getTime,update){
    if(!root)return;
    let section=root.querySelector('#motion-keyframes');
    if(!clip||clip.kind==='audio'){section?.remove();return;}
    if(!section){
      if(!document.getElementById('cut-motion-styles')){
        const style=elem('style');
        style.id='cut-motion-styles';
        style.textContent='#motion-keyframes .motion-row{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:4px;align-items:center;margin:6px 0;padding-top:6px;border-top:1px solid var(--line)}#motion-keyframes .motion-row.motion-handle-grid{grid-template-columns:repeat(2,minmax(0,1fr))}#motion-keyframes .motion-ops{grid-column:1/-1;display:flex;gap:4px}#motion-keyframes .motion-ops select{min-width:0;flex:1}#motion-keyframes label{font-size:10px;min-width:0}#motion-keyframes .motion-top{display:flex;gap:4px;flex-wrap:wrap}#motion-keyframes svg{display:block;width:100%;height:68px;margin:6px 0;background:#171a21;border:1px solid var(--line);border-radius:6px}';
        document.head.append(style);
      }
      section=elem('section');section.className='ceiSection';section.id='motion-keyframes';
      const anchor=root.querySelector('[data-clip-field="positionMotion"]')?.closest('.ceiSection');
      if(anchor)anchor.after(section);else root.append(section);
    }
    const keys=normalize(clip.motionKeys);
    const lang=window.CutStudioLocale?.locale?.();
    const signature=JSON.stringify([clip.id,lang,keys,clip.x,clip.y,clip.endX,clip.endY,clip.duration]);
    if(section.dataset.signature===signature)return;
    section.dataset.signature=signature;
    const updatePoints=(next)=>update(clip.id,{motionKeys:normalize(next)});
    const fallback=t=>({x:clip.x+((clip.endX??clip.x)-clip.x)*t,y:clip.y+((clip.endY??clip.y)-clip.y)*t});
    const title=elem('h3',word('위치 키프레임','Position keyframes'));
    const hint=elem('p',keys.length?word('키가 있으면 기본 위치 이동보다 우선합니다. 전환은 다음 키까지 적용됩니다.','Keys override basic position motion. Easing applies until the next key.'):word('재생 위치에 키를 추가해 화면 속 위치와 이동을 지정하세요.','Add a key at the playhead to set position and motion.'));
    hint.className='ceiHint';
    const top=elem('div');top.className='motion-top';
    const add=makeButton(word('재생 위치에 키 추가','Add key at playhead'),()=>{
      const point=typeof getTime==='function'?getTime():getTime;
      const t=Math.round(unit((point-clip.start)/clip.duration)*1000)/1000;
      if(keys.some(k=>Math.abs(k.t-t)<1e-7))return;
      const where=sample(keys,t)??fallback(t);
      let next=[...keys,{t,x:where.x,y:where.y,ease:'linear'}];
      if(!keys.length){
        if(t!==0)next.push({t:0,...fallback(0),ease:'linear'});
        if(t!==1)next.push({t:1,...fallback(1),ease:'linear'});
      }
      updatePoints(next);
    });
    add.disabled=keys.length>=MAX_KEYS;
    top.append(add);
    if(keys.length)top.append(makeButton(word('모든 키 지우기','Clear keys'),()=>updatePoints([])));
    section.replaceChildren(title,hint,top);
    if(keys.length){
      const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
      svg.setAttribute('viewBox','0 0 100 50');svg.setAttribute('role','img');
      svg.setAttribute('aria-label',word('시간에 따른 X·Y 위치 곡선','X and Y position curves over time'));
      for(const [axis,color] of [['x','#b8a5ff'],['y','#8ae2bb']]){
        const curve=document.createElementNS(ns,'polyline');
        curve.setAttribute('points',Array.from({length:129},(_,i)=>{const t=i/128;return [3+t*94,47-sample(keys,t)[axis]*44].join(',');}).join(' '));
        curve.setAttribute('fill','none');curve.setAttribute('stroke',color);curve.setAttribute('stroke-width','1.3');
        svg.append(curve);
      }
      section.append(svg);
    }
    keys.forEach((k,i)=>{
      const row=elem('div');row.className='motion-row';
      const patch=(change)=>updatePoints(keys.map((v,j)=>j===i?{...v,...change}:v));
      for(const [field,label] of [['t',word('시간 %','Time %')],['x','X %'],['y','Y %']]){
        const wrap=elem('label',label),input=elem('input');
        input.type='number';input.min='0';input.max='100';input.step='0.1';input.value=String(Math.round(k[field]*10000)/100);
        input.dataset.motionField=field;input.dataset.motionIndex=String(i);
        input.addEventListener('change',()=>{
          if(!Number.isFinite(input.valueAsNumber)) {input.value=String(k[field]*100);return;}
          const v=Math.round(unit(input.valueAsNumber/100)*1e6)/1e6;
          if(field==='t'&&keys.some((other,j)=>j!==i&&Math.abs(other.t-v)<1e-7)){input.value=String(k[field]*100);return;}
          patch({[field]:v});
        });
        wrap.append(input);row.append(wrap);
      }
      const box=elem('div');box.className='motion-ops';
      const select=elem('select');
      select.setAttribute('aria-label',word('다음 키까지의 전환','Easing to next key'));select.dataset.motionEase=String(i);
      for(const [id,labels] of Object.entries(modes)){const option=elem('option',word(...labels));option.value=id;select.append(option);}
      select.value=k.ease;select.disabled=i===keys.length-1;
      select.addEventListener('change',()=>patch({ease:select.value,curveA:0,curveB:1}));
      const del=makeButton(word('삭제','Remove'),()=>updatePoints(keys.filter((_,j)=>j!==i)));
      box.append(select,del);row.append(box);section.append(row);
      if(k.ease==='bezier'&&i<keys.length-1){
        const detail=elem('div');detail.className='motion-row motion-handle-grid';
        const time1=k.bezierTime1??TIME1,time2=k.bezierTime2??TIME2;
        for(const [left,right,values,ko,en] of [
          ['bezierTime1','bezierTime2',[time1,time2],'시간','time'],
          ['bezier1','bezier2',[k.bezier1,k.bezier2],'높이','height']
        ]){
          for(const [n,field] of [left,right].entries()){
            const label=elem('label',word('핸들 '+(n+1)+' '+ko+' %','Handle '+(n+1)+' '+en+' %')),input=elem('input');
            input.type='number';input.min=String(n?values[0]*100:0);input.max=String(n?100:values[1]*100);
            input.step='0.1';input.value=String(Math.round(values[n]*1e5)/1e3);
            input.dataset.bezierField=field;input.dataset.motionIndex=String(i);
            input.addEventListener('change',()=>{
              if(!Number.isFinite(input.valueAsNumber)){input.value=String(values[n]*100);return;}
              const v=unit(input.valueAsNumber/100),value=n?Math.max(values[0],v):Math.min(values[1],v);
              patch({[field]:value,curveA:0,curveB:1});
            });
            label.append(input);detail.append(label);
          }
        }
        const ns='http://www.w3.org/2000/svg', graph=document.createElementNS(ns,'svg');
        graph.setAttribute('viewBox','0 0 100 60');graph.setAttribute('role','img');graph.setAttribute('aria-label',word('베지어 핸들: 가로는 시간, 세로는 이동률','Bézier handles: horizontal time, vertical progress'));
        const p1=55-50*k.bezier1,p2=55-50*k.bezier2,x1=5+90*time1,x2=5+90*time2;
        const path=(d,color)=>{const p=document.createElementNS(ns,'path');p.setAttribute('d',d);p.setAttribute('fill','none');p.setAttribute('stroke',color);graph.append(p);};
        path('M5 55 L'+x1+' '+p1+' M'+x2+' '+p2+' L95 5','#bcc4d2');
        path('M5 55 C'+x1+' '+p1+' '+x2+' '+p2+' 95 5','#8ae2bb');
        for(const [cx,cy] of [[x1,p1],[x2,p2]]){
          const point=document.createElementNS(ns,'circle');point.setAttribute('cx',cx);point.setAttribute('cy',cy);point.setAttribute('r','3');point.setAttribute('fill','#b8a5ff');graph.append(point);
        }
        const desc=elem('p',(k.curveA!=null?word('분리 전 원본 곡선의 핸들입니다. 값을 바꾸면 현재 구간의 곡선이 다시 계산됩니다.','Handles show the unsplit source curve. Editing them recalculates this segment.'):word('시간과 높이를 바꿔 구간 안에서 움직이는 속도를 조절하세요. 시작점과 끝점은 그대로입니다.','Adjust the handle times and heights to change speed while keeping endpoints.')));
        desc.className='ceiHint';section.append(detail,graph,desc);
      }
    });
  }
  window.CutStudioMotion=Object.freeze({normalize,sample,split,render});
})();
