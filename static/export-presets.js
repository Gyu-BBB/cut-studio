(() => {
  'use strict';
  const kind='cut-studio-export-preset', key='cut-studio-export-presets-v1', limit=40, maxBytes=8192;
  const formats=['mp4','hevc','prores422','prores4444Alpha'];
  const policies=['auto','preferHardware','off','h264Hardware'];
  const words={
    ko:{heading:'내보내기 프리셋',hint:'영상 형식, 출력 해상도와 FPS, 인코더, 지원 비트레이트와 음량을 저장합니다.',name:'프리셋 이름',choose:'저장된 프리셋 선택',save:'현재 설정 저장',load:'불러오기',remove:'삭제',download:'프리셋 파일 받기',import:'프리셋 파일 열기',saved:'프리셋을 저장했어요.',loaded:'설정을 불러왔어요. 적용 버튼을 눌러 사용하세요.',deleted:'프리셋을 삭제했어요.',duplicate:'같은 이름의 프리셋이 있어요. 다른 이름을 사용하세요.',nameError:'이름은 제어 문자 없이 1~64자로 입력하세요.',limit:'프리셋은 최대 40개까지 저장할 수 있어요.',storage:'이 브라우저에 프리셋을 저장할 수 없어요. 파일로 받을 수 있습니다.',invalid:'유효한 컷 스튜디오 프리셋 파일이 아니에요.',unsupported:'지원하지 않는 프리셋 버전이나 옵션이 있어요. 설정을 변경하지 않았어요.',epr:'Adobe .epr 파일은 지원하지 않아요. 옵션을 임의로 바꾸지 않았어요.',large:'프리셋 파일은 8KB 이하여야 해요.'},
    en:{heading:'Export presets',hint:'Save the format, resolution, frame rate, encoder, supported bitrates and loudness.',name:'Preset name',choose:'Choose a saved preset',save:'Save current settings',load:'Load',remove:'Delete',download:'Download preset file',import:'Open preset file',saved:'Preset saved.',loaded:'Settings loaded. Use Apply to activate them.',deleted:'Preset deleted.',duplicate:'A preset with this name already exists. Choose another name.',nameError:'Use 1–64 characters without control characters.',limit:'You can save up to 40 presets.',storage:'Browser storage is unavailable. You can still download a file.',invalid:'This is not a valid Cut Studio preset file.',unsupported:'Unsupported preset version or option. Settings were not changed.',epr:'Adobe .epr files are not supported. Settings were not changed.',large:'Preset files must be 8 KB or smaller.'}
  };
  const fail=(code)=>{throw new Error(code);};
  const bitrates=[96,128,192,256,320],targets=[-24,-23,-16,-14],peaks=[-1,-2,-3];
  const frameRates=[24,25,30,50,60,"24000/1001","30000/1001","60000/1001"];
  const dimensions=['1280x720','720x1280','720x720','1920x1080','1080x1920','1080x1080','3840x2160','2160x3840'];
  const expandedKeys=['format','encodeAcceleration','videoBitrateKbps','audioBitrateKbps','loudnessTarget','loudnessPeak'];
  function preset(name,format,encodeAcceleration,extra=null){
    if(typeof name!=='string'||name.trim().length<1||name.trim().length>64||/[\u0000-\u001f\u007f]/u.test(name))fail('nameError');
    if(!formats.includes(format)||!policies.includes(encodeAcceleration)||(encodeAcceleration==='h264Hardware'&&format!=='mp4'))fail('unsupported');
    if(!extra)return {kind,version:1,name:name.trim(),settings:{format,encodeAcceleration}};
    const {videoBitrateKbps:v,audioBitrateKbps:a,loudnessTarget:t,loudnessPeak:p,outputFps:fps,outputSize:size}=extra;
    if(fps!==undefined&&!(size!==undefined&&fps===null)&&!frameRates.includes(fps))fail('unsupported');
    if(typeof fps==='string'&&format!=='mp4')fail('unsupported');
    if(size!==undefined&&!dimensions.includes(size))fail('unsupported');
    if(v!==null&&(format!=='mp4'||!Number.isInteger(v)||v<500||v>80000))fail('unsupported');
    if(a!==null&&(!['mp4','hevc'].includes(format)||!bitrates.includes(a)))fail('unsupported');
    if(t===null?p!==null:!targets.includes(t)||!peaks.includes(p))fail('unsupported');
    if(encodeAcceleration==='h264Hardware'&&((fps!==undefined&&fps!==null&&fps!==30)||(size!==undefined&&!['1280x720','1920x1080'].includes(size))||t!==null))fail('unsupported');
    const settings={format,encodeAcceleration,videoBitrateKbps:v,audioBitrateKbps:a,loudnessTarget:t,loudnessPeak:p};
    if(fps!==undefined||size!==undefined)settings.outputFps=fps??null;
    if(size!==undefined)settings.outputSize=size;
    return {kind,version:size!==undefined?4:fps===undefined?2:3,name:name.trim(),settings};
  }
  function exact(value,keys){
    return value&&typeof value==='object'&&!Array.isArray(value)&&Object.keys(value).length===keys.length&&keys.every(k=>Object.hasOwn(value,k));
  }
  function validate(input){
    if(input?.kind!==kind)fail('invalid');
    if(!exact(input,['kind','version','name','settings']))fail('unsupported');
    const settings=input.settings;
    if(input.version===1&&exact(settings,['format','encodeAcceleration']))return preset(input.name,settings.format,settings.encodeAcceleration);
    if(input.version===2&&exact(settings,expandedKeys))return preset(input.name,settings.format,settings.encodeAcceleration,settings);
    if(input.version===3&&exact(settings,[...expandedKeys,'outputFps']))return preset(input.name,settings.format,settings.encodeAcceleration,settings);
    if(input.version===4&&exact(settings,[...expandedKeys,'outputFps','outputSize']))return preset(input.name,settings.format,settings.encodeAcceleration,settings);
    fail('unsupported');
  }
  function mount(form,dialog){
    const details=form.querySelector('#export-presets');
    if(!details)return null;
    const get=id=>details.querySelector('#export-preset-'+id);
    const select=get('list'),name=get('name'),file=get('file'),status=get('status');
    const language=()=>words[document.documentElement.lang==='en'?'en':'ko'];
    let stored=[], last='', opening=0, importSequence=0;
    try{
      const parsed=JSON.parse(localStorage.getItem(key)||'[]');
      if(Array.isArray(parsed)&&parsed.length<=limit)stored=parsed.map(validate);
    }catch{}
    function message(code){last=code;status.textContent=code?language()[code]:'';}
    function redraw(){
      const w=language();
      for(const e of details.querySelectorAll('[data-export-word]'))e.textContent=w[e.dataset.exportWord];
      message(last);
      select.options[0].textContent=w.choose;
    }
    function list(index=''){
      const blank=new Option(language().choose,'');
      select.replaceChildren(blank,...stored.map((p,i)=>new Option(p.name,String(i))));
      select.value=index;
      selection();
    }
    function selection(){get('load').disabled=get('remove').disabled=select.value==='';}
    function current(){
      const {format,encodeAcceleration,videoBitrateKbps,audioBitrateKbps,loudness,truePeak,outputFps,outputSize}=form.elements;
      if(!videoBitrateKbps.disabled&&!videoBitrateKbps.validity.valid)fail('unsupported');
      const v=videoBitrateKbps.disabled||!videoBitrateKbps.value?null:videoBitrateKbps.valueAsNumber;
      const a=audioBitrateKbps.disabled||!audioBitrateKbps.value?null:Number(audioBitrateKbps.value);
      const t=loudness.value?Number(loudness.value):null;
      const p=t===null?null:Number(truePeak.value);
      const fps=outputFps.value?(outputFps.value.includes('/')?outputFps.value:Number(outputFps.value)):undefined;
      const size=outputSize.value||undefined;
      return preset(name.value,format.value,encodeAcceleration.value,v===null&&a===null&&t===null&&fps===undefined&&size===undefined?null:
        {videoBitrateKbps:v,audioBitrateKbps:a,loudnessTarget:t,loudnessPeak:p,outputFps:fps,outputSize:size});
    }
    function persist(next){
      try{localStorage.setItem(key,JSON.stringify(next));}catch{fail('storage');}
      stored=next;
    }
    function load(p){
      form.elements.format.value=p.settings.format;
      const selector=form.elements.encodeAcceleration;
      selector.value=p.settings.encodeAcceleration;
      form.elements.videoBitrateKbps.value=p.settings.videoBitrateKbps??'';
      form.elements.audioBitrateKbps.value=p.settings.audioBitrateKbps??'';
      form.elements.outputFps.value=p.settings.outputFps??'';
      form.elements.outputSize.value=p.settings.outputSize??'';
      // A preset is a snapshot, not a patch. Legacy v1 has no loudness
      // values and must disable, rather than borrow, the current settings.
      form.elements.loudness.value=p.settings.loudnessTarget??'';
      form.elements.truePeak.value=p.settings.loudnessPeak??'-1';
      form.elements.loudness.dispatchEvent(new Event('change',{bubbles:true}));
      selector.dispatchEvent(new Event('change',{bubbles:true}));
      name.value=p.name;
      message('loaded');
    }
    function use(id,fn){get(id).addEventListener('click',()=>{try{fn();}catch(e){message(e.message in language()?e.message:'invalid');}});}
    select.addEventListener('change',selection);
    name.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.isComposing){e.preventDefault();get('save').click();}});
    use('save',()=>{
      const p=current();
      if(stored.some(x=>x.name===p.name))fail('duplicate');
      if(stored.length>=limit)fail('limit');
      persist([...stored,p]);list(String(stored.length-1));message('saved');
    });
    use('load',()=>{if(select.value!=='')load(stored[Number(select.value)]);});
    use('remove',()=>{
      if(select.value==='')return;
      persist(stored.filter((_,i)=>i!==Number(select.value)));list();message('deleted');
    });
    use('download',()=>{
      const p=current(), url=URL.createObjectURL(new Blob([JSON.stringify(p,null,2)+'\n'],{type:'application/json'}));
      const a=document.createElement('a');a.href=url;a.download='cut-studio-export-preset.json';a.click();
      setTimeout(()=>URL.revokeObjectURL(url),2000);
    });
    use('import',()=>file.click());
    file.addEventListener('change',async()=>{
      const selected=file.files[0];file.value='';
      if(!selected)return;
      const generation=opening, sequence=++importSequence;
      const active=()=>generation===opening&&sequence===importSequence&&dialog.open;
      try{
        if(/\.epr$/iu.test(selected.name))fail('epr');
        if(selected.size>maxBytes)fail('large');
        let raw;
        try{raw=JSON.parse(await selected.text());}catch{fail('invalid');}
        if(active()){load(validate(raw));select.value='';selection();}
      }catch(e){if(active())message(e.message in language()?e.message:'invalid');}
    });
    dialog.addEventListener('close',()=>{opening++;});
    list();
    redraw();
    new MutationObserver(redraw).observe(document.documentElement,{attributeFilter:['lang']});
    return {open(){opening++;name.value='';select.value='';selection();message('');}};
  }
  window.CutStudioExportPresets=Object.freeze({mount});
})();
