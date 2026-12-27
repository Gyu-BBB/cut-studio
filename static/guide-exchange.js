/* KDL-CUT-15: bounded native point-marker exchange and chapter text. */
(()=>{
'use strict';
const FPS=[24,25,30,50,60],MAX=1800,LIMIT=100,CAP=65536,FORMAT='cut-studio-point-markers-v1';
const fail=error=>({error});
const exact=(o,keys)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).length===keys.split(',').length&&keys.split(',').every(k=>Object.hasOwn(o,k));
const id=s=>typeof s==='string'&&s.length>=1&&s.length<=64&&!/[^A-Za-z0-9_-]/.test(s);
// Exact subset of native slug-preserved labels: no replacement, truncation,
// malformed Unicode, boundary dots/whitespace or multiline chapter text.
function label(s){return typeof s==='string'&&s.length>0&&Array.from(s).length<=80&&s.trim()===s&&
  !/^[ .]|[ .]$|[\x00-\x1f\x7f-\x9f/\\:\u2028\u2029\uD800-\uDFFF]/u.test(s);}
const frame=(t,fps)=>typeof t==='number'&&Number.isFinite(t)&&Math.abs(t*fps-Math.round(t*fps))<1e-6?Math.round(t*fps):null;
const validFrame=(n,fps)=>Number.isSafeInteger(n)&&n>=0&&n<=MAX*fps;
function records(p){
  if(!p||p.version!==1||!FPS.includes(p.fps)||Object.hasOwn(p,'clipGroups')||(Object.hasOwn(p,'markers')&&(!Array.isArray(p.markers)||p.markers.length>LIMIT)))return null;
  const used=new Set(),out=[];
  for(const m of p.markers||[]){
    if(!exact(m,'id,name,time')||!id(m.id)||used.has(m.id)||!label(m.name))return null;
    const n=frame(m.time,p.fps);if(!validFrame(n,p.fps))return null;
    used.add(m.id);out.push({id:m.id,name:m.name,frame:n});
  }
  return out;
}
const canonical=(fps,markers)=>JSON.stringify({format:FORMAT,fps,markers},null,2)+'\n';
function serialize(p){const rows=records(p);return rows?{text:canonical(p.fps,rows)}:fail('invalid');}
function parse(text,p){
  const before=records(p);if(!before)return fail('invalid');
  if(typeof text!=='string'||text.length>CAP||new TextEncoder().encode(text).length>CAP)return fail('file');
  let x;try{x=JSON.parse(text);}catch{return fail('file');}
  if(!exact(x,'format,fps,markers')||x.format!==FORMAT||!FPS.includes(x.fps)||!Array.isArray(x.markers)||x.markers.length>LIMIT)return fail('file');
  if(x.fps!==p.fps)return fail('fps');
  const markers=[],seen=new Set(),rows=[];
  for(const m of x.markers){
    if(!exact(m,'frame,id,name')||!id(m.id)||seen.has(m.id)||!label(m.name)||!validFrame(m.frame,x.fps))return fail('file');
    seen.add(m.id);rows.push({id:m.id,name:m.name,frame:m.frame});markers.push({id:m.id,name:m.name,time:m.frame/x.fps});
  }
  // Exact canonical own format means no duplicate keys or unrepresented input.
  if(canonical(x.fps,rows)!==text)return fail('file');
  return {before:before.length,after:markers.length,markers,changed:canonical(x.fps,before)!==text};
}
function chapters(p){
  const rows=records(p);if(!rows||!Array.isArray(p.clips))return fail('invalid');
  const ordered=rows.slice().sort((a,b)=>a.frame-b.frame);
  if(!ordered.length||ordered[0].frame!==0)return fail('zero');
  if(ordered.length<3)return fail('count');
  let end=0;
  for(const c of p.clips){if(!c||Object.hasOwn(c,'trackMatte'))return fail('invalid');const a=frame(c.start,p.fps),b=frame(c.duration,p.fps);if(!validFrame(a,p.fps)||!validFrame(b,p.fps)||b===0||a+b>MAX*p.fps)return fail('invalid');end=Math.max(end,a+b);}
  if(ordered.some(m=>m.frame%p.fps))return fail('whole');
  if(ordered.some((m,i)=>(i?m.frame-ordered[i-1].frame:end-ordered[ordered.length-1].frame)<10*p.fps))return fail('gap');
  const stamp=n=>{const s=n/p.fps;return [Math.floor(s/60),s%60].map(v=>String(v).padStart(2,'0')).join(':');};
  return {text:ordered.map(m=>stamp(m.frame)+' '+m.name).join('\n')+'\n'};
}
const words={ko:{title:'마커 파일 교환',save:'마커 JSON 내보내기',open:'마커 JSON 불러오기',chapter:'챕터 텍스트 내보내기',apply:'기존 마커 교체',cancel:'가져오기 취소',preview:'현재 → 새 마커 수',note:'컷 스튜디오 전용 프레임 단위 JSON(동일 FPS). 기존 마커 교체는 확인 후 실행됩니다. 챕터는 3개 이상, 00:00 시작, 정수 초, 최소 10초 간격/마지막 구간만 지원해요.',invalid:'지원하지 않는 프로젝트 또는 마커예요.',group:'그룹 프로젝트는 일반 프로젝트 사본을 저장한 뒤 마커 파일을 사용할 수 있어요.',file:'정확한 컷 스튜디오 마커 JSON 파일이 아니에요.',fps:'프로젝트와 마커 파일의 FPS가 달라요.',zero:'00:00 마커가 필요해요.',count:'챕터는 3개 이상 필요해요.',whole:'챕터는 정수 초 마커만 지원해요.',gap:'챕터 사이와 마지막 구간에 10초 이상 필요해요.',stale:'프로젝트가 변경됐어요. 파일을 다시 선택하세요.',unchanged:'이미 같은 마커 목록이에요.',done:'마커를 교체했어요.',ready:'마커 파일을 확인하세요.'},
 en:{title:'Marker file exchange',save:'Export marker JSON',open:'Import marker JSON',chapter:'Export chapter text',apply:'Replace existing markers',cancel:'Cancel import',preview:'Current → new marker count',note:'Cut Studio frame-exact JSON (same FPS). Replacement requires confirmation. Chapters require at least three markers, 00:00, whole seconds and at least 10 seconds between chapters and at the end.',invalid:'Unsupported project or marker.',group:'Save an ordinary project copy before using marker files with a group project.',file:'Not an exact Cut Studio marker JSON file.',fps:'Marker file and project FPS differ.',zero:'A marker at 00:00 is required.',count:'At least three chapters are required.',whole:'Chapters require whole-second markers.',gap:'Every chapter and final interval must last ten seconds.',stale:'Project changed. Select the file again.',unchanged:'The marker list is already identical.',done:'Markers replaced.',ready:'Review the marker file.'}};
function mount({getProject,getRevision,busy,commit,locale}){
  const box=document.getElementById('guide-exchange');if(!box)return;
  const node=(tag,text)=>{const x=document.createElement(tag);if(text!==undefined)x.textContent=text;box.append(x);return x;};
  const title=node('h3'),note=node('p'),save=node('button'),read=node('button'),chapter=node('button'),file=node('input'),status=node('p'),preview=node('output'),list=node('ol'),apply=node('button'),cancel=node('button');
  title.id='guide-exchange-title';for(const b of [save,read,chapter,apply,cancel])b.type='button';
  file.type='file';file.accept='.json,application/json';file.hidden=true;status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  let pending=null,serial=0,message='';
  const word=()=>words[locale()==='en-US'?'en':'ko'];
  function refresh(){const w=word();title.textContent=w.title;note.textContent=w.note;save.textContent=w.save;read.textContent=w.open;chapter.textContent=w.chapter;apply.textContent=w.apply;cancel.textContent=w.cancel;status.textContent=w[message]||'';preview.textContent=pending?w.preview+': '+pending.plan.before+' → '+pending.plan.after:'';list.replaceChildren();if(pending)for(const m of pending.plan.markers){const li=document.createElement('li');li.textContent=Math.round(m.time*pending.p.fps)+'f · '+m.name;list.append(li);}list.hidden=!pending;apply.disabled=!pending||!pending.plan.changed||busy();cancel.disabled=!pending;}
  function clear(key=''){pending=null;serial++;file.value='';message=key;refresh();}
  function download(text,name,type){const url=URL.createObjectURL(new Blob([text],{type}));const a=document.createElement('a');a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),15000);}
  save.addEventListener('click',()=>{if(busy())return;if(getProject().version===2){clear('group');return;}const r=serialize(getProject());if(r.error){clear(r.error);return;}clear();download(r.text,'cut-studio-markers.json','application/json');});
  chapter.addEventListener('click',()=>{if(busy())return;if(getProject().version===2){clear('group');return;}const r=chapters(getProject());if(r.error){clear(r.error);return;}clear();download(r.text,'cut-studio-chapters.txt','text/plain;charset=utf-8');});
  read.addEventListener('click',()=>{if(!busy()){if(getProject().version===2){clear('group');return;}clear();file.click();}});
  file.addEventListener('change',async()=>{
    const f=file.files?.[0],p=getProject(),rev=getRevision(),ticket=++serial;pending=null;refresh();
    if(!f||f.size<1||f.size>CAP){clear('file');return;}
    let text;try{const bytes=await f.arrayBuffer();if(bytes.byteLength!==f.size||bytes.byteLength>CAP)throw Error();text=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(bytes);}catch{if(ticket===serial)clear('file');return;}
    if(ticket!==serial)return;if(getProject()!==p||getRevision()!==rev||busy()){clear('stale');return;}
    const plan=parse(text,p);if(plan.error){clear(plan.error);return;}pending={p,rev,text,plan};message=plan.changed?'ready':'unchanged';refresh();
  });
  apply.addEventListener('click',()=>{
    const s=pending;if(!s||busy()||getProject()!==s.p||getRevision()!==s.rev){clear('stale');return;}
    const plan=parse(s.text,s.p);if(plan.error||!plan.changed||JSON.stringify(plan)!==JSON.stringify(s.plan)){clear('stale');return;}
    commit(plan.markers);clear('done');
  });
  cancel.addEventListener('click',()=>clear());box.closest('dialog').addEventListener('close',()=>clear());window.addEventListener('cutstudio:language',refresh);refresh();
}
const api={serialize,parse,chapters,mount};if(typeof module==='object')module.exports=api;if(typeof window==='object')window.CutStudioGuideExchange=api;
})();
