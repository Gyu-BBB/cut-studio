// Saving: the version history of a project (compare, restore as a copy, delete), the autosave policy,
// a visible saved/unsaved/saving/failed state, and the offer to recover work after a crash.
(() => {
  'use strict';
  const DEFAULTS=Object.freeze({on:true,seconds:1.8});
  const INTERVALS=[[1.8,'약 2초','About 2 seconds'],[10,'10초','10 seconds'],[30,'30초','30 seconds'],[60,'1분','1 minute'],[300,'5분','5 minutes']];
  const PERIODS=[[0,'직접 지울 때까지 (최대 100개)','Until I delete them (100 at most)'],[90,'90일','90 days'],[30,'30일','30 days'],[7,'7일','7 days']];
  function readPolicy(raw){
    try{
      const value=JSON.parse(raw);
      if(typeof value?.on==='boolean'&&INTERVALS.some(([s])=>s===value.seconds))return {on:value.on,seconds:value.seconds};
    }catch{}
    return {...DEFAULTS};
  }
  const signed=n=>(n>0?'+':'−')+Math.abs(n);
  function clock(frames,fps){
    const f=Math.abs(Math.round(frames)),s=Math.floor(f/fps);
    return [Math.floor(s/60),s%60,f%fps].map(v=>String(v).padStart(2,'0')).join(':');
  }
  const size=(n,en)=>n<1024**2?Math.max(1,Math.round(n/1024))+' KB':(n/1024**2).toFixed(1)+' MB';
  // One line for what changed since the save before: clips, tracks, length, effects and settings.
  function changeText(change,fps,en){
    if(!change)return en?'First kept version':'보관된 첫 버전';
    const parts=[],add=(n,ko,eng)=>{if(n)parts.push((en?eng:ko)+' '+signed(n));};
    add(change.added,'클립','Clips');add(-change.removed,change.added?'지운 클립':'클립',change.added?'Removed clips':'Clips');
    if(change.changed)parts.push(en?'Changed clips '+change.changed:'바뀐 클립 '+change.changed+'개');
    add(change.tracks,'트랙','Tracks');
    if(change.frames)parts.push((en?'Length ':'길이 ')+(change.frames>0?'+':'−')+clock(change.frames,fps));
    add(change.effects,'효과','Effects');add(change.markers,'마커','Markers');
    if(change.settings?.includes('name'))parts.push(en?'New title':'제목 변경');
    if(change.settings?.some(k=>k!=='name'))parts.push(en?'Settings changed':'설정 변경');
    return parts.join(' · ')||(change.total?(en?'Other details changed':'그 밖의 내용 변경'):(en?'No difference':'차이 없음'));
  }
  // "<title> (버전 12-31 18.05)", never longer than a project name may be. A name cannot hold ":".
  function copyName(name,at,en){
    const d=new Date(at),two=v=>String(v).padStart(2,'0');
    const tail=` (${en?'version':'버전'} ${two(d.getMonth()+1)}-${two(d.getDate())} ${two(d.getHours())}.${two(d.getMinutes())})`;
    return Array.from(String(name)).slice(0,80-tail.length).join('').trim()+tail;
  }
  // The one state shown next to the project name. `mark` keeps it readable without colour.
  function stateOf({saving,dirty,official,draft,policy}){
    if(saving)return {kind:'saving',mark:'…',ko:'저장 중',en:'Saving'};
    if(official.failed)return {kind:'failed',mark:'!',ko:'저장 실패',en:'Save failed',reason:official.failed};
    if(!dirty)return official.at?{kind:'saved',mark:'✓',ko:'저장됨',en:'Saved',at:official.at}:{kind:'new',mark:'○',ko:'아직 저장 안 함',en:'Not saved yet'};
    const base={kind:'unsaved',mark:'●',ko:'저장 안 됨',en:'Unsaved'};
    if(!policy.on)return {...base,ko:'저장 안 됨 · 자동 저장 꺼짐',en:'Unsaved · autosave off'};
    if(draft.state==='failed')return {kind:'failed',mark:'!',ko:'저장 안 됨 · 복구 사본 실패',en:'Unsaved · recovery copy failed',reason:draft.message};
    if(draft.state==='saving')return {...base,ko:'저장 안 됨 · 복구 사본 저장 중',en:'Unsaved · writing recovery copy'};
    if(draft.at)return {...base,ko:'저장 안 됨 · 복구 사본',en:'Unsaved · recovery copy',at:draft.at};
    return base;
  }
  // The newest recovery copy that holds edits the saved project does not have.
  const leftover=(drafts,seen)=>drafts.find(d=>(d.saved===null||d.updated>d.saved+1)&&d.id+':'+d.updated!==seen)??null;
  const api=Object.freeze({DEFAULTS,INTERVALS,PERIODS,readPolicy,changeText,copyName,stateOf,leftover,clock,size});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  const F=window.CutStudioFeatures;
  F.register('project-versions',host=>{
    const {node,button,field,input,select,actions,style,dialog,onLanguage}=F.ui,text=host.text,en=()=>host.locale()==='en-US';
    const POLICY_KEY='cutStudioAutosave',SEEN_KEY='cutStudioRecoverySeen',RETRY=15000;
    const read=key=>{try{return localStorage.getItem(key);}catch{return null;}};
    const store=(key,value)=>{try{localStorage.setItem(key,value);return true;}catch{return false;}};
    const when=ms=>new Date(ms).toLocaleString(host.locale(),{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit'});
    const short=ms=>new Date(ms).toLocaleTimeString(host.locale(),{hour:'2-digit',minute:'2-digit',hour12:false});
    const reason=message=>/^(Failed to fetch|Load failed|NetworkError)/.test(message||'')?text('편집 서버에 연결하지 못했어요. 앱이 실행 중인지 확인하세요.','Could not reach the editing server. Check that the app is running.'):window.CutStudioLocale.error(message||'');
    style('project-versions',`
#save-state{border:1px solid transparent;border-radius:5px;background:transparent;color:var(--muted);font-size:10px;padding:1px 6px;white-space:nowrap;flex:0 0 auto}
#save-state:hover{background:#232631;border-color:#454957}
#save-state[data-kind=failed]{color:#ffbcae;border-color:#a85a55;font-weight:650}
#save-state[data-kind=unsaved]{color:#ffd9a0}
#save-state:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
#recovery-banner{position:fixed;top:64px;left:50%;transform:translateX(-50%);z-index:70;width:min(560px,calc(100vw - 24px));display:grid;gap:9px;padding:12px 15px;background:#2b2540;color:var(--text);border:1px solid #a48bf0;border-radius:11px;box-shadow:0 18px 55px #000a;font-size:12px}
#recovery-banner[hidden]{display:none}
#recovery-banner p{margin:0;line-height:1.5}
#recovery-banner button{border:1px solid #64578f;border-radius:7px;background:#2a2c36;color:var(--text);padding:6px 11px;font-size:12px}
#recovery-banner button.primary{background:var(--accent-strong);color:#fff}
#recovery-banner button:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.version-row .grow>span{display:block}
.version-row .version-meta{color:var(--muted);font-size:11px}
.version-row time{font:11px var(--mono)}
#versions-dialog .version-diff{max-height:30vh}`);

    // -- Autosave policy and state -----------------------------------------
    let policy=readPolicy(read(POLICY_KEY)),official={at:null,failed:null},draft={state:'idle',at:null,message:null},retry=0;
    const history=[];
    const log=(ko,eng,error=false)=>{history.unshift({at:Date.now(),ko,en:eng,error});history.length=Math.min(history.length,20);if(status.isOpen)redraw(status);};
    // Redraws an open dialog without dropping the keyboard focus out of it.
    function redraw(d){
      const controls=()=>[...d.body.querySelectorAll('button,input,select')],at=controls().indexOf(document.activeElement);
      d.refresh();
      if(at>=0)(controls()[at]??d.root.querySelector('header button')).focus();
    }
    F.addFilter('draftDelay',()=>policy.on?policy.seconds*1000:null);
    const badge=button('',()=>status.open());badge.id='save-state';badge.setAttribute('aria-haspopup','dialog');
    document.querySelector('.document-sub')?.append(badge);
    const now=()=>stateOf({saving:host.saving,dirty:host.dirty,official,draft,policy});
    const describe=s=>text(s.ko,s.en)+(s.at?' '+short(s.at):'');
    let shown='';
    function refresh(){
      const s=now(),label=s.mark+' '+describe(s),title=(s.reason?reason(s.reason)+' — ':'')+text('저장·복구 상태 열기','Open saving and recovery');
      if(shown===label+title)return;
      shown=label+title;badge.textContent=label;badge.dataset.kind=s.kind;badge.title=title;badge.setAttribute('aria-label',label+'. '+title);
    }
    // The editor finishes its own step first, so the state is read right after the event.
    const later=()=>queueMicrotask(refresh);
    F.on('render',refresh);F.on('history',later);
    F.on('saveState',({state,message})=>{
      if(state==='failed'){official={...official,failed:message};log('정식 저장 실패: '+reason(message),'Save failed: '+reason(message),true);}
      else if(state==='stale'){official={at:Date.now(),failed:null};log('정식 저장 완료. 저장 중에 한 편집은 아직 저장되지 않았어요.','Saved. Edits made while saving are not saved yet.');}
      else if(state==='unversioned'){log(message,message,true);queueMicrotask(()=>host.notify(message,true));}
      later();
    });
    F.on('saved',()=>{official={at:Date.now(),failed:null};draft={state:'idle',at:null,message:null};log('정식 저장 완료','Saved');later();if(versions.isOpen)void load();});
    F.on('draft',({state,id,message})=>{
      if(id!==host.project.id)return;
      // A copy that ends after an ordinary save is thrown away by the editor.
      if(state==='saved'&&!host.dirty)draft={state:'idle',at:null,message:null};
      else if(state==='saved'){draft={state,at:Date.now(),message:null};log('복구 사본 저장','Recovery copy written');}
      else if(state==='failed'){
        draft={...draft,state,message};log('복구 사본 실패: '+reason(message),'Recovery copy failed: '+reason(message),true);
        // Without this, a copy that failed once would wait for the next edit.
        clearTimeout(retry);retry=setTimeout(()=>host.flushDraft(),RETRY);
      }else draft={...draft,state};
      later();
    });
    F.on('loaded',({project})=>{
      official={at:null,failed:null};draft={state:'idle',at:null,message:null};refresh();
      const generation=host.generation;
      // Keeps the file of a project saved before it had a history, and tells when it was last saved.
      host.json('/api/x/versions/adopt',{project:project.id}).then(({saved})=>{
        if(host.generation===generation&&saved&&!official.at){official={...official,at:saved*1000};refresh();}
      }).catch(()=>{});
    });
    function setPolicy(patch){
      policy={...policy,...patch};
      if(!store(POLICY_KEY,JSON.stringify(policy)))status.say(text('이 브라우저가 설정을 기억하지 못해요. 이번 실행에만 적용돼요.','This browser cannot remember the setting. It applies until you close the app.'),true);
      host.flushDraft();refresh();
    }
    const status=dialog({id:'autosave-dialog',ko:'저장·복구',en:'Saving and recovery',build(body){
      const s=now(),state=node('p',null,s.mark+' '+describe(s));state.style.color=s.kind==='failed'?'#ffbcae':'var(--text)';state.style.fontWeight='650';
      body.append(state);
      if(s.reason)body.append(node('p',null,text('이유: ','Reason: ')+reason(s.reason)));
      body.append(node('p',null,text('마지막 정식 저장: ','Last save: ')+(official.at?when(official.at):text('없음','none'))+' · '+text('마지막 복구 사본: ','Last recovery copy: ')+(draft.at?when(draft.at):text('없음','none'))),
        node('p',null,text('정식 저장은 프로젝트 파일을 바꾸고 버전을 남겨요. 자동 저장은 따로 두는 복구 사본만 만들어요. 정식 파일은 건드리지 않고, 정식 저장을 마치면 이번 편집의 복구 사본은 정리돼요.',
          'Save writes the project file and keeps a version. Autosave only writes a separate recovery copy; it never touches the project file, and the copy of this session is cleared after a save.')));
      const set=node('fieldset');set.append(node('legend',null,text('자동 저장','Autosave')));
      const on=input('checkbox',policy.on),every=select(INTERVALS.map(([v,ko,eng])=>[v,text(ko,eng)]),String(policy.seconds)),keep=select(PERIODS.map(([v,ko,eng])=>[v,text(ko,eng)]),'0');
      every.disabled=!policy.on;keep.disabled=true;
      on.addEventListener('change',()=>{setPolicy({on:on.checked});redraw(status);});
      every.addEventListener('change',()=>setPolicy({seconds:Number(every.value)}));
      set.append(field(text('편집하는 동안 복구 사본 남기기','Keep a recovery copy while editing'),on,{inline:true}),
        field(text('편집 후 사본을 남길 때까지','Delay after an edit'),every),field(text('복구 사본 보존 기간','Keep recovery copies'),keep));
      if(!policy.on)set.append(node('p',null,text('꺼져 있으면 앱이 갑자기 종료됐을 때 저장하지 않은 편집을 되살릴 수 없어요.','While this is off, unsaved edits cannot be brought back after a crash.')));
      body.append(set);
      const copies=node('ul'),title=node('h3',null,text('복구 사본','Recovery copies'));
      body.append(title,copies);
      const show=({keepDays,drafts})=>{
        keep.value=String(keepDays);keep.disabled=false;copies.replaceChildren();
        if(!drafts.length)copies.append(node('li',null,text('복구 사본이 없어요.','There are no recovery copies.')));
        for(const d of drafts){
          const row=node('li'),info=node('div','grow'),newer=d.saved===null||d.updated>d.saved+1;
          info.append(node('strong',null,d.name),node('div',null,when(d.updated*1000)+' · '+(d.saved===null?text('정식 저장본 없음','never saved'):newer?text('정식 저장본보다 최신','newer than the saved project'):text('정식 저장본보다 이전','older than the saved project'))));
          row.append(info,button(text('새 프로젝트로 복구','Recover as new project'),()=>void recover(d)),button(text('삭제','Delete'),()=>void discard(d),{danger:true}));
          copies.append(row);
        }
      };
      const fail=e=>status.say(reason(e.message),true);
      const load=()=>host.api('/api/x/autosave/state').then(v=>{if(copies.isConnected)show(v);}).catch(fail);
      keep.addEventListener('change',()=>{
        const days=Number(keep.value);
        if(days&&!window.confirm(text(`${days}일이 지난 복구 사본을 지금부터 자동으로 지울까요? 정식 저장본과 버전 기록은 그대로예요.`,`Delete recovery copies older than ${days} days from now on? Saved projects and versions stay.`))){void load();return;}
        host.json('/api/x/autosave/policy',{keepDays:days}).then(show).catch(e=>{fail(e);void load();});
      });
      async function discard(d){
        if(!window.confirm(text('자동 저장 사본만 삭제할까요? 정식 저장본은 그대로예요.','Delete only this recovery copy? The saved project stays as it is.')))return;
        try{await host.json('/api/recovery/discard',{id:d.id});}catch(e){fail(e);}
        await load();
      }
      void load();
      body.append(node('h3',null,text('최근 기록','Recent activity')));
      const list=node('ul');
      if(!history.length)list.append(node('li',null,text('이번 실행에서 저장한 기록이 없어요.','Nothing has been saved in this session.')));
      for(const h of history)list.append(node('li',null,(h.error?'! ':'✓ ')+when(h.at)+' · '+text(h.ko,h.en)));
      body.append(list,actions(button(text('버전 기록 보기','Show versions'),()=>{status.close();openVersions();}),
        button(text('지금 복구 사본 남기기','Write a recovery copy now'),()=>host.flushDraft(),{disabled:!policy.on||!host.dirty}),
        button(text('정식 저장','Save project'),()=>void host.save(),{primary:true})));
    }});

    // -- After a crash ------------------------------------------------------
    const banner=node('section');banner.id='recovery-banner';banner.hidden=true;banner.setAttribute('role','alert');document.body.append(banner);
    const seen=d=>store(SEEN_KEY,d.id+':'+d.updated);
    let offered=null;
    async function recover(d){
      status.close();
      if(await host.recoverDraft(d.id)){seen(d);offered=null;drawBanner();}
    }
    function drawBanner(){
      banner.hidden=!offered;banner.replaceChildren();if(!offered)return;
      const d=offered;
      banner.append(node('strong',null,text('저장하지 않은 편집을 복구할 수 있어요','Unsaved work can be recovered')),
        node('p',null,text(`"${d.name}"의 복구 사본: ${when(d.updated*1000)}`,`Recovery copy of "${d.name}": ${when(d.updated*1000)}`)+' · '+
          (d.saved===null?text('정식 저장본 없음','never saved'):text('정식 저장 ','saved ')+when(d.saved*1000))+'. '+
          text('새 프로젝트로 열리고, 저장해 둔 원본은 바뀌지 않아요.','It opens as a new project; the saved original is not changed.')),
        actions(button(text('새 프로젝트로 복구','Recover as new project'),()=>void recover(d),{primary:true}),
          button(text('복구 사본 모두 보기','Show all copies'),()=>{seen(d);offered=null;drawBanner();status.open();}),
          button(text('닫기','Close'),()=>{seen(d);offered=null;drawBanner();})));
    }
    host.api('/api/x/autosave/state').then(({drafts})=>{offered=leftover(drafts,read(SEEN_KEY));drawBanner();}).catch(()=>{});

    // -- Version history ----------------------------------------------------
    const KINDS={track:['트랙','Track'],clip:['클립','Clip'],marker:['마커','Marker'],note:['노트','Note'],asset:['미디어','Media'],project:['프로젝트','Project']};
    const ACTIONS={added:['추가','added'],removed:['삭제','removed'],changed:['변경','changed'],reordered:['순서 변경','reordered']};
    const TIMES={start:['시작 위치','Start'],duration:['길이','Length'],sourceIn:['원본 시작점','Source in'],trackId:['트랙','Track'],locked:['잠금','Lock'],muted:['켜기·끄기','On or off'],name:['이름','Name'],time:['시간','Time']};
    const word=key=>{const pair=TIMES[key]??window.CutStudioHistory?.FIELDS[key]??window.CutStudioHistory?.ROOTS[key];return pair?text(...pair):key;};
    let chosen=null,rows=[],info=null,comparing=null,request=0;
    const compareText=item=>text(...KINDS[item.kind])+' '+text(...ACTIONS[item.action])+(item.kind==='project'?': '+word(item.name):item.name?': '+item.name:'')+
      (Number.isFinite(item.at)?' @ '+host.timecode(item.at):'')+(item.track?' · '+item.track:'')+(item.fields?.length?' — '+[...new Set(item.fields.map(word))].join(', '):'');
    async function load(){
      const ticket=++request;
      try{
        const [list,known]=await Promise.all([host.api('/api/x/versions/list?project='+encodeURIComponent(chosen)),host.api('/api/x/versions/projects')]);
        if(ticket!==request||!versions.isOpen)return;
        info={...list,known:known.projects};rows=list.versions;
        if(comparing&&!rows.some(r=>r.id===comparing.id))comparing=null;
        redraw(versions);
      }catch(e){if(ticket===request)versions.say(reason(e.message),true);}
    }
    async function compare(row,other){
      const ticket=++request;
      try{
        const body={project:chosen,version:row.id,...(other?{other}:{current:host.project})};
        const result=await host.json('/api/x/versions/compare',body);
        if(ticket!==request||!versions.isOpen)return;
        comparing={id:row.id,other,result};versions.refresh();document.getElementById('version-compare')?.focus();
      }catch(e){if(ticket===request)versions.say(reason(e.message),true);}
    }
    let restoring=false;
    async function restore(row){
      const name=copyName(row.name,row.saved*1000,en());
      if(restoring||!window.confirm(text(`이 버전을 새 프로젝트 "${name}"(으)로 복구할까요? 지금 프로젝트와 버전 기록은 바뀌지 않아요.`,`Restore this version as the new project "${name}"? The current project and the history are not changed.`)))return;
      if(!host.safeToChange())return;
      restoring=true;
      try{
        const made=await host.json('/api/x/versions/restore',{project:chosen,version:row.id,name});
        versions.close();
        if(await host.openSaved(made.id))host.notify(text('버전을 새 프로젝트로 열었어요. 원본과 버전 기록은 그대로예요.','Opened the version as a new project. The original and the history are unchanged.'));
      }catch(e){if(versions.isOpen)versions.say(reason(e.message),true);else host.alertError(e);}
      finally{restoring=false;}
    }
    async function erase(row){
      if(!window.confirm(text(`${when(row.saved*1000)} 버전을 삭제할까요? 되돌릴 수 없어요. 프로젝트 파일은 그대로예요.`,`Delete the version of ${when(row.saved*1000)}? This cannot be undone. The project file stays as it is.`)))return;
      try{await host.json('/api/x/versions/delete',{project:chosen,version:row.id});await load();versions.say(text('버전을 삭제했어요.','Version deleted.'));}
      catch(e){versions.say(reason(e.message),true);}
    }
    const versions=dialog({id:'versions-dialog',ko:'버전 기록',en:'Version history',wide:true,onClose(){if(versions.isOpen)return;request++;chosen=null;info=null;comparing=null;},build(body){
      if(!info){body.append(node('p',null,text('버전 기록을 읽는 중이에요…','Reading the history…')));return;}
      const current=host.project.id,names=new Map(info.known.map(p=>[p.project,p]));
      const options=[[current,text('지금 프로젝트: ','This project: ')+host.project.name],...info.known.filter(p=>p.project!==current)
        .map(p=>[p.project,p.name+(p.exists?'':text(' (프로젝트 파일 없음)',' (project file missing)'))])];
      if(chosen!==current&&!names.has(chosen))options.push([chosen,chosen]);
      const pick=select(options,chosen);pick.addEventListener('change',()=>{chosen=pick.value;comparing=null;void load();});
      body.append(field(text('프로젝트','Project'),pick),
        node('p',null,text(`저장할 때마다 버전을 남겨요. 프로젝트마다 최근 ${info.policy.keep}개, 합계 ${size(info.policy.maxBytes)}까지 보관하고 최근 ${info.policy.minimum}개는 용량과 관계없이 남겨요.`,
          `Every save keeps a version: the latest ${info.policy.keep} per project up to ${size(info.policy.maxBytes)} in total. The latest ${info.policy.minimum} always stay.`)+' '+
          text(`지금 ${rows.length}개, ${size(info.bytes)}.`,`Now ${rows.length}, ${size(info.bytes)}.`)));
      if(!rows.length){body.append(node('p',null,text('아직 버전이 없어요. 프로젝트를 저장하면 첫 버전이 생겨요.','There are no versions yet. Save the project to create the first one.')));return;}
      const list=node('ul');
      for(const row of rows){
        const item=node('li','version-row'),grow=node('div','grow'),s=row.summary;
        grow.append(node('time',null,when(row.saved*1000)),node('strong',null,' '+row.name),
          node('span',null,changeText(row.change,s.fps,en())),
          node('span','version-meta',text(`클립 ${s.clips} · 트랙 ${s.tracks} · 길이 ${clock(s.frames,s.fps)} · 효과 ${s.effects} · 내용 ${row.hash.slice(0,12)}`,`${s.clips} clips · ${s.tracks} tracks · length ${clock(s.frames,s.fps)} · ${s.effects} effects · content ${row.hash.slice(0,12)}`)+
            (row.last>row.saved+1?text(' · 같은 내용으로 다시 저장 ',' · saved again unchanged ')+when(row.last*1000):'')));
        const label=(ko,eng)=>text(ko,eng)+' '+when(row.saved*1000);
        const look=button(text('비교','Compare'),()=>void compare(row,chosen===current?null:rows[0].id)),back=button(text('사본으로 복구','Restore as copy'),()=>void restore(row)),gone=button(text('삭제','Delete'),()=>void erase(row),{danger:true});
        look.setAttribute('aria-label',label('비교','Compare'));back.setAttribute('aria-label',label('사본으로 복구','Restore as copy'));gone.setAttribute('aria-label',label('삭제','Delete'));
        look.setAttribute('aria-expanded',String(comparing?.id===row.id));
        item.append(grow,look,back,gone);list.append(item);
      }
      body.append(list);
      if(!comparing)return;
      const from=rows.find(r=>r.id===comparing.id),{result}=comparing,box=node('fieldset');
      const target=select([...(chosen===current?[['',text('지금 편집 중인 상태','What is being edited now')]]:[]),...rows.filter(r=>r.id!==from.id).map(r=>[r.id,when(r.saved*1000)+' '+r.name])],comparing.other??'');
      target.id='version-compare';target.addEventListener('change',()=>void compare(from,target.value||null));
      const diff=node('ul','version-diff');
      for(const item of result.items)diff.append(node('li',null,compareText(item)));
      if(!result.total)diff.append(node('li',null,text('두 내용이 같아요.','Both are identical.')));
      if(result.total>result.items.length)diff.append(node('li',null,text(`그 밖에 ${result.total-result.items.length}개`,`${result.total-result.items.length} more`)));
      box.append(node('legend',null,text('비교: ','Compare: ')+when(from.saved*1000)),field(text('비교할 대상','Compare with'),target),
        node('p',null,text('이 버전에서 비교할 대상으로 가면서 바뀐 내용이에요.','What changes from this version to the one compared with.')),diff);
      body.append(box);
    }});
    const openVersions=()=>{chosen=host.project.id;info=null;comparing=null;versions.open();void load();};
    onLanguage(()=>{shown='';refresh();drawBanner();});
    F.command({id:'project.versions',ko:'버전 기록',en:'Version history',group:'project',keywords:'backup restore version 백업 복원 이력',run:openVersions});
    F.command({id:'project.autosave',ko:'저장·복구 상태와 자동 저장 설정',en:'Saving, recovery and autosave settings',group:'project',keywords:'autosave recovery draft 자동 저장 복구 사본',run:()=>status.open()});
    refresh();
  });
})();
