/* Internal stereo balance adapter. No project fields, UI or playback wiring. */
(function(root){
  'use strict';
  const ERROR='INVALID_STEREO_BALANCE',GRAPH_ERROR='STEREO_BALANCE_GRAPH_UNAVAILABLE';
  function plan(percent){
    if(!Number.isInteger(percent)||percent< -100||percent>100)throw new RangeError(ERROR);
    // Avoid preserving JavaScript's signed zero as an authored value.
    percent=percent===0?0:percent;
    const leftPercent=100-Math.max(percent,0),rightPercent=100+Math.min(percent,0);
    return Object.freeze({percent,leftPercent,rightPercent,left:leftPercent/100,right:rightPercent/100});
  }
  // The upstream route must be verified stereo already; deliberately use
  // discrete interpretation, not mono upmix or speaker-layout conversion.
  // A broken graph never returns an unbalanced direct destination fallback.
  function connect(ctx,dest,percent,admission){
    const initial=plan(percent);
    if(!admission||typeof admission!=='object'||Array.isArray(admission)||
       Object.keys(admission).sort().join(',')!=='channels,layout'||admission.channels!==2||admission.layout!=='stereo'||
       !ctx||!dest||dest.context!==ctx)throw new TypeError(ERROR);
    const nodes=[];
    let closed=false,left,right;
    const close=()=>{
      if(closed)return;
      closed=true;
      for(const node of [...nodes].reverse())try{node.disconnect();}catch{/* best-effort detach all owned nodes */}
    };
    const make=(fn,...args)=>{
      if(typeof ctx[fn]!=='function')throw new TypeError(GRAPH_ERROR);
      const n=ctx[fn](...args);nodes.push(n);return n;
    };
    const bus=(channels)=>{
      const n=make('createGain');
      n.channelCount=channels;n.channelCountMode='explicit';n.channelInterpretation='discrete';
      n.gain.value=1;
      return n;
    };
    const setBalance=value=>{
      if(closed)throw new Error(GRAPH_ERROR);
      const next=plan(value);
      // Validate before touching either channel; on a node failure tear
      // down the path instead of leaving a half-updated audible graph.
      try{left.gain.value=next.left;right.gain.value=next.right;}
      catch{close();throw new Error(GRAPH_ERROR);}
      return next;
    };
    try{
      const input=bus(2),split=make('createChannelSplitter',2);
      left=bus(1);right=bus(1);
      const merge=make('createChannelMerger',2);
      setBalance(initial.percent);
      input.connect(split);
      split.connect(left,0,0);split.connect(right,1,0);
      left.connect(merge,0,0);right.connect(merge,0,1);
      merge.connect(dest);
      return Object.freeze({input,setBalance,close});
    }catch{
      close();throw new Error(GRAPH_ERROR);
    }
  }
  const api=Object.freeze({plan,connect});
  if(typeof module==='object'&&module.exports)module.exports=api;
  if(root)root.CutStudioStereoBalance=api;
})(typeof window==='object'?window:null);
