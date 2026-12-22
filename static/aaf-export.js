(() => {
  'use strict';
  const words={
    ko:{title:'오프라인 AAF 컷 내보내기',close:'닫기',save:'AAF 받기',
      note:'검증된 무음 원본 영상 컷 하나와 48kHz PCM16 WAV 컷 하나만 지원해요. 24/25/30fps의 컷 시각, 원본 범위와 앞뒤 여유만 저장해요. 효과·전환·음량 조절은 허용하지 않아요.',
      ack:'파일 경로와 미디어 데이터가 없으며, 대상 편집기에서 원본을 수동으로 연결해야 한다는 점을 확인했어요.',
      busy:'로컬에서 AAF를 만들고 있어요…',done:'오프라인 AAF를 저장했어요. 원본 미디어는 자동 연결되지 않아요.',
      consent:'경로 없는 오프라인 파일에 동의해야 내보낼 수 있어요.',
      unsupported:'지원하지 않는 효과·음량·레이어·마커 또는 범위가 있어요. 어떤 내용도 생략하여 저장하지 않았어요.',
      scope:'24/25/30fps의 일반 영상 하나와 별도 오디오 하나만 지원해요.',
      audio:'단일 48kHz PCM16 WAV를 가져온 뒤 별도 오디오 컷을 사용하세요.',
      video:'같은 FPS의 검증된 짧은 BT.709 H.264 무음 영상을 사용하세요.',
      timing:'편집 경계가 원본 범위를 넘거나 프레임과 오디오 샘플의 시각이 정확히 맞지 않아요.',
      parser:'별도의 로컬 AAF 작업기가 설정되지 않았거나 실행하지 못했어요. 자동 설치하지 않습니다.',
      limit:'다른 AAF 작업이 실행 중이거나 시간 한도를 넘었어요.',structure:'AAF 파일을 만들지 못했어요.',
    },
    en:{title:'Export offline AAF cuts',close:'Close',save:'Download AAF',
      note:'Supports one verified silent video cut and one 48 kHz PCM16 WAV cut. At 24/25/30 fps it records cut timing, source extent and available handles only. Effects, transitions, and gain are not accepted.',
      ack:'I understand this file has no paths or media data and that originals must be relinked manually in the destination editor.',
      busy:'Writing the AAF locally…',done:'Offline AAF downloaded. The original media is not linked automatically.',
      consent:'Confirm that the offline file will contain no paths.',
      unsupported:'Unsupported effects, gain, layers, markers or range. No settings were silently dropped.',
      scope:'Supports exactly one ordinary video and one separate audio cut at 24/25/30 fps.',
      audio:'Import a single 48 kHz PCM16 WAV and use it as a separate audio cut.',
      video:'Use a verified short silent BT.709 H.264 clip with the same frame rate.',
      timing:'An edit exceeds the source or does not align precisely to the frame and audio sample timing.',
      parser:'The isolated local AAF worker is unavailable or not configured. Nothing is installed automatically.',
      limit:'Another AAF job is running or the time limit was reached.',structure:'The AAF could not be created.',
    },
  };
  const $=id=>document.getElementById('aaf-export-'+id);
  function mount(getProject){
    const w=()=>words[document.documentElement.lang==='en'?'en':'ko'];
    let ticket=0,msg=null;
    function tell(m){msg=m;$('status').textContent=m?w()[m]||w().structure:'';}
    function labels(){
      $('open').textContent=$('heading').textContent=w().title;
      $('note').textContent=w().note;$('ack').textContent=w().ack;
      $('save').textContent=w().save;$('close').setAttribute('aria-label',w().close);tell(msg);
    }
    $('open').addEventListener('click',()=>{
      ticket++;$('approved').checked=false;$('save').disabled=true;tell(null);$('dialog').showModal();
    });
    $('close').addEventListener('click',()=>$('dialog').close());
    $('dialog').addEventListener('close',()=>ticket++);
    $('approved').addEventListener('change',()=>$('save').disabled=!$('approved').checked);
    $('save').addEventListener('click',async()=>{
      if(!$('approved').checked||$('save').disabled)return;
      const current=++ticket;
      $('save').disabled=true;$('approved').disabled=true;tell('busy');
      try{
        const response=await fetch('/api/exchange/aaf/export-offline',{method:'POST',headers:{
          'X-Cut-Studio':'local','Content-Type':'application/json',
        },body:JSON.stringify({project:getProject(),acknowledgeOffline:true})});
        if(!response.ok){const data=await response.json();if(current===ticket)tell(data.reason||'structure');return;}
        const body=await response.blob();if(current!==ticket)return;
        const u=URL.createObjectURL(body),link=document.createElement('a');
        link.href=u;link.download='cut-studio-offline-cuts.aaf';link.click();setTimeout(()=>URL.revokeObjectURL(u),3000);
        tell('done');
      }catch{if(current===ticket)tell('structure');}
      finally{if(current===ticket){$('approved').disabled=false;$('save').disabled=!$('approved').checked;}}
    });
    $('dialog').addEventListener('close',()=>$('approved').disabled=false);
    window.addEventListener('cutstudio:language',labels);labels();
  }
  window.CutStudioAAFExport=Object.freeze({mount});
})();
