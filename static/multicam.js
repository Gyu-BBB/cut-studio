(() => {
  'use strict';
  const words={
    name:['멀티캠','Multicam'], title:['멀티캠 컷 편집','Multicam cuts'], close:['닫기','Close'],
    hint:['같은 사건을 찍은 영상의 시작점을 수동으로 맞추고, 재생 위치에서 바꿀 앵글을 고르세요.','Align source starts manually, then choose the angle at the scrubber position.'],
    enough:['미디어에 영상 두 개 이상을 먼저 가져오세요.','Import at least two videos first.'],
    track:['대상 영상 트랙','Destination video track'], start:['삽입 위치 (초)','Insert at (s)'], length:['편집 길이 (초)','Edit duration (s)'],
    clock:['동기 탐색 위치','Synced scrubber'], space:['공통 구간','Shared range'], cameras:['앵글 수','Angles'], off:['소스 시작 (초)','Source in (s)'],
    angle:['앵글','Angle'], cut:['이 위치에서 선택','Cut to angle here'], undo:['마지막 전환 제거','Remove last switch'],
    apply:['타임라인에 추가','Add to timeline'], muted:['음소거된 미리보기 · 공통 음성·타임코드 또는 수동으로 맞출 수 있어요.','Muted preview · sync using shared audio or timecode, or align manually.'],
    duplicate:['앵글마다 다른 영상을 선택하세요.','Choose a different video for each angle.'],
    range:['앵글이 겹치는 길이가 한 프레임보다 짧아요. 소스 시작점을 수정하세요.','The angles overlap for less than a frame. Adjust the source in points.'],
    toEnd:['편집 끝점에서는 전환할 수 없어요.','Switch before the edit ends.'],
    blocked:['타임라인 범위를 초과하거나 다른 클립과 겹쳐요. 빈 트랙 또는 다른 위치를 선택하세요.','The range exceeds the timeline or overlaps an existing clip. Choose an empty track or another insert point.'],
    done:['멀티캠 편집에 클립을 추가했어요.','Added the multicam cuts to the timeline.'],
    failed:['이 영상은 브라우저에서 미리 볼 수 없어요.','This video cannot be previewed in the browser.'],
    cutList:['전환 지점','Camera switches'], offNote:['위 숫자는 각 영상에서 공통 0초에 해당하는 소스 위치입니다. 오디오는 선택한 영상과 함께 전환돼요.','Source In is where shared time zero begins in each video. Audio follows the chosen angle.'],
    audioSource:['오디오 소스','Audio source'], follow:['선택 앵글을 따라감','Follow selected angle'],
    audioIn:['고정 오디오 시작 (초)','Fixed audio In (s)'],
    audioShort:['고정 오디오가 편집 전체를 덮지 않아요. 시작점이나 편집 길이를 조정하세요.','The fixed audio does not cover the whole edit. Adjust its In point or the edit duration.'],
    fixedNote:['선택한 오디오 한 클립을 새 트랙에 추가하며 앵글 소리는 음량 0으로 설정해요.','Adds one continuous audio clip on a new track and sets angle audio to zero.'],
    play:['공통 구간 재생','Play shared range'], pause:['일시 정지','Pause'],
    auto:['오디오로 동기화','Sync by audio'], scanning:['공통 음성을 찾는 중…','Matching the shared audio…'],
    synced:['오디오를 기준으로 시작점을 맞췄어요. 필요하면 값을 조정하세요.','Aligned the audio. You can fine-tune the source in points.'],
    uncertain:['일치 위치를 확실히 찾지 못했어요. 기존 시작점은 그대로예요.','No reliable match. The source in points were not changed.'],
    silence:['맞출 소리가 너무 짧거나 작아요. 기존 시작점은 그대로예요.','The audio is too short or too quiet. The source in points were not changed.'],
    noAudio:['오디오가 없는 앵글이 있어요. 기존 시작점은 그대로예요.','An angle has no audio. The source in points were not changed.'],
    tcButton:['타임코드로 동기화','Sync by timecode'],
    tcScanning:['원본 타임코드와 프레임을 확인 중…','Checking original timecode and frames…'],
    tcSynced:['원본 시작 타임코드를 기준으로 맞췄어요. 공통 시작:','Aligned original start timecodes. Common start:'],
    tcMissing:['원본 시작 타임코드가 없는 앵글이 있어요. 필요한 경우 원본을 다시 가져오세요. 기존 시작점은 그대로예요.','An angle has no stored start timecode. Re-import the original if needed. Source in points were not changed.'],
    tcUnsupported:['같은 정수 FPS의 논드롭 MOV·MXF(앵글당 3분 이하)만 지원해요. 실제 영상 프레임이 이어져야 합니다. 기존 시작점은 그대로예요.','Use continuous non-drop MOV/MXF at the same integer FPS, up to 3 minutes per angle. Source in points were not changed.'],
    tcNoOverlap:['타임코드에서 공통 구간을 찾을 수 없어요. 기존 시작점은 그대로예요.','The timecode ranges do not overlap. Source in points were not changed.'],
    busy:['다른 동기화가 진행 중이에요. 기존 시작점은 그대로예요.','Another sync is running. The source in points were not changed.']
  };
  const tr=k=>words[k][document.documentElement.lang==='en'?1:0];
  const el=(tag,cls,label)=>{
    const e=document.createElement(tag);
    if(cls)e.className=cls;
    if(label!=null)e.textContent=label;
    return e;
  };
  const validSource=a=>{
    const path=a.previewUrl||a.url;
    return typeof path==='string'&&/^\/(?:preview|media)\/[A-Za-z0-9_-]{1,64}$/.test(path)?path:'';
  };
  const css='.mc-dialog{width:min(1000px,calc(100vw - 24px));max-height:calc(100dvh - 28px);color:var(--text);background:#1e1f27;border:1px solid #4b465b;border-radius:14px;padding:0;box-shadow:0 24px 80px #000a}.mc-dialog::backdrop{background:#08090cc9}.mc-body{display:grid;gap:12px;padding:15px}.mc-inputs,.mc-transport,.mc-footer{display:flex;align-items:end;gap:8px;flex-wrap:wrap}.mc-body label{display:grid;gap:4px;min-width:0}.mc-body input,.mc-body select{font:inherit;background:#151720;color:var(--text);border:1px solid #393c4b;border-radius:6px;padding:4px;min-width:0;min-height:29px}.mc-body input[type=number]{width:95px}.mc-body p{font-size:12px;color:#b8bdcf;margin:0}.mc-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr));gap:8px}.mc-angle{display:grid;gap:7px;border:1px solid #464758;padding:8px;border-radius:9px;min-width:0}.mc-angle.is-current{border-color:#b7a5ff}.mc-angle video{width:100%;height:clamp(100px,22vh,220px);background:#07080b;object-fit:contain}.mc-transport input{flex:1;min-width:100px}.mc-list{display:flex;gap:6px;flex-wrap:wrap;max-height:110px;overflow:auto}.mc-list button{font-size:11px}.mc-footer{justify-content:flex-end}.mc-body [role=status]{color:#f8c5a9;min-height:18px}';

  function mount({getProject,getPlayhead,apply,onOpen,notify,syncAudio,syncTimecode}){
    const toolbar=document.querySelector('.timeline-toolbar');
    if(!toolbar||document.querySelector('#multicam-launch'))return;
    const style=el('style');style.textContent=css;document.head.append(style);
    const group=el('div','tool-group');
    const launch=el('button',null,tr('name'));launch.type='button';launch.id='multicam-launch';group.append(launch);
    const zoom=toolbar.querySelector('.zoom');toolbar.insertBefore(group,zoom||null);
    window.addEventListener('cutstudio:language',()=>{launch.textContent=tr('name');});
    launch.addEventListener('click',()=>open());

    function open(){
      const project=getProject(), fps=project.fps||30, step=1/fps;
      const videos=project.assets.filter(a=>a.type==='video'&&a.duration>=step&&validSource(a));
      const audioSources=project.assets.filter(a=>['audio','video'].includes(a.type)&&a.hasAudio&&a.duration>=step&&validSource(a));
      const tracks=project.tracks.filter(t=>t.type==='visual'&&!t.muted);
      if(!tracks.length||videos.length<2){
        notify?.(tr(!tracks.length?'blocked':'enough'),true);
        return;
      }
      onOpen?.();
      let syncGeneration=0, syncPending=false;
      const cancelSync=()=>{syncGeneration++;syncPending=false;};
      let state=[], at=0, end=0, max=0, switches=[{frame:0,angle:0}], custom=false, playing=false, epoch=0, epochFrame=0, raf=0;
      const dialog=el('dialog','mc-dialog');dialog.id='multicam-dialog';dialog.setAttribute('aria-labelledby','multicam-title');
      const header=el('header','modal-head'), title=el('h2',null,tr('title')), close=el('button',null,tr('close'));
      title.id='multicam-title';close.type='button';close.addEventListener('click',()=>dialog.close());header.append(title,close);
      const body=el('div','mc-body'), inputs=el('div','mc-inputs'), grid=el('div','mc-grid'), transport=el('div','mc-transport'), list=el('div','mc-list'), footer=el('div','mc-footer'), status=el('p');
      status.role='status';status.id='multicam-status';list.setAttribute('aria-label',tr('cutList'));
      const select=(values,id)=>{
        const e=el('select');e.id=id;
        for(const [value,label] of values){const o=el('option',null,label);o.value=String(value);e.append(o);}
        return e;
      };
      const input=(type,id,min,max,by)=>{
        const x=el('input');x.type=type;x.id=id;x.min=min;x.max=max;x.step=by;return x;
      };
      const button=(key,id,cls)=>{
        const b=el('button',cls,tr(key));b.type='button';b.id=id;return b;
      };
      const label=(key,x)=>{const l=el('label');l.append(el('span',null,tr(key)),x);return l;};
      const count=select(Array.from({length:Math.min(4,videos.length)-1},(_,i)=>[i+2,String(i+2)]),'multicam-count');
      const track=select(tracks.map(t=>[t.id,t.name]),'multicam-track');
      const place=input('number','multicam-start',0,1800,'.000001');place.value=Number((getPlayhead?.()||0).toFixed(6));
      const duration=input('number','multicam-end',step,1800,'.000001');
      const audioChoice=select([['',tr('follow')],...audioSources.map(a=>[a.id,a.name])],'multicam-audio-source');
      const audioIn=input('number','multicam-audio-in',0,1800,'.000001');audioIn.value=0;
      const audioOffset=label('audioIn',audioIn);
      const note=el('p',null,tr('offNote'));
      const scrub=input('range','multicam-scrub',0,0,1);
      scrub.setAttribute('aria-label',tr('clock'));
      const display=el('output');display.htmlFor='multicam-scrub';
      const play=button('play','multicam-play');
      const install=button('apply','multicam-apply','primary'), deleteCut=button('undo','multicam-remove');
      const sync=button('auto','multicam-sync');
      const syncByTc=button('tcButton','multicam-sync-timecode');
      if(!syncAudio)sync.hidden=true;
      if(!syncTimecode)syncByTc.hidden=true;
      inputs.append(label('cameras',count),label('track',track),label('start',place),label('length',duration),sync,syncByTc);
      if(audioSources.length)inputs.append(label('audioSource',audioChoice),audioOffset);
      transport.append(play,scrub,display);
      footer.append(deleteCut,install);
      body.append(el('p',null,tr('hint')),inputs,grid,transport,list,el('p',null,tr('muted')),note,status,footer);
      dialog.append(header,body);document.body.append(dialog);

      const fmt=f=>(f/fps).toFixed(3)+' s';
      const timeNum=x=>Number((x/fps).toFixed(6));
      const frame=x=>Math.round(x*fps);
      const floor=x=>Math.floor(x*fps+1e-7);
      const error=k=>{status.textContent=k?tr(k):'';};
      const release=()=>{for(const s of state){s.video.pause();s.video.removeAttribute('src');s.video.load();}};
      const activeAt=t=>switches.reduce((a,c)=>c.frame<=t?c.angle:a,0);
      function halt(){
        playing=false;cancelAnimationFrame(raf);
        for(const s of state)s.video.pause();
        play.textContent=tr('play');
      }
      function showPosition(force=false){
        const angle=activeAt(at);
        display.textContent=fmt(at)+' / '+fmt(end);
        scrub.value=String(at);
        for(const [i,s] of state.entries()){
          s.card.classList.toggle('is-current',i===angle);
          s.cut.setAttribute('aria-pressed',String(i===angle));
          if(s.video.readyState<1)continue;
          const target=Math.min(Math.max(0,s.video.duration-.001),(s.inFrame+at)/fps);
          if(Number.isFinite(target)&&Math.abs(s.video.currentTime-target)>(force?.012:.18)){
            try{s.video.currentTime=target;}catch{}
          }
        }
      }
      function seek(to){at=Math.min(end,Math.max(0,to));showPosition(true);}
      function tick(now){
        if(!playing)return;
        at=Math.min(end,epochFrame+Math.floor((now-epoch)*fps/1000));
        showPosition();
        if(at>=end){halt();showPosition(true);return;}
        raf=requestAnimationFrame(tick);
      }
      play.addEventListener('click',()=>{
        if(playing){halt();return;}
        if(!end)return;
        if(at>=end)seek(0);
        playing=true;epochFrame=at;epoch=performance.now();play.textContent=tr('pause');
        for(const s of state)s.video.play().catch(()=>{});
        raf=requestAnimationFrame(tick);
      });
      function drawList(){
        list.replaceChildren();
        for(const c of switches){
          const b=el('button',null,fmt(c.frame)+' · '+tr('angle')+' '+(c.angle+1));
          b.type='button';b.addEventListener('click',()=>{halt();seek(c.frame);});list.append(b);
        }
        deleteCut.disabled=switches.length<2;
      }
      const sourceEnd=s=>s.endFrame??floor(s.asset.duration);
      const tcDisplay=f=>[Math.floor(f/(fps*3600)),Math.floor(f/(fps*60))%60,
         Math.floor(f/fps)%60,f%fps].map(x=>String(x).padStart(2,'0')).join(':');
      function fixedAudio(){
        const asset=audioSources.find(a=>a.id===audioChoice.value);
        if(!asset)return null;
        const value=audioIn.valueAsNumber, start=frame(value);
        const assetFrames=state.find(s=>s.asset.id===asset.id)?.endFrame??floor(asset.duration);
        return {assetId:asset.id,sourceIn:start/fps,valid:Number.isFinite(start)&&value>=0&&start+end<=assetFrames};
      }
      audioChoice.addEventListener('change',()=>{
        halt();
        audioIn.value=timeNum(state.find(s=>s.asset.id===audioChoice.value)?.inFrame??0);
        refresh();
      });
      audioIn.addEventListener('change',()=>{halt();refresh();});
      function refresh(){
        max=Math.max(0,Math.min(...state.map(s=>sourceEnd(s)-s.inFrame),frame(1800)));
        end=custom?Math.min(max,end):max;
        duration.max=timeNum(max);duration.min=timeNum(Math.min(1,max));duration.value=timeNum(end);
        scrub.max=end;at=Math.min(at,end);
        switches=switches.filter(c=>c.frame===0||c.frame<end);
        const distinct=new Set(state.map(s=>s.asset.id)).size===state.length;
        const audio=fixedAudio();
        audioOffset.style.display=audio?'':'none';audioIn.disabled=!audio;note.textContent=tr(audio?'fixedNote':'offNote');
        error(!distinct?'duplicate':!end?'range':audio&&!audio.valid?'audioShort':null);
        install.disabled=syncPending||!distinct||end<1||!!(audio&&!audio.valid);
        sync.disabled=syncByTc.disabled=syncPending||!distinct;
        play.disabled=end<1;
        for(const s of state)s.cut.disabled=end<1;
        drawList();showPosition(true);
      }
      function selectAngle(i){
        if(at>=end){error('toEnd');return;}
        if(switches.length>=180&&!switches.some(c=>c.frame===at)){error('blocked');return;}
        error(null);
        switches=switches.filter(c=>c.frame!==at);
        switches.push({frame:at,angle:i});switches.sort((a,b)=>a.frame-b.frame);
        switches=switches.filter((c,j,a)=>!j||c.angle!==a[j-1].angle);
        drawList();showPosition();
      }
      function cameras(){
        cancelSync();halt();release();state=[];switches=[{frame:0,angle:0}];at=0;custom=false;grid.replaceChildren();
        for(let i=0;i<Number(count.value);i++){
          const asset=videos[i], card=el('div','mc-angle'), video=el('video'), videoChoice=select(videos.map(a=>[a.id,a.name]),'multicam-source-'+i);
          const offset=input('number','multicam-offset-'+i,0,asset.duration,'.000001'), cut=button('cut','multicam-cut-'+i);
          const s={asset,card,video,inFrame:0,endFrame:null,cut,offset};state.push(s);
          video.muted=true;video.playsInline=true;video.preload='auto';
          video.setAttribute('aria-label',tr('angle')+' '+(i+1));
          video.addEventListener('loadedmetadata',()=>showPosition(true));
          video.addEventListener('error',()=>{if(video.hasAttribute('src'))error('failed');});
          videoChoice.value=asset.id;offset.value=0;
          const reset=()=>{
            cancelSync();halt();s.asset=videos.find(a=>a.id===videoChoice.value)||s.asset;s.endFrame=null;
            offset.max=timeNum(Math.max(0,sourceEnd(s)-1));
            s.inFrame=Math.min(frame(Number(offset.value)||0),Math.max(0,sourceEnd(s)-1));
            offset.value=timeNum(s.inFrame);
            video.src=validSource(s.asset);refresh();
          };
          videoChoice.addEventListener('change',reset);
          offset.addEventListener('change',()=>{
            cancelSync();halt();s.inFrame=Math.min(Math.max(0,frame(Number(offset.value)||0)),Math.max(0,sourceEnd(s)-1));
            offset.value=timeNum(s.inFrame);refresh();
          });
          cut.addEventListener('click',()=>selectAngle(i));
          card.append(el('strong',null,tr('angle')+' '+(i+1)),videoChoice,video,label('off',offset),cut);
          grid.append(card);video.src=validSource(asset);
        }
        refresh();
      }
      async function synchronize(byTimecode){
        halt();
        const generation=++syncGeneration;
        const ids=state.map(s=>s.asset.id);
        syncPending=true;
        install.disabled=sync.disabled=syncByTc.disabled=true;
        const invalid=byTimecode?'tcUnsupported':'uncertain';
        error(byTimecode?'tcScanning':'scanning');
        let result;
        try{result=await (byTimecode?syncTimecode(ids,fps):syncAudio(ids));}catch{result={ok:false,reason:invalid};}
        if(!dialog.open||generation!==syncGeneration)return;
        syncPending=false;
        if(!result?.ok){
          refresh();
          error(['uncertain','silence','noAudio','busy','tcUnsupported','tcMissing','tcNoOverlap'].includes(result?.reason)?result.reason:invalid);
          return;
        }
        const values=byTimecode?result.offsetFrames:result.offsets;
        const ends=byTimecode?result.sourceEndFrames:state.map(sourceEnd);
        const common=result.commonStartFrame;
        if(!Array.isArray(values)||values.length!==state.length||!Array.isArray(ends)||ends.length!==state.length||
           (byTimecode&&(!Number.isSafeInteger(common)||common<0||common>=24*3600*fps))||
           ends.some((v,i)=>!Number.isSafeInteger(v)||v<1||v>floor(state[i].asset.duration+1e-6))||
           values.some((v,i)=>typeof v!=='number'||!Number.isFinite(v)||v<0||
              (byTimecode?!Number.isSafeInteger(v)||v>=ends[i]:frame(v)>=ends[i]))){
          refresh();error(invalid);return;
        }
        for(const [i,s] of state.entries()){
          if(byTimecode)s.endFrame=ends[i];
          s.inFrame=byTimecode?values[i]:frame(values[i]);
          s.offset.max=timeNum(Math.max(0,sourceEnd(s)-1));
          s.offset.value=timeNum(s.inFrame);
        }
        refresh();
        if(byTimecode){status.textContent=tr('tcSynced')+' '+tcDisplay(common);}
        else error('synced');
      }
      sync.addEventListener('click',()=>synchronize(false));
      syncByTc.addEventListener('click',()=>synchronize(true));
      count.addEventListener('change',cameras);
      scrub.addEventListener('input',()=>{halt();seek(Number(scrub.value));});
      duration.addEventListener('change',()=>{
        halt();custom=true;end=Math.min(max,Math.max(1,frame(Number(duration.value)||0)));refresh();
      });
      deleteCut.addEventListener('click',()=>{
        if(switches.length>1){switches.pop();drawList();showPosition();}
      });
      install.addEventListener('click',()=>{
        const insertion=frame(Number(place.value));
        if(!Number.isFinite(insertion)||insertion<0||insertion+end>frame(1800)){error('blocked');return;}
        const cuts=switches.map((c,i)=>{
          const angle=state[c.angle], source=angle.inFrame+c.frame;
          return {assetId:angle.asset.id,sourceIn:source/fps,duration:((switches[i+1]?.frame??end)-c.frame)/fps};
        });
        if(!cuts.length||!end){error('range');return;}
        const audio=fixedAudio();
        if(audio&&!audio.valid){error('audioShort');return;}
        const angles=state.map(s=>({assetId:s.asset.id,offsetFrame:s.inFrame}));
        if(apply({projectId:project.id,trackId:track.value,start:insertion/fps,cuts,audio,angles})===false){error('blocked');return;}
        dialog.close();notify?.(tr('done'));
      });
      dialog.addEventListener('close',()=>{halt();release();dialog.remove();},{once:true});
      cameras();dialog.showModal();
    }
  }
  window.CutStudioMulticam=Object.freeze({mount});
})();
