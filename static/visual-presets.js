
window.CutStudioPresets=(()=>{
  'use strict';
  const K={title:['효과 프리셋','Effect presets'],name:['프리셋 이름','Preset name'],export:['컷 스튜디오 JSON 저장','Save Cut Studio JSON'],import:['컷 스튜디오 JSON 가져오기','Import Cut Studio JSON'],
    nativeOnly:['컷 스튜디오용 .cutpreset.json만 저장해요. Premiere .prfpset은 읽기 전용 검사만 지원해요.','Saves only Cut Studio .cutpreset.json. Premiere .prfpset files can only be inspected.'],
    kdenliveExport:['Kdenlive 효과 스택 저장','Save Kdenlive effect stack'],
    kdenliveExportAudio:['Kdenlive 클립 볼륨 저장','Save Kdenlive clip gain'],
    kdenliveExported:['Kdenlive XML을 저장했어요. 레이어 위치나 다른 클립 설정은 포함하지 않아요.','Kdenlive XML saved. Layer placement and other clip settings are not included.'],
    kdenliveExportLimit:['지원하는 켜진 효과만 저장할 수 있어요. 꺼진 효과나 미지원 효과는 생략하지 않아요.','Only supported, enabled effects may be saved. Disabled or unsupported effects are not silently omitted.'],
    kdenliveImport:['Kdenlive 효과 스택 XML','Kdenlive effect stack XML'],
    kdenliveHint:['Kdenlive에서 저장한 정해진 시각 효과와 단일 고정 오디오 볼륨만 읽어요.','Reads fixed Kdenlive flips, 0/1 RGB routing, greyscale, static threshold and single clip gain.'],
    kdenliveFile:['48 KiB 이하의 Kdenlive 효과 스택 XML을 고르세요.','Choose a Kdenlive effect stack XML up to 48 KiB.'],
    kdenliveGain:['클립 볼륨 {0} dB','Clip gain {0} dB'],
    kdenliveGainConfirm:['선택한 클립의 볼륨만 바꿀까요? 효과, 트랙 및 위치는 유지돼요.','Replace only this clip’s gain? Effects, tracks and timing are kept.'],
    kdenliveAudioLimit:['이 가져오기는 소리가 연결된 일반 오디오 또는 영상 클립에서만 가능해요.','Import this gain onto an ordinary audio or video clip with audio.'],
    kdenliveVisualLimit:['시각 효과는 영상 또는 이미지 클립에만 가져올 수 있어요.','Import visual effects onto a video or image clip.'],
    kdenliveConfirm:['선택한 클립의 효과 스택만 바꿀까요? 다른 시각 설정과 타임라인 위치는 유지돼요.','Replace only this clip’s effect stack? Other visual settings and timing are kept.'],
    photoGray:['회색조','Greyscale'],binaryThreshold:['흑백 임계값','Binarize'],mirrorHorizontal:['좌우 반전','Flip horizontally'],mirrorVertical:['상하 반전','Flip vertically'],rgbChannelRoute:['RGB 채널 바꾸기','RGB channel routing'],
    adobeOnly:['Premiere 효과 프리셋은 적용할 수 없어요. 타임라인의 PRFPSET 검사에서 내용을 확인하세요.','Premiere effect presets cannot be applied. Use Inspect PRFPSET in the timeline to view them.'],
    library:['이름으로 저장한 효과','Named effect presets'],saveNamed:['라이브러리에 저장','Save to library'],choice:['저장된 프리셋 선택','Choose a saved preset'],
    loadNamed:['저장된 효과 적용','Apply saved preset'],removeNamed:['라이브러리에서 삭제','Remove from library'],
    removeConfirm:['라이브러리에서 이 프리셋을 지울까요? 클립에 이미 적용한 효과는 유지돼요.','Remove this preset from the library? Effects already applied to clips remain.'],
    namedStored:['이 브라우저에 프리셋을 저장했어요.','Preset saved in this browser.'],namedRemoved:['라이브러리에서 프리셋을 지웠어요.','Preset removed from the library.'],
    namedHint:['이 브라우저의 다른 프로젝트에서 재사용할 수 있어요. 다른 브라우저로 옮기려면 프리셋 파일을 사용하세요.','Reuse presets across projects in this browser. For another browser, use a preset file.'],
    requiresName:['저장할 프리셋 이름을 입력하세요.','Enter a name for the preset.'],
    duplicate:['같은 이름이 이미 있어요. 다른 이름 또는 개정 번호를 사용하세요.','That name already exists. Choose another name or release.'],
    libraryFull:['최대 20개까지 저장할 수 있어요.','You can save up to 20 presets.'],
    storageError:['브라우저에 저장하지 못했어요. 프리셋 파일로 저장하세요.','Could not save in this browser. Save a preset file instead.'],
    pickName:['클립 모양','Clip look'],stored:['프리셋 파일을 저장했어요.','Preset file saved.'],applied:['프리셋을 적용했어요.','Preset applied.'],
    file:['2MB 이하의 컷 스튜디오 프리셋 파일을 고르세요.','Choose a Cut Studio preset file up to 2 MB.'],
    changed:['선택한 클립이 바뀌어 프리셋을 적용하지 않았어요.','The selection changed. No preset was applied.'],
    items:['효과 {0}개, 위치 키 {1}개, 변형 키 {2}개','{0} effects, {1} position keys, {2} transform keys'],
    inspect:['여러 프리셋 검사','Inspect preset files'],batchLimit:['최대 10개, 합계 8 MiB 이하로 선택하세요.','Choose up to 10 files totaling at most 8 MiB.'],
    batchOk:['{0}개 사용 가능 / {1}개 검사 실패. 적용하거나 저장하지 않았어요.','{0} valid / {1} failed. Nothing was applied or saved.'],
    saveBatch:['선택 항목을 라이브러리에 저장','Save selected presets to library'],
    batchPick:['{0} 선택','Select {0}'],embedded:['LUT 데이터 포함 · 적용 후 설치','Embedded LUT data · installed only when applied'],
    backup:['선택 프리셋 백업','Back up selected preset'],
    batchConfirm:['선택한 프리셋 {0}개를 이 브라우저에 저장할까요? 프로젝트에는 적용하지 않아요.','Save these {0} presets in this browser without applying them to a project?'],
    batchConflict:['이름이 겹쳐 아무것도 저장하지 않았어요: {0}','Nothing was saved because these names conflict: {0}'],
    batchSaved:['라이브러리에 {0}개를 저장했어요.','Saved {0} presets to the library.'],
    batchNoLock:['이 브라우저는 안전한 일괄 저장을 지원하지 않아요.','This browser does not support safe batch saving.'],
    release:['개정 {0}','Release {0}'],releaseInput:['개정 번호 (선택)','Release number (optional)'],
    releaseInvalid:['개정 번호는 1~9999 사이 정수만 지원해요.','Release must be an integer from 1 to 9999.'],
    version:['형식 버전 {0}','Format version {0}'],unsupported:['지원하지 않는 프리셋 형식 또는 버전이에요.','Unsupported preset format or version.'],
    lut:['LUT 포함','Includes LUT'],replace:['현재 클립의 해당 효과·모션 설정을 이 프리셋으로 교체할까요? 클립 위치와 원본 파일은 바뀌지 않아요.','Replace supported effects and motion on this clip? The original media and timeline timing stay unchanged.']};
  const tr=(k,...p)=>K[k][document.documentElement.lang==='en'?1:0].replace(/\{(\d+)\}/g,(_,i)=>String(p[i]??''));
  const make=(tag,label)=>{const el=document.createElement(tag);if(label)el.textContent=label;return el;};
  let api,notify,getSelection,busy=false,refreshPanel=()=>{};
  const libraryKey='cut-studio-visual-preset-library-v1',limit=20,capacity=2*1024**2;
  function readLibrary(){
    let raw;
    try{raw=localStorage.getItem(libraryKey);}catch{throw Error(tr('storageError'));}
    if(raw===null)return [];
    if(raw.length>capacity)throw Error(tr('storageError'));
    let saved;
    try{saved=JSON.parse(raw);}catch{throw Error(tr('storageError'));}
    if(!Array.isArray(saved)||saved.length>limit||
       saved.some(p=>!p||p.schema!=='cut-studio.visual-preset'||p.version!==1||typeof p.name!=='string'||!p.name||p.name.length>80||p.name.includes('\u0000')||
         ('release' in p&&!validRelease(p.release)))||
       new Set(saved.map(identity)).size!==saved.length)throw Error(tr('storageError'));
    return saved;
  }
  function storeLibrary(presets){
    const raw=JSON.stringify(presets);
    if(raw.length>capacity)throw Error(tr('storageError'));
    try{localStorage.setItem(libraryKey,raw);}catch{throw Error(tr('storageError'));}
  }
  const withLibraryWrite=fn=>navigator.locks?navigator.locks.request(libraryKey,fn):fn();
  const validRelease=n=>Number.isInteger(n)&&n>=1&&n<=9999;
  const identity=p=>p.name.normalize('NFC')+(validRelease(p.release)?'\u0000'+p.release:'');
  const display=p=>p.name+(validRelease(p.release)?' · '+tr('release',p.release):'');
  function mount(config){({api,notify,getSelection}=config);}
  function render(root,clip,update){
    if(!root)return;
    root.querySelector('#effect-presets')?.remove();
    refreshPanel=()=>{};
    if(!api||!clip||!['video','image','audio'].includes(clip.kind))return;
    const section=make('section');section.className='ceiSection';section.id='effect-presets';
    const h=make('h3',tr('title')), row=make('div');row.className='ceiActions';
    const name=make('input');name.id='preset-title';name.placeholder=tr('pickName');name.maxLength=80;name.setAttribute('aria-label',tr('name'));
    const release=make('input');release.id='preset-release';release.type='number';release.min=1;release.max=9999;release.step=1;
    release.placeholder=tr('releaseInput');release.setAttribute('aria-label',tr('releaseInput'));
    const exportParams=title=>{
      if(release.validity.badInput||release.value!==''&&!validRelease(release.valueAsNumber))throw Error(tr('releaseInvalid'));
      return {name:title,clip,...(release.value!==''?{release:release.valueAsNumber}:{})};
    };
    const save=make('button',tr('export')), open=make('button',tr('import')), picker=make('input');
    const formatHint=make('p',tr('nativeOnly'));formatHint.id='preset-format-hint';
    for(const btn of [save,open])btn.setAttribute('aria-describedby',formatHint.id);
    save.type=open.type='button';save.id='preset-export';open.id='preset-import';picker.type='file';picker.id='preset-file';picker.accept='.json,application/json';picker.hidden=true;
    const kden=make('button',tr('kdenliveImport')), kdenFile=make('input');kden.type='button';kden.id='kdenlive-stack-import';
    kden.title=tr('kdenliveHint');kdenFile.type='file';kdenFile.accept='.xml,application/xml,text/xml';kdenFile.hidden=true;kdenFile.id='kdenlive-stack-file';
    const pid=getSelection().id;
    const stillSelected=()=>getSelection().id===pid&&getSelection().clip?.id===clip.id&&!getSelection().locked;
    kden.addEventListener('click',()=>kdenFile.click());
    kdenFile.addEventListener('change',async()=>{
      const file=kdenFile.files?.[0];kdenFile.value='';if(!file||busy)return;
      const revision=getSelection().revision;
      busy=true;refreshPanel();
      try{
        if(!file.name.toLowerCase().endsWith('.xml')||file.size>48*1024||!file.size)throw Error(tr('kdenliveFile'));
        let xml;
        try{xml=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());}catch{throw Error(tr('kdenliveFile'));}
        const {name,effects,volume,decibels}=await api('/api/kdenlive/effect-stack',{xml});
        if(!stillSelected()||getSelection().revision!==revision)throw Error(tr('changed'));
        const current=getSelection(),c=current.clip,isAudio=Number.isFinite(volume);
        if(isAudio){
          if(!ordinaryAudio(current))throw Error(tr('kdenliveAudioLimit'));
          if(!confirm([name,tr('kdenliveGain',decibels),'',tr('kdenliveGainConfirm')].join('\n')))return;
        }else{
          if(c.kind==='audio')throw Error(tr('kdenliveVisualLimit'));
          if(!confirm([name,...effects.map(f=>tr(f.type)),'',tr('kdenliveConfirm')].join('\n')))return;
        }
        if(!stillSelected()||getSelection().revision!==revision)throw Error(tr('changed'));
        if(update(clip.id,isAudio?{volume}:{effects}))notify(tr('applied'));
      }catch(e){notify(e.message,true);}
      finally{busy=false;refreshPanel();}
    });
    function saveKden(purpose){
      const audio=purpose==='audio', button=make('button',tr(audio?'kdenliveExportAudio':'kdenliveExport'));
      button.id=audio?'kdenlive-volume-export':'kdenlive-stack-export';button.type='button';
      button.title=tr(audio?'kdenliveAudioLimit':'kdenliveExportLimit');
      button.addEventListener('click',async()=>{
        if(busy||!stillSelected())return;
        const context=getSelection(), revision=context.revision, c=context.clip;
        busy=true;refreshPanel();
        try{
          if(audio&&!ordinaryAudio(context))throw Error(tr('kdenliveAudioLimit'));
          const title=name.value.trim()||tr('pickName');
          const {xml}=await api('/api/kdenlive/effect-stack/export',{name:title,purpose,...(audio?{volume:c.volume}:{effects:c.effects??[]})});
          if(!stillSelected()||getSelection().revision!==revision)throw Error(tr('changed'));
          const url=URL.createObjectURL(new Blob([xml],{type:'application/xml;charset=utf-8'}));
          const a=make('a');a.href=url;
          a.download=(title.replace(/[\\/:*?"<>|\u0000-\u001f]/g,'_')||'cut-studio')+'.xml';
          a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);notify(tr('kdenliveExported'));
        }catch(e){notify(e.message,true);}
        finally{busy=false;refreshPanel();}
      });
      return button;
    }
    const ordinaryAudio=context=>context.hasAudio&&!context.clip.audioDetached&&!context.clip.reverseVideo&&
      !context.clip.speedCurve&&context.clip.freezeAt==null&&(context.clip.ratePercent??100)===100&&!context.clip.multicamGroup;
    const saveVolume=ordinaryAudio(getSelection())?saveKden('audio'):null;
    if(clip.kind==='audio'){
      row.append(kden,kdenFile);if(saveVolume)row.append(saveVolume);
      refreshPanel=()=>{kden.disabled=busy;if(saveVolume)saveVolume.disabled=busy;};
      section.append(h,name,row);root.append(section);refreshPanel();return;
    }
    const inspect=make('button',tr('inspect')), batch=make('input'), report=make('div'), status=make('p'), results=make('ul');
    inspect.id='preset-inspect';inspect.type='button';batch.id='preset-inspect-files';batch.type='file';batch.multiple=true;batch.hidden=true;batch.accept=picker.accept;
    report.id='preset-inspect-report';report.hidden=true;status.setAttribute('role','status');report.append(status,results);
    const saveBatch=make('button',tr('saveBatch'));
    saveBatch.id='preset-save-batch';saveBatch.type='button';saveBatch.hidden=true;report.append(saveBatch);
    const candidates=[];
    const batchMode=()=>{saveBatch.disabled=busy||!candidates.some(entry=>entry.check.checked);};
    const library=make('div');library.className='ceiActions';
    const select=make('select');select.id='preset-library';select.setAttribute('aria-label',tr('library'));
    const remember=make('button',tr('saveNamed')), apply=make('button',tr('loadNamed')), remove=make('button',tr('removeNamed'));
    const backup=make('button',tr('backup'));backup.id='preset-export-library';backup.type='button';
    remember.id='preset-save-named';apply.id='preset-load-named';remove.id='preset-remove-named';
    for(const btn of [remember,apply,remove])btn.type='button';
    function mode(){
      batchMode();
      const hasPreset=select.value!=='';
      for(const btn of [save,open,remember,inspect,kden,saveVolume,section.querySelector('#kdenlive-stack-export')])if(btn)btn.disabled=busy;
      for(const btn of [apply,remove,backup])btn.disabled=busy||!hasPreset;
    }
    function choices(selected=''){
      let presets=[];
      try{presets=readLibrary();}catch{}
      select.replaceChildren(new Option(tr('choice'),''));
      for(const preset of presets)select.append(new Option(display(preset),identity(preset)));
      select.value=presets.some(preset=>identity(preset)===selected)?selected:'';
      mode();
    }
    select.addEventListener('change',mode);
    refreshPanel=mode;
    const run=async f=>{if(busy)return;busy=true;refreshPanel();try{await f();}catch(e){notify(e.message,true);}finally{busy=false;refreshPanel();}};
    async function applyPreset(preset){
      const {summary}=await api('/api/preset/check',preset);
      if(!stillSelected())throw Error(tr('changed'));
      const lines=[display(summary),tr('items',summary.effects,summary.motion,summary.transform)];
      if(summary.lut)lines.push(tr('lut'));
      lines.push('',tr('replace'));
      if(!confirm(lines.join('\n')))return;
      const {patch}=await api('/api/preset/apply',preset);
      if(!stillSelected())throw Error(tr('changed'));
      update(clip.id,patch);notify(tr('applied'));
    }
    choices();
    remember.addEventListener('click',()=>run(async()=>{
      const title=name.value.trim();
      if(!title)throw Error(tr('requiresName'));
      const {preset}=await api('/api/preset/export',exportParams(title));
      if(!stillSelected())throw Error(tr('changed'));
      await withLibraryWrite(()=>{
        if(!stillSelected())throw Error(tr('changed'));
        const old=readLibrary();
        if(old.some(p=>identity(p)===identity(preset)))throw Error(tr('duplicate'));
        if(old.length>=limit)throw Error(tr('libraryFull'));
        storeLibrary([...old,preset]);
      });
      choices(identity(preset));notify(tr('namedStored'));
    }));
    apply.addEventListener('click',()=>run(async()=>{
      const preset=readLibrary().find(p=>identity(p)===select.value);
      if(!preset)return;
      await applyPreset(preset);
    }));
    remove.addEventListener('click',()=>run(async()=>{
      const title=select.value;
      if(!title||!confirm(tr('removeConfirm')))return;
      await withLibraryWrite(()=>storeLibrary(readLibrary().filter(p=>identity(p)!==title)));choices();notify(tr('namedRemoved'));
    }));
    function download(preset){
      const uri=URL.createObjectURL(new Blob([window.CutStudioNativePresetCodec.serialize(preset)],{type:'application/json;charset=utf-8'}));
      const a=make('a');a.href=uri;a.download=(preset.name.replace(/[\\/:*?"<>|\u0000-\u001f]/g,'_')||'cut-studio')+(preset.release?'-r'+preset.release:'')+'.cutpreset.json';a.click();
      setTimeout(()=>URL.revokeObjectURL(uri),5000);notify(tr('stored'));
    }
    save.addEventListener('click',()=>run(async()=>{
      const {preset}=await api('/api/preset/export',exportParams(name.value.trim()||tr('pickName')));
      if(!stillSelected())throw Error(tr('changed'));
      download(preset);
    }));
    backup.addEventListener('click',()=>run(async()=>{
      const preset=readLibrary().find(p=>identity(p)===select.value);
      if(!preset)return;
      await api('/api/preset/check',preset);
      if(!stillSelected()||!section.isConnected)throw Error(tr('changed'));
      download(preset);
    }));
    async function readPreset(file){
      if(file.name.toLowerCase().endsWith('.prfpset'))throw Error(tr('adobeOnly'));
      if(file.size>capacity||!file.name.toLowerCase().endsWith('.json'))throw Error(tr('file'));
      try{return JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()));}
      catch{throw Error(tr('file'));}
    }
    inspect.addEventListener('click',()=>batch.click());
    batch.addEventListener('change',()=>{
      const files=[...batch.files];batch.value='';if(!files.length)return;
      void run(async()=>{
        report.hidden=false;results.replaceChildren();status.textContent='';candidates.length=0;saveBatch.hidden=true;
        if(files.length>10||files.reduce((n,file)=>n+file.size,0)>8*1024**2){status.textContent=tr('batchLimit');return;}
        let valid=0;
        for(const file of files){
          if(!report.isConnected)return;
          const li=make('li');let detail,check;
          try{
            const preset=await readPreset(file);
            if(preset?.schema!=='cut-studio.visual-preset')throw Error(tr('unsupported'));
            if(preset.version!==1)throw Error((Number.isSafeInteger(preset.version)?tr('version',preset.version)+' · ':'')+tr('unsupported'));
            const {summary}=await api('/api/preset/check',preset);
            detail=[summary.name,tr('version',preset.version),summary.release?tr('release',summary.release):null,tr('items',summary.effects,summary.motion,summary.transform),summary.lut?tr('lut'):null].filter(Boolean).join(' · ');
            if(summary.lut)detail+=' · '+tr('embedded')+' · SHA-256 '+summary.lutDigest;
            if(preset.name===summary.name){
              check=make('input');check.type='checkbox';check.setAttribute('aria-label',tr('batchPick',file.name));
              check.addEventListener('change',batchMode);
              candidates.push({check,preset});
            }
            li.dataset.result='valid';valid++;
          }catch(e){
            detail=e.message;li.dataset.result='invalid';
          }
          const textNode=make('span',file.name+': '+detail);
          if(check){const label=make('label');label.append(check,textNode);li.append(label);}else li.append(textNode);
          results.append(li);
        }
        status.textContent=tr('batchOk',valid,files.length-valid);saveBatch.hidden=!candidates.length;
      });
    });
    saveBatch.addEventListener('click',()=>run(async()=>{
      if(!navigator.locks)throw Error(tr('batchNoLock'));
      const selected=candidates.filter(entry=>entry.check.checked).map(entry=>entry.preset);
      if(!selected.length||!report.isConnected)return;
      if(!confirm(selected.map(display).join('\n')+'\n\n'+tr('batchConfirm',selected.length)))return;
      await withLibraryWrite(()=>{
        if(!report.isConnected||!stillSelected())throw Error(tr('changed'));
        const current=readLibrary(), occupied=new Set(current.map(identity)), conflicts=new Set();
        for(const preset of selected){
          const key=identity(preset);
          if(occupied.has(key))conflicts.add(display(preset));
          occupied.add(key);
        }
        if(conflicts.size)throw Error(tr('batchConflict',[...conflicts].join(', ')));
        if(current.length+selected.length>limit)throw Error(tr('libraryFull'));
        storeLibrary([...current,...selected]);
      });
      choices(identity(selected[0]));
      for(const candidate of candidates)candidate.check.checked=false;
      status.textContent=tr('batchSaved',selected.length);notify(status.textContent);
    }));
    open.addEventListener('click',()=>picker.click());
    picker.addEventListener('change',()=>{
      const file=picker.files?.[0];picker.value='';if(!file)return;
      void run(async()=>{
        await applyPreset(await readPreset(file));
      });
    });
    row.append(save,open,picker,inspect,batch,kden,kdenFile,saveKden('visual'));if(saveVolume)row.append(saveVolume);library.append(select,remember,apply,backup,remove);section.append(h,name,release,library,make('p',tr('namedHint')),row,formatHint,report);root.append(section);refreshPanel();
  }
  return Object.freeze({mount,render});
})();
