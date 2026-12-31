(() => {
  'use strict';
  const copy={
    ko:{title:'명령 검색',search:'명령, 미디어 또는 효과 검색',results:'명령 결과',close:'닫기',hint:'↑ ↓로 선택, Enter로 실행, Esc로 닫기',none:'일치하는 명령이 없어요.',assetOpen:'미디어 선택',assetAdd:'타임라인에 미디어 추가',effect:'효과 적용'},
    en:{title:'Command search',search:'Search commands, media, or effects',results:'Command results',close:'Close',hint:'↑ ↓ to select, Enter to run, Esc to close',none:'No matching commands.',assetOpen:'Select media',assetAdd:'Add media to timeline',effect:'Apply effect'},
  };
  const general=[
    ['project-save',['프로젝트 저장','Save project'],'저장 save'],
    ['project-open',['프로젝트 열기','Open project'],'열기 open'],
    ['project-new',['새 프로젝트','New project'],'프로젝트 만들기 create project'],
    ['playback-toggle',['재생 또는 일시 정지','Play or pause'],'재생 정지 playback'],
    ['undo',['실행 취소','Undo'],'되돌리기 undo'],
    ['redo',['다시 실행','Redo'],'복원 redo'],
    ['split-clip',['현재 위치에서 분할','Split at playhead'],'자르기 cut split'],
    ['export-format-open',['내보내기 설정','Export settings'],'출력 포맷 output format'],
  ];
  const normalized=text=>text.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
  // Shared data-only search. Live media and actual control availability remain
  // in mount(); the opt-in local catalog accepts only a declared static scope.
  const choice=(id,labels,extra)=>({id,labels,search:normalized([...labels,extra].join(' '))});
  const controlRows=available=>general.filter(([id])=>available(id))
    .map(([id,labels,extra])=>choice('control:'+id,labels,extra));
  const effectRows=effects=>effects.map(({type,labels,aliases})=>
    choice('effect:'+type,[copy.ko.effect+': '+labels[0],copy.en.effect+': '+labels[1]],aliases));
  function matching(rows,rawQuery){
    const query=normalized(rawQuery);
    return rows.filter(item=>!query||query.split(' ').every(word=>item.search.includes(word))).slice(0,40);
  }
  function searchStatic(language,query,availableControls,effects){
    const ids=new Set(availableControls);
    return matching([...controlRows(id=>ids.has(id)),...effectRows(effects)],query)
      .map(({id,labels})=>({id,label:labels[language==='en'?1:0]}));
  }
  function mount({getAssets,openAsset,addAsset,getEffects,addEffect,getFeatures=()=>[],runFeature=()=>{}}){
    const button=document.getElementById('command-search-open');
    const dialog=document.getElementById('command-search-dialog');
    if(!button||!dialog)return;
    const get=suffix=>document.getElementById('command-search-'+suffix);
    const input=get('input'),list=get('list'),close=get('close'),status=get('status'),heading=get('heading'),hint=get('hint'),label=get('label');
    const language=()=>document.documentElement.lang==='en'?'en':'ko';
    const words=()=>copy[language()];
    const translated=labels=>labels[language()==='en'?1:0];
    let previous=null,rows=[],active=0;
    function getChoices(){
      const choices=controlRows(id=>{
        const control=document.getElementById(id);
        return control&&!control.disabled&&!control.hidden;
      }).map(row=>({...row,run:()=>document.getElementById(row.id.slice(8))?.click()}));
      const add=(id,labels,extra,run)=>choices.push({...choice(id,labels,extra),run});
      for(const {id,name} of getAssets()){
        add('source:'+id,[copy.ko.assetOpen+': '+name,copy.en.assetOpen+': '+name],'소스 열기 open source select asset',()=>openAsset(id));
        add('asset:'+id,[copy.ko.assetAdd+': '+name,copy.en.assetAdd+': '+name],'배치 insert asset place',()=>addAsset(id));
      }
      for(const {id,ko,en,keywords} of getFeatures())add('feature:'+id,[ko,en],keywords,()=>runFeature(id));
      for(const row of effectRows(getEffects())){
        choices.push({...row,run:()=>addEffect(row.id.slice(7))});
      }
      return choices;
    }
    function translate(){
      const w=words();button.textContent=w.title;button.title=w.title+' (Ctrl/⌘ + Shift + P)';
      heading.textContent=w.title;label.textContent=w.search;input.placeholder=w.search;hint.textContent=w.hint;
      list.setAttribute('aria-label',w.results);close.textContent=w.close;
    }
    function setActive(i,shouldFocus=false){
      active=Math.max(0,Math.min(rows.length-1,i));
      for(const [index,b] of [...list.querySelectorAll('button')].entries()){
        if(index===active)b.setAttribute('aria-current','true');else b.removeAttribute('aria-current');
      }
      if(shouldFocus)list.querySelector('button[aria-current]')?.focus();
      else list.querySelector('button[aria-current]')?.scrollIntoView({block:'nearest'});
    }
    function refresh(){
      rows=matching(getChoices(),input.value);
      list.replaceChildren();
      for(const [i,item] of rows.entries()){
        const li=document.createElement('li'),result=document.createElement('button');
        result.type='button';result.dataset.commandId=item.id;result.textContent=translated(item.labels);
        result.addEventListener('focus',()=>setActive(i));
        result.addEventListener('click',()=>execute(item.id));
        li.append(result);list.append(li);
      }
      status.textContent=rows.length?words().results+': '+rows.length:words().none;
      setActive(0);
    }
    function execute(id){
      const result=getChoices().find(item=>item.id===id);
      if(!result)return refresh();
      const focus=previous;previous=null;dialog.close();
      (focus?.isConnected?focus:button).focus();
      result.run();
    }
    function open(){
      if(dialog.open||document.querySelector('dialog[open]'))return;
      previous=document.activeElement instanceof HTMLElement?document.activeElement:button;
      input.value='';translate();dialog.showModal();refresh();input.focus();
    }
    dialog.addEventListener('close',()=>{
      if(previous){(previous.isConnected?previous:button).focus();previous=null;}
    });
    close.addEventListener('click',()=>dialog.close());
    button.addEventListener('click', open);
    input.addEventListener('input',refresh);
    dialog.addEventListener('keydown',ev=>{
      if(ev.isComposing||ev.keyCode===229)return;
      if(ev.key==='Escape'){ev.preventDefault();dialog.close();return;}
      const result=ev.target.closest('#command-search-list button');
      if(ev.target!==input&&!result)return;
      if((ev.key==='ArrowDown'||ev.key==='ArrowUp')&&rows.length){
        ev.preventDefault();
        setActive(active+(ev.key==='ArrowDown'?(result?1:0):-1),true);
      }else if(ev.key==='Enter'&&ev.target===input&&rows.length){ev.preventDefault();execute(rows[active].id);}
    });
    window.addEventListener('keydown',ev=>{
      if(ev.defaultPrevented||ev.isComposing||ev.keyCode===229||ev.repeat||ev.altKey||!ev.shiftKey||ev.ctrlKey===ev.metaKey||ev.code!=='KeyP')return;
      if(document.querySelector('dialog[open]'))return;
      ev.preventDefault();open();
    });
    window.addEventListener('cutstudio:language',()=>{translate();if(dialog.open)refresh();});
    translate();
  }
  window.CutStudioCommands=Object.freeze({mount,searchStatic});
})();
