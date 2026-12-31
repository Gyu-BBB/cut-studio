// One searchable list of video, audio, transition and user effects that can be applied to every scope.
(() => {
  'use strict';
  const KINDS={video:['화면 효과','Video'],audio:['소리 효과','Audio'],transition:['전환','Transitions'],user:['내 효과 묶음','My groups']};
  const SCOPES=['clip','source','track','master'];
  const words=value=>String(value).normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
  /** Items of a kind whose names, aliases or category contain every search word. */
  function search(items,{query='',kind='',favorites=null}={}){
    const terms=words(query).split(' ').filter(Boolean);
    return items.filter(item=>{
      if(kind&&item.kind!==kind||favorites&&!favorites.has(item.id))return false;
      const text=words([...item.names,item.category,item.aliases,item.type].join(' ')),packed=text.replaceAll(' ','');
      return terms.every(term=>text.includes(term))||packed.includes(terms.join(''));
    });
  }
  /** Why an item cannot go to a scope, as [Korean, English], or null. */
  function blocked(item,scope){
    if(item.reason)return [item.reason,item.reason];
    if(item.scopes.includes(scope))return null;
    return item.kind==='transition'?['전환은 클립에만 넣을 수 있어요.','A transition belongs to a clip.']:['이 위치에는 넣을 수 없는 효과예요.','This effect does not support that scope.'];
  }
  const recentList=(recent,id)=>[id,...recent.filter(x=>x!==id)].slice(0,12);
  /** Only plain strings from storage are used again. */
  const strings=(raw,max)=>{try{const v=JSON.parse(raw??'[]');return Array.isArray(v)?v.filter(x=>typeof x==='string'&&x.length<=120).slice(0,max):[];}catch{return [];}};
  const pure={KINDS,search,blocked,recentList,strings};
  if(typeof module==='object'&&module.exports){module.exports=pure;return;}

  const F=window.CutStudioFeatures,MIME='application/x-cut-studio-effect',FAVORITES='cutStudioEffectBrowserFavoritesV1',RECENT='cutStudioEffectBrowserRecentV1',GROUPS='cutStudioEffectGroupsV1';
  F.register('effect-browser',host=>{
    const Scopes=window.CutStudioEffectScopes,Fx=window.CutStudioFx,{node,button,field,input,select,actions}=F.ui;
    const read=key=>{try{return localStorage.getItem(key);}catch{return null;}};
    const write=(key,value)=>{try{localStorage.setItem(key,JSON.stringify(value));return true;}catch{host.notify(host.text('이 브라우저에 저장하지 못했어요.','This browser could not store it.'),true);return false;}};
    let engine=null,favorites=new Set(strings(read(FAVORITES),200)),recent=strings(read(RECENT),12),scope='clip';
    let groups=[];try{const saved=JSON.parse(read(GROUPS)??'[]');if(Array.isArray(saved))groups=saved.filter(g=>g?.schema==='cut-studio.effect-group'&&typeof g.name==='string').slice(0,50);}catch{}

    function items(){
      const aliases=new Map(Fx.catalog().map(x=>[x.type,x.aliases]));
      const rows=(engine??[]).map(e=>({id:e.id,type:e.type,kind:e.kind,names:Array.isArray(e.label)?e.label:[e.label.ko,e.label.en],category:e.category??'',
        aliases:aliases.get(e.type)??'',scopes:e.scopes,params:e.params??[],bits:e.bits,reason:e.available===false?e.reason||'이 PC의 FFmpeg에 필요한 필터가 없어요.':''}));
      return rows.concat(groups.map((g,i)=>({id:'user.'+g.name,type:'user',kind:'user',names:[g.name,g.name],category:'',aliases:'',scopes:SCOPES,params:[],reason:'',group:i})));
    }
    /** The one way to apply an item: buttons, keys, double click, favourites and drops all end here. */
    function apply(item,target){
      const no=blocked(item,target.scope);
      if(no){host.notify(host.text(...no),true);return false;}
      const label=[`효과 추가: ${item.names[0]}`,`Add effect: ${item.names[1]}`];let done=false;
      if(item.kind==='video')done=Scopes.add(target,{effects:[Fx.create(item.type)]},label);
      else if(item.kind==='audio'){
        const unit=window.CutStudioAudioFX.normalize({[item.type]:{enabled:true}})[item.type];
        done=Scopes.add(target,{audioFX:{[item.type]:unit}},label);
      }else if(item.kind==='user'){const g=groups[item.group];done=Scopes.add(target,{effects:g.effects??[],audioFX:g.audioFX??null},label);}
      else done=transition(item,target.id);
      if(done){recent=recentList(recent,item.id);write(RECENT,recent);host.notify(host.text(`${item.names[0]}을(를) 넣었어요.`,`${item.names[1]} added.`));refresh();}
      return done;
    }
    function transition(item,id){
      const {project}=host,clip=project.clips.find(c=>c.id===id);
      const before=clip&&project.clips.filter(c=>c.id!==id&&c.trackId===clip.trackId&&c.kind!=='audio'&&c.start<clip.start&&c.start+c.duration>clip.start+1e-6).sort((a,b)=>b.start-a.start)[0];
      if(!before){host.notify(host.text('전환을 넣으려면 같은 트랙에서 앞 클립과 겹쳐야 해요.','A transition needs an overlap with the previous clip on the same track.'),true);return false;}
      const overlap=Math.min(before.start+before.duration-clip.start,clip.duration),duration=host.frame(Math.min(overlap,1));
      const revision=host.revision;
      host.updateClip(id,{transition:{kind:item.type,fromId:before.id,duration,...(item.type==='matchMove'?{dx:0,dy:0}:{})}});
      return host.revision!==revision;
    }

    // -- Panel. It is not modal, so items can be dragged to the timeline. -------------
    F.ui.style('effect-browser-style','#effect-browser{position:fixed;right:14px;bottom:14px;width:min(390px,calc(100vw - 28px));max-height:min(620px,80vh);display:grid;grid-template-rows:auto auto minmax(0,1fr) auto;gap:8px;padding:12px;background:var(--panel);color:var(--text);border:1px solid var(--line);border-radius:10px;box-shadow:0 12px 40px #0009;z-index:40}'+
      '#effect-browser[hidden]{display:none}#effect-browser header{display:flex;justify-content:space-between;align-items:center}#effect-browser ul{overflow:auto;margin:0;padding:0;list-style:none;display:grid;gap:4px;align-content:start}'+
      '#effect-browser li{display:grid;grid-template-columns:minmax(0,1fr) auto auto;gap:5px;align-items:center;padding:5px;border:1px solid var(--line);border-radius:6px;cursor:grab}#effect-browser li[aria-disabled=true]{cursor:not-allowed;opacity:.7}#effect-browser li:focus-visible{outline:2px solid var(--accent)}'+
      '#effect-browser small{grid-column:1/-1;color:var(--muted);overflow-wrap:anywhere}.fx-drop{outline:2px dashed var(--accent)!important}.fx-favorite-bar{display:flex;gap:4px;flex-wrap:wrap}');
    const panel=node('section');panel.id='effect-browser';panel.hidden=true;document.body.append(panel);
    const state={query:'',kind:'',only:false};let list=null,status=null,bar=null;
    const target=()=>Scopes.targetOf(scope);
    const unit=p=>`${host.text(p.label?.ko??p.key,p.label?.en??p.key)}${p.min!=null?` ${p.min}~${p.max}`:''}${p.unit?' '+p.unit:''}${p.default!=null?host.text(` (기본 ${p.default})`,` (default ${p.default})`):''}`;
    function line(item){
      const no=blocked(item,scope),row=node('li'),fav=favorites.has(item.id);
      row.tabIndex=0;row.dataset.effectId=item.id;row.draggable=!item.reason;row.setAttribute('aria-disabled',String(!!no));
      const star=button(fav?'★':'☆',()=>{if(!favorites.delete(item.id))favorites.add(item.id);write(FAVORITES,[...favorites]);refresh();});
      star.setAttribute('aria-pressed',String(fav));star.setAttribute('aria-label',host.text('즐겨찾기: ','Favourite: ')+host.text(...item.names));
      const params=Array.isArray(item.params)?item.params:Object.entries(item.params).map(([key,p])=>({key,...p}));
      row.append(node('span',null,`${host.text(...item.names)} · ${host.text(...KINDS[item.kind])}`),star,button(host.text('적용','Apply'),()=>apply(item,target()),{disabled:!!no}),
        node('small',null,no?host.text(...no):params.length?params.map(unit).join(', '):host.text('조절할 값이 없어요.','No settings.')));
      row.addEventListener('dblclick',()=>apply(item,target()));
      row.addEventListener('keydown',ev=>{if(ev.target===row&&ev.key==='Enter'){ev.preventDefault();ev.stopPropagation();apply(item,target());}});
      row.addEventListener('dragstart',ev=>{ev.dataTransfer.setData(MIME,item.id);ev.dataTransfer.effectAllowed='copy';});
      return row;
    }
    function refresh(){
      if(panel.hidden)return;
      const all=items(),found=search(all,{query:state.query,kind:state.kind,favorites:state.only?favorites:null});
      if(!state.query&&!state.kind)found.sort((a,b)=>(recent.indexOf(a.id)+1||99)-(recent.indexOf(b.id)+1||99));
      list.replaceChildren(...found.map(line));
      status.textContent=engine?host.text(`${found.length}개를 찾았어요.`,`${found.length} found.`):host.text('효과 목록을 불러오고 있어요.','Loading effects.');
      bar.replaceChildren(...all.filter(i=>favorites.has(i.id)).slice(0,8).map(i=>button(host.text(...i.names),()=>apply(i,target()),{disabled:!!blocked(i,scope)})));
    }
    function build(){
      const query=input('search',state.query,{maxLength:96}),kind=select([['',host.text('전체','All')],...Object.entries(KINDS).map(([k,n])=>[k,host.text(...n)])],state.kind);
      const where=select(SCOPES.map(s=>[s,host.text(...Scopes.NAMES[s])]),scope),only=input('checkbox',state.only);
      query.addEventListener('input',()=>{state.query=query.value;refresh();});kind.addEventListener('change',()=>{state.kind=kind.value;refresh();});
      where.addEventListener('change',()=>{scope=where.value;refresh();});only.addEventListener('change',()=>{state.only=only.checked;refresh();});
      const head=node('header');head.append(node('h2',null,host.text('효과 브라우저','Effect browser')),button(host.text('닫기','Close'),()=>{panel.hidden=true;}));
      const top=node('div');status=node('p','ceiHint');status.setAttribute('role','status');bar=node('div','fx-favorite-bar');
      const master=node('div','ceiHint',host.text('마스터에 넣으려면 여기에 놓으세요.','Drop here for the master.'));droppable(master,()=>({scope:'master',id:null}));
      top.append(field(host.text('효과 검색','Search effects'),query),field(host.text('종류','Type'),kind),field(host.text('넣을 위치','Apply to'),where),field(host.text('즐겨찾기만','Favourites only'),only,{inline:true}),bar,status);
      list=node('ul');list.setAttribute('aria-label',host.text('효과 목록','Effects'));
      const foot=node('div');foot.append(master,actions(button(host.text('현재 효과를 묶음으로 저장','Save current effects as a group'),saveGroup),button(host.text('묶음 가져오기','Import group'),importGroup),button(host.text('묶음 내보내기','Export groups'),exportGroups)));
      panel.setAttribute('aria-label',host.text('효과 브라우저','Effect browser'));panel.replaceChildren(head,top,list,foot);refresh();return query;
    }
    async function open(){
      panel.hidden=false;build().focus();
      if(engine)return;
      try{engine=(await host.api('/api/x/effect-catalog')).effects;refresh();}catch(error){host.alertError(error);}
    }
    // -- Groups -------------------------------------------------------------------------
    async function keep(raw){
      const {group}=await host.json('/api/x/effect-group',{group:raw});
      const next=[...groups.filter(g=>g.name!==group.name),group];
      if(next.length>50)throw Error(host.text('효과 묶음은 50개까지 저장할 수 있어요.','Up to 50 groups can be stored.'));
      if(write(GROUPS,next)){groups=next;refresh();host.notify(host.text(`'${group.name}' 묶음을 저장했어요.`,`Group '${group.name}' saved.`));}
    }
    let saving=null;
    const saveBox=F.ui.dialog({id:'effect-group-save',ko:'효과 묶음 저장',en:'Save effect group',build(body,api){
      const name=input('text','',{maxLength:60});
      const store=()=>keep({schema:'cut-studio.effect-group',version:1,name:name.value,...saving}).then(()=>api.close(),host.alertError);
      body.append(field(host.text('이름','Name'),name),actions(button(host.text('저장','Save'),store,{primary:true})));
    }});
    function saveGroup(){
      const at=target(),stack=Scopes.stackOf(host.project,at.scope,at.id),rows={...(stack?.effects?.length?{effects:host.clone(stack.effects)}:{}),...(stack?.audioFX?{audioFX:Scopes.rounded(stack.audioFX)}:{})};
      if(!Object.keys(rows).length){host.notify(host.text('저장할 효과가 없어요.','There are no effects to save.'),true);return;}
      saving=rows;saveBox.open();
    }
    function importGroup(){
      const file=input('file');file.accept='.json,application/json';
      file.addEventListener('change',async()=>{
        try{if(file.files[0].size>262144)throw Error(host.text('파일이 너무 커요.','The file is too large.'));await keep(JSON.parse(await file.files[0].text()));}
        catch(error){host.alertError(error instanceof SyntaxError?Error(host.text('효과 묶음 파일을 읽지 못했어요.','The group file could not be read.')):error);}
      });file.click();
    }
    function exportGroups(){
      if(!groups.length){host.notify(host.text('내보낼 묶음이 없어요.','There are no groups to export.'),true);return;}
      for(const group of groups){
        const url=URL.createObjectURL(new Blob([JSON.stringify(group,null,2)],{type:'application/json'})),a=node('a');
        a.href=url;a.download=group.name.replace(/[^\p{L}\p{N} _-]/gu,'_')+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
      }
    }
    // -- Drops --------------------------------------------------------------------------
    function droppable(element,where){
      const ours=ev=>ev.dataTransfer?.types.includes(MIME);
      element.addEventListener('dragover',ev=>{if(ours(ev)){ev.preventDefault();ev.stopPropagation();ev.dataTransfer.dropEffect='copy';element.classList.add('fx-drop');}});
      element.addEventListener('dragleave',()=>element.classList.remove('fx-drop'));
      element.addEventListener('drop',ev=>{
        element.classList.remove('fx-drop');if(!ours(ev))return;
        ev.preventDefault();ev.stopPropagation();
        const item=items().find(i=>i.id===ev.dataTransfer.getData(MIME));if(item)apply(item,where());
      });
    }
    F.on('clipNode',({node:element,clip})=>{const id=clip.id;droppable(element,()=>({scope:'clip',id}));});
    F.on('trackRow',({head,track})=>{const id=track.id;if(head)droppable(head,()=>({scope:'track',id}));});
    F.on('selection',refresh);F.ui.onLanguage(()=>{if(!panel.hidden)build();});
    F.command({id:'effect-browser',ko:'효과 브라우저',en:'Effect browser',group:'effects',keys:'Mod+Alt+E',keywords:'효과 검색 즐겨찾기 전환 오디오 effects library favourites',run:open});
  });
})();
