(() => {
  'use strict';
  const words={
    ko:{title:'영상 인코딩 가속',auto:'자동',preferHardware:'하드웨어 우선',off:'끔 (소프트웨어)',
      scope:'이 설정은 영상 내보내기의 인코더만 바꿉니다. 미리보기·디코딩·합성은 그대로입니다.',
      rule:'하드웨어 경로는 이 앱에서 HEVC만 지원해요. 실행 중 실패해도 다른 인코더나 형식으로 자동 재시도하지 않습니다.',
      softwareOnly:'이 앱에서 선택한 형식에 연결된 하드웨어 인코딩 경로가 없어요. 기존 소프트웨어 인코더를 사용합니다.',
      offSoftware:'같은 HEVC MP4 형식을 소프트웨어로 인코딩합니다. 속도, 화질, 파일 크기는 하드웨어 결과와 다를 수 있어요.',
      autoSoftware:'FFmpeg 빌드에 VideoToolbox HEVC가 없어서, 같은 HEVC MP4 형식을 소프트웨어로 인코딩합니다.',
      videoToolbox:'VideoToolbox HEVC로 인코딩합니다. 소프트웨어 대체는 허용하지 않아요.',
      unverifiedHardware:'FFmpeg 빌드 목록을 확인하지 못했어요. 기존 VideoToolbox HEVC만 시도합니다.',
      hardwareUnavailable:'이 FFmpeg에 HEVC 하드웨어 인코더가 없어요. 자동 또는 끔을 선택하세요.',
      softwareUnavailable:'이 FFmpeg에 소프트웨어 HEVC 인코더가 없어요.',
      softwareUnverified:'소프트웨어 HEVC 인코더를 확인하지 못해 내보내지 않았어요.',
      noHevcPath:'이 FFmpeg에 확인된 HEVC 인코더가 없어요.',formatEncoderMissing:'이 FFmpeg에 선택한 영상 형식의 인코더가 없어요.',
      pending:'예상 인코더를 확인하고 있어요.',unknown:'예상 경로를 확인하지 못했어요. 내보내기를 시작할 때 다시 검사합니다.',
      software:'소프트웨어',hardware:'VideoToolbox 하드웨어',hevcInfo:'8비트 4:2:0 · 알파 없음. 인코더는 아래 설정을 따릅니다.'},
    en:{title:'Video encoding acceleration',auto:'Auto',preferHardware:'Prefer hardware',off:'Off (software)',
      scope:'This affects the video encoder used for export, not preview, decoding, or compositing.',
      rule:'This editor has a hardware path for HEVC only. A failed encode is never automatically retried with another encoder or format.',
      softwareOnly:'This editor has no hardware path for this format. It uses the existing software encoder.',
      offSoftware:'The same HEVC MP4 format uses software encoding. Speed, picture quality, and file size may differ from the hardware output.',
      autoSoftware:'VideoToolbox HEVC is absent from this FFmpeg build. The same HEVC MP4 format uses software encoding.',
      videoToolbox:'HEVC uses VideoToolbox, with software fallback disallowed.',
      unverifiedHardware:'The FFmpeg build listing could not be verified. Only the existing VideoToolbox HEVC path will be attempted.',
      hardwareUnavailable:'This FFmpeg has no HEVC hardware encoder. Choose Auto or Off.',
      softwareUnavailable:'This FFmpeg has no software HEVC encoder.',
      softwareUnverified:'Software HEVC could not be verified. The export did not start.',
      noHevcPath:'No HEVC encoder was found in this FFmpeg build.',formatEncoderMissing:'This FFmpeg does not contain the selected format’s video encoder.',
      pending:'Checking the expected encoder…',unknown:'The expected path could not be checked. It will be validated before export.',
      software:'Software',hardware:'VideoToolbox hardware',hevcInfo:'8-bit 4:2:0 · no alpha. The encoder follows the setting below.'}
  };
  const word=()=>words[document.documentElement.lang==='en'?'en':'ko'];
  const options=['auto','preferHardware','off'],storage='cutStudioEncodeAccelerationV1';
  const n=(tag)=>document.createElement(tag);
  function routeLabel(route){
    if(!route?.encoder)return '';
    const w=word();
    const path=route.path==='software'?w.software:route.path==='videotoolbox-nosw'?w.hardware:null;
    return path?path+' ('+route.encoder+')':route.encoder;
  }
  function mount(form,dialog){
    if(!form||!dialog)return null;
    let policy='auto',generation=0,plan=null,checking=false;
    try{const v=localStorage.getItem(storage);if(options.includes(v))policy=v;}catch{}
    const group=n('div');group.id='video-encode-policy';
    const label=n('label'),select=n('select'),scope=n('p'),rule=n('p'),status=n('p');
    label.htmlFor=select.id='export-encode-acceleration';
    select.name='encodeAcceleration';select.setAttribute('aria-describedby','encode-policy-scope encode-policy-rule export-encode-route');
    scope.id='encode-policy-scope';rule.id='encode-policy-rule';status.id='export-encode-route';status.setAttribute('role','status');
    for(const key of options){const o=n('option');o.value=key;select.append(o);}
    const apply=form.querySelector('button[type=submit]');
    form.querySelector('.form-actions')?.before(group);
    group.append(label,select,scope,rule,status);
    function redraw(){
      const w=word();label.textContent=w.title;scope.textContent=w.scope;rule.textContent=w.rule;
      for(const opt of select.options)opt.textContent=w[opt.value];
      const prof=form.querySelector('input[value=hevc] + span small');
      if(prof)prof.textContent=w.hevcInfo;
      const blocked=plan?.allowed===false;
      status.textContent=(checking?w.pending:plan?w[plan.errorCode||plan.reason]||w.unknown:w.unknown)
        +(!checking&&plan?.encoder?' '+routeLabel(plan):'');
      status.classList.toggle('encode-denied',blocked);
      if(apply)apply.disabled=blocked;
    }
    async function preview(){
      const serial=++generation,format=form.elements.format.value;
      const q=new URLSearchParams({format,policy:select.value});
      checking=true;plan=null;redraw();
      try{
        const r=await fetch('/api/encode-policy?'+q,{signal:AbortSignal.timeout(5000)});
        if(!r.ok)throw Error();
        const response=await r.json();
        if(serial===generation)plan=response;
      }catch{}finally{if(serial===generation){checking=false;redraw();}}
    }
    form.addEventListener('change',e=>{if(e.target===select||e.target.name==='format')void preview();});
    new MutationObserver(redraw).observe(document.documentElement,{attributeFilter:['lang']});
    function open(){
      select.value=policy;
      void preview();
    }
    function commit(){
      if(plan?.allowed===false)return false;
      if(options.includes(select.value))policy=select.value;
      try{localStorage.setItem(storage,policy);}catch{}
      return true;
    }
    redraw();
    return {open,commit,active:()=>policy};
  }
  window.CutStudioEncodePolicy=Object.freeze({mount,routeLabel});
})();
