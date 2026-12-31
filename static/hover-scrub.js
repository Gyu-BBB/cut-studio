// Moving the pointer over a video in the bin shows the frame at that position, `,` and `.` do the
// same with the keyboard, and every video gets a real picture instead of a symbol. Two shared
// players read only the parts they need; pictures are kept in a bounded cache.
(() => {
  'use strict';
  const LIMIT=240,WIDTH=192,WAIT=6000;
  // The project frame at a position from 0 to 1. Frames are counted at the project rate.
  function frameAt(fraction,duration,fps){
    const count=Math.max(1,Math.floor(duration*fps+1e-6));
    return Math.min(count-1,Math.max(0,Math.floor(Math.max(0,Math.min(1,fraction))*count)));
  }
  // The middle of a frame, so rounding in the player cannot land on its neighbour.
  const timeOf=(frame,fps,duration)=>Math.max(0,Math.min((frame+.5)/fps,Math.max(0,duration-.001)));
  const stepFraction=(fraction,direction,duration,fps,small=false)=>{
    const count=Math.max(1,Math.floor(duration*fps+1e-6)),step=small?1:Math.max(1,Math.round(count/20));
    const frame=Math.max(0,Math.min(count-1,frameAt(fraction,duration,fps)+direction*step));
    return (frame+.5)/count;
  };
  // The chosen representative frame, or one tenth into the source where fades are usually over.
  function posterFrame(poster,duration,fps){
    const count=Math.max(1,Math.floor(duration*fps+1e-6));
    return poster?Math.max(0,Math.min(count-1,Math.round(poster.frame*fps/poster.fps))):Math.min(count-1,Math.floor(count/10));
  }
  function createCache(limit=LIMIT){
    const rows=new Map();
    return {
      get(key){const value=rows.get(key);if(value!==undefined){rows.delete(key);rows.set(key,value);}return value;},
      set(key,value){rows.delete(key);rows.set(key,value);while(rows.size>limit)rows.delete(rows.keys().next().value);},
      clear(){rows.clear();},get size(){return rows.size;}
    };
  }
  // Serves one request at a time through `load(job)`. `replace` drops what waits and makes the
  // running result stale; a stale or cancelled request resolves to null and is never shown.
  function createReader(load,{replace=false}={}){
    let waiting=[],running=null;
    async function next(){
      if(running||!waiting.length)return;
      const job=running=waiting.shift();
      let result=null;
      if(job.alive())try{result=await load(job);}catch{result=null;}
      running=null;job.done(job.stale||!job.alive()?null:result);next();
    }
    return {request(detail,alive=()=>true){
      return new Promise(done=>{
        if(replace){for(const job of waiting)job.done(null);waiting=[];if(running)running.stale=true;}
        waiting.push({...detail,alive,done,stale:false});next();
      });
    }};
  }
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze({frameAt,timeOf,stepFraction,posterFrame,createCache,createReader});return;}

  const F=window.CutStudioFeatures,ui=F.ui,{node}=ui,t=(ko,en)=>ui.pick([ko,en]);
  const OPTION='cutStudioHoverScrub-v1';
  F.register('hover-scrub',host=>{
    const cache=createCache(),positions=new Map(),broken=new Set();
    let enabled=true;try{enabled=localStorage.getItem(OPTION)!=='off';}catch{}
    const until=(target,name,ready)=>new Promise((ok,fail)=>{
      if(ready())return ok();
      const timer=setTimeout(()=>finish(fail),WAIT),done=()=>finish(ok),error=()=>finish(fail);
      function finish(settle){clearTimeout(timer);target.removeEventListener(name,done);target.removeEventListener('error',error);settle();}
      target.addEventListener(name,done);target.addEventListener('error',error);
    });
    // One hidden player per reader. It opens a file only when a frame of it is wanted.
    function player(options){
      const video=document.createElement('video');video.muted=true;video.preload='metadata';video.playsInline=true;
      let idle=0;
      const release=()=>{video.removeAttribute('src');video.load();};
      return createReader(job=>read(job).catch(error=>{broken.add(job.url);release();throw error;}),options);
      async function read(job){
        clearTimeout(idle);
        if(video.getAttribute('src')!==job.url){video.src=job.url;await until(video,'loadedmetadata',()=>video.readyState>=1&&video.getAttribute('src')===job.url&&video.duration>0);}
        if(job.stale)return null;
        const seeking=Math.abs(video.currentTime-job.time)>1e-4;
        if(seeking){const seeked=until(video,'seeked',()=>false);video.currentTime=job.time;await seeked;}
        await until(video,'canplay',()=>video.readyState>=2);
        idle=setTimeout(release,20000);
        if(!video.videoWidth)return null;
        const canvas=document.createElement('canvas');canvas.width=WIDTH;canvas.height=Math.max(2,Math.round(WIDTH*video.videoHeight/video.videoWidth));
        canvas.getContext('2d').drawImage(video,0,0,canvas.width,canvas.height);
        cache.set(job.key,canvas);return canvas;
      }
    }
    const hover=player({replace:true}),posters=player();
    const keyOf=(asset,frame)=>asset.id+'|'+host.previewSource(asset)+'|'+host.project.fps+'|'+frame;
    async function picture(asset,frame,reader,alive){
      const url=host.previewSource(asset),key=keyOf(asset,frame),known=cache.get(key);
      if(!known&&broken.has(url))return null;
      return known??reader.request({url,key,time:timeOf(frame,host.project.fps,asset.duration)},alive);
    }
    function paint(thumb,canvas){
      let target=thumb.querySelector('canvas');
      if(!target){target=document.createElement('canvas');target.setAttribute('aria-hidden','true');thumb.replaceChildren(target);}
      target.width=canvas.width;target.height=canvas.height;target.getContext('2d').drawImage(canvas,0,0);
    }
    const posterOf=asset=>{
      const meta=window.CutStudioBinMetadata;
      return posterFrame(meta.itemOf(meta.read(host.project),asset.id).poster,asset.duration,host.project.fps);
    };
    // A known picture is painted at once; a new one is made when its card comes into view.
    const wanted=new WeakMap(),inView=new IntersectionObserver(entries=>{
      for(const {target:thumb,isIntersecting} of entries){
        if(!isIntersecting)continue;
        inView.unobserve(thumb);
        const {asset,project}=wanted.get(thumb),alive=()=>thumb.isConnected&&host.project.id===project;
        void picture(asset,posterOf(asset),posters,alive).then(canvas=>{if(canvas&&alive()&&!thumb.classList.contains('is-scrubbing'))paint(thumb,canvas);});
      }
    });
    function showPoster(asset,thumb){
      const known=cache.get(keyOf(asset,posterOf(asset)));
      if(known){paint(thumb,known);return;}
      wanted.set(thumb,{asset,project:host.project.id});inView.observe(thumb);
    }
    const popup=node('div','bin-scrub'),big=node('canvas'),time=node('span');popup.hidden=true;popup.setAttribute('aria-hidden','true');popup.append(big,time);document.body.append(popup);
    let current=null;
    function hide(){
      if(!current)return;
      const {asset,thumb}=current;current=null;popup.hidden=true;thumb.classList.remove('is-scrubbing');
      if(thumb.isConnected)showPoster(asset,thumb);
    }
    function scrub(asset,thumb,card,fraction,speak=false){
      if(current&&current.thumb!==thumb)hide();
      const token=current={asset,thumb},fps=host.project.fps,frame=frameAt(fraction,asset.duration,fps),label=host.timecode(frame/fps);
      positions.set(asset.id,fraction);thumb.classList.add('is-scrubbing');thumb.style.setProperty('--at',fraction*100+'%');
      if(speak)say(t('미리보기 ','Preview ')+label);
      void picture(asset,frame,hover,()=>current===token&&thumb.isConnected).then(canvas=>{
        if(!canvas||current!==token||!thumb.isConnected)return;
        paint(thumb,canvas);
        big.width=canvas.width;big.height=canvas.height;big.getContext('2d').drawImage(canvas,0,0);time.textContent=label+' · '+frame+'f';
        const box=card.getBoundingClientRect();popup.hidden=false;
        popup.style.left=Math.max(6,Math.min(innerWidth-popup.offsetWidth-6,box.right+8))+'px';
        popup.style.top=Math.max(6,Math.min(innerHeight-popup.offsetHeight-6,box.top))+'px';
      });
    }
    const live=node('span','sr');live.setAttribute('role','status');document.body.append(live);
    const say=text=>{live.textContent=text;};
    // Used by the media panel and by every other bin view.
    function attach(card,thumb,asset){
      if(asset.type!=='video'||!(asset.duration>0))return;
      showPoster(asset,thumb);
      card.addEventListener('pointermove',ev=>{
        if(!enabled||ev.buttons||ev.pointerType==='touch')return;
        const box=(thumb.offsetWidth>90?thumb:card).getBoundingClientRect();
        scrub(asset,thumb,card,(ev.clientX-box.left)/Math.max(1,box.width));
      });
      card.addEventListener('pointerleave',hide);card.addEventListener('dragstart',hide);
      card.addEventListener('focusout',ev=>{if(current?.asset===asset&&!card.contains(ev.relatedTarget))hide();});
    }
    // `,` and `.` step through the source of the focused card, with Shift one frame at a time.
    function key(asset,card,ev){
      const direction=ev.code==='Comma'?-1:ev.code==='Period'?1:0,thumb=card.querySelector('.asset-thumb');
      if(!direction||ev.metaKey||ev.ctrlKey||ev.altKey||asset.type!=='video'||!thumb)return false;
      scrub(asset,thumb,card,stepFraction(positions.get(asset.id)??0,direction,asset.duration,host.project.fps,ev.shiftKey),true);return true;
    }
    window.CutStudioHoverScrub=Object.freeze({attach,key,frameOf:asset=>current?.asset===asset?frameAt(positions.get(asset.id)??0,asset.duration,host.project.fps):null});
    F.on('assetCard',({card,asset,thumb})=>attach(card,thumb,asset),30);
    F.on('loading',()=>{hide();positions.clear();broken.clear();});
    F.command({id:'bin.hover-scrub',ko:'빈 호버 미리보기 켜기·끄기',en:'Turn bin hover preview on or off',group:'media',keywords:'hover scrub thumbnail 호버 썸네일',run(){
      enabled=!enabled;hide();try{localStorage.setItem(OPTION,enabled?'on':'off');}catch{}
      host.notify(enabled?t('빈 호버 미리보기를 켰어요.','Bin hover preview is on.'):t('빈 호버 미리보기를 껐어요.','Bin hover preview is off.'));
    }});
    // The frame shown in the source monitor becomes the representative picture.
    const choose=ui.button('',()=>{
      const session=host.sourceSession,meta=window.CutStudioBinMetadata,asset=session?.asset;
      if(asset?.type!=='video'||!host.project.assets.some(a=>a.id===asset.id))return;
      const fps=host.project.fps,frame=Math.min(Math.max(0,Math.floor(asset.duration*fps+1e-6)-1),Math.floor(session.node.currentTime*fps+1e-3));
      const result=meta.describe(meta.read(host.project),[asset.id],{poster:{frame,fps}});
      host.mutate(()=>meta.store(host.project,result.meta),['대표 프레임 지정','Set representative frame']);
      host.notify(t('현재 프레임을 빈의 대표 그림으로 정했어요.','The current frame is now the picture in the bin.'));
    });
    choose.id='source-set-poster';
    const label=()=>{choose.textContent=t('현재 프레임을 대표 그림으로','Use frame as bin picture');};label();ui.onLanguage(label);
    document.getElementById('source-mark-out')?.after(choose);
    const overlay=document.getElementById('source-overlay');
    if(overlay)new MutationObserver(()=>{hide();choose.hidden=host.sourceSession?.asset.type!=='video';}).observe(overlay,{attributes:true,attributeFilter:['open']});
    // A redraw replaces the card under the pointer.
    F.on('render',()=>{if(current&&!current.thumb.isConnected)hide();});
  },90);
  ui.style('hover-scrub',`
.asset-thumb canvas{width:100%;height:100%;object-fit:cover;display:block}
.asset-thumb.is-scrubbing{position:relative;border-color:var(--accent)}
.asset-thumb.is-scrubbing::after{content:"";position:absolute;inset-block:0;left:var(--at,0);width:1px;background:#fff}
.bin-scrub{position:fixed;z-index:55;pointer-events:none;display:grid;gap:3px;padding:5px;background:#15161c;border:1px solid #4b465b;border-radius:8px;box-shadow:0 12px 34px #000a;font:11px var(--mono);color:var(--text)}
.bin-scrub[hidden]{display:none}.bin-scrub canvas{width:240px;height:auto;display:block;border-radius:4px}
`);
})();
