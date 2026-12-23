(() => {
  'use strict';
  const strings={
    ko:{title:'Apple EQ WAV 사본',close:'닫기',source:'등록 원본',gain:'게인',center:'중심 주파수',
      previous:'이전 사본의 설정',fresh:'새 설정',fromRecipe:'저장한 설정을 불러왔어요. 가공된 사본이 아닌 등록 원본을 다시 보정해요.',
      fromLegacy:'이전 버전의 설정이에요. 등록 원본은 연결되지만 처음 처리한 샘플과 같은지는 확인할 수 없어요.',
      note:'옵션 작업기가 준비된 Apple Silicon Mac에서만 사용할 수 있어요. 10초 이하 48 kHz 16·24비트 스테레오 WAV의 250/1000/4000 Hz 중 한 대역을 보정해 새 24비트 WAV로 복사합니다.',
      ack:'원본이나 타임라인을 바꾸지 않고 새 WAV 사본을 추가하는 데 동의해요.',
      create:'사본 추가',missing:'선택형 Apple EQ 작업기가 준비되지 않았어요. 브라우저에서 설치하지 않아요.',
      none:'조건에 맞는 등록 WAV가 없어요.',pick:'원본을 선택하세요.',checking:'작업기를 확인하고 있어요…',
      processing:'선택한 WAV를 처리하고 있어요…',added:'Apple EQ WAV 사본을 미디어에 추가했어요.',
      stale:'프로젝트가 달라져 사본을 현재 미디어 목록에 추가하지 않았어요.'},
    en:{title:'Apple EQ WAV copy',close:'Close',source:'Registered source',gain:'Gain',center:'Center frequency',
      previous:'Settings from an earlier copy',fresh:'New settings',fromRecipe:'Loaded the saved settings. This processes the registered original, not the derived copy.',
      fromLegacy:'These are older settings. The original is linked, but the previous input samples cannot be verified.',
      note:'Requires an optional helper on Apple Silicon. Adjust one 250/1000/4000 Hz band of a 48 kHz stereo PCM16 or PCM24 WAV up to 10 seconds and make a 24-bit copy.',
      ack:'Make a new WAV copy without changing the original or timeline.',
      create:'Add copy',missing:'The optional Apple EQ helper is not ready. The browser does not install it.',
      none:'No compatible registered WAV.',pick:'Choose the source.',checking:'Checking the helper…',
      processing:'Processing the selected WAV…',added:'The Apple EQ WAV copy was added.',
      stale:'The project changed, so the copy was not added to this media list.'},
  };
  const eligibleOriginal=a=>{
    const pcm=a.appleEqPcmSource??{bits:16,frames:a.aafPcmSource?.samples};
    return a.type==='audio'&&a.appleEq==null&&a.appleHighpass==null&&a.appleDynamics==null&&a.sourceMetadata?.audio?.[0]?.channels===2&&
           [16,24].includes(pcm.bits)&&Number.isInteger(pcm.frames)&&pcm.frames>0&&pcm.frames<=480000;
  };
  function showCapability(node,cap,sourceCount){
    node.replaceChildren();
    if(!cap){for(const key of ['registration','isolation','available','sourceCount'])delete node.dataset[key];return;}
    const en=document.documentElement.lang==='en';
    node.dataset.registration=cap.registration;
    node.dataset.isolation=cap.isolationPolicy;
    node.dataset.available=String(cap.available);
    node.dataset.sourceCount=String(sourceCount);
    node.textContent=en?
      'Fixed Apple worker: '+cap.registration+' · isolation: '+cap.isolationPolicy+' · eligible source metadata: '+sourceCount+' · runtime not tested.':
      '고정 Apple 작업기: '+({missing:'없음',rejected:'검증 실패',verified:'등록 확인'}[cap.registration]||'확인 불가')+
      ' · 격리: '+({invalid:'잘못된 설정','legacy-required':'OS 제한 필수','process-only':'개별 프로세스'}[cap.isolationPolicy]||'확인 불가')+
      ' · 조건에 맞는 원본 메타데이터 '+sourceCount+'개 · 실행 미검증.';
  }
  const $=id=>document.getElementById('apple-eq-'+id);
  function mount({api,json,getProject,addAsset,notify}){
    mountWavFilter({api,json,getProject,addAsset,notify});
    mountWavFilter({api,json,getProject,addAsset,notify},true);
    const w=()=>strings[document.documentElement.lang==='en'?'en':'ko'];
    let enabled=false,busy=false,ticket=0,pid=null,state=null,previous=new Map(),capability=null,sourceCount=0;
    function tell(value){state=value;$('status').textContent=w()[value]??value??'';}
    function controls(){
      $('create').disabled=busy||!enabled||!$('source').value||!$('approved').checked;
      for(const key of ['previous','source','center','gain','approved','close'])$(key).disabled=busy&&state==='processing';
    }
    function labels(){
      const t=w();
      $('open').textContent=$('heading').textContent=t.title;$('close').textContent=t.close;
      $('previous-label').textContent=t.previous;
      if($('previous').options[0])$('previous').options[0].textContent=t.fresh;
      $('source-label').textContent=t.source;$('center-label').textContent=t.center;$('gain-label').textContent=t.gain;$('note').textContent=t.note;
      $('ack').textContent=t.ack;$('create').textContent=t.create;
      if($('source').options[0])$('source').options[0].textContent=$('source').options.length>1?t.pick:t.none;
      tell(state);showCapability($('capability'),capability,sourceCount);
    }
    $('open').addEventListener('click',async()=>{
      const project=getProject();
      if($('dialog').open||!project||project.assets.length>=500)return;
      const current=++ticket;pid=project.id;enabled=false;busy=true;
      $('approved').checked=false;$('center').value='1000';$('gain').value='-6';
      const eligible=project.assets.filter(eligibleOriginal);capability=null;sourceCount=eligible.length;
      $('source').replaceChildren(new Option('', ''),...eligible.map(a=>new Option(a.name,a.id)));
      const originals=new Set(eligible.map(a=>a.id));
      const reuse=project.assets.filter(a=>{
        const r=a.appleEq;
        return a.type==='audio'&&r&&r.sourceId!==a.id&&originals.has(r.sourceId)&&[-6,6].includes(r.gainDb)&&
               (r.recipeVersion===2?[250,1000,4000].includes(r.centerHz):r.recipeVersion===undefined&&r.centerHz===1000)&&
               r.bandwidthOctaves===.5&&Number.isInteger(r.frames);
      });
      previous=new Map(reuse.map(a=>[a.id,a.appleEq]));
      $('previous').replaceChildren(new Option('',''),...reuse.map(a=>new Option(a.name,a.id)));

      labels();tell('checking');controls();$('dialog').showModal();
      try{
        const result=await api('/api/assets/apple-eq');
        if(current!==ticket||!$('dialog').open)return;
        capability=result;showCapability($('capability'),capability,sourceCount);
        enabled=result.available===true;tell(enabled?null:'missing');
      }catch{if(current===ticket)tell('missing');}
      finally{if(current===ticket){busy=false;controls();}}
    });
    $('close').addEventListener('click',()=>$('dialog').close());
    $('dialog').addEventListener('cancel',e=>{if(busy&&state==='processing')e.preventDefault();});
    $('dialog').addEventListener('close',()=>{if(!$('dialog').open){ticket++;busy=false;enabled=false;}});
    $('approved').addEventListener('change',controls);
    $('previous').addEventListener('change',()=>{
      const saved=previous.get($('previous').value);
      if(saved){
        $('source').value=saved.sourceId;
        $('gain').value=String(saved.gainDb);$('center').value=String(saved.centerHz);
        tell(saved.inputPcmSha256?'fromRecipe':'fromLegacy');
      }else{
        $('source').value='';$('center').value='1000';$('gain').value='-6';tell(null);
      }
      $('approved').checked=false;controls();
    });
    $('source').addEventListener('change',()=>{
      if($('previous').value){$('previous').value='';tell(null);}
      $('approved').checked=false;controls();
    });
    for(const k of ['gain','center'])$(k).addEventListener('change',()=>{$('approved').checked=false;controls();});
    $('create').addEventListener('click',async()=>{
      if($('create').disabled||pid!==getProject().id)return;
      const current=ticket,assetId=$('source').value,gainDb=Number($('gain').value),centerHz=Number($('center').value),previousAssetId=$('previous').value;
      busy=true;tell('processing');controls();
      try{
        const result=await json('/api/assets/apple-eq',{assetId,gainDb,centerHz,approve:true,...(previousAssetId?{previousAssetId}:{})});
        if(current!==ticket)return;
        if(!addAsset(result.asset,pid)){tell('stale');return;}
        $('dialog').close();notify(w().added);
      }catch(e){if(current===ticket)tell(e?.message||String(e));}
      finally{if(current===ticket){busy=false;$('approved').checked=false;controls();}}
    });
    window.addEventListener('cutstudio:language',labels);labels();
  }
  function mountWavFilter({api,json,getProject,addAsset,notify},dynamics=false){
    const prefix=dynamics?'apple-dynamics':'apple-highpass';
    const field=dynamics?'thresholdDb':'cutoffHz';
    const key=dynamics?'appleDynamics':'appleHighpass';
    const initial=dynamics?-25:120;
    const dwords={
      en:{title:'Apple compressor WAV copy',note:'Offline Apple DynamicsProcessor. Threshold only; 5 dB headroom, 1 ms attack, 50 ms release, no makeup gain. Generates a separate PCM24 copy of a registered 48 kHz stereo WAV up to 10 seconds.',cutoff:'Threshold',previous:'Earlier compressor copy',fromRecipe:'Loaded the saved threshold; original PCM will be verified.',work:'Compressing the selected WAV…',done:'Apple compressor WAV copy added.',missing:'The optional Apple compressor helper is unavailable.'},
      ko:{title:'Apple 컴프레서 WAV 사본',note:'Apple DynamicsProcessor를 오프라인에서 실행해요. 임계값만 선택하며 헤드룸 5 dB, 어택 1 ms, 릴리스 50 ms, 메이크업 게인 0 dB로 고정돼요. 10초 이하 48 kHz 스테레오 WAV의 별도 PCM24 사본을 만들어요.',cutoff:'임계값',previous:'이전 컴프레서 사본',fromRecipe:'저장된 임계값을 불러왔어요. 처리 전에 원본 샘플이 같은지 확인해요.',work:'선택한 WAV 압축 중…',done:'Apple 컴프레서 WAV 사본을 추가했어요.',missing:'선택형 Apple 컴프레서 작업기를 사용할 수 없어요.'}
    };
    const h=id=>document.getElementById(prefix+'-'+id);
    const commonWords=()=>document.documentElement.lang==='en'?{
      title:'Apple high-pass WAV copy',note:'Optional Apple AUHiPass helper on Apple Silicon. Attenuates low frequencies for the selected cutoff; resonance is fixed at 0 dB. Copies registered 48 kHz stereo PCM16 or PCM24 WAV up to 10 seconds to a new PCM24 asset.',
      close:'Close',source:'Registered WAV original',cutoff:'Cutoff',previous:'Earlier high-pass copy',fresh:'New settings',fromRecipe:'Loaded the saved cutoff. The original PCM is checked before running the helper.',ack:'Make a new WAV copy without changing the original or timeline.',
      create:'Add copy',pick:'Choose source',check:'Checking helper…',missing:'The optional Apple high-pass helper is unavailable.',
      work:'Filtering the selected WAV…',done:'Apple high-pass WAV copy added.',changed:'The project changed; the copy was not added to this media list.',
    }:{
      title:'Apple 하이패스 WAV 사본',note:'Apple Silicon용 선택형 AUHiPass 작업기예요. 선택한 차단 주파수에 맞춰 저음을 줄여요. 공명 설정은 0 dB로 고정돼요. 10초 이하 48 kHz 16·24비트 스테레오 WAV 원본에서 새 PCM24 사본을 만들어요.',
      close:'닫기',source:'등록된 WAV 원본',cutoff:'차단 주파수',previous:'이전 하이패스 사본',fresh:'새 설정',fromRecipe:'이전 차단 주파수를 불러왔어요. 처리 전에 등록 원본 샘플이 같은지 확인해요.',ack:'원본 또는 타임라인을 변경하지 않고 WAV 사본을 만드는 데 동의해요.',
      create:'사본 추가',pick:'원본 선택',check:'작업기 확인 중…',missing:'선택형 Apple 하이패스 작업기를 사용할 수 없어요.',
      work:'선택한 WAV 필터 처리 중…',done:'Apple 하이패스 WAV 사본을 추가했어요.',changed:'프로젝트가 달라져 사본을 현재 미디어 목록에 추가하지 않았어요.',
    };
    const words=()=>({...commonWords(),...(dynamics?dwords[document.documentElement.lang==='en'?'en':'ko']:{})});
    let ticket=0,busy=false,ready=false,pid=null,status='',previous=new Map(),capability=null,sourceCount=0;
    function labels(){
      const w=words();
      h('open').textContent=h('heading').textContent=w.title;
      h('close').textContent=w.close;h('source-label').textContent=w.source;h('cutoff-label').textContent=w.cutoff;
      h('note').textContent=w.note;h('ack').textContent=w.ack;h('create').textContent=w.create;
      h('previous-label').textContent=w.previous;if(h('previous').options[0])h('previous').options[0].textContent=w.fresh;
      if(h('source').options[0])h('source').options[0].textContent=w.pick;
      h('status').textContent=w[status]??status;showCapability(h('capability'),capability,sourceCount);
    }
    function controls(){
      h('create').disabled=!ready||busy||!h('source').value||!h('approved').checked;
      for(const key of ['close','previous','source','cutoff','approved'])h(key).disabled=busy&&status==='work';
      labels();
    }
    h('open').addEventListener('click',async()=>{
      const project=getProject();
      if(h('dialog').open||!project||project.assets.length>=500)return;
      const current=++ticket;pid=project.id;ready=false;busy=true;status='check';
      h('approved').checked=false;h('cutoff').value=String(initial);
      const originals=project.assets.filter(eligibleOriginal), ids=new Set(originals.map(a=>a.id));capability=null;sourceCount=originals.length;
      h('source').replaceChildren(new Option('',''),...originals.map(a=>new Option(a.name,a.id)));
      const prior=project.assets.filter(a=>{
        const recipe=a[key];
        return a.type==='audio'&&recipe?.unit===(dynamics?'aufx/dcmp/appl':'aufx/hpas/appl')&&
          ids.has(recipe.sourceId)&&recipe.recipeVersion===1&&
          (dynamics?[-15,-25,-35].includes(recipe.thresholdDb):recipe.resonanceDb===0&&[80,120,250].includes(recipe.cutoffHz));
      });
      previous=new Map(prior.map(a=>[a.id,a[key]]));
      h('previous').replaceChildren(new Option('',''),...prior.map(a=>new Option(a.name,a.id)));
      controls();h('dialog').showModal();
      try{
        const res=await api('/api/assets/'+prefix);
        if(current===ticket&&h('dialog').open){capability=res;ready=res.available===true;status=ready?'':'missing';}
      }catch{if(current===ticket)status='missing';}
      finally{if(current===ticket){busy=false;controls();}}
    });
    h('close').addEventListener('click',()=>h('dialog').close());
    h('dialog').addEventListener('cancel',ev=>{if(busy&&status==='work')ev.preventDefault();});
    h('dialog').addEventListener('close',()=>{if(!h('dialog').open){ticket++;busy=false;ready=false;}});
    h('previous').addEventListener('change',()=>{
      const prior=previous.get(h('previous').value);
      h('source').value=prior?.sourceId??'';
      h('cutoff').value=String(prior?.[field]??initial);
      h('approved').checked=false;status=prior?'fromRecipe':'';controls();
    });
    h('source').addEventListener('change',()=>{
      h('previous').value='';h('approved').checked=false;if(ready)status='';controls();
    });
    h('cutoff').addEventListener('change',()=>{h('approved').checked=false;controls();});
    h('approved').addEventListener('change',controls);
    h('create').addEventListener('click',async()=>{
      if(h('create').disabled||pid!==getProject().id)return;
      const current=ticket;busy=true;status='work';controls();
      try{
        const previousAssetId=h('previous').value;
        const {asset}=await json('/api/assets/'+prefix,{assetId:h('source').value,[field]:Number(h('cutoff').value),approve:true,
          ...(previousAssetId?{previousAssetId}:{})});
        if(current!==ticket||pid!==getProject().id||!addAsset(asset,pid)){notify(words().changed);return;}
        h('dialog').close();notify(words().done);
      }catch(e){if(current===ticket)status=e.message;}
      finally{if(current===ticket){busy=false;controls();}}
    });
    window.addEventListener('cutstudio:language',labels);labels();
  }
  window.CutStudioAppleEQ=Object.freeze({mount});
})();
