/* CUT-20: one video/one extracted audio clip, synchronized in timeline frame units. */
(() => {
  'use strict';
  const f=(seconds,fps)=>Math.floor(Number(seconds)*fps+.5+1e-8);
  const pair= (clip,clips)=>clip?.avPeerId?clips.find(x=>x.id===clip.avPeerId&&x.avPeerId===clip.id):null;
  const overlap=(clip,start,clips,fps)=>{
    const end=start+f(clip.duration,fps);
    return clips.some(x=>x.trackId===clip.trackId&&x.id!==clip.id
      &&f(x.start,fps)<end&&f(x.start,fps)+f(x.duration,fps)>start);
  };
  function compatible(video,audio,fps){
    return video?.kind==='video'&&video.audioDetached===true&&audio?.kind==='audio'&&audio.audioFromVideo===true
      &&audio.avOriginId===video.id&&audio.assetId===video.assetId
      &&!video.reverseVideo&&!video.speedCurve&&video.freezeAt==null&&(video.ratePercent??100)===100&&(audio.ratePercent??100)===100
      &&f(audio.duration,fps)===f(video.duration,fps)&&f(audio.sourceIn,fps)===f(video.sourceIn,fps);
  }
  function prelink(video,audio,clips,tracks,fps,maxFrame){
    if(!compatible(video,audio,fps)||video.avPeerId||audio.avPeerId)return 'window';
    if([video,audio].some(c=>tracks.find(t=>t.id===c.trackId)?.locked))return 'locked';
    const at=f(video.start,fps);
    if(at<0||at+f(audio.duration,fps)>maxFrame)return 'outside';
    if(at!==f(audio.start,fps)&&(overlap(audio,f(audio.start,fps),clips,fps)||overlap(audio,at,clips,fps)))return 'overlap';
    return null;
  }
  function movement(clip,mate,at,clips,tracks,fps,maxFrame){
    if(!mate||mate.id!==clip.avPeerId||mate.avPeerId!==clip.id)return 'window';
    if([clip,mate].some(c=>tracks.find(t=>t.id===c.trackId)?.locked))return 'locked';
    if(!Number.isInteger(at)||at<0||[clip,mate].some(c=>at+f(c.duration,fps)>maxFrame))return 'outside';
    if([clip,mate].some(c=>at!==f(c.start,fps)&&(overlap(c,f(c.start,fps),clips,fps)||overlap(c,at,clips,fps))))return 'overlap';
    return null;
  }
  const api=Object.freeze({pair,compatible,prelink,movement});
  if(typeof window==='object')window.CutStudioAVLink=api;
  if(typeof module==='object')module.exports=api;
})();
