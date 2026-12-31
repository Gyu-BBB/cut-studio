/* Project-local media organization: no network or paths in the bin. */
(function(root){
 'use strict';
 const MAX=40, NAME_LIMIT=48;
 const labels={
  ko:{search:'이름·태그·설명 검색',clear:'검색 지우기',choose:'미디어 폴더 선택',all:'모든 미디어',unfiled:'폴더 없음',manage:'폴더 정리',
      manageHint:'프로젝트에만 저장됩니다. 로컬 파일과 타임라인은 바뀌지 않아요.',close:'닫기',folders:'관리할 폴더',name:'폴더 이름',
      add:'폴더 만들기',rename:'이름 변경',remove:'폴더 지우기',move:'선택 미디어 이동',destination:'이동할 폴더',selectItems:'옮길 미디어',
      assetsEmpty:'옮길 미디어가 없어요.',notFound:'현재 필터에 맞는 미디어가 없어요.',
      noFolders:'만든 폴더가 없어요.',duplicate:'같은 이름의 폴더가 있어요.',emptyName:'폴더 이름을 입력하세요.',
      max:'폴더는 최대 40개까지 만들 수 있어요.',noSelect:'옮길 미디어를 선택하세요.',
      type:'미디어 종류',allTypes:'모든 종류',video:'영상',audio:'오디오',image:'이미지',
      videoAudio:'영상 + 오디오',videoImage:'영상 + 이미지',audioImage:'오디오 + 이미지',third:'미디어 3차 정렬',noThird:'3차 정렬 없음',
      ratingDesc:'별점 높은 순서',ratingAsc:'별점 낮은 순서',dateDesc:'최근 촬영일 순서',dateAsc:'오래된 촬영일 순서',tagAsc:'태그 이름 순서',descriptionAsc:'설명 가나다 순서',
      chips:'적용된 필터',reset:'필터 모두 초기화',removeChip:'필터 빼기: ',folderChip:'폴더: ',typeChip:'종류: ',searchChip:'검색: ',details:'선택한 미디어 정보',tags:'태그와 열 관리',
      usage:'타임라인 직접 사용',allUsage:'사용 여부 전체',used:'타임라인에서 사용',unused:'타임라인에서 미사용',
      usageUnavailable:'현재 프로젝트의 직접 사용 여부를 확인할 수 없어 필터를 해제했어요.',
      sort:'미디어 1차 정렬',secondary:'미디어 2차 정렬',original:'프로젝트 순서',noSecondary:'2차 정렬 없음',nameAsc:'이름 오름차순',nameDesc:'이름 내림차순',durationDesc:'원본 길이 긴 순서',durationAsc:'원본 길이 짧은 순서',typeAsc:'영상 → 오디오 → 이미지',

      count:(shown,total)=>shown+' / '+total+'개 표시',moved:n=>n+'개 미디어를 정리했어요.',
      created:'폴더를 만들었어요.',renamed:'폴더 이름을 바꿨어요.',removed:'폴더를 지웠어요. 미디어는 그대로 남아 있어요.'},
  en:{search:'Search names, tags and descriptions',clear:'Clear search',choose:'Choose media folder',all:'All media',unfiled:'Unfiled',manage:'Organize folders',
      manageHint:'Saved only in this project. Local files and timeline clips stay unchanged.',close:'Close',folders:'Folder to manage',name:'Folder name',
      add:'Create folder',rename:'Rename',remove:'Remove folder',move:'Move selected media',destination:'Destination folder',selectItems:'Media to move',
      assetsEmpty:'There is no media to move.',notFound:'No media matches the current filters.',
      noFolders:'No folders created.',duplicate:'A folder with that name already exists.',emptyName:'Enter a folder name.',
      max:'You can create up to 40 folders.',noSelect:'Select media to move.',
      type:'Media type',allTypes:'All types',video:'Video',audio:'Audio',image:'Image',
      videoAudio:'Video + audio',videoImage:'Video + image',audioImage:'Audio + image',third:'Third media sort',noThird:'No third sort',
      ratingDesc:'Highest rating first',ratingAsc:'Lowest rating first',dateDesc:'Newest shooting date',dateAsc:'Oldest shooting date',tagAsc:'Tag name',descriptionAsc:'Description',
      chips:'Active filters',reset:'Reset all filters',removeChip:'Remove filter: ',folderChip:'Folder: ',typeChip:'Type: ',searchChip:'Search: ',details:'Details of selected media',tags:'Manage tags and columns',
      usage:'Direct timeline usage',allUsage:'All usage',used:'Used on timeline',unused:'Not used on timeline',
      usageUnavailable:'Direct timeline usage cannot be determined; the filter is disabled.',
      sort:'Sort media',secondary:'Secondary media sort',original:'Project order',noSecondary:'No secondary sort',nameAsc:'Name ascending',nameDesc:'Name descending',durationDesc:'Longest source duration',durationAsc:'Shortest source duration',typeAsc:'Video → Audio → Image',

      count:(shown,total)=>shown+' / '+total+' shown',moved:n=>'Organized '+n+' media items.',
      created:'Folder created.',renamed:'Folder renamed.',removed:'Folder removed. Its media is still available.'}
 };
 const language=()=>labels[document.documentElement.lang==='en'?'en':'ko'];
 const comparison=v=>String(v??'').normalize('NFKC').toLowerCase().trim();
 const folderKey=v=>String(v??'').normalize('NFC').toLowerCase().trim();
 const cleaned=v=>Array.from(v.normalize('NFC').replace(/[\p{C}\p{Z}]/gu,c=>c===' '?c:'').trim()).slice(0,NAME_LIMIT).join('').trim();
 const el=(tag,parent,className)=>{
   const node=document.createElement(tag);if(className)node.className=className;parent?.append(node);return node;
 };
 const withText=(tag,parent,value,className)=>{
   const n=el(tag,parent,className);n.textContent=value;return n;
 };
 const opts=(select,items,value)=>{
   select.replaceChildren();
   for(const [k,v] of items){
     const o=withText('option',select,v);o.value=k;
   }
   select.value=items.some(([k])=>k===value)?value:items[0]?.[0]??'';
 };
 function data(project){
   const b=project.mediaBin;
   return {folders:Array.isArray(b?.folders)?b.folders:[],assignments:new Map(Object.entries(b?.assignments??{}))};
 }
 // View-only projection. Direct usage is shared with the existing
 // ordinary asset-usage graph, not inferred from hidden cards or names.
 const families={nameAsc:'name',nameDesc:'name',durationDesc:'duration',durationAsc:'duration',typeAsc:'type',
   ratingDesc:'rating',ratingAsc:'rating',dateDesc:'date',dateAsc:'date',tagAsc:'tag',descriptionAsc:'description'};
 const sortKeys=Object.keys(families);
 const types=['video','audio','image','video+audio','video+image','audio+image'];
 const sortFamily=k=>Object.hasOwn(families,k)?families[k]:null;
 const allowedSecondary=(primary,secondary)=>!!sortFamily(primary)&&!!sortFamily(secondary)&&sortFamily(primary)!==sortFamily(secondary);
 const cmp=(a,b)=>a<b?-1:a>b?1:0;
 // Folding a name is the slow part of a sort, so it happens once per asset.
 const nameKeys=new WeakMap();
 function nameKey(asset){
   let known=nameKeys.get(asset);
   if(known?.name!==asset.name)nameKeys.set(asset,known={name:asset.name,key:comparison(asset.name)});
   return known.key;
 }
 function sortCompare(k,a,b){
   if(k==='nameAsc'||k==='nameDesc'){const r=cmp(nameKey(a),nameKey(b));return k==='nameAsc'?r:-r;}
   if(k==='durationAsc'||k==='durationDesc'){
     const timed=a=>a.type!=='image'&&typeof a.duration==='number'&&Number.isFinite(a.duration)&&a.duration>0?a.duration:null;
     const x=timed(a),y=timed(b);
     // Missing/untimed values always follow timed values in either direction.
     return x===null?(y===null?0:1):y===null?-1:k==='durationAsc'?cmp(x,y):cmp(y,x);
   }
   if(k==='typeAsc'){
     const rank=a=>a.type==='video'?0:a.type==='audio'?1:a.type==='image'?2:3;
     return cmp(rank(a),rank(b));
   }
   return 0;
 }
 // `meta` is an optional {accepts(asset), text(asset), compare(sort,a,b)} view of the bin metadata.
 function viewAssets(p,{folder='all',query='',type='all',usage='all',sort='original',secondary='original',third='original',meta=null}={},graph=null){
   const b=data(p),assets=p.assets;
   const available=p.version===1&&!Object.hasOwn(p,'nestedTimeline')&&!Object.hasOwn(p,'clipGroups')&&
     graph?.projectId===p.id&&graph.fps===p.fps&&graph.rows instanceof Map&&graph.rows.size===assets.length&&
     assets.every(a=>Array.isArray(graph.rows.get(a.id)));
   // Fail open for visibility (never mark an unknown source unused).
   const use=available?usage:'all',q=comparison(query);
   const shown=assets.filter(a=>{
     const compartment=b.assignments.get(a.id);
     return (folder==='all'||(folder==='unfiled'?!compartment:compartment===folder))
       &&(!q||(meta?meta.text(a):nameKey(a)).includes(q))
       &&(type==='all'||type.split('+').includes(a.type))
       &&(!meta||meta.accepts(a))
       &&(use==='all'||(use==='used'?graph.rows.get(a.id).length>0:use==='unused'&&graph.rows.get(a.id).length===0));
   });
   if(sortFamily(sort)){
     const second=allowedSecondary(sort,secondary)?secondary:'original';
     const last=second!=='original'&&allowedSecondary(sort,third)&&allowedSecondary(second,third)?third:'original';
     const by=(k,a,b)=>sortCompare(k,a,b)||(meta?.compare(k,a,b)??0);
     // Stable JavaScript sort preserves the project's authored order on ties.
     shown.sort((a,b)=>by(sort,a,b)||by(second,a,b)||by(last,a,b));
   }
   return {assets:shown,usageAvailable:!!available};
 }
 function mount({getProject,commit,refresh,getUsageGraph=()=>null}){
   const list=document.getElementById('asset-list');
   if(!list)return null;
   const parent=list.parentElement, bar=el('div',null,'media-bin-bar');
   parent.insertBefore(bar,list);
   const searchRow=el('div',bar,'media-bin-searchrow');
   const search=el('input',searchRow);search.type='search';search.id='media-bin-search';search.maxLength=120;search.spellcheck=false;search.autocomplete='off';
   const clear=withText('button',searchRow,'×');clear.id='media-bin-clear';clear.type='button';clear.hidden=true;
   const nav=el('div',bar,'media-bin-nav');
   const choose=el('select',nav);choose.id='media-bin-folder';
   const manage=el('button',nav);manage.id='media-bin-manage';manage.type='button';manage.setAttribute('aria-haspopup','dialog');
   const filterRow=el('div',bar,'media-bin-nav');
   const typeSelect=el('select',filterRow);typeSelect.id='media-bin-type';
   const usageSelect=el('select',filterRow);usageSelect.id='media-bin-usage';
   const sortRow=el('div',bar,'media-bin-nav');
   const sortSelect=el('select',sortRow);sortSelect.id='media-bin-sort';
   const secondRow=el('div',bar,'media-bin-nav'),secondSelect=el('select',secondRow);secondSelect.id='media-bin-secondary-sort';
   const thirdSelect=el('select',secondRow);thirdSelect.id='media-bin-third-sort';
   const metadata=root?.CutStudioBinMetadata??null;
   const panel=metadata?.filterPanel(bar,{changed:()=>{remember();refresh();}})??null;
   const chips=el('div',bar,'media-bin-chips');chips.setAttribute('role','group');chips.hidden=true;
   const filterStatus=el('p',bar,'media-bin-hint');filterStatus.id='media-bin-filter-status';
   filterStatus.setAttribute('role','status');filterStatus.hidden=true;
   const count=el('output',bar,'media-bin-count');count.id='media-bin-count';count.setAttribute('aria-live','polite');
   const dialog=el('dialog',document.body);dialog.id='media-bin-dialog';dialog.setAttribute('aria-labelledby','media-bin-heading');
   const header=el('header',dialog,'modal-head'), heading=el('h2',header);heading.id='media-bin-heading';
   const closer=withText('button',header,'×');closer.type='button';closer.id='media-bin-close';
   const content=el('div',dialog,'media-bin-content');
   const hint=el('p',content,'media-bin-hint');
   const row=el('div',content,'media-bin-actions'), managed=el('select',row);managed.id='media-bin-managed';
   const remove=el('button',row);remove.id='media-bin-remove';remove.type='button';
   const names=el('form',content,'media-bin-actions'), name=el('input',names);name.id='media-bin-name';name.maxLength=NAME_LIMIT*2;
   const add=el('button',names);add.id='media-bin-add';add.type='submit';
   const rename=el('button',names);rename.id='media-bin-rename';rename.type='button';
   const section=el('fieldset',content,'media-bin-file-section'), legend=el('legend',section);
   const assetList=el('div',section,'media-bin-files');assetList.id='media-bin-files';
   const moveRow=el('div',section,'media-bin-actions'), target=el('select',moveRow);target.id='media-bin-target';
   const move=el('button',moveRow);move.id='media-bin-move';move.type='button';
   const status=el('p',content,'media-bin-message');status.setAttribute('role','status');
   let current='all', projectId=null, query='', pending=null, managedId='', destination='unfiled', checked=new Set(), message=null, messageIsError=false;
   let typeFilter='all',usageFilter='all',sortMode='original',secondMode='original',thirdMode='original',chipSignature='';
   // The filters and the sorting of each project are kept in this browser, the text search is not.
   const STORE='cutStudioBinFilters-v1',KEEP=40;
   function stored(){
     try{const all=JSON.parse(localStorage.getItem(STORE));return all&&typeof all==='object'&&!Array.isArray(all)?all:{};}catch{return {};}
   }
   function remember(){
     if(!metadata||!projectId)return;
     const all=stored();delete all[projectId];
     all[projectId]={folder:current,type:typeFilter,usage:usageFilter,sort:sortMode,second:secondMode,third:thirdMode,meta:panel.state};
     try{localStorage.setItem(STORE,JSON.stringify(Object.fromEntries(Object.entries(all).slice(-KEEP))));}catch{}
   }
   const setText=(n,text)=>{if(n.textContent!==text)n.textContent=text;};
   function report(key,isError=false,...args){
     message=[key,args];messageIsError=isError;
     const t=language(), str=t[key];status.textContent=typeof str==='function'?str(...args):(str??'');
     status.classList.toggle('is-error',isError);
   }
   // Rating, date, tag and description need the metadata module.
   const usableSorts=()=>sortKeys.filter(k=>metadata||['name','duration','type'].includes(families[k]));
   function syncSecondary(){
     const t=language();
     if(!allowedSecondary(sortMode,secondMode))secondMode='original';
     const choices=usableSorts().filter(k=>allowedSecondary(sortMode,k)).map(k=>[k,t[k]]);
     opts(secondSelect,[['original',t.noSecondary],...choices],secondMode);
     secondSelect.disabled=!sortFamily(sortMode);
     if(!allowedSecondary(sortMode,thirdMode)||!allowedSecondary(secondMode,thirdMode))thirdMode='original';
     opts(thirdSelect,[['original',t.noThird],...choices.filter(([k])=>allowedSecondary(secondMode,k))],thirdMode);
     thirdSelect.disabled=!sortFamily(secondMode);
   }
   function localize(){
     const t=language();
     search.placeholder=t.search;search.setAttribute('aria-label',t.search);
     clear.title=t.clear;clear.setAttribute('aria-label',t.clear);
     choose.setAttribute('aria-label',t.choose);
     typeSelect.setAttribute('aria-label',t.type);usageSelect.setAttribute('aria-label',t.usage);
     sortSelect.setAttribute('aria-label',t.sort);secondSelect.setAttribute('aria-label',t.secondary);thirdSelect.setAttribute('aria-label',t.third);
     chips.setAttribute('aria-label',t.chips);chipSignature='';
     opts(typeSelect,[['all',t.allTypes],['video',t.video],['audio',t.audio],['image',t.image],['video+audio',t.videoAudio],['video+image',t.videoImage],['audio+image',t.audioImage]],typeFilter);
     opts(usageSelect,[['all',t.allUsage],['used',t.used],['unused',t.unused]],usageFilter);
     opts(sortSelect,[['original',t.original],...usableSorts().map(k=>[k,t[k]])],sortMode);syncSecondary();
     if(!filterStatus.hidden)filterStatus.textContent=t.usageUnavailable;

     setText(manage,t.manage);setText(heading,t.manage);
     closer.title=t.close;closer.setAttribute('aria-label',t.close);
     setText(hint,t.manageHint);managed.setAttribute('aria-label',t.folders);
     name.placeholder=t.name;name.setAttribute('aria-label',t.name);
     setText(add,t.add);setText(rename,t.rename);setText(remove,t.remove);
     setText(legend,t.selectItems);target.setAttribute('aria-label',t.destination);setText(move,t.move);
     if(message)report(message[0],messageIsError,...message[1]);
     renderDialog();
   }
   function ensureProject(p){
     if(projectId===p.id)return;
     projectId=p.id;current='all';query='';search.value='';clear.hidden=true;
     typeFilter=usageFilter='all';sortMode=secondMode=thirdMode='original';
     if(metadata){
       const last=stored()[p.id]??{},sorts=['original',...sortKeys];
       if(typeof last.folder==='string')current=last.folder;
       if(types.includes(last.type))typeFilter=last.type;
       if(['used','unused'].includes(last.usage))usageFilter=last.usage;
       if(sorts.includes(last.sort))sortMode=last.sort;
       if(sorts.includes(last.second))secondMode=last.second;
       if(sorts.includes(last.third))thirdMode=last.third;
       panel.restore(last.meta);
     }
     typeSelect.value=typeFilter;usageSelect.value=usageFilter;sortSelect.value=sortMode;syncSecondary();
     filterStatus.hidden=true;filterStatus.textContent='';

     checked.clear();managedId='';destination='unfiled';
     if(dialog.open)dialog.close();
   }
   function visible(p){
     ensureProject(p);
     const t=language(), b=data(p);
     if(!['all','unfiled'].includes(current)&&!b.folders.some(f=>f.id===current))current='all';
     const options=[['all',t.all],['unfiled',t.unfiled],...b.folders.map(f=>[f.id,f.name])];
     const signature=JSON.stringify(options);
     if(choose.dataset.options!==signature){opts(choose,options,current);choose.dataset.options=signature;}
     if(choose.value!==current)choose.value=current;
     panel?.sync(p);
     const view=viewAssets(p,{folder:current,query,type:typeFilter,usage:usageFilter,sort:sortMode,secondary:secondMode,third:thirdMode,meta:metaView(p)},getUsageGraph(p));
     usageSelect.disabled=!view.usageAvailable;
     if(!view.usageAvailable){
       usageFilter='all';usageSelect.value='all';
       setText(filterStatus,t.usageUnavailable);filterStatus.hidden=false;
     }else{filterStatus.hidden=true;filterStatus.textContent='';}
     setText(count,t.count(view.assets.length,p.assets.length));
     renderChips(p);
     if(dialog.open)renderDialog();
     return view.assets;
   }
   function metaView(p){
     if(!metadata)return null;
     const meta=metadata.read(p),filter=panel.state;
     return {accepts:a=>metadata.accepts(meta,a.id,filter),text:a=>metadata.searchText(meta,a),compare:(k,a,b)=>metadata.compare(meta,k,a,b)};
   }
   function clearFilters(){
     current='all';typeFilter=usageFilter='all';query='';search.value='';clear.hidden=true;
     typeSelect.value=usageSelect.value='all';panel?.restore(null);remember();
   }
   // Every active condition is visible as a button that removes it.
   function renderChips(p){
     if(!metadata)return;
     const t=language(),rows=[];
     const folder=current==='unfiled'?t.unfiled:data(p).folders.find(f=>f.id===current)?.name;
     if(current!=='all')rows.push([t.folderChip+folder,()=>{current='all';}]);
     if(query)rows.push([t.searchChip+search.value.trim(),()=>{search.value='';query='';clear.hidden=true;}]);
     if(typeFilter!=='all')rows.push([t.typeChip+typeFilter.split('+').map(k=>t[k]).join(' + '),()=>{typeFilter=typeSelect.value='all';}]);
     if(usageFilter!=='all')rows.push([t[usageFilter],()=>{usageFilter=usageSelect.value='all';}]);
     rows.push(...panel.chips(p));
     const signature=JSON.stringify([document.documentElement.lang,rows.map(r=>r[0])]);
     if(signature===chipSignature)return;
     chipSignature=signature;
     const at=[...chips.children].indexOf(document.activeElement);
     const apply=run=>()=>{run();remember();refresh();};
     const buttons=rows.map(([text,run,toggle])=>{
       const b=el('button');b.type='button';b.textContent=text+(toggle?' ⇄':' ×');
       if(!toggle)b.setAttribute('aria-label',t.removeChip+text);
       b.addEventListener('click',apply(run));return b;
     });
     if(rows.length){const b=withText('button',null,t.reset,'is-reset');b.type='button';b.id='media-bin-reset';b.addEventListener('click',apply(clearFilters));buttons.push(b);}
     chips.replaceChildren(...buttons);chips.hidden=!rows.length;
     if(at>=0)(buttons[Math.min(at,buttons.length-1)]??search).focus({preventScroll:true});
   }
   function schedule(){
     if(pending!==null)return;
     pending=requestAnimationFrame(()=>{pending=null;remember();refresh();});
   }
   search.addEventListener('input',()=>{query=comparison(search.value);clear.hidden=!search.value;schedule();});
   clear.addEventListener('click',()=>{search.value='';query='';clear.hidden=true;search.focus();schedule();});
   choose.addEventListener('change',()=>{current=choose.value;remember();refresh();});
   typeSelect.addEventListener('change',()=>{typeFilter=typeSelect.value;remember();refresh();});
   usageSelect.addEventListener('change',()=>{if(!usageSelect.disabled){usageFilter=usageSelect.value;remember();refresh();}});
   sortSelect.addEventListener('change',()=>{sortMode=sortKeys.includes(sortSelect.value)?sortSelect.value:'original';sortSelect.value=sortMode;syncSecondary();remember();refresh();});
   secondSelect.addEventListener('change',()=>{
     secondMode=allowedSecondary(sortMode,secondSelect.value)?secondSelect.value:'original';
     secondSelect.value=secondMode;syncSecondary();remember();refresh();
   });
   thirdSelect.addEventListener('change',()=>{thirdMode=thirdSelect.value;syncSecondary();remember();refresh();});

   const commitBin=b=>commit({folders:b.folders,assignments:Object.fromEntries(b.assignments)});
   const safeName=(b,except)=>{
     const s=cleaned(name.value), key=folderKey(s);
     if(!s){report('emptyName',true);return '';}
     if(b.folders.some(f=>f.id!==except&&folderKey(f.name)===key)){report('duplicate',true);return '';}
     return s;
   };
   function renderDialog(){
     if(!dialog.open)return;
     const t=language(), p=getProject(), b=data(p);
     if(p.id!==projectId)return;
     if(!b.folders.some(f=>f.id===managedId))managedId=b.folders[0]?.id??'';
     if(destination!=='unfiled'&&!b.folders.some(f=>f.id===destination))destination='unfiled';
     opts(managed,b.folders.length?b.folders.map(f=>[f.id,f.name]):[['',t.noFolders]],managedId);
     opts(target,[['unfiled',t.unfiled],...b.folders.map(f=>[f.id,f.name])],destination);
     remove.disabled=rename.disabled=!managedId;
     add.disabled=b.folders.length>=MAX;
     const folderNames=new Map(b.folders.map(f=>[f.id,f.name]));
     // Render only on data changes to preserve checkbox focus and scroll while previews update.
     const sig=JSON.stringify([document.documentElement.lang,p.assets.map(a=>[a.id,a.name,b.assignments.get(a.id)]),b.folders,[...checked]]);
     if(assetList.dataset.sig!==sig){
       const scroll=assetList.scrollTop;
       assetList.dataset.sig=sig;assetList.replaceChildren();
       if(!p.assets.length)withText('p',assetList,t.assetsEmpty);
       for(const a of p.assets){
         const row=el('label',assetList,'media-bin-file');
         const box=el('input',row);box.type='checkbox';box.dataset.assetId=a.id;box.checked=checked.has(a.id);
         withText('span',row,a.name);withText('small',row,folderNames.get(b.assignments.get(a.id))??t.unfiled);
         box.addEventListener('change',()=>{if(box.checked)checked.add(a.id);else checked.delete(a.id);move.disabled=!checked.size;});
       }
       assetList.scrollTop=scroll;
     }
     move.disabled=!checked.size||!p.assets.length;
   }
   manage.addEventListener('click',()=>{
     if(dialog.open)return;
     checked.clear();name.value='';report('');
     const selected=getProject().mediaBin?.folders?.find(f=>f.id===current);
     managedId=selected?.id??'';destination=selected?.id??'unfiled';
     dialog.showModal();localize();
   });
   closer.addEventListener('click',()=>dialog.close());
   managed.addEventListener('change',()=>{managedId=managed.value;});
   target.addEventListener('change',()=>{destination=target.value;});
   names.addEventListener('submit',ev=>{
     ev.preventDefault();
     const p=getProject();if(p.id!==projectId)return;
     const b=data(p);
     if(b.folders.length>=MAX){report('max',true);return;}
     const value=safeName(b);if(!value)return;
     const id=crypto.randomUUID();
     b.folders=[...b.folders,{id,name:value}];managedId=id;destination=id;name.value='';
     commitBin(b);report('created');
   });
   rename.addEventListener('click',()=>{
     const p=getProject();if(p.id!==projectId)return;
     const b=data(p), existing=b.folders.find(f=>f.id===managedId);
     if(!existing)return;
     const value=safeName(b,managedId);if(!value)return;
     if(existing.name===value)return;
     b.folders=b.folders.map(f=>f.id===managedId?{...f,name:value}:f);
     name.value='';commitBin(b);report('renamed');
   });
   remove.addEventListener('click',()=>{
     const p=getProject();if(p.id!==projectId)return;
     const b=data(p);
     if(!b.folders.some(f=>f.id===managedId))return;
     b.folders=b.folders.filter(f=>f.id!==managedId);
     for(const [asset,compartment] of b.assignments)if(compartment===managedId)b.assignments.delete(asset);
     commitBin(b);report('removed');
   });
   move.addEventListener('click',()=>{
     const p=getProject();if(p.id!==projectId)return;
     const b=data(p);
     if(destination!=='unfiled'&&!b.folders.some(f=>f.id===destination))return;
     const candidates=p.assets.filter(a=>checked.has(a.id));
     if(!candidates.length){report('noSelect',true);return;}
     let changed=0;
     for(const a of candidates){
       if(destination==='unfiled'){
         if(b.assignments.delete(a.id))changed++;
       }else if(b.assignments.get(a.id)!==destination){b.assignments.set(a.id,destination);changed++;}
     }
     checked.clear();
     if(changed)commitBin(b);else renderDialog();
     report('moved',false,changed);
   });
   window.addEventListener('cutstudio:language',localize);
   localize();
   return mounted={
     visible,notFound:()=>language().notFound,
     // Shows one asset even when the current folder or a filter hides it.
     reveal(id){
       const p=getProject();if(!p.assets.some(a=>a.id===id))return false;
       if(!visible(p).some(a=>a.id===id)){clearFilters();refresh();}
       return true;
     },
     setFolder(id){current=id;remember();refresh();},
     sortBy(key){sortMode=sortKeys.includes(key)?key:'original';sortSelect.value=sortMode;syncSecondary();remember();refresh();},
     get sort(){return sortMode;},
     currentFolder:()=>current==='all'||current==='unfiled'?null:current,
     assignImported(p,folder,assets){
       const b=data(p);
       if(!folder||!b.folders.some(f=>f.id===folder))return;
       for(const a of assets)b.assignments.set(a.id,folder);
       p.mediaBin={folders:b.folders,assignments:Object.fromEntries(b.assignments)};
     }
   };
 }
 let mounted=null;
 const api={mount,viewAssets,get current(){return mounted;}};
 if(typeof module==='object'&&module.exports)module.exports=api;
 if(root)root.CutStudioMediaBin=api;
})(typeof window==='object'?window:null);
