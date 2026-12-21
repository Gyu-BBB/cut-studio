
window.CutStudioPresets=(()=>{
  'use strict';
  const K={title:['효과 프리셋','Effect presets'],name:['프리셋 이름','Preset name'],export:['프리셋 저장','Save preset'],import:['프리셋 가져오기','Import preset'],
    pickName:['클립 모양','Clip look'],stored:['프리셋 파일을 저장했어요.','Preset file saved.'],applied:['프리셋을 적용했어요.','Preset applied.'],
    file:['2MB 이하의 컷 스튜디오 프리셋 파일을 고르세요.','Choose a Cut Studio preset file up to 2 MB.'],
    changed:['선택한 클립이 바뀌어 프리셋을 적용하지 않았어요.','The selection changed. No preset was applied.'],
    items:['효과 {0}개, 위치 키 {1}개, 변형 키 {2}개','{0} effects, {1} position keys, {2} transform keys'],
    lut:['LUT 포함','Includes LUT'],replace:['현재 클립의 해당 효과·모션 설정을 이 프리셋으로 교체할까요? 클립 위치와 원본 파일은 바뀌지 않아요.','Replace supported effects and motion on this clip? The original media and timeline timing stay unchanged.']};
  const tr=(k,...p)=>K[k][document.documentElement.lang==='en'?1:0].replace(/\{(\d+)\}/g,(_,i)=>String(p[i]??''));
  const make=(tag,label)=>{const el=document.createElement(tag);if(label)el.textContent=label;return el;};
  let api,notify,getSelection,busy=false;
  function mount(config){({api,notify,getSelection}=config);}
  function render(root,clip,update){
    if(!root)return;
    root.querySelector('#effect-presets')?.remove();
    if(!api||!clip||!['video','image'].includes(clip.kind))return;
    const section=make('section');section.className='ceiSection';section.id='effect-presets';
    const h=make('h3',tr('title')), row=make('div');row.className='ceiActions';
    const name=make('input');name.id='preset-title';name.placeholder=tr('pickName');name.maxLength=80;name.setAttribute('aria-label',tr('name'));
    const save=make('button',tr('export')), open=make('button',tr('import')), picker=make('input');
    save.type=open.type='button';save.id='preset-export';open.id='preset-import';picker.type='file';picker.id='preset-file';picker.accept='.json,application/json';picker.hidden=true;
    if(busy){save.disabled=true;open.disabled=true;}
    const run=async f=>{if(busy)return;busy=true;save.disabled=open.disabled=true;try{await f();}catch(e){notify(e.message,true);}finally{busy=false;for(const k of ['preset-export','preset-import']){const b=document.getElementById(k);if(b)b.disabled=false;}}};
    save.addEventListener('click',()=>run(async()=>{
      const {preset}=await api('/api/preset/export',{name:name.value.trim()||tr('pickName'),clip});
      if(getSelection().clip?.id!==clip.id)throw Error(tr('changed'));
      const uri=URL.createObjectURL(new Blob([JSON.stringify(preset,null,2)+'\n'],{type:'application/json;charset=utf-8'}));
      const a=make('a');a.href=uri;a.download=(preset.name.replace(/[\\/:*?"<>|\u0000-\u001f]/g,'_')||'cut-studio')+'.cutpreset.json';a.click();
      setTimeout(()=>URL.revokeObjectURL(uri),5000);notify(tr('stored'));
    }));
    open.addEventListener('click',()=>picker.click());
    picker.addEventListener('change',()=>{
      const file=picker.files?.[0];picker.value='';if(!file)return;
      const pid=getSelection().id;
      const stillSelected=()=>getSelection().id===pid&&getSelection().clip?.id===clip.id&&!getSelection().locked;
      void run(async()=>{
        if(file.size>2*1024**2||!file.name.toLowerCase().endsWith('.json'))throw Error(tr('file'));
        let preset;try{const payload=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());preset=JSON.parse(payload);}catch{throw Error(tr('file'));}
        const {summary}=await api('/api/preset/check',preset);
        if(!stillSelected())throw Error(tr('changed'));
        const lines=[summary.name,tr('items',summary.effects,summary.motion,summary.transform)];
        if(summary.lut)lines.push(tr('lut'));
        lines.push('',tr('replace'));
        if(!confirm(lines.join('\n')))return;
        const {patch}=await api('/api/preset/apply',preset);
        if(!stillSelected())throw Error(tr('changed'));
        update(clip.id,patch);notify(tr('applied'));
      });
    });
    row.append(save,open,picker);section.append(h,name,row);root.append(section);
  }
  return Object.freeze({mount,render});
})();
