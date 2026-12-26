window.CutStudioFixedVst3Parameter=(()=>{
  'use strict';
  const words={
    ko:{title:'선택형 VST3 gain 시험 사본',close:'닫기',note:'자체 시험 플러그인만 엄격 macOS 격리에서 실행합니다. 등록된 48 kHz 스테레오 PCM16 WAV 1~192,000프레임(최대 4초)에 0.25/0.5/0.75/1배 중 선택한 게인을 적용해 새 PCM24 WAV로 추가합니다. 외부 플러그인·실시간 호스팅은 지원하지 않아요.',
      step:'게인 선택',previous:'이전 사본 설정',fresh:'새 사본',source:'등록 원본',pick:'원본 선택',ack:'원본과 타임라인을 바꾸지 않고 사본 생성에 동의해요.',
      create:'사본 추가',unavailable:'선택형 작업기가 준비되지 않았어요. 앱은 자동 설치하지 않아요.',checking:'작업기 확인 중…',
      restored:'저장된 선택형 상태를 복원했어요. 이전 원본 샘플과 해시를 검증해요.',processing:'엄격 격리 작업기 처리 중…',done:'선택형 VST3 WAV 사본을 추가했어요.',stale:'프로젝트가 바뀌어 현재 목록에 추가하지 않았어요.'},
    en:{title:'Selectable VST3 gain test copy',close:'Close',note:'Only the app-owned synthetic plug-in runs under required macOS isolation. Makes a separate PCM24 WAV with selected 0.25/0.5/0.75/1 gain from one registered 48 kHz stereo PCM16 WAV of 1–192,000 frames (up to 4 seconds). No external or realtime hosting.',
      step:'Gain selection',previous:'Previous copy settings',fresh:'New copy',source:'Registered original',pick:'Choose source',ack:'Approve a new WAV copy without changing the original or timeline.',
      create:'Add copy',unavailable:'The optional selectable worker is not ready. The app does not install it.',checking:'Checking worker…',restored:'Saved selectable state restored. The original PCM digest will be verified.',
      processing:'Processing with required isolation…',done:'Selectable VST3 WAV copy added.',stale:'Project changed; copy was not added to the current list.'}
  };
  const $=k=>document.getElementById('fixed-vst3-parameter-'+k);
  const eligible=a=>a?.type==='audio'&&a.appleEqPcmSource?.bits===16&&Number.isInteger(a.appleEqPcmSource?.frames)&&a.appleEqPcmSource.frames>=1&&a.appleEqPcmSource.frames<=192000&&
    !['fixedVst3Gain','appleEq','appleHighpass','appleDynamics'].some(k=>Object.hasOwn(a,k))&&/\.wav$/i.test(a.name);
  function mount({api,json,notify,getProject,addAsset}){
    let enabled=false,busy=false,ticket=0,pid,previous=new Map(),status='',approvalId='';
    const w=()=>words[document.documentElement.lang==='en'?'en':'ko'];
    const tell=value=>{status=value;$('status').textContent=w()[value]??value;};
    function controls(){
      $('create').disabled=busy||!enabled||!$('source').value||!$('approved').checked||!approvalId||!['0','1','2','3'].includes($('step').value);
      $('step').disabled=!!$('previous').value||busy&&status==='processing';
      for(const key of ['source','previous','approved','close'])$(key).disabled=busy&&status==='processing';
    }
    function labels(){
      const t=w();$('open').textContent=$('heading').textContent=t.title;$('close').textContent=t.close;
      $('note').textContent=t.note;$('step-label').textContent=t.step;$('previous-label').textContent=t.previous;$('source-label').textContent=t.source;
      $('ack').textContent=t.ack;$('create').textContent=t.create;
      if($('previous').options[0])$('previous').options[0].textContent=t.fresh;
      if($('source').options[0])$('source').options[0].textContent=t.pick;
      tell(status);
    }
    $('open').addEventListener('click',async()=>{
      const p=getProject();if(!p||$('dialog').open||p.assets.length>=500)return;
      const current=++ticket;pid=p.id;enabled=false;busy=true;$('approved').checked=false;approvalId='';$('step').value='1';
      const sources=p.assets.filter(eligible),ids=new Set(sources.map(a=>a.id));
      const copies=p.assets.filter(a=>a.type==='audio'&&['cut-studio.fixed-vst3-parameter-gain-copy.v1','cut-studio.fixed-vst3-parameter-gain-segmented-copy.v2'].includes(a.fixedVst3Gain?.schema)&&ids.has(a.fixedVst3Gain.sourceId));
      previous=new Map(copies.map(a=>[a.id,a.fixedVst3Gain]));
      $('source').replaceChildren(new Option('',''),...sources.map(a=>new Option(a.name,a.id)));
      $('previous').replaceChildren(new Option('',''),...copies.map(a=>new Option(a.name,a.id)));
      labels();tell('checking');controls();$('dialog').showModal();
      try{const report=await api('/api/assets/fixed-vst3-parameter-gain');if(current===ticket&&$('dialog').open){enabled=report.available===true;tell(enabled?'':'unavailable');}}
      catch{if(current===ticket)tell('unavailable');}
      finally{if(current===ticket){busy=false;controls();}}
    });
    $('close').onclick=()=>$('dialog').close();
    $('dialog').addEventListener('cancel',e=>{if(busy&&status==='processing')e.preventDefault();});
    $('dialog').addEventListener('close',()=>{ticket++;busy=false;enabled=false;});
    $('source').onchange=()=>{$('previous').value='';$('approved').checked=false;approvalId='';tell('');controls();};
    $('previous').onchange=()=>{
      const prior=previous.get($('previous').value);$('source').value=prior?.sourceId??'';
      $('step').value=prior?String(prior.stepIndex):'1';$('approved').checked=false;approvalId='';tell(prior?'restored':'');controls();
    };
    $('step').onchange=()=>{$('approved').checked=false;approvalId='';controls();};
    $('approved').onchange=()=>{approvalId=$('approved').checked?crypto.randomUUID().replaceAll('-',''):'';controls();};
    $('create').onclick=async()=>{
      if($('create').disabled||pid!==getProject().id)return;
      const current=ticket,assetId=$('source').value,previousAssetId=$('previous').value,operationId=approvalId;
      busy=true;tell('processing');controls();
      try{
        const result=await json('/api/assets/fixed-vst3-parameter-gain',{assetId,stepIndex:Number($('step').value),approve:true,operationId,...(previousAssetId?{previousAssetId}:{})});
        if(current!==ticket)return;if(!addAsset(result.asset,pid)){tell('stale');return;}
        $('dialog').close();notify(w().done);
      }catch(e){if(current===ticket)tell(e?.message||String(e));}
      finally{if(current===ticket){busy=false;$('approved').checked=false;approvalId='';controls();}}
    };
    window.addEventListener('cutstudio:language',labels);labels();
  }
  return Object.freeze({mount});
})();
