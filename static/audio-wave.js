/* Local timeline waveform, drawn from source audio envelope. Rendering is unaffected. */
(() => {
  'use strict';
  const SVG='http://www.w3.org/2000/svg';
  const style=document.createElement('style');
  style.textContent =
    '.tl-clip>.cs-clip-wave{position:absolute;inset:auto 4px 2px;width:calc(100% - 8px);height:36%;min-height:6px;max-height:19px;display:block;color:#e0eeff;opacity:.78;pointer-events:none;overflow:hidden}'+
    '.tl-clip.kind-audio>.cs-clip-wave{color:#d9fff0}'+
    '.tl-clip>.cs-wave-label{position:absolute;bottom:2px;right:4px;font-size:8px;line-height:10px;color:#def4ff;background:#11151d;pointer-events:none;z-index:1}'+
    '.tl-track.is-locked .cs-clip-wave{opacity:.49}'+
    '@media(prefers-contrast:more){.tl-clip>.cs-clip-wave{opacity:1}}';
  document.head.append(style);
  const cache=new Map(), pending=new Map(), queued=new Map(), watched=new Map();
  const CACHE_LIMIT=160, CONCURRENCY=2;
  let active=0, cleanupPending=false;
  const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  const round=n=>Number(n.toFixed(3));
  const canDraw=(node)=>node.isConnected&&node.parentElement;
  const english=()=>document.documentElement.lang==='en';
  function modeLabel(node,mode){
    const label=mode==='stereo'?(english()?'Stereo source waveform: left upper, right lower':'스테레오 원본 파형: 위 왼쪽, 아래 오른쪽'):
      mode==='fallback'?(english()?'Combined source waveform: stereo unavailable':'합산 원본 파형: 스테레오 표시 불가'):(english()?'Source waveform unavailable':'원본 파형을 표시할 수 없어요');
    node.removeAttribute('aria-hidden');node.setAttribute('role','img');node.setAttribute('aria-label',label);
    node.dataset.waveMode=mode;
    const badge=node.parentElement?.querySelector('.cs-wave-label');
    if(badge){badge.hidden=false;badge.textContent=mode==='stereo'?'L/R':mode==='fallback'?(english()?'Combined':'합산'):(english()?'Unavailable':'표시 불가');badge.title=label;}
  }
  function stereoValid(data,start,count){
    return data?.state==='complete'&&data.sampleRate===48000&&data.startSample===start&&data.sampleCount===count&&
      Number.isSafeInteger(count)&&count>0&&Number.isSafeInteger(data.stepSamples)&&data.stepSamples===Math.ceil(count/320)&&
      Array.isArray(data.channels)&&data.channels.length===2&&data.channels[0]==='left'&&data.channels[1]==='right'&&
      Array.isArray(data.peaks)&&data.peaks.length===Math.ceil(count/data.stepSamples)&&data.peaks.length<=320&&
      data.peaks.every(row=>Array.isArray(row)&&row.length===2&&row.every(pair=>Array.isArray(pair)&&pair.length===2&&
        pair.every(v=>Number.isInteger(v)&&v>=-32768&&v<=32767)&&pair[0]<=pair[1]));
  }
  function drawStereo(node,data,duration){
    const width=1000,step=data.stepSamples/48000;
    const children=[];
    for(let channel=0;channel<2;channel++){
      const mid=channel===0?25:75,up=[],down=[];
      const amp=v=>Math.max(-1,Math.min(1,v/32768));
      for(let i=0;i<data.peaks.length;i++){
        const p=data.peaks[i][channel];
        const x1=(width*Math.min(duration,i*step)/duration).toFixed(3);
        const x2=(width*Math.min(duration,(i+1)*step,data.sampleCount/48000)/duration).toFixed(3);
        const hi=(mid-Math.max(0,amp(p[1]))*23).toFixed(2),lo=(mid-Math.min(0,amp(p[0]))*23).toFixed(2);
        up.push(x1+','+hi,x2+','+hi);down.push(x1+','+lo,x2+','+lo);
      }
      const line=document.createElementNS(SVG,'path');line.setAttribute('d','M0 '+mid+'h'+width);
      line.setAttribute('stroke','currentColor');line.setAttribute('stroke-width','2');line.setAttribute('stroke-opacity','.33');
      const path=document.createElementNS(SVG,'path');path.setAttribute('d','M'+up.join('L')+'L'+down.reverse().join('L')+'Z');path.setAttribute('fill','currentColor');
      children.push(line,path);
    }
    node.replaceChildren(...children);modeLabel(node,'stereo');
  }
  function draw(node, data, duration){
    if(canDraw(node)&&data?.stereoExact===true){drawStereo(node,data,duration);return;}
    if(canDraw(node)&&data?.stereoFallback===true)modeLabel(node,Array.isArray(data.peaks)&&data.peaks.length?'fallback':'unavailable');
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
  async function loadMode(job,stereo){
    const request=(stereo?'/api/waveform-stereo/':'/api/waveform/')+encodeURIComponent(job.id)+'?start='+job.start+'&duration='+job.duration;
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
  async function load(job){
    if(!job.stereo)return loadMode(job,false);
    let data=null;
    try{data=await loadMode(job,true);}catch{}
    if(stereoValid(data,Math.round(job.start*48000),job.expectedSamples))return {...data,stereoExact:true};
    if(!job.targets.some(x=>canDraw(x.svg)))return null;
    try{data=await loadMode(job,false);}catch{data=null;}
    return {...(data||{}),stereoFallback:true};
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
        if(!data.stereoFallback||Array.isArray(data.peaks)&&data.peaks.length)cache.set(key,data);
        while(cache.size>CACHE_LIMIT)cache.delete(cache.keys().next().value);
        for(const target of job.targets)draw(target.svg,data,target.duration);
      }).catch(()=>{}).finally(()=>{
        pending.delete(key);active--;run();
      });
    }
  }
  function enqueue(target){
    const {key,id,start,duration,svg,stereo,expectedSamples}=target;
    if(cache.has(key)){
      const data=cache.get(key);
      cache.delete(key);cache.set(key,data);draw(svg,data,duration);return;
    }
    const job=pending.get(key)||queued.get(key);
    if(job){job.targets.push(target);return;}
    queued.set(key,{id,start,duration,stereo,expectedSamples,targets:[target]});run();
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
    const stereo=asset.type==='audio'&&Number.isSafeInteger(asset.nativeWavSamples)&&asset.nativeWavSamples>0&&duration<=10&&Math.round(start*48000)<asset.nativeWavSamples;
    const expectedSamples=stereo?Math.min(Math.round(duration*48000),asset.nativeWavSamples-Math.round(start*48000)):0;
    if(stereo){const badge=document.createElement('span');badge.className='cs-wave-label';badge.hidden=true;badge.setAttribute('aria-hidden','true');clipNode.append(badge);}
    const target={id:asset.id,start,duration,key:[asset.id,start,duration,...(stereo?['stereo',expectedSamples]:[])].join(':'),svg,stereo,expectedSamples};
    if(cache.has(target.key)){
      queueMicrotask(()=>{if(canDraw(svg))enqueue(target);});
    }else if(observer){
      watched.set(clipNode,target);observer.observe(clipNode);cleanup();
    }else{
      queueMicrotask(()=>{if(canDraw(svg))enqueue(target);});
    }
  }
  window.addEventListener('cutstudio:language',()=>{for(const node of document.querySelectorAll('.cs-clip-wave[data-wave-mode]'))modeLabel(node,node.dataset.waveMode);});
  window.CutStudioWaveform=Object.freeze({mount});
})();
