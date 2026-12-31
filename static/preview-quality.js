// Preview quality of the program monitor, what the monitor is really showing, and playback
// measurements: shown, late and dropped frames, waiting time, picture-to-sound offset and
// seek time. The quality is a view setting kept in the browser. It is never written to the
// project or sent with an export, so a render cannot depend on it.
(() => {
  'use strict';
  const LEVELS=Object.freeze({full:1,half:.5,quarter:.25}),ORDER=Object.freeze(['full','half','quarter']);
  const EFFECT_EDGE=1280,TARGET=Object.freeze({dropPercent:1,offsetFrames:1,seekMs:250});
  function canvasSize(project,level){
    const scale=LEVELS[level]??1;
    return {width:Math.max(2,Math.round(project.width*scale)),height:Math.max(2,Math.round(project.height*scale))};
  }
  // Must match the limit that syncAndDraw passes to the effect stack.
  function effectEdge(project,level){
    const size=canvasSize(project,level);
    return level==='full'?EFFECT_EDGE:Math.min(EFFECT_EDGE,Math.max(size.width,size.height));
  }
  function percentile(values,percent){
    if(!values.length)return null;
    const sorted=[...values].sort((a,b)=>a-b);
    return sorted[Math.min(sorted.length-1,Math.max(0,Math.ceil(percent/100*sorted.length)-1))];
  }
  // One run of ordinary forward playback. `tick` is called once per compositor turn.
  // Every timeline frame that became due is counted exactly once: shown, dropped (skipped
  // over) or waited (its turn came, but the picture was not decoded yet).
  function createMeter(fps,startedAt){
    const run={fps,due:0,shown:0,late:0,dropped:0,waited:0,waitMs:0,startMs:0,seconds:0,cached:0,offsets:[]};
    let last=null,at=null;
    const window={due:0,missing:0,settled:false};
    function tick({now,frame,drawn=true,ready=true,late=false,offset=null,cached=false}){
      const good=drawn&&ready;
      if(last===null){
        run.startMs=Math.max(0,now-startedAt);
        if(!good)return;
        run.due=run.shown=1;last=frame;at=now;return;
      }
      const step=frame-last,elapsed=Math.max(0,now-at);
      if(step===0)return;
      // A loop restart or a seek during playback is not a run of dropped frames.
      if(step<0||step>elapsed/1000*fps+3){last=frame;at=now;return;}
      run.due+=step;run.seconds+=elapsed/1000;window.due+=step;
      if(good){
        run.shown++;run.dropped+=step-1;window.missing+=step-1;
        if(late)run.late++;
        if(cached)run.cached++;
        if(Number.isFinite(offset)&&run.offsets.length<7200)run.offsets.push(offset);
      }else{run.waited+=step;run.waitMs+=elapsed;window.missing+=step;}
      last=frame;at=now;
    }
    // The first second after a start may still be filling decoders, so it is not judged.
    function takeWindow(){
      if(window.due<fps)return null;
      const done={due:window.due,missing:window.missing},settled=window.settled;
      window.due=window.missing=0;window.settled=true;
      return settled?done:null;
    }
    return {run,tick,takeWindow};
  }
  function summarize(run,seeks=[]){
    const missing=run.dropped+run.waited,size=run.offsets.map(Math.abs);
    const seconds=percentile(size,95),middle=percentile(run.offsets,50);
    return {
      due:run.due,shown:run.shown,late:run.late,dropped:run.dropped,waited:run.waited,cached:run.cached,
      waitMs:Math.round(run.waitMs),startMs:Math.round(run.startMs),seconds:run.seconds,
      missingPercent:run.due?missing/run.due*100:null,
      offsetMedianMs:middle===null?null:middle*1000,offsetP95Ms:seconds===null?null:seconds*1000,
      offsetP95Frames:seconds===null?null:seconds*run.fps,
      seeks:seeks.length,seekMedianMs:percentile(seeks,50),seekP95Ms:percentile(seeks,95)
    };
  }
  // Automatic quality: one level down when more than 6 % of the last second was missing,
  // one level up after a clean period. The period doubles each time going up failed again.
  function createAuto(){
    const state={level:'full',clean:0,patience:10,tried:null};
    return {
      state,
      window({due,missing}){
        const at=ORDER.indexOf(state.level),percent=missing/due*100;
        if(percent>6){
          if(state.tried===state.level)state.patience=Math.min(160,state.patience*2);
          state.tried=null;state.clean=0;
          if(at===ORDER.length-1)return null;
          state.level=ORDER[at+1];
          return {level:state.level,reason:'dropped',percent};
        }
        if(++state.clean<state.patience||at===0)return null;
        state.clean=0;state.level=ORDER[at-1];state.tried=state.level;
        return {level:state.level,reason:'recovered',percent};
      }
    };
  }
  // Which copy of the source a player is reading, from the player's own address.
  function sourceKind(asset,src,base='http://localhost/'){
    const path=value=>{if(!value)return null;try{const u=new URL(value,base);return u.pathname+u.search;}catch{return null;}};
    const at=path(src);
    if(!at)return 'none';
    if(at===path(asset.url))return 'original';
    if(at===path(asset.proxyUrl))return 'proxy';
    if(at===path(asset.previewUrl))return 'preview';
    return 'derived';
  }
  const KIND={original:['원본','original'],proxy:['프록시','proxy'],preview:['브라우저용 사본','browser copy'],derived:['변환본','converted copy'],none:['없음','none']};
  const LEVEL_NAME={full:['전체','Full'],half:['1/2','1/2'],quarter:['1/4','1/4']};
  const fixed=(n,d=1)=>n===null||n===undefined?'—':n.toFixed(d);
  function reportLines(s,c,english=false){
    const t=(ko,en)=>english?en:ko,mark=ok=>ok===null?t('측정 없음','not measured'):ok?t('충족','met'):t('미달','not met');
    const within=(value,max)=>value===null||value===undefined?null:value<=max;
    const kinds=Object.entries(c.sources??{}).filter(([,n])=>n).map(([k,n])=>KIND[k][english?1:0]+' '+n).join(' · ')||t('영상 없음','no video');
    return [
      t('컷 스튜디오 재생 측정','Cut Studio playback measurement'),
      t('측정 시각: ','Time: ')+c.at,
      t('프로젝트: ','Project: ')+`${c.width}×${c.height} · ${c.fps} fps · `+t(`클립 ${c.clips}개`,`${c.clips} clips`),
      t('미리보기 품질: ','Preview quality: ')+(c.auto?t('자동, 현재 ','automatic, now '):'')+LEVEL_NAME[c.level][english?1:0]+` · ${c.canvasWidth}×${c.canvasHeight}`+
        t(` · 효과 계산 긴 변 최대 ${c.effectEdge}px`,` · effects computed at up to ${c.effectEdge} px`),
      t('재생 소스: ','Sources playing: ')+kinds,
      t('구간: ','Section: ')+(c.warm?t('준비 재생 1회 뒤 ','after one warm-up pass, '):t('일반 재생 ','ordinary playback, '))+fixed(s.seconds)+t('초',' s'),
      t(`나와야 할 프레임 ${s.due} = 표시 ${s.shown} + 건너뜀 ${s.dropped} + 대기 ${s.waited}`,`Frames due ${s.due} = shown ${s.shown} + dropped ${s.dropped} + waiting ${s.waited}`)+
        t(` · 늦게 표시 ${s.late}`,` · shown late ${s.late}`)+(s.cached?t(` · 저장된 렌더 ${s.cached}`,` · from rendered cache ${s.cached}`):''),
      t('누락률: ','Missing: ')+fixed(s.missingPercent,2)+`% · `+t('목표 ','target ')+`≤${TARGET.dropPercent}% · `+mark(within(s.missingPercent,TARGET.dropPercent)),
      t(`대기 시간: 재생 중 ${s.waitMs} ms · 시작 ${s.startMs} ms`,`Waiting: ${s.waitMs} ms while playing · ${s.startMs} ms at the start`),
      t('브라우저 디코더가 버린 프레임: ','Frames dropped by the browser decoder: ')+(c.decoder?`${c.decoder.dropped} / ${c.decoder.total}`:t('확인할 수 없음','not available')),
      t('소리와 화면 차이: 중앙값 ','Sound relative to picture: median ')+fixed(s.offsetMedianMs)+' ms · 95% '+fixed(s.offsetP95Ms)+` ms (${fixed(s.offsetP95Frames,2)} `+t('프레임) · 목표 ','frames) · target ')+`≤${TARGET.offsetFrames} · `+mark(within(s.offsetP95Frames,TARGET.offsetFrames))+
        ' · '+(c.exactPictures?t('화면 시각은 requestVideoFrameCallback 기준','picture time from requestVideoFrameCallback'):t('화면 시각은 재생 위치 기준','picture time from the player position')),
      t('출력 장치 지연: ','Output latency: ')+(Number.isFinite(c.outputLatencyMs)?fixed(c.outputLatencyMs)+t(' ms (브라우저가 알린 값, 위 차이에 넣지 않음)',' ms (reported by the browser, not part of the offset above)'):t('확인할 수 없음','not available')),
      t(`탐색 ${s.seeks}회: 중앙값 `,`${s.seeks} seeks: median `)+fixed(s.seekMedianMs,0)+' ms · 95% '+fixed(s.seekP95Ms,0)+' ms · '+t('목표 ','target ')+`≤${TARGET.seekMs} ms · `+mark(within(s.seekP95Ms,TARGET.seekMs))+
        (c.seekTimeouts?t(` · 시간 초과 ${c.seekTimeouts}회`,` · ${c.seekTimeouts} timed out`):''),
      t('내보내기 크기: ','Export size: ')+`${c.width}×${c.height} · `+t('원본 소스로 렌더하며 미리보기 품질을 쓰지 않음','rendered from the original sources, independent of the preview quality'),
      t('프로젝트 지문 (SHA-256): ','Project fingerprint (SHA-256): ')+(c.fingerprint??'—'),
      t('브라우저: ','Browser: ')+c.agent
    ];
  }
  const api=Object.freeze({LEVELS,ORDER,TARGET,canvasSize,effectEdge,percentile,createMeter,summarize,createAuto,sourceKind,reportLines});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  const F=window.CutStudioFeatures,STORE='cutStudioPreviewQuality';
  window.CutStudioPreviewQuality=api;
  F.register('preview-quality',host=>{
    const {node,button,select,style}=F.ui,text=host.text;
    let setting='full';
    try{const saved=localStorage.getItem(STORE);if(saved==='auto'||Object.hasOwn(LEVELS,saved))setting=saved;}catch{}
    let auto=createAuto(),fullOnce=false,meter=null,result=null,seeks=[],seekTimeouts=0,warm=false,exact=false;
    let drawn=false,cached=false,seek=null,lastSeen=null,bench=null,players=new Map(),wantsPaint=0,playedAt='full';
    const pictures=new WeakMap();
    const level=()=>fullOnce?'full':setting!=='auto'?setting:host.playing?auto.state.level:'full';

    style('preview-quality',`
.monitor-bar .preview-state{font:10px/1.35 var(--mono);color:#cfd3e2;white-space:nowrap}
.preview-note{flex-basis:100%;font-size:10px;color:#ffe0a3;margin:0}
.preview-note:empty{display:none}
.playback-panel{flex:none;max-height:38%;overflow:auto;padding:8px 10px;background:#171a22;border-top:1px solid #2d3240;font-size:11px;display:grid;gap:7px}
.playback-panel h2{font-size:11px}
.playback-panel dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(118px,1fr));gap:6px;margin:0}
.playback-panel dl>div{background:#101219;border:1px solid #2d3240;border-radius:5px;padding:5px 7px;min-width:0}
.playback-panel dt{font-size:10px;color:var(--muted)}
.playback-panel dd{margin:2px 0 0;font:12px var(--mono);color:#e9ecf6;overflow-wrap:anywhere}
.playback-panel ul{margin:0;padding:0 0 0 15px;color:#cfd3e2;display:grid;gap:3px}
.playback-panel p{color:var(--muted);line-height:1.45}
.playback-actions{display:flex;gap:6px;flex-wrap:wrap}
`);
    const bar=document.getElementById('monitor-bar'),stage=document.getElementById('viewer-stage');
    const pick=select([],null),label=node('label','monitor-field'),name=node('span');
    pick.id='preview-quality';label.append(name,pick);
    const state=node('span','preview-state');state.id='preview-state';
    const note=node('p','preview-note');note.id='preview-note';note.setAttribute('role','status');
    const open=button('',()=>toggle());open.id='playback-stats-open';open.setAttribute('aria-controls','playback-stats');
    const panel=node('section','playback-panel');panel.id='playback-stats';panel.hidden=true;
    bar.append(label,state,open,note);bar.after(panel);
    let noteCopy=null;
    const say=(ko,en)=>{noteCopy=ko?[ko,en]:null;note.textContent=ko?text(ko,en):'';};

    function resize(){
      const canvas=host.canvas,size=canvasSize(host.project,level());
      if(canvas.width===size.width&&canvas.height===size.height)return;
      // Setting a canvas size clears it. Carry the current picture over until the next turn.
      const old=document.createElement('canvas');old.width=canvas.width;old.height=canvas.height;old.getContext('2d').drawImage(canvas,0,0);
      canvas.width=size.width;canvas.height=size.height;
      canvas.getContext('2d',{alpha:false}).drawImage(old,0,0,size.width,size.height);
      if(!host.playing)host.redraw();
      paint();
    }
    function setQuality(value){
      if(value!=='auto'&&!Object.hasOwn(LEVELS,value))return;
      setting=value;auto=createAuto();pick.value=value;say('');
      try{localStorage.setItem(STORE,value);}catch{}
      resize();paint();
    }
    F.addFilter('previewSize',(size,project)=>canvasSize(project,level()));
    // A still taken from the monitor canvas must have the full project size.
    F.addFilter('fullCanvas',canvas=>{
      if(level()==='full')return canvas;
      fullOnce=true;resize();if(host.playing)host.redraw();
      setTimeout(()=>{fullOnce=false;resize();},0);
      return canvas;
    });

    function visible(time){
      const project=host.project,refs=window.CutStudioTrackMatte?.sourceRefs(project)??new Set(),tracks=new Map(project.tracks.map(t=>[t.id,t]));
      const rows=[];
      for(const clip of project.clips){
        if(clip.kind==='text'||refs.has(clip.trackId)||tracks.get(clip.trackId)?.muted||!(time>=clip.start-1e-5&&time<clip.start+clip.duration-1e-5))continue;
        const asset=host.sourceOf(clip),el=asset&&host.sourceMedia(clip);
        if(el)rows.push({clip,asset,el});
      }
      return rows;
    }
    const plain=c=>!c.reverseVideo&&!c.speedCurve&&c.freezeAt==null;
    const rateOf=c=>window.CutStudioRetime?.rate(c)??1;
    function watch(el){
      if(typeof el.requestVideoFrameCallback!=='function'||pictures.has(el))return;
      const row={mediaTime:null};pictures.set(el,row);
      const next=(now,meta)=>{
        row.mediaTime=meta.mediaTime;
        if(host.playing)el.requestVideoFrameCallback(next);else pictures.delete(el);
      };
      el.requestVideoFrameCallback(next);
    }
    function sample(time){
      const fps=host.project.fps,rows=visible(time);
      let ready=true,late=false,picture=time,sound=null;
      for(const {clip,asset,el} of rows){
        if(!(el instanceof HTMLMediaElement)){if(!el.complete)ready=false;continue;}
        const native=plain(clip),video=el instanceof HTMLVideoElement;
        if(video){
          if(el.seeking||el.readyState<2||native&&el.readyState===2&&!el.paused&&!el.ended)ready=false;
          if(!native)continue;
          watch(el);
          const quality=el.getVideoPlaybackQuality?.();
          if(quality){
            const seen=players.get(el)??{from:quality,to:quality};seen.to=quality;players.set(el,seen);
          }
          const shown=pictures.get(el)?.mediaTime;
          if(Number.isFinite(shown))exact=true;
          const at=Number.isFinite(shown)?shown:el.currentTime;
          // A slower source holds each picture for longer, so allow one source frame as well.
          if((host.mediaTime(asset,clip,time)-at)*fps/rateOf(clip)>1+Math.max(1,fps/(Number(asset.fps)||fps)))late=true;
          picture=clip.start+(at-clip.sourceIn)/rateOf(clip);
        }
        if(sound===null&&native&&asset.hasAudio&&!clip.audioDetached&&clip.volume>0&&!el.muted&&!el.paused&&el.readyState>=2)
          sound=clip.start+(el.currentTime-clip.sourceIn)/rateOf(clip);
      }
      return {ready,late,offset:sound===null?null:sound-picture};
    }
    const settledAt=(time,rows)=>rows.every(({clip,asset,el})=>!(el instanceof HTMLVideoElement)?el instanceof HTMLImageElement?el.complete:true:
      !el.error&&!el.seeking&&el.readyState>=2&&Math.abs(el.currentTime-host.mediaTime(asset,clip,time))<=1/host.project.fps);

    F.on('transport',({playing,rate})=>{
      if(playing&&rate===1&&!meter){meter=createMeter(host.project.fps,performance.now());players=new Map();exact=false;result=null;}
      else if(meter&&(!playing||rate!==1))finish();
      if(!playing)lastSeen=null;
      seek?.done?.(false);seek=null;resize();paint();
    });
    F.on('frame',detail=>{
      drawn=true;cached=detail.cached===true;
      if(detail.playing||!seek||Math.abs(seek.time-detail.time)>1e-6)return;
      const rows=visible(detail.time);
      if(cached||!rows.some(r=>r.el instanceof HTMLVideoElement)){seek.done?.(true);seek=null;return;}
      if(!settledAt(detail.time,rows))return;
      seeks.push(performance.now()-seek.at);if(seeks.length>400)seeks.shift();
      seek.done?.(true);seek=null;paint();
    });
    F.on('time',({time,playing})=>{
      if(!playing){
        if(lastSeen!==null&&Math.abs(lastSeen-time)>1e-6){seek?.done?.(false);seek={time,at:performance.now()};}
        lastSeen=time;return;
      }
      if(meter){
        const now=performance.now(),frame=Math.floor(time*host.project.fps+1e-6);
        playedAt=level();
        meter.tick({now,frame,drawn,cached,...(drawn?sample(time):{ready:false})});
        const part=setting==='auto'?meter.takeWindow():null,change=part&&auto.window(part);
        if(change){
          const [ko,en]=LEVEL_NAME[change.level];
          if(change.reason==='dropped')say(`자동: 프레임이 ${Math.round(change.percent)}% 누락되어 품질을 ${ko}로 낮췄어요.`,`Automatic: ${Math.round(change.percent)}% of frames were missing, so quality is now ${en}.`);
          else say(`자동: 누락 없이 재생되어 품질을 ${ko}로 올렸어요.`,`Automatic: playback was clean, so quality is now ${en}.`);
          resize();
        }
        if(now-wantsPaint>500){wantsPaint=now;paint();}
      }
      drawn=false;
    });
    // The transport has already stopped here, so use the level of the last played frame.
    function finish(){
      if(meter.run.due>1)result=snapshot(playedAt);
      meter=null;players=new Map();
    }
    const snapshot=at=>({run:meter.run,decoder:decoder(),warm,level:at,auto:setting==='auto',size:canvasSize(host.project,at)});
    function decoder(){
      if(!players.size)return null;
      let dropped=0,total=0;
      for(const {from,to} of players.values()){dropped+=Math.max(0,to.droppedVideoFrames-from.droppedVideoFrames);total+=Math.max(0,to.totalVideoFrames-from.totalVideoFrames);}
      return {dropped,total};
    }
    const current=()=>meter?snapshot(level()):result;
    const kinds=rows=>{
      const out={original:0,proxy:0,preview:0,derived:0,none:0};
      for(const {asset,el} of rows)if(!(el instanceof HTMLAudioElement))out[sourceKind(asset,el.currentSrc||el.src,location.href)]++;
      return out;
    };
    function effectsOf(rows){
      const active=rows.filter(({clip})=>clip.lutId||clip.effects?.some(f=>window.CutStudioFx?.effective(f)??f.enabled!==false));
      const names=new Set();
      for(const {clip} of active)for(const f of clip.effects??[]){
        const def=window.CutStudioEffectRegistry?.get(f.type);
        if(def?.exact===false&&f.enabled!==false)names.add(text(def.ko,def.en));
      }
      return {count:active.length,reduced:active.some(({asset})=>Math.max(asset.width||0,asset.height||0)>effectEdge(host.project,level())),names:[...names]};
    }
    function describe(){
      const canvas=host.canvas,rows=visible(host.playhead),count=kinds(rows);
      const source=Object.entries(count).filter(([,n])=>n).map(([k])=>text(...KIND[k])).join('+')||text('소스 없음','no source');
      return {canvas,rows,source,effects:effectsOf(rows)};
    }
    function paint(){
      const {canvas,rows,source,effects}=describe();
      const path=cached?text('저장된 렌더','rendered cache'):text('실시간 합성','live composition');
      state.textContent=`${text(...LEVEL_NAME[level()])} · ${canvas.width}×${canvas.height} · ${path} · ${source}`+(effects.count&&effects.reduced?' · '+text('효과 근사','effects approximated'):'');
      state.title=text('지금 모니터에 실제로 표시되는 합성 크기, 경로, 소스','Composite size, path and source that the monitor is really showing');
      if(panel.hidden)return;
      const info=current(),s=info?summarize(info.run,seeks):null,list=panel.querySelector('dl'),facts=panel.querySelector('ul');
      const cell=(ko,en,value)=>{const box=node('div');box.append(node('dt',null,text(ko,en)),node('dd',null,value));return box;};
      list.replaceChildren(
        cell('표시 / 필요','Shown / due',s?`${s.shown} / ${s.due}`:'—'),
        cell('건너뜀','Dropped',s?String(s.dropped):'—'),cell('늦게 표시','Shown late',s?String(s.late):'—'),
        cell('대기','Waiting',s?`${s.waited} · ${s.waitMs} ms`:'—'),cell('누락률','Missing',s?fixed(s.missingPercent,2)+'%':'—'),
        cell('소리 차이 (95%)','Sound offset (95%)',s&&s.offsetP95Ms!==null?`${fixed(s.offsetP95Ms)} ms · ${fixed(s.offsetP95Frames,2)}f`:'—'),
        cell('디코더가 버림','Decoder drops',info?.decoder?`${info.decoder.dropped} / ${info.decoder.total}`:'—'),
        cell('탐색 (95%)','Seek (95%)',seeks.length?`${fixed(percentile(seeks,95),0)} ms · ${seeks.length}`:'—'));
      facts.replaceChildren(
        node('li',null,text(`프로젝트 ${host.project.width}×${host.project.height}, 모니터 합성 ${canvas.width}×${canvas.height}, 경로: ${path}`,`Project ${host.project.width}×${host.project.height}, monitor composite ${canvas.width}×${canvas.height}, path: ${path}`)),
        ...rows.filter(({el})=>!(el instanceof HTMLAudioElement)).slice(0,6).map(({asset,el})=>{
          const w=el.videoWidth||el.naturalWidth||0,h=el.videoHeight||el.naturalHeight||0;
          return node('li',null,`${asset.name}: ${text(...KIND[sourceKind(asset,el.currentSrc||el.src,location.href)])}${w?` ${w}×${h}`:''}`+(asset.width&&w&&w!==asset.width?text(` (원본 ${asset.width}×${asset.height})`,` (original ${asset.width}×${asset.height})`):''));
        }),
        ...(effects.count?[node('li',null,effects.reduced?text(`효과는 긴 변 ${effectEdge(host.project,level())}px로 줄여 계산한 근사 화면이에요.`,`Effects are approximated at a ${effectEdge(host.project,level())} px long edge.`):text('효과는 소스 크기 그대로 계산해요.','Effects are computed at source size.'))]:[]),
        ...(effects.names.length?[node('li',null,text('내보내기와 다르게 보일 수 있는 효과: ','May look different in the export: ')+effects.names.join(', '))]:[]),
        node('li',null,text(`내보내기는 항상 ${host.project.width}×${host.project.height} 원본으로 렌더해요.`,`Exports always render ${host.project.width}×${host.project.height} from the originals.`)));
    }
    async function report(){
      const info=current(),project=host.project,data=new TextEncoder().encode(JSON.stringify(project));
      const digest=globalThis.crypto?.subtle?await crypto.subtle.digest('SHA-256',data):null;
      const rows=visible(host.playhead),ctx=host.audioContext,shown=info?.size??canvasSize(project,level()),at=info?.level??level();
      return reportLines(summarize(info?.run??createMeter(project.fps,0).run,seeks),{
        at:new Date().toISOString(),width:project.width,height:project.height,fps:project.fps,clips:project.clips.length,
        level:at,auto:info?.auto??setting==='auto',canvasWidth:shown.width,canvasHeight:shown.height,effectEdge:effectEdge(project,at),
        sources:info?.sources??kinds(rows),warm:info?.warm===true,decoder:info?.decoder??null,exactPictures:exact,seekTimeouts,
        outputLatencyMs:Number.isFinite(ctx?.outputLatency)?ctx.outputLatency*1000:NaN,
        fingerprint:digest?[...new Uint8Array(digest)].map(b=>b.toString(16).padStart(2,'0')).join(''):null,agent:navigator.userAgent
      },host.locale()==='en-US').join('\n');
    }
    async function copy(){
      const value=await report();
      try{await navigator.clipboard.writeText(value);host.notify(text('측정 수치를 복사했어요.','Copied the measurements.'));}
      catch{
        const area=node('textarea');area.value=value;area.readOnly=true;area.rows=8;area.setAttribute('aria-label',text('측정 수치','Measurements'));
        panel.querySelector('textarea')?.remove();panel.append(area);area.focus();area.select();
        host.notify(text('자동 복사가 막혀 있어요. 선택된 수치를 직접 복사하세요.','Copying was blocked. Copy the selected text yourself.'),true);
      }
    }

    // One warm-up pass, one measured pass, then twenty seeks in a fixed order.
    async function benchmark(){
      if(bench){bench.cancelled=true;host.stop();return;}
      const end=host.duration(),fps=host.project.fps;
      if(end<1||host.busy){host.notify(text('1초 이상 편집한 타임라인에서 측정할 수 있어요.','Measuring needs a timeline of at least one second.'),true);return;}
      const job=bench={cancelled:false,revision:host.revision,generation:host.generation},home=host.playhead;
      const length=Math.min(10,end),from=host.frame(Math.min(home,end-length)),alive=()=>!job.cancelled&&job.revision===host.revision&&job.generation===host.generation;
      const wait=(test,ms)=>new Promise(resolve=>{const limit=performance.now()+ms,check=()=>!alive()||test()||performance.now()>limit?resolve(test()):setTimeout(check,20);check();});
      const jump=time=>new Promise(resolve=>{
        if(Math.abs(host.playhead-time)<1e-6){resolve(true);return;}
        host.setTime(time);
        if(!seek){resolve(true);return;}
        const mine=seek,timer=setTimeout(()=>{if(seek===mine)seek=null;resolve(false);},4000);
        mine.done=ok=>{clearTimeout(timer);resolve(ok);};
      });
      drawActions();say('측정 중이에요. 화면을 가리거나 편집하지 마세요.','Measuring. Keep this window visible and do not edit.');
      try{
        for(const pass of ['warm','measured']){
          host.stop();await jump(from);if(!alive())return;
          warm=pass==='measured';host.startTransport(1);
          await wait(()=>!host.playing||host.playhead>=from+length-1/fps,length*1000+8000);
          if(!alive())return;
          if(host.playing)host.stop();
        }
        if(result)result.sources=kinds(visible(from));
        seeks=[];seekTimeouts=0;
        for(let i=0;i<20&&alive();i++)if(!await jump(host.frame(from+length*(((i*7)%20)+.5)/20)))seekTimeouts++;
      }finally{
        warm=false;bench=null;
        if(alive()){host.stop();host.setTime(home);say('측정을 마쳤어요. 수치 복사로 결과를 가져가세요.','Measurement finished. Use Copy numbers to take the result.');}
        else say('측정을 멈췄어요.','Measurement stopped.');
        drawActions();paint();
      }
    }
    function drawActions(){
      const box=panel.querySelector('.playback-actions');if(!box)return;
      box.replaceChildren(
        button(bench?text('측정 중지','Stop measuring'):text('측정 실행 (준비 재생 + 10초 + 탐색 20회)','Measure (warm-up + 10 s + 20 seeks)'),()=>void benchmark(),{primary:!bench}),
        button(text('수치 복사','Copy numbers'),()=>void copy(),{disabled:!!bench}),
        button(text('수치 지우기','Clear numbers'),()=>{seeks=[];seekTimeouts=0;result=null;paint();},{disabled:!!bench}));
    }
    function drawPanel(){
      const title=node('h2',null,text('재생 상태와 측정','Playback state and measurements'));title.id='playback-stats-title';panel.setAttribute('aria-labelledby',title.id);
      panel.replaceChildren(title,node('dl'),node('ul'),node('div','playback-actions'),
        node('p',null,text('1배속 정방향 재생만 측정해요. 필요한 프레임은 표시, 건너뜀, 대기 중 하나로 한 번씩만 세고, 늦게 표시는 화면 속 영상이 재생 시계보다 뒤처진 프레임이에요.',
          'Only forward playback at normal speed is measured. Every due frame is counted once as shown, dropped or waiting. Shown late means the picture lagged behind the playback clock.')));
      drawActions();paint();
    }
    function toggle(){panel.hidden=!panel.hidden;open.setAttribute('aria-expanded',String(!panel.hidden));if(!panel.hidden)drawPanel();}
    function relabel(){
      name.textContent=text('품질','Quality');open.textContent=text('재생 상태','Playback');open.setAttribute('aria-expanded',String(!panel.hidden));
      pick.replaceChildren(...[['auto','자동','Automatic'],['full','전체','Full'],['half','1/2','1/2'],['quarter','1/4','1/4']].map(([value,ko,en])=>{
        const o=node('option',null,text(ko,en));o.value=value;return o;}));
      pick.value=setting;pick.title=text('미리보기 합성 크기만 바꿔요. 내보내기에는 영향을 주지 않아요.','Changes only the size of the preview composite. Exports are not affected.');
      note.textContent=noteCopy?text(...noteCopy):'';
      if(!panel.hidden)drawPanel();
      paint();
    }
    pick.addEventListener('change',()=>setQuality(pick.value));
    F.ui.onLanguage(relabel);F.on('render',paint);F.on('loading',()=>{seeks=[];seekTimeouts=0;result=null;seek=null;lastSeen=null;auto=createAuto();if(bench)bench.cancelled=true;say('');});
    for(const [value,ko,en] of [['auto','자동','automatic'],['full','전체','full'],['half','1/2','1/2'],['quarter','1/4','1/4']])
      F.command({id:'preview-quality.'+value,ko:'미리보기 품질: '+ko,en:'Preview quality: '+en,group:'view',keywords:'resolution 해상도 proxy 프록시 performance 성능',run:()=>setQuality(value)});
    F.command({id:'preview-quality.stats',ko:'재생 상태와 측정 보기',en:'Show playback measurements',group:'view',keywords:'dropped frames 누락 프레임 sync 싱크 fps',run:()=>{if(panel.hidden)toggle();open.focus();}});
    new ResizeObserver(()=>paint()).observe(stage);
    relabel();
  });
})();
