/* CUT-18: build an atomic, half-open edit plan in sequence frame units. */
(() => {
  'use strict';
  const on=(a,b,c,d)=>a<d&&b>c;
  const visual=c=>c.kind!=='audio';
  const timed=c=>c.kind==='audio'||c.kind==='video';
  const hasKeys=value=>Array.isArray(value)?value.length>0:value&&typeof value==='object'&&Object.values(value).some(a=>Array.isArray(a)&&a.length);
  function timeDependent(clip){
    return clip.endX!=null||clip.endY!=null||hasKeys(clip.motionKeys)||hasKeys(clip.transformKeys)||hasKeys(clip.maskKeys)
      ||['fadeIn','fadeOut','audioFadeIn','audioFadeOut'].some(k=>clip[k]>0)
      ||(timed(clip)&&(clip.audioFX?.compressor?.enabled===true||
        (clip.audioFX?.eq?.enabled===true&&clip.audioFX.eq.bands?.some(b=>b.gain))));
  }
  function plan({clips,targetId,mode,start,length,fps,maxFrame,newId}){
    const error=key=>({error:key});
    if(!['insert','overwrite'].includes(mode)||!Number.isInteger(fps)||fps<1||!Number.isInteger(start)||!Number.isInteger(length)
       ||start<0||length<1||start+length>maxFrame||!Array.isArray(clips)||typeof newId!=='function')return error('outside');
    const frame=n=>Math.floor(Number(n)*fps+.5+1e-8);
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
  const api=Object.freeze({plan});
  if(typeof window==='object')window.CutStudioRangeEdit=api;
  if(typeof module==='object')module.exports=api;
})();
