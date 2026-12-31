/* CUT-15: atomic professional trim operations in whole sequence frames. */
(()=>{
 'use strict';
 const MODES=new Set(['roll-in','roll-out','slip','slide']);
 const timed=c=>c.kind==='audio'||c.kind==='video';
 const allowed=c=>timed(c)||c.kind==='image'||c.kind==='text';
 const nearest=(n,fps)=>Math.floor(Number(n)*fps+.5+1e-8);
 const hasKeys=value=>Array.isArray(value)?value.length>0:value&&typeof value==='object'&&Object.values(value).some(a=>Array.isArray(a)&&a.length);
 const dynamic=c=>!!c.stabilization||c.endX!=null||c.endY!=null||hasKeys(c.motionKeys)||hasKeys(c.transformKeys)||hasKeys(c.volumeKeys)||hasKeys(c.maskKeys)||hasKeys(c.maskFrameEdits)
   ||['fadeIn','fadeOut','audioFadeIn','audioFadeOut'].some(k=>c[k]>0)
   ||c.audioFX?.dehum?.enabled===true||c.audioFX?.deesser?.enabled===true||c.audioFX?.noiseReduction?.enabled===true
   ||c.audioFX?.compressor?.enabled===true
   ||c.audioFX?.eq?.enabled===true&&c.audioFX.eq.bands?.some(b=>b.gain);
 // The other half of a linked video and audio pair. Both halves show the same source range,
 // so they are trimmed together. Returns null when they do not match any more.
 function partnerOf(clip,clips,fps){
   const mate=clips.find(c=>c.id===clip.avPeerId);
   return mate?.avPeerId===clip.id&&timed(clip)&&timed(mate)&&mate.kind!==clip.kind&&mate.assetId===clip.assetId
     &&['start','duration','sourceIn'].every(k=>nearest(mate[k],fps)===nearest(clip[k],fps))?mate:null;
 }
 // `grouped` holds the IDs of all clips in clip groups, which keep their shape.
 function plan({clips,tracks,assets,clipId,mode,delta,fps,maxFrame,grouped=[]}){
   const error=reason=>({error:reason});
   if(!MODES.has(mode)||!Number.isSafeInteger(fps)||fps<=0||!Number.isSafeInteger(maxFrame)||maxFrame<=0
      ||!Number.isSafeInteger(delta)||Math.abs(delta)>maxFrame)return error('integer');
   if(delta===0)return error('zero');
   const clip=clips.find(c=>c.id===clipId), track=clip&&tracks.find(t=>t.id===clip.trackId);
   if(!clip||!track)return error('selection');
   if(track.locked)return error('locked');
   if(!allowed(clip)||track.role==='caption')return error('kind');
   if(mode==='slip'&&!timed(clip))return error('timed');
   const geometries=clips.filter(c=>c.trackId===track.id).map(c=>{
     const start=nearest(c.start,fps), length=nearest(c.duration,fps), source=timed(c)?nearest(c.sourceIn,fps):0;
     return {c,start,end:start+length,length,source};
   }).sort((a,b)=>a.start-b.start||a.end-b.end);
   if(geometries.some(row=>!Number.isSafeInteger(row.start)||!Number.isSafeInteger(row.length)||row.start<0||row.length<1||row.end>maxFrame))
     return error('sequence');
   const i=geometries.findIndex(row=>row.c===clip), target=geometries[i];
   const previous=geometries[i-1], next=geometries[i+1];
   const needLeft=mode==='roll-in'||mode==='slide', needRight=mode==='roll-out'||mode==='slide';
   if(needLeft&&(!previous||previous.end!==target.start)||needRight&&(!next||next.start!==target.end))return error('adjacent');
   const group=[...(needLeft?[previous]:[]),target,...(needRight?[next]:[])];
   if(group.some(row=>!allowed(row.c)))return error('kind');
   const ids=new Set(group.map(row=>row.c.id));
   if(group.some(row=>row.c.speedCurve||row.c.reverseVideo||row.c.freezeAt!=null||(row.c.ratePercent??100)!==100))return error('effects');
   const partners=new Map(group.filter(row=>row.c.avPeerId).map(row=>[row,partnerOf(row.c,clips,fps)])),mates=[...partners.values()];
   if(mates.includes(null))return error('link');
   if(mates.some(mate=>tracks.find(t=>t.id===mate.trackId)?.locked))return error('linkLocked');
   for(const mate of mates)ids.add(mate.id);
   if(grouped.some(id=>ids.has(id)))return error('group');
   if(clips.some(c=>['transition','audioCrossfade'].some(k=>c[k]&&(ids.has(c.id)||ids.has(c[k].fromId)))))
     return error('transition');
   if([...group.map(row=>row.c),...mates].some(dynamic))return error('effects');
   const lower=group[0].start, upper=group.at(-1).end;
   if(geometries.some(row=>!ids.has(row.c.id)&&row.start<upper&&row.end>lower))return error('overlap');
   const after=new Map(group.map(row=>[row,{start:row.start,length:row.length,source:row.source}]));
   const trimIn=(row)=>{
     const value=after.get(row);value.start+=delta;value.length-=delta;
     if(timed(row.c))value.source+=delta;
   };
   const trimOut=row=>{after.get(row).length+=delta;};
   if(mode==='slip')after.get(target).source+=delta;
   else if(mode==='roll-in'){trimOut(previous);trimIn(target);}
   else if(mode==='roll-out'){trimOut(target);trimIn(next);}
   else{trimOut(previous);after.get(target).start+=delta;trimIn(next);}
   const byAsset=new Map(assets.map(a=>[a.id,a]));
   const changes=[];
   for(const row of group){
     const {start,length,source}=after.get(row);
     if(start<0||length<1||start+length>maxFrame)return error('sequence');
     if(timed(row.c)){
       const duration=byAsset.get(row.c.assetId)?.duration;
       const available=Math.floor(duration*fps+1e-6);
       if(!Number.isSafeInteger(available)||available<1||!Number.isSafeInteger(source)||source<0||source+length>available)
         return error('source');
     }
     const change={before:{start:row.start,length:row.length,source:row.source},after:{start,length,source},
       patch:{start:start/fps,duration:length/fps,sourceIn:source/fps}},mate=partners.get(row);
     changes.push({id:row.c.id,kind:row.c.kind,...change});
     if(mate)changes.push({id:mate.id,kind:mate.kind,linked:true,...change});
   }
   const changed=new Map(changes.map(change=>[change.id,change.after]));
   const span=c=>changed.get(c.id)??{start:nearest(c.start,fps),length:nearest(c.duration,fps)};
   const overlaps=(a,b)=>a.start<b.start+b.length&&b.start<a.start+a.length;
   if(mates.some(mate=>clips.some(c=>c.id!==mate.id&&c.trackId===mate.trackId&&overlaps(span(c),span(mate)))))return error('linkOverlap');
   return {changes};
 }

 const strings={
   ko:{title:'롤·슬립·슬라이드',select:'먼저 타임라인에서 편집할 클립을 선택하세요.',close:'닫기',mode:'편집 동작',
     'roll-in':'롤: 시작 경계','roll-out':'롤: 끝 경계',slip:'슬립: 소스만 이동',slide:'슬라이드: 두 이웃 트림',
     'roll-in-help':'선택 클립과 앞 클립 사이의 컷을 이동합니다. 두 클립의 전체 길이는 유지됩니다.',
     'roll-out-help':'선택 클립과 뒤 클립 사이의 컷을 이동합니다. 두 클립의 전체 길이는 유지됩니다.',
     'slip-help':'타임라인 위치와 길이는 그대로입니다. 소스의 시작과 끝만 같은 프레임 수만큼 이동합니다.',
     'slide-help':'선택 클립의 길이와 소스는 유지합니다. 클립을 옮기며 양쪽 이웃을 트림합니다.',
     delta:'이동량 (정수 프레임)',apply:'편집 적용',before:'이전',after:'이후',sequence:'시퀀스',source:'소스',
     done:'프레임 편집을 적용했어요. 실행 취소로 되돌릴 수 있습니다.',
     integer:'프로젝트 범위의 정수 프레임을 입력하세요.',zero:'0이 아닌 이동량을 입력하세요.',
     selection:'선택 클립이 바뀌었어요. 도구를 다시 열어 주세요.',locked:'잠긴 트랙은 편집하지 않습니다.',
     kind:'이 클립이나 트랙 유형에서는 지원하지 않습니다.',timed:'슬립은 길이가 있는 영상·오디오만 지원합니다.',
     adjacent:'같은 트랙에 바로 맞닿는 이웃 클립이 필요합니다. 빈칸이나 겹침은 허용하지 않습니다.',
     linked:'링크된 클립도 함께',
     link:'링크된 영상과 오디오의 위치나 길이가 서로 달라서 편집하지 않아요. 링크를 풀거나 다시 링크한 뒤에 사용하세요.',
     linkLocked:'함께 바꿔야 하는 링크된 클립의 트랙이 잠겨 있어요.',
     linkOverlap:'링크된 클립을 함께 바꾸면 그 트랙의 다른 클립과 겹쳐서 편집하지 않아요.',
     group:'그룹에 든 클립은 그룹을 해제한 뒤에 편집하세요.',
     transition:'전환 또는 오디오 크로스페이드가 연결된 클립은 편집하지 않습니다.',
     effects:'페이드·키프레임 또는 시점에 따라 달라지는 효과가 있는 클립은 편집하지 않습니다.',
     overlap:'같은 트랙에 겹친 다른 클립이 있어 편집하지 않습니다.',
     sequence:'시퀀스 끝을 넘거나 1프레임 미만이 됩니다.',source:'선택 방향에 원본 여유 프레임이 부족합니다.'},
   en:{title:'Roll · Slip · Slide',select:'Select a timeline clip first.',close:'Close',mode:'Edit action',
     'roll-in':'Roll: In boundary','roll-out':'Roll: Out boundary',slip:'Slip: move source only',slide:'Slide: trim both neighbors',
     'roll-in-help':'Move the cut between this clip and the previous clip. Their combined length stays the same.',
     'roll-out-help':'Move the cut between this clip and the next clip. Their combined length stays the same.',
     'slip-help':'Keep the timeline position and duration. Move only the source In and Out by the same frame count.',
     'slide-help':'Keep the selected clip’s duration and source. Move it and trim both neighbors.',
     delta:'Offset (whole frames)',apply:'Apply edit',before:'Before',after:'After',sequence:'Sequence',source:'Source',
     done:'Frame edit applied. Undo is available.',
     integer:'Enter a whole frame offset within the project range.',zero:'Enter a nonzero offset.',
     selection:'The selected clip changed. Reopen this tool.',locked:'Locked tracks cannot be edited.',
     kind:'This clip or track type is not supported.',timed:'Slip requires a timed video or audio clip.',
     adjacent:'An adjacent clip at a shared boundary on the same track is required. Gaps and overlaps are not supported.',
     linked:'linked, changed together',
     link:'The linked video and audio no longer match. Unlink them or link them again first.',
     linkLocked:'The track of the linked clip, which has to change as well, is locked.',
     linkOverlap:'The linked clip would overlap another clip on its track.',
     group:'Ungroup the clip before you use this tool.',
     transition:'A transition or audio crossfade is connected to this clip.',
     effects:'Clips with fades, keyframes, or time-dependent effects cannot be edited with this tool.',
     overlap:'Another clip overlaps on the same track.',
     sequence:'The edit would exceed the sequence bounds or leave less than one frame.',
     source:'There are not enough source frames in that direction.'}
 };
 const word=()=>strings[document.documentElement.lang==='en'?'en':'ko'];
 // The sentence for an `error` of plan(), in the language of the page.
 const reason=key=>word()[key]??'';
 const node=(tag,parent,text)=>{
   const n=document.createElement(tag);if(text!=null)n.textContent=text;parent?.append(n);return n;
 };
 function mount({getProject,getSelection,label,stop,apply,notify,maxTime}){
   const launch=document.getElementById('precision-edit');
   if(!launch)return;
   const dialog=node('dialog',document.body);dialog.id='precision-edit-dialog';dialog.setAttribute('aria-labelledby','precision-edit-heading');
   const head=node('header',dialog);head.className='modal-head';
   const title=node('h2',head);title.id='precision-edit-heading';
   const close=node('button',head,'×');close.id='precision-edit-close';close.type='button';
   const form=node('form',dialog);form.id='precision-edit-form';
   const target=node('p',form);target.id='precision-edit-target';
   const row=node('div',form);row.className='precision-edit-row';
   const modeLabel=node('label',row), modeName=node('span',modeLabel), mode=node('select',modeLabel);mode.id='precision-edit-mode';
   const options=new Map();
   for(const key of MODES){const option=node('option',mode);option.value=key;options.set(key,option);}
   const offsetLabel=node('label',row),offsetName=node('span',offsetLabel),offset=node('input',offsetLabel);
   offset.id='precision-edit-offset';offset.type='number';offset.required=true;offset.step='1';
   const note=node('p',form);note.id='precision-edit-note';
   const status=node('p',form);status.id='precision-edit-status';status.setAttribute('role','status');
   const preview=node('div',form);preview.id='precision-edit-preview';
   const actions=node('div',form);actions.className='form-actions';
   const submit=node('button',actions);submit.type='submit';submit.id='precision-edit-apply';submit.className='primary';
   let session=null;
   const syncLabels=()=>{
     const t=word();
     launch.textContent=t.title;launch.title=t.select;title.textContent=t.title;
     close.title=t.close;close.setAttribute('aria-label',t.close);
     modeName.textContent=t.mode;offsetName.textContent=t.delta;submit.textContent=t.apply;
     for(const [key,option] of options)option.textContent=t[key];
     if(dialog.open)refresh();
   };
   const context=()=>{
     const p=getProject(),id=getSelection();
     if(!session||p.id!==session.project||id!==session.clip)return {p,result:{error:'selection'}};
     return {p,result:plan({clips:p.clips,tracks:p.tracks,assets:p.assets,clipId:id,mode:mode.value,delta:offset.valueAsNumber,
       fps:p.fps,maxFrame:maxTime*p.fps,grouped:(p.clipGroups??[]).flatMap(g=>g.members.map(m=>m.clipId))})};
   };
   function refresh(){
     if(!dialog.open)return;
     const t=word(), {p,result}=context();
     const selected=p.clips.find(clip=>clip.id===session?.clip);
     target.textContent=selected?label(selected)+' · '+p.fps+' fps':'';
     note.textContent=t[mode.value+'-help']??'';
     submit.disabled=!!result.error;status.textContent=result.error?t[result.error]:'';
     status.dataset.error=result.error??'';
     preview.replaceChildren();
     if(!result.changes)return;
     const whole=span=>'['+span.start+', '+(span.start+span.length)+')';
     const source=span=>'['+span.source+', '+(span.source+span.length)+')';
     for(const change of result.changes){
       const clip=p.clips.find(c=>c.id===change.id);
       const part=node('section',preview);part.dataset.clipId=change.id;
       node('strong',part,(clip?label(clip):change.id)+(change.linked?' · '+t.linked:''));
       node('div',part,t.sequence+' · '+t.before+' '+whole(change.before)+' → '+t.after+' '+whole(change.after));
       if(['audio','video'].includes(change.kind))
         node('div',part,t.source+' · '+t.before+' '+source(change.before)+' → '+t.after+' '+source(change.after));
     }
   }
   launch.addEventListener('click',()=>{
     if(dialog.open)return;
     const p=getProject(), id=getSelection();
     if(!p.clips.some(c=>c.id===id)){notify('precisionEmpty');return;}
     stop();
     session={project:p.id,clip:id};offset.value='0';offset.min=String(-maxTime*p.fps);offset.max=String(maxTime*p.fps);
     dialog.showModal();syncLabels();offset.focus();
   });
   close.addEventListener('click',()=>dialog.close());
   dialog.addEventListener('close',()=>{session=null;});
   mode.addEventListener('change',refresh);offset.addEventListener('input',refresh);
   form.addEventListener('submit',event=>{
     event.preventDefault();
     const {result}=context();
     if(result.error){refresh();return;}
     apply(result.changes);
     dialog.close();notify('precisionDone');
   });
   window.addEventListener('cutstudio:language',syncLabels);syncLabels();
 }
 const api=Object.freeze({plan,reason,mount});
 if(typeof window==='object')window.CutStudioPrecisionEdit=api;
 if(typeof module==='object')module.exports=api;
})();
