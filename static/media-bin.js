/* Project-local media organization: no network or paths in the bin. */
window.CutStudioMediaBin=(()=>{
 'use strict';
 const MAX=40, NAME_LIMIT=48;
 const labels={
  ko:{search:'미디어 이름 검색',clear:'검색 지우기',choose:'미디어 폴더 선택',all:'모든 미디어',unfiled:'폴더 없음',manage:'폴더 정리',
      manageHint:'프로젝트에만 저장됩니다. 로컬 파일과 타임라인은 바뀌지 않아요.',close:'닫기',folders:'관리할 폴더',name:'폴더 이름',
      add:'폴더 만들기',rename:'이름 변경',remove:'폴더 지우기',move:'선택 미디어 이동',destination:'이동할 폴더',selectItems:'옮길 미디어',
      assetsEmpty:'옮길 미디어가 없어요.',notFound:'이 폴더, 이름 또는 태그 조건에 맞는 미디어가 없어요.',
      noFolders:'만든 폴더가 없어요.',duplicate:'같은 이름의 폴더가 있어요.',emptyName:'폴더 이름을 입력하세요.',
      max:'폴더는 최대 40개까지 만들 수 있어요.',noSelect:'옮길 미디어를 선택하세요.',
      count:(shown,total)=>shown+' / '+total+'개 표시',moved:n=>n+'개 미디어를 정리했어요.',
      created:'폴더를 만들었어요.',renamed:'폴더 이름을 바꿨어요.',removed:'폴더를 지웠어요. 미디어는 그대로 남아 있어요.'},
  en:{search:'Search media names',clear:'Clear search',choose:'Choose media folder',all:'All media',unfiled:'Unfiled',manage:'Organize folders',
      manageHint:'Saved only in this project. Local files and timeline clips stay unchanged.',close:'Close',folders:'Folder to manage',name:'Folder name',
      add:'Create folder',rename:'Rename',remove:'Remove folder',move:'Move selected media',destination:'Destination folder',selectItems:'Media to move',
      assetsEmpty:'There is no media to move.',notFound:'No media matches this folder, name or tag filter.',
      noFolders:'No folders created.',duplicate:'A folder with that name already exists.',emptyName:'Enter a folder name.',
      max:'You can create up to 40 folders.',noSelect:'Select media to move.',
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
 function mount({getProject,commit,refresh,filter=(p,rows)=>rows}){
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
   const setText=(n,text)=>{if(n.textContent!==text)n.textContent=text;};
   function report(key,isError=false,...args){
     message=[key,args];messageIsError=isError;
     const t=language(), str=t[key];status.textContent=typeof str==='function'?str(...args):(str??'');
     status.classList.toggle('is-error',isError);
   }
   function localize(){
     const t=language();
     search.placeholder=t.search;search.setAttribute('aria-label',t.search);
     clear.title=t.clear;clear.setAttribute('aria-label',t.clear);
     choose.setAttribute('aria-label',t.choose);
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
     const shown=filter(p,p.assets.filter(a=>{
       const compartment=b.assignments.get(a.id);
       return (current==='all'||(current==='unfiled'?!compartment:compartment===current))
         &&(!query||comparison(a.name).includes(query));
     }));
     setText(count,t.count(shown.length,p.assets.length));
     if(dialog.open)renderDialog();
     return shown;
   }
   function schedule(){
     if(pending!==null)return;
     pending=requestAnimationFrame(()=>{pending=null;refresh();});
   }
   search.addEventListener('input',()=>{query=comparison(search.value);clear.hidden=!search.value;schedule();});
   clear.addEventListener('click',()=>{search.value='';query='';clear.hidden=true;search.focus();schedule();});
   choose.addEventListener('change',()=>{current=choose.value;refresh();});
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
   return {
     visible,notFound:()=>language().notFound,
     currentFolder:()=>current==='all'||current==='unfiled'?null:current,
     assignImported(p,folder,assets){
       const b=data(p);
       if(!folder||!b.folders.some(f=>f.id===folder))return;
       for(const a of assets)b.assignments.set(a.id,folder);
       p.mediaBin={folders:b.folders,assignments:Object.fromEntries(b.assignments)};
     }
   };
 }
 return {mount};
})();
