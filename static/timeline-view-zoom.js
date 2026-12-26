/* Read-only ordinary timeline viewport geometry, independent of editing state. */
(function(root){
  'use strict';
  const MIN=.05,MAX=200,STEP=.01,MAX_TIME=1800,MAX_EXTENT=1805;
  const clamp=(v,lo,hi)=>Math.max(lo,Math.min(hi,v));
  const finite=x=>typeof x==='number'&&Number.isFinite(x);
  const scale=x=>finite(x)&&x>0?clamp(Math.round(x*100)/100,MIN,MAX):null;
  const down=x=>clamp(Math.floor(x*100+1e-8)/100,MIN,MAX);
  const viewOk=v=>v&&finite(v.width)&&finite(v.header)&&v.width>v.header+16&&v.header>=0&&finite(v.scroll)&&v.scroll>=0;
  function projectEnd(p){
    if(!p||!Array.isArray(p.clips)||p.clips.length>180||!Array.isArray(p.markers??[])||(p.markers??[]).length>100)return null;
    let end=0;
    for(const c of p.clips){if(!c||!finite(c.start)||!finite(c.duration)||c.start<0||c.duration<=0||c.start+c.duration>MAX_TIME+1e-6)return null;end=Math.max(end,c.start+c.duration);}
    for(const m of p.markers??[]){if(!m||!finite(m.time)||m.time<0||m.time>MAX_TIME)return null;end=Math.max(end,m.time);}
    for(const k of ['in','out'])if(p.exportRange?.[k]!=null){const v=p.exportRange[k];if(!finite(v)||v<0||v>MAX_TIME)return null;end=Math.max(end,v);}
    return clamp(end,0,MAX_TIME);
  }
  function extent(end,zoom,width,header){
    if(!finite(end)||end<0||end>MAX_TIME||!scale(zoom)||!finite(width)||!finite(header)||width<0||header<0)return 20;
    return clamp(Math.max(20,Math.ceil((end+3)/5)*5,Math.ceil(Math.max(0,width-header)/zoom)),20,MAX_EXTENT);
  }
  function tickSpacing(zoom){
    if(!scale(zoom))return 5;
    if(zoom>=56)return 1;if(zoom>=30)return 2;if(zoom>=16)return 5;
    return [5,10,15,30,60,120,300,600,1200].find(n=>n*zoom>=40)??1200;
  }
  function anchor(v,oldZoom,newZoom,{pointer=null,playhead=null}={}){
    const z=scale(newZoom),old=scale(oldZoom);if(!viewOk(v)||z===null||old===null)return null;
    let time,x;
    if(pointer!==null){if(!finite(pointer)||pointer<v.header||pointer>v.width)return null;x=pointer;time=clamp((v.scroll+x-v.header)/old,0,MAX_TIME);}
    else{if(!finite(playhead)||playhead<0||playhead>MAX_TIME)return null;time=playhead;x=v.header+time*old-v.scroll;
      if(x<v.header||x>v.width)x=v.header+(v.width-v.header)/2;
    }
    // Keep exact logical time, not a rounded visual frame. Browser scroll
    // rounding and unavoidable timeline edges are separate limitations.
    const scroll=v.header+time*z-x;
    const visibleRight=clamp((Math.max(0,scroll)+v.width-v.header)/z,0,MAX_TIME);
    return {zoom:z,time,x,scroll,visibleRight};
  }
  function fit(v,start,end){
    if(!viewOk(v)||!finite(start)||!finite(end)||start<0||end>MAX_TIME||end<=start)return null;
    const available=v.width-v.header,zoom=down((available-12)/(end-start));
    return {zoom,scroll:start*zoom-6,fits:(end-start)*zoom<=available-1e-7};
  }
  function clampScroll(value,scrollWidth,clientWidth){
    if(!finite(value)||!finite(scrollWidth)||!finite(clientWidth)||clientWidth<0||scrollWidth<0)return 0;
    return clamp(value,0,Math.max(0,scrollWidth-clientWidth));
  }
  // One CSS pixel per sequence frame is the minimum sensible pointer
  // precision. Two native 7px trim handles also need a distinct body.
  const overview=(zoom,fps)=>!finite(zoom)||zoom<MIN||zoom>MAX||!finite(fps)||![24,25,30,50,60].includes(fps)||zoom<fps;
  function interaction(zoom,fps,duration){
    if(!finite(duration)||duration<=0||duration>MAX_TIME||!finite(zoom)||zoom<MIN||zoom>MAX)return {width:0,pointer:false,keyboard:false};
    const width=duration*zoom,detail=!overview(zoom,fps);
    return {width,pointer:detail&&width>=24,keyboard:detail&&width>=1-1e-8};
  }
  const api={MIN,MAX,STEP,MAX_TIME,MAX_EXTENT,scale,projectEnd,extent,tickSpacing,anchor,fit,clampScroll,overview,interaction};
  if(typeof module==='object'&&module.exports)module.exports=api;
  if(root)root.CutStudioTimelineViewZoom=api;
})(typeof window==='object'?window:null);
