// Reusable tracker paths. The tracked mask of a video clip is kept in the project as points in
// source frames of its asset, and can be written as position, scale and rotation keys of a title,
// image or other visual clip that lies over the same footage.
(() => {
  'use strict';
  const MAX_PATHS=32,MAX_POINTS=128,MAX_KEYS=16;
  const shared=typeof window==='object'?window:globalThis;
  const ERRORS=Object.freeze({
    track:['마스크 추적 키가 있는 영상 클립을 고르세요. 마스크를 만들고 마스크 추적을 먼저 실행하세요.','Select a video clip with mask tracking keys. Create a mask and run mask tracking first.'],
    short:['추적 키가 두 개보다 적어 경로를 만들 수 없어요.','A path needs at least two tracking keys.'],
    long:['추적 키와 보정이 너무 많아 한 경로로 저장할 수 없어요.','There are too many tracking keys and corrections for one path.'],
    full:['추적 경로는 프로젝트마다 32개까지 저장할 수 있어요.','A project holds up to 32 tracker paths.'],
    overlap:['이 경로의 원본 영상과 대상 클립이 겹치는 추적 구간이 없어요. 두 클립을 같은 시간에 놓으세요.','The target clip does not overlap the tracked part of the footage. Place both at the same time.'],
    lanes:['적용할 속성을 하나 이상 고르세요.','Choose at least one property.'],
    keys:['대상 클립에 이미 키가 있어요. 바꾸려면 ‘기존 키 바꾸기’를 켜세요.','The target clip already has keys. Turn on Replace existing keys to overwrite them.']
  });
  const TOLERANCE={position:.0005,scale:.0005,rotation:.05};
  // The server refuses control characters and spaces at the ends of a name.
  const cleanName=text=>[...String(text).replace(/[\u0000-\u001f\u007f-\u009f\u2028\u2029\ud800-\udfff]/gu,'').trim()].slice(0,60).join('').trim();
  const round=(v,digits=6)=>Number(v.toFixed(digits));
  const limit=(v,min,max)=>Math.min(max,Math.max(min,v));
  const frames=(seconds,fps)=>Math.floor(seconds*fps+.5+1e-8);
  // Source frame shown at a frame of the clip, for every speed setting.
  const sourceFrame=(clip,frame,fps)=>Math.floor(shared.CutStudioRetime.time(clip,clip.start+frame/fps,fps)*fps+1e-6);

  // Tracking keys, their curves and the hand-corrected frames of the clip, as points of the source.
  function fromMask(clip,{id,name,fps}){
    const keys=clip.maskKeys??[],length=frames(clip.duration,fps),retime=shared.CutStudioRetime;
    if(clip.kind!=='video'||!keys.length)return {error:ERRORS.track};
    if(keys.length<2)return {error:ERRORS.short};
    const fixed=new Map((clip.maskFrameEdits??[]).map(row=>[row.frame,row])),rows=new Map();
    for(let frame=0;frame<length;frame++){
      // The mask follows the source clock in clips with a speed curve; this is what the preview uses.
      const t=clip.start+frame/fps,at=clip.maskSourceSpan?retime.stepMaskFraction(clip,t,fps):clip.speedCurve?retime.curveMaskFraction(clip,t,fps):frame/length;
      const center=fixed.get(frame)??shared.CutStudioMotion.sample(keys,at),pose=poseAt(clip.maskSimilarity,frame/length),f=sourceFrame(clip,frame,fps);
      if(!rows.has(f))rows.set(f,{f,x:round(center.x),y:round(center.y),angle:round(pose.angle),scale:round(pose.scale)});
    }
    if(rows.size<2)return {error:ERRORS.short};
    const made=reduce([...rows.values()].sort((a,b)=>a.f-b.f),{x:.0002,y:.0002,angle:.02,scale:.0002},MAX_POINTS);
    return made.error>10?{error:ERRORS.long}:{path:{id,name,assetId:clip.assetId,fps,points:made.rows}};
  }
  function between(rows,at,position,names){
    const next=rows.findIndex(row=>position(row)>=at);
    if(next<=0)return rows[next<0?rows.length-1:0];
    const a=rows[next-1],b=rows[next],u=(at-position(a))/(position(b)-position(a));
    return Object.fromEntries(names.map(name=>[name,a[name]+(b[name]-a[name])*u]));
  }
  const poseAt=(rows,t)=>rows?.length?between(rows,t,row=>row.t,['angle','scale']):{angle:0,scale:1};
  // The path at a source frame, or null outside the tracked part.
  function pointAt(path,frame,fps=path.fps){
    const at=frame/fps*path.fps;
    return at<path.points[0].f-.5||at>path.points.at(-1).f+.5?null:between(path.points,at,row=>row.f,['x','y','angle','scale']);
  }
  // Where a point of the source picture lies on the programme canvas, with the pose of the footage.
  function onCanvas(clip,point,fraction,size,sheet){
    const place=sheet.valueAt(clip,'position',fraction),scale=sheet.valueAt(clip,'scale',fraction).v,turn=sheet.valueAt(clip,'rotation',fraction).v;
    const fit=Math.min(size.width/size.assetWidth,size.height/size.assetHeight)*scale,angle=turn*Math.PI/180;
    const dx=(point.x-.5)*size.assetWidth*fit,dy=(point.y-.5)*size.assetHeight*fit;
    return {x:place.x+(dx*Math.cos(angle)-dy*Math.sin(angle))/size.width,y:place.y+(dx*Math.sin(angle)+dy*Math.cos(angle))/size.height,
      rotation:turn+point.angle,scale:scale*point.scale};
  }
  // Centred moving average; the window shrinks at both ends so the end points stay.
  function smooth(rows,reach){
    if(!reach)return rows;
    return rows.map((row,i)=>{
      const r=Math.min(reach,i,rows.length-1-i),part=rows.slice(i-r,i+r+1),mean=name=>part.reduce((sum,x)=>sum+x[name],0)/part.length;
      return {f:row.f,x:mean('x'),y:mean('y'),rotation:mean('rotation'),scale:mean('scale')};
    });
  }
  // Straight lines through the samples: the frame with the largest error is added until every value
  // is within its limit or `max` points are used. `error` is what remains, in multiples of the limit.
  function reduce(rows,limits,max=MAX_KEYS){
    const chosen=rows.length>1?[0,rows.length-1]:[0],names=Object.keys(limits);
    for(;;){
      let worst=0,at=-1;
      for(let k=1;k<chosen.length;k++){
        const a=rows[chosen[k-1]],b=rows[chosen[k]];
        for(let i=chosen[k-1]+1;i<chosen[k];i++)for(const name of names){
          const error=Math.abs(rows[i][name]-a[name]-(b[name]-a[name])*(rows[i].f-a.f)/(b.f-a.f))/limits[name];
          if(error>worst){worst=error;at=i;}
        }
      }
      if(worst<=1||chosen.length>=max)return {rows:chosen.map(i=>rows[i]),error:worst};
      chosen.push(at);chosen.sort((a,b)=>a-b);
    }
  }
  // options: {lanes:{position,scale,rotation}, keep, reference (programme frame), offset:{x,y}, smoothing, replace}
  function follow(target,footage,path,size,fps,options,sheet=shared.CutStudioDopeSheet){
    const lanes=['position','scale','rotation'].filter(lane=>options.lanes[lane]);
    if(!lanes.length)return {error:ERRORS.lanes};
    const entry=sheet.describe(target,{fps}),base={start:frames(footage.start,fps),length:frames(footage.duration,fps)};
    const reason=lanes.map(lane=>entry.blocked[lane]).find(Boolean);if(reason)return {error:reason};
    if(!options.replace&&lanes.some(lane=>entry.lanes[lane]?.length))return {error:ERRORS.keys};
    const first=Math.max(entry.start,base.start),last=Math.min(entry.start+entry.length,base.start+base.length)-1,samples=[];
    for(let f=first;f<=last;f++){
      const point=pointAt(path,sourceFrame(footage,f-base.start,fps),fps);
      if(point)samples.push({f,...onCanvas(footage,point,(f-base.start)/base.length,size,sheet)});
    }
    if(samples.length<2)return {error:ERRORS.overlap};
    const rows=smooth(samples,options.smoothing??0),origin=rows.find(row=>row.f===options.reference)??rows[0],at=(origin.f-entry.start)/entry.length;
    const now={...sheet.valueAt(target,'position',at),scale:sheet.valueAt(target,'scale',at).v,rotation:sheet.valueAt(target,'rotation',at).v};
    // The distance to the tracked point turns and grows with it when those properties follow too.
    const arm=options.keep?{x:(now.x-origin.x)*size.width,y:(now.y-origin.y)*size.height}:{x:(options.offset?.x??0)*size.width,y:(options.offset?.y??0)*size.height};
    let limited=0;
    const inside=(value,min,max)=>{const v=limit(value,min,max);if(Math.abs(v-value)>1e-6)limited++;return round(v,8);};
    const placed=rows.map(row=>{
      const angle=options.lanes.rotation?(row.rotation-origin.rotation)*Math.PI/180:0,grow=options.lanes.scale?row.scale/origin.scale:1;
      return {f:row.f,x:row.x+(arm.x*Math.cos(angle)-arm.y*Math.sin(angle))*grow/size.width,y:row.y+(arm.x*Math.sin(angle)+arm.y*Math.cos(angle))*grow/size.height,
        rotation:now.rotation+row.rotation-origin.rotation,scale:now.scale*row.scale/origin.scale};
    });
    const change={lanes:{}},errors={};let count=0;
    for(const lane of lanes){
      const step=TOLERANCE[lane],made=reduce(placed,lane==='position'?{x:step,y:step}:{[lane]:step}),{min,max}=sheet.LANES[lane];
      change.lanes[lane]=made.rows.map(row=>({t:round((row.f-entry.start)/entry.length,8),
        ...(lane==='position'?{x:inside(row.x,min,max),y:inside(row.y,min,max)}:{v:inside(row[lane],min,max)}),ease:'linear'}));
      errors[lane]=made.error*step;count+=made.rows.length;
    }
    return {change,count,errors,limited,from:samples[0].f,to:samples.at(-1).f};
  }
  const api=Object.freeze({MAX_PATHS,ERRORS,cleanName,fromMask,pointAt,onCanvas,smooth,reduce,follow});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  window.CutStudioTrackerPaths=api;

  const F=window.CutStudioFeatures,sheet=window.CutStudioDopeSheet;
  F.declareRootField('trackPaths');
  F.register('tracker-links',host=>{
    const {node,button,field,input,select,actions}=F.ui,word=(ko,en)=>host.text(ko,en),t=pair=>host.text(...pair);
    const saved=()=>host.project.trackPaths??[],clipOf=id=>host.project.clips.find(clip=>clip.id===id),fps=()=>host.project.fps;
    const form={path:'',target:'',position:true,scale:false,rotation:false,mode:'keep',x:0,y:0,smoothing:'0',replace:false};
    const locked=clip=>host.trackLocked(clip.trackId)||!!host.groupOf(clip);
    const footageFor=(path,target)=>{
      const end=clip=>clip.start+clip.duration,common=clip=>Math.min(end(clip),end(target))-Math.max(clip.start,target.start);
      return host.project.clips.filter(clip=>clip.id!==target.id&&clip.kind==='video'&&clip.assetId===path.assetId&&common(clip)>0).sort((a,b)=>common(b)-common(a))[0]??null;
    };
    const commit=(step,label)=>{try{host.mutate(step,label);return true;}catch{return false;}};
    const dialog=F.ui.dialog({id:'tracker-paths',ko:'추적 경로 재사용',en:'Reuse tracker paths',wide:true,build(body,api){
      const clip=clipOf(host.selected),paths=saved(),assets=new Map(host.project.assets.map(asset=>[asset.id,asset]));
      // Keep a path of the selected clip.
      const keep=node('fieldset'),title=input('text',word('경로 ','Path ')+(paths.length+1),{maxLength:60}),usable=clip?.kind==='video'&&clip.maskKeys?.length>1;
      keep.append(node('legend',null,word('선택한 클립의 마스크 추적 저장','Keep the mask tracking of the selected clip')),
        node('p',null,usable?word(`‘${host.label(clip)}’의 추적 키 ${clip.maskKeys.length}개와 프레임별 보정을 원본 시간으로 저장해요. 클립을 나중에 잘라도 위치가 맞아요.`,`Keeps ${clip.maskKeys.length} tracking keys and the frame corrections of “${host.label(clip)}” in source time, so later trims stay correct.`):t(ERRORS.track)),
        field(word('경로 이름','Path name'),title),
        actions(button(word('경로 저장','Keep path'),()=>{
          const current=clipOf(host.selected),name=cleanName(title.value)||word('추적 경로','Tracker path');
          if(saved().length>=MAX_PATHS){api.say(t(ERRORS.full),true);return;}
          const made=current?fromMask(current,{id:host.uid(),name,fps:fps()}):{error:ERRORS.track};
          if(made.error){api.say(t(made.error),true);return;}
          if(commit(()=>{host.project.trackPaths=[...saved(),made.path];},['추적 경로 저장','Keep tracker path'])){form.path=made.path.id;api.refresh();api.say(word(`‘${name}’ 경로를 저장했어요.`,`Kept the path “${name}”.`));}
        },{primary:true,disabled:!usable})));
      body.append(keep);
      if(!paths.length){body.append(node('p',null,word('저장한 경로가 아직 없어요.','No paths kept yet.')));return;}
      if(!paths.some(path=>path.id===form.path))form.path=paths[0].id;
      const list=node('fieldset'),rows=node('ul');list.append(node('legend',null,word('저장한 경로','Kept paths')),rows);
      for(const path of paths){
        const row=node('li'),pick=input('radio',path.id===form.path,{name:'tracker-path',value:path.id}),label=field(path.name,pick,{inline:true});label.classList.add('grow');
        pick.addEventListener('change',()=>{form.path=path.id;});
        row.append(label,node('small',null,(assets.get(path.assetId)?.name??word('원본 영상 없음','Footage missing'))+' · '+word(`점 ${path.points.length}개`,`${path.points.length} points`)),
          button(word('삭제','Delete'),()=>{if(commit(()=>{const rest=saved().filter(x=>x.id!==path.id);if(rest.length)host.project.trackPaths=rest;else delete host.project.trackPaths;},['추적 경로 삭제','Delete tracker path']))api.refresh();},{danger:true}));
        row.lastChild.setAttribute('aria-label',path.name+' '+word('삭제','Delete'));rows.append(row);
      }
      body.append(list);
      // Write it as keys of another clip.
      const targets=host.project.clips.filter(c=>c.kind!=='audio'&&!locked(c)).sort((a,b)=>(a.kind==='text'?0:1)-(b.kind==='text'?0:1)||a.start-b.start);
      if(!targets.some(c=>c.id===form.target))form.target=targets.some(c=>c.id===host.selected&&!c.maskKeys?.length)?host.selected:targets[0]?.id??'';
      const apply=node('fieldset'),bind=(name,control,read=c=>c.value)=>{control.addEventListener('change',()=>{form[name]=read(control);});return control;},check=(name,ko,en)=>field(word(ko,en),bind(name,input('checkbox',form[name]),c=>c.checked),{inline:true});
      apply.append(node('legend',null,word('다른 클립에 적용','Apply to another clip')),
        field(word('대상 클립','Target clip'),bind('target',select(targets.map(c=>[c.id,host.label(c)+' · '+host.timecode(c.start)]),form.target))),
        check('position','위치','Position'),check('scale','크기','Scale'),check('rotation','회전','Rotation'),
        field(word('붙는 방식','Placement'),bind('mode',select([['keep',word('지금 거리 유지 (재생 위치 기준)','Keep the current distance (at the playhead)')],['point',word('추적 지점에 맞추고 거리 지정','Put on the tracked point with an offset')]],form.mode))),
        field(word('가로 거리 % (추적 지점에 맞출 때)','Horizontal offset % (when put on the point)'),bind('x',input('number',form.x,{min:'-100',max:'100',step:'0.1'}),c=>Number(c.value)||0)),
        field(word('세로 거리 % (추적 지점에 맞출 때)','Vertical offset % (when put on the point)'),bind('y',input('number',form.y,{min:'-100',max:'100',step:'0.1'}),c=>Number(c.value)||0)),
        field(word('흔들림 줄이기','Smoothing'),bind('smoothing',select([['0',word('사용 안 함','Off')],['2',word('약하게 (5프레임)','Light (5 frames)')],['5',word('보통 (11프레임)','Medium (11 frames)')],['12',word('강하게 (25프레임)','Strong (25 frames)')]],form.smoothing))),
        check('replace','기존 키 바꾸기','Replace existing keys'),
        node('p',null,word('결과는 일반 키프레임으로 저장돼요. 도프시트에서 고칠 수 있고, 원본 영상과 추적 키는 바뀌지 않아요.','The result is stored as ordinary keyframes that you can edit in the dope sheet. The footage and its tracking keys do not change.')),
        actions(button(word('키로 적용','Apply as keys'),()=>run(api),{primary:true,disabled:!targets.length})));
      body.append(apply);
    }});
    function run(api){
      const path=saved().find(row=>row.id===form.path),target=clipOf(form.target);
      if(!path||!target||locked(target)){api.refresh();return;}
      const footage=footageFor(path,target),asset=footage&&host.sourceOf(footage);
      if(!asset?.width||!asset?.height){api.say(t(ERRORS.overlap),true);return;}
      const size={width:host.project.width,height:host.project.height,assetWidth:asset.width,assetHeight:asset.height};
      const result=follow(target,footage,path,size,fps(),{lanes:{position:form.position,scale:form.scale,rotation:form.rotation},keep:form.mode==='keep',
        reference:host.frameCount(host.playhead),offset:{x:form.x/100,y:form.y/100},smoothing:Number(form.smoothing),replace:form.replace});
      if(result.error){api.say(t(result.error),true);return;}
      if(!commit(()=>{sheet.write(clipOf(target.id),result.change);},['추적 경로 적용','Apply tracker path']))return;
      const notes=[word(`키 ${result.count}개를 만들었어요.`,`${result.count} keys created.`)];
      if((result.errors.position??0)>TOLERANCE.position)notes.push(word(`키 16개로 맞춰 가장 크게 어긋난 위치는 화면의 ${(result.errors.position*100).toFixed(2)}%예요.`,`With 16 keys the largest position difference is ${(result.errors.position*100).toFixed(2)}% of the picture.`));
      if(result.limited)notes.push(word('화면이나 값의 범위를 벗어난 지점은 한계값으로 맞췄어요.','Points outside the picture or value range were limited.'));
      api.say(notes.join(' '));
    }
    F.command({id:'tracker-paths.open',ko:'추적 경로 재사용…',en:'Reuse tracker paths…',group:'effects',keywords:'tracker 추적 mask 마스크 path 경로 follow',run:()=>dialog.open()});
  });
})();
