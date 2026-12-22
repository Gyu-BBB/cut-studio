(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const en=()=>document.documentElement.lang.startsWith('en');
  const msg=(a,b)=>en()?b:a;
  const KEY='cutstudio.titleMotion.library.v1', LIMIT=20;
  const SCHEMA='cut-studio.title-motion-template', FORMAT=1, FILE_LIMIT=10, BYTE_LIMIT=16*1024;
  const REV_LIMIT=9999, isRevision=v=>Number.isInteger(v)&&v>=1&&v<=REV_LIMIT;
  const safeName=(name,max)=>typeof name==='string'&&name.length<=max&&name.trim()===name&&!!name&&!/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/u.test(name);
  const label={title:['제목 등장','Title reveal'],lower:['로어 서드','Lower third'],intro:['인트로','Intro']};
  const pose=(t,x,y,ease='linear')=>({t,x,y,ease});
  const key=(t,v,ease='linear')=>({t,v,ease});
  const recipes={
    title:()=>({x:.5,y:.47,textAlign:'center',fontSize:94,motionKeys:[pose(0,.5,.56,'easeOut'),pose(.32,.5,.47),pose(1,.5,.47)],
     transformKeys:{opacity:[key(0,.25,'easeOut'),key(.28,1),key(.85,1,'easeIn'),key(1,0)]}}),
    lower:()=>({x:.16,y:.79,textAlign:'left',fontSize:60,motionKeys:[pose(0,.05,.79,'easeOut'),pose(.34,.16,.79),pose(.8,.16,.79,'easeIn'),pose(1,.05,.79)],
     transformKeys:{opacity:[key(0,.32,'easeOut'),key(.30,1),key(.8,1,'easeIn'),key(1,0)]}}),
    intro:()=>({x:.5,y:.48,textAlign:'center',fontSize:116,motionKeys:[pose(0,.5,.48),pose(1,.5,.48)],
     transformKeys:{scale:[key(0,.7,'easeOut'),key(.38,1),key(.8,1,'easeIn'),key(1,1.12)],opacity:[key(0,.25,'easeOut'),key(.27,1),key(.8,1,'easeIn'),key(1,0)]}})
  };
  function valid(v){
    if(!v||typeof v!=='object'||Object.getPrototypeOf(v)!==Object.prototype||!Object.hasOwn(recipes,v.recipe)
       ||typeof v.text!=='string'||!v.text.trim()||v.text.length>120||/[\u0000-\u0008\u000b-\u001f\u007f]/u.test(v.text)
       ||typeof v.font!=='string'||v.font.length>80||/[\u0000-\u001f\u007f]/u.test(v.font)||!v.font
       ||typeof v.color!=='string'||!/^#[0-9a-f]{6}$/iu.test(v.color)
       ||typeof v.duration!=='number'||!Number.isFinite(v.duration)||v.duration<.6||v.duration>10)return null;
    return {recipe:v.recipe,text:v.text,font:v.font,color:v.color,duration:v.duration};
  }
  function portable(v){
    const allowed=['schema','version','revision','name','settings'];
    if(!v||typeof v!=='object'||Object.keys(v).length!==allowed.length||allowed.some(k=>!Object.hasOwn(v,k))||v.schema!==SCHEMA||v.version!==FORMAT)
      throw new Error('format');
    const settings=valid(v.settings);
    if(!safeName(v.name,40)||!isRevision(v.revision)||!settings||Object.keys(v.settings).length!==5)
      throw new Error('invalid');
    return {name:v.name,revision:v.revision,version:v.version,settings};
  }
  const identity=t=>JSON.stringify([t.name.normalize('NFC'),t.revision??null]);
  function mount({fonts,add,stop}){
    const list=$('title-motion-library'), dialog=$('title-motion-dialog'),form=$('title-motion-form');
    const status=$('title-motion-status');
    const files=$('title-motion-files'), results=$('title-motion-results'), importButton=$('title-motion-import');
    let library=[],rows=[], generation=0;
    function read(){
      const raw=JSON.parse(localStorage.getItem(KEY)||'[]');
      return Array.isArray(raw)?raw.slice(0,LIMIT).flatMap(s=>{
        if(!safeName(s?.name,40))return [];
        const settings=valid(s?.settings);
        if(!settings)return [];
        if(s.revision===undefined)return [{name:s.name,settings}];
        if(!isRevision(s.revision)||s.version!==FORMAT||!safeName(s.file,180))return [];
        return [{name:s.name,settings,revision:s.revision,version:FORMAT,file:s.file}];
      }):[];
    }
    try{library=read();}catch{}
    const option=(v,name)=>new Option(name,v);
    const error=(ko,en)=>{status.textContent=msg(ko,en);};
    const capture=()=>valid({recipe:$('title-motion-recipe').value,text:$('title-motion-text').value,
      font:$('title-motion-font').value,color:$('title-motion-color').value,duration:$('title-motion-duration').valueAsNumber});
    function assign(v){
      $('title-motion-recipe').value=v.recipe;$('title-motion-text').value=v.text;
      $('title-motion-color').value=v.color;$('title-motion-font').value=v.font;$('title-motion-duration').value=String(v.duration);
      if(!fonts().includes(v.font))error('저장한 글꼴이 없어요. 다른 글꼴을 선택하세요.','The saved font is unavailable; choose another font.');
    }
    const display=t=>t.revision===undefined?t.name:t.name+` · r${t.revision} · ${t.file}`;
    function refreshLibrary(index=''){
      list.replaceChildren(option('',msg('저장된 템플릿 선택','Choose a saved template')),
        ...library.map((s,i)=>option(String(i),display(s))));
      list.value=index;$('title-motion-load').disabled=$('title-motion-delete').disabled=index==='';
    }
    async function write(change){
      try{
        if(!navigator.locks)throw new Error('locks');
        return await navigator.locks.request(KEY,()=>{
          const current=read(), changed=change(current);
          if(!changed)return false;
          localStorage.setItem(KEY,JSON.stringify(changed));
          library=changed;
          return true;
        });
      }catch{error('템플릿을 브라우저에 저장할 수 없어요.','Could not save templates in this browser.');return false;}
    }
    function importState(){
      importButton.disabled=!rows.some(r=>r.selected&&!r.issue);
    }
    function renderRows(){
      const issues={
        size:msg('파일 크기 제한 (16 KiB)','File size limit (16 KiB)'),
        count:msg('한 번에 최대 10개를 선택하세요.','Choose at most 10 files at once.'),
        read:msg('유효한 UTF-8 JSON 파일이 아니에요.','Not a valid UTF-8 JSON file.'),
        format:msg('지원하지 않는 형식 또는 형식 버전','Unsupported format or schema version'),
        invalid:msg('지원하지 않는 템플릿 데이터','Invalid template data'),
        font:msg('없는 글꼴','Missing installed font'),
        duplicate:msg('같은 이름·개정 번호가 이미 있어요.','That name and revision already exist.'),
        full:msg('라이브러리 한도 (20개)','Library limit (20 templates)'),
        installed:msg('저장됨','Saved')
      };
      results.replaceChildren(...rows.map(r=>{
        const li=document.createElement('li'), label=document.createElement('label');
        if(!r.issue){
          const select=document.createElement('input');
          select.type='checkbox';select.checked=r.selected;
          select.addEventListener('change',()=>{r.selected=select.checked;importState();});label.append(select);
        }
        const desc=[r.file,r.template&&r.template.name,r.template&&`r${r.template.revision}`,r.template&&msg('형식 v','Format v')+r.template.version,
          r.issue&&issues[r.issue],r.issue==='font'&&r.template.settings.font].filter(Boolean).join(' · ');
        label.append(document.createTextNode(desc));li.append(label);return li;
      }));
      importState();
    }
    files.addEventListener('change',async()=>{
      const token=++generation, chosen=Array.from(files.files);files.value='';rows=[];renderRows();
      if(chosen.length>FILE_LIMIT){rows=[{issue:'count'}];renderRows();return;}
      const installed=fonts(), entries=[];
      for(const file of chosen){
        const row={file:safeName(file.name,180)?file.name:msg('이름 없는 파일','Unnamed file')};
        entries.push(row);
        if(file.size>BYTE_LIMIT||!safeName(file.name,180)){row.issue=file.size>BYTE_LIMIT?'size':'invalid';continue;}
        let value;
        try{value=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()));}
        catch{row.issue='read';continue;}
        try{row.template={...portable(value),file:row.file};}
        catch(e){row.issue=e.message;continue;}
        if(!installed.includes(row.template.settings.font))row.issue='font';
        else if(library.some(t=>identity(t)===identity(row.template)))row.issue='duplicate';
        else row.selected=true;
      }
      if(token===generation){rows=entries;renderRows();}
    });
    importButton.addEventListener('click',async()=>{
      const selection=rows.filter(r=>r.selected&&!r.issue);
      if(!selection.length||!window.confirm(msg('선택한 템플릿을 이 브라우저에 저장할까요?','Save the selected templates in this browser?')))return;
      const outcomes=new Map(), ok=await write(current=>{
        const next=[...current], installed=fonts(), known=new Set(next.map(identity));
        for(const r of selection){
          const id=identity(r.template);
          if(!installed.includes(r.template.settings.font))outcomes.set(r,'font');
          else if(known.has(id))outcomes.set(r,'duplicate');
          else if(next.length>=LIMIT)outcomes.set(r,'full');
          else{next.push(r.template);known.add(id);outcomes.set(r,'installed');}
        }
        return next;
      });
      if(ok){
        for(const [r,outcome] of outcomes)r.issue=outcome;
        refreshLibrary();renderRows();
      }
    });
    $('title-motion-download').addEventListener('click',()=>{
      const name=$('title-motion-name').value.trim(), settings=capture(), revision=$('title-motion-revision').valueAsNumber;
      if(!safeName(name,40)||!settings||!fonts().includes(settings.font)||!isRevision(revision)){
        error('이름·템플릿 설정·개정 번호 (1~9999)를 확인하세요.','Check name, template settings, and revision (1–9999).');return;
      }
      const blob=new Blob([JSON.stringify({schema:SCHEMA,version:FORMAT,revision,name,settings},null,2)+'\n'],{type:'application/json'});
      const url=URL.createObjectURL(blob), link=document.createElement('a');
      link.href=url;link.download=`cut-studio-title-r${revision}.json`;link.click();
      setTimeout(()=>URL.revokeObjectURL(url),1000);
    });
    $('title-motion-open').addEventListener('click',()=>{
      if(dialog.open)return;stop();
      const installed=fonts();
      $('title-motion-font').replaceChildren(...installed.map(v=>option(v,v)));
      $('title-motion-recipe').replaceChildren(...Object.entries(label).map(([v,l])=>option(v,msg(...l))));
      status.textContent='';$('title-motion-name').value='';
      assign({recipe:'title',text:msg('새 제목','New title'),font:installed[0],color:'#ffffff',duration:2.4});
      try{library=read();}catch{}
      rows=[];renderRows();++generation;$('title-motion-revision').value='1';
      refreshLibrary();dialog.showModal();
    });
    $('title-motion-close').addEventListener('click',()=>dialog.close());
    list.addEventListener('change',()=>{$('title-motion-load').disabled=$('title-motion-delete').disabled=list.value==='';});
    $('title-motion-store').addEventListener('click',async()=>{
      const settings=capture(),name=$('title-motion-name').value.trim();
      if(!settings||!safeName(name,40)){
        error('템플릿 이름과 문구·글꼴·길이를 확인하세요.','Check the template name, wording, font, and duration.');return;
      }
      if(await write(current=>{
        if(current.some(s=>identity(s)===identity({name}))||current.length>=LIMIT){
          error('이름이 이미 있거나 저장 한도(20개)에 도달했어요.','The name already exists or the 20-template limit is reached.');return null;
        }
        return [...current,{name,settings}];
      })){refreshLibrary(String(library.length-1));error('템플릿을 저장했어요.','Saved the template.');}
    });
    $('title-motion-load').addEventListener('click',()=>{
      const template=list.value===''?null:library[Number(list.value)];if(!template)return;
      status.textContent='';assign(template.settings);$('title-motion-name').value=template.name;$('title-motion-revision').value=String(template.revision??1);
    });
    $('title-motion-delete').addEventListener('click',async()=>{
      if(list.value==='')return;
      const id=identity(library[Number(list.value)]);
      if(await write(current=>current.filter(x=>identity(x)!==id))){refreshLibrary();error('저장된 템플릿을 지웠어요.','Deleted the saved template.');}
    });
    function localize(){
      for(const [id,ko,english] of [
        ['title-motion-portable-label','컷 스튜디오 제목 템플릿 파일','Cut Studio title template files'],
        ['title-motion-revision-label','내보낼 개정 번호','Export revision'],
        ['title-motion-download','현재 설정을 JSON으로 저장','Download current settings as JSON'],
        ['title-motion-inspect-label','파일 검사 (최대 10개)','Inspect files (up to 10)'],
        ['title-motion-import','선택 항목을 라이브러리에 저장','Save selected items to library']
      ])$(id).textContent=msg(ko,english);
    }
    localize();
    window.addEventListener('cutstudio:language',()=>{
      localize();
      if(!dialog.open)return;
      const recipe=$('title-motion-recipe'),chosen=recipe.value,index=list.value;
      recipe.replaceChildren(...Object.entries(label).map(([v,l])=>option(v,msg(...l))));recipe.value=chosen;
      refreshLibrary(index);renderRows();
    });
    form.addEventListener('submit',e=>{
      e.preventDefault();
      const cfg=capture();if(!cfg||!fonts().includes(cfg.font)){error('문구·글꼴·길이를 확인하세요.','Check the title, font and duration.');return;}
      if(add({...recipes[cfg.recipe](),text:cfg.text,fontFamily:cfg.font,color:cfg.color,duration:cfg.duration}))dialog.close();
      else error('편집 가능한 영상 트랙과 재생 위치를 확인하세요.','Check the editable video track and playhead position.');
    });
  }
  window.CutStudioTitleMotion={mount};
})();
