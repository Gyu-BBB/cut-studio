// Timeline preview cache.  The timeline is cut into fixed two-second segments.  Every
// segment has a signature of everything that can change its picture or sound; the server
// renders missing segments with the export renderer and stores them under that signature
// (preview_cache.py).  An edit changes only the signatures of the segments it touches, so
// a stale file is simply never asked for, and undo finds the old file again.
(()=>{
  'use strict';
  const SECONDS=2,SCHEMA=1;
  // -- SHA-256, synchronous so that a draw call can never use an outdated signature.
  const K=[],H0=[];
  for(let n=2;K.length<64;n++){
    let prime=true;for(let d=2;d*d<=n;d++)if(n%d===0){prime=false;break;}
    if(!prime)continue;
    if(H0.length<8)H0.push(Math.sqrt(n)*0x100000000|0);
    K.push(Math.cbrt(n)*0x100000000|0);
  }
  const words=new Int32Array(64);
  function sha256(text){
    const input=new TextEncoder().encode(text),size=(input.length+72)>>6<<6,data=new Uint8Array(size),view=new DataView(data.buffer),h=[...H0];
    data.set(input);data[input.length]=0x80;
    view.setUint32(size-8,Math.floor(input.length/0x20000000));view.setUint32(size-4,input.length<<3>>>0);
    const rot=(x,n)=>x>>>n|x<<32-n;
    for(let at=0;at<size;at+=64){
      for(let i=0;i<16;i++)words[i]=view.getInt32(at+i*4);
      for(let i=16;i<64;i++){
        const a=words[i-15],b=words[i-2];
        words[i]=words[i-16]+(rot(a,7)^rot(a,18)^a>>>3)+words[i-7]+(rot(b,17)^rot(b,19)^b>>>10)|0;
      }
      let [a,b,c,d,e,f,g,j]=h;
      for(let i=0;i<64;i++){
        const x=j+(rot(e,6)^rot(e,11)^rot(e,25))+(e&f^~e&g)+K[i]+words[i]|0;
        const y=(rot(a,2)^rot(a,13)^rot(a,22))+(a&b^a&c^b&c)|0;
        j=g;g=f;f=e;e=d+x|0;d=c;c=b;b=a;a=x+y|0;
      }
      [a,b,c,d,e,f,g,j].forEach((v,i)=>{h[i]=h[i]+v|0;});
    }
    return h.map(v=>(v>>>0).toString(16).padStart(8,'0')).join('');
  }

  // -- What a signature contains.
  const set=text=>new Set(text.trim().split(/\s+/));
  // Root fields that never reach the renderer.  Every other field counts, known or not.
  const ROOT_IGNORED=set(`id version name width height fps tracks assets clips markers exportRange clipGroups subclips projectMetadata
    aafReferenceBinding aafTimecode edlExchange mediaBin projectNotes editTargets binMetadata markerDetails`);
  const TRACK_IGNORED=set('id name type muted locked syncRipple audioSolo audioGainDb height color colorLabel collapsed targeted');
  const CLIP_IGNORED=set('name lutName avPeerId avOriginId colorLabel');
  const ASSET_IGNORED=set('name url previewUrl proxyUrl filename previewFilename bin tags rating favorite');
  // Fields that only change the picture: they cannot reach a neighbouring segment through its sound.
  const PICTURE_ONLY=set(`x y scale opacity rotation brightness contrast saturation cropLeft cropRight cropTop cropBottom
    maskShape maskPath maskX maskY maskWidth maskHeight maskFeather maskInvert maskCompound maskKeys maskSimilarity maskFrameEdits maskSourceSpan
    fadeIn fadeOut endX endY lutId effects blendMode transformKeys motionKeys stabilization trackMatte transition text fontSize color fontFamily
    textAlign lineSpacing layerGloss layerOutline layerShadow`);
  // A clip with only these fields looks the same however long it is, so trimming its
  // end keeps the earlier segments valid.
  const STEADY=set(`id trackId kind assetId start duration sourceIn x y scale opacity rotation volume brightness contrast saturation
    cropLeft cropRight cropTop cropBottom maskShape maskPath maskX maskY maskWidth maskHeight maskFeather maskInvert maskCompound
    fadeIn fadeOut audioFadeIn audioFadeOut endX endY lutId effects blendMode text fontSize color fontFamily textAlign lineSpacing
    transition audioCrossfade audioDetached audioFromVideo`);
  const STEADY_EFFECTS=set(`binaryThreshold centeredVignette chromaKey directionalBlur gaussianBlur highlightGlow lensWarp mirrorHorizontal
    mirrorVertical photoEmboss photoGray posterize privacyMosaic radialBlur rgbChannelRoute rgbCurves sdrGrade sharpen spinBlur`);
  // Values that the server fills in on saving; leaving them out keeps signatures equal across a save.
  const DEFAULTS=Object.freeze({x:.5,y:.5,scale:1,opacity:1,rotation:0,volume:1,brightness:0,contrast:1,saturation:1,cropLeft:0,cropRight:0,
    cropTop:0,cropBottom:0,maskShape:'none',maskX:.5,maskY:.5,maskWidth:.7,maskHeight:.7,maskFeather:0,maskInvert:false,fadeIn:0,fadeOut:0,
    audioFadeIn:0,audioFadeOut:0});
  const SOUND_REACH=.1,LONG_REACH=10;     // seconds: the limiter's memory; feature filters of unknown memory
  const empty=v=>v===undefined||v===null;
  function canonical(value){
    if(typeof value==='number')return Number.isFinite(value)?String(Math.round(value*1e6)/1e6+0):'0';
    if(Array.isArray(value))return '['+value.map(v=>empty(v)?'null':canonical(v)).join()+']';
    if(value&&typeof value==='object')
      return '{'+Object.keys(value).filter(k=>!empty(value[k])).sort().map(k=>JSON.stringify(k)+':'+canonical(value[k])).join()+'}';
    return JSON.stringify(value);
  }
  const toFrame=(seconds,fps)=>Math.floor(seconds*fps+.5+1e-8);
  const plain=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
  function hasEffects(value,types,depth=0){
    if(depth>4||!value||typeof value!=='object')return false;
    if(!Array.isArray(value)&&typeof value.type==='string'&&types.has(value.type))return true;
    return Object.values(value).some(v=>hasEffects(v,types,depth+1));
  }
  // Keep only the rows of a feature list that can concern this segment.
  function prune(value,segment,clipIds,fps){
    if(!Array.isArray(value))return value;
    return value.filter(row=>{
      if(!plain(row))return true;
      if(typeof row.clipId==='string'&&clipIds.has(row.clipId)&&!segment.ids.has(row.clipId))return false;
      const from=row.start??row.in,to=row.end??row.out??(typeof row.duration==='number'?from+row.duration:undefined);
      if(typeof from!=='number'||typeof to!=='number')return true;
      const touches=scale=>from*scale<segment.out+fps/2&&to*scale>segment.in-fps/2;
      return touches(fps)||touches(1);
    });
  }

  // `env` carries the two geometry helpers of the editor and the registered effect types.
  function createSigner(project,env={}){
    const fps=project.fps,step=SECONDS*fps,ignored=env.ignored??new Set(),types=env.effectTypes??new Set();
    const order=new Map(project.tracks.map((t,i)=>[t.id,{t,i}])),mattes=new Set(project.clips.filter(c=>c.trackMatte).map(c=>c.trackMatte.track));
    const assets=new Map(project.assets.map(a=>[a.id,a])),clipIds=new Set(project.clips.map(c=>c.id));
    const solo=project.tracks.some(t=>!t.muted&&t.audioSolo===true);
    const shown=project.clips.filter(c=>order.has(c.trackId)&&(!order.get(c.trackId).t.muted||mattes.has(c.trackId)));
    const enabled=shown.filter(c=>!order.get(c.trackId).t.muted);
    const fades=env.intervals?.(enabled)??new Map(),hasTransitions=enabled.some(c=>c.transition);
    const pick=(row,skip)=>Object.fromEntries(Object.entries(row).filter(([k,v])=>!skip.has(k)&&!ignored.has(k)&&!empty(v)));
    const extras=pick(project,ROOT_IGNORED),trackExtras=project.tracks.filter(t=>!t.muted).map(t=>pick(t,TRACK_IGNORED));
    const programme=Object.keys(extras).some(k=>!['stillWorkingColor','trackAdjustment','trackColorAdjustment'].includes(k))||trackExtras.some(t=>Object.keys(t).some(k=>!['role','psdRaster'].includes(k)));
    const temporal=programme&&(hasEffects(extras,types)||hasEffects(trackExtras,types));
    const end=Math.max(0,...project.clips.filter(c=>!mattes.has(c.trackId)).map(c=>toFrame(c.start,fps)+toFrame(c.duration,fps)));
    const rows=shown.map((c,index)=>{
      const f0=toFrame(c.start,fps),f1=f0+toFrame(c.duration,fps),asset=assets.get(c.assetId);
      const own=pick(c,CLIP_IGNORED);
      for(const [k,v] of Object.entries(DEFAULTS))if(own[k]===v)delete own[k];
      if(own.endX===(c.x??.5))delete own.endX;
      if(own.endY===(c.y??.5))delete own.endY;
      const unknown=Object.keys(own).some(k=>!STEADY.has(k));
      const steady=!unknown&&!('endX' in own)&&!('endY' in own)&&(c.effects??[]).every(fx=>fx.enabled===false||STEADY_EFFECTS.has(fx.type)&&!fx.keyframes&&!fx.keys);
      delete own.transition;delete own.audioCrossfade;
      if(own.effects&&!own.effects.length)delete own.effects;
      const {t,i}=order.get(c.trackId),audible=c.kind==='audio'||c.kind==='video'&&c.volume!==0&&asset?.hasAudio!==false;
      const facts=asset?pick(asset,ASSET_IGNORED):null,mix=audible?{gain:t.audioGainDb||0,silent:solo&&t.audioSolo!==true}:null;
      const body={...own};if(steady)for(const k of ['duration','fadeOut','audioFadeOut'])delete body[k];
      const sound=Object.fromEntries(Object.entries(own).filter(([k])=>!PICTURE_ONLY.has(k)));
      const next={...sound};for(const k of ['id','duration','audioFadeOut'])delete next[k];
      const extra=canonical({facts,mix,matte:mattes.has(c.trackId)||null});
      const odd=c.kind!=='audio'&&Math.abs(c.start*1e6-Math.round(c.start*1e6))>1e-4;
      return {c,f0,f1,layer:i,index,steady,unknown,audible,odd,whole:canonical(own)+extra,body:canonical(body)+extra,sound:audible?canonical(sound)+extra:'',next:audible?canonical(next)+extra:'',
        fadeOut:toFrame(Math.max(c.fadeOut||0,c.audioFadeOut||0),fps)};
    }).sort((a,b)=>a.layer-b.layer||a.index-b.index);
    const keys=new Map();
    const segment=index=>({in:index*step,out:Math.min((index+1)*step,end)});
    function describe(index,size){
      const {in:from,out:to}=segment(index),before=Math.ceil(SOUND_REACH*fps),far=LONG_REACH*fps,parts=[],ids=new Set(),layers=new Map();
      const layer=row=>{if(!layers.has(row.layer))layers.set(row.layer,layers.size);return layers.get(row.layer);};
      let clock=false;
      for(const row of rows){
        const seen=row.f0<to&&(row.f1>from||temporal&&row.f1>from-far);
        if(seen){
          ids.add(row.c.id);clock||=hasTransitions&&row.odd;
          // Up to the last frame that this segment shows, a steady clip does not depend on its end.
          const settled=row.steady&&row.f1-row.fadeOut>=to+1;
          parts.push([layer(row),settled?row.body:row.whole,settled?'':row.f1].join('|'));
          const tr=row.c.transition;
          if(tr&&row.f0+toFrame(tr.overlapDuration??tr.duration,fps)+1>=from)parts.push('T'+canonical({tr,on:!!env.active?.(row.c,enabled)}));
        }else if(row.audible&&row.f1<=from&&row.f1>from-(programme||row.unknown?far:before))parts.push('S'+layer(row)+row.sound+row.f1);
        else if(row.audible&&row.f0===to)parts.push('N'+layer(row)+(row.steady?row.next:row.sound));
        else continue;
        for(const f of fades.get(row.c.id)??[])if(toFrame(f.start,fps)<=to&&toFrame(f.start+f.duration,fps)>=from-before)parts.push('F'+canonical(f));
      }
      const near={in:from,out:to,ids},root={};
      for(const [k,v] of Object.entries(extras))root[k]=plain(v)?Object.fromEntries(Object.entries(v).map(([n,x])=>[n,prune(x,near,clipIds,fps)])):prune(v,near,clipIds,fps);
      return [SCHEMA,size,project.width,project.height,fps,from,to,clock,...parts,canonical(root),canonical(trackExtras.filter(t=>Object.keys(t).length))].join('\n');
    }
    function key(index,size){
      const name=index+'/'+size;
      if(!keys.has(name))keys.set(name,sha256(describe(index,size)).slice(0,40));
      return keys.get(name);
    }
    // Rough cost of live composition: many layers, blurs, retiming and keyframes cost most.
    function heavy(index){
      const {in:from,out:to}=segment(index);let cost=0;
      for(const row of rows)if(row.f0<to&&row.f1>from&&row.c.kind!=='audio'){
        const c=row.c;cost+=c.kind==='video'?2:1;
        cost+=(c.effects??[]).filter(fx=>fx.enabled!==false).length*2+(c.lutId?1:0)+(c.maskShape&&c.maskShape!=='none'?1:0)+(c.trackMatte?2:0);
        if(c.reverseVideo||c.speedCurve||c.frameInterpolation||c.stabilization)cost+=4;
        if(c.transition&&row.f0+toFrame(c.transition.duration,fps)>from)cost+=2;
      }
      return cost+(temporal?4:0)>=6;
    }
    return Object.freeze({fps,step,end,count:Math.ceil(end/step),segment,key,describe,heavy});
  }

  // Segment numbers that a frame range touches.
  function touched(signer,inFrame,outFrame){
    const first=Math.max(0,Math.floor(inFrame/signer.step)),last=Math.min(signer.count,Math.ceil(outFrame/signer.step));
    return Array.from({length:Math.max(0,last-first)},(_,i)=>first+i);
  }
  // Neighbouring segments with the same state share one mark on the ruler.
  function merge(states){
    const rows=[];
    states.forEach((state,i)=>{const last=rows[rows.length-1];if(last&&last.state===state)last.to=i+1;else rows.push({state,from:i,to:i+1});});
    return rows;
  }
  // Dropped frames of a playback run, separately for live composition and for the cache.
  function createDropMeter(){
    const totals={live:{expected:0,drawn:0},cached:{expected:0,drawn:0}};let last=null;
    return Object.freeze({
      totals,
      frame(n,cached){
        const mode=cached?'cached':'live';
        if(last&&last.mode===mode&&n>last.n&&n-last.n<500){totals[mode].expected+=n-last.n;totals[mode].drawn++;}
        if(!last||last.mode!==mode||n!==last.n)last={n,mode};
      },
      stop(){last=null;},
      reset(){last=null;for(const t of Object.values(totals))t.expected=t.drawn=0;}
    });
  }
  // Some decoders keep the 1024 samples of AAC start-up in front of the sound.  Fewer extra
  // samples, or exactly the padding that fills the last AAC frame, are at the end instead.
  function priming(samples,decoded){
    const extra=decoded-samples,padding=(1024-samples%1024)%1024;
    return extra>=1000&&Math.abs(extra-padding)>8?1024:0;
  }
  const api=Object.freeze({SECONDS,sha256,canonical,createSigner,touched,merge,createDropMeter,prune,priming});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}

  // -- Playback of cached files: double-buffered muted videos and one sample-exact sound chain.
  function createPlayer({host,route,onLoaded,onMissing}){
    const items=new Map(),loading=new Set();
    let chain=null,held=0;
    function drop(item){
      item.node?.stop();item.node?.disconnect();item.video.pause();item.video.removeAttribute('src');item.video.load();URL.revokeObjectURL(item.url);
      items.delete(item.key);
    }
    async function load(key,length,fps){
      if(items.has(key)||loading.has(key))return;
      loading.add(key);
      try{
        const response=await fetch(route+key);
        if(!response.ok)throw Error(String(response.status));
        const blob=await response.blob(),url=URL.createObjectURL(blob),video=document.createElement('video');
        video.muted=true;video.playsInline=true;video.preload='auto';video.src=url;
        const item={key,url,video,length,fps,sound:null,node:null};
        video.addEventListener('seeked',()=>{if(!host.playing||host.transportRate<0)host.redraw();});
        await new Promise((done,fail)=>{video.addEventListener('loadeddata',done,{once:true});video.addEventListener('error',()=>fail(Error('decode')),{once:true});});
        items.set(key,item);
        // Decoded once here, so that a border between two segments never waits for a decoder.
        const context=host.ensureAudio(),sound=await context.decodeAudioData(await blob.arrayBuffer());
        item.sound={buffer:sound,skip:priming(length/fps*48000,sound.duration*48000)/48000};
        while(items.size>6)drop(items.values().next().value);
        onLoaded(key);
      }catch(error){items.has(key)&&drop(items.get(key));onMissing(key,error);}
      finally{loading.delete(key);}
    }
    function silence(){
      for(const item of items.values())if(item.node){item.node.stop();item.node.disconnect();item.node=null;}
      chain=null;
    }
    function rest(){silence();for(const item of items.values())if(!item.video.paused)item.video.pause();}
    // Sound of the segment is put on the audio clock once; the next one starts exactly where it ends.
    function schedule(item,first,time){
      const context=host.audioContext;
      if(!context||context.state!=='running'||!item.sound||item.node)return;
      chain??={offset:context.currentTime+.02-time};
      const starts=chain.offset+first/item.fps,late=Math.max(0,context.currentTime+.005-starts),length=item.length/item.fps;
      if(late>=length-.01)return;
      const node=context.createBufferSource();node.buffer=item.sound.buffer;node.connect(host.programmeInput());
      node.start(starts+late,item.sound.skip+late,length-late);
      node.onended=()=>{if(item.node===node){node.disconnect();item.node=null;}};
      item.node=node;
    }
    // Draws the frame, or keeps the preceding one while the video seeks.  False means "compose live".
    function draw({draw:target,canvas,time,playing,rate},item,first,next,nextFirst){
      const video=item.video,local=time-first/item.fps;
      items.delete(item.key);items.set(item.key,item);
      if(!playing||rate<0){
        rest();
        const at=(Math.min(item.length-1,Math.max(0,Math.floor(local*item.fps+1e-4)))+.5)/item.fps;
        if(Math.abs(video.currentTime-at)>.25/item.fps&&!video.seeking){video.currentTime=at;held=performance.now();}
        if(video.seeking||video.readyState<2)return performance.now()-held<250;
      }else{
        for(const other of items.values())if(other!==item&&other!==next&&!other.video.paused)other.video.pause();
        const drift=video.currentTime-local;
        if(Math.abs(drift)>.25){if(!video.seeking)video.currentTime=Math.max(0,local);}
        else{const speed=Math.min(16,Math.max(.0625,rate*(1-Math.max(-.12,Math.min(.12,drift*2)))));if(Math.abs(video.playbackRate-speed)>.004)video.playbackRate=speed;}
        if(video.paused&&local<item.length/item.fps-.5/item.fps)video.play().catch(()=>{});
        if(next&&item.length/item.fps-local<2*rate/item.fps&&next.video.paused){next.video.playbackRate=rate;next.video.play().catch(()=>{});}
        else if(next?.video.paused&&next.video.currentTime>0&&!next.video.seeking&&item.length/item.fps-local>.3)next.video.currentTime=0;
        if(rate===1){
          const context=host.audioContext;
          if(chain&&context&&Math.abs(context.currentTime-chain.offset-time)>.06)silence();
          schedule(item,first,time);
          if(next)schedule(next,nextFirst,time);
        }else silence();
        if(video.readyState<2)return true;
      }
      target.save();target.setTransform(1,0,0,1,0,0);target.globalAlpha=1;target.globalCompositeOperation='source-over';target.filter='none';
      target.drawImage(video,0,0,canvas.width,canvas.height);target.restore();
      return true;
    }
    return Object.freeze({load,draw,rest,get:key=>items.get(key),clear(){silence();for(const item of [...items.values()])drop(item);}});
  }

  const F=window.CutStudioFeatures,ui=F.ui,pick=(ko,en)=>ui.pick([ko,en]);
  const ROUTE='/api/x/preview-cache/',SIZES=[360,540,720,1080,0];
  const TEXT={ready:['캐시 재생','Cached'],rendering:['렌더 중','Rendering'],live:['실시간 합성','Live'],heavy:['렌더 필요','Needs render'],failed:['렌더 실패','Failed']};
  const label=state=>ui.pick(TEXT[state]);
  F.register('preview-cache',host=>{
    const settings={size:720,auto:false,use:true};
    try{const saved=JSON.parse(localStorage.getItem('cutStudioPreviewCache')||'{}');
      if(SIZES.includes(saved.size))settings.size=saved.size;
      for(const k of ['auto','use'])if(typeof saved[k]==='boolean')settings[k]=saved[k];
    }catch{}
    const store=()=>localStorage.setItem('cutStudioPreviewCache',JSON.stringify(settings));
    const ready=new Set(),asked=new Set(),failed=new Map(),jobs=new Map(),suspended=new Set(),ignored=new Set(),slow=new Set();
    const meter=createDropMeter(),transitions=window.CutStudioTransitions,crossfade=window.CutStudioAudioCrossfade;
    let signer=null,stamp=null,states=[],line=null,zoom=1,timer=0,idle=0,polling=false,message='';

    function current(fresh=false){
      const project=host.project;
      if(!fresh&&signer&&stamp.project===project&&stamp.revision===host.revision)return signer;
      // Some edits change a clip in place first, so a fresh look compares the content itself.
      const text=JSON.stringify(project);
      if(!signer||stamp.text!==text)
        signer=createSigner(project,{active:transitions?.active,intervals:crossfade?.intervals,ignored,
          effectTypes:new Set((window.CutStudioEffectRegistry?.all()??[]).map(row=>row.type))});
      stamp={project,revision:host.revision,text};
      return signer;
    }
    const busyKeys=()=>new Set([...jobs.values()].flatMap(job=>job.segments.filter(s=>!ready.has(s.key)).map(s=>s.key)));
    function stateOf(signed,index,working){
      const key=signed.key(index,settings.size);
      return ready.has(key)?'ready':working.has(key)?'rendering':failed.has(key)?'failed':slow.has(key)||signed.heavy(index)?'heavy':'live';
    }
    const player=createPlayer({host,route:ROUTE+'file/',
      onLoaded:()=>{if(!host.playing)host.redraw();},
      onMissing(key,error){
        // A deleted file is asked for again; one that this browser cannot play is not retried by itself.
        ready.delete(key);
        if(error.message==='404')asked.delete(key);else failed.set(key,pick('캐시 파일을 재생하지 못했어요.','The cached file could not be played.'));
        schedule();
      }});

    F.addFilter('previewOverride',(value,view)=>{
      if(value||!settings.use||suspended.size||!host.project.clips.length)return value;
      // A bypass or comparison is drawn live. Drawing the cached file first would also start its sound.
      if(window.CutStudioPreviewBypass?.active()){player.rest();return value;}
      const signed=current(view.force||!view.playing||host.dragging),frame=Math.floor(view.time*signed.fps+1e-4),index=Math.floor(frame/signed.step);
      if(index>=signed.count){player.rest();return value;}
      const key=signed.key(index,settings.size),item=ready.has(key)?player.get(key):null,{in:first,out}=signed.segment(index);
      const after=index+1<signed.count?signed.key(index+1,settings.size):null;
      if(ready.has(key))player.load(key,out-first,signed.fps);
      if(after&&ready.has(after)){const s=signed.segment(index+1);player.load(after,s.out-s.in,signed.fps);}
      if(item&&player.draw(view,item,first,after&&ready.has(after)?player.get(after):null,out))return true;
      player.rest();return value;
    });
    F.on('transport',({playing})=>{if(!playing){player.rest();meter.stop();}});
    // A segment that dropped more than 15 % of its frames live counts as one that needs rendering.
    let seen={key:null};
    function measure(n){
      const signed=current(),index=Math.floor(n/signed.step),key=index<signed.count?signed.key(index,settings.size):null;
      if(key!==seen.key||n<seen.last){seen={key,last:n,expected:0,drawn:0};return;}
      if(n>seen.last){seen.expected+=n-seen.last;seen.drawn++;seen.last=n;}
      if(key&&seen.expected>=signed.fps&&seen.drawn<seen.expected*.85&&!slow.has(key)){slow.add(key);schedule();}
    }
    F.on('frame',({time,playing,cached})=>{
      if(!playing||host.transportRate!==1){seen={key:null};return;}
      const n=host.frame(time);meter.frame(n,cached===true);
      if(cached)seen={key:null};else measure(n);
    });

    // -- States and the ruler strip.
    function paint(){
      if(!line?.isConnected)return;
      line.querySelector('.preview-cache-strip')?.remove();
      const strip=ui.node('span','preview-cache-strip');strip.setAttribute('aria-hidden','true');
      const width=SECONDS*zoom,limit=(signer?.end??0)/(signer?.fps??1)*zoom;
      for(const row of merge(states)){
        const mark=ui.node('span','is-'+row.state);mark.style.left=row.from*width+'px';mark.style.width=Math.max(1,Math.min(limit,row.to*width)-row.from*width)+'px';
        strip.append(mark);
      }
      line.append(strip);
    }
    function summary(){
      const count=name=>states.filter(s=>s===name).length;
      if(!states.length)return pick('미리보기 캐시: 빈 타임라인','Preview cache: empty timeline');
      const parts=[`${label('ready')} ${count('ready')}/${states.length}`];
      for(const name of ['rendering','heavy','failed'])if(count(name))parts.push(`${label(name)} ${count(name)}`);
      return pick('미리보기 캐시','Preview cache')+': '+parts.join(' · ');
    }
    function percent(){
      const rows=[...jobs.values()];if(!rows.length)return null;
      return Math.floor(rows.reduce((n,j)=>n+j.percent*j.segments.length,0)/rows.reduce((n,j)=>n+j.segments.length,0));
    }
    function refresh(){
      const signed=current(),working=busyKeys();
      states=Array.from({length:signed.count},(_,i)=>stateOf(signed,i,working));
      paint();
      const p=percent();button.textContent=p===null?pick('캐시','Cache')+` ${states.filter(s=>s==='ready').length}/${states.length}`:pick('캐시 렌더','Caching')+` ${p}%`;
      button.title=summary();button.setAttribute('aria-label',summary()+(p===null?'':` · ${p}%`));
      if(panel.isOpen)live();
    }
    async function recompute(){
      timer=0;
      if(host.dragging){schedule();return;}
      const signed=current(true),wanted=Array.from({length:signed.count},(_,i)=>signed.key(i,settings.size)),open=new Set(wanted);
      refresh();
      for(const [id,job] of jobs)if(!job.segments.some(s=>!ready.has(s.key)&&open.has(s.key)))cancel(id);
      const unknown=wanted.filter(k=>!asked.has(k));
      if(unknown.length){
        unknown.forEach(k=>asked.add(k));
        try{for(const k of (await host.json(ROUTE+'lookup',{keys:unknown})).ready)ready.add(k);refresh();if(!host.playing)host.redraw();}
        catch(error){unknown.forEach(k=>asked.delete(k));message=error.message;}
      }
      clearTimeout(idle);if(settings.auto)idle=setTimeout(background,1500);
    }
    function schedule(){if(!timer)timer=setTimeout(recompute,80);}
    F.on('ruler',detail=>{line=detail.line;zoom=detail.zoom;paint();});
    F.on('render',()=>{if(stamp)stamp.project=null;schedule();});
    F.on('timeline',()=>{if(stamp)stamp.project=null;schedule();});
    F.on('loaded',()=>{failed.clear();slow.clear();meter.reset();});

    // -- Render jobs.
    async function request(indexes,manual){
      const signed=current(true),working=busyKeys();
      const segments=indexes.map(i=>({key:signed.key(i,settings.size),...signed.segment(i)})).filter(s=>!ready.has(s.key)&&!working.has(s.key)&&(manual||!failed.has(s.key)));
      if(!segments.length){if(manual)host.notify(pick('이 구간은 이미 캐시되어 있어요.','This range is already cached.'));return null;}
      const report=await host.json(ROUTE+'render',{project:host.project,size:settings.size,segments});
      segments.forEach(s=>failed.delete(s.key));
      const job={segments,since:0,percent:0,state:report.state};job.finished=new Promise(done=>{job.done=done;});
      jobs.set(report.id,job);message='';refresh();poll();
      return job.finished;
    }
    async function poll(){
      if(polling)return;
      polling=true;
      try{
        while(jobs.size){
          let added=false;
          for(const [id,job] of [...jobs]){
            const row=await host.api(ROUTE+'job/'+id+'?since='+job.since);
            row.done.forEach(k=>{ready.add(k);asked.add(k);});row.failed.forEach(f=>failed.set(f.key,f.error));
            added||=row.done.length>0;Object.assign(job,{since:row.next,percent:row.percent,state:row.state});
            if(row.state==='waiting')message=pick('내보내기가 끝나면 이어서 렌더해요.','Continues when the export has finished.');
            if(['complete','failed','cancelled'].includes(row.state)){
              jobs.delete(id);message=row.error??'';job.done({state:row.state,failed:row.failed});
              if(row.error&&row.state==='failed')host.notify(row.error,true);
            }
          }
          refresh();if(added&&!host.playing)host.redraw();
          if(jobs.size)await new Promise(done=>setTimeout(done,500));
        }
      }catch(error){
        for(const job of jobs.values())job.done({state:'failed',failed:[]});
        jobs.clear();message=error.message;host.notify(error.message,true);refresh();
      }finally{polling=false;}
    }
    async function cancel(id){
      const job=jobs.get(id);if(!job||job.stopping)return;
      job.stopping=true;
      try{await host.json(ROUTE+'cancel',{id});}catch(error){host.notify(error.message,true);}
    }
    // Automatic rendering only takes segments that live composition is unlikely to play smoothly.
    function background(){
      if(!settings.auto)return;
      if(host.playing||host.busy||jobs.size){idle=setTimeout(background,1500);return;}
      const signed=current(),wanted=[];
      for(let i=0;i<signed.count;i++){const key=signed.key(i,settings.size);if(!ready.has(key)&&!failed.has(key)&&(slow.has(key)||signed.heavy(i)))wanted.push(i);}
      if(wanted.length)request(wanted,false).catch(error=>{message=error.message;refresh();});
    }
    const zone=()=>{
      const range=host.project.exportRange,signed=current();
      return range&&range.out>range.in?touched(signed,host.frame(range.in),host.frame(range.out)):null;
    };
    const whole=()=>Array.from({length:current().count},(_,i)=>i);
    const run=indexes=>request(indexes,true).catch(error=>{host.notify(error.message,true);});
    function renderZone(){
      const indexes=zone();
      if(!indexes?.length){host.notify(pick('먼저 In과 Out을 표시하세요.','Set In and Out first.'),true);return;}
      return run(indexes);
    }
    async function clear(indexes){
      const signed=current(true),keys=indexes.map(i=>signed.key(i,settings.size));
      if(!keys.length)return;
      for(const id of [...jobs.keys()])await cancel(id);
      try{const result=await host.json(ROUTE+'delete',{keys});forget();host.notify(pick(`미리보기 캐시 ${result.deleted}개를 지웠어요.`,`Deleted ${result.deleted} cached segments.`));}
      catch(error){host.notify(error.message,true);}
    }
    function forget(){player.clear();ready.clear();asked.clear();failed.clear();schedule();if(!host.playing)host.redraw();}
    function setAuto(on){settings.auto=on;store();if(on)background();else clearTimeout(idle);refresh();}
    function setUse(on){settings.use=on;store();player.rest();host.redraw();refresh();}
    function stopJobs(){for(const id of jobs.keys())cancel(id);clearTimeout(idle);}

    // -- Panel.
    const drops=mode=>{const t=meter.totals[mode];return t.expected<current().fps?pick('아직 잰 값이 없어요','not measured yet'):
      pick(`${t.expected}프레임 중 ${t.drawn} 표시, 드롭 ${Math.round((1-t.drawn/t.expected)*1000)/10}%`,`${t.drawn} of ${t.expected} frames shown, ${Math.round((1-t.drawn/t.expected)*1000)/10}% dropped`);};
    let live=()=>{};
    const panel=ui.dialog({id:'preview-cache-dialog',ko:'미리보기 캐시',en:'Preview cache',onClose(){live=()=>{};},build(body){
      const line1=ui.node('p'),line2=ui.node('p'),list=ui.node('ul'),errors=ui.node('p');line1.setAttribute('role','status');
      const legend=ui.node('ul','preview-cache-legend');
      for(const state of ['ready','live','rendering','heavy','failed']){const li=ui.node('li'),mark=ui.node('span','preview-cache-sample is-'+state);mark.setAttribute('aria-hidden','true');li.append(mark,ui.node('span',null,label(state)));legend.append(li);}
      const size=ui.select(SIZES.map(v=>[v,v?pick(`짧은 변 ${v}px`,`${v}px short side`):pick('프로젝트 크기','Project size')]),settings.size);
      size.addEventListener('change',()=>{settings.size=Number(size.value);store();failed.clear();signer=null;player.rest();schedule();});
      const auto=ui.input('checkbox',settings.auto),use=ui.input('checkbox',settings.use);
      auto.addEventListener('change',()=>setAuto(auto.checked));use.addEventListener('change',()=>setUse(use.checked));
      const stopper=ui.button(pick('렌더 중지','Stop rendering'),stopJobs);
      body.append(line1,legend,
        ui.field(pick('미리보기 크기','Preview size'),size),
        ui.field(pick('한가할 때 렌더가 필요한 구간을 자동으로 렌더','Render segments that need it while idle'),auto,{inline:true}),
        ui.field(pick('재생에 캐시 사용','Use the cache for playback'),use,{inline:true}),
        ui.actions(ui.button(pick('In/Out 구간 렌더','Render In/Out range'),renderZone,{primary:true}),ui.button(pick('전체 타임라인 렌더','Render whole timeline'),()=>run(whole())),stopper,
          ui.button(pick('In/Out 구간 캐시 지우기','Clear In/Out cache'),()=>{const z=zone();if(z)clear(z);else host.notify(pick('먼저 In과 Out을 표시하세요.','Set In and Out first.'),true);},{danger:true}),
          ui.button(pick('전체 캐시 지우기','Clear timeline cache'),()=>clear(whole()),{danger:true})),
        ui.node('h3',null,pick('재생 비교','Playback comparison')),list,
        ui.actions(ui.button(pick('측정 초기화','Reset measurement'),()=>{meter.reset();live();})),errors);
      live=()=>{
        line1.textContent=summary()+(percent()===null?'':` · ${percent()}%`)+(message?' · '+message:'');stopper.disabled=!jobs.size;
        list.replaceChildren(ui.node('li',null,pick('실시간 합성: ','Live composition: ')+drops('live')),ui.node('li',null,pick('캐시 재생: ','Cache playback: ')+drops('cached')));
        const texts=[...new Set(failed.values())].slice(0,3);errors.textContent=texts.join(' ');errors.hidden=!texts.length;
      };
      live();
    }});
    ui.style('preview-cache',`
.preview-cache-strip{position:absolute;inset:0 0 auto 0;height:5px;pointer-events:none;z-index:1}
.preview-cache-strip>span{position:absolute;top:0;height:5px}
.is-ready:is(.preview-cache-strip>span,.preview-cache-sample){background:#46c37b}
.is-live:is(.preview-cache-strip>span,.preview-cache-sample){background:repeating-linear-gradient(90deg,#e0b93c 0 5px,transparent 5px 9px)}
.is-rendering:is(.preview-cache-strip>span,.preview-cache-sample){background:repeating-linear-gradient(90deg,#f2d675 0 2px,#8d7120 2px 4px)}
.is-heavy:is(.preview-cache-strip>span,.preview-cache-sample){background:repeating-linear-gradient(135deg,#ef6a5e 0 4px,#5c1f1a 4px 7px)}
.is-failed:is(.preview-cache-strip>span,.preview-cache-sample){background:repeating-linear-gradient(90deg,#ef6a5e 0 8px,#fff 8px 10px)}
.preview-cache-legend{display:flex;flex-wrap:wrap;gap:6px 14px;list-style:none;margin:0;padding:0}
.preview-cache-legend li{display:flex;align-items:center;gap:6px}
.preview-cache-sample{display:inline-block;width:28px;height:7px;border-radius:2px}`);
    const button=ui.button('',panel.open);button.className='feature-button';button.id='preview-cache-open';
    const bar=document.querySelector('.timeline-toolbar');bar?.insertBefore(button,bar.querySelector('.zoom'));
    ui.onLanguage(refresh);

    const command=(id,ko,en,action,extra={})=>F.command({id:'preview-cache.'+id,ko,en,group:'output',keywords:'preview cache render 미리보기 캐시 렌더',run:action,...extra});
    command('zone','In/Out 구간 미리보기 렌더','Render preview of In/Out range',renderZone);
    command('all','전체 타임라인 미리보기 렌더','Render preview of whole timeline',()=>run(whole()));
    command('auto','자동 미리보기 렌더 켜기/끄기','Toggle automatic preview rendering',()=>{setAuto(!settings.auto);host.notify(settings.auto?pick('자동 미리보기 렌더를 켰어요.','Automatic preview rendering is on.'):pick('자동 미리보기 렌더를 껐어요.','Automatic preview rendering is off.'));});
    command('stop','미리보기 렌더 중지','Stop preview rendering',stopJobs,{enabled:()=>jobs.size>0});
    command('clear-zone','In/Out 구간 미리보기 캐시 지우기','Clear preview cache of In/Out range',()=>{const z=zone();if(z)return clear(z);host.notify(pick('먼저 In과 Out을 표시하세요.','Set In and Out first.'),true);});
    command('panel','미리보기 캐시 창 열기','Open preview cache window',panel.open);

    window.CutStudioPreviewCache=Object.freeze({
      // Renders the segments of [inFrame,outFrame); resolves with {state,failed} or null when nothing was missing.
      render:(inFrame,outFrame)=>request(touched(current(true),inFrame,outFrame),false),
      stateAt(frame){const signed=current(true),index=Math.floor(frame/signed.step);return index>=0&&index<signed.count?stateOf(signed,index,busyKeys()):null;},
      // The exact file for a frame, or null: {url,in,out}.
      fileAt(frame){const signed=current(true),index=Math.floor(frame/signed.step);if(index<0||index>=signed.count)return null;
        const key=signed.key(index,settings.size);return ready.has(key)?{url:ROUTE+'file/'+key,...signed.segment(index)}:null;},
      // Deletes the cached files of the open timeline, for changes that the project does not contain.
      invalidate:()=>clear(whole()),
      // Forget what the server had, after files were deleted elsewhere.
      forget,
      // A project, track or clip field that never changes picture or sound.
      ignore(field){ignored.add(String(field));signer=null;schedule();},
      // While suspended by any id the viewer composes live.
      suspend(id,on=true){if(on)suspended.add(id);else suspended.delete(id);if(suspended.size)player.rest();host.redraw();}
    });
    schedule();
  });
})();
