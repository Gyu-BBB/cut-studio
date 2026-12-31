/* KDL-CUT-15: exact marker exchange as JSON, and chapter text with a check of every interval. */
(()=>{
'use strict';
const FPS=[24,25,30,50,60],MAX=1800,LIMIT=100,CAP=2*1024*1024,CHAPTER_SECONDS=10;
// Plain markers keep the first format. The second one also carries the fields that other
// features add to a marker, such as a category, a note or a range.
const FORMAT='cut-studio-point-markers-v1',DETAIL_FORMAT='cut-studio-markers-v2';
const fail=error=>({error});
const exact=(o,keys)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===keys.split(',').length&&keys.split(',').every(k=>Object.hasOwn(o,k));
const id=s=>typeof s==='string'&&s.length>=1&&s.length<=64&&!/[^A-Za-z0-9_-]/.test(s);
// Exact subset of native slug-preserved labels: no replacement, truncation,
// malformed Unicode, boundary dots/whitespace or multiline chapter text.
function label(s){return typeof s==='string'&&s.length>0&&Array.from(s).length<=80&&s.trim()===s&&
  !/^[ .]|[ .]$|[\x00-\x1f\x7f-\x9f/\\:\u2028\u2029\uD800-\uDFFF]/u.test(s);}
const frame=(t,fps)=>typeof t==='number'&&Number.isFinite(t)&&Math.abs(t*fps-Math.round(t*fps))<1e-6?Math.round(t*fps):null;
const validFrame=(n,fps)=>Number.isSafeInteger(n)&&n>=0&&n<=MAX*fps;

// Returns null when the extra fields are not plain, bounded data.
function details(marker){
  if(!marker||typeof marker!=='object'||Array.isArray(marker))return null;
  const extra=Object.fromEntries(Object.entries(marker).filter(([key])=>!['id','name','time'].includes(key))),keys=Object.keys(extra);
  return keys.length<=12&&keys.every(key=>/^[a-z][A-Za-z0-9]{0,39}$/.test(key))&&JSON.stringify(extra).length<=8000?extra:null;
}
const row=(marker,frame,extra)=>({id:marker.id,name:marker.name,frame,...(Object.keys(extra).length?{details:extra}:{})});
function records(p){
  if(!p||p.version!==1||!FPS.includes(p.fps)||Object.hasOwn(p,'clipGroups')||(Object.hasOwn(p,'markers')&&(!Array.isArray(p.markers)||p.markers.length>LIMIT)))return null;
  const used=new Set(),out=[];
  for(const m of p.markers||[]){
    const extra=details(m);
    if(!extra||!id(m.id)||used.has(m.id)||!label(m.name))return null;
    const n=frame(m.time,p.fps);if(!validFrame(n,p.fps))return null;
    used.add(m.id);out.push(row(m,n,extra));
  }
  return out;
}
const canonical=(fps,markers)=>JSON.stringify({format:markers.some(m=>m.details)?DETAIL_FORMAT:FORMAT,fps,markers},null,2)+'\n';
function serialize(p){
  const rows=records(p),text=rows&&canonical(p.fps,rows);
  return text&&new TextEncoder().encode(text).length<=CAP?{text}:fail('invalid');
}
function parse(text,p){
  const before=records(p);if(!before)return fail('invalid');
  if(typeof text!=='string'||text.length>CAP||new TextEncoder().encode(text).length>CAP)return fail('file');
  let x;try{x=JSON.parse(text);}catch{return fail('file');}
  if(!exact(x,'format,fps,markers')||![FORMAT,DETAIL_FORMAT].includes(x.format)||!FPS.includes(x.fps)||!Array.isArray(x.markers)||x.markers.length>LIMIT)return fail('file');
  if(x.fps!==p.fps)return fail('fps');
  const markers=[],seen=new Set(),rows=[];
  for(const m of x.markers){
    if(!exact(m,'frame,id,name')&&!exact(m,'details,frame,id,name'))return fail('file');
    const extra=details(m.details??{});
    if(!extra||!id(m.id)||seen.has(m.id)||!label(m.name)||!validFrame(m.frame,x.fps))return fail('file');
    seen.add(m.id);rows.push(row(m,m.frame,extra));markers.push({id:m.id,name:m.name,time:m.frame/x.fps,...extra});
  }
  // Exact canonical own format means no duplicate keys or unrepresented input.
  if(canonical(x.fps,rows)!==text)return fail('file');
  return {before:before.length,after:markers.length,markers,changed:canonical(x.fps,before)!==text};
}

function sequenceEnd(p){
  let end=0;
  for(const c of Array.isArray(p.clips)?p.clips:[null]){
    if(!c||Object.hasOwn(c,'trackMatte'))return null;
    const a=frame(c.start,p.fps),b=frame(c.duration,p.fps);
    if(!validFrame(a,p.fps)||!validFrame(b,p.fps)||b===0||a+b>MAX*p.fps)return null;
    end=Math.max(end,a+b);
  }
  return end;
}
const stamp=seconds=>[Math.floor(seconds/60),Math.floor(seconds)%60].map(v=>String(v).padStart(2,'0')).join(':');
// Lists every marker in time order. Markers in `skip` are listed but are not chapters.
// `short` and `fraction` are the warnings of a chapter; `error` means there is no chapter list.
function chapterPlan(p,skip=[]){
  const all=records(p),end=all&&sequenceEnd(p);
  if(!all||end===null)return fail('invalid');
  all.sort((a,b)=>a.frame-b.frame);
  const used=all.filter(m=>!skip.includes(m.id));
  const rows=all.map(m=>{
    const next=used[used.indexOf(m)+1],length=(next?next.frame:end)-m.frame,chapter=used.includes(m);
    return {id:m.id,name:m.name,stamp:stamp(m.frame/p.fps),chapter,last:!next,seconds:Math.max(0,length/p.fps),
      short:chapter&&length<CHAPTER_SECONDS*p.fps,fraction:chapter&&m.frame%p.fps!==0};
  });
  const plan={rows,text:used.map(m=>stamp(m.frame/p.fps)+' '+m.name).join('\n')+'\n'};
  if(!used.length||used[0].frame!==0)plan.error='zero';
  else if(used.length<3)plan.error='count';
  return plan;
}
function chapters(p){
  const plan=chapterPlan(p);
  if(plan.error)return fail(plan.error);
  if(plan.rows.some(r=>r.fraction))return fail('whole');
  if(plan.rows.some(r=>r.short))return fail('gap');
  return {text:plan.text};
}

const words={
  ko:{title:'마커 파일 교환',save:'마커 JSON 내보내기',open:'마커 JSON 불러오기',chapter:'챕터 텍스트 내보내기',apply:'기존 마커 교체',cancel:'가져오기 취소',
    preview:'현재 → 새 마커 수',extra:'추가 정보 포함',
    note:'마커 JSON은 컷 스튜디오 전용이고 프레임 단위로 정확해요(같은 FPS). 기존 마커는 확인한 뒤에 교체해요. 챕터 텍스트에는 00:00에서 시작하는 마커 3개 이상이 필요하고, 10초보다 짧은 간격은 하나씩 알려 드려요.',
    invalid:'지원하지 않는 프로젝트 또는 마커예요.',group:'그룹 프로젝트는 일반 프로젝트 사본을 저장한 뒤 마커 파일을 사용할 수 있어요.',
    file:'정확한 컷 스튜디오 마커 JSON 파일이 아니에요.',fps:'프로젝트와 마커 파일의 FPS가 달라요.',
    zero:'00:00 마커가 필요해요.',count:'챕터는 3개 이상 필요해요.',
    stale:'프로젝트가 변경됐어요. 파일을 다시 선택하세요.',unchanged:'이미 같은 마커 목록이에요.',done:'마커를 교체했어요.',ready:'마커 파일을 확인하세요.',
    checking:'마커 파일을 확인하고 있어요.',refused:'이 파일의 마커를 이 프로젝트에 저장할 수 없어서 가져오지 않았어요.',
    pick:'체크한 마커만 챕터가 돼요.',store:'챕터 텍스트 저장',force:'경고가 있어도 저장',close:'챕터 닫기',good:'간격이 모두 맞아요.',saved:'챕터 텍스트를 저장했어요.',
    warnings:n=>'확인할 곳이 '+n+'군데 있어요. 영상 사이트가 챕터로 인식하지 않을 수 있어요.',
    short:r=>(r.last?'마지막 챕터가 ':'다음 챕터까지 ')+amount(r.seconds)+'초예요. '+CHAPTER_SECONDS+'초 이상이어야 해요.',
    fraction:r=>'정수 초가 아니라서 '+r.stamp+'으로 내려 적어요.'},
  en:{title:'Marker file exchange',save:'Export marker JSON',open:'Import marker JSON',chapter:'Export chapter text',apply:'Replace existing markers',cancel:'Cancel import',
    preview:'Current → new marker count',extra:'with extra details',
    note:'Marker JSON is frame-exact and made for Cut Studio (same FPS). Existing markers are replaced only after you confirm. Chapter text needs at least three markers starting at 00:00, and every interval shorter than 10 seconds is pointed out.',
    invalid:'Unsupported project or marker.',group:'Save an ordinary project copy before using marker files with a group project.',
    file:'Not an exact Cut Studio marker JSON file.',fps:'Marker file and project FPS differ.',
    zero:'A marker at 00:00 is required.',count:'At least three chapters are required.',
    stale:'Project changed. Select the file again.',unchanged:'The marker list is already identical.',done:'Markers replaced.',ready:'Review the marker file.',
    checking:'Checking the marker file.',refused:'The markers in this file cannot be saved in this project, so nothing was imported.',
    pick:'Only checked markers become chapters.',store:'Save chapter text',force:'Save despite the warnings',close:'Close chapters',good:'Every interval is long enough.',saved:'Chapter text saved.',
    warnings:n=>n+(n===1?' place needs':' places need')+' attention. Video sites may not accept these chapters.',
    short:r=>(r.last?'The last chapter lasts ':'The next chapter starts after ')+amount(r.seconds)+' s. It must be at least '+CHAPTER_SECONDS+' s.',
    fraction:r=>'Not on a whole second, so it is written as '+r.stamp+'.'}
};
const amount=seconds=>String(Math.round(seconds*100)/100);
const style=`
#guide-exchange [hidden]{display:none}
.guide-chapters{flex-basis:100%;display:flex;flex-wrap:wrap;align-items:center;gap:6px;padding:8px;border:1px solid var(--line);border-radius:7px}
.guide-chapters ul{flex-basis:100%;display:grid;gap:4px;max-height:14rem;margin:0;padding:0;overflow:auto;list-style:none}
.guide-chapters label{overflow-wrap:anywhere}
.guide-chapters time{font-family:var(--mono)}
.guide-chapters li p{padding-left:1.6em;color:#ffd47f}
`;

function mount({getProject,getRevision,busy,commit,locale}){
  const box=document.getElementById('guide-exchange'),F=window.CutStudioFeatures;if(!box)return;
  F.ui.style('guide-exchange',style);
  const add=(parent,tag,text)=>{const x=document.createElement(tag);if(text!==undefined)x.textContent=text;parent.append(x);return x;};
  const node=tag=>add(box,tag);
  const title=node('h3'),note=node('p'),save=node('button'),read=node('button'),chapter=node('button'),file=node('input'),status=node('p'),preview=node('output'),list=node('ol'),apply=node('button'),cancel=node('button'),review=node('div');
  const hint=add(review,'p'),marks=add(review,'ul'),verdict=add(review,'p'),store=add(review,'button'),close=add(review,'button');
  title.id='guide-exchange-title';review.className='guide-chapters';review.hidden=true;
  for(const b of [save,read,chapter,apply,cancel,store,close])b.type='button';
  file.type='file';file.accept='.json,application/json';file.hidden=true;
  for(const live of [status,verdict]){live.setAttribute('role','status');live.setAttribute('aria-live','polite');}
  let pending=null,serial=0,message='',skipped=[];
  const word=()=>words[locale()==='en-US'?'en':'ko'];

  function refresh(){
    const w=word();
    title.textContent=w.title;note.textContent=w.note;save.textContent=w.save;read.textContent=w.open;chapter.textContent=w.chapter;
    apply.textContent=w.apply;cancel.textContent=w.cancel;hint.textContent=w.pick;close.textContent=w.close;status.textContent=w[message]||'';
    preview.textContent=pending?w.preview+': '+pending.plan.before+' → '+pending.plan.after:'';
    list.replaceChildren();
    if(pending)for(const m of pending.plan.markers)add(list,'li',Math.round(m.time*pending.p.fps)+'f · '+m.name+(Object.keys(details(m)).length?' · '+w.extra:''));
    list.hidden=!pending;apply.disabled=!pending||!pending.plan.changed||busy();cancel.disabled=!pending;
    chapter.setAttribute('aria-expanded',String(!review.hidden));
    if(!review.hidden)drawChapters();
  }
  function clear(key=''){pending=null;serial++;file.value='';message=key;review.hidden=true;refresh();}
  function download(text,name,type){const url=URL.createObjectURL(new Blob([text],{type}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),15000);}

  function drawChapters(){
    const w=word(),plan=chapterPlan(getProject(),skipped);
    marks.replaceChildren();
    for(const r of plan.rows??[]){
      const item=add(marks,'li'),line=add(item,'label'),use=add(line,'input');
      use.type='checkbox';use.checked=r.chapter;use.dataset.markerId=r.id;
      line.append(' ');add(line,'time',r.stamp);line.append(' '+r.name);
      use.addEventListener('change',()=>{
        skipped=use.checked?skipped.filter(key=>key!==r.id):[...skipped,r.id];
        drawChapters();[...marks.querySelectorAll('input')].find(x=>x.dataset.markerId===r.id)?.focus();
      });
      if(r.short)add(item,'p',w.short(r));
      if(r.fraction)add(item,'p',w.fraction(r));
    }
    const warnings=marks.querySelectorAll('p').length;
    verdict.textContent=plan.error?w[plan.error]:warnings?w.warnings(warnings):w.good;
    store.textContent=warnings?w.force:w.store;store.disabled=!!plan.error;
  }
  store.addEventListener('click',()=>{
    if(busy())return;
    const plan=chapterPlan(getProject(),skipped);if(plan.error)return;
    clear('saved');download(plan.text,'cut-studio-chapters.txt','text/plain;charset=utf-8');chapter.focus();
  });
  close.addEventListener('click',()=>{clear();chapter.focus();});
  // Markers can be renamed, moved and deleted in the same dialog while the list is open.
  F.on('render',()=>{if(!review.hidden)drawChapters();});

  save.addEventListener('click',()=>{if(busy())return;if(getProject().version===2){clear('group');return;}const r=serialize(getProject());if(r.error){clear(r.error);return;}clear();download(r.text,'cut-studio-markers.json','application/json');});
  chapter.addEventListener('click',()=>{
    if(busy())return;if(getProject().version===2){clear('group');return;}
    const again=review.hidden,plan=chapterPlan(getProject());
    clear(plan.error==='invalid'?'invalid':'');
    if(again&&plan.rows){skipped=[];review.hidden=false;refresh();}
  });
  read.addEventListener('click',()=>{if(!busy()){if(getProject().version===2){clear('group');return;}clear();file.click();}});
  file.addEventListener('change',async()=>{
    const f=file.files?.[0],p=getProject(),rev=getRevision(),ticket=++serial;pending=null;refresh();
    const moved=()=>getProject()!==p||getRevision()!==rev||busy();
    if(!f||f.size<1||f.size>CAP){clear('file');return;}
    let text;try{const bytes=await f.arrayBuffer();if(bytes.byteLength!==f.size||bytes.byteLength>CAP)throw Error();text=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);}catch{if(ticket===serial)clear('file');return;}
    if(ticket!==serial)return;if(moved()){clear('stale');return;}
    const plan=parse(text,p);if(plan.error){clear(plan.error);return;}
    if(plan.changed&&plan.markers.some(m=>Object.keys(details(m)).length)){
      message='checking';refresh();
      try{await F.host.json('/api/x/marker-check',{project:{...p,markers:plan.markers}});}
      catch(e){if(ticket===serial){clear('refused');F.host.notify(e.message,true);}return;}
      if(ticket!==serial)return;if(moved()){clear('stale');return;}
    }
    pending={p,rev,text,plan};message=plan.changed?'ready':'unchanged';refresh();
  });
  apply.addEventListener('click',()=>{
    const s=pending;if(!s||busy()||getProject()!==s.p||getRevision()!==s.rev){clear('stale');return;}
    const plan=parse(s.text,s.p);if(plan.error||!plan.changed||JSON.stringify(plan)!==JSON.stringify(s.plan)){clear('stale');return;}
    commit(plan.markers);clear('done');
  });
  cancel.addEventListener('click',()=>clear());box.closest('dialog').addEventListener('close',()=>clear());window.addEventListener('cutstudio:language',refresh);refresh();
}
const api={serialize,parse,chapters,chapterPlan,mount};if(typeof module==='object')module.exports=api;if(typeof window==='object')window.CutStudioGuideExchange=api;
})();
