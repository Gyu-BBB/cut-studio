/* Local timeline waveform, drawn from source audio envelope. Rendering is unaffected. */
(() => {
  'use strict';
  const SVG='http://www.w3.org/2000/svg';
  const style=document.createElement('style');
  style.textContent =
    '.tl-clip>.cs-clip-wave{position:absolute;inset:auto 4px 2px;width:calc(100% - 8px);height:36%;min-height:6px;max-height:19px;display:block;color:#e0eeff;opacity:.78;pointer-events:none;overflow:hidden}'+
    '.tl-clip.kind-audio>.cs-clip-wave{color:#d9fff0}'+
    '.tl-track.is-locked .cs-clip-wave{opacity:.49}'+
    '@media(prefers-contrast:more){.tl-clip>.cs-clip-wave{opacity:1}}';
  document.head.append(style);
  const cache=new Map(), pending=new Map(), queued=new Map(), watched=new Map();
  const CACHE_LIMIT=160, CONCURRENCY=2;
  let active=0, cleanupPending=false;
  const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  const round=n=>Number(n.toFixed(3));
  const canDraw=(node)=>node.isConnected&&node.parentElement;
  function draw(node, data, duration){
    if(!canDraw(node)||!data||!Array.isArray(data.peaks)||data.peaks.length===0)return;
    const step=data.step;
    if(!Number.isFinite(step)||step<=0)return;
    const width=1000,height=100,mid=height/2;
    const max=Math.max(1,Math.min(data.peaks.length,320)), d=[];
    const up=[], down=[];
    for(let i=0;i<max;i++){
      const vals=data.peaks[i];
      if(!Array.isArray(vals)||vals.length!==2||!vals.every(Number.isFinite))return;
      const clamp=v=>Math.max(-1,Math.min(1,v/1000));
      const x1=(width*Math.min(duration,i*step)/duration).toFixed(3);
      const x2=(width*Math.min(duration,(i+1)*step)/duration).toFixed(3);
      const hi=(mid-Math.max(0,clamp(vals[1]))*48).toFixed(2);
      const lo=(mid-Math.min(0,clamp(vals[0]))*48).toFixed(2);
      up.push(x1+','+hi,x2+','+hi);down.push(x1+','+lo,x2+','+lo);
    }
    d.push('M'+up.join('L'),'L'+down.reverse().join('L'),'Z');
    const path=document.createElementNS(SVG,'path');
    path.setAttribute('d',d.join(''));
    path.setAttribute('fill','currentColor');
    const line=document.createElementNS(SVG,'path');
    line.setAttribute('d','M0 '+mid+'h'+width);
    line.setAttribute('stroke','currentColor');line.setAttribute('stroke-width','3');
    line.setAttribute('stroke-opacity','.33');
    node.replaceChildren(line,path);
    if(!node.parentElement.querySelector('.cs-clip-wave'))node.parentElement.append(node);
  }
  async function load(job){
    const request='/api/waveform/'+encodeURIComponent(job.id)+'?start='+job.start+'&duration='+job.duration;
    for(const delay of [0,250,450,800,1400]){
      if(delay)await wait(delay);
      if(!job.targets.some(x=>canDraw(x.svg)))return null;
      const r=await fetch(request);
      if(!r.ok)return null;
      const data=await r.json();
      if(data.state!=='busy')return data;
    }
    return null;
  }
  function run(){
    for(const [key,job] of queued){
      if(active>=CONCURRENCY)break;
      queued.delete(key);
      if(!job.targets.some(x=>canDraw(x.svg)))continue;
      active++;
      pending.set(key,job);
      load(job).then(data=>{
        if(!data)return;
        cache.set(key,data);
        while(cache.size>CACHE_LIMIT)cache.delete(cache.keys().next().value);
        for(const target of job.targets)draw(target.svg,data,target.duration);
      }).catch(()=>{}).finally(()=>{
        pending.delete(key);active--;run();
      });
    }
  }
  function enqueue(target){
    const {key,id,start,duration,svg}=target;
    if(cache.has(key)){
      const data=cache.get(key);
      cache.delete(key);cache.set(key,data);draw(svg,data,duration);return;
    }
    const job=pending.get(key)||queued.get(key);
    if(job){job.targets.push(target);return;}
    queued.set(key,{id,start,duration,targets:[target]});run();
  }
  const observer='IntersectionObserver' in window?new IntersectionObserver(entries=>{
    for(const entry of entries){
      const target=watched.get(entry.target);
      if(!target||!entry.isIntersecting)continue;
      observer.unobserve(entry.target);watched.delete(entry.target);
      enqueue(target);
    }
  }, {root:document.getElementById('timeline-scroll'),rootMargin:'50px 100px'}):null;
  function cleanup(){
    if(cleanupPending)return;
    cleanupPending=true;
    queueMicrotask(()=>{
      cleanupPending=false;
      for(const [node] of watched)if(!node.isConnected){observer?.unobserve(node);watched.delete(node);}
    });
  }
  function mount(clipNode,clip,asset){
    if(!asset?.hasAudio||clip.audioDetached||!['video','audio'].includes(clip.kind))return;
    const start=round(Number(clip.sourceIn||0)), duration=round(Number(clip.duration));
    if(!Number.isFinite(start)||!Number.isFinite(duration)||start<0||duration<=0)return;
    const svg=document.createElementNS(SVG,'svg');
    svg.classList.add('cs-clip-wave');
    svg.setAttribute('viewBox','0 0 1000 100');
    svg.setAttribute('preserveAspectRatio','none');
    svg.setAttribute('aria-hidden','true');
    // It is appended now so request cleanup can detect replacement of a timeline row.
    clipNode.append(svg);
    const target={id:asset.id,start,duration,key:[asset.id,start,duration].join(':'),svg};
    if(cache.has(target.key)){
      queueMicrotask(()=>{if(canDraw(svg))enqueue(target);});
    }else if(observer){
      watched.set(clipNode,target);observer.observe(clipNode);cleanup();
    }else{
      queueMicrotask(()=>{if(canDraw(svg))enqueue(target);});
    }
  }
  window.CutStudioWaveform=Object.freeze({mount});
})();
