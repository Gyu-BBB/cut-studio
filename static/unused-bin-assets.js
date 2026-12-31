/* Explicit project-registration cleanup; never delete media files. */
(()=>{
'use strict';
const ROOT=new Set('version id name width height fps tracks assets clips markers exportRange mediaBin projectMetadata projectNotes binEffects masterEffects'.split(' '));
const TRACK=new Set('id name type muted locked syncRipple audioGainDb audioSolo editOff insertTarget trackEffects'.split(' '));
const CLIP=new Set('id trackId kind assetId start duration sourceIn x y scale opacity rotation volume brightness cropLeft cropRight cropTop cropBottom maskShape maskX maskY maskWidth maskHeight maskFeather maskInvert contrast saturation fadeIn fadeOut audioFadeIn audioFadeOut endX endY text fontSize fontFamily textAlign lineSpacing color audioDetached audioFromVideo avOriginId avPeerId'.split(' '));
const ASSET=new Set('id name type duration width height hasAudio url previewUrl proxyUrl sourceMetadata sourceTechnical sourceColor'.split(' '));
const err=error=>({error});
const object=v=>v&&typeof v==='object'&&!Array.isArray(v);
const known=(v,k)=>object(v)&&Object.keys(v).every(x=>k.has(x));
const id=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(v);
// Tags and saved subclips of the bin do not block the cleanup, and media with a saved subclip stays.
for(const key of ['binMetadata','binSubclips'])ROOT.add(key);
const scalar=v=>v===null||['string','boolean'].includes(typeof v)||typeof v==='number'&&Number.isFinite(v);
function scan(p){
  if(!known(p,ROOT)||p.version!==1||!id(p.id)||!Array.isArray(p.assets)||p.assets.length>500||!Array.isArray(p.clips)||p.clips.length>180||!Array.isArray(p.tracks)||p.tracks.length<1||p.tracks.length>16)return err('scope');
  const assets=new Map(),tracks=new Map(),clips=new Set(),used=new Set();
  for(const a of p.assets){
    if(!known(a,ASSET)||!id(a.id)||assets.has(a.id)||typeof a.name!=='string'||a.name.length>100||!['image','video','audio'].includes(a.type)||a.url!=='/media/'+a.id||
       Object.hasOwn(a,'previewUrl')&&a.previewUrl!=='/preview/'+a.id||Object.hasOwn(a,'proxyUrl')&&a.proxyUrl!=='/proxy/'+a.id)return err('scope');
    assets.set(a.id,a);
  }
  for(const t of p.tracks){if(!known(t,TRACK)||!id(t.id)||tracks.has(t.id)||!['visual','audio'].includes(t.type)||!Object.entries(t).every(([k,v])=>k==='trackEffects'||scalar(v)))return err('scope');tracks.set(t.id,t);}
  for(const c of p.clips){
    if(!known(c,CLIP)||!Object.values(c).every(scalar)||!id(c.id)||clips.has(c.id)||!tracks.has(c.trackId))return err('scope');
    clips.add(c.id);
    if(c.kind==='text'){if(Object.hasOwn(c,'assetId')||['avPeerId','avOriginId','audioDetached','audioFromVideo'].some(k=>Object.hasOwn(c,k)))return err('scope');}
    else{if(!['image','video','audio'].includes(c.kind)||!assets.has(c.assetId))return err('scope');used.add(c.assetId);}
  }
  if(Array.isArray(p.binSubclips))for(const row of p.binSubclips)if(assets.has(row?.assetId))used.add(row.assetId);
  // The effects of a source, a track or the programme can name media as a matte.
  const look=v=>{if(typeof v==='string'){if(assets.has(v))used.add(v);}else if(v&&typeof v==='object')Object.values(v).forEach(look);};
  look(Object.values(p.binEffects??{}));look(p.tracks.map(t=>t.trackEffects));look(p.masterEffects);
  // Bin assignments are the only removed secondary references. Preserve
  // every folder and all other assignments; no dangling/unknown entries.
  let bin=null;
  if(Object.hasOwn(p,'mediaBin')){
    bin=p.mediaBin;if(!object(bin)||Object.keys(bin).length!==2||!Array.isArray(bin.folders)||bin.folders.length>40||!object(bin.assignments))return err('scope');
    const folders=new Set();
    for(const f of bin.folders){if(!object(f)||Object.keys(f).length!==2||!id(f.id)||typeof f.name!=='string'||folders.has(f.id))return err('scope');folders.add(f.id);}
    if(Object.entries(bin.assignments).some(([aid,fid])=>!assets.has(aid)||!folders.has(fid)))return err('scope');
  }
  return {rows:p.assets.filter(a=>!used.has(a.id)).map(a=>({id:a.id,name:a.name})),used:used.size,total:assets.size,bin};
}
function plan(p,selected){
  const found=scan(p);if(found.error)return found;
  if(!Array.isArray(selected)||!selected.length||selected.length>found.rows.length||new Set(selected).size!==selected.length||selected.some(i=>!id(i)||!found.rows.some(a=>a.id===i)))return err('selection');
  const removed=new Set(selected);
  const result={assets:p.assets.filter(a=>!removed.has(a.id)),removed:found.rows.filter(a=>removed.has(a.id))};
  if(found.bin)result.mediaBin={folders:found.bin.folders,assignments:Object.fromEntries(Object.entries(found.bin.assignments).filter(([aid])=>!removed.has(aid)))};
  return result;
}
// Projects beyond the plain scope above: an asset is unused when no clip and no feature names it.
const usage=()=>typeof module==='object'?require('./asset-usage.js'):window.CutStudioAssetUsage;
function survey(p){
  const plain=scan(p);if(!plain.error)return plain;
  if(!object(p)||!Array.isArray(p.assets)||!Array.isArray(p.clips)||!p.assets.every(a=>object(a)&&id(a.id)&&typeof a.name==='string')||
     new Set(p.assets.map(a=>a.id)).size!==p.assets.length||p.clips.some(c=>c?.assetId&&!p.assets.some(a=>a.id===c.assetId)))return err('scope');
  const names=usage().references(p),rows=p.assets.filter(a=>!names.get(a.id).size).map(a=>({id:a.id,name:a.name}));
  return {rows,used:p.assets.length-rows.length,total:p.assets.length};
}
// Bin data about a removed asset: an entry stored under its ID, or a row that names it.
function without(value,removed){
  if(Array.isArray(value))return value.filter(v=>!(object(v)&&removed.has(v.assetId))&&!removed.has(v)).map(v=>without(v,removed));
  if(object(value))return Object.fromEntries(Object.entries(value).filter(([k])=>!removed.has(k)).map(([k,v])=>[k,without(v,removed)]));
  return value;
}
// The root fields after the removal, and the rows that go. Nothing outside the bin can change.
function removal(p,selected){
  const plain=plan(p,selected);
  if(!plain.error){const {removed,...fields}=plain;return {fields,removed};}
  const found=survey(p);if(found.error)return found;
  const known=new Set(found.rows.map(r=>r.id)),removed=new Set(selected);
  if(!Array.isArray(selected)||!selected.length||removed.size!==selected.length||selected.some(i=>!known.has(i)))return err('selection');
  const fields={assets:p.assets.filter(a=>!removed.has(a.id))};
  for(const [key,value] of Object.entries(p))if(/^(?:mediaBin|bin[A-Z])/.test(key))fields[key]=without(value,removed);
  return {fields,removed:found.rows.filter(r=>removed.has(r.id))};
}
function mount({getProject,getRevision,busy,locale,commit}){
  const button=document.getElementById('unused-bin-assets-open');
  if(!button)return;
  button.setAttribute('aria-haspopup','dialog');
  const dialog=document.createElement('dialog');document.body.append(dialog);
  const add=(tag,parent=dialog)=>{const n=document.createElement(tag);parent.append(n);return n;};
  const title=add('h2'),hint=add('p'),count=add('output'),list=add('fieldset'),legend=add('legend',list),all=add('button',list),rows=add('div',list),status=add('p'),preview=add('button'),apply=add('button'),cancel=add('button');
  title.id='unused-bin-assets-title';dialog.setAttribute('aria-labelledby',title.id);status.setAttribute('role','status');count.setAttribute('aria-live','polite');
  for(const b of [all,preview,apply,cancel])b.type='button';
  let session=null,approved=null;
  const words={ko:{title:'미사용 미디어 등록 제거',hint:'이 프로젝트의 등록만 제거합니다. 원본과 프록시 파일은 삭제하지 않아요.',count:(u,n)=>'사용 '+u+'개 / 미사용 '+n+'개',select:'제거할 미사용 미디어',all:'모두 선택',kinds:{video:'영상',audio:'오디오',image:'이미지'},preview:'선택 확인',apply:'선택 등록 제거',cancel:'닫기',scope:'이 프로젝트의 미사용 미디어 참조를 안전하게 확인할 수 없어요.',busy:'재생, 소스 미리보기 또는 진행 중인 작업을 먼저 닫아주세요.',stale:'프로젝트나 선택이 바뀌었어요. 다시 열어 확인하세요.',selection:'제거할 미사용 미디어를 선택하세요.',ready:n=>n+'개 등록 제거를 확인하세요.'},
    en:{title:'Remove unused media registrations',hint:'Removes registrations only from this project. Original and proxy files are not deleted.',count:(u,n)=>u+' used / '+n+' unused',select:'Unused media to remove',all:'Select all',kinds:{video:'video',audio:'audio',image:'image'},preview:'Review selection',apply:'Remove selected registrations',cancel:'Close',scope:'Cannot safely verify unused references for this project.',busy:'Close source preview or finish playback and pending work first.',stale:'Project or selection changed. Reopen and review.',selection:'Choose unused media to remove.',ready:n=>'Confirm removal of '+n+' registrations.'}};
  const w=()=>words[locale()==='en-US'?'en':'ko'];
  function localize(){const t=w();button.textContent=t.title;title.textContent=t.title;hint.textContent=t.hint;legend.textContent=t.select;all.textContent=t.all;preview.textContent=t.preview;apply.textContent=t.apply;cancel.textContent=t.cancel;}
  function current(){return session&&getProject()===session.p&&getRevision()===session.rev&&!busy()&&JSON.stringify(session.p)===session.snapshot;}
  function clear(key){approved=null;apply.disabled=true;status.textContent=w()[key]||'';}
  function chosen(){return [...rows.querySelectorAll('input:checked')].map(n=>n.value);}
  button.addEventListener('click',()=>{
    if(dialog.open)return;localize();rows.replaceChildren();count.textContent='';session=null;clear('');preview.disabled=true;
    if(busy()){clear('busy');dialog.showModal();return;}
    const p=getProject(),s=survey(p),assets=new Map(p.assets.map(a=>[a.id,a]));
    if(s.error){clear('scope');dialog.showModal();return;}
    session={p,rev:getRevision(),snapshot:JSON.stringify(p)};
    count.textContent=w().count(s.used,s.rows.length);
    for(const r of s.rows){const label=add('label',rows),box=add('input',label),text=add('span',label);box.type='checkbox';box.value=r.id;text.textContent=r.name+' · '+w().kinds[assets.get(r.id).type]+(assets.get(r.id).type==='image'?'':' · '+assets.get(r.id).duration.toFixed(1)+'s');box.addEventListener('change',()=>clear(''));}
    preview.disabled=all.disabled=!s.rows.length;dialog.showModal();
  });
  all.addEventListener('click',()=>{for(const box of rows.querySelectorAll('input'))box.checked=true;clear('');});
  preview.addEventListener('click',()=>{if(!current()){clear('stale');return;}const ids=chosen(),result=removal(session.p,ids);if(result.error){clear(result.error);return;}approved={ids,rows:JSON.stringify(result.removed)};status.textContent=w().ready(ids.length);apply.disabled=false;});
  apply.addEventListener('click',()=>{if(!current()||!approved||JSON.stringify(chosen())!==JSON.stringify(approved.ids)){clear('stale');return;}const result=removal(session.p,approved.ids);if(result.error||JSON.stringify(result.removed)!==approved.rows){clear('stale');return;}commit(result);dialog.close();});
  cancel.addEventListener('click',()=>dialog.close());
  dialog.addEventListener('close',()=>{session=null;clear('');});
  window.addEventListener('cutstudio:language',()=>{localize();if(dialog.open)dialog.close();});localize();
}
const api={scan,plan,survey,removal,mount};if(typeof module==='object')module.exports=api;if(typeof window==='object')window.CutStudioUnusedBinAssets=api;
})();
