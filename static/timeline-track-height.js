/* View-only track height. In-memory session preferences, never project data. */
(() => {
  'use strict';
  const choices=Object.freeze(['compact','normal','expanded']);
  const CAP_PROJECTS=8,CAP_TRACKS=16;
  const id=v=>typeof v==='string'&&v.length>0&&v.length<=128&&!/[\u0000-\u001f\u007f]/.test(v);
  function create(){
    const projects=new Map();let current=null;
    function bind(projectId,trackIds){
      current=null;
      if(!id(projectId)||!Array.isArray(trackIds)||trackIds.length>CAP_TRACKS||
         !trackIds.every(id)||new Set(trackIds).size!==trackIds.length)return null;
      const valid=new Set(trackIds),rows=projects.get(projectId)||new Map();
      for(const key of rows.keys())if(!valid.has(key))rows.delete(key);
      projects.delete(projectId);projects.set(projectId,rows);
      while(projects.size>CAP_PROJECTS)projects.delete(projects.keys().next().value);
      const token={};current=token;
      return Object.freeze({
        get:key=>current===token&&valid.has(key)?rows.get(key)||'normal':'normal',
        set(key,value){
          if(current!==token||!valid.has(key)||!choices.includes(value))return false;
          if(value==='normal')rows.delete(key);else rows.set(key,value);
          return true;
        }
      });
    }
    return Object.freeze({bind});
  }
  const words={
    ko:{title:'트랙 높이',labels:['좁게','기본','넓게'],short:['좁게','기본','넓게'],hint:'현재 편집 세션에만 적용'},
    en:{title:'Track height',labels:['Small','Normal','Large'],short:['S','M','L'],hint:'S = Small, M = Normal, L = Large; current editing session only'}
  };
  function mount(head,row,binding,trackId,name,language,canChange){
    if(!binding)return null;
    const w=language==='en'?words.en:words.ko,select=head.ownerDocument.createElement('select');
    select.className='tl-track-height';
    select.setAttribute('aria-label',name+' · '+w.title);
    select.title=w.title+' ('+w.hint+')';
    for(let i=0;i<choices.length;i++){
      const option=head.ownerDocument.createElement('option');
      option.value=choices[i];option.textContent=w.short[i];option.setAttribute('aria-label',w.labels[i]);option.title=w.labels[i];select.append(option);
    }
    function sync(){
      const value=binding.get(trackId);
      row.dataset.trackHeight=value;
      select.value=value;
    }
    // Leave native select activation/navigation intact. Do not forward a key
    // or pointer event to timeline operations. A stale/disconnected control
    // cannot change even view preferences.
    for(const type of ['pointerdown','click','keydown'])select.addEventListener(type,e=>e.stopPropagation());
    select.addEventListener('change',()=>{
      if(row.isConnected&&canChange())binding.set(trackId,select.value);
      sync();
    });
    sync();head.append(select);
    return select;
  }
  const api=Object.freeze({create,mount,choices,CAP_PROJECTS,CAP_TRACKS});
  if(typeof module==='object'&&module.exports)module.exports=api;
  else window.CutStudioTimelineTrackHeight=api;
})();
