'use strict';
(() => {
  const $=id=>document.getElementById(id);
  const dict={title:'Protected nested editor (experimental)',about:'Play a saved revision using the ordinary Cut Studio H.264/AAC renderer. Only nested placements and child stills can be explicitly saved. Ordinary clips and media are preserved.',scope:'Nested still PNGs, 720p30, up to one minute. Download the same MP4 used for preview.',project:'Protected project ID',refresh:'Preview latest revision',revision:'Rendered revision',download:'Download MP4',workbench:'Open the nested workbench',timeline:'Parent clips',explain:'Ordinary clips are read only. Edit each nested placement independently.',item:'Item',track:'Track',start:'Start frame',source:'Source frame',length:'Length (frames)',children:'Shared child sequences',shared:'Edits update every placement that references the child.',save:'Save changes and preview',discard:'Discard unsaved edits'};
  const video=$('preview'),idInput=$('identifier');
  let current=null,busy=false,opened=null,draft=null,pending=false;
  const en=()=>$('language').value==='en';
  const t=(ko,english)=>en()?english:ko;
  function lang(){
    document.documentElement.lang=$('language').value;
    document.querySelectorAll('[data-text]').forEach(el=>{
      if(!el.dataset.ko)el.dataset.ko=el.textContent;
      el.textContent=en()?dict[el.dataset.text]:el.dataset.ko;
    });
  }
  $('language').value=localStorage.getItem('cutStudioLanguage')==='en'?'en':'ko';
  $('language').onchange=()=>{localStorage.setItem('cutStudioLanguage',$('language').value);lang();};lang();
  idInput.value=new URLSearchParams(location.search).get('id')||'';
  function status(message){$('status').textContent=message;}
  async function request(path,input){
    const options={cache:'no-store',headers:{'X-Cut-Studio':'local'}};
    if(input!==undefined){
      options.method='POST';options.headers['Content-Type']='application/json';options.body=JSON.stringify(input);
    }
    const response=await fetch(path,options);
    const data=await response.json();
    if(!response.ok)throw Error(data.error||response.statusText);
    return data;
  }
  function clear(){
    current=null;
    video.hidden=true;video.pause();video.removeAttribute('src');video.load();
    $('download').hidden=true;$('download').removeAttribute('href');
    $('revision').textContent='—';$('revision').dataset.revision='';
  }
  function saved(id){return request('/api/nested-native/'+encodeURIComponent(id));}
  async function verifyCurrent(){
    const snap=current;
    if(!snap||busy)return;
    try{
      const latest=await saved(snap.id);
      if(current===snap&&latest.revision!==snap.revision){
        clear();status(t('새 버전이 저장됐어요. 미리보기를 다시 만드세요.','A newer revision was saved. Refresh the preview.'));
      }
    }catch(e){if(current===snap){clear();status(e.message);}}
  }
  function sync(){
    idInput.disabled=$('refresh').disabled=busy;
    $('protected-edit').querySelectorAll('input,select').forEach(el=>el.disabled=busy);
    $('save-project').disabled=$('discard-project').disabled=busy||!pending;
  }
  function changed(){
    pending=true;clear();sync();
    status(t('저장하지 않은 변경이 있어요.','Unsaved changes.'));
  }
  function cell(row,value){
    const entry=row.insertCell();
    if(typeof value==='string')entry.textContent=value;
    else entry.append(value);
  }
  function timing(row,key,label,min,capped=1800){
    const input=document.createElement('input');
    input.type='number';input.required=true;input.min=min;input.max=capped;input.step='1';input.value=row[key];
    input.dataset.field=key;input.setAttribute('aria-label',label);
    input.oninput=()=>{row[key]=input.valueAsNumber;changed();};
    return input;
  }
  function openEditor(state){
    opened=state;draft=structuredClone(state.project);pending=false;
    $('protected-edit').hidden=false;
    const descriptor=draft.nestedTimeline;
    const parents=$('parent-rows');parents.replaceChildren();
    const rows=[...draft.clips.map(clip=>({ordinary:true,clip,start:Math.round(clip.start*draft.fps)})),
      ...descriptor.instances.map(clip=>({ordinary:false,clip,start:clip.startFrame}))];
    rows.sort((a,b)=>a.start-b.start||a.clip.id.localeCompare(b.clip.id));
    for(const {ordinary,clip,start} of rows){
      const row=parents.insertRow();row.dataset.clipId=clip.id;
      row.dataset.kind=ordinary?'ordinary':'nested';
      cell(row,ordinary?clip.id:clip.id+' → '+clip.sequenceId);
      cell(row,ordinary?clip.trackId:descriptor.trackId);
      for(const [key,value,min] of [['startFrame',start,0],['sourceFrame',Math.round((clip.sourceIn||0)*draft.fps),0],['lengthFrames',Math.round(clip.duration*draft.fps),1]]){
        cell(row,ordinary?String(value):timing(clip,key,clip.id+' '+key,min));
      }
    }
    const children=$('child-rows');children.replaceChildren();
    for(const child of descriptor.children){
      const field=document.createElement('fieldset');field.dataset.childId=child.id;
      const label=document.createElement('legend');label.textContent=child.id;
      field.append(label);
      const line=document.createElement('label');
      line.append(document.createTextNode(t('자식 길이 (프레임) ','Child length (frames) ')),
        timing(child,'durationFrames',child.id+' duration',1));
      field.append(line);
      const table=document.createElement('table'),body=table.createTBody();
      for(const item of child.items){
        const row=body.insertRow();row.dataset.childItem=item.id;
        cell(row,item.kind==='sequence'?item.id+' → '+item.sequenceId:item.id);
        for(const [key,min] of [['startFrame',0],['sourceFrame',0],['lengthFrames',1]])
          cell(row,timing(item,key,item.id+' '+key,min));
        if(item.kind==='media'){
          const selector=document.createElement('select');selector.dataset.field='assetId';selector.setAttribute('aria-label',item.id+' PNG');
          for(const id of state.stillAssetIds){
            const name=draft.assets.find(a=>a.id===id)?.name;
            selector.add(new Option(typeof name==='string'?name:id,id));
          }
          selector.value=item.assetId;
          selector.onchange=()=>{item.assetId=selector.value;changed();};
          cell(row,selector);
        }else cell(row,'—');
      }
      field.append(table);children.append(field);
    }
    sync();
  }
  async function show(state){
    const id=state.project.id,revision=state.revision;
    const {id:job}=await request('/api/nested-native/render',{id,expectedRevision:revision});
    for(let tries=0;tries<600;tries++){
      const r=await request('/api/render/'+encodeURIComponent(job));
      if(r.state==='failed'||r.state==='cancelled')throw Error(r.error||r.state);
      if(r.state==='complete'){
        if((await saved(id)).revision!==revision)
          throw Error(t('렌더 중에 새 버전이 저장됐어요. 다시 미리보기를 누르세요.','The project changed during rendering. Refresh the preview.'));
        const out=new URL(r.url,location.origin);
        if(out.origin!==location.origin||!out.pathname.startsWith('/exports/'))throw Error('Export URL');
        const url=out.href;out.searchParams.set('download','');
        current={id,revision};video.src=url;video.hidden=false;
        $('download').href=out.href;$('download').hidden=false;
        $('revision').textContent=revision.slice(0,12);$('revision').dataset.revision=revision;
        status(t('미리보기가 준비됐어요.','Preview ready.'));
        return;
      }
      status(t('미리보기 렌더링 중…','Rendering preview…'));
      await new Promise(resolve=>setTimeout(resolve,250));
    }
    throw Error(t('미리보기 대기 시간이 지났어요.','Preview timed out.'));
  }
  function discardApproved(){return !pending||confirm(t('저장하지 않은 변경을 버릴까요?','Discard unsaved changes?'));}
  $('form').onsubmit=async event=>{
    event.preventDefault();
    if(busy||!discardApproved())return;
    const id=idInput.value.trim();
    if(!/^nest-native-[A-Za-z0-9_-]{1,42}$/.test(id)){
      status(t('보호 프로젝트 ID를 확인하세요.','Enter a valid protected project ID.'));return;
    }
    busy=true;sync();clear();
    try{
      status(t('저장된 버전을 다시 확인하는 중…','Reading the saved revision…'));
      const state=await saved(id);
      openEditor(state);
      history.replaceState(null,'','?id='+encodeURIComponent(id));
      await show(state);
    }catch(e){clear();status(e.message);}
    finally{busy=false;sync();}
  };
  $('protected-edit').onsubmit=async event=>{
    event.preventDefault();
    if(busy||!opened||!pending)return;
    busy=true;sync();clear();
    try{
      const state=await request('/api/nested-native/save',{project:draft,expectedRevision:opened.revision});
      openEditor(state);
      status(t('변경을 저장했어요. 미리보기를 만드는 중…','Saved. Rendering preview…'));
      try{await show(state);}
      catch(e){status(t('저장됐지만 미리보기를 열지 못했어요: ','Saved, but preview failed: ')+e.message);}
    }catch(e){status(e.message);}
    finally{busy=false;sync();}
  };
  $('discard-project').onclick=()=>{
    if(!opened||!discardApproved())return;
    openEditor(opened);status(t('저장 전 변경을 취소했어요.','Unsaved changes discarded.'));
  };
  idInput.oninput=()=>{
    clear();
    if(opened&&idInput.value.trim()!==opened.project.id){
      $('protected-edit').hidden=true;
    }else if(opened)$('protected-edit').hidden=false;
    if(!pending)status('');
  };
  addEventListener('beforeunload',event=>{if(pending){event.preventDefault();event.returnValue=true;}});
  addEventListener('focus',verifyCurrent);
  video.addEventListener('play',verifyCurrent);
  if(/^nest-native-[A-Za-z0-9_-]{1,42}$/.test(idInput.value)){
    // Opening from the project list loads validated edit state, not a
    // render. The user explicitly chooses when to generate a preview.
    busy=true;sync();
    saved(idInput.value).then(state=>{
      openEditor(state);
      status(t('보호 프로젝트를 열었어요. 미리보기는 버튼을 눌러 만드세요.',
               'Protected project opened. Use Preview to render it.'));
    }).catch(e=>status(e.message)).finally(()=>{busy=false;sync();});
  }
})();
