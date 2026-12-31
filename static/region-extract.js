/* KDL-CUT-07: exact half-open Extract on explicitly chosen ordinary tracks. */
(()=>{
'use strict';
const FPS=[24,25,30,50,60],MAX=1800,LIMIT=180;
const ROOT=new Set(['version','id','name','width','height','fps','assets','tracks','clips','markers','exportRange','mediaBin','projectMetadata','projectNotes']);
// Fields of the feature modules do not take part in this edit.
const rootKeys=p=>p&&typeof p==='object'&&!Array.isArray(p)&&Object.keys(p).every(k=>ROOT.has(k)||globalThis.CutStudioFeatures?.rootFields.has(k)===true);
const TRACK=new Set(['id','name','type','muted','locked','syncRipple','audioGainDb','audioSolo']);
const CLIP=new Set(['id','trackId','kind','assetId','start','duration','sourceIn','x','y','scale','opacity','rotation','volume','brightness','contrast','saturation','cropLeft','cropRight','cropTop','cropBottom','maskShape','maskX','maskY','maskWidth','maskHeight','maskFeather','maskInvert','fadeIn','fadeOut','audioFadeIn','audioFadeOut','endX','endY','text','fontSize','fontFamily','textAlign','lineSpacing','color']);
const timed=c=>c.kind==='video'||c.kind==='audio';
const err=error=>({error});
const keys=(o,allowed)=>o&&typeof o==='object'&&!Array.isArray(o)&&Object.keys(o).every(k=>allowed.has(k));
const id=s=>typeof s==='string'&&s.length>0&&s.length<=64&&!/[^A-Za-z0-9_-]/.test(s);
const frame=(x,fps)=>typeof x==='number'&&Number.isFinite(x)&&Math.abs(x*fps-Math.round(x*fps))<1e-6?Math.round(x*fps):null;
const intersect=(a,b,c,d)=>a<d&&c<b;
function plain(c){
 if(!keys(c,CLIP)||c.endX!=null||c.endY!=null||['fadeIn','fadeOut','audioFadeIn','audioFadeOut','maskFeather'].some(k=>Object.hasOwn(c,k)&&c[k]!==0)||
  Object.hasOwn(c,'maskShape')&&c.maskShape!=='none'||Object.hasOwn(c,'maskInvert')&&c.maskInvert!==false)return false;
 const bounds={x:[0,1],y:[0,1],scale:[.05,4],opacity:[0,1],rotation:[-180,180],volume:[0,2],brightness:[-.5,.5],contrast:[.5,1.5],saturation:[0,2],cropLeft:[0,.45],cropRight:[0,.45],cropTop:[0,.45],cropBottom:[0,.45],maskX:[0,1],maskY:[0,1],maskWidth:[.05,1],maskHeight:[.05,1]};
 for(const [k,[lo,hi]] of Object.entries(bounds))if(Object.hasOwn(c,k)&&!(typeof c[k]==='number'&&Number.isFinite(c[k])&&c[k]>=lo&&c[k]<=hi))return false;
 const textFields=['text','fontSize','fontFamily','textAlign','lineSpacing','color'];
 if(c.kind!=='text'&&textFields.some(k=>Object.hasOwn(c,k)))return false;
 if(c.kind==='text'){
  if(typeof c.text!=='string'||Array.from(c.text).length>240||/[\x00-\x08\x0b-\x1f\uD800-\uDFFF]/u.test(c.text))return false;
  if(Object.hasOwn(c,'fontSize')&&!(Number.isInteger(c.fontSize)&&c.fontSize>=16&&c.fontSize<=240))return false;
  if(Object.hasOwn(c,'lineSpacing')&&!(Number.isInteger(c.lineSpacing)&&c.lineSpacing>=0&&c.lineSpacing<=120))return false;
  if(Object.hasOwn(c,'textAlign')&&!['left','center','right'].includes(c.textAlign))return false;
  if(Object.hasOwn(c,'fontFamily')&&!(typeof c.fontFamily==='string'&&['Apple SD Gothic Neo','AppleGothic','AppleMyungjo','Arial','Georgia','Times New Roman'].includes(c.fontFamily)))return false;
  if(Object.hasOwn(c,'color')&&!(typeof c.color==='string'&&c.color.length===7&&/^#[0-9a-fA-F]{6}$/.test(c.color)))return false;
 }
 return true;
}
function plan(p,targetIds,newIds,mode='extract'){
 if(!['extract','insert-gap','remove-gap'].includes(mode))return err('mode');
 if(!rootKeys(p)||p.version!==1||!FPS.includes(p.fps)||!Array.isArray(p.tracks)||!Array.isArray(p.clips)||p.clips.length>LIMIT||p.tracks.length<1||p.tracks.length>16||!Array.isArray(p.assets)||p.assets.length>500)return err('special');
 const fps=p.fps,cap=MAX*fps,start=frame(p.exportRange?.in,fps),end=frame(p.exportRange?.out,fps);
 if(start===null||end===null||start<0||end<=start||end>cap)return err('range');
 const tracks=new Map(),assets=new Map(),seen=new Set(),rows=[];
 for(const t of p.tracks){if(!keys(t,TRACK)||!id(t.id)||tracks.has(t.id)||!['visual','audio'].includes(t.type)||Object.hasOwn(t,'locked')&&typeof t.locked!=='boolean')return err('special');tracks.set(t.id,t);}
 if(!Array.isArray(targetIds)||!targetIds.length||targetIds.length>16||new Set(targetIds).size!==targetIds.length||targetIds.some(t=>!tracks.has(t)))return err('target');
 const targets=new Set(targetIds);if(targetIds.some(t=>tracks.get(t).locked))return err('locked');
 for(const a of p.assets){if(!a||!id(a.id)||assets.has(a.id))return err('source');assets.set(a.id,a);}
 for(const c of p.clips){
  if(!plain(c)||!id(c.id)||seen.has(c.id))return err('special');seen.add(c.id);
  const t=tracks.get(c.trackId),a=frame(c.start,fps),d=frame(c.duration,fps),src=frame(c.sourceIn,fps);
  if(!t||!['video','image','audio','text'].includes(c.kind)||(t.type==='audio')!==(c.kind==='audio')||a===null||d===null||src===null||a<0||d<1||a+d>cap||src<0)return err('geometry');
  if(c.kind==='text'){if(Object.hasOwn(c,'assetId'))return err('source');}
  else{const asset=assets.get(c.assetId);if(!asset||asset.type!==c.kind)return err('source');if(timed(c)&&(!(typeof asset.duration==='number'&&Number.isFinite(asset.duration))||src+d>Math.floor(asset.duration*fps+1e-6)))return err('source');}
  if(!timed(c)&&src!==0)return err('geometry');rows.push({c,a,b:a+d,src});
 }
 if(!newIds||typeof newIds!=='object'||Array.isArray(newIds)||Object.keys(newIds).length!==targetIds.length||targetIds.some(t=>!Object.hasOwn(newIds,t)||!id(newIds[t])||seen.has(newIds[t]))||new Set(Object.values(newIds)).size!==targetIds.length)return err('identity');
 if((mode==='insert-gap'?start:end)>Math.max(0,...rows.map(r=>r.b)))return err('range');
 for(const t of targetIds){const lane=rows.filter(r=>r.c.trackId===t);if(lane.some((r,i)=>lane.slice(i+1).some(s=>intersect(r.a,r.b,s.a,s.b))))return err('overlap');}
 const changes=[],clips=[],split=new Set(),length=end-start;
 if(mode!=='extract'){
  // Explicit space operations never split or remove material. Fail the
  // whole edit on any checked lane with material in the affected boundary.
  for(const {c,a,b} of rows)if(targets.has(c.trackId)&&
    (mode==='insert-gap'?a<start&&start<b:intersect(a,b,start,end)))return err('occupied');
  const delta=mode==='insert-gap'?length:-length,threshold=mode==='insert-gap'?start:end;
  for(const {c,a,b,src} of rows){
   if(!targets.has(c.trackId)||a<threshold){clips.push(c);continue;}
   if(a+delta<0||b+delta>cap)return err('range');
   clips.push({...c,start:(a+delta)/fps});
   changes.push({id:c.id,trackId:c.trackId,before:[a,b],kept:[{id:c.id,start:a+delta,end:b+delta,sourceIn:src}]});
  }
  if(!changes.length)return err('empty');
  return {trackIds:targetIds.slice(),start,end,length,clips,changes,mode};
 }
 for(const r of rows){const {c,a,b,src}=r;
  if(!targets.has(c.trackId)||b<=start){clips.push(c);continue;}
  // Segments retain original source coordinates; only material at or after
  // the original Out moves left by the full removed duration.
  const parts=[];
  if(a<start)parts.push([a,start]);
  if(b>end)parts.push([Math.max(a,end),b]);
  if(parts.length===2){if(split.has(c.trackId))return err('overlap');split.add(c.trackId);}
  const kept=parts.map(([left,right],i)=>({...c,id:i?newIds[c.trackId]:c.id,start:(left>=end?left-length:left)/fps,duration:(right-left)/fps,sourceIn:timed(c)?(src+left-a)/fps:0}));
  clips.push(...kept);changes.push({id:c.id,trackId:c.trackId,before:[a,b],kept:parts.map(([left,right],i)=>({id:i?newIds[c.trackId]:c.id,start:left>=end?left-length:left,end:right-(left>=end?length:0),sourceIn:timed(c)?src+left-a:0}))});
 }
 if(!changes.length)return err('empty');if(clips.length>LIMIT)return err('limit');
 return {trackIds:targetIds.slice(),start,end,length,clips,changes};
}
const words={ko:{title:'구간 추출 (뒤 클립 당기기)',note:'선택한 트랙만 시작~끝 구간을 제거하고, 뒤의 클립은 구간 길이만큼 당겨요. 다른 트랙과 마커·노트는 그대로예요. 동기 리플 설정은 자동 선택에 사용하지 않아요. 필요한 트랙을 모두 선택하세요. 링크·전환·속도·복잡한 효과가 있는 프로젝트는 지원하지 않아요.',track:'대상 트랙 (복수 선택)',preview:'미리보기',apply:'확인 후 추출',cancel:'취소',empty:'선택 트랙에서 이동하거나 제거할 클립이 없어요.',range:'정확한 프레임 경계의 시작·끝 구간을 지정하세요.',special:'링크·전환·특수 효과 또는 지원하지 않는 프로젝트가 포함돼 있어요.',target:'대상 트랙을 선택하세요.',locked:'선택 트랙에 잠긴 트랙이 있어요.',source:'원본 소스 범위가 올바르지 않아요.',geometry:'프레임 위치가 올바르지 않아요.',overlap:'대상 트랙에 겹친 클립이 있어요.',identity:'새 클립 ID가 올바르지 않아요.',limit:'클립 수 한도를 넘었어요.',stale:'프로젝트가 바뀌었어요. 다시 미리보기를 실행하세요.',done:'선택한 트랙의 구간을 추출했어요.',removed:'제거',remain:'결과',frames:'프레임'},en:{title:'Extract range (ripple)',note:'Remove the In/Out range only on checked tracks and shift later clips left by its length. Other tracks, markers and notes remain fixed. Sync-ripple flags do not auto-enrol tracks; check every intended lane. Linked, transition, retimed or complex-effect projects are unsupported.',track:'Target tracks (multiple)',preview:'Preview',apply:'Confirm extract',cancel:'Cancel',empty:'No clips to move or remove on the checked tracks.',range:'Set exact frame-aligned In/Out boundaries.',special:'Linked, transition, special effects or unsupported project present.',target:'Choose target tracks.',locked:'A checked track is locked.',source:'Invalid source window.',geometry:'Invalid frame geometry.',overlap:'A checked track has overlapping clips.',identity:'Invalid new clip ID.',limit:'Clip count limit exceeded.',stale:'Project changed. Preview again.',done:'Extracted the range on checked tracks.',removed:'Remove',remain:'Result',frames:'frames'}};
const spaceWords={ko:{operation:'범위 작업',extract:'구간 추출',insert:'공백 삽입',remove:'공백 제거',insertNote:'구간 시작에 구간 길이만큼 공백을 삽입하고 선택한 트랙의 뒤 클립만 이동해요. 시작을 가로지르는 클립이 있으면 적용하지 않아요. 마커·노트·다른 트랙은 그대로예요.',removeNote:'선택 트랙의 지정 구간이 완전히 비어 있을 때만 뒤 클립을 당겨요. 하나라도 클립이 겹치면 전체 작업을 거부해요. 마커·노트·다른 트랙은 그대로예요.',confirmInsert:'확인 후 공백 삽입',confirmRemove:'확인 후 공백 제거',occupied:'선택 트랙의 지정 위치에 클립이 있어요. 클립을 자르거나 삭제하지 않았어요.',mode:'지원하지 않는 범위 작업이에요.',insertDone:'공백을 삽입했어요.',removeDone:'공백을 제거했어요.'},en:{operation:'Range operation',extract:'Extract range',insert:'Insert space',remove:'Remove space',insertNote:'Insert the In/Out length at In and shift later clips on checked tracks only. Refuse any clip crossing In. Other tracks, markers and notes stay fixed.',removeNote:'Shift later clips left only when the specified range is entirely empty on every checked track. Refuse the entire operation if any clip overlaps. Other tracks, markers and notes stay fixed.',confirmInsert:'Confirm insert space',confirmRemove:'Confirm remove space',occupied:'A checked track contains material at the boundary or range. No clips were cut or deleted.',mode:'Unsupported range operation.',insertDone:'Inserted space.',removeDone:'Removed space.'}};
function mount({getProject,getRevision,getActive,busy,label,makeId,commit,locale}){
 const box=document.getElementById('region-extract');if(!box)return;
 const node=(tag,parent=box)=>{const x=document.createElement(tag);parent.append(x);return x;};
 const title=node('h3'),oplabel=node('label'),optext=node('span',oplabel),operation=node('select',oplabel),note=node('p'),fieldset=node('fieldset'),legend=node('legend',fieldset),tracks=node('div',fieldset);
 const preview=node('button'),apply=node('button'),cancel=node('button'),status=node('p'),list=node('ol');title.id='region-extract-title';
 for(const b of [preview,apply,cancel])b.type='button';status.setAttribute('role','status');status.setAttribute('aria-live','polite');
 let pending=null,message='',checks=new Map();const lang=()=>locale()==='en-US'?'en':'ko',word=()=>({...words[lang()],...spaceWords[lang()]});
 const modes=[['extract','extract'],['insert-gap','insert'],['remove-gap','remove']];
 for(const [value,key] of modes){const option=node('option',operation);option.value=value;option.textContent=word()[key];}
 operation.addEventListener('change',()=>clear());
 const selected=()=>[...checks].filter(([,x])=>x.checked).map(([k])=>k);
 function show(){const w=word();const mode=operation.value;title.textContent=w.title;optext.textContent=w.operation;for(const [i,[,key]] of modes.entries())operation.options[i].textContent=w[key];note.textContent=mode==='insert-gap'?w.insertNote:mode==='remove-gap'?w.removeNote:w.note;legend.textContent=w.track;preview.textContent=w.preview;apply.textContent=mode==='insert-gap'?w.confirmInsert:mode==='remove-gap'?w.confirmRemove:w.apply;cancel.textContent=w.cancel;status.textContent=w[message]||'';list.replaceChildren();if(pending){status.textContent=pending.plan.start+'–'+pending.plan.end+' ('+pending.plan.length+' '+w.frames+')';for(const change of pending.plan.changes){const li=node('li',list);li.textContent=pending.p.tracks.find(t=>t.id===change.trackId).name+' · '+label(pending.p.clips.find(c=>c.id===change.id))+' · '+change.before.join('–')+' → '+(change.kept.length?change.kept.map(r=>w.remain+' '+r.start+'–'+r.end).join(' / '):w.removed);}}list.hidden=!pending;apply.disabled=!pending||busy();cancel.disabled=!pending;}
 function clear(key=''){pending=null;message=key;show();}
 function refresh(){clear();tracks.replaceChildren();checks=new Map();const p=getProject();for(const t of p.tracks){const l=node('label',tracks),input=node('input',l),span=node('span',l);input.type='checkbox';input.checked=t.id===getActive()&&!t.locked;input.disabled=t.locked===true;span.textContent=t.name;checks.set(t.id,input);input.addEventListener('change',()=>clear());}}
 preview.addEventListener('click',()=>{if(busy())return;const p=getProject(),rev=getRevision(),trackIds=selected(),newIds=Object.fromEntries(trackIds.map(t=>[t,makeId()])),mode=operation.value,result=plan(p,trackIds,newIds,mode);if(result.error){clear(result.error);return;}pending={p,rev,trackIds,newIds,mode,base:JSON.stringify(p),plan:result};message='';show();});
 apply.addEventListener('click',()=>{const s=pending;if(!s||busy()||getProject()!==s.p||getRevision()!==s.rev||operation.value!==s.mode||JSON.stringify(selected())!==JSON.stringify(s.trackIds)||JSON.stringify(s.p)!==s.base){clear('stale');return;}const result=plan(s.p,s.trackIds,s.newIds,s.mode);if(result.error||JSON.stringify(result)!==JSON.stringify(s.plan)){clear('stale');return;}commit(result);clear(s.mode==='insert-gap'?'insertDone':s.mode==='remove-gap'?'removeDone':'done');});
 cancel.addEventListener('click',()=>clear());box.closest('dialog').addEventListener('close',()=>clear());window.addEventListener('cutstudio:language',show);show();return {refresh};
}
const api={plan,mount};if(typeof module==='object')module.exports=api;if(typeof window==='object')window.CutStudioRegionExtract=api;
})();
