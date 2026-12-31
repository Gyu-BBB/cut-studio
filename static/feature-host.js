// Shared extension points for editor features.
// Loaded before every feature module and before editor.js. A feature module calls
// CutStudioFeatures.register(id, mount); editor.js calls start(host) once, when the
// editor is ready, and every mount receives that same host object.
(() => {
  'use strict';
  const GROUPS=Object.freeze({
    edit:['편집','Edit'],timeline:['타임라인','Timeline'],view:['모니터·재생','Monitor and playback'],
    media:['미디어','Media'],effects:['효과','Effects'],text:['제목·자막','Titles and captions'],
    audio:['오디오','Audio'],project:['프로젝트','Project'],output:['출력','Output']
  });
  const MODIFIERS=['Mod','Shift','Alt'];
  // "Mod" is Command on macOS and Control elsewhere. Both are accepted so the
  // same project can be driven from an external keyboard.
  function parseKeys(text){
    if(typeof text!=='string'||!text)return null;
    const parts=text.split('+'),key=parts.pop()||'+',mods=new Set(parts);
    if(parts.some(p=>!MODIFIERS.includes(p))||mods.size!==parts.length)return null;
    return {key:key.length===1?key.toLowerCase():key,mod:mods.has('Mod'),shift:mods.has('Shift'),alt:mods.has('Alt')};
  }
  const keyId=k=>[k.mod?'Mod':'',k.shift?'Shift':'',k.alt?'Alt':'',k.key].filter(Boolean).join('+');
  function eventKey(ev){
    if(ev.isComposing||ev.key==='Process'||ev.keyCode===229)return null;
    // Match the physical letter/digit so a Korean input source still works.
    const code=/^Key([A-Z])$/.exec(ev.code||'')?.[1].toLowerCase()??/^Digit([0-9])$/.exec(ev.code||'')?.[1];
    const key=code??(ev.code==='Space'?'Space':ev.key?.length===1?ev.key.toLowerCase():ev.key);
    if(!key)return null;
    return keyId({key,mod:ev.metaKey!==ev.ctrlKey,shift:!!ev.shiftKey,alt:!!ev.altKey});
  }
  function createRegistry(report=(where,error)=>console.error('[feature]',where,error)){
    const modules=[],listeners=new Map(),filters=new Map(),commands=new Map(),keys=new Map(),rootFields=new Set();
    let host=null;
    const guard=(where,fn)=>{try{return fn();}catch(error){report(where,error);return undefined;}};
    const push=(map,name,fn,order)=>{
      const rows=map.get(name)??[];rows.push({fn,order});rows.sort((a,b)=>a.order-b.order);map.set(name,rows);
      return ()=>{const i=rows.findIndex(r=>r.fn===fn);if(i>=0)rows.splice(i,1);};
    };
    const on=(name,fn,order=100)=>push(listeners,name,fn,order);
    const addFilter=(name,fn,order=100)=>push(filters,name,fn,order);
    function emit(name,detail){for(const {fn} of [...listeners.get(name)??[]])guard(name,()=>fn(detail));}
    // Every filter receives the current value and must return the next one.
    // A filter that throws, or returns undefined, leaves the value as it was.
    function filter(name,value,...rest){
      for(const {fn} of [...filters.get(name)??[]]){
        const next=guard(name,()=>fn(value,...rest));
        if(next!==undefined)value=next;
      }
      return value;
    }
    const mountOne=m=>guard('mount '+m.id,()=>m.mount(host));
    function register(id,mount,order=100){
      if(typeof id!=='string'||!/^[a-z][a-z0-9-]{1,48}$/.test(id)||typeof mount!=='function')throw Error('Invalid feature module.');
      if(modules.some(m=>m.id===id))throw Error('Duplicate feature module: '+id);
      const row={id,mount,order};modules.push(row);
      if(host)mountOne(row);
    }
    function start(value){
      if(host)throw Error('Features already started.');
      host=value;
      for(const m of [...modules].sort((a,b)=>a.order-b.order))mountOne(m);
      return host;
    }
    function command(row){
      const {id,ko,en,group='edit',run,keywords='',enabled=()=>true,repeat=false}=row;
      if(typeof id!=='string'||!/^[a-z][a-z0-9.-]{1,60}$/.test(id)||commands.has(id)||!ko||!en||typeof run!=='function'||!Object.hasOwn(GROUPS,group))
        throw Error('Invalid feature command: '+id);
      const bound=[];
      for(const text of [row.keys].flat().filter(Boolean)){
        const parsed=parseKeys(text);
        if(!parsed)throw Error('Invalid shortcut for '+id+': '+text);
        const name=keyId(parsed);
        if(keys.has(name))throw Error('Shortcut already used by '+keys.get(name)+': '+text);
        keys.set(name,id);bound.push(text);
      }
      commands.set(id,Object.freeze({id,ko,en,group,run,keywords,enabled,repeat,keys:Object.freeze(bound),hidden:row.hidden===true}));
      return id;
    }
    const isEnabled=c=>guard('enabled '+c.id,()=>c.enabled())!==false;
    function run(id){
      const c=commands.get(id);
      if(!c||!isEnabled(c))return false;
      guard('command '+id,()=>{
        const result=c.run();
        result?.catch?.(error=>report('command '+id,error));
      });
      return true;
    }
    // context: {textEntry, dialogOpen, nativeSpace, nativeArrows}. Returns true when handled.
    function key(ev,context={}){
      if(ev.defaultPrevented||context.textEntry||context.dialogOpen)return false;
      const name=eventKey(ev),id=name&&keys.get(name);
      if(!id)return false;
      if(context.nativeArrows&&/Arrow(Left|Right|Up|Down)$/.test(name)&&!ev.metaKey&&!ev.ctrlKey&&!ev.altKey)return false;
      const c=commands.get(id);
      if(ev.repeat&&!c.repeat){ev.preventDefault();return true;}
      if(!isEnabled(c))return false;
      ev.preventDefault();run(id);return true;
    }
    return Object.freeze({
      GROUPS,register,start,on,addFilter,emit,filter,command,run,key,
      commands:()=>[...commands.values()],isEnabled,
      declareRootField:name=>{rootFields.add(name);},rootFields,
      get host(){return host;}
    });
  }
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze({createRegistry,parseKeys,keyId,eventKey,GROUPS});return;}

  const registry=createRegistry();
  const english=()=>document.documentElement.lang==='en';
  const pick=pair=>pair[english()?1:0];
  const node=(tag,cls,text)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(text!=null)n.textContent=text;return n;};
  function style(id,css){
    if(document.getElementById('style-'+id))return;
    const s=node('style');s.id='style-'+id;s.textContent=css;document.head.append(s);
  }
  style('feature-host',`
.feature-dialog{width:min(620px,calc(100vw - 24px));max-height:calc(100dvh - 32px);padding:0;background:#1e1f27;color:var(--text);border:1px solid #4b465b;border-radius:14px;box-shadow:0 22px 75px #0009}
.feature-dialog.is-wide{width:min(980px,calc(100vw - 24px))}
.feature-dialog::backdrop{background:#08090cbe}
.feature-dialog>header{position:sticky;top:0;z-index:1;display:flex;align-items:center;justify-content:space-between;gap:10px;padding:12px 18px;background:#22232c;border-bottom:1px solid #3a3d49}
.feature-dialog>header h2{font-size:15px;margin:0}
.feature-body{display:grid;gap:12px;padding:14px 18px;font-size:12px}
.feature-body p{margin:0;line-height:1.5;color:var(--muted)}
.feature-body label{display:grid;gap:5px}
.feature-body label.is-inline{display:flex;align-items:center;gap:7px}
.feature-body :is(input:not([type=checkbox]):not([type=radio]):not([type=range]),select,textarea){width:100%;padding:6px 8px;background:#14151c;color:var(--text);border:1px solid #464454;border-radius:6px;font:inherit}
.feature-body fieldset{border:1px solid #3a3d49;border-radius:8px;padding:10px 12px;display:grid;gap:9px;min-width:0}
.feature-body ul{margin:0;padding:0;list-style:none;display:grid;gap:6px;max-height:44vh;overflow:auto}
.feature-body li{display:flex;align-items:center;gap:8px;padding:7px 9px;border:1px solid #343742;border-radius:7px;background:#191b22}
.feature-body li>.grow{flex:1;min-width:0;overflow-wrap:anywhere}
.feature-actions{display:flex;flex-wrap:wrap;gap:8px;justify-content:flex-end}
.feature-status{min-height:1.4em;margin:0;padding:0 18px 12px;font-size:12px;color:#cfc6ff}
.feature-status[data-state=error]{color:#ffbcae}
.feature-dialog button,.feature-menu button,.feature-button{border:1px solid #464454;border-radius:7px;background:#2a2c36;color:var(--text);padding:6px 11px;font-size:12px}
.feature-dialog button.primary{background:var(--accent-strong);border-color:#a48bf0;color:#fff}
.feature-dialog button.danger{border-color:#a85a55;color:#ffc9c2}
.feature-dialog button:disabled,.feature-menu button:disabled{opacity:.5;cursor:default}
.feature-dialog :is(button,input,select,textarea,summary):focus-visible,.feature-menu button:focus-visible,.feature-button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.feature-menu{position:fixed;z-index:60;width:min(340px,calc(100vw - 20px));max-height:min(70dvh,620px);overflow:auto;padding:8px;background:#1e1f27;border:1px solid #4b465b;border-radius:11px;box-shadow:0 18px 55px #000a}
.feature-menu[hidden]{display:none}
.feature-menu h3{margin:9px 8px 4px;font-size:11px;color:var(--muted);font-weight:640}
.feature-menu button{display:flex;width:100%;justify-content:space-between;gap:12px;border-color:transparent;background:transparent;text-align:start}
.feature-menu button:hover:not(:disabled){background:#312c44}
.feature-menu kbd{font:10px var(--mono);color:var(--muted);white-space:nowrap}
`);
  const relabel=new Set();
  window.addEventListener('cutstudio:language',()=>{for(const fn of [...relabel])fn();});
  // One consistent accessible dialog. `build(body, api)` runs on every open and on a
  // language change while open, so features render from current state each time.
  function dialog({id,ko,en,wide=false,build,onClose}){
    const root=node('dialog','feature-dialog'+(wide?' is-wide':''));root.id=id;
    const head=node('header'),title=node('h2'),close=node('button',null,'×'),body=node('div','feature-body'),status=node('p','feature-status');
    title.id=id+'-title';root.setAttribute('aria-labelledby',title.id);close.type='button';
    status.setAttribute('role','status');status.setAttribute('aria-live','polite');
    head.append(title,close);root.append(head,body,status);document.body.append(root);
    let back=null;
    const api={
      root,body,status,
      say(text,error=false){status.textContent=text??'';status.dataset.state=error?'error':'normal';},
      refresh(){body.replaceChildren();build?.(body,api);},
      open(){
        if(root.open)return;
        back=document.activeElement instanceof HTMLElement?document.activeElement:null;
        api.say('');label();api.refresh();root.showModal();
      },
      close(){if(root.open)root.close();},
      get isOpen(){return root.open;}
    };
    function label(){title.textContent=pick([ko,en]);close.title=pick(['닫기','Close']);close.setAttribute('aria-label',close.title);}
    close.addEventListener('click',api.close);
    root.addEventListener('close',()=>{onClose?.();if(back?.isConnected)back.focus();back=null;});
    relabel.add(()=>{label();if(root.open)api.refresh();});label();
    return api;
  }
  // Small builders that keep labels, focus rings and types consistent.
  const ui=Object.freeze({
    node,style,pick,dialog,
    button(text,run,{primary=false,danger=false,disabled=false}={}){
      const b=node('button',[primary?'primary':'',danger?'danger':''].filter(Boolean).join(' '),text);b.type='button';b.disabled=disabled;
      b.addEventListener('click',run);return b;
    },
    field(text,input,{inline=false}={}){
      const l=node('label',inline?'is-inline':'');
      if(inline)l.append(input,node('span',null,text));else l.append(node('span',null,text),input);
      return l;
    },
    input(type,value,props={}){
      const i=node('input');i.type=type;
      if(type==='checkbox'||type==='radio')i.checked=value===true;else if(value!=null)i.value=value;
      return Object.assign(i,props);
    },
    select(rows,value){
      const s=node('select');
      for(const [v,text,disabled] of rows){const o=node('option',null,text);o.value=v;o.disabled=disabled===true;s.append(o);}
      if(value!=null)s.value=value;
      return s;
    },
    actions(...children){const n=node('div','feature-actions');n.append(...children);return n;},
    onLanguage(fn){relabel.add(fn);return ()=>relabel.delete(fn);}
  });
  function mountMenu(){
    const anchor=document.querySelector('.timeline-toolbar .zoom'),bar=anchor?.parentElement;
    if(!bar||document.getElementById('feature-menu-open'))return;
    const group=node('div','tool-group'),open=node('button');open.id='feature-menu-open';open.type='button';
    open.setAttribute('aria-haspopup','menu');open.setAttribute('aria-expanded','false');open.setAttribute('aria-controls','feature-menu');
    const menu=node('div','feature-menu');menu.id='feature-menu';menu.hidden=true;menu.setAttribute('role','menu');
    group.append(open);bar.insertBefore(group,anchor);document.body.append(menu);
    const label=()=>{open.textContent=pick(['기능 메뉴','Features']);menu.setAttribute('aria-label',open.textContent);};
    const mac=/Mac|iPhone|iPad/.test(navigator.platform||'');
    const shown=text=>text.split('+').map(p=>p==='Mod'?(mac?'⌘':'Ctrl'):p==='Shift'?(mac?'⇧':'Shift'):p==='Alt'?(mac?'⌥':'Alt'):({ArrowLeft:'←',ArrowRight:'→',ArrowUp:'↑',ArrowDown:'↓'})[p]??p.toUpperCase()).join(mac?'':'+');
    function draw(){
      menu.replaceChildren();
      for(const [groupId,names] of Object.entries(GROUPS)){
        const rows=registry.commands().filter(c=>c.group===groupId&&!c.hidden);
        if(!rows.length)continue;
        menu.append(node('h3',null,pick(names)));
        for(const c of rows){
          const b=node('button',null);b.type='button';b.setAttribute('role','menuitem');b.dataset.command=c.id;b.disabled=!registry.isEnabled(c);
          b.append(node('span',null,pick([c.ko,c.en])));
          if(c.keys.length)b.append(node('kbd',null,c.keys.map(shown).join(' / ')));
          b.addEventListener('click',()=>{hide(true);registry.run(c.id);});menu.append(b);
        }
      }
    }
    function hide(focus=false){if(menu.hidden)return;menu.hidden=true;open.setAttribute('aria-expanded','false');if(focus)open.focus();}
    function show(){
      draw();menu.hidden=false;open.setAttribute('aria-expanded','true');
      const box=open.getBoundingClientRect(),w=menu.offsetWidth,h=menu.offsetHeight;
      menu.style.left=Math.max(8,Math.min(innerWidth-w-8,box.left))+'px';
      menu.style.top=(box.top-h-6>8?box.top-h-6:Math.max(8,Math.min(innerHeight-h-8,box.bottom+6)))+'px';
      menu.querySelector('button:not(:disabled)')?.focus();
    }
    open.addEventListener('click',()=>menu.hidden?show():hide(true));
    menu.addEventListener('keydown',ev=>{
      const rows=[...menu.querySelectorAll('button:not(:disabled)')],at=rows.indexOf(document.activeElement);
      const step={ArrowDown:1,ArrowUp:-1}[ev.key];
      if(ev.key==='Escape'){ev.preventDefault();ev.stopPropagation();hide(true);}
      else if(step&&rows.length){ev.preventDefault();rows[(at+step+rows.length)%rows.length].focus();}
      else if(ev.key==='Home'||ev.key==='End'){ev.preventDefault();rows.at(ev.key==='Home'?0:-1)?.focus();}
      else if(ev.key==='Tab')hide();
    });
    document.addEventListener('pointerdown',ev=>{if(!menu.hidden&&!menu.contains(ev.target)&&!open.contains(ev.target))hide();},true);
    window.addEventListener('cutstudio:language',()=>{label();if(!menu.hidden)draw();});
    label();
  }
  window.CutStudioFeatures=Object.freeze({
    GROUPS,register:registry.register,on:registry.on,addFilter:registry.addFilter,emit:registry.emit,filter:registry.filter,
    command:registry.command,commands:registry.commands,isEnabled:registry.isEnabled,run:registry.run,key:registry.key,
    declareRootField:registry.declareRootField,rootFields:registry.rootFields,ui,
    get host(){return registry.host;},
    start(host){registry.start(host);mountMenu();return host;}
  });
})();
