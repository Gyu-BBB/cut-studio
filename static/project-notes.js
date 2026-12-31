(function(root){
  'use strict';
  const FPS=[24,25,30,50,60],MAX_SECONDS=1800;
  const labels={
    ko:{title:'프로젝트 노트',new:'새 노트',close:'닫기',empty:'저장된 노트가 없어요.',body:'노트 내용',hint:'프로젝트에만 저장되는 일반 텍스트예요. 시간 링크로 이동하거나 저장된 문구를 선택해 마커로 추가하세요.',time:'연결 시간',current:'현재 위치 연결',insert:'내용에 현재 시간 넣기',links:'내용 속 시간 링크 (분:초:프레임)',save:'노트 저장',remove:'노트 삭제',marker:'선택 문구를 마커로',seek:'시간 링크 이동',saved:'노트를 저장했어요.',removed:'노트를 삭제했어요.',marked:'마커를 추가했어요.',invalid:'프로젝트 노트 내용 또는 시간 링크가 올바르지 않아요.',limit:'프로젝트 노트는 50개까지 추가할 수 있어요.',markerLimit:'마커는 100개까지 추가할 수 있어요.',labelError:'저장된 노트의 마커 이름으로 쓸 문구를 선택하세요. 한 줄의 80자까지 사용할 수 있어요.',saveFirst:'마커를 만들기 전에 노트를 저장하세요.',unsaved:'저장하지 않은 노트 편집을 버릴까요?',stale:'프로젝트가 변경되어 노트 편집을 적용하지 않았어요.',failure:'노트 편집을 완료하지 못했어요.'},
    en:{title:'Project notes',new:'New note',close:'Close',empty:'There are no saved notes.',body:'Note text',hint:'Plain text saved in this project only. Jump to a time link or select saved wording to create a marker.',time:'Linked time',current:'Link current position',insert:'Insert current time in text',links:'Time links in the text (min:sec:frame)',save:'Save note',remove:'Delete note',marker:'Create marker from selection',seek:'Jump to linked time',saved:'Note saved.',removed:'Note deleted.',marked:'Marker created.',invalid:'Invalid project note or time link.',limit:'You can add up to 50 notes.',markerLimit:'You can add up to 100 markers.',labelError:'Select wording from the saved note for the marker name. Use up to 80 characters on one line.',saveFirst:'Save the note before creating a marker.',unsaved:'Discard unsaved note edits?',stale:'The project changed; the note edit was not applied.',failure:'Could not complete the note edit.'}
  };
  const language=()=>labels[document.documentElement.lang==='en'?'en':'ko'];
  const validFrame=(fps,frame)=>FPS.includes(fps)&&Number.isInteger(frame)&&frame>=0&&frame<=MAX_SECONDS*fps;
  const rows=p=>Array.isArray(p?.projectNotes)?p.projectNotes:[];
  function extent(p){return Math.max(0,...rows(p).filter(n=>validFrame(p.fps,n?.frame)).map(n=>n.frame/p.fps));}
  function timecode(fps,frame){
    if(!validFrame(fps,frame))return '—';
    const s=Math.floor(frame/fps);
    return [Math.floor(s/60),s%60,frame%fps].map(v=>String(v).padStart(2,'0')).join(':');
  }
  function selectedLabel(text,start,end){
    if(typeof text!=='string'||!Number.isInteger(start)||!Number.isInteger(end)||start<0||end<start||end>text.length)return '';
    // Explicit selection never silently becomes a different name.
    if(end>start)return text.slice(start,end).trim();
    const chosen=text.trim().split('\n',1)[0].trim();
    return Array.from(chosen).slice(0,80).join('').trim();
  }
  // Time codes written in a note are links: their exact frame, position and the words that follow.
  function links(text,fps){
    const found=[];
    for(const m of String(text??'').matchAll(/(?<![0-9:])([0-9]{2}):([0-5][0-9]):([0-9]{2})(?![0-9:])/g)){
      const frame=(Number(m[1])*60+Number(m[2]))*fps+Number(m[3]);
      if(Number(m[3])<fps&&validFrame(fps,frame))found.push({text:m[0],index:m.index,frame,words:''});
    }
    for(const [i,l] of found.entries())l.words=words(text.slice(l.index+l.text.length,found[i+1]?.index).split('\n',1)[0]);
    return found;
  }
  const words=s=>s.replace(/^[\s\-–—:·]+|[\s\-–—:·]+$/g,'');
  // The marker for a selection: its words, at the time link in it or on its line, or else at the note's own time.
  function markerFrom(text,start,end,fps,frame){
    const label=selectedLabel(text,start,end),from=end>start?start:text.search(/\S/),all=links(text,fps);
    const line=[text.lastIndexOf('\n',from-1)+1,text.indexOf('\n',from)<0?text.length:text.indexOf('\n',from)];
    const inside=all.filter(l=>l.index>=from&&l.index+l.text.length<=(end>start?end:line[1])),near=all.filter(l=>l.index>=line[0]&&l.index<line[1]);
    const link=inside[0]??near.filter(l=>l.index<from).at(-1)??near[0];
    if(!link)return {label,frame};
    if(!inside.length)return {label:words(label),frame:link.frame};
    const parts=label.split(link.text);
    return {label:words(parts[1].split(inside[1]?.text??'\n',1)[0])||words(parts[0]),frame:link.frame};
  }
  const needsCloseWarning=(open,pending,draft)=>Boolean(open&&(pending||draft));
  // This is a display-only module. The server-side pure planner is authoritative.
  function mount({getProject,getRevision,currentFrame,stop,jump,plan,commit}){
    const open=document.getElementById('project-notes-open');
    if(!open)return;
    const el=(tag,parent,id,text)=>{
      const n=document.createElement(tag);if(id)n.id=id;
      if(text!==undefined)n.textContent=text;
      if(parent)parent.append(n);return n;
    };
    const button=(parent,id)=>{const b=el('button',parent,id);b.type='button';return b;};
    const dialog=el('dialog',document.body,'project-notes-dialog');
    dialog.setAttribute('aria-labelledby','project-notes-heading');
    dialog.setAttribute('aria-describedby','project-notes-hint');
    const head=el('header',dialog);head.className='modal-head';
    const heading=el('h2',head,'project-notes-heading'),close=button(head,'project-notes-close');
    close.textContent='×';
    const main=el('div',dialog);main.className='marks-body';
    const hint=el('p',main,'project-notes-hint');
    const list=el('div',main,'project-notes-list');list.setAttribute('role','list');
    const add=button(main,'project-notes-new');
    const form=el('form',main,'project-notes-form');
    const label=el('label',form,'project-notes-label');label.htmlFor='project-notes-text';
    const text=el('textarea',form,'project-notes-text');text.rows=5;text.maxLength=1000;
    const timeRow=el('div',form);timeRow.className='marks-actions';
    const timeLabel=el('span',timeRow,'project-notes-time-caption'),when=el('output',timeRow,'project-notes-time');
    when.setAttribute('aria-labelledby','project-notes-time-caption');
    const relink=button(timeRow,'project-notes-current'),insert=button(timeRow,'project-notes-insert');
    const linkRow=el('div',form,'project-notes-links');linkRow.className='marks-actions';linkRow.setAttribute('role','group');
    const actions=el('div',form);actions.className='marks-actions';
    const save=button(actions,'project-notes-save');save.type='submit';save.className='primary';
    const remove=button(actions,'project-notes-delete'),mark=button(actions,'project-notes-marker');
    const status=el('p',main,'project-notes-status');status.setAttribute('role','status');
    let owner=null,selected=null,linked=0,pending=false,message='',messageError=false;
    const existing=()=>rows(getProject()).find(n=>n.id===selected);
    const dirty=()=>selected?(!existing()||text.value!==existing().text||linked!==existing().frame):!!text.value;
    const allowDiscard=()=>!dirty()||window.confirm(language().unsaved);
    function report(key,isError=false){
      message=key;messageError=isError;
      status.textContent=language()[key]||'';
      status.classList.toggle('is-error',isError);
    }
    function format(){when.textContent=timecode(getProject().fps,linked);}
    function goto(link){
      const b=el('button');b.type='button';b.className='project-note-jump';b.textContent=link.text;b.title=link.words;b.disabled=pending;
      b.setAttribute('aria-label',language().seek+' '+link.text+(link.words?' '+link.words:''));
      b.addEventListener('click',()=>{if(!pending&&owner===getProject())jump(link.frame);});
      return b;
    }
    function renderLinks(){
      const all=links(text.value,getProject().fps);
      linkRow.hidden=!all.length;linkRow.setAttribute('aria-label',language().links);
      linkRow.replaceChildren(el('span',null,null,language().links),...all.map(goto));
    }
    function controls(){
      const current=!!existing();
      close.disabled=add.disabled=relink.disabled=insert.disabled=save.disabled=text.disabled=pending;
      remove.disabled=mark.disabled=pending||!current;
      for(const b of [...list.querySelectorAll('button'),...linkRow.querySelectorAll('button')])b.disabled=pending;
    }
    function reset(note=null){
      const p=getProject();selected=note?.id??null;
      text.value=note?.text??'';linked=note?.frame??currentFrame();
      if(!validFrame(p.fps,linked))linked=0;
      format();renderList();renderLinks();
    }
    function renderList(){
      list.replaceChildren();const p=getProject(),t=language();
      if(!rows(p).length)el('p',list,null,t.empty);
      for(const note of rows(p)){
        if(!validFrame(p.fps,note.frame))continue;
        const row=el('div',list);row.setAttribute('role','listitem');row.className='project-note-row';
        row.dataset.noteId=note.id;
        const choose=button(row);choose.className='project-note-choose';
        choose.textContent=Array.from(note.text).slice(0,60).join('').replaceAll('\n',' ');
        choose.setAttribute('aria-pressed',String(note.id===selected));
        choose.addEventListener('click',()=>{
          if(pending||selected===note.id||!allowDiscard())return;reset(note);report('');text.focus();
        });
        const go=button(row);go.className='project-note-jump';
        go.textContent=timecode(p.fps,note.frame);go.setAttribute('aria-label',t.seek+' '+go.textContent);
        go.addEventListener('click',()=>{if(!pending&&owner===getProject())jump(note.frame);});
        row.append(...links(note.text,p.fps).map(goto));
      }
      controls();
    }
    function localize(){
      const t=language();
      open.textContent=heading.textContent=t.title;close.setAttribute('aria-label',t.close);close.title=t.close;
      hint.textContent=t.hint;add.textContent=t.new;label.textContent=t.body;timeLabel.textContent=t.time;
      relink.textContent=t.current;insert.textContent=t.insert;save.textContent=t.save;remove.textContent=t.remove;mark.textContent=t.marker;
      if(dialog.open){format();renderList();renderLinks();report(message,messageError);}
    }
    const errors={};
    for(const k of ['invalid','limit','markerLimit','labelError'])errors[labels.ko[k]]=k;
    async function submit(edit,success){
      if(pending||owner!==getProject())return;
      const p=getProject(),rev=getRevision();
      const request={fps:p.fps,notes:rows(p).map(n=>({...n})),markerIds:(p.markers||[]).map(m=>m.id),edit};
      pending=true;controls();
      try{
        const result=await plan(request);
        if(!dialog.open||owner!==p||getProject()!==p||getRevision()!==rev){report('stale',true);return;}
        if(result.changed)commit(result);
        if(edit.action==='remove')reset();
        else if(edit.action==='add'||edit.action==='update')reset(result.notes.find(n=>n.id===edit.note.id));
        else renderList();
        report(success);
      }catch(e){report(errors[e?.message]||'failure',true);}
      finally{pending=false;controls();}
    }
    open.addEventListener('click',()=>{
      if(dialog.open)return;
      owner=getProject();stop();reset();report('');localize();dialog.showModal();text.focus();
    });
    close.addEventListener('click',()=>{if(!pending&&allowDiscard())dialog.close();});
    dialog.addEventListener('cancel',ev=>{if(pending||!allowDiscard())ev.preventDefault();});
    add.addEventListener('click',()=>{if(!pending&&allowDiscard()){reset();report('');text.focus();}});
    relink.addEventListener('click',()=>{const f=currentFrame();if(validFrame(getProject().fps,f)){linked=f;format();}});
    text.addEventListener('input',renderLinks);
    insert.addEventListener('click',()=>{
      const before=text.value.slice(0,text.selectionStart),code=(before&&!/\s$/.test(before)?' ':'')+timecode(getProject().fps,currentFrame())+' ';
      if(pending||text.value.length-(text.selectionEnd-text.selectionStart)+code.length>500)return;
      text.setRangeText(code,text.selectionStart,text.selectionEnd,'end');text.focus();renderLinks();
    });
    form.addEventListener('submit',ev=>{
      ev.preventDefault();
      if(!text.value.trim()||Array.from(text.value).length>500||!validFrame(getProject().fps,linked)){report('invalid',true);return;}
      void submit({action:selected?'update':'add',note:{id:selected||crypto.randomUUID(),frame:linked,text:text.value}},'saved');
    });
    remove.addEventListener('click',()=>{if(selected&&allowDiscard())void submit({action:'remove',noteId:selected},'removed');});
    mark.addEventListener('click',()=>{
      if(dirty()){report('saveFirst',true);return;}
      if(!existing())return;
      const {label,frame}=markerFrom(text.value,text.selectionStart,text.selectionEnd,getProject().fps,linked);
      void submit({action:'marker',noteId:selected,markerId:crypto.randomUUID(),label,...(frame===linked?{}:{frame})},'marked');
    });
    window.addEventListener('cutstudio:language',localize);
    localize();
    return {warningRequired:()=>needsCloseWarning(dialog.open,pending,dialog.open&&dirty())};
  }
  const api={extent,timecode,selectedLabel,links,markerFrom,needsCloseWarning,mount};
  if(typeof module==='object'&&module.exports)module.exports=api;
  if(root)root.CutStudioProjectNotes=api;
})(typeof window==='object'?window:null);
