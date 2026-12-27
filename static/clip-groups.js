/* KDL-CUT-03: explicit native persistent selection groups, bounded edit lane. */
(()=>{
 'use strict';
 const KEY='clipGroups',VERSION=2,id=/^[A-Za-z0-9_-]{1,64}$/;
 const ROOT_SPECIAL=['trackGroups','trackAdjustment','trackColorAdjustment','nestedTimeline','schema'];
 const TRACK_SPECIAL=['role','psdRaster'];
 const CLIP_SPECIAL=['angleGroup','multicamGroup','trackMatte','adjustmentLayer','transition','audioCrossfade',
   'linkedSource','stampDocument','fillDocument','regionDocument','brushDocument','vectorDocument'];
 const ordinaryRaw=p=>!ROOT_SPECIAL.some(k=>Object.hasOwn(p,k))&&p.tracks.every(t=>!TRACK_SPECIAL.some(k=>Object.hasOwn(t,k)))&&p.clips.every(c=>!CLIP_SPECIAL.some(k=>Object.hasOwn(c,k)));

 const compare=(a,b)=>a<b?-1:a>b?1:0;
 const deep=o=>JSON.stringify(o,(_k,v)=>v&&typeof v==='object'&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
 const frame=(n,fps)=>typeof n==='number'&&Number.isFinite(n)&&Math.abs(n*fps-Math.round(n*fps))<1e-6?Math.round(n*fps):null;
 const error=(reason)=>({error:reason});
 const FLAT_FORMATS=Object.freeze(['mp4','hevc','prores422','prores4444Alpha','wavPcm24','pngSequence','tiffSequence']);
 const renderSupported=(format,measuring)=>measuring===false&&FLAT_FORMATS.includes(format);
 const groupOf=(p,cid)=>Array.isArray(p.clipGroups)?p.clipGroups.find(g=>g.members.some(m=>m.clipId===cid)):null;
 const selectedIds=(p,cid)=>groupOf(p,cid)?.members.map(m=>m.clipId)??(cid?[cid]:[]);
 const map=(rows)=>new Map(rows.map(c=>[c.id,c]));
 function member(c,anchor,fps){
   const start=frame(c.start,fps),duration=frame(c.duration,fps),source=frame(c.sourceIn,fps);
   if(start===null||duration===null||source===null||start<0||duration<1||start+duration>1800*fps||source<0||source>1800*fps)return null;
   return {clipId:c.id,trackId:c.trackId,kind:c.kind,assetId:c.assetId??null,offsetFrames:start-anchor,durationFrames:duration,sourceInFrame:source,avPeerId:c.avPeerId??null};
 }
 function scope(p,ids,locked=false){
   const clips=map(p.clips),tracks=map(p.tracks),chosen=new Set(ids),fps=p.fps;
   for(const key of ids){
     const c=clips.get(key),t=c&&tracks.get(c.trackId);
     if(!c||!t||!['video','audio','image','text'].includes(c.kind)||!['visual','audio'].includes(t.type)||(t.type==='audio')!==(c.kind==='audio')||
        t.role||t.psdRaster||c.multicamGroup||c.trackMatte||c.adjustmentLayer||p.clips.some(x=>x.trackMatte?.track===t.id))return 'special';
     if(locked&&t.locked)return 'locked';
     if(!member(c,0,fps))return 'geometry';
     if(c.avPeerId){
       const mate=clips.get(c.avPeerId),v=c.kind==='video'?c:mate,a=c.kind==='audio'?c:mate;
       if(!mate||!chosen.has(mate.id)||mate.avPeerId!==c.id||v?.kind!=='video'||a?.kind!=='audio'||v.audioDetached!==true||a.audioFromVideo!==true||
          a.avOriginId!==v.id||typeof v.assetId!=='string'||a.assetId!==v.assetId||
          ['start','duration','sourceIn'].some(k=>frame(v[k],fps)===null||frame(v[k],fps)!==frame(a[k],fps)))return 'link';
     }
     const start=frame(c.start,fps),end=start+frame(c.duration,fps);
     if(p.clips.some(x=>x.id!==c.id&&x.trackId===c.trackId&&(!member(x,0,fps)||frame(x.start,fps)<end&&start<frame(x.start,fps)+frame(x.duration,fps))))return 'overlap';
   }
   if(p.clips.some(c=>c.avPeerId&&chosen.has(c.avPeerId)&&(!chosen.has(c.id)||clips.get(c.avPeerId)?.avPeerId!==c.id)))return 'link';
   if(p.clips.some(c=>['transition','audioCrossfade'].some(k=>c[k]&&(chosen.has(c.id)||chosen.has(c[k].fromId)))))return 'transition';
   return null;
 }
 function valid(p){
   if(!p||!Array.isArray(p.clips)||!Array.isArray(p.tracks)||![24,25,30,50,60].includes(p.fps))return false;
   if(p.version===1)return !Object.hasOwn(p,KEY);
   if(p.version!==VERSION||!Array.isArray(p.clipGroups)||p.clipGroups.length>90||!ordinaryRaw(p))return false;
   const by=map(p.clips),used=new Set();let previous='';
   if(by.size!==p.clips.length||map(p.tracks).size!==p.tracks.length)return false;
   for(const g of p.clipGroups){
     if(!g||Object.keys(g).sort().join(',')!=='id,members'||typeof g.id!=='string'||!id.test(g.id)||g.id<=previous||
        !Array.isArray(g.members)||g.members.length<2||g.members.length>180)return false;
     previous=g.id;const ids=g.members.map(m=>m?.clipId);
     if(ids.some((key,i)=>typeof key!=='string'||!id.test(key)||!by.has(key)||used.has(key)||i&&key<=ids[i-1]))return false;
     for(const key of ids)used.add(key);
     if(scope(p,ids))return false;
     const anchor=Math.min(...ids.map(key=>frame(by.get(key).start,p.fps)));
     if(g.members.some(m=>deep(m)!==deep(member(by.get(m.clipId),anchor,p.fps))))return false;
   }
   return used.size<=180;
 }
 function create(p,ids,newId){
   if(!valid(p)||typeof newId!=='string'||!id.test(newId)||p.clipGroups?.some(g=>g.id===newId)||p.clipGroups?.length>=90||
      !Array.isArray(ids)||ids.length<2||new Set(ids).size!==ids.length)return error('selection');
   if(!ordinaryRaw(p))return error('special');
   const by=map(p.clips),chosen=new Set(ids);
   for(const key of ids){const c=by.get(key);if(!c)return error('selection');if(c.avPeerId)chosen.add(c.avPeerId);}
   const all=[...chosen].sort(compare);
   if(all.some(key=>!by.has(key)||groupOf(p,key)))return error('already');
   const reason=scope(p,all,true);if(reason)return error(reason);
   const anchor=Math.min(...all.map(key=>frame(by.get(key).start,p.fps)));
   const groups=[...(p.clipGroups||[]),{id:newId,members:all.map(key=>member(by.get(key),anchor,p.fps))}].sort((a,b)=>compare(a.id,b.id));
   const next={...p,version:VERSION,clipGroups:groups};
   return valid(next)?{groups,version:VERSION,memberIds:all}:error('invalid');
 }
 function dissolve(p,gid){
   if(!valid(p))return error('invalid');
   const group=p.clipGroups?.find(g=>g.id===gid);if(!group)return error('selection');
   const by=map(p.clips),tracks=map(p.tracks);
   if(group.members.some(m=>tracks.get(by.get(m.clipId).trackId)?.locked))return error('locked');
   const groups=p.clipGroups.filter(g=>g.id!==gid);
   return {groups,version:VERSION,memberIds:group.members.map(m=>m.clipId)};
 }
 function move(p,ids,delta,maxFrame,batch){
   if(!p.clipGroups?.length)return batch({clips:p.clips,tracks:p.tracks,ids,delta,fps:p.fps,maxFrame});
   if(!valid(p)||!Array.isArray(ids)||!ids.length||new Set(ids).size!==ids.length)return error('selection');
   const picked=new Set(ids),expanded=new Set(ids);
   for(const key of ids)for(const m of groupOf(p,key)?.members||[])expanded.add(m.clipId);
   const result=batch({clips:p.clips,tracks:p.tracks,ids:[...expanded],delta,fps:p.fps,maxFrame});
   if(result.error)return result;
   return {changes:result.changes.map(c=>expanded.has(c.id)&&!picked.has(c.id)?{...c,groupAdded:true}:c)};
 }
 function preserved(before,after){
   if(!before.clipGroups)return before.version===after.version&&!after.clipGroups;
   if(!valid(after)||before.version!==after.version||deep(before.clipGroups)!==deep(after.clipGroups))return false;
   const current=map(after.clips),original=map(before.clips);
   return before.clipGroups.every(g=>g.members.every(m=>deep(current.get(m.clipId))===deep(original.get(m.clipId))));
 }
 function applyMetadata(p,result){
   p.version=result.version;
   p.clipGroups=result.groups;
 }
 const words={
   ko:{title:'클립 그룹',close:'닫기',create:'선택 클립 그룹 만들기',dissolve:'선택 그룹 해제',note:'그룹 내 클립은 함께 이동 도구에서만 이동할 수 있어요. 개별 편집·복제·리플은 먼저 그룹을 해제하세요. 마커 파일·FLAC·음량 측정·교환·패키지·MCP는 모든 그룹 해제 후 일반 프로젝트 사본을 저장하세요.',copy:'일반 프로젝트 사본 저장',copied:'그룹 없는 일반 프로젝트 사본을 저장했어요. 프로젝트 열기에서 확인하세요.',copyFailed:'일반 프로젝트 사본을 저장하지 못했어요.',
     select:'새 그룹의 클립 선택',existing:'기존 그룹 선택',member:'그룹 멤버',created:'클립 그룹을 만들었어요.',removed:'클립 그룹을 해제했어요.',stale:'프로젝트가 바뀌었어요. 창을 다시 열어 주세요.',
     selection:'두 개 이상의 서로 다른 클립 또는 기존 그룹을 선택하세요.',already:'이미 다른 그룹에 속한 클립이 있어요.',locked:'잠긴 트랙이 포함돼 있어요.',special:'특수 트랙/클립은 그룹으로 묶을 수 없어요.',overlap:'같은 트랙의 클립과 겹쳐요.',link:'영상·오디오 링크가 일치하지 않아요.',transition:'전환 또는 크로스페이드가 연결돼 있어요.',geometry:'프레임 위치가 올바르지 않아요.',invalid:'클립 그룹이 올바르지 않아요.'},
   en:{title:'Clip groups',close:'Close',create:'Group selected clips',dissolve:'Ungroup selected group',note:'Grouped clips move only through Move multiple clips. Ungroup before individual edits, duplication or ripple. For marker files, FLAC, measurements, interchange, packages or MCP, ungroup all and save an ordinary project copy.',copy:'Save ordinary project copy',copied:'Saved an ordinary ungrouped copy. Find it in Open project.',copyFailed:'Could not save the ordinary project copy.',
     select:'Select clips for a new group',existing:'Select existing group',member:'Group member',created:'Clip group created.',removed:'Clip group dissolved.',stale:'The project changed. Reopen this dialog.',
     selection:'Select at least two distinct clips or an existing group.',already:'A clip already belongs to a group.',locked:'A track is locked.',special:'Special tracks/clips cannot be grouped.',overlap:'Clips overlap on the same track.',link:'Linked video and audio do not match.',transition:'A transition or crossfade is connected.',geometry:'Invalid frame geometry.',invalid:'Invalid clip group.'}
 };
 function mount({getProject,getSelection,getRevision,busy,stop,makeId,label,apply,ordinaryCopy,notify,language}){
   const launch=document.getElementById('clip-groups-open');if(!launch)return;
   const word=()=>words[language()==='en-US'?'en':'ko'];
   const node=(tag,parent,body)=>{const n=document.createElement(tag);if(body!=null)n.textContent=body;parent.append(n);return n;};
   const dialog=node('dialog',document.body);dialog.id='clip-groups-dialog';dialog.setAttribute('aria-labelledby','clip-groups-heading');
   const head=node('header',dialog);head.className='modal-head';const title=node('h2',head);title.id='clip-groups-heading';const close=node('button',head,'×');close.type='button';
   const body=node('div',dialog);body.className='clip-groups-body';const note=node('p',body);
   const field=node('fieldset',body),legend=node('legend',field),rows=node('div',field);rows.className='batch-move-rows';
   const existingLabel=node('label',body),existingText=node('span',existingLabel),existing=node('select',existingLabel);existing.id='clip-groups-existing';
   const status=node('p',body);status.setAttribute('role','status');status.setAttribute('aria-live','polite');status.id='clip-groups-status';
   const preview=node('p',body);preview.id='clip-groups-preview';
   const actions=node('div',body);actions.className='form-actions';
   const copy=node('button',actions);copy.type='button';copy.id='clip-groups-copy-ordinary';
   const remove=node('button',actions);remove.type='button';remove.id='clip-groups-dissolve';
   const add=node('button',actions);add.type='button';add.className='primary';add.id='clip-groups-create';
   let session=null,checks=new Map(),approvedCreate=null,approvedRemove=null,copying=false;
   function context(){
     const p=getProject();if(!session||p!==session.project||getRevision()!==session.revision||busy())return {p,a:error('stale'),r:error('stale')};
     return {p,a:create(p,[...checks].filter(([,b])=>b.checked).map(([key])=>key),session.newId),r:dissolve(p,existing.value)};
   }
   function refresh(){
     if(!dialog.open)return;
     const w=word(),{p,a,r}=context();approvedCreate=a.error?null:deep(a);approvedRemove=r.error?null:deep(r);
     add.disabled=!!a.error||copying;remove.disabled=!!r.error||copying;copy.hidden=p.version!==VERSION||!!p.clipGroups?.length;copy.disabled=copying||a.error==='stale'||!valid(p);
     status.textContent=a.error&&r.error?w[a.error]||w.invalid:'';
     const ids=a.memberIds||r.memberIds||[];preview.textContent=ids.length?w.member+': '+ids.map(key=>label(p.clips.find(c=>c.id===key))).join(' · '):'';
   }
   function relabel(){const w=word();launch.textContent=title.textContent=w.title;close.setAttribute('aria-label',w.close);note.textContent=w.note;legend.textContent=w.select;existingText.textContent=w.existing;add.textContent=w.create;remove.textContent=w.dissolve;copy.textContent=w.copy;refresh();}
   launch.addEventListener('click',()=>{
     if(dialog.open||busy())return;
     stop();const p=getProject();session={project:p,revision:getRevision(),newId:makeId()};checks=new Map();rows.replaceChildren();existing.replaceChildren();
     for(const c of p.clips){const l=node('label',rows),b=node('input',l);b.type='checkbox';b.checked=c.id===getSelection()&&!groupOf(p,c.id);b.disabled=!!groupOf(p,c.id);b.dataset.clipId=c.id;checks.set(c.id,b);node('span',l,label(c)+' · '+Math.round(c.start*p.fps)+'f');b.addEventListener('change',refresh);}
     const empty=node('option',existing,'—');empty.value='';
     for(const [i,g] of (p.clipGroups||[]).entries()){const option=node('option',existing,(i+1)+'. '+g.members.map(m=>label(p.clips.find(c=>c.id===m.clipId))).join(' · '));option.value=g.id;}
     existing.value=groupOf(p,getSelection())?.id||'';dialog.showModal();relabel();existing.focus();
   });
   copy.addEventListener('click',async()=>{
     const {p,a}=context();if(copying||a.error==='stale'||p.version!==VERSION||p.clipGroups?.length||!valid(p))return;
     copying=true;refresh();try{if(!await ordinaryCopy())throw Error();notify(word().copied,false);}catch{notify(word().copyFailed,true);}finally{copying=false;refresh();}
   });
   function finish(kind){if(copying)return;const {a,r}=context(),result=kind==='create'?a:r,approved=kind==='create'?approvedCreate:approvedRemove;
     if(result.error||!approved||deep(result)!==approved||!apply(kind,result)){refresh();return;}
     dialog.close();notify(word()[kind==='create'?'created':'removed'],false);}
   add.addEventListener('click',()=>finish('create'));remove.addEventListener('click',()=>finish('dissolve'));existing.addEventListener('change',refresh);
   close.addEventListener('click',()=>dialog.close());dialog.addEventListener('close',()=>{session=null;approvedCreate=approvedRemove=null;checks=new Map();rows.replaceChildren();existing.replaceChildren();});
   window.addEventListener('cutstudio:language',relabel);relabel();
 }
 const api=Object.freeze({KEY,VERSION,valid,groupOf,selectedIds,create,dissolve,move,preserved,applyMetadata,renderSupported,mount});
 if(typeof window==='object')window.CutStudioClipGroups=api;
 if(typeof module==='object')module.exports=api;
})();
