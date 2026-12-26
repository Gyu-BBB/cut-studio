(() => {
  'use strict';
  const words={
    ko:{origin:'컴포지션 시작 타임코드 (NDF, 컷 위치와 별도)',title:'오프라인 AAF 원본 연결',note:'컷 스튜디오가 쓰는 단순 오프라인 AAF만 지원해요. 현재 미디어에서 AAF에 표시한 영상·WAV 원본별로 등록한 파일을 직접 선택하세요. 경로·내장 미디어는 읽지 않으며 현재 화면 크기로 새 프로젝트를 만듭니다.',
      label:'오프라인 AAF 파일',close:'닫기',apply:'새 프로젝트 만들기',ack:'선택한 파일이 각 원본 번호와 올바르게 연결됐는지 확인했어요. 파일의 실제 내용은 자동으로 확인하지 않습니다.',
      audioOnly:'음성 전용 AAF · 영상 트랙 없음',audioOnlyGain:'음성 전용 일정 클립 음량 AAF 가져오기 (모노, 25fps)',videoLabel:'영상 원본',audioLabel:'WAV 원본',choose:'원본 선택',none:'조건에 맞는 등록 원본이 없어요.',
      implicitTail:'뒤쪽 빈 구간 (타임라인 공백으로 유지)',directCut:'단일 직접 컷 (재출력 시 시퀀스로 변환)',wrappedSource:'단일 원본 연결 시퀀스 (재출력 시 직접 연결로 변환)',slotOrder:'컴포지션 슬롯 순서는 표준 영상·오디오·타임코드 순서로 재출력합니다.',stereo:'좌·우 채널 (등록 스테레오 원본)',dissolve:'선형 오디오 전환',gain:'클립 음량',trackGain:'트랙 음량',videoInfo:'영상 (프레임)',audioInfo:'오디오 (48kHz 샘플)',offset:'타임라인 시작',start:'원본 시작',length:'길이',total:'원본 전체 길이',
      reading:'파일 구조를 확인하고 있어요…',loading:'선택한 원본과 편집점을 검증하고 있어요…',ready:'원본 번호마다 서로 다른 파일을 하나씩 수동으로 선택하세요.',
      done:'AAF 컷을 새 프로젝트로 가져왔어요.',parser:'선택형 로컬 AAF 작업기가 설정되지 않았어요.',offline:'이 파일에는 지원하지 않는 구조 또는 위치 정보·내장 미디어가 있어요.',
      format:'지원하는 AAF 컨테이너를 찾지 못했어요.',structure:'AAF 구조를 안전하게 읽지 못했어요.',limit:'4 MiB 또는 작업 한도를 넘었어요.',
      selection:'등록된 원본이나 캔버스 크기를 확인하세요.',revision:'검사한 파일과 다릅니다. 파일을 다시 열어 확인하세요.',
      video:'선택한 영상의 프레임 속도나 총 프레임 수가 맞지 않아요.',audio:'선택한 WAV의 전체 샘플 수가 맞지 않아요.',
      timing:'편집점이 프로젝트 프레임에 정확히 맞지 않아요.',consent:'원본을 확인하고 동의란을 선택하세요.'},
    en:{origin:'Composition start timecode (NDF, separate from cut positions)',title:'Relink offline AAF cuts',note:'Only Cut Studio’s simple offline AAF structure is supported. Choose a registered file explicitly for each video/WAV source shown. Paths and embedded media are not opened. A new project uses the current canvas size.',
      label:'Offline AAF file',close:'Close',apply:'Create new project',ack:'I verified each numbered source is mapped to the correct file. Matching content is not automatically verified.',
      audioOnly:'Audio-only AAF · no picture track',audioOnlyGain:'Import audio-only AAF with constant clip gain (mono, 25 fps)',videoLabel:'Video original',audioLabel:'WAV original',choose:'Select original',none:'No compatible registered source.',
      implicitTail:'Trailing filler (retained as an empty timeline span)',directCut:'Direct single cut (serialized as a sequence on export)',wrappedSource:'Single source-link sequence (canonical direct link on export)',slotOrder:'Composition slots will be exported in canonical picture/audio/timecode order.',stereo:'Left/right channels (registered stereo originals)',dissolve:'Linear audio dissolve',gain:'Clip gain',trackGain:'Track gain',videoInfo:'Video (frames)',audioInfo:'Audio (48 kHz samples)',offset:'Timeline start',start:'Source start',length:'Length',total:'Full source length',
      reading:'Checking the file structure…',loading:'Checking sources and edits…',ready:'Choose a distinct registered file manually for each numbered source.',
      done:'AAF cuts imported as a new project.',parser:'The optional isolated AAF worker is not configured.',offline:'Unsupported structure, media locators, or embedded media.',
      format:'No supported AAF container was found.',structure:'The AAF could not be read safely.',limit:'The 4 MiB or analysis limit was reached.',
      selection:'Check registered sources and the canvas size.',revision:'This differs from the reviewed file. Select it again.',
      video:'The selected video’s frame rate or full frame count does not match.',audio:'The selected WAV’s full sample count does not match.',
      timing:'The edits do not align exactly to the native frame grid.',consent:'Check the originals and confirm first.'},
  };
  const $=id=>document.getElementById('aaf-relink-'+id);
  function showOrigin(node,start,fps,label){
    node.hidden=!Number.isSafeInteger(start)||start<=0||![24,25,30].includes(fps)||start>=86400*fps;
    if(node.hidden){node.textContent='';return;}
    const seconds=Math.floor(start/fps);
    const time=[Math.floor(seconds/3600),Math.floor(seconds/60)%60,seconds%60,start%fps].map(n=>String(n).padStart(2,'0')).join(':');
    node.textContent=label+': '+time+' · '+fps+' fps';
  }
  function mount({getProject,safeToChange,loadProject,notify,json}){
    let queued=null, report=null, id=null, ticket=0, busy=false, message=null;
    const w=()=>words[document.documentElement.lang==='en'?'en':'ko'];
    const say=k=>{message=k;$('status').textContent=k?w()[k]||w().structure:'';};
    const kinds=['video','audio'];
    const selector=(kind,i)=>kind+(i?'-2':'');
    const sources=kind=>{
      const t=report?.tracks[kind];
      return t?(t.sources??[{key:kind+'-1',sourceTotal:t.sourceTotal,sourceBits:t.sourceBits}]):[];
    };
    function mapping(){
      return Object.fromEntries(kinds.flatMap(kind=>sources(kind).map((src,i)=>[src.key,$(selector(kind,i)).value])));
    }
    function buttons(){
      const ids=Object.values(mapping());
      $('apply').disabled=busy||!report||ids.some(x=>!x)||new Set(ids).size!==ids.length||!$('confirm').checked;
      $('file').disabled=busy;$('audio-only-gain').disabled=busy;
      for(const kind of kinds)for(let i=0;i<2;i++)$(selector(kind,i)).disabled=busy;
      $('confirm').disabled=busy;
    }
    function details(){
      const t=w();
      showOrigin($('origin'),report?.compositionStartFrame,report?.fps,t.origin);
      for(const kind of kinds){
        const k=report?.tracks[kind];const slots=sources(kind);
        if(!k){$(kind+'-info').textContent='';continue;}
        const cuts=k.cuts??[k];
        const positions=cuts.map((c,i)=>'['+(i+1)+'] '+(c.sourceKey?c.sourceKey+' · ':'')+
          [t.offset+' '+c.offset,t.start+' '+c.sourceStart,t.length+' '+c.length].join(' · ') +
          (Number.isInteger(c.linearGainPpm)?' · '+t.gain+' ×'+(c.linearGainPpm/1000000):''));
        const totals=slots.map(src=>(slots.length>1?src.key+' ':'')+t.total+' '+src.sourceTotal+(Number.isInteger(src.sourceBits)?' · PCM'+src.sourceBits:'')).join(' / ');
        $(kind+'-info').textContent=t[kind+'Info']+' ('+totals+'): '+positions.join(' / ') +
          (Number.isInteger(k.trackGainPpm)?' · '+t.trackGain+' ×'+(k.trackGainPpm/1000000):'') +
          (Number.isInteger(k.linearDissolveSamples)?' · '+t.dissolve+' '+k.linearDissolveSamples:'')+
          (Number.isInteger(report?.implicitTrailingFillers?.[kind])?' · '+t.implicitTail+' '+report.implicitTrailingFillers[kind]:'')+
          (Array.isArray(report?.directSourceClipLanes)&&report.directSourceClipLanes.includes(kind)?' · '+t.directCut:'')+
          (slots.some(src=>Array.isArray(report?.sourceSequenceWrappers?.[src.key]))?' · '+t.wrappedSource:'')+
          (kind==='video'&&Array.isArray(report?.compositionSlotOrder)?' · '+t.slotOrder:'')+(k.pairedStereo===true?' · '+t.stereo:'');
      }
    }
    function labels(){
      const t=w();$('open').textContent=$('heading').textContent=t.title;$('note').textContent=t.note;
      if(report?.audioOnly===true)$('note').textContent+=' '+t.audioOnly;
      $('close').setAttribute('aria-label',t.close);$('label').textContent=t.label;$('apply').textContent=t.apply;
      $('ack').textContent=t.ack;$('audio-only-gain-label').textContent=t.audioOnlyGain;
      for(const kind of kinds)for(let i=0;i<2;i++){
        const key=selector(kind,i), first=$(key).options[0], group=sources(kind);
        $(key+'-label').textContent=t[kind+'Label']+(group.length>1&&group[i]?' · '+group[i].key:'');
        if(first)first.textContent=$(key).options.length>1?t.choose:t.none;
      }
      details();say(message);
    }
    function reset(){ticket++;queued=null;report=null;$('origin').hidden=true;$('note').textContent=w().note;busy=false;$('file').value='';$('confirm').checked=false;$('choices').hidden=true;say(null);buttons();}
    function options(){
      for(const kind of kinds){
        const group=sources(kind);$(kind+'-row').hidden=group.length===0;$(kind+'-2-row').hidden=group.length<2;
        group.forEach((src,i)=>{
          const track=report.tracks[kind],needMono=kind==='audio'&&!track.pairedStereo&&(report.audioOnly===true||(track.cuts?.length??0)>2||track.trackGainPpm!==undefined||track.linearDissolveSamples!==undefined||(track.cuts??[track]).some(c=>
            c.linearGainPpm!==undefined&&(c.sourceKey??'audio-1')===src.key));
          const matches=getProject().assets.filter(a=>kind==='video'?
            a.type==='video'&&!a.hasAudio&&a.rgbVideoSource?.fps===report.fps&&a.rgbVideoSource.frames===src.sourceTotal:
            a.type==='audio'&&(track.pairedStereo?
              a.aafStereoSource===true&&(a.aafStereoPcmSource?.samples??a.aafPcmSource?.samples)===src.sourceTotal&&
                (a.aafStereoPcmSource?.bits??16)===(src.sourceBits??16):
              a.aafPcmSource?.samples===src.sourceTotal&&(!needMono||a.aafMonoSource===true)));
          $(selector(kind,i)).replaceChildren(new Option(matches.length?w().choose:w().none,''),
                                              ...matches.map(a=>new Option(a.name,a.id)));
        });
      }
      $('choices').hidden=false;labels();buttons();
    }
    async function call(route,file,extra={}){
      const r=await fetch('/api/exchange/aaf/'+route,{method:'POST',headers:{
        'Content-Type':'application/octet-stream','X-Cut-Studio':'local',...extra,
      },body:file});
      const data=await r.json();if(!r.ok)throw Error(data.reason||'structure');return data;
    }
    $('open').addEventListener('click',()=>{reset();$('audio-only-gain').checked=false;id=getProject().id;$('dialog').showModal();});
    $('close').addEventListener('click',()=>$('dialog').close());
    $('dialog').addEventListener('close',reset);
    $('audio-only-gain').addEventListener('change',()=>{reset();});
    $('file').addEventListener('change',async()=>{
      const f=$('file').files?.[0],gain=$('audio-only-gain').checked;reset();if(!f)return;
      if(f.size>4*1024**2){say('limit');return;}
      const current=ticket;busy=true;buttons();say('reading');
      try{
        const data=await call('relink-check',f,gain?{'X-AAF-Audio-Only-Gain':'1'}:{});
        if(gain!== (data.audioOnlyGain===true))throw Error('structure');
        if(current!==ticket||getProject().id!==id)return;
        queued=f;report=data;options();say('ready');
      }catch(e){if(current===ticket)say(e.message);}
      finally{if(current===ticket){busy=false;buttons();}}
    });
    for(const kind of kinds)for(let i=0;i<2;i++)$(selector(kind,i)).addEventListener('change',()=>{$('confirm').checked=false;buttons();});
    $('confirm').addEventListener('change',buttons);
    $('apply').addEventListener('click',async()=>{
      if($('apply').disabled||getProject().id!==id)return;
      const current=ticket;busy=true;buttons();say('loading');
      try{
        const doc=getProject();
        const data=await call('relink-plan',queued,{
          'X-AAF-Approve':'1','X-AAF-Revision':report.revision,'X-AAF-Sources':JSON.stringify(mapping()),
          'X-AAF-Size':doc.width+'x'+doc.height,...(report.audioOnlyGain===true?{'X-AAF-Audio-Only-Gain':'1'}:{}),
        });
        if(current!==ticket||getProject().id!==id||!safeToChange())return;
        const saved=await json('/api/save',data.project);
        if(current!==ticket||getProject().id!==id)return;
        $('dialog').close();loadProject(saved.project);notify(w().done);
      }catch(e){if(current===ticket)say(e.message);}
      finally{if(current===ticket){busy=false;buttons();}}
    });
    window.addEventListener('cutstudio:language',labels);labels();buttons();
  }
  window.CutStudioAAFRelink=Object.freeze({mount});
})();
