(() => {
  'use strict';
  const words={
    ko:{title:'오프라인 AAF 원본 연결',note:'컷 스튜디오가 쓰는 단순 오프라인 AAF만 지원해요. 현재 미디어에서 영상·WAV 원본을 직접 선택하세요. 경로·내장 미디어는 읽지 않으며 현재 화면 크기로 새 프로젝트를 만듭니다.',
      label:'오프라인 AAF 파일',close:'닫기',apply:'새 프로젝트 만들기',ack:'두 파일이 올바른 원본임을 확인했어요. 파일의 실제 내용은 자동으로 확인하지 않습니다.',
      videoLabel:'영상 원본',audioLabel:'WAV 원본',choose:'원본 선택',none:'조건에 맞는 등록 원본이 없어요.',
      videoInfo:'영상 (프레임)',audioInfo:'오디오 (48kHz 샘플)',offset:'타임라인 시작',start:'원본 시작',length:'길이',total:'원본 전체 길이',
      reading:'파일 구조를 확인하고 있어요…',loading:'선택한 원본과 편집점을 검증하고 있어요…',ready:'원본을 두 개 모두 수동으로 선택하세요.',
      done:'AAF 컷을 새 프로젝트로 가져왔어요.',parser:'선택형 로컬 AAF 작업기가 설정되지 않았어요.',offline:'이 파일에는 지원하지 않는 구조 또는 위치 정보·내장 미디어가 있어요.',
      format:'지원하는 AAF 컨테이너를 찾지 못했어요.',structure:'AAF 구조를 안전하게 읽지 못했어요.',limit:'4 MiB 또는 작업 한도를 넘었어요.',
      selection:'등록된 원본이나 캔버스 크기를 확인하세요.',revision:'검사한 파일과 다릅니다. 파일을 다시 열어 확인하세요.',
      video:'선택한 영상의 프레임 속도나 총 프레임 수가 맞지 않아요.',audio:'선택한 WAV의 전체 샘플 수가 맞지 않아요.',
      timing:'편집점이 프로젝트 프레임에 정확히 맞지 않아요.',consent:'원본을 확인하고 동의란을 선택하세요.'},
    en:{title:'Relink offline AAF cuts',note:'Only Cut Studio’s simple offline AAF structure is supported. Choose the original video and WAV from current Media. Paths and embedded media are not opened. A new project uses the current canvas size.',
      label:'Offline AAF file',close:'Close',apply:'Create new project',ack:'I checked both originals. Matching content is not automatically verified.',
      videoLabel:'Video original',audioLabel:'WAV original',choose:'Select original',none:'No compatible registered source.',
      videoInfo:'Video (frames)',audioInfo:'Audio (48 kHz samples)',offset:'Timeline start',start:'Source start',length:'Length',total:'Full source length',
      reading:'Checking the file structure…',loading:'Checking sources and edits…',ready:'Choose both originals manually.',
      done:'AAF cuts imported as a new project.',parser:'The optional isolated AAF worker is not configured.',offline:'Unsupported structure, media locators, or embedded media.',
      format:'No supported AAF container was found.',structure:'The AAF could not be read safely.',limit:'The 4 MiB or analysis limit was reached.',
      selection:'Check registered sources and the canvas size.',revision:'This differs from the reviewed file. Select it again.',
      video:'The selected video’s frame rate or full frame count does not match.',audio:'The selected WAV’s full sample count does not match.',
      timing:'The edits do not align exactly to the native frame grid.',consent:'Check the originals and confirm first.'},
  };
  const $=id=>document.getElementById('aaf-relink-'+id);
  function mount({getProject,safeToChange,loadProject,notify,json}){
    let queued=null, report=null, id=null, ticket=0, busy=false, message=null;
    const w=()=>words[document.documentElement.lang==='en'?'en':'ko'];
    const say=k=>{message=k;$('status').textContent=k?w()[k]||w().structure:'';};
    function buttons(){
      $('apply').disabled=busy||!report||!$('video').value||!$('audio').value||!$('confirm').checked;
      $('file').disabled=busy;
      for(const key of ['video','audio','confirm'])$(key).disabled=busy;
    }
    function details(){
      const t=w();
      for(const kind of ['video','audio']){
        const k=report?.tracks[kind];
        if(!k){$(kind+'-info').textContent='';continue;}
        const cuts=k.cuts??[k];
        const positions=cuts.map((c,i)=>'['+(i+1)+'] '+[t.offset+' '+c.offset,t.start+' '+c.sourceStart,t.length+' '+c.length].join(' · '));
        $(kind+'-info').textContent=t[kind+'Info']+' ('+t.total+' '+k.sourceTotal+'): '+positions.join(' / ');
      }
    }
    function labels(){
      const t=w();$('open').textContent=$('heading').textContent=t.title;$('note').textContent=t.note;
      $('close').setAttribute('aria-label',t.close);$('label').textContent=t.label;$('apply').textContent=t.apply;
      $('video-label').textContent=t.videoLabel;$('audio-label').textContent=t.audioLabel;$('ack').textContent=t.ack;
      for(const key of ['video','audio']){const first=$(key).options[0];if(first)first.textContent=$(key).options.length>1?t.choose:t.none;}
      details();say(message);
    }
    function reset(){ticket++;queued=null;report=null;busy=false;$('file').value='';$('confirm').checked=false;$('choices').hidden=true;say(null);buttons();}
    function options(){
      for(const kind of ['video','audio']){
        const track=report.tracks[kind];
        const matches=getProject().assets.filter(a=>kind==='video'?
          a.type==='video'&&!a.hasAudio&&a.rgbVideoSource?.fps===report.fps&&a.rgbVideoSource.frames===track.sourceTotal:
          a.type==='audio'&&a.aafPcmSource?.samples===track.sourceTotal);
        $(kind).replaceChildren(new Option(matches.length?w().choose:w().none,''),...matches.map(a=>new Option(a.name,a.id)));
      }
      $('choices').hidden=false;details();buttons();
    }
    async function call(route,file,extra={}){
      const r=await fetch('/api/exchange/aaf/'+route,{method:'POST',headers:{
        'Content-Type':'application/octet-stream','X-Cut-Studio':'local',...extra,
      },body:file});
      const data=await r.json();if(!r.ok)throw Error(data.reason||'structure');return data;
    }
    $('open').addEventListener('click',()=>{reset();id=getProject().id;$('dialog').showModal();});
    $('close').addEventListener('click',()=>$('dialog').close());
    $('dialog').addEventListener('close',reset);
    $('file').addEventListener('change',async()=>{
      const f=$('file').files?.[0];reset();if(!f)return;
      if(f.size>4*1024**2){say('limit');return;}
      const current=ticket;busy=true;buttons();say('reading');
      try{
        const data=await call('relink-check',f);
        if(current!==ticket||getProject().id!==id)return;
        queued=f;report=data;options();say('ready');
      }catch(e){if(current===ticket)say(e.message);}
      finally{if(current===ticket){busy=false;buttons();}}
    });
    for(const kind of ['video','audio'])$(kind).addEventListener('change',()=>{$('confirm').checked=false;buttons();});
    $('confirm').addEventListener('change',buttons);
    $('apply').addEventListener('click',async()=>{
      if($('apply').disabled||getProject().id!==id)return;
      const current=ticket;busy=true;buttons();say('loading');
      try{
        const doc=getProject();
        const data=await call('relink-plan',queued,{
          'X-AAF-Approve':'1','X-AAF-Revision':report.revision,'X-AAF-Video':$('video').value,'X-AAF-Audio':$('audio').value,
          'X-AAF-Size':doc.width+'x'+doc.height,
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
