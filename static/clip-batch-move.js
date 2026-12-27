/* KDL-CUT-01/02: select explicitly and move atomically on existing lanes. */
(()=>{
  'use strict';
  const kinds=new Set(['video','audio','image','text']);
  const own=(o,k)=>Object.hasOwn(o,k);
  const frame=(value,fps)=>{
    if(typeof value!=='number'||!Number.isFinite(value))return null;
    const n=Math.round(value*fps);
    return Number.isSafeInteger(n)&&Math.abs(value*fps-n)<1e-6?n:null;
  };
  const indexed=rows=>{
    if(!Array.isArray(rows))return null;
    const m=new Map();
    for(const row of rows){
      if(!row||typeof row.id!=='string'||!row.id||m.has(row.id))return null;
      m.set(row.id,row);
    }
    return m;
  };
  const intersects=(a,b)=>a.start<b.end&&b.start<a.end;
  function plan({clips,tracks,ids,delta,fps,maxFrame}){
    const error=error=>({error});
    if(![24,25,30,50,60].includes(fps)||!Number.isSafeInteger(maxFrame)||maxFrame<1||
       !Number.isSafeInteger(delta)||delta===0||Math.abs(delta)>maxFrame)return error('offset');
    const byId=indexed(clips),byTrack=indexed(tracks);
    if(!byId||!byTrack||clips.length>180||tracks.length>16||!Array.isArray(ids)||ids.length<2||
       ids.length>clips.length||new Set(ids).size!==ids.length||ids.some(id=>!byId.has(id)))return error('selection');
    const chosen=new Set(ids);
    // Reciprocal native A/V linkage has the same window and source. Add the
    // peer exactly once; don't silently repair broken links.
    for(const c of clips){
      if(!chosen.has(c.id)||!own(c,'avPeerId'))continue;
      const mate=byId.get(c.avPeerId);
      if(!mate||mate.avPeerId!==c.id||mate===c||new Set([c.kind,mate.kind]).size!==2)return error('link');
      const video=c.kind==='video'?c:mate,audio=c.kind==='audio'?c:mate;
      if(video.kind!=='video'||audio.kind!=='audio'||video.audioDetached!==true||audio.audioFromVideo!==true||
         audio.avOriginId!==video.id||typeof video.assetId!=='string'||video.assetId!==audio.assetId||
         ['start','duration','sourceIn'].some(k=>frame(video[k],fps)===null||frame(video[k],fps)!==frame(audio[k],fps)))return error('link');
      chosen.add(mate.id);
    }
    // Reject even an unselected malformed inbound link to this selection.
    if(clips.some(c=>own(c,'avPeerId')&&chosen.has(c.avPeerId)&&(!chosen.has(c.id)||byId.get(c.avPeerId)?.avPeerId!==c.id)))return error('link');
    const rows=[];
    for(const c of clips){
      const track=byTrack.get(c.trackId),start=frame(c.start,fps),length=frame(c.duration,fps);
      if(!track||start===null||length===null||start<0||length<1||start+length>maxFrame)return error('geometry');
      rows.push({c,track,start,end:start+length});
    }
    const selected=rows.filter(r=>chosen.has(r.c.id));
    for(const r of selected){
      const {c,track,start,end}=r;
      if(track.locked)return error('locked');
      if(!kinds.has(c.kind)||!['audio','visual'].includes(track.type)||(track.type==='audio')!==(c.kind==='audio')||
         track.role||track.psdRaster||c.multicamGroup||c.trackMatte||c.adjustmentLayer||
         clips.some(other=>other.trackMatte?.track===track.id))return error('special');
      if(start+delta<0||end+delta>maxFrame)return error('geometry');
    }
    if(clips.some(c=>['transition','audioCrossfade'].some(k=>c[k]&&(chosen.has(c.id)||chosen.has(c[k].fromId)))))return error('transition');
    // Strict no existing or new same-lane overlap. Selected clips are
    // moved together: their old locations aren't destination obstacles.
    for(const r of selected){
      const after={start:r.start+delta,end:r.end+delta};
      for(const q of rows){
        if(q===r||q.track.id!==r.track.id)continue;
        if(intersects(r,q)||(!chosen.has(q.c.id)&&intersects(after,q)))return error('overlap');
      }
    }
    return {changes:selected.map(r=>({id:r.c.id,trackId:r.track.id,beforeFrame:r.start,
      afterFrame:r.start+delta,start:(r.start+delta)/fps,linkedAdded:!ids.includes(r.c.id)}))};
  }
  const words={
    ko:{title:'여러 클립 이동',close:'닫기',note:'두 개 이상 또는 그룹 멤버 하나를 선택하고 이동할 정수 프레임을 입력하세요. 영상·오디오 링크는 함께 이동합니다. 트랙·길이·소스는 그대로이며, 하나라도 실패하면 아무 클립도 이동하지 않습니다.',
      select:'이동할 클립',offset:'이동량 (정수 프레임, 음수 = 왼쪽)',apply:'모두 이동',before:'이전',after:'이후',added:'링크로 자동 포함',groupAdded:'그룹으로 자동 포함',
      empty:'두 개 이상의 클립이 필요해요.',stale:'프로젝트가 바뀌었어요. 창을 닫고 다시 열어 주세요.',done:'선택한 클립을 함께 이동했어요. 한 번에 실행 취소할 수 있어요.',
      selection:'서로 다른 클립 두 개 이상을 선택하세요.',locked:'잠긴 트랙의 클립이 포함되어 있어요.',geometry:'클립이 프레임 경계에 맞지 않거나 시퀀스 범위를 벗어나요.',
      offsetError:'0이 아닌 정수 프레임을 입력하세요.',link:'영상·오디오 링크가 일치하지 않아요.',special:'캡션·PSD·멀티캠·마스크 합성 등 특수 트랙/클립은 아직 지원하지 않아요.',
      transition:'전환 또는 크로스페이드가 연결된 클립은 이동하지 않아요.',overlap:'같은 트랙의 클립과 겹쳐 이동하지 않았어요.'},
    en:{title:'Move multiple clips',close:'Close',note:'Select at least two clips or one group member and enter a whole-frame offset. Linked video and audio move together. Tracks, durations and sources stay unchanged; if any clip fails, nothing moves.',
      select:'Clips to move',offset:'Offset (whole frames, negative = left)',apply:'Move all',before:'Before',after:'After',added:'Linked peer included',groupAdded:'Group member included',
      empty:'At least two clips are required.',stale:'The project changed. Close and reopen this dialog.',done:'Selected clips moved together. One Undo reverses the move.',
      selection:'Select at least two distinct clips.',locked:'A clip is on a locked track.',geometry:'Clip timing is off-frame or exceeds the sequence bounds.',
      offsetError:'Enter a nonzero whole-frame offset.',link:'Linked video and audio do not match.',special:'Special tracks/clips such as captions, PSD, multicam or track mattes are not supported yet.',
      transition:'Clips connected by a transition or crossfade cannot be moved.',overlap:'A clip overlaps another on the same track. Nothing moved.'}
  };
  function mount({getProject,getSelection,getRevision,label,stop,busy,apply,notify,maxTime,language,planSelection=null}){
    const launch=document.getElementById('clip-batch-move');
    if(!launch)return;
    const text=()=>words[language()==='en-US'?'en':'ko'];
    const node=(tag,parent,body)=>{
      const n=document.createElement(tag);if(body!=null)n.textContent=body;parent.append(n);return n;
    };
    const dialog=node('dialog',document.body);dialog.id='clip-batch-move-dialog';dialog.setAttribute('aria-labelledby','clip-batch-move-heading');
    const head=node('header',dialog);head.className='modal-head';
    const title=node('h2',head);title.id='clip-batch-move-heading';
    const close=node('button',head,'×');close.type='button';
    const form=node('form',dialog);
    const note=node('p',form);
    const list=node('fieldset',form);list.id='clip-batch-move-list';
    const legend=node('legend',list);
    const rows=node('div',list);rows.className='batch-move-rows';
    const offsetLabel=node('label',form),offsetText=node('span',offsetLabel);
    const offset=node('input',offsetLabel);offset.id='clip-batch-move-offset';offset.type='number';offset.step='1';offset.required=true;
    const status=node('p',form);status.setAttribute('role','status');status.setAttribute('aria-live','polite');status.id='clip-batch-move-status';
    const preview=node('div',form);preview.id='clip-batch-move-preview';
    const actions=node('div',form);actions.className='form-actions';
    const confirm=node('button',actions);confirm.type='submit';confirm.className='primary';confirm.id='clip-batch-move-apply';
    let session=null,previewPlan=null,checks=new Map();
    const context=()=>{
      const p=getProject();
      if(!session||p!==session.project||getRevision()!==session.revision||busy())return {p,result:{error:'stale'}};
      const ids=[...checks].filter(([,box])=>box.checked).map(([id])=>id);
      const args={clips:p.clips,tracks:p.tracks,ids,delta:offset.valueAsNumber,fps:p.fps,maxFrame:maxTime*p.fps};
      return {p,result:planSelection?planSelection(p,ids,args.delta,args.maxFrame):plan(args)};
    };
    function refresh(){
      if(!dialog.open)return;
      const w=text(),{p,result}=context();
      previewPlan=result.error?null:JSON.stringify(result);
      confirm.disabled=!!result.error;
      status.textContent=result.error?(w[result.error==='offset'?'offsetError':result.error]||w.stale):'';
      preview.replaceChildren();
      for(const change of result.changes||[]){
        const c=p.clips.find(c=>c.id===change.id),part=node('section',preview);
        node('strong',part,label(c)+' · '+(p.tracks.find(t=>t.id===c.trackId)?.name||''));
        node('div',part,w.before+' '+change.beforeFrame+' → '+w.after+' '+change.afterFrame+(change.groupAdded?' · '+w.groupAdded:change.linkedAdded?' · '+w.added:''));
      }
    }
    function relabel(){
      const w=text();launch.textContent=w.title;title.textContent=w.title;close.setAttribute('aria-label',w.close);
      note.textContent=w.note;legend.textContent=w.select;offsetText.textContent=w.offset;confirm.textContent=w.apply;
      refresh();
    }
    launch.addEventListener('click',()=>{
      if(dialog.open||busy())return;
      const p=getProject();
      if(p.clips.length<2){notify(text().empty,true);return;}
      stop();session={project:p,revision:getRevision()};checks=new Map();rows.replaceChildren();
      for(const [i,c] of p.clips.entries()){
        const field=node('label',rows),box=node('input',field);box.type='checkbox';box.checked=c.id===getSelection();
        box.dataset.clipId=c.id;checks.set(c.id,box);
        node('span',field,(i+1)+'. '+label(c)+' · '+(p.tracks.find(t=>t.id===c.trackId)?.name||'')+' · '+Math.round(c.start*p.fps)+'f');
        box.addEventListener('change',refresh);
      }
      offset.value='0';offset.min=String(-maxTime*p.fps);offset.max=String(maxTime*p.fps);
      dialog.showModal();relabel();checks.values().next().value.focus();
    });
    close.addEventListener('click',()=>dialog.close());
    dialog.addEventListener('close',()=>{session=null;previewPlan=null;checks=new Map();rows.replaceChildren();preview.replaceChildren();});
    offset.addEventListener('input',refresh);
    form.addEventListener('submit',event=>{
      event.preventDefault();
      const {result}=context();
      if(result.error||!previewPlan||JSON.stringify(result)!==previewPlan){refresh();return;}
      if(!apply(result.changes)){refresh();return;}
      dialog.close();notify(text().done,false);
    });
    window.addEventListener('cutstudio:language',relabel);relabel();
  }
  const api=Object.freeze({plan,mount});
  if(typeof window==='object')window.CutStudioClipBatchMove=api;
  if(typeof module==='object')module.exports=api;
})();
