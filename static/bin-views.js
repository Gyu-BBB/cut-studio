// Views of the media bin: cards, table, folder tree and icon grid, multi-selection with mouse and
// keyboard, configurable columns, extra bin windows, and finding a timeline clip's source in the bin.
(() => {
  'use strict';
  const VIEWS=['cards','table','tree','icons'],ROW=30,CARD=78,TILE=[96,280],WIDTH=[40,420];
  const BUILT_IN=Object.freeze({name:180,type:58,duration:78,fps:56,size:88,rating:72,tags:150,date:88,uses:62,folder:96,description:170});
  const DEFAULT=Object.freeze(['name','type','duration','fps','rating','tags','uses'].map(id=>({id,width:BUILT_IN[id]})));
  const bound=(value,[low,high],fallback)=>Number.isFinite(value)?Math.round(Math.max(low,Math.min(high,value))):fallback;
  const plainId=value=>typeof value==='string'&&/^[A-Za-z0-9_:-]{1,70}$/.test(value);
  // A stored view that is broken or from an older version falls back field by field.
  function cleanState(raw){
    const columns=[],seen=new Set();
    for(const c of Array.isArray(raw?.columns)?raw.columns.slice(0,40):[]){
      if(!plainId(c?.id)||seen.has(c.id)||!Object.hasOwn(BUILT_IN,c.id)&&!c.id.startsWith('c:'))continue;
      seen.add(c.id);columns.push({id:c.id,width:bound(c.width,WIDTH,BUILT_IN[c.id]??110)});
    }
    if(!seen.has('name'))columns.unshift({id:'name',width:BUILT_IN.name});
    return {view:VIEWS.includes(raw?.view)?raw.view:'cards',tile:bound(raw?.tile,TILE,140),
      columns:Array.isArray(raw?.columns)?columns:DEFAULT.map(c=>({...c})),
      collapsed:(Array.isArray(raw?.collapsed)?raw.collapsed:[]).filter(plainId).slice(0,41),
      windows:(Array.isArray(raw?.windows)?raw.windows:[]).slice(0,4).map(w=>({folder:plainId(w?.folder)?w.folder:'all',view:w?.view==='table'?'table':'icons',
        tile:bound(w?.tile,TILE,140),x:bound(w?.x,[0,8000],60),y:bound(w?.y,[0,8000],80),width:bound(w?.width,[220,2400],420),height:bound(w?.height,[180,1800],340)}))};
  }
  function moveColumn(columns,id,step){
    const at=columns.findIndex(c=>c.id===id),to=at+step;
    if(at<0||to<0||to>=columns.length)return columns;
    const next=[...columns];next.splice(to,0,...next.splice(at,1));return next;
  }
  // Folder rows followed by their media, in the order the filters produced.
  function treeRows(assets,folders,assignments,collapsed,unfiled='unfiled'){
    const groups=new Map([...folders.map(f=>f.id),unfiled].map(id=>[id,[]])),closed=new Set(collapsed),out=[];
    for(const a of assets)(groups.get(assignments[a.id])??groups.get(unfiled)).push(a);
    for(const [id,rows] of groups){
      if(id===unfiled&&!rows.length&&folders.length)continue;
      out.push({binKey:'folder:'+id,folder:id,name:folders.find(f=>f.id===id)?.name??null,count:rows.length,open:!closed.has(id)});
      if(!closed.has(id))out.push(...rows);
    }
    return out;
  }
  // The next selection for a click or a key. `ids` is the visible order.
  function choose({ids,selected,anchor},id,{toggle=false,range=false}={}){
    if(range&&anchor!==null&&ids.includes(anchor)&&ids.includes(id)){
      const [a,b]=[ids.indexOf(anchor),ids.indexOf(id)].sort((x,y)=>x-y);
      return {selected:new Set([...(toggle?selected:[]),...ids.slice(a,b+1)]),anchor};
    }
    if(!toggle)return {selected:new Set([id]),anchor:id};
    const next=new Set(selected);if(!next.delete(id))next.add(id);
    return {selected:next,anchor:id};
  }
  function step(keys,current,key,columns=1,page=8){
    const at=keys.indexOf(current);if(at<0)return keys[0]??null;
    const to={ArrowDown:at+columns,ArrowUp:at-columns,ArrowRight:columns>1?at+1:null,ArrowLeft:columns>1?at-1:null,
      Home:0,End:keys.length-1,PageDown:Math.min(keys.length-1,at+page*columns),PageUp:Math.max(0,at-page*columns)}[key];
    return to==null?null:keys[to]??current;
  }
  function rateOf(asset){
    const m=/^(\d+)(?:\/(\d+))?$/.exec(String(asset.sourceTechnical?.declaredRate??''));
    const rate=m?Number(m[1])/Number(m[2]??1):NaN;
    return Number.isFinite(rate)&&rate>0?String(Math.round(rate*1000)/1000):'';
  }
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze({VIEWS,BUILT_IN,cleanState,moveColumn,treeRows,choose,step,rateOf});return;}

  const F=window.CutStudioFeatures,ui=F.ui,{node}=ui,t=(ko,en)=>ui.pick([ko,en]);
  const STORE='cutStudioBinViews-v1',KEEP=40;
  const COLUMN_NAMES={name:['이름','Name'],type:['종류','Type'],duration:['길이','Duration'],fps:['FPS','FPS'],size:['크기','Size'],rating:['별점','Rating'],tags:['태그','Tags'],
    date:['촬영일','Shot on'],uses:['사용','Uses'],folder:['폴더','Folder'],description:['설명','Description']};
  const COLUMN_SORT={name:['nameAsc','nameDesc'],type:['typeAsc'],duration:['durationDesc','durationAsc'],rating:['ratingDesc','ratingAsc'],tags:['tagAsc'],date:['dateDesc','dateAsc'],description:['descriptionAsc']};
  const VIEW_NAMES={cards:['카드','Cards'],table:['표','Table'],tree:['트리','Tree'],icons:['아이콘','Icons']};
  let publicApi={layout:()=>({rowHeight:CARD}),view:(items,build)=>({items,build}),selected:()=>[],reveal:()=>false};
  window.CutStudioBinViews=Object.freeze({layout:w=>publicApi.layout(w),view:(i,b)=>publicApi.view(i,b),selected:()=>publicApi.selected(),reveal:id=>publicApi.reveal(id)});
  F.register('bin-views',host=>{
    const $=id=>document.getElementById(id),meta=window.CutStudioBinMetadata,bin=()=>window.CutStudioMediaBin.current,main=()=>window.CutStudioBinList.current;
    let state=cleanState(null),owner=null,selected=new Set(),anchor=null,active=null,uses=null;
    const all=()=>{try{const v=JSON.parse(localStorage.getItem(STORE));return v&&typeof v==='object'&&!Array.isArray(v)?v:{};}catch{return {};}};
    function save(){
      const rows=all();delete rows[host.project.id];rows[host.project.id]=state;
      try{localStorage.setItem(STORE,JSON.stringify(Object.fromEntries(Object.entries(rows).slice(-KEEP))));}catch{}
    }
    function ensure(){
      if(owner===host.project.id)return;
      owner=host.project.id;state=cleanState(all()[owner]);selected=new Set();anchor=active=null;
      for(const w of windows.splice(0))w.root.remove();
      for(const row of state.windows)openWindow(row);
      sync();
    }
    const folders=()=>host.project.mediaBin?.folders??[],assigned=()=>host.project.mediaBin?.assignments??{};
    const graph=()=>uses??=window.CutStudioAssetUsage.build(host.project,window.CutStudioRetime);
    const customName=id=>meta.read(host.project).columns.find(c=>'c:'+c.id===id)?.name;
    const columnName=id=>Object.hasOwn(COLUMN_NAMES,id)?ui.pick(COLUMN_NAMES[id]):customName(id);
    const columns=()=>state.columns.filter(c=>columnName(c.id)!==undefined);
    const typeName=type=>({video:t('영상','Video'),audio:t('오디오','Audio'),image:t('이미지','Image')})[type];

    // -- Building rows ------------------------------------------------------
    function cell(asset,id){
      const info=meta.read(host.project),row=meta.itemOf(info,asset.id),box=node('span','bin-cell');box.setAttribute('role','gridcell');
      if(id==='name'){
        const open=ui.button(asset.name,()=>host.openSource(asset.id));open.className='bin-cell-name';open.tabIndex=-1;
        open.setAttribute('aria-label',t('소스 열기: ','Open source: ')+asset.name);box.append(open);return box;
      }
      if(id==='tags'){for(const tagId of row.tags??[]){const tag=info.tags.find(x=>x.id===tagId);if(tag)box.append(meta.chip(tag));}return box;}
      const count=graph()?.rows.get(asset.id)?.length;
      const text={type:()=>typeName(asset.type),duration:()=>asset.type==='image'?'':host.timecode(asset.duration),fps:()=>rateOf(asset),
        size:()=>asset.width?asset.width+'×'+asset.height:'',rating:()=>row.rating?'★'.repeat(row.rating):'',date:()=>row.date??'',
        uses:()=>count===undefined?'?':count?t(count+'회',count+'×'):t('미사용','Unused'),folder:()=>folders().find(f=>f.id===assigned()[asset.id])?.name??'',
        description:()=>row.description??''}[id]?.()??row.values?.[id.slice(2)]??'';
      box.textContent=text;box.title=text;if(id==='rating'&&row.rating)box.setAttribute('aria-label',t('별점 ','Rating ')+row.rating);
      return box;
    }
    function dragOut(card,asset){
      card.draggable=true;
      card.addEventListener('dragstart',ev=>{ev.dataTransfer.setData('application/x-cut-asset',asset.id);ev.dataTransfer.effectAllowed='copy';});
      card.addEventListener('dblclick',ev=>{if(!ev.target.closest('button,input'))host.openSource(asset.id);});
    }
    function tableRow(asset){
      const row=node('div','bin-row');dragOut(row,asset);row.append(...columns().map(c=>cell(asset,c.id)));return row;
    }
    function tile(asset){
      const card=node('div','asset-card'),thumb=node('span','asset-thumb',asset.type==='audio'?'♫':'▶'),open=node('button','asset-info');dragOut(card,asset);
      thumb.setAttribute('aria-hidden','true');
      if(asset.type==='image'){const img=node('img');img.loading='lazy';img.alt='';img.src=asset.previewUrl||asset.url;thumb.replaceChildren(img);}
      open.type='button';open.append(node('span','asset-name',asset.name),node('span','asset-meta',typeName(asset.type)+(asset.type==='image'?'':' · '+host.timecode(asset.duration))));
      open.setAttribute('aria-label',t('소스 열기: ','Open source: ')+asset.name);open.addEventListener('click',()=>host.openSource(asset.id));
      card.append(thumb,open);window.CutStudioHoverScrub?.attach(card,thumb,asset);return card;
    }
    function folderRow(item){
      const row=node('div','bin-row is-folder'),box=node('span','bin-cell'),toggle=ui.button((item.open?'▾ ':'▸ ')+(item.name??t('폴더 없음','Unfiled'))+' ('+item.count+')',()=>toggleFolder(item));
      box.setAttribute('role','gridcell');box.style.gridColumn='1/-1';toggle.className='bin-cell-name';toggle.tabIndex=-1;toggle.setAttribute('aria-expanded',String(item.open));
      box.append(toggle);row.append(box);return row;
    }
    function toggleFolder(item,open=!item.open){
      state.collapsed=open?state.collapsed.filter(id=>id!==item.folder):[...state.collapsed.filter(id=>id!==item.folder),item.folder];save();host.renderAssets();
    }

    // -- Selection and keyboard ---------------------------------------------
    const order=list=>list.ids().filter(id=>!id.startsWith('folder:'));
    function mark(){
      const lists=[main(),...windows.map(w=>w.list)].filter(Boolean);
      for(const list of lists){
        const ids=list.ids(),entry=ids.includes(active)?active:ids[0];
        for(const id of list.visible()){
          const n=list.node(id),on=selected.has(id);
          n.classList.toggle('is-selected',on);if(!id.startsWith('folder:'))n.setAttribute('aria-selected',String(on));
          n.tabIndex=id===entry?0:-1;
        }
      }
      bar();
    }
    function pick(list,id,options){({selected,anchor}=choose({ids:order(list),selected,anchor},id,options));active=id;mark();}
    function decorate(card,item,list){
      const id=item.binKey??item.id,asset=item.folder?null:item;
      card.setAttribute('role','row');card.setAttribute('aria-rowindex',String((list?.ids().indexOf(id)??0)+1));
      if(!card.querySelector('[role=gridcell]')){const box=node('div','bin-cell-all');box.setAttribute('role','gridcell');box.append(...card.childNodes);card.append(box);}
      card.tabIndex=id===active?0:-1;
      if(asset){card.classList.toggle('is-selected',selected.has(id));card.setAttribute('aria-selected',String(selected.has(id)));card.setAttribute('aria-label',asset.name);}
      card.addEventListener('focusin',()=>{active=id;});
      card.addEventListener('click',ev=>{
        const special=ev.metaKey||ev.ctrlKey||ev.shiftKey;
        if(!asset||ev.target.closest('input,select')||!special&&ev.target.closest('button,a'))return;
        if(special){ev.preventDefault();ev.stopPropagation();}
        pick(list,id,{toggle:ev.metaKey||ev.ctrlKey,range:ev.shiftKey});card.focus({preventScroll:true});
      },true);
      card.addEventListener('keydown',ev=>{if(ev.target===card&&!ev.isComposing&&keys(ev,card,item,asset,list)){ev.preventDefault();ev.stopPropagation();}});
      return card;
    }
    function keys(ev,card,item,asset,list){
      const id=item.binKey??item.id,mod=ev.metaKey||ev.ctrlKey;
      if(mod&&ev.code==='KeyA'){selected=new Set(order(list));mark();return true;}
      if(mod||ev.altKey)return false;
      if(ev.key==='Escape'){if(!selected.size)return false;selected=new Set();mark();return true;}
      if(!asset){
        if(['Enter',' '].includes(ev.key)){toggleFolder(item);return true;}
        if(ev.key==='ArrowRight'&&!item.open||ev.key==='ArrowLeft'&&item.open){toggleFolder(item);return true;}
      }else{
        if(ev.key==='Enter'){host.openSource(asset.id);return true;}
        if(ev.key===' '){pick(list,id,{toggle:true});return true;}
        if(/^Digit[0-5]$/.test(ev.code)&&!ev.shiftKey){rate(Number(ev.code.at(-1)),selected.has(id)?[...selected]:[id]);return true;}
        if(window.CutStudioHoverScrub?.key(asset,card,ev))return true;
      }
      const next=step(list.ids(),id,ev.key,list.columns);
      if(next===null)return false;
      active=next;list.scrollTo(next,true);
      if(!next.startsWith('folder:'))pick(list,next,{range:ev.shiftKey});else mark();
      return true;
    }
    function rate(rating,ids){
      const result=meta.describe(meta.read(host.project),ids,{rating});
      host.mutate(()=>meta.store(host.project,result.meta),['별점 변경','Change rating']);
    }
    const chosen=()=>host.project.assets.filter(a=>selected.has(a.id));
    // Puts the selected media one after another on the matching tracks, as one edit.
    function addSelected(){
      const at=new Map(),clips=[],p=host.project;
      for(const asset of chosen()){
        const track=host.defaultFor(asset.type);
        if(!track||track.locked){host.notify('같은 종류의 편집 가능한 트랙을 먼저 만드세요.',true);return;}
        const start=at.get(track.id)??host.playhead,length=asset.type==='image'?4:asset.duration;
        if(p.clips.length+clips.length>=180||start+length>host.UPPER_TIME){host.notify(t('고른 미디어를 모두 넣으면 클립 180개 또는 30분 한도를 넘어요.','The selection exceeds the limit of 180 clips or 30 minutes.'),true);return;}
        const clip=host.normaliseClip({...host.baseClip(),id:host.uid(),trackId:track.id,assetId:asset.id,kind:asset.type,start,sourceIn:0,duration:length});
        at.set(track.id,clip.start+clip.duration);clips.push(clip);
      }
      if(clips.length)host.mutate(()=>{host.project.clips.push(...clips);},['선택 미디어 추가','Add selected media']);
    }
    function moveSelected(folder){
      const ids=chosen().map(a=>a.id),list=folders();
      if(!ids.length||folder!=='unfiled'&&!list.some(f=>f.id===folder))return;
      host.mutate(()=>{
        const next={...assigned()};for(const id of ids)if(folder==='unfiled')delete next[id];else next[id]=folder;
        if(list.length)host.project.mediaBin={folders:list,assignments:next};
      },['미디어를 폴더로 이동','Move media to folder']);
    }

    // -- Toolbar, header and selection bar ------------------------------------
    const tools=node('div','bin-view-tools'),selection=node('div','bin-selection'),head=node('div','bin-table-head');
    tools.setAttribute('role','toolbar');selection.setAttribute('role','group');head.setAttribute('role','row');
    $('asset-list')?.before(tools,selection,head);
    $('asset-list')?.setAttribute('role','grid');$('asset-list')?.setAttribute('aria-multiselectable','true');
    const setView=view=>{state.view=view;save();sync();host.renderAssets();};
    function drawTools(){
      tools.setAttribute('aria-label',t('빈 보기','Bin view'));
      const buttons=VIEWS.map(view=>{const b=ui.button(ui.pick(VIEW_NAMES[view]),()=>{setView(view);tools.querySelector('[aria-pressed=true]')?.focus();});b.setAttribute('aria-pressed',String(state.view===view));return b;});
      const rest=[];
      if(state.view==='icons'){
        const zoom=ui.input('range',state.tile,{min:TILE[0],max:TILE[1],step:4});zoom.value=state.tile;zoom.setAttribute('aria-label',t('아이콘 크기','Icon size'));
        zoom.addEventListener('input',()=>{state.tile=Number(zoom.value);save();main()?.redraw();mark();});rest.push(zoom);
      }
      if(['table','tree'].includes(state.view))rest.push(ui.button(t('열 설정','Columns'),()=>columnDialog.open()));
      const extra=ui.button(t('새 빈 창','New bin window'),()=>addWindow());rest.push(extra);
      tools.replaceChildren(...buttons,...rest);
    }
    let barSignature='';
    function bar(){
      const count=selected.size,shown=main()?new Set(order(main())):new Set(),hidden=[...selected].filter(id=>!shown.has(id)).length;
      const next=JSON.stringify([count,hidden,folders(),document.documentElement.lang]);
      if(next===barSignature)return;barSignature=next;selection.hidden=!count;
      if(!count){selection.replaceChildren();return;}
      const text=node('span',null,t(count+'개 선택',count+' selected')+(hidden?t(' (필터에 가려진 '+hidden+'개 포함)',' ('+hidden+' hidden by filters)'):''));text.setAttribute('role','status');
      const move=ui.select([['',t('폴더로 이동…','Move to folder…')],['unfiled',t('폴더 없음','Unfiled')],...folders().map(f=>[f.id,f.name])],'');
      move.setAttribute('aria-label',t('선택한 미디어를 폴더로 이동','Move selected media to folder'));move.disabled=!folders().length;move.addEventListener('change',()=>{if(move.value)moveSelected(move.value);move.value='';});
      selection.setAttribute('aria-label',t('선택한 미디어','Selected media'));
      selection.replaceChildren(text,ui.button(t('정보','Details'),()=>meta.edit([...selected])),move,ui.button(t('타임라인에 추가','Add to timeline'),addSelected),
        ui.button(t('선택 해제','Clear'),()=>{selected=new Set();mark();main()?.scrollTo(active,true);}));
    }
    function sortBy(id){
      const choices=COLUMN_SORT[id],now=bin()?.sort;if(!choices)return;
      bin().sortBy(choices[choices.indexOf(now)+1]??(now===choices.at(-1)?'original':choices[0]));
    }
    function drawHead(){
      const table=['table','tree'].includes(state.view);head.hidden=!table;
      const width=columns().reduce((sum,c)=>sum+c.width,0),template=columns().map(c=>c.width+'px').join(' ');
      const root=$('asset-list');if(root){root.style.setProperty('--bin-columns',template);root.style.minWidth=table?width+'px':'';root.dataset.binView=state.view;}
      if(!table){head.replaceChildren();return;}
      head.style.setProperty('--bin-columns',template);head.style.minWidth=width+'px';
      const sort=bin()?.sort;
      head.replaceChildren(...columns().map(c=>{
        const box=node('span','bin-head-cell'),choices=COLUMN_SORT[c.id],at=choices?.indexOf(sort)??-1,label=node(choices?'button':'span',null,columnName(c.id)+(at<0?'':sort.endsWith('Desc')?' ↓':' ↑'));
        box.setAttribute('role','columnheader');
        if(choices){label.type='button';label.title=t('이 열로 정렬','Sort by this column');label.addEventListener('click',()=>{sortBy(c.id);[...head.querySelectorAll('.bin-head-cell')][columns().findIndex(x=>x.id===c.id)]?.querySelector('button')?.focus();});box.setAttribute('aria-sort',at<0?'none':sort.endsWith('Desc')?'descending':'ascending');}
        const grip=node('span','bin-grip');grip.tabIndex=0;grip.setAttribute('role','separator');grip.setAttribute('aria-orientation','vertical');grip.setAttribute('aria-label',columnName(c.id)+t(' 열 너비',' column width'));
        const resize=w=>{c.width=bound(w,WIDTH,c.width);grip.setAttribute('aria-valuenow',c.width);const next=columns().map(x=>x.width+'px').join(' ');head.style.setProperty('--bin-columns',next);$('asset-list').style.setProperty('--bin-columns',next);
          const sum=columns().reduce((n,x)=>n+x.width,0)+'px';head.style.minWidth=$('asset-list').style.minWidth=sum;};
        grip.setAttribute('aria-valuemin',WIDTH[0]);grip.setAttribute('aria-valuemax',WIDTH[1]);grip.setAttribute('aria-valuenow',c.width);
        grip.addEventListener('keydown',ev=>{const d={ArrowLeft:-10,ArrowRight:10}[ev.key];if(!d)return;ev.preventDefault();ev.stopPropagation();resize(c.width+d);save();});
        grip.addEventListener('pointerdown',ev=>{ev.preventDefault();const x=ev.clientX,w=c.width;grip.setPointerCapture(ev.pointerId);
          const move=e=>resize(w+e.clientX-x),end=()=>{grip.removeEventListener('pointermove',move);save();};
          grip.addEventListener('pointermove',move);grip.addEventListener('lostpointercapture',end,{once:true});});
        box.append(label,grip);return box;
      }));
    }
    const columnDialog=ui.dialog({id:'bin-column-dialog',ko:'빈 열 설정',en:'Bin columns',build(body){
      const list=node('ul'),names=[...Object.keys(BUILT_IN),...meta.read(host.project).columns.map(c=>'c:'+c.id)],on=columns().map(c=>c.id);
      const apply=(next,focus)=>{state.columns=next;save();sync();host.renderAssets();columnDialog.refresh();[...columnDialog.body.querySelectorAll('[data-control]')].find(n=>n.dataset.control===focus&&!n.disabled)?.focus();};
      for(const id of [...on,...names.filter(id=>!on.includes(id))]){
        const li=node('li'),shown=on.includes(id),check=ui.input('checkbox',shown,{disabled:id==='name'});check.dataset.control='show-'+id;
        check.addEventListener('change',()=>apply(check.checked?[...state.columns,{id,width:BUILT_IN[id]??110}]:state.columns.filter(c=>c.id!==id),'show-'+id));
        const label=ui.field(columnName(id),check,{inline:true});label.classList.add('grow');li.append(label);
        if(shown){
          const column=state.columns.find(c=>c.id===id),width=ui.input('number',column.width,{min:WIDTH[0],max:WIDTH[1],step:10});width.style.width='76px';width.setAttribute('aria-label',columnName(id)+t(' 너비(px)',' width (px)'));
          width.addEventListener('change',()=>apply(state.columns.map(c=>c.id===id?{...c,width:bound(width.valueAsNumber,WIDTH,c.width)}:c),'width-'+id));width.dataset.control='width-'+id;
          const at=on.indexOf(id),move=(sign,text,name)=>{const b=ui.button(text,()=>apply(moveColumn(columns(),id,sign),name+id),{disabled:at+sign<0||at+sign>=on.length});b.dataset.control=name+id;b.setAttribute('aria-label',columnName(id)+(sign<0?t(' 앞으로',' earlier'):t(' 뒤로',' later')));return b;};
          li.append(width,move(-1,'↑','up-'),move(1,'↓','down-'));
        }
        list.append(li);
      }
      body.append(list,ui.actions(ui.button(t('프로젝트 전용 열 만들기','Create project columns'),()=>{columnDialog.close();meta.manage();}),ui.button(t('기본값으로','Restore defaults'),()=>apply(DEFAULT.map(c=>({...c}))))));
    }});
    function sync(){drawTools();drawHead();}

    // -- Extra bin windows ----------------------------------------------------
    const windows=[];
    function openWindow(row){
      const root=node('section','bin-window'),bar=node('header'),scroller=node('div','bin-window-scroll'),grid=node('div'),folder=node('select'),query=ui.input('search','',{maxLength:120}),view=node('select'),zoom=ui.input('range',row.tile,{min:TILE[0],max:TILE[1],step:4}),count=node('span'),close=ui.button('×',()=>shut());
      zoom.value=row.tile;grid.setAttribute('role','grid');grid.setAttribute('aria-multiselectable','true');root.setAttribute('role','region');
      Object.assign(root.style,{left:row.x+'px',top:row.y+'px',width:row.width+'px',height:row.height+'px'});
      bar.append(folder,query,view,zoom,count,close);scroller.append(grid);root.append(bar,scroller);document.body.append(root);
      const list=window.CutStudioBinList.create({root:grid,scroller,layout:width=>row.view==='table'?{rowHeight:ROW}:tiles(width,row.tile,40)});
      const item={root,list,row,draw(){
        root.setAttribute('aria-label',t('빈 창','Bin window'));close.setAttribute('aria-label',t('빈 창 닫기','Close bin window'));
        if(!['all','unfiled'].includes(row.folder)&&!folders().some(f=>f.id===row.folder))row.folder='all';
        const fill=(select,options,value,name)=>{const next=JSON.stringify(options);if(select.dataset.options!==next){select.dataset.options=next;select.replaceChildren(...ui.select(options,value).children);}select.value=value;select.setAttribute('aria-label',name);};
        fill(folder,[['all',t('모든 미디어','All media')],['unfiled',t('폴더 없음','Unfiled')],...folders().map(f=>[f.id,f.name])],row.folder,t('폴더','Folder'));
        fill(view,[['icons',t('아이콘','Icons')],['table',t('표','Table')]],row.view,t('보기','View'));
        query.placeholder=t('검색','Search');query.setAttribute('aria-label',query.placeholder);zoom.setAttribute('aria-label',t('아이콘 크기','Icon size'));zoom.hidden=row.view==='table';
        const info=meta.read(host.project),text=meta.fold(query.value);
        const shown=F.filter('assets',window.CutStudioMediaBin.viewAssets(host.project,{folder:row.folder,query:text,meta:{accepts:()=>true,text:a=>meta.searchText(info,a),compare:()=>0}}).assets);
        count.textContent=shown.length+' / '+host.project.assets.length;grid.dataset.binView=row.view;
        grid.style.setProperty('--bin-columns',columns().map(c=>c.width+'px').join(' '));grid.style.minWidth=row.view==='table'?columns().reduce((n,c)=>n+c.width,0)+'px':'';
        list.show(shown,a=>decorate(row.view==='table'?tableRow(a):tile(a),a,list));
      }};
      function shut(){windows.splice(windows.indexOf(item),1);watcher.disconnect();root.remove();remember();tools.querySelector('button:last-child')?.focus();}
      folder.addEventListener('change',()=>{row.folder=folder.value;remember();item.draw();});view.addEventListener('change',()=>{row.view=view.value;remember();item.draw();});
      query.addEventListener('input',item.draw);zoom.addEventListener('input',()=>{row.tile=Number(zoom.value);remember();item.draw();});
      // Move with the pointer on the title bar or with the arrow keys while the window has the focus.
      const place=(x,y)=>{row.x=bound(x,[0,Math.max(0,innerWidth-80)],0);row.y=bound(y,[0,Math.max(0,innerHeight-40)],0);root.style.left=row.x+'px';root.style.top=row.y+'px';};
      root.tabIndex=-1;bar.tabIndex=0;bar.setAttribute('aria-label',t('빈 창 옮기기: 화살표 키','Move bin window: arrow keys'));
      bar.addEventListener('keydown',ev=>{const d={ArrowLeft:[-20,0],ArrowRight:[20,0],ArrowUp:[0,-20],ArrowDown:[0,20]}[ev.key];if(ev.target!==bar||!d)return;ev.preventDefault();ev.stopPropagation();place(row.x+d[0],row.y+d[1]);remember();});
      bar.addEventListener('pointerdown',ev=>{if(ev.target!==bar&&ev.target!==count)return;const dx=ev.clientX-row.x,dy=ev.clientY-row.y;bar.setPointerCapture(ev.pointerId);
        const move=e=>place(e.clientX-dx,e.clientY-dy);bar.addEventListener('pointermove',move);bar.addEventListener('lostpointercapture',()=>{bar.removeEventListener('pointermove',move);remember();},{once:true});});
      const watcher=new ResizeObserver(()=>{if(!root.isConnected)return;row.width=root.offsetWidth;row.height=root.offsetHeight;remember();});watcher.observe(root);
      windows.push(item);item.draw();mark();return item;
    }
    const remember=()=>{state.windows=windows.map(w=>w.row);save();};
    function addWindow(){
      if(windows.length>=4){host.notify(t('빈 창은 4개까지 열 수 있어요.','Up to four bin windows can be open.'),true);return;}
      const taken=new Set(windows.map(w=>w.row.folder)),folder=folders().find(f=>!taken.has(f.id))?.id??'all',n=windows.length;
      const item=openWindow({folder,view:'icons',tile:140,x:Math.min(innerWidth-440,300+n*40),y:90+n*36,width:420,height:340});remember();item.root.querySelector('select').focus();
    }

    // -- Main list ------------------------------------------------------------
    function tiles(width,wanted,extra){const g=window.CutStudioBinList.gridOf(width,wanted);return {...g,rowHeight:Math.round(g.width*.5625)+extra+g.gap};}
    publicApi={
      layout:width=>state.view==='icons'?tiles(width,state.tile,72):['table','tree'].includes(state.view)?{rowHeight:ROW}:{rowHeight:CARD},
      view(items,build){
        ensure();uses=null;
        const list=main(),table=state.view==='table'||state.view==='tree';
        return {items:state.view==='tree'?treeRows(items,folders(),assigned(),state.collapsed):items,
          build:item=>decorate(item.folder?folderRow(item):table?tableRow(item):build(item),item,list)};
      },
      selected:()=>[...selected].filter(id=>host.project.assets.some(a=>a.id===id)),
      reveal(id){
        if(!bin()?.reveal(id))return false;
        if(state.view==='tree'){const folder=folders().some(f=>f.id===assigned()[id])?assigned()[id]:'unfiled';if(state.collapsed.includes(folder))toggleFolder({folder},true);}
        selected=new Set([id]);anchor=active=id;
        const found=main().scrollTo(id,true),card=main().node(id);mark();
        card?.classList.add('is-found');setTimeout(()=>card?.classList.remove('is-found'),1600);
        return found;
      }
    };
    F.on('assets',()=>{const ids=new Set(host.project.assets.map(a=>a.id));if([...selected].some(id=>!ids.has(id)))selected=new Set([...selected].filter(id=>ids.has(id)));
      if(!main().ids().includes(active))active=main().ids()[0]??null;drawHead();mark();});
    F.on('render',()=>{ensure();uses=null;if(windows.length){for(const w of windows)w.draw();mark();}else bar();},30);
    ui.onLanguage(()=>{sync();barSignature='';host.renderAssets();for(const w of windows)w.draw();bar();});
    // From a timeline clip back to its entry in the bin.
    const clipAsset=()=>{const c=host.project.clips.find(x=>x.id===host.selected);return c&&host.sourceOf(c);};
    const findSource=()=>{const asset=clipAsset();if(!asset||!publicApi.reveal(asset.id))host.notify(t('이 클립의 원본을 빈에서 찾지 못했어요.','The source of this clip is not in the bin.'),true);};
    // A shortcut that another feature already uses must not stop this module.
    const command=row=>{try{F.command(row);}catch(error){if(!row.keys)throw error;const {keys:_,...rest}=row;F.command(rest);}};
    command({id:'bin.reveal',ko:'선택한 클립의 원본을 빈에서 찾기',en:'Reveal the selected clip in the bin',group:'media',keys:'Alt+Shift+B',keywords:'reveal bin source 원본 역추적',enabled:()=>!!clipAsset(),run:findSource});
    F.command({id:'bin.window',ko:'새 빈 창',en:'New bin window',group:'media',keywords:'bin window folder 폴더 빈 창',run:addWindow});
    for(const view of VIEWS)F.command({id:'bin.view-'+view,ko:'빈 보기: '+VIEW_NAMES[view][0],en:'Bin view: '+VIEW_NAMES[view][1],group:'media',keywords:'bin view list grid 보기 목록',run:()=>setView(view),hidden:true});
    F.on('inspector',({root,clip})=>{
      for(const old of root.querySelectorAll('.bin-source-link'))old.remove();
      const asset=clip&&host.sourceOf(clip);if(!asset)return;
      const row=node('div','bin-source-link'),b=ui.button(t('빈에서 원본 찾기','Reveal source in bin'),findSource);b.className='feature-button';
      row.append(node('span',null,t('원본: ','Source: ')+asset.name),b);root.append(row);
    });
    sync();
  },120);
  ui.style('bin-views',`
.media-bin-chips{display:flex;flex-wrap:wrap;gap:4px}.media-bin-chips[hidden]{display:none}
.media-bin-chips button{font-size:10px;padding:1px 7px;min-height:22px;border:1px solid var(--accent);border-radius:11px;background:#2b2540;color:var(--text)}
.media-bin-chips button.is-reset{border-style:dashed;background:none}
.bin-view-tools,.bin-selection{display:flex;flex-wrap:wrap;align-items:center;gap:4px;margin:2px 9px;font-size:11px}
.bin-selection{padding:5px 7px;border:1px solid var(--accent);border-radius:7px}.bin-selection[hidden]{display:none}
.bin-view-tools button,.bin-selection :is(button,select){font-size:10px;min-height:23px;padding:2px 7px}
.bin-selection select{max-width:140px;background:#181a23;color:var(--text);border:1px solid #4a445d;border-radius:6px}
.bin-view-tools button[aria-pressed=true]{background:var(--accent-strong);color:#fff;text-decoration:underline}
.bin-view-tools input[type=range]{width:90px;accent-color:var(--accent)}
.is-virtual>.asset-card{min-height:0;row-gap:4px;margin:0}
.is-virtual>.asset-card>.bin-cell-all{display:contents}
.is-virtual>.is-selected{background:#332b4d;border-color:var(--accent);box-shadow:inset 3px 0 0 var(--accent)}
.is-virtual>.is-found{outline:2px solid #ffd76a;outline-offset:-2px}
.is-virtual>:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
[data-bin-view=icons]>.asset-card{grid-template-columns:minmax(0,1fr) auto!important;align-content:start;padding:5px;border-color:#343742}
[data-bin-view=icons] .asset-thumb{grid-column:1/-1;width:100%;height:auto;aspect-ratio:16/9;font-size:20px}
[data-bin-view=icons] :is(.proxy-asset,.hardware-proxy-asset,.proxy-batch-pick){display:none}
.bin-window [data-bin-view=icons] .asset-info{grid-column:1/-1}
.bin-row,.bin-table-head{display:grid;grid-template-columns:var(--bin-columns);align-items:center;font-size:11px}
.bin-row{border-bottom:1px solid #2b2d36}.bin-row:hover{background:#242731}.bin-row.is-folder{background:#22232c;font-weight:640}
.bin-cell{min-width:0;padding:0 6px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bin-cell .bin-tag{margin-inline-end:3px;vertical-align:middle}
.is-virtual .bin-cell-name{display:block;width:100%;min-height:22px;padding:0;border:0;background:none;text-align:start;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.bin-table-head{margin:0 9px;position:sticky;top:0;z-index:2;background:#22232c;border-bottom:1px solid #464454}.bin-table-head[hidden]{display:none}
.bin-head-cell{position:relative;min-width:0;padding:0 9px 0 6px;color:var(--muted);white-space:nowrap;overflow:hidden}
.bin-head-cell>button{border:0;background:none;padding:3px 0;min-height:22px;font-size:11px;color:inherit;white-space:nowrap!important}
.bin-grip{position:absolute;inset-block:2px;right:0;width:7px;cursor:col-resize;border-inline-end:2px solid #565a6b;touch-action:none}
.bin-window{position:fixed;z-index:45;display:flex;flex-direction:column;min-width:220px;min-height:180px;max-width:calc(100vw - 12px);max-height:calc(100dvh - 12px);resize:both;overflow:hidden;background:#1a1b22;border:1px solid #4b465b;border-radius:10px;box-shadow:0 16px 48px #000a}
.bin-window>header{display:flex;flex-wrap:wrap;align-items:center;gap:5px;padding:6px;background:#22232c;cursor:move;font-size:11px;touch-action:none}
.bin-window>header :is(select,input[type=search]){min-width:0;max-width:130px;height:25px;background:#14151c;color:var(--text);border:1px solid #464454;border-radius:6px;font-size:11px;padding:2px 5px}
.bin-window>header input[type=range]{width:70px}.bin-window>header>span{margin-inline-start:auto;color:var(--muted)}
.bin-window>header:focus-visible,.bin-window :is(select,input,button):focus-visible,.bin-table-head :focus-visible,.bin-view-tools :focus-visible,.bin-selection :focus-visible,.media-bin-chips :focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.bin-window-scroll{flex:1;min-height:0;overflow:auto;padding:6px}
.bin-source-link{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:6px;padding:8px 0;font-size:11px;color:var(--muted);overflow-wrap:anywhere}
`);
})();
