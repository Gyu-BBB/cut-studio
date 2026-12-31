(() => {
  'use strict';
  const storageKey='cutStudioShortcuts-v1';
  const defaults=Object.freeze({
    play:'space', reverse:'j', stop:'k', forward:'l',
    previous:'arrowleft', next:'arrowright', split:'d', remove:'delete'
  });
  const editable=Object.keys(defaults);
  const fixed=[
    ['save','Ctrl/Command+S'],['undo','Ctrl/Command+Z'],
    ['redo','Ctrl/Command+Shift+Z · Ctrl/Command+Y'],['backspace','Backspace']
  ];
  const copy={
    ko:{heading:'키보드 단축키',search:'동작 또는 키 검색',hint:'변경할 동작을 선택하고 새 키를 누르세요. 영문자, 숫자, Space, ←, →, Delete를 지원합니다.',close:'닫기',reset:'기본값 복원',change:'변경',locked:'고정',empty:'일치하는 단축키가 없어요.',list:'단축키 목록',capture:'새 키를 누르세요: ',invalid:'지원하는 키 하나를 수정키 없이 눌러주세요.',conflict:'이미 사용 중인 키예요: ',saved:'단축키를 저장했어요.',restored:'기본 단축키로 복원했어요.',storage:'브라우저가 설정 저장을 차단했어요. 단축키를 변경하지 않았어요.',
      play:'재생 / 일시 정지',reverse:'역방향 탐색',stop:'재생 정지',forward:'정방향 탐색',previous:'이전 프레임',next:'다음 프레임',split:'재생 위치에서 분할',remove:'클립 삭제',save:'프로젝트 저장',undo:'실행 취소',redo:'다시 실행',backspace:'클립 삭제 (보조 키)'},
    en:{heading:'Keyboard shortcuts',search:'Search actions or keys',hint:'Choose an action, then press a new key: a letter, number, Space, Left, Right or Delete.',close:'Close',reset:'Restore defaults',change:'Change',locked:'Fixed',empty:'No matching shortcuts.',list:'Shortcuts',capture:'Press a new key for ',invalid:'Press one supported key with no modifiers.',conflict:'This key is already assigned to ',saved:'Shortcut saved.',restored:'Default shortcuts restored.',storage:'Browser storage was blocked. No shortcuts were changed.',
      play:'Play / pause',reverse:'Shuttle backward',stop:'Stop playback',forward:'Shuttle forward',previous:'Previous frame',next:'Next frame',split:'Split at playhead',remove:'Delete clip',save:'Save project',undo:'Undo',redo:'Redo',backspace:'Delete clip (alternate key)'}
  };
  const keyAttrs={space:'Space',arrowleft:'ArrowLeft',arrowright:'ArrowRight',delete:'Delete'};
  const toolbar={play:'playback-toggle',split:'split-clip',remove:'delete-clip'};
  const allowed=k=>typeof k==='string'&&(/^[a-z0-9]$/.test(k)||Object.hasOwn(keyAttrs,k));
  const printable=k=>keyAttrs[k]||k.toUpperCase();
  // With a Korean input source the letter keys report jamo; the physical key names the shortcut.
  function letter(event){
    const key=String(event.key||'').toLowerCase();
    return /^[\u3131-\u318e\uac00-\ud7a3]$/.test(key)?/^Key([A-Z])$/.exec(event.code||'')?.[1].toLowerCase()??key:key;
  }
  function normalize(event){
    if(event.metaKey||event.ctrlKey||event.altKey||event.shiftKey||event.isComposing||event.key==='Process'||event.keyCode===229)return null;
    const key=event.code==='Space'||event.key===' '?'space':letter(event);
    return allowed(key)?key:null;
  }
  function fromStorage(raw){
    if(!raw||typeof raw!=='object'||Array.isArray(raw)||Object.keys(raw).length!==editable.length)return {...defaults};
    const keys=editable.map(action=>raw[action]);
    if(keys.some(k=>!allowed(k))||new Set(keys).size!==keys.length)return {...defaults};
    return Object.fromEntries(editable.map((action,i)=>[action,keys[i]]));
  }
  function rowsFor(keys,language,query){
    const w=copy[language],q=query.trim().toLowerCase();
    return [...editable.map(action=>[action,printable(keys[action]),true]),...fixed.map(([a,k])=>[a,k,false])]
      .filter(([action,display])=>!q||[action,copy.ko[action],copy.en[action],display,display.replace('ArrowLeft','←').replace('ArrowRight','→')].join(' ').toLowerCase().includes(q))
      .map(([action,display,editable])=>({action,display,editable,label:w[action]}));
  }
  function validate(keys,action,event){
    if(!editable.includes(action))return {reason:'fixed',conflict:null};
    if(['Tab','Escape','Enter'].includes(event.key))return {reason:'reserved',conflict:null};
    const key=normalize(event);
    if(!key)return {reason:'invalid',conflict:null};
    const other=editable.find(a=>a!==action&&keys[a]===key);
    return other?{reason:'conflict',conflict:other}:{reason:'accepted',conflict:null,next:{...keys,[action]:key}};
  }
  // Pure routing shared with the real global keydown path and the read-only MCP preview.
  function route(keys,event,context){
    let action=null,allowRepeat=false;
    if(event.defaultPrevented||event.isComposing||event.key==='Process'||event.keyCode===229||
       context.textEntry||context.dialogOpen)return {action,preventDefault:false,invoke:false};
    const command=event.metaKey!==event.ctrlKey,plain=!event.metaKey&&!event.ctrlKey&&!event.shiftKey&&!event.altKey;
    const k=letter(event);
    if(command&&!event.altKey){
      if(k==='s'&&!event.shiftKey)action='save';
      else if(k==='z')action=event.shiftKey?'redo':'undo';
      else if(k==='y'&&!event.shiftKey)action='redo';
    }else if(plain){
      if((event.code==='Space'||event.key===' ')&&context.nativeSpace)return {action,preventDefault:false,invoke:false};
      if((k==='arrowleft'||k==='arrowright')&&context.nativeArrows)return {action,preventDefault:false,invoke:false};
      const key=normalize(event);
      const op=key?editable.find(a=>keys[a]===key):event.key==='Backspace'?'remove':null;
      if(op&&!(op==='remove'&&!context.selected))action=op;
      allowRepeat=action==='previous'||action==='next';
    }
    return {action,preventDefault:action!==null,invoke:action!==null&&(!event.repeat||allowRepeat)};
  }
  // The order of the modifiers does not matter when two shortcuts are compared.
  const sameKey=text=>text.toLowerCase().split('+').sort().join('+');
  function unused(wanted,commands){
    const taken=new Set(commands.flatMap(c=>c.keys).map(sameKey));
    return wanted.filter(k=>!taken.has(sameKey(k)));
  }
  const composing=event=>event.isComposing===true||event.keyCode===229;
  if(typeof module==='object'&&module.exports){
    module.exports=Object.freeze({defaults,editable,allowed,fromStorage,rowsFor,validate,route,unused,composing});return;
  }
  // While an input method composes text, Enter and Escape belong to it. Dialogs, fields and
  // shortcuts of every module must not act on them.
  window.addEventListener('keydown',event=>{if(composing(event))event.stopImmediatePropagation();},true);
  const featureCommands=()=>window.CutStudioFeatures?.commands()??[];
  const freeKeys=(...wanted)=>unused(wanted.flat(),featureCommands());
  const mac=/Mac|iPhone|iPad/.test(navigator.platform||'');
  const readable=text=>text.split('+').map(k=>({Mod:mac?'⌘':'Ctrl',Alt:mac?'⌥':'Alt',ArrowLeft:'←',ArrowRight:'→',ArrowUp:'↑',ArrowDown:'↓'})[k]??k).join('+');
  let keys={...defaults};
  try{keys=fromStorage(JSON.parse(localStorage.getItem(storageKey)));}catch{}
  function syncARIA(){
    for(const [action,id] of Object.entries(toolbar)){
      const el=document.getElementById(id);
      if(el)el.setAttribute('aria-keyshortcuts',printable(keys[action])+(action==='remove'?' Backspace':''));
    }
  }
  let mounted=false;
  function mount(){
    if(mounted)return;mounted=true;
    const dialog=document.getElementById('shortcut-dialog');
    const trigger=document.getElementById('shortcut-open');
    if(!dialog||!trigger)return;
    const get=name=>document.getElementById('shortcut-'+name);
    const search=get('search'),items=get('list'),status=get('status');
    const words=()=>copy[document.documentElement.lang==='en'?'en':'ko'];
    let capturing=null,feedback=null;
    function say(type,action,command){
      feedback=type?[type,action,command]:null;
      const name=command?(document.documentElement.lang==='en'?command.en:command.ko):action?words()[action]:'';
      status.textContent=type?words()[type]+name:'';
    }
    function render(focusAction){
      const w=words();
      const rows=rowsFor(keys,document.documentElement.lang==='en'?'en':'ko',search.value);
      items.replaceChildren();
      let focus;
      for(const {action,display,editable} of rows){
        const row=document.createElement('li'),name=document.createElement('span'),kbd=document.createElement('kbd'),edit=document.createElement(editable?'button':'span');
        name.textContent=w[action];kbd.textContent=display;
        kbd.dataset.action=action;
        edit.textContent=editable?w.change:w.locked;
        if(editable){
          edit.type='button';edit.dataset.shortcutAction=action;
          edit.setAttribute('aria-label',w.change+': '+w[action]);
          edit.setAttribute('aria-pressed',String(capturing===action));
          edit.addEventListener('click',()=>{
            capturing=capturing===action?null:action;
            say(capturing?'capture':null,capturing);
            render(action);
          });
          if(action===focusAction)focus=edit;
        }
        row.append(name,kbd,edit);items.append(row);
      }
      const query=search.value.trim().toLowerCase(),english=document.documentElement.lang==='en';
      for(const command of featureCommands()){
        if(!command.keys.length)continue;
        const shown=command.keys.map(readable).join(' / ');
        if(query&&![command.ko,command.en,command.keywords,...command.keys,shown].join(' ').toLowerCase().includes(query))continue;
        const row=document.createElement('li'),name=document.createElement('span'),kbd=document.createElement('kbd'),note=document.createElement('span');
        name.textContent=english?command.en:command.ko;kbd.textContent=shown;note.textContent=w.locked;
        row.append(name,kbd,note);items.append(row);
      }
      if(!items.children.length){
        const empty=document.createElement('li');empty.textContent=w.empty;items.append(empty);
      }
      if(focusAction)(focus||search).focus();
    }
    function apply(next,kind,action){
      try{localStorage.setItem(storageKey,JSON.stringify(next));}catch{say('storage');return false;}
      keys=next;capturing=null;syncARIA();say(kind);render(action);
      return true;
    }
    function translate(){
      const w=words();
      trigger.textContent=w.heading;trigger.title=w.heading;
      get('heading').textContent=w.heading;get('hint').textContent=w.hint;
      get('search-label').textContent=w.search;search.placeholder=w.search;
      get('close').textContent=w.close;get('reset').textContent=w.reset;
      items.setAttribute('aria-label',w.list);
      if(dialog.open){render(capturing);if(feedback)say(...feedback);}
    }
    trigger.addEventListener('click',()=>{
      if(dialog.open||document.querySelector('dialog[open]'))return;
      capturing=null;search.value='';say();translate();render();dialog.showModal();search.focus();
    });
    get('close').addEventListener('click',()=>dialog.close());
    get('reset').addEventListener('click',()=>apply({...defaults},'restored'));
    search.addEventListener('input',()=>{capturing=null;say();render();});
    dialog.addEventListener('focusin',e=>{
      if(capturing&&e.target.dataset.shortcutAction!==capturing){
        const previous=items.querySelector('button[aria-pressed="true"]');
        previous?.setAttribute('aria-pressed','false');
        capturing=null;say();
      }
    });
    dialog.addEventListener('keydown',event=>{
      if(!capturing||event.target.dataset.shortcutAction!==capturing||event.isComposing||event.key==='Process'||event.keyCode===229)return;
      if(event.key==='Tab'||event.key==='Escape'||event.key==='Enter')return;
      if(['Shift','Control','Meta','Alt'].includes(event.key))return;
      event.preventDefault();
      if(event.repeat)return;
      const result=validate(keys,capturing,event);
      if(result.reason!=='accepted'){say(result.reason,result.conflict);return;}
      const other=featureCommands().find(c=>c.keys.some(k=>sameKey(k)===result.next[capturing]));
      if(other){say('conflict',null,other);return;}
      apply(result.next,'saved',capturing);
    });
    window.addEventListener('cutstudio:language',translate);
    window.addEventListener('storage',e=>{
      if(e.key!==storageKey&&e.key!==null)return;
      try{keys=fromStorage(JSON.parse(e.newValue));}catch{keys={...defaults};}
      syncARIA();if(dialog.open)render(capturing);
    });
    syncARIA();translate();
  }
  window.CutStudioShortcuts=Object.freeze({mount,freeKeys,readable,current:()=>({...keys}),route:(event,context)=>route(keys,event,context)});
})();
