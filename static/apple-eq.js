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
  const $=id=>document.getElementById('apple-eq-'+id);
  function mount({api,json,getProject,addAsset,notify}){
    const w=()=>strings[document.documentElement.lang==='en'?'en':'ko'];
    let enabled=false,busy=false,ticket=0,pid=null,state=null,previous=new Map();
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
      tell(state);
    }
    $('open').addEventListener('click',async()=>{
      const project=getProject();
      if($('dialog').open||!project||project.assets.length>=500)return;
      const current=++ticket;pid=project.id;enabled=false;busy=true;
      $('approved').checked=false;$('center').value='1000';$('gain').value='-6';
      const eligible=project.assets.filter(a=>{
        const pcm=a.appleEqPcmSource??{bits:16,frames:a.aafPcmSource?.samples};
        return a.type==='audio'&&!a.appleEq&&a.sourceMetadata?.audio?.[0]?.channels===2&&
               [16,24].includes(pcm.bits)&&Number.isInteger(pcm.frames)&&pcm.frames>0&&pcm.frames<=480000;
      });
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
        if(current!==ticket)return;
        enabled=result.available===true;tell(enabled?null:'missing');
      }catch{if(current===ticket)tell('missing');}
      finally{if(current===ticket){busy=false;controls();}}
    });
    $('close').addEventListener('click',()=>$('dialog').close());
    $('dialog').addEventListener('cancel',e=>{if(busy&&state==='processing')e.preventDefault();});
    $('dialog').addEventListener('close',()=>{ticket++;busy=false;enabled=false;});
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
  window.CutStudioAppleEQ=Object.freeze({mount});
})();
