// Undo history panel: every kept edit with its name and time, a jump to any point in one step,
// and a clear statement of which undone edits the next new edit will discard.
(() => {
  'use strict';
  const LIMIT=60;
  // What a clip field is called when an edit gave no name of its own.
  const FIELDS={
    x:['위치','Position'],y:['위치','Position'],endX:['움직임','Motion'],endY:['움직임','Motion'],motionKeys:['위치 키프레임','Position keyframes'],
    scale:['크기','Scale'],rotation:['회전','Rotation'],opacity:['불투명도','Opacity'],brightness:['밝기','Brightness'],saturation:['채도','Saturation'],
    contrast:['대비','Contrast'],transformKeys:['키프레임','Keyframes'],effects:['효과','Effects'],lutId:['LUT','LUT'],volume:['클립 음량','Clip volume'],
    audioFX:['오디오 효과','Audio effects'],audioFadeIn:['오디오 페이드','Audio fade'],audioFadeOut:['오디오 페이드','Audio fade'],
    audioCrossfade:['오디오 크로스페이드','Audio crossfade'],fadeIn:['페이드','Fade'],fadeOut:['페이드','Fade'],transition:['전환','Transition'],
    text:['제목 문구','Title text'],fontFamily:['글꼴','Font'],fontSize:['글자 크기','Font size'],color:['글자 색','Text color'],
    blendMode:['혼합 모드','Blend mode'],trackMatte:['트랙 매트','Track matte'],stabilization:['흔들림 안정화','Stabilization'],
    ratePercent:['재생 속도','Speed'],freezeAt:['정지 화면','Freeze frame'],reverseVideo:['역재생','Reverse'],speedCurve:['속도 곡선','Speed curve'],
    maskShape:['마스크','Mask'],maskPath:['마스크','Mask'],maskKeys:['마스크 추적','Mask tracking'],assetId:['클립 원본','Clip source'],
    cropLeft:['자르기','Crop'],cropRight:['자르기','Crop'],cropTop:['자르기','Crop'],cropBottom:['자르기','Crop']
  };
  const ROOTS={
    name:['프로젝트 이름','Project name'],exportRange:['내보내기 구간','Export range'],markers:['마커','Markers'],sourceMarkers:['원본 마커','Source markers'],
    markerCategories:['마커 분류','Marker categories'],projectNotes:['프로젝트 노트','Project notes'],mediaBin:['미디어 폴더','Media bins'],
    projectMetadata:['프로젝트 메타데이터','Project metadata'],trackAdjustment:['조정 레이어','Adjustment layer'],
    trackColorAdjustment:['색 조정 레이어','Color adjustment layer'],clipGroups:['클립 그룹','Clip groups'],subclips:['서브클립','Subclips'],
    width:['프로젝트 프로필','Project profile'],height:['프로젝트 프로필','Project profile'],fps:['프로젝트 프로필','Project profile'],profile:['프로젝트 프로필','Project profile']
  };
  const TIMES=['start','duration','sourceIn','trackId'];
  const same=(a,b)=>a===b||JSON.stringify(a)===JSON.stringify(b);
  const changedKeys=(a,b)=>[...new Set([...Object.keys(a),...Object.keys(b)])].filter(k=>!same(a[k],b[k]));
  const rowsOf=(p,key)=>new Map((Array.isArray(p?.[key])?p[key]:[]).map(row=>[row.id,row]));
  function compare(a,b,key){
    const old=rowsOf(a,key),next=rowsOf(b,key);
    return {added:[...next.keys()].filter(id=>!old.has(id)).length,removed:[...old.keys()].filter(id=>!next.has(id)).length,
      changed:[...next].filter(([id,row])=>old.has(id)&&!same(old.get(id),row)).map(([id,row])=>changedKeys(old.get(id),row)),
      moved:[...old.keys()].filter(id=>next.has(id)).join()!==[...next.keys()].filter(id=>old.has(id)).join()};
  }
  const count=(n,ko,en)=>n>1?[ko+' '+n+'개',n+' '+en+'s']:[ko,en];
  const verb=([ko,en],koVerb,enVerb)=>[ko+' '+koVerb,enVerb+' '+en];
  const title=([ko,en])=>[ko,en.charAt(0).toUpperCase()+en.slice(1)];
  function listEdit(diff,ko,en){
    const {added,removed,changed}=diff;
    if(added&&removed)return title(verb([ko,en+'s'],'교체','replace'));
    if(added)return title(verb(count(added,ko,en),'추가','add'));
    if(removed)return title(verb(count(removed,ko,en),'삭제','delete'));
    return changed.length?title(verb(count(changed.length,ko,en),'변경','change')):null;
  }
  // Names an edit from what it changed: [Korean, English], or null when nothing changed.
  function describe(before,after){
    if(!before||!after)return null;
    const clips=compare(before,after,'clips'),tracks=compare(before,after,'tracks');
    if(clips.added||clips.removed)return listEdit(clips,'클립','clip');
    if(clips.changed.length){
      const keys=new Set(clips.changed.flat()),n=clips.changed.length;
      if([...keys].every(k=>TIMES.includes(k)))return title(verb(count(n,'클립','clip'),...(keys.has('duration')||keys.has('sourceIn')?['길이 변경','trim']:['이동','move'])));
      const names=[...new Map([...keys].filter(k=>FIELDS[k]).map(k=>[FIELDS[k][0],FIELDS[k]])).values()];
      if(names.length&&names.length<3)return [names.map(v=>v[0]).join('·')+' 변경'+(n>1?' (클립 '+n+'개)':''),names.map(v=>v[1]).join(', ')+' change'+(n>1?' ('+n+' clips)':'')];
      return title(verb(count(n,'클립','clip'),'속성 변경','change'));
    }
    const other=listEdit(tracks,'트랙','track')??(tracks.moved?['트랙 순서 변경','Reorder tracks']:null)??listEdit(compare(before,after,'assets'),'미디어','media item')
      ??listEdit(compare(before,after,'markers'),'마커','marker');
    if(other)return other;
    if(clips.moved)return ['클립 순서 변경','Reorder clips'];
    const roots=changedKeys(before,after).filter(k=>k!=='id');
    if(!roots.length)return null;
    const [ko,en]=ROOTS[roots.find(k=>ROOTS[k])]??['프로젝트 설정','Project settings'];
    return [ko+' 변경',en+' change'];
  }
  // Every point of the history. `index` is the number of kept edits applied at that point.
  function points(past,future,current){
    const n=past.length,total=n+future.length,list=[];
    const project=k=>k<n?past[k].project:k===n?current:future[total-k].project;
    for(let index=0;index<=total;index++){
      const edit=index===0?null:index<=n?past[index-1]:future[total-index];
      list.push({index,project:project(index),at:edit?.at??null,label:edit?edit.label??null:null,first:index===0,
        state:index===n?'current':index<n?'done':'undone'});
    }
    return {current:n,list,discard:future.length};
  }
  const named=label=>Array.isArray(label)&&label.length===2&&label.every(v=>typeof v==='string'&&v);
  const nameOf=(point,previous)=>named(point.label)?point.label:describe(previous?.project,point.project)??['편집','Edit'];
  // The same content gives the same text whatever the key order; two 32-bit hashes, for comparing states by eye.
  function canonical(value){
    if(Array.isArray(value))return '['+value.map(v=>canonical(v)??'null').join(',')+']';
    if(value&&typeof value==='object')return '{'+Object.keys(value).sort().filter(k=>value[k]!==undefined).map(k=>JSON.stringify(k)+':'+canonical(value[k])).join(',')+'}';
    return JSON.stringify(value);
  }
  function fingerprint(project){
    const text=canonical(project);let a=0xdeadbeef,b=0x41c6ce57;
    for(let i=0;i<text.length;i++){const c=text.charCodeAt(i);a=Math.imul(a^c,2654435761);b=Math.imul(b^c,1597334677);}
    a=Math.imul(a^a>>>16,2246822507)^Math.imul(b^b>>>13,3266489909);b=Math.imul(b^b>>>16,2246822507)^Math.imul(a^a>>>13,3266489909);
    return [b,a].map(v=>(v>>>0).toString(16).padStart(8,'0')).join('');
  }
  // A new edit after a jump empties `future`; redoing the last undone edit empties it too.
  const discarded=(undone,past,future)=>undone.length&&!future.length&&past.length&&!undone.some(e=>e.at===past.at(-1).at)?undone.length:0;
  const api=Object.freeze({LIMIT,FIELDS,ROOTS,describe,points,nameOf,canonical,fingerprint,discarded});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  const F=window.CutStudioFeatures;
  window.CutStudioHistory=api;
  F.register('history-panel',host=>{
    const {node,button,style}=F.ui,text=host.text,pick=pair=>text(...pair);
    style('history-panel',`
#history-panel{position:fixed;right:14px;bottom:14px;z-index:55;display:grid;grid-template-rows:auto auto auto minmax(0,1fr);width:min(370px,calc(100vw - 28px));max-height:min(62dvh,560px);background:#1e1f27;color:var(--text);border:1px solid #4b465b;border-radius:12px;box-shadow:0 18px 55px #000a;font-size:12px}
#history-panel[hidden]{display:none}
#history-panel>header{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:9px 12px;border-bottom:1px solid #3a3d49}
#history-panel h2{margin:0;font-size:13px}
#history-panel p{margin:0;padding:8px 12px 0;line-height:1.45}
#history-panel .history-warning{color:#ffd9a0}
#history-panel .history-warning:empty{display:none}
#history-panel ol{margin:8px 0 0;padding:0 8px 10px;list-style:none;overflow:auto;display:grid;gap:3px;align-content:start}
#history-panel button{border:1px solid #464454;border-radius:7px;background:#2a2c36;color:var(--text);padding:4px 9px;font-size:12px}
#history-panel ol button{display:grid;grid-template-columns:62px minmax(0,1fr) auto;gap:2px 8px;width:100%;padding:6px 9px;text-align:start;background:#191b22;border-color:#343742}
#history-panel ol button[aria-current]{background:#342d52;border-color:#a48bf0}
#history-panel ol button.is-undone .history-name{text-decoration:line-through;color:var(--muted)}
#history-panel time,#history-panel .history-print{font:11px var(--mono);color:var(--muted)}
#history-panel .history-name{overflow-wrap:anywhere}
#history-panel .history-state{font-size:11px;color:#cfc6ff}
#history-panel .history-print{grid-column:2/-1}
#history-panel button:focus-visible,#history-open:focus-visible{outline:2px solid var(--accent);outline-offset:2px}`);
    const panel=node('section'),head=node('header'),heading=node('h2'),close=button('×',()=>show(false));
    const summary=node('p'),warning=node('p','history-warning'),list=node('ol');
    panel.id='history-panel';panel.hidden=true;heading.id='history-heading';panel.setAttribute('aria-labelledby','history-heading');
    summary.setAttribute('role','status');head.append(heading,close);panel.append(head,summary,warning,list);document.body.append(panel);
    const open=button('',()=>show(panel.hidden));open.id='history-open';open.setAttribute('aria-controls','history-panel');
    document.getElementById('redo')?.after(open);
    // Kept states never change, so their text is worked out once. The current project is always read again.
    const prints=new WeakMap(),names=new WeakMap();
    const once=(cache,point,make)=>{
      if(point.state==='current')return make();
      if(!cache.has(point.project))cache.set(point.project,make());
      return cache.get(point.project);
    };
    const name=(rows,i)=>pick(rows[i].first?(rows.length>LIMIT?['보관된 가장 오래된 지점','Oldest kept point']:['편집 시작 지점','Starting point']):once(names,rows[i],()=>nameOf(rows[i],rows[i-1])));
    let undone=[],lost=0,last=null,frame=0;
    const clock=at=>{const d=new Date(at);return at===null?'—':[d.getHours(),d.getMinutes(),d.getSeconds()].map(v=>String(v).padStart(2,'0')).join(':');};
    function jump(index){
      if(host.dragging)return;
      const to=name(points(host.past,host.future,host.project).list,index);
      if(!host.jumpHistory(index))return;
      const left=host.future.length;
      // The warning belongs to the jump, so it does not wait for the next frame.
      cancelAnimationFrame(frame);draw();
      host.notify(left?text(`"${to}" 지점으로 이동했어요. 새로 편집하면 되돌린 작업 ${left}개가 사라져요.`,`Moved to "${to}". A new edit will discard ${left} undone edits.`)
        :text(`"${to}" 지점으로 이동했어요.`,`Moved to "${to}".`));
    }
    function label(){
      heading.textContent=text('작업 기록','Edit history');close.title=text('닫기','Close');close.setAttribute('aria-label',close.title);
      open.textContent=text('작업 기록','History');open.title=text('작업 이름과 시간을 보고 원하는 지점으로 이동해요.','See named edits and move to any point.');
      open.setAttribute('aria-expanded',String(!panel.hidden));
    }
    function draw(){
      frame=0;if(panel.hidden)return;
      const {current,list:rows,discard}=points(host.past,host.future,host.project),focus=list.contains(document.activeElement)?Number(document.activeElement.dataset.index):null;
      summary.textContent=text(`작업 ${rows.length-1}개 중 ${current}개가 적용된 상태예요. 최근 ${LIMIT}개까지 보관해요.`,`${current} of ${rows.length-1} edits are applied. The latest ${LIMIT} are kept.`);
      warning.textContent=discard?text(`지금 새로 편집하면 아래 '되돌림' 작업 ${discard}개가 기록에서 사라지고 다시 실행할 수 없어요.`,`A new edit now discards the ${discard} edits marked "undone" below. They cannot be redone afterwards.`)
        :lost?text(`방금 새 편집으로 되돌린 작업 ${lost}개가 기록에서 사라졌어요.`,`The latest edit discarded ${lost} undone edits.`):'';
      const items=rows.map((point,i)=>{
        const row=node('li'),b=button('',()=>jump(point.index)),state=point.state;
        b.dataset.index=point.index;b.classList.toggle('is-undone',state==='undone');
        if(state==='current')b.setAttribute('aria-current','step');
        b.append(node('time',null,clock(point.at)),node('span','history-name',(point.first?'':point.index+'. ')+name(rows,i)),
          node('span','history-state',state==='current'?text('현재','Current'):state==='undone'?text('되돌림 · 새 편집 시 삭제','Undone · lost on a new edit'):''),
          node('span','history-print',text('상태 지문 ','State ')+once(prints,point,()=>fingerprint(point.project))));
        row.append(b);return row;
      });
      list.replaceChildren(...items);
      const shown=list.querySelector(focus===null?'[aria-current]':`[data-index="${focus}"]`);
      if(focus!==null)shown?.focus({preventScroll:true});
      shown?.scrollIntoView({block:'nearest'});
    }
    const later=()=>{if(!panel.hidden&&!frame)frame=requestAnimationFrame(draw);};
    function show(on){
      panel.hidden=!on;label();
      if(on){draw();list.querySelector('[aria-current]')?.focus();}else open.focus();
    }
    panel.addEventListener('keydown',ev=>{
      const rows=[...list.querySelectorAll('button')],at=rows.indexOf(document.activeElement),step={ArrowDown:1,ArrowUp:-1}[ev.key];
      if(ev.key==='Escape'){ev.preventDefault();ev.stopPropagation();show(false);}
      else if(at>=0&&(step||ev.key==='Home'||ev.key==='End')){
        ev.preventDefault();ev.stopPropagation();
        rows[ev.key==='Home'?0:ev.key==='End'?rows.length-1:Math.max(0,Math.min(rows.length-1,at+step))].focus();
      }
    });
    // Runs before the edit itself in version 1 projects, so names and states are read when the panel is drawn.
    F.on('history',({past,future})=>{
      const n=discarded(undone,past,future);
      if(n)lost=n;else if(future.length||!past.length||past.at(-1)!==last)lost=0;
      last=past.at(-1);undone=[...future];later();
    });
    F.on('render',later);F.on('loaded',()=>{lost=0;later();});F.ui.onLanguage(()=>{label();later();});
    F.command({id:'edit.history',ko:'작업 기록 보기',en:'Show edit history',group:'edit',keywords:'undo redo history 실행 취소 이력 기록',run:()=>show(panel.hidden)});
    label();
  });
})();
