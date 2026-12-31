/* CUT-18: build an atomic, half-open edit plan in sequence frame units. */
(() => {
  'use strict';
  const on=(a,b,c,d)=>a<d&&b>c;
  const visual=c=>c.kind!=='audio';
  const timed=c=>c.kind==='audio'||c.kind==='video';
  const frameOf=(n,fps)=>Math.floor(Number(n)*fps+.5+1e-8);
  function splitGeometry(clip,atFrame,fps){
    if(!clip||!Number.isInteger(atFrame)||!Number.isInteger(fps)||fps<1)return null;
    const start=frameOf(clip.start,fps), length=frameOf(clip.duration,fps), end=start+length;
    if(!Number.isInteger(start)||!Number.isInteger(length)||start<0||length<1||!(start<atFrame&&atFrame<end))return null;
    const source=timed(clip)?frameOf(clip.sourceIn,fps):0;
    if(!Number.isInteger(source)||source<0)return null;
    const left=atFrame-start, right=end-atFrame;
    return {atFrame,start,end,leftFrames:left,rightFrames:right,sourceInFrame:source,
      rightSourceInFrame:timed(clip)?source+left:0,fraction:left/length};
  }
  const hasKeys=value=>Array.isArray(value)?value.length>0:value&&typeof value==='object'&&Object.values(value).some(a=>Array.isArray(a)&&a.length);
  function timeDependent(clip){
    return !!clip.stabilization||clip.endX!=null||clip.endY!=null||hasKeys(clip.motionKeys)||hasKeys(clip.transformKeys)||hasKeys(clip.volumeKeys)||hasKeys(clip.maskKeys)||hasKeys(clip.maskFrameEdits)
      ||['fadeIn','fadeOut','audioFadeIn','audioFadeOut'].some(k=>clip[k]>0)
      ||(timed(clip)&&(clip.audioFX?.compressor?.enabled===true||clip.audioFX?.dehum?.enabled===true||clip.audioFX?.deesser?.enabled===true||clip.audioFX?.noiseReduction?.enabled===true||
        (clip.audioFX?.eq?.enabled===true&&clip.audioFX.eq.bands?.some(b=>b.gain))));
  }
  function plan({clips,targetId,mode,start,length,fps,maxFrame,newId}){
    const error=key=>({error:key});
    if(!['insert','overwrite'].includes(mode)||!Number.isInteger(fps)||fps<1||!Number.isInteger(start)||!Number.isInteger(length)
       ||start<0||length<1||start+length>maxFrame||!Array.isArray(clips)||typeof newId!=='function')return error('outside');
    const frame=n=>frameOf(n,fps);
    const end=start+length, byId=new Map(), actions=new Map();
    for(const c of clips){
      const left=frame(c.start), right=left+frame(c.duration);
      byId.set(c.id,{c,left,right});
      let edit={kind:'whole',delta:0};
      if(c.trackId===targetId){
        if(!Number.isInteger(left)||!Number.isInteger(right)||left<0||right<=left||right>maxFrame)return error('outside');
        if(mode==='insert'){
          if(left>=start){
            if(right+length>maxFrame)return error('outside');
            edit={kind:'whole',delta:length};
          }else if(right>start){
            if(right+length>maxFrame)return error('outside');
            edit={kind:'slice',parts:[[left,start,left],[end,right+length,start]]};
          }
        }else if(on(left,right,start,end)){
          const parts=[];
          if(left<start)parts.push([left,start,left]);
          if(right>end)parts.push([end,right,end]);
          edit=parts.length?{kind:'slice',parts}:{kind:'remove'};
        }
        if(c.avPeerId&&(edit.kind!=='whole'||edit.delta))return error('linked');
        if(edit.kind==='slice'&&(c.speedCurve||c.reverseVideo||c.freezeAt!=null||(c.ratePercent??100)!==100))return error('retimed');
        if(edit.kind==='slice'&&(c.transition||c.audioCrossfade))return error('transition');
        if(edit.kind==='slice'&&timeDependent(c))return error('effects');
      }
      actions.set(c.id,edit);
    }
    const coherent=(id,other)=>{
      const a=actions.get(id),b=actions.get(other);
      if(!a||!b)return true;
      return (a.kind==='remove'&&b.kind==='remove')||
        (a.kind==='whole'&&b.kind==='whole'&&a.delta===b.delta);
    };
    for(const {c:leftClip} of byId.values()){
      for(const key of ['transition','audioCrossfade']){
        const other=leftClip[key]?.fromId;
        if(other&&!coherent(leftClip.id,other))return error('transition');
      }
    }
    // The legacy overlap dissolve has no partner ID; preserve its underlying same-track overlap too.
    const target=clips.filter(c=>c.trackId===targetId);
    for(let i=0;i<target.length;i++){
      const clip=target[i], row=byId.get(clip.id);
      if(!visual(clip)||!(clip.fadeIn>0))continue;
      const until=row.left+Math.max(1,frame(clip.fadeIn));
      for(const below of target.slice(0,i)){
        const inner=byId.get(below.id);
        if(visual(below)&&inner.left<row.left&&on(inner.left,inner.right,row.left,until)
           &&!coherent(clip.id,below.id))return error('transition');
      }
    }
    const size=clips.reduce((n,c)=>{const e=actions.get(c.id);return n+(e.kind==='slice'?e.parts.length:e.kind==='remove'?0:1);},1);
    if(size>180)return error('limit');
    const edited=clips.flatMap(c=>{
      const action=actions.get(c.id), row=byId.get(c.id);
      if(action.kind==='remove')return [];
      if(action.kind==='whole')return action.delta?[{...c,start:(row.left+action.delta)/fps}]:[c];
      return action.parts.map(([at,to,from],i)=>({
        ...structuredClone(c), id:i?newId():c.id,
        start:at/fps, duration:(to-at)/fps,
        sourceIn:timed(c)?(frame(c.sourceIn)+from-row.left)/fps:0
      }));
    });
    return {clips:edited, newStart:start, newEnd:end};
  }
  const pointNames=['srcIn','srcOut','seqIn','seqOut'];
  function threePoint(marks,sourceLimit,sequenceLimit){
    if(!marks||!Number.isSafeInteger(sourceLimit)||!Number.isSafeInteger(sequenceLimit)
       ||sourceLimit<1||sequenceLimit<1)return {error:'threeOutside'};
    const missing=pointNames.filter(key=>marks[key]==null);
    if(!missing.length)return {error:'threeAmbiguous'};
    if(missing.length!==1)return {error:'threeMissing'};
    const solved=Object.fromEntries(pointNames.map(key=>[key,marks[key]]));
    for(const key of pointNames)if(key!==missing[0]){
      const value=solved[key];
      if(!Number.isSafeInteger(value))return {error:'threeWhole'};
      if(value<0||value>(key.startsWith('src')?sourceLimit:sequenceLimit))return {error:'threeOutside'};
    }
    const {srcIn,srcOut,seqIn,seqOut}=solved;
    switch(missing[0]){
      case 'srcIn':solved.srcIn=srcOut-(seqOut-seqIn);break;
      case 'srcOut':solved.srcOut=srcIn+(seqOut-seqIn);break;
      case 'seqIn':solved.seqIn=seqOut-(srcOut-srcIn);break;
      case 'seqOut':solved.seqOut=seqIn+(srcOut-srcIn);break;
    }
    const length=solved.srcOut-solved.srcIn;
    if(length<1||solved.seqOut-solved.seqIn<1)return {error:'threeOrder'};
    if(solved.srcIn<0||solved.seqIn<0||solved.srcOut>sourceLimit||solved.seqOut>sequenceLimit)
      return {error:'threeOutside'};
    return {...solved,length,computed:missing[0]};
  }
  // Ordinary timed-source insert/overwrite only. Explicit target selection is
  // independent of the active timeline track, never an implicit fallback.
  function protectedTracks(project,tracks){
    const ids=new Set(),unit=n=>typeof n==='number'&&Number.isFinite(n)&&n>=0&&n<=1;
    const visual=id=>typeof id==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(id)&&
      tracks.get(id)?.type==='visual'&&tracks.get(id)?.role!=='caption';
    for(const key of ['trackAdjustment','trackColorAdjustment']){
      if(!Object.hasOwn(project,key))continue;
      const d=project[key],color=key==='trackColorAdjustment';
      if(!d||typeof d!=='object'||Array.isArray(d)||!(color?[3]:[1,2]).includes(d.version)||
         typeof d.enabled!=='boolean')return null;
      const fields=['version','ownerId','enabled','bounds',d.version===1?'targetId':'targetIds',color?'rgb':'amount'];
      if(color&&Object.hasOwn(d,'includeVideo')){
        if(typeof d.includeVideo!=='boolean')return null;fields.push('includeVideo');
      }
      const special=!color&&d.version===2&&['invert','posterize'].includes(d.operation);
      if(special){
        fields.push('operation');
        if(d.operation==='posterize'){
          fields.push('levels');if(!Number.isInteger(d.levels)||d.levels<2||d.levels>255)return null;
        }
        if(d.amount!==0||!Array.isArray(d.targetIds)||d.targetIds.length!==1||
           !Array.isArray(d.bounds)||d.bounds.length!==4||[...d.bounds].some((x,i)=>x!==[0,0,1,1][i]))return null;
      }
      if(Object.keys(d).length!==fields.length||fields.some(k=>!Object.hasOwn(d,k)))return null;
      if(color){
        if(!Array.isArray(d.rgb)||d.rgb.length!==3||[...d.rgb].some(x=>!Number.isInteger(x)||x< -64||x>64))return null;
      }else if(typeof d.amount!=='number'||!Number.isFinite(d.amount)||d.amount< -.5||d.amount>.5)return null;
      const targets=d.version===1?[d.targetId]:d.targetIds,b=d.bounds;
      if(!Array.isArray(b)||b.length!==4||![...b].every(unit)||b[2]<.01||b[3]<.01||
         b[0]+b[2]>1.000000001||b[1]+b[3]>1.000000001||
         !Array.isArray(targets)||targets.length<1||targets.length>8||new Set(targets).size!==targets.length||
         !visual(d.ownerId)||targets.includes(d.ownerId)||![...targets].every(visual))return null;
      ids.add(d.ownerId);for(const id of targets)ids.add(id);
    }
    for(const c of project.clips){
      if(!c||!tracks.has(c.trackId))return null;
      if(c.trackMatte!=null){
        const m=c.trackMatte;
        if(typeof m!=='object'||Array.isArray(m)||!visual(m.track)||!['alpha','luma'].includes(m.mode))return null;
        ids.add(c.trackId);ids.add(m.track);
      }
      if(c.adjustmentLayer||c.multicamGroup)ids.add(c.trackId);
    }
    return ids;
  }
  function sourceTargets(project,kind){
    if(!['video','audio'].includes(kind)||!Array.isArray(project?.tracks)||
       !Array.isArray(project?.clips)||project.tracks.length>16||project.clips.length>180||
       project.stillWorkingColor!=null)return [];
    const tracks=new Map();
    for(const t of project.tracks){
      if(!t||typeof t.id!=='string'||!t.id||tracks.has(t.id)||typeof t.name!=='string'||
         !['audio','visual'].includes(t.type))return [];
      tracks.set(t.id,t);
    }
    const protectedIds=protectedTracks(project,tracks);if(!protectedIds)return [];
    return project.tracks.filter(t=>!protectedIds.has(t.id)&&!t.role&&!t.psdRaster&&!t.locked&&!t.editOff&&
      t.type===(kind==='audio'?'audio':'visual')).map(t=>({id:t.id,name:t.name}));
  }
  const api=Object.freeze({plan,threePoint,splitGeometry,sourceTargets});
  if(typeof window==='object')window.CutStudioRangeEdit=api;
  if(typeof module==='object')module.exports=api;
})();
