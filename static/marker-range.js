(function(root){
  'use strict';
  const ID=/^[A-Za-z0-9_-]{1,64}$/,FPS=[24,25,30,50,60];
  const validId=x=>typeof x==='string'&&ID.exec(x)?.[0]===x;
  const exact=(n,fps)=>{
    if(typeof n!=='number'||!Number.isFinite(n)||n<0||n>1800)return null;
    const f=Math.floor(n*fps+.5+1e-8);return Math.abs(n*fps-f)<=1e-6?f:null;
  };
  function options(project){
    if(project?.version!==1||!FPS.includes(project.fps)||!Array.isArray(project.markers)||project.markers.length>100)return [];
    const rows=[],seen=new Set();
    for(const m of project.markers){
      const frame=exact(m?.time,project.fps);
      if(!validId(m?.id)||seen.has(m.id)||frame===null||typeof m.name!=='string')return [];
      seen.add(m.id);rows.push({id:m.id,name:m.name,frame,time:m.time});
    }
    rows.sort((a,b)=>a.frame-b.frame||(a.id<b.id?-1:a.id>b.id?1:0));
    const unique=f=>rows.filter(m=>m.frame===f).length===1;
    return rows.slice(0,-1).flatMap((start,i)=>{
      const end=rows[i+1];return start.frame<end.frame&&unique(start.frame)&&unique(end.frame)?[{start,end}]:[];
    });
  }
  // Every stretch between neighbouring markers, with the parts before the first and after
  // the last one. Markers on the same frame count once; group projects are welcome here.
  function segments(project,endFrame){
    if(!FPS.includes(project?.fps)||!Array.isArray(project.markers)||!Number.isInteger(endFrame)||endFrame<=0)return [];
    const marks=new Map();
    for(const m of project.markers){
      const frame=exact(m?.time,project.fps);
      if(frame!==null&&frame<endFrame&&!marks.has(frame))marks.set(frame,String(m.name??''));
    }
    const points=[...marks].map(([frame,name])=>({frame,name})).sort((a,b)=>a.frame-b.frame);
    if(!points.length)return [];
    if(points[0].frame>0)points.unshift({frame:0,name:null});
    points.push({frame:endFrame,name:null});
    return points.slice(0,-1).map((from,i)=>({startFrame:from.frame,endFrame:points[i+1].frame,from:from.name,to:points[i+1].name}));
  }
  function snapshot(p,pair){
    return {projectId:p.id,version:p.version,fps:p.fps,
      markers:p.markers.map(m=>({id:m.id,time:m.time})),
      clips:p.clips.map(c=>({id:c.id,trackId:c.trackId,start:c.start,duration:c.duration,matteTrack:c.trackMatte?.track??null})),
      range:p.exportRange??{},startId:pair.start.id,endId:pair.end.id};
  }
  function responseOK(value,request,pair,endFrame){
    if(!value||typeof value!=='object'||Array.isArray(value))return false;
    const keys=['projectId','fps','startId','endId','startFrame','endFrameExclusive','timelineEndFrame','changed'];
    if(Object.keys(value).length!==keys.length||!keys.every(k=>Object.hasOwn(value,k)))return false;
    const same=exact(request.range.in,request.fps)===pair.start.frame&&exact(request.range.out,request.fps)===pair.end.frame;
    return value.projectId===request.projectId&&value.fps===request.fps&&value.startId===pair.start.id&&value.endId===pair.end.id&&
      Number.isInteger(value.startFrame)&&value.startFrame===pair.start.frame&&Number.isInteger(value.endFrameExclusive)&&value.endFrameExclusive===pair.end.frame&&
      Number.isInteger(value.timelineEndFrame)&&value.timelineEndFrame===endFrame&&value.endFrameExclusive<=endFrame&&value.changed===!same;
  }
  const labels={
    ko:{title:'인접 마커 구간',pick:'마커 두 개 선택',preview:'구간 확인',apply:'구간 적용',empty:'서로 다른 시간의 인접 마커가 필요해요.',stale:'프로젝트가 바뀌었어요. 다시 구간을 확인하세요.',bad:'유효한 구간을 만들 수 없어요.',ready:'선택 구간 (끝 프레임 제외)',same:'이미 지정한 구간이에요.',done:'구간을 적용했어요. 내보내기는 별도로 선택하세요.'},
    en:{title:'Adjacent marker range',pick:'Choose marker pair',preview:'Preview range',apply:'Apply range',empty:'Two adjacent markers at distinct times are required.',stale:'The project changed. Preview the range again.',bad:'The marker range is not valid.',ready:'Selected range (end frame excluded)',same:'This range is already set.',done:'Range applied. Export separately when ready.'}
  };
  function mount({getProject,getRevision,getEndFrame,busy,timecode,plan,commit}){
    const box=document.getElementById('marker-range');
    const node=(tag,parent,text)=>{const p=document.createElement(tag);if(text)p.textContent=text;parent.append(p);return p;};
    const heading=node('h3',box);heading.id='marker-range-title';
    const select=node('select',box);const preview=node('button',box);preview.type='button';const apply=node('button',box);apply.type='button';
    const status=node('p',box);status.role='status';status.setAttribute('aria-live','polite');
    let pairs=[],pending=null,sequence=0;
    const t=key=>labels[document.documentElement.lang==='en'?'en':'ko'][key];
    function reset(){sequence++;pending=null;apply.disabled=true;status.textContent='';}
    function language(){heading.textContent=t('title');select.setAttribute('aria-label',t('pick'));preview.textContent=t('preview');apply.textContent=t('apply');}
    function refresh(){
      reset();language();pairs=options(getProject());select.replaceChildren();
      for(let i=0;i<pairs.length;i++){const p=pairs[i],o=node('option',select,p.start.name+' '+timecode(p.start.time)+' → '+p.end.name+' '+timecode(p.end.time));o.value=String(i);}
      preview.disabled=!pairs.length;select.disabled=!pairs.length;
      if(!pairs.length)status.textContent=t('empty');
    }
    const selected=()=>pairs[Number(select.value)];
    function current(ticket){
      try{return ticket.sequence===sequence&&getRevision()===ticket.revision&&!busy()&&selected()===ticket.pair&&
        JSON.stringify(snapshot(getProject(),ticket.pair))===ticket.raw;}catch{return false;}
    }
    select.addEventListener('change',reset);
    preview.addEventListener('click',async()=>{
      reset();const pair=selected();if(!pair||busy())return;
      const request=snapshot(getProject(),pair),ticket={sequence,revision:getRevision(),pair,raw:JSON.stringify(request)};
      try{
        const value=await plan(JSON.parse(ticket.raw));
        if(ticket.sequence!==sequence)return;
        if(!current(ticket)){status.textContent=t('stale');return;}
        if(!responseOK(value,request,pair,getEndFrame())){status.textContent=t('bad');return;}
        if(!value.changed){status.textContent=t('same');return;}
        pending={ticket,value};status.textContent=t('ready')+' '+timecode(pair.start.time)+' – '+timecode(pair.end.time);apply.disabled=false;
      }catch{if(ticket.sequence===sequence)status.textContent=t('bad');}
    });
    apply.addEventListener('click',()=>{
      const p=pending;if(!p)return;
      const {ticket,value}=p;
      const valid=current(ticket)&&responseOK(value,JSON.parse(ticket.raw),ticket.pair,getEndFrame());
      reset();
      if(!valid){status.textContent=t('stale');return;}
      commit({in:value.startFrame/value.fps,out:value.endFrameExclusive/value.fps});status.textContent=t('done');
    });
    window.addEventListener('cutstudio:language',refresh);refresh();
    return {refresh};
  }
  const api=Object.freeze({options,segments,snapshot,responseOK,mount});
  if(typeof module==='object'&&module.exports)module.exports=api;
  if(root)root.CutStudioMarkerRange=api;
})(typeof window==='object'?window:null);
