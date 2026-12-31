// Match frame: from a timeline clip to the exact frame of its source, and from a source
// frame to every place on the timeline that shows it. Works for all speeds, linked clips
// and groups. Source frames are counted in the project frame rate, like the source monitor.
(() => {
  'use strict';
  const testing=typeof module==='object'&&module.exports;
  const {toFrames}=testing?require('./region-extract.js'):window.CutStudioRegionExtract;
  const timed=c=>c.kind==='video'||c.kind==='audio';
  const fromSource=c=>timed(c)||c.kind==='image';
  const covers=(clip,frame,fps)=>toFrames(clip.start,fps)<=frame&&frame<toFrames(clip.start,fps)+toFrames(clip.duration,fps);

  // Source frame that a clip shows `offset` frames after its start.
  function shownAt(retime,clip,offset,fps){
    return Math.floor(retime.time(clip,(toFrames(clip.start,fps)+offset)/fps,fps,true)*fps+1e-6);
  }
  // Source frame of a clip at a timeline frame; null outside the clip and for stills.
  function sourceFrame(retime,clip,frame,fps){
    return timed(clip)&&covers(clip,frame,fps)?shownAt(retime,clip,frame-toFrames(clip.start,fps),fps):null;
  }
  // Timeline frames of a clip that show a source frame: {first,last,exact} or null.
  // Every clip runs through its source in one direction, so halving finds the place.
  // Fast clips skip source frames; then the frame shown just before it is returned.
  function framesShowing(retime,clip,source,fps){
    const start=toFrames(clip.start,fps),length=toFrames(clip.duration,fps);
    if(clip.kind==='image')return {first:start,last:start+length-1,exact:true};
    const value=offset=>shownAt(retime,clip,offset,fps),sign=value(0)<=value(length-1)?1:-1;
    const reaches=target=>{
      let low=0,high=length;
      while(low<high){const middle=(low+high)>>1;if(sign*value(middle)>=target)high=middle;else low=middle+1;}
      return low;
    };
    const first=reaches(sign*source),next=reaches(sign*source+1);
    if(next>first)return {first:start+first,last:start+next-1,exact:true};
    if(first===0||first===length&&sign*source>=sign*value(length))return null;
    return {first:start+first-1,last:start+first-1,exact:false};
  }
  function timelineMatches(p,retime,assetId,source){
    const order=new Map(p.tracks.map((t,i)=>[t.id,i]));
    return p.clips.filter(c=>c.assetId===assetId&&fromSource(c)).flatMap(clip=>{
      const place=framesShowing(retime,clip,source,p.fps);
      return place?[{clip,...place}]:[];
    }).sort((a,b)=>a.first-b.first||order.get(a.clip.trackId)-order.get(b.clip.trackId));
  }
  // Clips with a source at a timeline frame, the topmost picture first. A linked pair
  // shows one source frame, so it counts once.
  function candidates(p,retime,frame){
    const order=new Map(p.tracks.map((t,i)=>[t.id,t.type==='audio'?i-p.tracks.length:i])),rows=new Map();
    const under=p.clips.filter(c=>fromSource(c)&&covers(c,frame,p.fps)).sort((a,b)=>order.get(b.trackId)-order.get(a.trackId));
    for(const clip of under){
      const source=sourceFrame(retime,clip,frame,p.fps),key=clip.assetId+':'+source;
      if(!rows.has(key))rows.set(key,{clip,source});
    }
    return [...rows.values()];
  }
  const api=Object.freeze({sourceFrame,framesShowing,timelineMatches,candidates});
  if(testing){module.exports=api;return;}

  const F=window.CutStudioFeatures,ui=F.ui,retime=window.CutStudioRetime;
  // The older row lists only ordinary 1× clips. The finder below covers those as well.
  ui.style('match-frame',`
#source-match-row{display:none!important}
.match-uses{display:grid;gap:6px;margin:0;padding:0;list-style:none;max-height:26vh;overflow:auto}
.match-uses li{display:flex;align-items:center;gap:8px;padding:6px 8px;border:1px solid #343742;border-radius:7px;background:#191b22;font-size:12px}
.match-uses li>span{flex:1;min-width:0;overflow-wrap:anywhere}
#source-match-frame{display:grid;gap:6px}
#source-match-frame p{margin:0;font-size:12px;color:var(--muted)}
#source-match-frame button{justify-self:start}
`);
  F.register('match-frame',host=>{
    const t=host.text;
    const trackName=clip=>host.project.tracks.find(x=>x.id===clip.trackId).name;
    const at=frame=>host.timecode(frame/host.project.fps)+' ('+t(frame+'프레임','frame '+frame)+')';
    function speedText(clip){
      if(clip.freezeAt!=null)return t('정지 프레임','freeze frame');
      if(clip.reverseVideo)return t('역재생','reversed');
      if(clip.speedCurve)return t('속도 곡선','speed curve');
      return (clip.ratePercent??100)===100?'':(clip.ratePercent/100)+t('배속','× speed');
    }
    const place=clip=>[trackName(clip),host.label(clip),speedText(clip)].filter(Boolean).join(' · ');
    function list(rows,textOf,actionText,run){
      const root=ui.node('ul','match-uses');
      for(const row of rows){
        const item=ui.node('li'),button=ui.button(actionText,()=>run(row));
        button.className='feature-button';button.setAttribute('aria-label',actionText+' · '+textOf(row));
        item.append(ui.node('span',null,textOf(row)),button);root.append(item);
      }
      return root;
    }

    // ---- Timeline to source --------------------------------------------------------
    let waiting=[];
    const chooser=ui.dialog({id:'match-frame',ko:'원본에서 찾기',en:'Match frame',build(body){
      body.append(ui.node('p',null,t('재생 위치에 겹친 클립이 있어요. 원본을 볼 클립을 고르세요.','Several clips are under the playhead. Choose the one whose source to show.')),
        list(waiting,({clip,source})=>place(clip)+(source===null?'':' · '+t('원본 ','source ')+at(source)),t('원본 보기','Show source'),row=>{chooser.close();reveal(row.clip.id,host.frameCount(host.playhead));}));
    }});
    // Opens the source monitor on the frame that the clip shows, with the In point there.
    function reveal(clipId,frame){
      const p=host.project,clip=p.clips.find(c=>c.id===clipId);
      if(!clip||!fromSource(clip))return false;
      const source=sourceFrame(retime,clip,frame,p.fps);
      host.openSource(clip.assetId);
      const session=host.sourceSession;
      if(session?.asset.id!==clip.assetId)return false;
      if(source===null){info.textContent=place(clip);return true;}
      const seek=()=>{if(host.sourceSession===session)session.node.currentTime=(source+.25)/p.fps;};
      if(session.node.readyState>0)seek();else session.node.addEventListener('loadedmetadata',seek,{once:true});
      const start=host.$('source-in-frame');start.value=source;start.dispatchEvent(new Event('input'));
      info.textContent=place(clip)+' · '+t('타임라인 ','timeline ')+at(frame)+' = '+t('원본 ','source ')+at(source)+'. '+t('시작점을 이 프레임에 맞췄어요.','The In point is set to this frame.');
      return true;
    }
    function toSource(){
      const frame=host.frameCount(host.playhead),rows=candidates(host.project,retime,frame);
      const selected=host.project.clips.find(c=>c.id===host.selected&&fromSource(c)&&covers(c,frame,host.project.fps));
      if(!rows.length)host.notify(t('재생 위치에 원본이 있는 클립이 없어요.','No clip with a source is under the playhead.'),true);
      else if(selected||rows.length===1)reveal(selected?.id??rows[0].clip.id,frame);
      else{waiting=rows;host.stop();chooser.open();}
    }

    // ---- Source to timeline --------------------------------------------------------
    const box=ui.node('div'),info=ui.node('p'),find=ui.button('',()=>toTimeline()),result=ui.node('p'),uses=ui.node('div');
    box.id='source-match-frame';info.setAttribute('role','status');result.setAttribute('role','status');find.className='feature-button';
    box.append(info,find,result,uses);host.$('source-match-row').before(box);
    function go({clip,first}){
      host.$('source-overlay').close();
      host.stop();host.select(clip.id);host.setTime(first/host.project.fps);
      const node=[...document.querySelectorAll('.tl-clip,.tl-overview-clip')].find(n=>(n.dataset.clipId??n.dataset.overviewClipId)===clip.id);
      node?.scrollIntoView({block:'nearest',inline:'nearest'});node?.focus({preventScroll:true});
    }
    function useText({clip,first,last,exact}){
      const shown=exact?(last>first&&clip.kind!=='image'?at(first)+' – '+at(last):at(first)):at(first)+' · '+t('이 원본 프레임은 건너뛰어요. 바로 앞에 보이는 프레임이에요.','this source frame is skipped; this is the frame shown just before it.');
      return place(clip)+' · '+shown;
    }
    function toTimeline(){
      const session=host.sourceSession,p=host.project;
      if(!session)return;
      const still=session.asset.type==='image',source=still?0:Math.floor(session.node.currentTime*p.fps+1e-6);
      const rows=timelineMatches(p,retime,session.asset.id,source);
      if(rows.length===1&&rows[0].exact){go(rows[0]);return;}
      const name=still?t('이 이미지','This image'):t('원본 ','Source ')+at(source);
      result.textContent=name+(rows.length?t(': 타임라인 '+rows.length+'곳에 있어요. 갈 곳을 고르세요.',': found in '+rows.length+' places on the timeline. Choose where to go.'):t(': 타임라인에 없어요.',': not on the timeline.'));
      uses.replaceChildren(...(rows.length?[list(rows,useText,t('이동','Go'),go)]:[]));
    }
    function label(){
      const still=host.sourceSession?.asset.type==='image';
      find.textContent=still?t('이 이미지가 쓰인 타임라인 위치 찾기','Find this image on the timeline'):t('지금 보는 프레임의 타임라인 위치 찾기','Find the shown frame on the timeline');
    }
    function reset(){info.textContent='';result.textContent='';uses.replaceChildren();label();}
    F.on('source',reset);
    ui.onLanguage(reset);

    window.CutStudioMatchFrame=Object.freeze({...api,reveal});
    F.command({id:'match-frame.to-source',ko:'원본에서 찾기 (매치 프레임)',en:'Match frame in source',group:'timeline',keys:'Shift+F',keywords:'match frame source 소스 찾기 원본 프레임',run:toSource});
  });
})();
