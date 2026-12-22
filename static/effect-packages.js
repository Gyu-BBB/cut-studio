window.CutStudioEffectPackages=(()=>{
  'use strict';
  let api,notify,getSelection,hasOpened=false;
  const limit=24*1024;
  const tr=(ko,en)=>document.documentElement.lang==='en'?en:ko;
  const make=(tag,text,id)=>{
    const n=document.createElement(tag);if(text)n.textContent=text;if(id)n.id=id;
    if(tag==='button')n.type='button';
    return n;
  };
  function mount(config){({api,notify,getSelection}=config);}
  function render(root,clip,update){
    root?.querySelector('#effect-packages')?.remove();
    if(!root||!api||!clip||!['image','video','audio'].includes(clip.kind))return;
    const audio=clip.kind==='audio', contract=audio?'audio-clip':'visual-clip';
    const box=make('details',null,'effect-packages');box.className='ceiSection';box.open=hasOpened;
    const title=make('summary',tr('효과 패키지 (선언형)','Effect packages (declarative)'));
    const pick=make('input',null,'fxpkg-file');pick.type='file';pick.hidden=true;pick.accept='.json,application/json';
    const install=make('button',tr('명세 검사 및 설치','Inspect and install manifest'));
    const select=make('select',null,'fxpkg-select');
    select.setAttribute('aria-label',tr('설치한 효과 패키지','Installed effect packages'));
    const toggle=make('button',null,'fxpkg-enable'),remove=make('button',tr('제거','Remove'),'fxpkg-remove');
    const apply=make('button',audio?tr('오디오 효과 적용','Apply audio effects'):tr('효과 추가','Append effects'),'fxpkg-apply');
    const controls=make('div',null,'fxpkg-controls');
    const local=make('p',audio?tr('선언된 오디오 효과만 교체해요. 다른 오디오 효과, 볼륨, 타임라인은 유지돼요.',
      'Only the declared audio effects are replaced. Other audio effects, volume, and timing stay in place.'):tr('내장 영상 효과만 사용해요. 기존 효과는 유지되고 제거 후에도 적용된 프로젝트는 그대로예요.',
      'Uses built-in visual filters only. Existing effects stay in place and installed packages are not needed to render saved projects.'));
    const ask=payload=>api('/api/effect-packages',payload);
    let list=[],params=[],busy=false;
    const current=()=>list.find(p=>p.id===select.value);
    const init=getSelection();
    const selected=()=>{
      const now=getSelection();
      return init.id===now.id&&clip.id===now.clip?.id&&!now.locked?now.clip:null;
    };
    function status(){
      const item=current();
      install.disabled=select.disabled=busy;remove.disabled=toggle.disabled=busy||!item;
      apply.disabled=busy||!item?.enabled||!selected();
      toggle.textContent=item?.enabled?tr('비활성화','Disable'):tr('활성화','Enable');
      for(const [,n] of params)n.disabled=busy||!item?.enabled;
    }
    function rebuild(){
      params=[];controls.replaceChildren();
      for(const c of current()?.controls||[]){
        const input=make('input');input.type='number';input.min=c.min;input.max=c.max;input.step='1';input.value=c.default;
        const label=make('label',c.label+' ');label.append(input);controls.append(label);params.push([c.id,input]);
      }
      status();
    }
    async function reload(id=select.value){
      list=(await ask({action:'list'})).items.filter(p=>p.contract===contract);
      select.replaceChildren(new Option(tr('패키지 선택','Choose a package'),''));
      for(const p of list)select.append(new Option(p.name+' ('+p.id+')',p.id));
      if(list.some(p=>p.id===id))select.value=id;
      rebuild();
    }
    async function perform(fn){
      if(busy)return;
      busy=true;status();
      try{await fn();}catch(e){notify(e.message,true);}
      finally{busy=false;status();}
    }
    box.addEventListener('toggle',()=>{
      if(box.open!==hasOpened){hasOpened=box.open;if(hasOpened)void perform(reload);}
    });
    select.addEventListener('change',rebuild);
    install.addEventListener('click',()=>pick.click());
    pick.addEventListener('change',()=>{
      const file=pick.files?.[0];pick.value='';if(!file)return;
      void perform(async()=>{
        if(file.size>limit)throw Error(tr('효과 패키지는 24 KiB 이하여야 해요.','The effect package must be at most 24 KiB.'));
        const manifest=await file.text();
        const {item}=await ask({action:'check',manifest});
        if(item.contract!==contract)throw Error(tr('선택한 클립과 패키지 종류가 달라요.','Package and selected clip types differ.'));
        const message=tr('효과 패키지를 비활성 상태로 설치할까요? 클립은 바뀌지 않아요.',
          'Install this package disabled? This does not change any clip.');
        if(!box.isConnected||!confirm(message+'\n'+item.name+' ('+item.id+')\n'+item.filters.join(', ')))return;
        await ask({action:'install',manifest});
        await reload(item.id);notify(tr('효과 패키지를 설치했어요.','Effect package installed.'));
      });
    });
    const identity=item=>({id:item.id,revision:item.revision});
    toggle.addEventListener('click',()=>perform(async()=>{
      const item=current();
      if(item){await ask({action:'set-enabled',...identity(item),enabled:!item.enabled});await reload(item.id);}
    }));
    remove.addEventListener('click',()=>perform(async()=>{
      const item=current();
      if(!item||!confirm(tr('패키지를 제거할까요? 이전에 추가한 효과는 클립에 유지돼요.',
        'Remove package? Previously added effects stay on their clips.')))return;
      await ask({action:'remove',...identity(item)});await reload('');
    }));
    apply.addEventListener('click',()=>perform(async()=>{
      const item=current(),snapshot=selected();
      if(!snapshot||!item?.enabled)return;
      const max=8, audioBefore=JSON.stringify(snapshot.audioFX??null);
      if(!audio&&(snapshot.effects||[]).length+item.filters.length>max)
        throw Error(tr('효과는 클립마다 최대 8개예요. 일부만 추가하지 않았어요.','Clips allow up to eight effects. Nothing was appended.'));
      const values=Object.fromEntries(params.map(([key,input])=>[key,input.valueAsNumber]));
      const {effects,audioFX}=await ask({action:'apply',...identity(item),values});
      const live=selected();
      if(!box.isConnected||!live||(audio?audioBefore!==JSON.stringify(live.audioFX??null):(live.effects||[]).length+effects.length>max))
        throw Error(tr('선택 또는 효과 스택이 바뀌었어요. 추가하지 않았어요.','Selection or effect stack changed. Nothing was appended.'));
      if(audio){
        const confirmText=tr('표시된 기존 오디오 효과 설정을 교체할까요? 표시되지 않은 효과와 볼륨은 유지돼요.',
          'Replace the listed clip audio-effect settings? Unlisted effects and volume stay in place.');
        if(!confirm(confirmText+'\n'+Object.keys(audioFX).join(', ')))return;
        if(update(live.id,{audioFX:{...window.CutStudioAudioFX.normalize(live.audioFX),...audioFX}}))
          notify(tr('오디오 효과를 적용했어요.','Audio effects applied.'));
      }else if(update(live.id,{effects:[...(live.effects||[]),...effects]})){
        notify(tr('내장 효과를 추가했어요.','Built-in effects appended.'));
      }
    }));
    box.append(title,local,install,pick,select,toggle,remove,controls,apply);root.append(box);
    status();if(hasOpened)void perform(reload);
  }
  return Object.freeze({mount,render});
})();
