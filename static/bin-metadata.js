// Tags, ratings, descriptions, dates and custom columns of the media bin (project field
// `binMetadata`), the filter panel that uses them, and the dialogs that edit them.
(() => {
  'use strict';
  const COLORS=Object.freeze({
    red:['빨강','Red','#ef7067'],orange:['주황','Orange','#ee9a55'],yellow:['노랑','Yellow','#e3c84c'],
    green:['초록','Green','#6cc070'],teal:['청록','Teal','#4fbdb1'],blue:['파랑','Blue','#6b9ff0'],
    purple:['보라','Purple','#ab86f0'],pink:['분홍','Pink','#e883b6'],gray:['회색','Gray','#a6a9b5']
  });
  const LIMITS=Object.freeze({tags:64,assetTags:12,columns:12,name:40,value:120,text:500});
  const NO_FILTER=Object.freeze({tags:[],tagMode:'any',rating:'any',from:'',to:''});
  const SORTS=Object.freeze({ratingDesc:'rating',ratingAsc:'rating',dateDesc:'date',dateAsc:'date',tagAsc:'tag',descriptionAsc:'description'});
  const fold=value=>String(value??'').normalize('NFKC').toLowerCase().trim();
  const sameName=value=>String(value??'').normalize('NFC').toLowerCase();
  const cut=(value,max)=>Array.from(value.trim()).slice(0,max).join('').trim();
  // The same rules as bin_metadata.py, so a value typed here is always accepted there.
  const line=(value,max)=>cut(String(value??'').normalize('NFC').replace(/[\p{Cc}\p{Cs}\p{Zl}\p{Zp}]+/gu,' '),max);
  const lines=(value,max)=>cut(String(value??'').normalize('NFC').replace(/\r\n?|[\p{Zl}\p{Zp}]/gu,'\n').replace(/[\p{Cc}\p{Cs}]/gu,c=>c==='\n'?c:' '),max);
  function validDate(value){
    const m=/^([0-9]{4})-([0-9]{2})-([0-9]{2})$/.exec(value??'');
    if(!m||m[1]==='0000')return false;
    const d=new Date(value+'T00:00:00Z');
    return !Number.isNaN(d.getTime())&&d.toISOString().slice(0,10)===value;
  }
  const read=project=>({tags:project?.binMetadata?.tags??[],columns:project?.binMetadata?.columns??[],items:project?.binMetadata?.items??{}});
  const itemOf=(meta,id)=>Object.hasOwn(meta.items,id)?meta.items[id]:{};
  // Empty rows are left out, and so is the whole field: an untouched project saves as before.
  function compact(meta){
    const items={};
    for(const [id,row] of Object.entries(meta.items)){
      const next={};
      for(const k of ['tags','rating','description','date','poster','values']){
        const value=row[k];
        if(Array.isArray(value)?value.length:k==='values'?value&&Object.keys(value).length:value)next[k]=value;
      }
      if(Object.keys(next).length)items[id]=next;
    }
    return meta.tags.length||meta.columns.length||Object.keys(items).length?{tags:meta.tags,columns:meta.columns,items}:null;
  }
  function store(project,meta){
    const next=compact(meta);
    if(next)project.binMetadata=next;else delete project.binMetadata;
  }
  // Applies the given fields to every listed asset. Returns {meta} or {error}.
  function describe(meta,ids,patch){
    const items={...meta.items},known=new Set(meta.tags.map(t=>t.id)),columns=new Set(meta.columns.map(c=>c.id));
    const add=patch.addTags??[],drop=new Set(patch.removeTags??[]);
    if(add.some(t=>!known.has(t)))return {error:'tag'};
    if(patch.rating!=null&&!(Number.isInteger(patch.rating)&&patch.rating>=0&&patch.rating<=5))return {error:'rating'};
    if(patch.date&&!validDate(patch.date))return {error:'date'};
    if(Object.keys(patch.values??{}).some(k=>!columns.has(k)))return {error:'column'};
    for(const id of ids){
      const row={...itemOf(meta,id)};
      const tags=[...(row.tags??[]).filter(t=>!drop.has(t))];
      for(const t of add)if(!tags.includes(t))tags.push(t);
      if(tags.length>LIMITS.assetTags)return {error:'assetTags'};
      row.tags=tags;
      if(patch.rating!=null)row.rating=patch.rating;
      if(patch.description!=null)row.description=lines(patch.description,LIMITS.text);
      if(patch.date!=null)row.date=patch.date;
      if(patch.poster!==undefined)row.poster=patch.poster;
      if(patch.values){
        row.values={...row.values};
        for(const [k,v] of Object.entries(patch.values)){const text=line(v,LIMITS.value);if(text)row.values[k]=text;else delete row.values[k];}
      }
      items[id]=row;
    }
    return {meta:{...meta,items}};
  }
  function saveNamed(rows,row,limit){
    const name=line(row.name,LIMITS.name);
    if(!name)return {error:'name'};
    if(rows.some(r=>r.id!==row.id&&sameName(r.name)===sameName(name)))return {error:'duplicate'};
    const exists=rows.some(r=>r.id===row.id);
    if(!exists&&rows.length>=limit)return {error:'limit'};
    const next={...row,name};
    return {rows:exists?rows.map(r=>r.id===row.id?next:r):[...rows,next]};
  }
  function saveTag(meta,tag){
    if(!Object.hasOwn(COLORS,tag.color))return {error:'color'};
    const result=saveNamed(meta.tags,{id:tag.id,name:tag.name,color:tag.color},LIMITS.tags);
    return result.error?result:{meta:{...meta,tags:result.rows}};
  }
  function saveColumn(meta,column){
    const result=saveNamed(meta.columns,{id:column.id,name:column.name},LIMITS.columns);
    return result.error?result:{meta:{...meta,columns:result.rows}};
  }
  const mapItems=(meta,fn)=>Object.fromEntries(Object.entries(meta.items).map(([id,row])=>[id,fn(row)]));
  const dropTag=(meta,id)=>({...meta,tags:meta.tags.filter(t=>t.id!==id),items:mapItems(meta,row=>row.tags?{...row,tags:row.tags.filter(t=>t!==id)}:row)});
  function dropColumn(meta,id){
    return {...meta,columns:meta.columns.filter(c=>c.id!==id),items:mapItems(meta,row=>{
      if(!row.values||!Object.hasOwn(row.values,id))return row;
      const values={...row.values};delete values[id];return {...row,values};
    })};
  }
  // Rows of assets that left the project disappear with them; undo brings both back.
  function prune(project){
    const meta=read(project),ids=new Set(project.assets.map(a=>a.id));
    if(Object.keys(meta.items).every(id=>ids.has(id)))return false;
    store(project,{...meta,items:Object.fromEntries(Object.entries(meta.items).filter(([id])=>ids.has(id)))});
    return true;
  }
  function transfer(project,from,to){
    const items=project.binMetadata?.items;
    if(from===to||!items||!Object.hasOwn(items,from))return;
    items[to]??=items[from];delete items[from];
  }
  // Same category: any of the choices. Different categories: all of them.
  function accepts(meta,id,filter=NO_FILTER){
    const row=itemOf(meta,id),tags=row.tags??[],rating=row.rating??0;
    if(filter.tags.length&&!(filter.tagMode==='all'?filter.tags.every(t=>tags.includes(t)):filter.tags.some(t=>tags.includes(t))))return false;
    if(filter.rating==='none'?rating!==0:filter.rating!=='any'&&rating<Number(filter.rating))return false;
    if((filter.from||filter.to)&&!row.date)return false;
    return !(filter.from&&row.date<filter.from)&&!(filter.to&&row.date>filter.to);
  }
  const words=new WeakMap();
  // Name, description, tags, date and custom columns, folded once per asset and metadata row.
  function searchText(meta,asset){
    const row=Object.hasOwn(meta.items,asset.id)?meta.items[asset.id]:null,known=words.get(asset);
    if(known&&known.row===row&&known.name===asset.name&&(!row?.tags||known.tags===meta.tags))return known.text;
    const names=(row?.tags??[]).map(id=>meta.tags.find(t=>t.id===id)?.name??'');
    const text=fold([asset.name,row?.description??'',row?.date??'',...names,...Object.values(row?.values??{})].join('\n'));
    words.set(asset,{row,tags:meta.tags,name:asset.name,text});
    return text;
  }
  const order=(a,b)=>a<b?-1:a>b?1:0;
  // Missing values follow the known ones in both directions.
  function compare(meta,sort,a,b){
    const family=SORTS[sort];if(!family)return 0;
    const value=asset=>{
      const row=itemOf(meta,asset.id);
      if(family==='tag')return row.tags?.length?row.tags.map(id=>sameName(meta.tags.find(t=>t.id===id)?.name)).sort().join('\n'):null;
      return family==='rating'?row.rating??null:family==='date'?row.date??null:row.description?sameName(row.description):null;
    };
    const x=value(a),y=value(b);
    if(x===null||y===null)return x===y?0:x===null?1:-1;
    return sort.endsWith('Desc')?order(y,x):order(x,y);
  }
  const stars=n=>'★'.repeat(n)+'☆'.repeat(5-n);
  const api=Object.freeze({COLORS,LIMITS,NO_FILTER,SORTS,fold,line,lines,validDate,read,itemOf,compact,store,describe,saveTag,saveColumn,
    dropTag,dropColumn,prune,transfer,accepts,searchText,compare,stars});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}

  const F=window.CutStudioFeatures,ui=F.ui,{node,pick}=ui;
  const t=(ko,en)=>pick([ko,en]);
  const errors={
    name:['이름을 입력하세요.','Enter a name.'],duplicate:['같은 이름이 이미 있어요.','That name already exists.'],
    limit:['더 만들 수 없어요. 태그는 64개, 열은 12개까지예요.','No more can be added: 64 tags and 12 columns at most.'],
    assetTags:['미디어 하나에 태그는 12개까지 붙일 수 있어요.','One item can carry up to 12 tags.'],
    date:['날짜를 올바르게 입력하세요.','Enter a valid date.'],color:['태그 색을 고르세요.','Choose a tag colour.'],
    tag:['태그가 바뀌었어요. 다시 여세요.','The tags changed. Open this again.'],rating:['별점이 올바르지 않아요.','The rating is not valid.'],
    column:['열이 바뀌었어요. 다시 여세요.','The columns changed. Open this again.']
  };
  function chip(tag){
    const n=node('span','bin-tag',tag.name);n.style.setProperty('--tag',COLORS[tag.color]?.[2]??COLORS.gray[2]);
    n.title=t('태그: ','Tag: ')+tag.name+' ('+pick(COLORS[tag.color]??COLORS.gray)+')';return n;
  }
  // The filter controls that media-bin.js shows below its own search, type and usage controls.
  function filterPanel(parent,{changed}){
    let state={...NO_FILTER,tags:[]},signature='';
    const box=node('details','bin-filter'),summary=node('summary'),body=node('div','bin-filter-body');
    box.append(summary,body);parent.append(box);
    const set=patch=>{state={...state,...patch};signature='';changed();};
    function sync(project){
      const meta=read(project);
      const known=state.tags.filter(id=>meta.tags.some(tag=>tag.id===id));
      if(known.length!==state.tags.length)state={...state,tags:known};
      const next=JSON.stringify([document.documentElement.lang,meta.tags,state]);
      if(signature===next)return;
      signature=next;
      const at=document.activeElement&&body.contains(document.activeElement)?document.activeElement.dataset.control:null;
      summary.textContent=t('태그·별점·날짜 필터','Tag, rating and date filters');
      const mode=ui.select([['any',t('하나라도 있으면','Any of them')],['all',t('모두 있으면','All of them')]],state.tagMode);
      mode.dataset.control='mode';mode.addEventListener('change',()=>set({tagMode:mode.value}));
      const tags=node('fieldset','bin-filter-tags'),legend=node('legend',null,t('태그','Tags'));tags.append(legend);
      for(const tag of meta.tags){
        const input=ui.input('checkbox',state.tags.includes(tag.id));input.dataset.control='tag-'+tag.id;
        input.addEventListener('change',()=>set({tags:input.checked?[...state.tags,tag.id]:state.tags.filter(id=>id!==tag.id)}));
        const label=node('label');label.append(input,chip(tag));tags.append(label);
      }
      if(meta.tags.length)tags.append(ui.field(t('고른 태그가','Match'),mode));
      else tags.append(node('p',null,t('아직 태그가 없어요. ‘태그와 열 관리’에서 만드세요.','No tags yet. Create them in “Manage tags and columns”.')));
      const rating=ui.select([['any',t('별점 전체','Any rating')],...[5,4,3,2,1].map(n=>[String(n),stars(n)+t(n<5?' 이상':'',n<5?' or more':'')]),['none',t('별점 없음','No rating')]],state.rating);
      rating.dataset.control='rating';rating.addEventListener('change',()=>set({rating:rating.value}));
      const from=ui.input('date',state.from),to=ui.input('date',state.to);
      from.dataset.control='from';to.dataset.control='to';
      from.addEventListener('change',()=>set({from:validDate(from.value)?from.value:''}));
      to.addEventListener('change',()=>set({to:validDate(to.value)?to.value:''}));
      body.replaceChildren(tags,ui.field(t('별점','Rating'),rating),ui.field(t('촬영일 시작','Shot from'),from),ui.field(t('촬영일 끝','Shot until'),to));
      if(at)[...body.querySelectorAll('[data-control]')].find(n=>n.dataset.control===at)?.focus({preventScroll:true});
    }
    return {
      sync,get state(){return state;},
      restore(value){
        const tags=Array.isArray(value?.tags)?value.tags.filter(x=>typeof x==='string').slice(0,LIMITS.tags):[];
        state={tags,tagMode:value?.tagMode==='all'?'all':'any',
          rating:['none','1','2','3','4','5'].includes(value?.rating)?value.rating:'any',
          from:validDate(value?.from)?value.from:'',to:validDate(value?.to)?value.to:''};
        signature='';
      },
      // Active conditions as [text, remove] for the chip row.
      chips(project){
        const meta=read(project),rows=[];
        for(const id of state.tags)rows.push([t('태그: ','Tag: ')+(meta.tags.find(tag=>tag.id===id)?.name??''),()=>set({tags:state.tags.filter(x=>x!==id)})]);
        if(state.tags.length>1)rows.push([state.tagMode==='all'?t('태그 모두 일치','Match all tags'):t('태그 하나라도 일치','Match any tag'),()=>set({tagMode:state.tagMode==='all'?'any':'all'}),true]);
        if(state.rating!=='any')rows.push([state.rating==='none'?t('별점 없음','No rating'):'★ '+state.rating+t(' 이상','+'),()=>set({rating:'any'})]);
        if(state.from)rows.push([t('촬영일 ','Shot ')+state.from+t('부터',' or later'),()=>set({from:''})]);
        if(state.to)rows.push([t('촬영일 ','Shot ')+state.to+t('까지',' or earlier'),()=>set({to:''})]);
        return rows;
      }
    };
  }
  let openEditor=()=>{},openManager=()=>{};
  window.CutStudioBinMetadata=Object.freeze({...api,chip,filterPanel,edit:ids=>openEditor(ids),manage:()=>openManager()});

  F.declareRootField('binMetadata');
  F.register('bin-metadata',host=>{
    const known=ids=>ids.filter(id=>host.project.assets.some(a=>a.id===id));
    // One undo step for any metadata change; false when it was refused.
    function commit(result,label,say=host.notify){
      if(result.error){say(pick(errors[result.error]),true);return false;}
      if(JSON.stringify(compact(result.meta))===JSON.stringify(host.project.binMetadata??null))return true;
      host.mutate(()=>store(host.project,result.meta),label);return true;
    }
    let targets=[];
    const editor=ui.dialog({id:'bin-info-dialog',ko:'미디어 정보',en:'Media details',build(body,dialog){
      const ids=known(targets),meta=read(host.project),rows=ids.map(id=>itemOf(meta,id));
      if(!ids.length){body.append(node('p',null,t('고른 미디어가 없어요.','No media is selected.')));return;}
      const shared=get=>{const first=get(rows[0]);return rows.every(r=>get(r)===first)?first:null;};
      const many=ids.length>1,mixed=t('여러 값 (비워 두면 그대로)','Several values (leave empty to keep them)');
      body.append(node('p',null,many?t(ids.length+'개 미디어를 함께 편집해요. 바꾼 항목만 적용돼요.','Editing '+ids.length+' items. Only changed fields are applied.'):host.project.assets.find(a=>a.id===ids[0]).name));
      const start={};
      const touched=(name,input,value)=>{start[name]=input.value=value??'';if(value===null)input.placeholder=mixed;return ()=>input.value!==start[name];};
      const ratingValue=shared(r=>r.rating??0);
      const rating=ui.select([...(ratingValue===null?[['keep',t('여러 별점 (그대로)','Several ratings (keep)')]]:[]),['0',t('별점 없음','No rating')],...[1,2,3,4,5].map(n=>[String(n),stars(n)+' '+n])],ratingValue===null?'keep':String(ratingValue));
      const tags=node('fieldset','bin-filter-tags'),boxes=[];tags.append(node('legend',null,t('태그','Tags')));
      for(const tag of meta.tags){
        const count=rows.filter(r=>r.tags?.includes(tag.id)).length,input=ui.input('checkbox',count===rows.length);
        input.indeterminate=count>0&&count<rows.length;
        let changed=false;input.addEventListener('change',()=>{changed=true;});
        const label=node('label');label.append(input,chip(tag));
        if(input.indeterminate)label.append(node('small',null,count+'/'+rows.length));
        tags.append(label);boxes.push([tag.id,input,()=>changed]);
      }
      const fresh=ui.input('text','',{maxLength:80,placeholder:t('새 태그 이름','New tag name')}),color=ui.select(Object.entries(COLORS).map(([id,names])=>[id,pick(names)]),'blue');
      fresh.setAttribute('aria-label',t('새 태그 이름','New tag name'));color.setAttribute('aria-label',t('새 태그 색','New tag colour'));
      const row=node('div','bin-inline');row.append(fresh,color);tags.append(row);
      const description=node('textarea');description.rows=3;description.maxLength=LIMITS.text*2;
      const descriptionChanged=touched('description',description,shared(r=>r.description??''));
      const date=ui.input('date',''),dateChanged=touched('date',date,shared(r=>r.date??''));
      const values=meta.columns.map(c=>{const input=ui.input('text','',{maxLength:LIMITS.value*2});return [c,input,touched('value-'+c.id,input,shared(r=>r.values?.[c.id]??''))];});
      body.append(ui.field(t('별점','Rating'),rating),tags,ui.field(t('설명','Description'),description),ui.field(t('촬영일','Shooting date'),date),
        ...values.map(([c,input])=>ui.field(c.name,input)),
        ui.actions(ui.button(t('태그와 열 관리','Manage tags and columns'),()=>{dialog.close();openManager();}),ui.button(t('저장','Save'),()=>{
          let next=read(host.project);
          const now=known(ids),patch={addTags:[],removeTags:[]};
          if(now.length!==ids.length){dialog.say(t('미디어 목록이 바뀌었어요. 다시 여세요.','The media list changed. Open this again.'),true);return;}
          for(const [id,input,changed] of boxes)if(changed())(input.checked?patch.addTags:patch.removeTags).push(id);
          if(line(fresh.value,LIMITS.name)){
            const same=next.tags.find(tag=>sameName(tag.name)===sameName(line(fresh.value,LIMITS.name))),id=same?.id??host.uid();
            if(!same){const made=saveTag(next,{id,name:fresh.value,color:color.value});if(made.error){dialog.say(pick(errors[made.error]),true);return;}next=made.meta;}
            patch.addTags.push(id);
          }
          if(rating.value!=='keep')patch.rating=Number(rating.value);
          if(descriptionChanged())patch.description=description.value;
          if(!date.validity.valid){dialog.say(pick(errors.date),true);return;}
          if(dateChanged())patch.date=date.value;
          const changedValues=values.filter(([,,changed])=>changed()).map(([c,input])=>[c.id,input.value]);
          if(changedValues.length)patch.values=Object.fromEntries(changedValues);
          if(commit(describe(next,ids,patch),['미디어 정보 편집','Edit media details'],dialog.say))dialog.close();
        },{primary:true})));
    }});
    openEditor=ids=>{targets=[...ids];editor.open();};
    const manager=ui.dialog({id:'bin-tags-dialog',ko:'태그와 열 관리',en:'Manage tags and columns',build(body,dialog){
      const meta=read(host.project),used=new Map();
      for(const row of Object.values(meta.items))for(const id of row.tags??[])used.set(id,(used.get(id)??0)+1);
      const apply=(result,label,done)=>{if(commit(result,label,dialog.say)){dialog.refresh();dialog.say(done);}};
      const tags=node('fieldset');tags.append(node('legend',null,t('태그','Tags')+' '+meta.tags.length+'/'+LIMITS.tags));
      const list=node('ul');
      for(const tag of meta.tags){
        const li=node('li'),name=ui.input('text',tag.name,{maxLength:80}),color=ui.select(Object.entries(COLORS).map(([id,names])=>[id,pick(names)]),tag.color);
        name.setAttribute('aria-label',t('태그 이름: ','Tag name: ')+tag.name);color.setAttribute('aria-label',t('태그 색: ','Tag colour: ')+tag.name);
        const save=()=>apply(saveTag(read(host.project),{id:tag.id,name:name.value,color:color.value}),['태그 수정','Edit tag'],t('태그를 바꿨어요.','Tag changed.'));
        name.addEventListener('change',save);color.addEventListener('change',save);
        const count=used.get(tag.id)??0,remove=ui.button(t('삭제','Delete'),()=>{
          if(count&&remove.dataset.sure!=='1'){remove.dataset.sure='1';remove.textContent=t(count+'개에서 떼고 삭제','Remove from '+count+' and delete');return;}
          const next=dropTag(read(host.project),tag.id);
          host.mutate(()=>{store(host.project,next);window.CutStudioSubclips?.dropTag(host.project,tag.id);},['태그 삭제','Delete tag']);
          dialog.refresh();dialog.say(t('태그를 지웠어요. 미디어는 그대로예요.','Tag deleted. The media is unchanged.'));
        },{danger:true});
        remove.setAttribute('aria-label',t('태그 삭제: ','Delete tag: ')+tag.name);
        li.append(chip(tag),name,color,node('span',null,t(count+'개','×'+count)),remove);list.append(li);
      }
      const newName=ui.input('text','',{maxLength:80}),newColor=ui.select(Object.entries(COLORS).map(([id,names])=>[id,pick(names)]),'blue');
      const add=node('form','bin-inline');add.append(ui.field(t('새 태그','New tag'),newName),ui.field(t('색','Colour'),newColor));
      const addButton=node('button','primary',t('태그 만들기','Create tag'));addButton.type='submit';add.append(addButton);
      add.addEventListener('submit',ev=>{ev.preventDefault();apply(saveTag(read(host.project),{id:host.uid(),name:newName.value,color:newColor.value}),['태그 만들기','Create tag'],t('태그를 만들었어요.','Tag created.'));body.querySelector('form input')?.focus();});
      tags.append(...(meta.tags.length?[list]:[node('p',null,t('아직 태그가 없어요.','No tags yet.'))]),add);
      const columns=node('fieldset');columns.append(node('legend',null,t('프로젝트 전용 열','Project columns')+' '+meta.columns.length+'/'+LIMITS.columns));
      const rows=node('ul');
      for(const column of meta.columns){
        const li=node('li'),name=ui.input('text',column.name,{maxLength:80});name.className='grow';
        name.setAttribute('aria-label',t('열 이름: ','Column name: ')+column.name);
        name.addEventListener('change',()=>apply(saveColumn(read(host.project),{id:column.id,name:name.value}),['열 이름 변경','Rename column'],t('열 이름을 바꿨어요.','Column renamed.')));
        const filled=Object.values(meta.items).filter(r=>r.values?.[column.id]).length,remove=ui.button(t('삭제','Delete'),()=>{
          if(filled&&remove.dataset.sure!=='1'){remove.dataset.sure='1';remove.textContent=t('값 '+filled+'개도 삭제','Also delete '+filled+' values');return;}
          apply({meta:dropColumn(read(host.project),column.id)},['열 삭제','Delete column'],t('열을 지웠어요.','Column deleted.'));
        },{danger:true});
        remove.setAttribute('aria-label',t('열 삭제: ','Delete column: ')+column.name);li.append(name,remove);rows.append(li);
      }
      const columnName=ui.input('text','',{maxLength:80,placeholder:t('예: 장소, 카메라','e.g. Location, Camera')}),addColumn=node('form','bin-inline');
      const columnButton=node('button',null,t('열 추가','Add column'));columnButton.type='submit';
      addColumn.append(ui.field(t('새 열','New column'),columnName),columnButton);
      addColumn.addEventListener('submit',ev=>{ev.preventDefault();apply(saveColumn(read(host.project),{id:host.uid(),name:columnName.value}),['열 추가','Add column'],t('열을 추가했어요. 표 보기와 미디어 정보에서 쓸 수 있어요.','Column added. Use it in the table view and in media details.'));});
      columns.append(...(meta.columns.length?[rows]:[]),addColumn);
      body.append(tags,columns);
    }});
    openManager=()=>manager.open();
    F.command({id:'bin.tags',ko:'미디어 태그와 열 관리',en:'Manage media tags and columns',group:'media',keywords:'tag label color 태그 색 열 column',run:openManager});
    F.command({id:'bin.details',ko:'고른 미디어 정보 편집',en:'Edit details of the selected media',group:'media',keywords:'rating description date 별점 설명 날짜',
      enabled:()=>(window.CutStudioBinViews?.selected()??[]).length>0,run:()=>openEditor(window.CutStudioBinViews.selected())});
    // Tags, rating and the details button share the last line of a card with the usage button.
    F.on('assetCard',({card,asset})=>{
      const meta=read(host.project),row=itemOf(meta,asset.id),foot=node('div','bin-card-foot'),labels=node('span','bin-card-tags');
      for(const id of row.tags??[]){const tag=meta.tags.find(x=>x.id===id);if(tag)labels.append(chip(tag));}
      if(row.rating){const n=node('span','bin-rating','★'+row.rating);n.setAttribute('role','img');n.setAttribute('aria-label',t('별점 '+row.rating,'Rating '+row.rating));foot.append(n);}
      const info=ui.button(t('정보','Info'),()=>{const chosen=window.CutStudioBinViews?.selected()??[];openEditor(chosen.includes(asset.id)?chosen:[asset.id]);});
      info.className='bin-info';info.title=[row.description,row.date].filter(Boolean).join('\n')||t('태그·별점·설명 편집','Edit tags, rating and description');
      info.setAttribute('aria-label',t('미디어 정보: ','Media details: ')+asset.name);
      foot.append(labels,info,...card.querySelectorAll('.asset-usage-open'));card.append(foot);
    },20);
    F.on('render',()=>prune(host.project),10);
  });
  ui.style('bin-metadata',`
.bin-tag{--tag:#a6a9b5;display:inline-block;max-width:100%;padding:0 6px;border:1px solid var(--tag);border-inline-start-width:5px;border-radius:5px;color:var(--text);font-size:10px;line-height:16px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.bin-card-foot{grid-column:1/-1;display:flex;align-items:center;gap:5px;min-width:0}
.bin-card-tags{flex:1;min-width:0;display:flex;gap:3px;overflow:hidden}
.bin-card-foot button{flex:none;font-size:10px;min-height:22px;padding:1px 7px;white-space:nowrap}
.bin-rating{color:#ffd76a;font-size:11px;flex:none}
.bin-filter{border:1px solid #3a3d49;border-radius:6px;padding:4px 7px;font-size:11px;min-width:0}
.bin-filter summary{cursor:pointer}
.bin-filter-body{display:grid;gap:6px;padding-top:6px}
.bin-filter-body label{display:flex;align-items:center;gap:6px;min-width:0}
.bin-filter-body :is(select,input[type=date]){flex:1;min-width:0;background:#181a23;color:var(--text);border:1px solid #4a445d;border-radius:6px;padding:3px 5px;font:inherit}
.bin-filter-tags{display:flex!important;flex-wrap:wrap;gap:5px 9px;margin:0;padding:6px 8px;border:1px solid #3a3d49;border-radius:6px;min-width:0}
.bin-filter-tags label{display:inline-flex!important;align-items:center;gap:4px;max-width:100%}
.bin-filter-tags p{margin:0;color:var(--muted)}
.bin-filter :focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.bin-inline{display:flex;flex-wrap:wrap;gap:8px;align-items:end}
.bin-inline>*{flex:1;min-width:110px}.bin-inline>button{flex:none;min-width:0}
`);
})();
