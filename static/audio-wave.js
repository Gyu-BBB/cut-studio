/* Local timeline waveform, drawn from source audio envelope. Rendering is unaffected. */
(() => {
  'use strict';
  const SVG='http://www.w3.org/2000/svg';
  const style=document.createElement('style');
  style.textContent =
    '.tl-clip>.cs-clip-wave{position:absolute;inset:auto 4px 2px;width:calc(100% - 8px);height:36%;min-height:6px;max-height:19px;display:block;color:#e0eeff;opacity:.78;pointer-events:none;overflow:hidden}'+
    '.tl-clip.kind-audio>.cs-clip-wave{color:#d9fff0}'+
    '.tl-clip>.cs-wave-label{position:absolute;bottom:2px;right:4px;font-size:8px;line-height:10px;color:#def4ff;background:#11151d;pointer-events:none;z-index:1}'+
    '.tl-clip>.cs-clip-wave[data-wave-mode=channels]{height:72%;max-height:none}'+
    '.tl-track.is-locked .cs-clip-wave{opacity:.49}'+
    ':root[data-wave-contrast=high] .tl-clip>.cs-clip-wave{color:#fff;opacity:1;filter:drop-shadow(0 0 1px #000)}'+
    ':root[data-wave-contrast=high] .tl-clip>:is(.cs-wave-label,.tl-clip-label){position:relative;padding:0 5px;border-radius:4px;background:#000;color:#fff;font-weight:700}'+
    ':root[data-wave-contrast=high] .tl-clip>.cs-wave-label{position:absolute;font-size:10px;line-height:13px}'+
    '@media(prefers-contrast:more){.tl-clip>.cs-clip-wave{opacity:1}}';
  document.head.append(style);
  const cache=new Map(), pending=new Map(), queued=new Map(), watched=new Map();
  const CACHE_LIMIT=160, CONCURRENCY=2;
  let active=0, cleanupPending=false, stereoSerial=0;
  // View settings from waveform-options.js. `auto` shows both channels of short WAV files and one
  // waveform of everything else. `bins` limits the number of columns, never their place in time.
  let view={mode:'auto',bins:320,labels:true};
  function configure(next){view={...view,...next};}
  // A track row may switch its waveforms off with data-show-wave="0" or a similar name.
  const trackOff=node=>Object.entries(node.closest('.tl-track')?.dataset??{}).some(([key,value])=>/^showWave/.test(key)&&/^(0|false|off|no)$/i.test(value.trim()));
  // Join neighbouring blocks. Every level inside a joined block stays visible.
  function thin(peaks,join){
    const factor=Math.ceil(peaks.length/view.bins);if(factor<=1)return {peaks,factor:1};
    const out=[];
    for(let i=0;i<peaks.length;i+=factor)out.push(peaks.slice(i,i+factor).reduce(join));
    return {peaks:out,factor};
  }
  const joinPair=(a,b)=>[Math.min(a[0],b[0]),Math.max(a[1],b[1])];
  const wait=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  const round=n=>Number(n.toFixed(3));
  const canDraw=(node)=>node.isConnected&&node.parentElement;
  const english=()=>document.documentElement.lang==='en';
  function modeLabel(node,mode){
    const names=node.dataset.waveChannels?.split(' ')??[];
    if(mode==='channels'||mode==='mixed'){
      const text=mode==='mixed'?(english()?'Mix':'합침'):names.join(' / ');
      const label=mode==='mixed'?(english()?'Waveform of all channels together':'모든 채널을 합친 파형'):
        (english()?'Waveform per channel, from top to bottom: ':'채널별 파형, 위에서부터 ')+names.join(', ');
      node.removeAttribute('aria-hidden');node.setAttribute('role','img');node.setAttribute('aria-label',label);node.dataset.waveMode=mode;
      const badge=node.parentElement?.querySelector('.cs-wave-label');
      if(badge){badge.hidden=!view.labels;badge.textContent=text;badge.title=label;}
      return;
    }
    const label=mode==='stereo'?(english()?'Stereo source waveform: left upper, right lower':'스테레오 원본 파형: 위 왼쪽, 아래 오른쪽'):
      (english()?'Stereo source waveform unavailable':'스테레오 원본 파형을 표시할 수 없어요');
    node.removeAttribute('aria-hidden');node.setAttribute('role','img');node.setAttribute('aria-label',label);
    node.dataset.waveMode=mode;
    const badge=node.parentElement?.querySelector('.cs-wave-label');
    if(badge){badge.hidden=false;badge.textContent=mode==='stereo'?'L/R':(english()?'Unavailable':'표시 불가');badge.title=label;}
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
  function channelsValid(data){
    const pair=v=>Array.isArray(v)&&v.length===2&&v.every(Number.isInteger)&&v[0]<=v[1];
    return data?.state==='complete'&&data.sampleRate>0&&data.stepSamples>0&&data.sampleCount>0&&Array.isArray(data.channels)&&
      data.channels.length>0&&data.channels.length<=8&&data.channels.every(name=>typeof name==='string'&&name.length<=4)&&
      Array.isArray(data.peaks)&&data.peaks.length>0&&data.peaks.length<=320&&
      data.peaks.every(row=>Array.isArray(row)&&row.length===data.channels.length&&row.every(pair));
  }
  // One lane per channel, from top to bottom. The time axis is the same as in the mixed waveform.
  function drawChannels(node,data,duration){
    const {peaks,factor}=thin(data.peaks,(a,b)=>a.map((pair,i)=>joinPair(pair,b[i]))),count=data.channels.length,width=1000,room=100/count,children=[];
    const step=data.stepSamples*factor/data.sampleRate,length=data.sampleCount/data.sampleRate;
    const x=time=>(width*Math.min(duration,length,time)/duration).toFixed(3),clamp=v=>Math.max(-1,Math.min(1,v/32768));
    for(let channel=0;channel<count;channel++){
      const mid=room*(channel+.5),up=[],down=[];
      peaks.forEach((row,i)=>{
        const hi=(mid-Math.max(0,clamp(row[channel][1]))*room*.47).toFixed(2),lo=(mid-Math.min(0,clamp(row[channel][0]))*room*.47).toFixed(2);
        up.push(x(i*step)+','+hi,x((i+1)*step)+','+hi);down.push(x(i*step)+','+lo,x((i+1)*step)+','+lo);
      });
      const line=document.createElementNS(SVG,'path');line.setAttribute('d','M0 '+mid+'h'+width);
      line.setAttribute('stroke','currentColor');line.setAttribute('stroke-width','2');line.setAttribute('stroke-opacity','.33');
      const path=document.createElementNS(SVG,'path');path.setAttribute('d','M'+up.join('L')+'L'+down.reverse().join('L')+'Z');path.setAttribute('fill','currentColor');
      children.push(line,path);
    }
    node.replaceChildren(...children);node.dataset.waveChannels=data.channels.join(' ');modeLabel(node,'channels');
  }
  function draw(node, data, duration){
    if(data?.channelsExact===true){if(canDraw(node))drawChannels(node,data,duration);return;}
    if(canDraw(node)&&data?.stereoExact===true){drawStereo(node,data,duration);return;}
    if(canDraw(node)&&data?.stereoUnavailable===true){node.replaceChildren();modeLabel(node,'unavailable');return;}
    if(!canDraw(node)||!data||!Array.isArray(data.peaks)||data.peaks.length===0)return;
    if(!Number.isFinite(data.step)||data.step<=0)return;
    const {peaks,factor}=thin(data.peaks,joinPair),step=data.step*factor;
    const width=1000,height=100,mid=height/2;
    const max=Math.max(1,Math.min(peaks.length,320)), d=[];
    const up=[], down=[];
    for(let i=0;i<max;i++){
      const vals=peaks[i];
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
    if(view.mode==='mixed')modeLabel(node,'mixed');
  }
  async function loadMode(job,stereo){
    const route=job.channels?'/api/x/waveform-channels/':stereo?'/api/waveform-stereo/':'/api/waveform/';
    const request=route+encodeURIComponent(job.id)+'?start='+job.start+'&duration='+job.duration;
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
  async function loadChannels(job){
    const data=await loadMode(job,false);
    return channelsValid(data)?{...data,channelsExact:true}:null;
  }
  async function load(job){
    if(job.channels)return loadChannels(job);
    if(!job.stereo)return loadMode(job,false);
    let data=null;
    try{data=await loadMode(job,true);}catch{}
    if(stereoValid(data,Math.round(job.start*48000),job.expectedSamples))return {...data,stereoExact:true};
    // Never invoke the legacy decoder after a stereo refusal or uncertain
    // result. Even a separate later read could cross the held identity.
    return {stereoUnavailable:true};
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
        if(!job.stereo)cache.set(key,data);
        while(cache.size>CACHE_LIMIT)cache.delete(cache.keys().next().value);
        for(const target of job.targets)draw(target.svg,data,target.duration);
      }).catch(()=>{}).finally(()=>{
        pending.delete(key);active--;run();
      });
    }
  }
  function enqueue(target){
    const {key,id,start,duration,svg,stereo,expectedSamples,channels}=target;
    if(trackOff(svg))return;
    if(!stereo&&cache.has(key)){
      const data=cache.get(key);
      cache.delete(key);cache.set(key,data);draw(svg,data,duration);return;
    }
    const job=pending.get(key)||queued.get(key);
    if(job){job.targets.push(target);return;}
    queued.set(key,{id,start,duration,stereo,expectedSamples,channels,targets:[target]});run();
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
    if(view.mode==='off'||!asset?.hasAudio||clip.audioDetached||!['video','audio'].includes(clip.kind))return;
    const start=round(Number(clip.sourceIn||0)), duration=round(Number(clip.duration));
    if(!Number.isFinite(start)||!Number.isFinite(duration)||start<0||duration<=0)return;
    const svg=document.createElementNS(SVG,'svg');
    svg.classList.add('cs-clip-wave');
    svg.setAttribute('viewBox','0 0 1000 100');
    svg.setAttribute('preserveAspectRatio','none');
    svg.setAttribute('aria-hidden','true');
    // It is appended now so request cleanup can detect replacement of a timeline row.
    clipNode.append(svg);
    const channels=view.mode==='channels',labelled=channels||view.mode==='mixed';
    const stereo=view.mode==='auto'&&asset.type==='audio'&&Number.isSafeInteger(asset.nativeWavSamples)&&asset.nativeWavSamples>0&&duration<=10&&Math.round(start*48000)<asset.nativeWavSamples;
    const expectedSamples=stereo?Math.min(Math.round(duration*48000),asset.nativeWavSamples-Math.round(start*48000)):0;
    if(stereo||labelled){const badge=document.createElement('span');badge.className='cs-wave-label';badge.hidden=true;badge.setAttribute('aria-hidden','true');clipNode.append(badge);}
    const target={id:asset.id,start,duration,key:[asset.id,start,duration,...(stereo?['stereo',expectedSamples,++stereoSerial]:channels?['channels']:[])].join(':'),svg,stereo,expectedSamples,channels};
    if(!stereo&&cache.has(target.key)){
      queueMicrotask(()=>{if(canDraw(svg))enqueue(target);});
    }else if(observer){
      watched.set(clipNode,target);observer.observe(clipNode);cleanup();
    }else{
      queueMicrotask(()=>{if(canDraw(svg))enqueue(target);});
    }
  }
  window.addEventListener('cutstudio:language',()=>{for(const node of document.querySelectorAll('.cs-clip-wave[data-wave-mode]'))modeLabel(node,node.dataset.waveMode);});
  window.CutStudioWaveform=Object.freeze({mount,configure,trackOff});
})();
