(() => {
  'use strict';
  const words={
    ko:{references:'다시 연결한 AAF의 원본 식별자를 새 파일에 유지 (이전 파일과 연결될 수 있음)',referenceBinding:'수동으로 다시 연결한 영상 원본과 모노 WAV 각각 최대 두 개의 동일한 원본이 그대로 쓰일 때만 원본 식별자를 유지할 수 있어요.',origin:'컴포지션 시작 타임코드 (NDF, 컷 위치와 별도)',title:'오프라인 AAF 컷 내보내기',close:'닫기',save:'AAF 받기',timing:'AAF 타이밍 CSV 받기',
      timingHint:'받은 AAF를 다시 읽어 프레임·샘플 범위와 파일 확인값만 저장해요. 원본 이름과 경로는 저장하지 않아요.',
      timingBusy:'방금 받은 AAF의 타이밍을 다시 확인하고 있어요…',timingDone:'AAF 타이밍 CSV를 저장했어요.',
      note:'검증된 원본은 트랙당 두 개까지 연결해요. 일반 영상과 48kHz PCM16 모노 WAV는 각각 네 컷까지 내보내요. L/R 분리 출력은 영상 두 컷까지예요. 24/25/30fps의 컷 시각, 원본 범위와 앞뒤 여유만 저장해요. 검증된 모노 WAV의 고정 클립·트랙 음량을 보존해요. 둘을 함께 쓸 때는 계산 결과가 정확히 일치해야 해요. 모노 컷 사이 선형 오디오 전환 한 개도 보존할 수 있어요. 다른 효과·전환은 허용하지 않아요.',
      audioOnly:'음성 전용 AAF (25fps, 모노 PCM16 WAV 원본 최대 2개·하드 컷 최대 4개, 영상 없음)',
      audioOnlyGain:'일정한 클립 음량도 보존 (0–200%, 음량이 다른 컷 1개 이상, 트랙 음량·자동화·페이드 제외)',
      stereo:'스테레오 원본의 L/R 채널을 별도 오프라인 트랙으로 기록 (원본 2개·컷 4개까지)',
      pairedStereo:'48 kHz PCM16/PCM24 스테레오 WAV 원본 두 개까지, 지원 외 효과 없는 최대 4컷을 선택하세요. 고정 음량 또는 2컷 사이 선형 오디오 전환 하나는 좌우에 똑같이 적용돼요.',
      ack:'파일 경로와 미디어 데이터가 없으며, 대상 편집기에서 원본을 수동으로 연결해야 한다는 점을 확인했어요.',
      busy:'로컬에서 AAF를 만들고 있어요…',done:'오프라인 AAF를 저장했어요. 원본 미디어는 자동 연결되지 않아요.',
      consent:'경로 없는 오프라인 파일에 동의해야 내보낼 수 있어요.',
      unsupported:'지원하지 않는 효과·음량·레이어·마커 또는 범위가 있어요. 어떤 내용도 생략하여 저장하지 않았어요.',
      scope:'24/25/30fps에서 영상·WAV 각각 한 트랙을 지원해요. 일반 영상·모노 WAV 각각 최대 4컷, L/R 분리 출력은 영상 최대 2컷, 트랙당 원본 2개까지 가능해요.',
      audio:'단일 48kHz PCM16 WAV를 가져온 뒤 별도 오디오 컷을 사용하세요.',
      video:'같은 FPS의 검증된 짧은 BT.709 H.264 무음 영상을 사용하세요.',
      timing:'편집 경계가 원본 범위를 넘거나 프레임과 오디오 샘플의 시각이 정확히 맞지 않아요.',
      parser:'별도의 로컬 AAF 작업기가 설정되지 않았거나 실행하지 못했어요. 자동 설치하지 않습니다.',
      limit:'다른 AAF 작업이 실행 중이거나 시간 한도를 넘었어요.',structure:'AAF 파일을 만들지 못했어요.',
    },
    en:{references:'Keep the relinked AAF source identifiers (the two files may be correlated)',referenceBinding:'Source identifiers can only be retained while the same manually relinked video and mono WAV originals (up to two per lane) are used.',origin:'Composition start timecode (NDF, separate from cut positions)',title:'Export offline AAF cuts',close:'Close',save:'Download AAF',timing:'Download AAF timing CSV',
      timingHint:'Re-read the downloaded AAF and save exact frame/sample ranges and file digest, without original names or paths.',
      timingBusy:'Checking the timing in the downloaded AAF…',timingDone:'AAF timing CSV downloaded.',
      note:'Supports up to four silent video cuts and up to four audio cuts when all 48 kHz PCM16 WAV originals are mono, with two verified sources per lane. L/R export still supports up to two video cuts. At 24/25/30 fps it records cut timing, source extent and available handles only. Preserves constant clip and track gain for verified mono WAV. Combined gain must match the native mixer exactly. One linear audio dissolve between mono cuts is supported without gain adjustments. Other effects and transitions are rejected.',
      audioOnly:'Audio-only AAF (25 fps, up to two mono PCM16 WAV originals, up to four hard cuts, no picture)',
      audioOnlyGain:'Preserve constant clip gain (0–200%, at least one changed cut; no track gain, automation or fades)',
      stereo:'Write separate offline L/R tracks (up to two stereo originals and four cuts)',
      pairedStereo:'Choose up to four cuts from one or two registered 48 kHz stereo PCM16/PCM24 WAV files, without other effects. Constant gain or one linear dissolve between two cuts must match on both channels.',
      ack:'I understand this file has no paths or media data and that originals must be relinked manually in the destination editor.',
      busy:'Writing the AAF locally…',done:'Offline AAF downloaded. The original media is not linked automatically.',
      consent:'Confirm that the offline file will contain no paths.',
      unsupported:'Unsupported effects, gain, layers, markers or range. No settings were silently dropped.',
      scope:'Supports one silent video track and one WAV track, up to four ordinary video cuts, four mono WAV cuts, and two originals per lane at 24/25/30 fps. L/R export still supports up to two video cuts.',
      audio:'Import a single 48 kHz PCM16 WAV and use it as a separate audio cut.',
      video:'Use a verified short silent BT.709 H.264 clip with the same frame rate.',
      timing:'An edit exceeds the source or does not align precisely to the frame and audio sample timing.',
      parser:'The isolated local AAF worker is unavailable or not configured. Nothing is installed automatically.',
      limit:'Another AAF job is running or the time limit was reached.',structure:'The AAF could not be created.',
    },
  };
  const $=id=>document.getElementById('aaf-export-'+id);
  function timingCsv(data){
    const good=n=>Number.isSafeInteger(n)&&n>=0;
    const {mode,fps,length,tracks,revision,compositionStartFrame,audioOnly,audioOnlyGain}=data;
    const onlyAudio=audioOnly===true;
    if(audioOnly!==undefined&&!onlyAudio)throw Error('structure');
    const onlyGain=audioOnlyGain===true;
    if(audioOnlyGain!==undefined&&(!onlyGain||!onlyAudio))throw Error('structure');
    if(onlyAudio&&(fps!==25||!tracks||Object.keys(tracks).length!==1||!tracks.audio||tracks.audio.pairedStereo||tracks.audio.trackGainPpm!==undefined||tracks.audio.linearDissolveSamples!==undefined||(!onlyGain&&(tracks.audio.cuts??[tracks.audio]).some(c=>c.linearGainPpm!==undefined))))throw Error('structure');
    if(mode!=='offline-cuts'||![24,25,30].includes(fps)||!good(length)||length<1||length>fps*1800||
       typeof revision!=='string'||!/^[a-f0-9]{64}$/.test(revision))throw Error('structure');
    const rows=[['track','unit','edit_rate_num','edit_rate_den','timeline_start','timeline_end_exclusive',
                 'source_start','source_end_exclusive','duration','source_total','handle_before',
                 'handle_after','composition_frames','composition_fps','aaf_sha256']];
    if(compositionStartFrame!==undefined){
      if(!good(compositionStartFrame)||!compositionStartFrame||compositionStartFrame+length>fps*86400)throw Error('structure');
      rows[0].push('composition_start_frame_ndf');
    }
    const multi=Object.values(tracks??{}).some(t=>Array.isArray(t?.sources));
    if(multi)rows[0].push('source_key');
    const hasGain=(tracks?.audio?.cuts??[tracks?.audio]).some(c=>c?.linearGainPpm!==undefined);
    if(onlyGain&&(!hasGain||(tracks.audio.cuts??[tracks.audio]).some(c=>c.linearGainPpm===1000000)))throw Error('structure');
    if(hasGain)rows[0].push('linear_gain_ppm');
    const trackGain=tracks?.audio?.trackGainPpm;
    if(trackGain!==undefined){
      if(!good(trackGain)||trackGain<15849||trackGain>3981072)throw Error('structure');
      rows[0].push('track_gain_ppm');
    }
    const dissolve=tracks?.audio?.linearDissolveSamples;
    if(dissolve!==undefined){
      if(!good(dissolve)||dissolve<768||dissolve>5760000||hasGain||trackGain!==undefined)throw Error('structure');
      rows[0].push('linear_dissolve_samples');
    }
    const paired=tracks?.audio?.pairedStereo===true;
    if(paired)rows[0].push('paired_stereo_channels','paired_stereo_bits');
    let max=0;
    for(const [kind,unit,rate] of [['video','frame',fps],['audio','sample',48000]]){
      if(onlyAudio&&kind==='video')continue;
      const t=tracks?.[kind],perFrame=rate/fps;
      if(!t||!Array.isArray(t.editRate)||t.editRate.length!==2||t.editRate[0]!==rate||t.editRate[1]!==1||
         t.unit!==perFrame)throw Error('structure');
      const cuts=t.cuts??[t],sources=t.sources??[{key:kind+'-1',sourceTotal:t.sourceTotal,sourceBits:t.sourceBits}];
      if(!Array.isArray(cuts)||cuts.length<1||cuts.length>(kind==='video'&&paired?2:4)||!Array.isArray(sources)||sources.length<1||sources.length>2||
         sources.some((src,i)=>!src||src.key!==kind+'-'+(i+1)||!good(src.sourceTotal)))throw Error('structure');
      if(onlyAudio&&(t.sources!==undefined&&(!Array.isArray(t.sources)||t.sources.length!==2||t.sourceTotal!==undefined||t.sourceId!==undefined||
           sources.some(src=>Object.keys(src).length!==2)||cuts.some(c=>typeof c?.sourceKey!=='string'))||
           sources.some(src=>src.sourceTotal<1||src.sourceBits!==undefined)))throw Error('structure');
      let cursor=0,index=0,priorSpan=0,usedSources=[];
      for(const {offset,sourceStart,length:span,sourceKey=kind+'-1',linearGainPpm} of cuts){
        if(linearGainPpm!==undefined&&(kind!=='audio'||!good(linearGainPpm)||linearGainPpm>2000000))throw Error('structure');
        const source=sources.find(src=>src.key===sourceKey),sourceTotal=source?.sourceTotal;
        if(onlyAudio&&!usedSources.includes(sourceKey)){
          if(sourceKey!==sources[usedSources.length]?.key)throw Error('structure');
          usedSources.push(sourceKey);
        }
        if(paired&&kind==='audio'&&![16,24].includes(source?.sourceBits))throw Error('structure');
        const overlap=kind==='audio'&&dissolve!==undefined&&index===1;
        if(overlap&&(offset!==cursor-dissolve||dissolve>=Math.min(priorSpan,span)))throw Error('structure');
        if(!good(sourceTotal)||![offset,sourceStart,span].every(good)||!span||(!overlap&&offset<cursor)||
           [offset,sourceStart,span].some(v=>v%perFrame!==0))throw Error('structure');
        const end=offset+span,sourceEnd=sourceStart+span;
        if(!good(end)||!good(sourceEnd)||sourceEnd>sourceTotal||end>length*perFrame)throw Error('structure');
        cursor=end;priorSpan=span;index++;max=Math.max(max,end/perFrame);
        rows.push([kind,unit,rate,1,offset,end,sourceStart,sourceEnd,span,sourceTotal,sourceStart,
                   sourceTotal-sourceEnd,length,fps,'sha256:'+revision,...(compositionStartFrame!==undefined?[compositionStartFrame]:[]),...(multi?[sourceKey]:[]),...(hasGain?[linearGainPpm??'']:[]),...(trackGain!==undefined?[kind==='audio'?trackGain:'']:[]),...(dissolve!==undefined?[overlap?dissolve:'']:[]),...(paired?kind==='audio'?['L/R',source.sourceBits]:['','']:[])]);
      }
      if(onlyAudio&&usedSources.length!==sources.length)throw Error('structure');
    }
    if(max!==length)throw Error('structure');
    // No fields are copied from arbitrary AAF strings, selected assets or user labels.
    return rows.map(r=>r.join(',')).join('\r\n')+'\r\n';
  }
  function saveBlob(body,name){
    const u=URL.createObjectURL(body),link=document.createElement('a');link.href=u;link.download=name;
    link.click();setTimeout(()=>URL.revokeObjectURL(u),3000);
  }
  function showOrigin(node,start,fps,label){
    node.hidden=!Number.isSafeInteger(start)||start<=0||![24,25,30].includes(fps)||start>=86400*fps;
    if(node.hidden){node.textContent='';return;}
    const seconds=Math.floor(start/fps);
    const time=[Math.floor(seconds/3600),Math.floor(seconds/60)%60,seconds%60,start%fps].map(n=>String(n).padStart(2,'0')).join(':');
    node.textContent=label+': '+time+' · '+fps+' fps';
  }
  function mount(getProject){
    const w=()=>words[document.documentElement.lang==='en'?'en':'ko'];
    let ticket=0,msg=null,latest=null,latestGain=false,busy=false;
    function tell(m){msg=m;$('status').textContent=m?w()[m]||w().structure:'';}
    function labels(){
      const stamp=getProject()?.aafTimecode;
      showOrigin($('origin'),stamp?.startFrame,stamp?.fps,w().origin);
      $('open').textContent=$('heading').textContent=w().title;
      $('note').textContent=w().note;$('ack').textContent=w().ack;
      $('references-label').textContent=w().references;
      $('save').textContent=w().save;$('stereo-label').textContent=w().stereo;$('audio-only-label').textContent=w().audioOnly;$('audio-only-gain-label').textContent=w().audioOnlyGain;
      $('timing').textContent=w().timing;$('timing').title=w().timingHint;$('close').setAttribute('aria-label',w().close);tell(msg);
    }
    function buttons(){
      $('approved').disabled=busy;
      const audioOnly=$('audio-only').checked;
      $('audio-only').disabled=busy;
      $('audio-only-gain-row').hidden=!audioOnly;$('audio-only-gain').disabled=busy||!audioOnly;
      if(!audioOnly)$('audio-only-gain').checked=false;
      $('stereo').disabled=busy||audioOnly;
      if(audioOnly)$('stereo').checked=false;
      const bound=!!getProject()?.aafReferenceBinding&&!$('stereo').checked&&!audioOnly;
      $('references-row').hidden=!bound;
      $('references').disabled=busy||!bound;
      if(!bound)$('references').checked=false;
      $('save').disabled=busy||!$('approved').checked;
      $('timing').disabled=busy||!latest;
    }
    $('open').addEventListener('click',()=>{
      ticket++;latest=null;latestGain=false;busy=false;$('approved').checked=false;$('references').checked=false;$('audio-only').checked=false;$('audio-only-gain').checked=false;buttons();tell(null);labels();$('dialog').showModal();
    });
    $('close').addEventListener('click',()=>$('dialog').close());
    $('dialog').addEventListener('close',()=>{ticket++;latest=null;busy=false;buttons();});
    $('approved').addEventListener('change',buttons);
    $('stereo').addEventListener('change',buttons);
    $('audio-only').addEventListener('change',buttons);
    $('save').addEventListener('click',async()=>{
      if(!$('approved').checked||$('save').disabled)return;
      const current=++ticket;
      const gain=$('audio-only').checked&&$('audio-only-gain').checked;
      latest=null;latestGain=false;busy=true;buttons();tell('busy');
      try{
        const response=await fetch('/api/exchange/aaf/export-offline',{method:'POST',headers:{
          'X-Cut-Studio':'local','Content-Type':'application/json',
        },body:JSON.stringify({project:getProject(),acknowledgeOffline:true,...($('audio-only').checked?{audioOnly:true,...(gain?{audioOnlyGain:true}:{})}:$('stereo').checked?{pairedStereo:true}:$('references').checked?{preserveReferences:true}:{})})});
        if(!response.ok){const data=await response.json();if(current===ticket)tell(data.reason||'structure');return;}
        const body=await response.blob();if(current!==ticket||!$('dialog').open)return;
        latest=body;latestGain=gain;saveBlob(body,'cut-studio-offline-cuts.aaf');
        tell('done');
      }catch{if(current===ticket)tell('structure');}
      finally{if(current===ticket){busy=false;buttons();}}
    });
    $('timing').addEventListener('click',async()=>{
      if(busy||!latest||!$('dialog').open)return;
      const current=++ticket;
      busy=true;buttons();tell('timingBusy');
      try{
        const response=await fetch('/api/exchange/aaf/relink-check',{method:'POST',headers:{
          'X-Cut-Studio':'local','Content-Type':'application/octet-stream',...(latestGain?{'X-AAF-Audio-Only-Gain':'1'}:{}),
        },body:latest});
        const data=await response.json();
        if(current!==ticket||!$('dialog').open)return;
        if(!response.ok){tell(data.reason||'structure');return;}
        const csv=timingCsv(data);
        saveBlob(new Blob([csv],{type:'text/csv;charset=utf-8'}),'cut-studio-offline-aaf-timing.csv');
        tell('timingDone');
      }catch{if(current===ticket)tell('structure');}
      finally{if(current===ticket){busy=false;buttons();}}
    });
    window.addEventListener('cutstudio:language',labels);labels();
  }
  window.CutStudioAAFExport=Object.freeze({mount,timingCsv});
})();
