// Pictures of source frames inside the clips on the timeline, and the dialog for how clips look.
(() => {
  'use strict';
  const MODES=Object.freeze(['ends','interval','off']);
  const STEPS=Object.freeze([1,2,5,10,15,30,60,150,300,600,1800,3600,9000,18000,54000]);
  const toFrame=(seconds,fps)=>Math.floor(Number(seconds)*fps+.5+1e-8);
  // The request for the source frame that frame `k` of a clip shows: [rule, ...numbers], see media_thumbnails.py.
  function sample(clip,k,fps,retime){
    if(clip.kind==='image')return ['still'];
    if(clip.kind!=='video')return null;
    const source=toFrame(clip.sourceIn??0,fps);
    if(clip.speedCurve||clip.reverseVideo)return ['near',Math.floor(retime.time(clip,clip.start+k/fps,fps)*fps)];
    if(clip.freezeAt!=null)return ['after',toFrame(clip.freezeAt,fps)];
    const rate=clip.ratePercent??100;
    return rate===100?['at',source+k]:['rate',source,rate,k];
  }
  // Places of the pictures in a clip: {k,x} with x in pixels from the clip start, or null for the right end.
  // `from` and `to` limit the work for a long clip to its visible part.
  function places({mode,length,zoom,fps,tile,from=0,to=Infinity,anchor=0}){
    const width=length/fps*zoom,rows=[];
    if(mode==='off'||length<1||width<20||!(tile>0))return rows;
    if(from<tile)rows.push({k:0,x:0});
    if(mode==='ends'){
      if(length>1&&width>=tile*1.5&&to>width-tile)rows.push({k:length-1,x:null});
      return rows;
    }
    const step=STEPS.find(n=>n/fps*zoom>=tile+2)??STEPS.at(-1),size=step/fps*zoom;
    // Pictures sit on whole steps of the source, so a trim keeps the ones that are already there.
    for(let k=step-anchor%step+step*Math.max(0,Math.floor((from-tile)/size)-1);k<length;k+=step){
      const x=k/fps*zoom;
      if(x>to||x>width-tile/3)break;
      if(x>=tile+2&&x>from-tile)rows.push({k,x});
    }
    return rows;
  }
  // What a track row says about its pictures. Without a word they are shown.
  const shownBy=value=>value===undefined?null:!/^(0|false|off|no)$/i.test(value.trim());
  const cleanMode=value=>MODES.includes(value)?value:'ends';
  const pure=Object.freeze({MODES,STEPS,sample,places,shownBy,cleanMode});
  if(typeof module==='object'&&module.exports){module.exports=pure;return;}

  const F=window.CutStudioFeatures,{node,pick}=F.ui;
  const MODE_KEY='cutStudioClipThumbnails',TRACK_KEY='cutStudioThumbnailTracksOff';
  const load=(key,fallback)=>{try{return JSON.parse(localStorage.getItem(key))??fallback;}catch{return fallback;}};
  const store=(key,value)=>{try{localStorage.setItem(key,JSON.stringify(value));return true;}catch{return false;}};
  F.ui.style('clip-thumbnails',`
.tl-thumbs{position:absolute;inset:0;overflow:hidden;pointer-events:none;border-radius:inherit}
.tl-thumb{position:absolute;top:0;height:100%;width:auto;max-width:none;transform:translateX(var(--trim-shift,0px));border-right:1px solid #0009;user-select:none}
.tl-thumb.is-last{right:0;transform:none;border-right:0;border-left:1px solid #0009}
.tl-thumb:not([src]){display:none}
.tl-clip.is-trimming .tl-thumb.is-last{visibility:hidden}
.tl-clip.has-thumbs>.tl-clip-label{position:relative;padding:0 5px;border-radius:4px;background:#120f1be0;color:#fff}
`);

  /* ---- One dialog for the look of clips. Other modules add their part. ---- */
  const sections=[];let dialog=null;
  window.CutStudioClipDisplay=Object.freeze({
    add(build,order=100){sections.push({build,order});sections.sort((a,b)=>a.order-b.order);if(dialog?.isOpen)dialog.refresh();},
    open(){dialog?.open();}
  });

  F.register('clip-thumbnails',host=>{
    const scroll=document.getElementById('timeline-scroll'),client=[...crypto.getRandomValues(new Uint8Array(16))].map(n=>n.toString(16).padStart(2,'0')).join('');
    const strips=new Map();              // clip id -> {root,sign}
    const pictures=new Map();            // request key -> {url} or {state,until}
    const KEEP=900;
    let mode=cleanMode(load(MODE_KEY,'ends')),off=new Set(load(TRACK_KEY,[])),wants=new Map(),frame=0,timer=0,sending=false,leased=false;

    const trackOn=(trackId,row)=>shownBy(row?.dataset.showThumbs)??!off.has(host.project.id+'/'+trackId);
    const schedule=()=>{if(!frame)frame=requestAnimationFrame(sync);};
    function known(key){
      const hit=pictures.get(key);
      if(hit?.until&&hit.until<performance.now()){pictures.delete(key);return null;}
      if(hit){pictures.delete(key);pictures.set(key,hit);}
      return hit??null;
    }
    // Draw the strips of the clips on screen and collect the pictures that are still missing.
    function sync(){
      frame=0;wants=new Map();
      const fps=host.project.fps,zoom=host.zoom,view=scroll.scrollLeft,wide=scroll.clientWidth,heights=new Map(),used=new Set();
      const assets=new Map(host.project.assets.map(asset=>[asset.id,asset])),rows=[];
      for(const clip of host.project.clips){
        const box=host.clipNode(clip.id),asset=assets.get(clip.assetId),lane=host.laneLine(clip.trackId);
        if(!box?.matches('.tl-clip:not(.tl-keyboard-only)')||!lane||!asset||!['video','image'].includes(clip.kind)||mode==='off'||!trackOn(clip.trackId,lane.parentNode))continue;
        if(!heights.has(clip.trackId))heights.set(clip.trackId,Math.max(12,lane.clientHeight-12));
        rows.push({clip,box,asset,height:heights.get(clip.trackId)});
      }
      for(const {clip,box,asset,height} of rows){
        used.add(clip.id);
        const old=strips.get(clip.id);
        // The edge of this clip is being dragged. Its strip follows and is drawn again afterwards.
        if(old&&box.classList.contains('is-trimming')){if(old.root.parentNode!==box)box.prepend(old.root);continue;}
        const x=clip.start*zoom,source=toFrame(clip.sourceIn??0,fps),from=view-300-x,to=view+wide+300-x;
        const tile=Math.max(8,Math.round(height*Math.min(4,(asset.width||16)/(asset.height||9))));
        const list=places({mode,length:toFrame(clip.duration,fps),zoom,fps,tile,from,to,anchor:clip.kind==='video'&&!host.retimed(clip)?source:0})
          .map(place=>({...place,key:JSON.stringify([asset.id,fps,...sample(clip,place.k,fps,window.CutStudioRetime)])}));
        const sign=JSON.stringify(list),strip=old??{root:node('span','tl-thumbs'),sign:null};
        if(!old){strip.root.setAttribute('aria-hidden','true');strips.set(clip.id,strip);}
        if(strip.sign!==sign){
          strip.sign=sign;
          const reuse=new Map([...strip.root.children].map(img=>[img.dataset.key+img.className,img]));
          strip.root.replaceChildren(...list.map(place=>{
            const cls='tl-thumb'+(place.x===null?' is-last':''),img=reuse.get(place.key+cls)??node('img',cls);
            reuse.delete(place.key+cls);
            Object.assign(img,{alt:'',draggable:false,decoding:'sync'});img.dataset.key=place.key;img.style.left=place.x===null?'':place.x+'px';
            return img;
          }));
        }
        if(strip.root.parentNode!==box)box.prepend(strip.root);
        box.classList.toggle('has-thumbs',list.length>0);
        for(const img of strip.root.children){
          const hit=known(img.dataset.key);
          if(hit?.url){if(img.getAttribute('src')!==hit.url)img.src=hit.url;}
          else{img.removeAttribute('src');if(!hit)wants.set(img.dataset.key,true);}
        }
      }
      for(const [id,strip] of strips)if(!used.has(id)){strip.root.parentNode?.classList.remove('has-thumbs');strip.root.remove();strips.delete(id);}
      if(!timer&&!sending&&(wants.size||leased))timer=setTimeout(ask,120);
    }
    function show(key,url){
      for(const strip of strips.values())for(const img of strip.root.children)if(img.dataset.key===key)img.src=url;
    }
    // A failed picture is asked for again after a while, as long as its clip is still in view.
    function fail(key,state,wait){pictures.set(key,{state,until:performance.now()+wait});setTimeout(schedule,wait+50);}
    async function keep(key,id){
      let blob=null;
      try{const reply=await fetch('/api/x/thumbnails/image/'+id);if(reply.ok)blob=await reply.blob();}catch{}
      if(!blob){fail(key,'failed',15000);return;}
      const url=URL.createObjectURL(blob);
      pictures.set(key,{url});show(key,url);
      while(pictures.size>KEEP){const [first,row]=pictures.entries().next().value;pictures.delete(first);if(row.url)URL.revokeObjectURL(row.url);}
    }
    // Ask for the missing pictures. The server forgets a request after a few seconds, so this repeats while
    // something is missing. An empty request stops work that nobody waits for.
    async function ask(){
      timer=0;
      if(sending)return;
      const keys=document.hidden||host.playing?[]:[...wants.keys()].slice(0,48);
      if(!keys.length&&!leased)return;
      sending=true;let waiting=0;
      try{
        const want=keys.map(key=>{const [id,,...rest]=JSON.parse(key);return [id,...rest];});
        const {items}=await host.json('/api/x/thumbnails/request',{client,fps:keys.length?JSON.parse(keys[0])[1]:host.project.fps,want});
        const done=[];
        items.forEach((item,i)=>{
          if(item.state==='queued')waiting++;
          else if(item.state==='ready'){wants.delete(keys[i]);done.push(keep(keys[i],item.id));}
          else{wants.delete(keys[i]);fail(keys[i],item.state,60000);}
        });
        leased=waiting>0;await Promise.all(done);
      }catch{leased=false;for(const key of keys)if(wants.delete(key))fail(key,'failed',15000);}
      finally{sending=false;}
      if(!timer&&(wants.size||leased)&&!document.hidden&&!host.playing)timer=setTimeout(ask,waiting?600:60);
    }
    // A replaced source file gives another picture for the same frame, so ask again.
    let sources='';
    F.on('assets',()=>{
      const now=JSON.stringify(host.project.assets.filter(a=>a.type!=='audio').map(a=>[a.id,a.duration,a.size,a.url]));
      if(now===sources)return;
      sources=now;for(const row of pictures.values())if(row.url)URL.revokeObjectURL(row.url);
      pictures.clear();for(const strip of strips.values())strip.sign=null;schedule();
    });
    for(const name of ['timeline','timelineWindow','transport','dragEnd'])F.on(name,schedule);
    scroll.addEventListener('scroll',schedule,{passive:true});
    document.addEventListener('visibilitychange',schedule);
    new MutationObserver(schedule).observe(document.getElementById('timeline'),{subtree:true,attributes:true,attributeFilter:['data-show-thumbs','data-track-height']});

    const names={ends:['처음과 끝 프레임','First and last frame'],interval:['일정한 간격으로','At intervals'],off:['표시 안 함','Off']};
    window.CutStudioClipDisplay.add(view=>{
      const box=node('fieldset');box.append(node('legend',null,pick(['썸네일','Thumbnails'])));
      const select=F.ui.select(MODES.map(id=>[id,pick(names[id])]),mode);select.id='clip-thumbnail-mode';
      const save=()=>{view.say(store(MODE_KEY,mode)&&store(TRACK_KEY,[...off].slice(-200))?pick(['저장했어요. 프로젝트에는 영향을 주지 않아요.','Saved. The project does not change.']):pick(['이 창에서만 적용돼요.','Applies to this window only.']),false);schedule();};
      select.addEventListener('change',()=>{mode=cleanMode(select.value);save();});
      box.append(F.ui.field(pick(['클립에 보일 원본 프레임','Source frames in clips']),select));
      const tracks=host.project.tracks.filter(track=>track.type==='visual'&&track.role!=='caption').reverse();
      // The track headers may carry their own switches. Then this list would say the same twice.
      if(!document.querySelector('#timeline .tl-track[data-show-thumbs]'))for(const track of tracks){
        const id=host.project.id+'/'+track.id,input=F.ui.input('checkbox',!off.has(id));input.dataset.thumbTrack=track.id;
        input.addEventListener('change',()=>{off[input.checked?'delete':'add'](id);save();});
        box.append(F.ui.field(track.name,input,{inline:true}));
      }
      return box;
    },10);

    dialog=F.ui.dialog({id:'clip-display-dialog',ko:'클립 표시',en:'Clip display',build(body,view){for(const {build} of sections){const part=build(view);if(part)body.append(part);}}});
    const open=node('button');open.id='clip-display-open';open.type='button';open.setAttribute('aria-haspopup','dialog');open.addEventListener('click',()=>dialog.open());
    const label=()=>{open.textContent=pick(['클립 표시','Clip display']);open.title=pick(['썸네일·파형·배지를 어떻게 보일지 정해요.','Choose how thumbnails, waveforms and badges look.']);};
    document.getElementById('manage-tracks')?.after(open);label();F.ui.onLanguage(label);
    F.command({id:'timeline.clip-display',ko:'클립 표시 설정',en:'Clip display options',group:'timeline',keywords:'thumbnail waveform badge 썸네일 파형 배지',run:()=>dialog.open()});
    schedule();
  });
})();
