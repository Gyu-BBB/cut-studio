/* Positive constant speed and a silent single-frame hold, without ripple. */
(() => {
  'use strict';
  const rates=[50,75,100,125,150,200];
  const twoSteps=new Map([
    ['two-step',{rates:[200,50],label:'twoStep',invalid:'twoStepRange'}],
    ['two-step-midpoint',{rates:[150,50],label:'twoStepMidpoint',invalid:'twoStepMidpointRange'}],
  ]);
  const speeds=pair=>pair.map(percent=>(percent/100)+'×').join(' + ');
  const CURVE='linear-150-50', ASCENDING='linear-50-150', CUSTOM='linear-custom', INTERPOLATE='half-motion', THREE_QUARTER='three-quarter-motion', HOLD='curve-hold';
  const customValue=n=>Number.isInteger(n)&&n>=25&&n<=175&&n!==100;
  function curveStart(mode){
    if(mode===CURVE)return 150;
    if(mode===ASCENDING)return 50;
    const match=typeof mode==='string'&&/^linear-custom-([1-9][0-9]{1,2})$/.exec(mode);
    const n=match&&match[0]===mode?Number(match[1]):null;
    return customValue(n)?n:null;
  }
  const curveMode=mode=>curveStart(mode)!==null;
  const interpolationMode=mode=>mode===INTERPOLATE||mode===THREE_QUARTER;
  const interpolationConflict=c=>curveConflict(c)||!!c.maskKeys?.length||(c.maskShape??'none')!=='none';

  const curveMask=c=>{
    const keys=c.maskKeys;
    if(!['rectangle','ellipse'].includes(c.maskShape)||c.maskFeather||c.maskInvert||
       ['cropLeft','cropRight','cropTop','cropBottom'].some(k=>c[k])||
       !Array.isArray(keys)||keys.length<2||keys.length>16)return false;
    let last=-1;
    return keys.every(k=>{
      if(!k||(k.ease??'linear')!=='linear'||!['t','x','y'].every(name=>Number.isFinite(k[name])&&k[name]>=0&&k[name]<=1)||k.t<=last)return false;
      last=k.t;return true;
    });
  };
  const curveMaskFits=(clip,asset,w,h,len)=>{
    if(!clip.maskKeys?.length)return true;
    if(!(asset?.width>0&&asset?.height>0&&w>0&&h>0))return false;
    const scale=Math.min(w/asset.width,h/asset.height)*(clip.scale??1);
    return Math.max(2,Math.ceil(asset.width*scale/2)*2)*Math.max(2,Math.ceil(asset.height*scale/2)*2)*len<=90_000_000;
  };
  const curveConflict=c=>['transition','audioCrossfade','audioFX','maskFrameEdits','maskSimilarity','maskCompound',
    'stabilization','motionKeys','transformKeys','volumeKeys','multicamGroup','trackMatte','effects','lutId','blendMode','avPeerId',
    'audioDetached','audioFromVideo','fadeIn','fadeOut','audioFadeIn','audioFadeOut'].some(k=>{
      const v=c[k];return v&&v!=='normal'&&(typeof v!=='object'||Object.keys(v).length>0);
    })||(((c.maskShape??'none')!=='none'||c.maskKeys?.length)&&!curveMask(c))||c.endX!=null||c.endY!=null;
  const curveFrame=(step,length,hold,mode=CURVE)=>{
    const j=Math.max(0,Math.min(step,length-1));
    const start=curveStart(mode);
    if(!hold||j<=hold.frame)return Math.floor((start*length*j+(100-start)*j*j)/(100*length));
    const p=hold.frame,h=hold.frames,R=length-p,Q=R-h;
    // Keep the selected source at the plateau; use a rational virtual
    // clock after it so equality at integer source boundaries stays exact.
    const u=p*Q+Math.max(0,j-p-h)*R;
    return Math.floor((start*length*u*Q+(100-start)*u*u)/(100*length*Q*Q));
  };
  const active=c=>!!c&&(!!c.speedCurve||c.ratePercent!=null&&c.ratePercent!==100||c.freezeAt!=null||c.reverseVideo);
  const rate=c=>(c.ratePercent??100)/100;
  const frame=(n,fps)=>Math.floor(n*fps+.5+1e-8);
  const time=(c,t,fps,centerCfr=false)=>{
    const elapsed=Math.max(0,t-c.start);
    if(curveMode(c.speedCurve))return (frame(c.sourceIn,fps)+curveFrame(frame(elapsed,fps),frame(c.duration,fps),c.curveHold,c.speedCurve)+.5)/fps;
    if(c.reverseVideo)return (frame(c.sourceIn,fps)+Math.max(0,frame(c.duration,fps)-1-frame(elapsed,fps))+.5)/fps;
    if(c.freezeAt!=null)return c.freezeAt;
    if(centerCfr&&rate(c)!==1)return (frame(c.sourceIn,fps)+Math.floor(frame(elapsed,fps)*(c.ratePercent??100)/100)+.5)/fps;
    return c.sourceIn+elapsed*rate(c);
  };
  const curveMaskFraction=(clip,t,fps)=>{
    const len=frame(clip.duration,fps);
    return curveFrame(frame(t-clip.start,fps),len,clip.curveHold,clip.speedCurve)/len;
  };
  const stepMaskFraction=(clip,t,fps)=>{
    const span=clip.maskSourceSpan,len=frame(clip.duration,fps),j=Math.max(0,Math.min(len-1,frame(t-clip.start,fps)));
    return (frame(clip.sourceIn,fps)-span.startFrame+Math.floor(j*clip.ratePercent/100))/span.frames;
  };
  const sourceFrames=(length,percent)=>Math.ceil(length*percent/100);
  const ko={name:'속도 · 정지 프레임',selection:'타임라인에서 영상 또는 오디오를 선택하세요.',locked:'잠긴 트랙은 변경할 수 없어요.',
    linked:'분리되거나 링크된 영상·오디오는 지원하지 않아요.',available:'이 속도로 재생할 원본 프레임이 부족해요.',
    freezePosition:'정지할 프레임에 재생 헤드를 놓으세요.',mask:'기존 마스크 추적을 지운 뒤 적용하세요.',close:'닫기',
    twoStep:'2× → 0.5× 두 단계 배속',twoStepRange:'시퀀스와 원본 프레임률이 같고, 길이가 18프레임 이상이며 3의 배수인 영상만 지원해요.',
    twoStepMidpoint:'1.5× → 0.5× 두 단계 배속 (중간 전환)',twoStepMidpointRange:'시퀀스와 원본 프레임률이 같고, 길이가 18프레임 이상이며 4의 배수인 영상만 지원해요.',
    twoStepPlain:'기본 영상 클립에서만 적용할 수 있어요. 배속·전환·추적·키프레임 또는 같은 트랙의 겹침을 먼저 제거하세요.',
    twoStepNote:'원본 구간과 전체 길이를 유지하고, 두 배속 클립으로 나눕니다. 부드러운 속도 램프는 아닙니다.',
    twoStepDone:'원본 구간과 전체 길이를 유지한 두 단계 배속을 적용했어요.',
    trackedStepLimit:'시퀀스와 프레임률이 같은 3초 이하 영상에서 기존 사각형·타원 직선 위치 추적만 유지할 수 있어요.',
    trackedStepLocked:'이 배속이나 마스크를 변경하려면 추적을 끄거나 두 단계 배속을 실행 취소하세요.',
    trackedStepDone:'원본 프레임에 맞춰 기존 마스크 추적도 유지했어요.',

    animatedGrain:'속도를 바꾸기 전에 프레임마다 바뀌는 그레인을 고정하세요.',
    halfMotion:'0.5× 모션 보간 (내보내기 전용)',
    threeQuarterMotion:'0.75× 모션 보간 (내보내기 전용)',
    threeQuarterLimit:'프레임률이 같은 호환 MP4/M4V에서 8프레임 이상, 2초 이하, 4의 배수인 구간을 선택하세요. 0.75×는 계산량 한도가 더 작아요.',
    halfMotionNote:'미리보기는 일반 배속과 같아요. H.264 MP4 또는 ProRes 422 MOV를 시퀀스 프레임률로 전체 또는 구간 내보낼 때만 중간 프레임을 생성합니다.',
    halfMotionLimit:'같은 프레임률인 최대 720p 호환 MP4/M4V 영상만 지원해요. 8프레임 이상, 2초 이하인 짝수 프레임 구간을 선택하세요.',
    halfMotionConflict:'다른 배속을 적용하려면 먼저 일반 0.5×·0.75× 또는 1×로 바꿔 모션 보간을 해제하세요.',
    halfMotionEngine:'현재 FFmpeg에서 모션 보간 필터를 사용할 수 없어요.',
    halfMotionChecking:'모션 보간 필터 지원 확인 중…',
    curveAudio:'출력에 속도를 따르는 원본 소리 포함',
    curveAudioNote:'출력에서는 속도에 따라 음높이도 변해요. 미리듣기는 속성에서 별도로 준비할 수 있고 원본은 바뀌지 않아요.',
    curveAudioLimit:'확인된 48 kHz 스테레오 원본이 필요해요. 정지 구간은 소리를 포함하지 않아요.',
    curveAudioDone:'피치 연동 원본 소리를 출력에 포함하도록 설정했어요.',
    curveCustom:'사용자 지정 연속 속도 곡선',
    curveStartRate:'시작 속도 (%)',
    curveCustomInvalid:'시작 속도를 25–175 사이의 정수(100 제외)로 입력하세요.',
    curveCustomNote:'끝 속도를 200에서 시작 속도를 뺀 값으로 맞춰 길이와 원본 범위를 유지해요. 이 클립의 소리는 제외됩니다.',
    curveAscending:'연속 속도 곡선 0.5× → 1.5×',
    curveHold:'연속 속도 곡선 + 정지 구간 (무음)',
    curveHoldNote:'선택한 프레임을 지정한 만큼 더 유지합니다. 뒤의 곡선을 압축해 원본 인·아웃과 타임라인 길이를 유지해요.',
    curveHoldLimit:'첫 프레임 이후에 정지할 수 있어요. 추가 2–12프레임이며 정지 시작 뒤에 추가 길이의 3배 이상이 남아야 해요.',
    curveHoldMask:'정지 구간을 넣으려면 마스크 추적을 먼저 해제하세요.',
    holdStart:'정지 위치 (클립 안, 첫 프레임=0)',holdLength:'추가로 유지할 프레임',holdSource:'유지할 원본 프레임',
    curve:'1.5× → 0.5× 연속 속도 곡선',
    curveDone:'길이를 유지한 무음 속도 곡선을 적용했어요.',
    curveNote:'원본 인·아웃과 길이는 그대로 유지하고 속도를 연속으로 바꿉니다. 이 클립의 소리는 출력·미리보기에서 제외됩니다.',
    curveLimit:'시퀀스와 같은 프레임률의 호환 MP4/M4V만 사용할 수 있어요. 최소 8프레임, 최대 3초이며 프레임 크기도 제한됩니다.',
    curveConflict:'기존 사각형·타원형 위치 추적만 속도 곡선과 함께 쓸 수 있어요. 다른 마스크, 연결 미디어, 효과 또는 전환은 먼저 해제하세요.',
    reverse:'1× 역재생 (무음)',reverseLimit:'시퀀스와 프레임률이 같은 호환 MP4/M4V의 짧은 구간만 역재생할 수 있어요.',
    reverseAudio:'1× 역재생 + 원본 소리 (내보내기 전용)',reverseAudioLimit:'30초 이하 정속(CFR) 영상과 시작점이 0인 48kHz 스테레오 AAC만 지원해요. 오디오 효과·페이드·전환을 먼저 제거하세요.',
    reverseAudioNote:'미리보기에서 이 클립은 무음입니다. 영상 파일로 내보낼 때 선택 구간의 소리도 뒤집습니다.',
    position:'재생 위치의 프레임 고정 (무음)',fixed:'타임라인 시작점과 길이는 유지돼요. 속도를 바꾸면 같은 길이에 쓰는 원본 구간이 달라져요.',
    setting:'설정', apply:'적용',changed:'클립 속도 또는 정지 프레임을 적용했어요.',
    reset:'1× 보통 재생', unchanged:'이미 이 설정이 적용되어 있어요.',
    restricted:'속도·정지 프레임을 1×로 되돌린 뒤 이 편집을 적용하세요.'};
  const en={name:'Speed · Freeze Frame',selection:'Select a video or audio clip on the timeline.',locked:'A locked track cannot be changed.',
    linked:'Linked or detached audio/video is not supported.',available:'There are not enough source frames at this speed.',
    freezePosition:'Put the playhead on the frame to freeze.',mask:'Clear the tracked mask before applying.',close:'Close',
    twoStep:'2× → 0.5× Two-step speed',twoStepRange:'Use a video matching the sequence frame rate, at least 18 frames long and divisible by 3.',
    twoStepMidpoint:'1.5× → 0.5× Two-step speed (midpoint)',twoStepMidpointRange:'Use a video matching the sequence frame rate, at least 18 frames long and divisible by 4.',
    twoStepPlain:'Use a plain video clip without retiming, transitions, tracking, keyframes or overlapping clips on the same track.',
    twoStepNote:'Keep the source span and total duration. Creates two speed segments, not a continuous ramp.',
    twoStepDone:'Applied two speed segments without changing the source span or total duration.',
    trackedStepLimit:'Tracking is supported only for existing linear rectangle or ellipse masks on matching-frame-rate video up to three seconds.',
    trackedStepLocked:'Clear tracking or undo the two-step speed before changing this speed or mask setup.',
    trackedStepDone:'Existing mask tracking stays aligned to the source frames.',

    animatedGrain:'Switch grain to fixed before changing clip speed.',
    halfMotion:'0.5× Motion interpolation (export only)',
    threeQuarterMotion:'0.75× Motion interpolation (export only)',
    threeQuarterLimit:'Use matching-rate compatible MP4/M4V, 8 frames to 2 seconds, divisible by four. 0.75× has a smaller work budget.',
    halfMotionNote:'Preview uses ordinary speed sampling. Intermediate frames are generated only for full or In/Out H.264 MP4 or ProRes 422 MOV export at the sequence frame rate.',
    halfMotionLimit:'Use matching-frame-rate compatible MP4/M4V up to 720p and an even span of at least eight frames and at most two seconds.',
    halfMotionConflict:'Choose ordinary 0.5×, 0.75×, or 1× to remove interpolation before using another speed.',
    halfMotionEngine:'This FFmpeg build does not have the motion interpolation filter.',
    halfMotionChecking:'Checking motion interpolation filter support…',
    curveAudio:'Include speed-following source audio when exporting',
    curveAudioNote:'The exported pitch changes with playback speed. Prepare audio preview separately in Properties. The original is unchanged.',
    curveAudioLimit:'Verified 48 kHz stereo source audio is required. Held sections do not support this option.',
    curveAudioDone:'Speed-following source audio is enabled for output.',
    curveCustom:'Custom continuous speed curve',
    curveStartRate:'Starting speed (%)',
    curveCustomInvalid:'Enter a whole starting speed from 25 to 175, excluding 100.',
    curveCustomNote:'The ending speed is 200 minus the start, preserving duration and source range. This clip is muted.',
    curveAscending:'Continuous speed curve 0.5× → 1.5×',
    curveHold:'Continuous speed curve + held section (silent)',
    curveHoldNote:'Hold the selected frame for extra frames, then compress the remaining curve to keep source In, Out and timeline duration.',
    curveHoldLimit:'Choose a frame after the first. Hold for 2–12 extra frames, with at least three times that many frames after the hold start.',
    curveHoldMask:'Clear mask tracking before adding a held section.',
    holdStart:'Hold position (clip frame, first = 0)',holdLength:'Extra held frames',holdSource:'Held source frame',
    curve:'1.5× → 0.5× continuous speed curve',
    curveDone:'Applied a silent speed curve without changing clip duration.',
    curveNote:'Changes speed continuously without changing In, Out, or clip duration. This clip is muted in preview and output.',
    curveLimit:'Use compatible MP4/M4V matching the sequence frame rate, at least 8 frames, up to 3 seconds and within the frame-size limit.',
    curveConflict:'Only existing rectangle or ellipse position tracking works with this curve. Remove other masks, linked media, effects, or transitions first.',
    reverse:'1× Reverse (silent)',reverseLimit:'Reverse needs a short span of compatible MP4/M4V matching the sequence frame rate.',
    reverseAudio:'1× Reverse + source audio (export only)',reverseAudioLimit:'Use verified CFR video up to 30 seconds with zero-start 48 kHz stereo AAC. Remove audio effects, fades and crossfades first.',
    reverseAudioNote:'This clip is muted in preview. Its selected source audio is reversed in exported video.',
    position:'Freeze frame at playhead (silent)',fixed:'Timeline start and duration stay fixed. Changing speed changes how much of the source is used.',
    setting:'Setting',apply:'Apply',changed:'Applied clip speed or freeze frame.',reset:'1× Normal playback',unchanged:'This setting is already applied.',
    restricted:'Set the clip back to 1× before using this edit.'};
  const words=()=>document.documentElement.lang==='en'?en:ko;
  function plan(c,a,locked,fps,playhead,mode,neighbors=[],profile=null,holdOptions=null,customRate=null,curveAudio=false){
    const error=key=>({error:key});
    if(!c||!a||!['audio','video'].includes(c.kind))return error('selection');
    if(locked)return error('locked');
    if(c.avPeerId||c.audioDetached||c.audioFromVideo)return error('linked');
    if(mode!=='100'&&c.effects?.some(f=>f.type==='noiseGrain'&&f.grainAnimate===true))return error('animatedGrain');
    if(c.maskSourceSpan)return error('trackedStepLocked');
    if(mode!=='100'&&!curveMode(mode)&&mode!==CUSTOM&&mode!==HOLD&&
       (c.maskKeys?.length&&mode!=='two-step'||c.maskFrameEdits?.length||c.stabilization))return error('mask');
    const src=frame(c.sourceIn,fps), len=frame(c.duration,fps), limit=Math.floor(a.duration*fps+1e-6);
    if(c.frameInterpolation&&!['50','75','100',INTERPOLATE,THREE_QUARTER].includes(mode))return error('halfMotionConflict');
    if(interpolationMode(mode)){
      const quarter=mode===THREE_QUARTER,percent=quarter?75:50,denom=quarter?4:2;
      const count=len*percent/100,blocked=quarter?'threeQuarterLimit':'halfMotionLimit';
      if(c.frameInterpolation==='motion'&&c.ratePercent===percent)return error('unchanged');
      if(c.speedCurve||c.reverseVideo||c.freezeAt!=null||
         (c.ratePercent!=null&&c.ratePercent!==percent&&c.ratePercent!==100)||interpolationConflict(c))return error(blocked);
      const w=a.width,h=a.height;
      if(c.kind!=='video'||a.reverseSource?.fps!==fps||len<8||len>2*fps||len%denom||
         src+count>Math.min(limit,a.reverseSource.frames)||!Number.isInteger(w)||!Number.isInteger(h)||Math.min(w,h)<64||Math.min(w,h)>720||Math.max(w,h)>1280||w%2||h%2||
         w*h*(count+src%fps)*(quarter?2:1)>30_000_000)return error(blocked);
      return {percent,frameInterpolation:'motion',source:[src,src+count]};
    }
    if(curveMode(mode)||mode===HOLD||mode===CUSTOM){
      if(mode===CUSTOM&&!customValue(customRate))return error('curveCustomInvalid');
      const direction=mode===HOLD?(curveMode(c.speedCurve)?c.speedCurve:CURVE):mode===CUSTOM?CUSTOM+'-'+customRate:mode;
      if(mode!==HOLD&&c.speedCurve===direction&&!c.curveHold&&!!c.curveAudio===curveAudio)return error('unchanged');
      if(mode===HOLD&&c.maskKeys?.length)return error('curveHoldMask');
      if(active(c)&&!curveMode(c.speedCurve)||curveConflict(c))return error('curveConflict');
      if(c.kind!=='video'||a.reverseSource?.fps!==fps||len<8||len>3*fps||
         src+len>Math.min(limit,a.reverseSource.frames)||a.width*a.height*(len+src%fps)>90_000_000||
         profile&&!curveMaskFits(c,a,profile.width,profile.height,len))return error('curveLimit');
      if(mode===HOLD){
        const hold=holdOptions??{frame:frame(playhead,fps)-frame(c.start,fps),frames:4};
        const p=hold.frame,h=hold.frames;
        if(!Number.isInteger(p)||!Number.isInteger(h)||p<1||p>=len||h<2||h>12||len-p<3*h)return error('curveHoldLimit');
        if(c.curveHold?.frame===p&&c.curveHold.frames===h)return error('unchanged');
        return {speedCurve:direction,curveHold:{frame:p,frames:h},heldSource:src+curveFrame(p,len,null,direction),source:[src,src+len]};
      }
      if(curveAudio&&(48000%fps||!Number.isSafeInteger(a.reverseAudioSamples)||
          (src+len)*(48000/fps)>a.reverseAudioSamples))return error('curveAudioLimit');
      return {speedCurve:direction,...(curveAudio?{curveAudio:true}:{}),source:[src,src+len]};
    }
    if(c.speedCurve&&mode!=='100')return error('curveConflict');
    const two=twoSteps.get(mode);
    if(two){
      const start=frame(c.start,fps),end=start+len,[fast,slow]=two.rates;
      const first=len*(100-slow)/(fast-slow),usedFast=first*fast/100,usedSlow=(len-first)*slow/100;
      if(c.kind!=='video'||a.reverseSource?.fps!==fps||len<18||src+len>Math.min(limit,a.reverseSource.frames)||
         !Number.isInteger(first)||!Number.isInteger(usedFast)||!Number.isInteger(usedSlow)||
         first<=0||first>=len||usedFast+usedSlow!==len)return error(two.invalid);
      const tracked=!!c.maskKeys?.length;
      if(tracked&&(mode!=='two-step'||len>3*fps||!curveMask(c)||curveConflict(c)||
         profile&&!curveMaskFits(c,a,profile.width,profile.height,len)))return error('trackedStepLimit');
      const keys=['motionKeys','maskFrameEdits','maskSimilarity','effects'];
      if(active(c)||c.transition||c.audioCrossfade||c.stabilization||c.multicamGroup||c.trackMatte||keys.some(key=>c[key]?.length)||
         Object.keys(c.transformKeys??{}).length||c.endX!=null||c.endY!=null||
         ['fadeIn','fadeOut','audioFadeIn','audioFadeOut'].some(key=>c[key]>0)||
         neighbors.some(other=>other.transition||other.audioCrossfade||
           frame(other.start,fps)<end&&frame(other.start+other.duration,fps)>start))return error('twoStepPlain');
      const cut=src+usedFast;
      return {twoStep:[
        {startFrame:start,sourceFrame:src,length:first,rate:fast},
        {startFrame:start+first,sourceFrame:cut,length:len-first,rate:slow},
      ],source:[src,cut,src+len],...(tracked?{maskSourceSpan:{assetId:a.id,fps,startFrame:src,frames:len}}:{})};
    }
    if(mode==='reverse'||mode==='reverse-audio'){
      if(c.kind!=='video'||a.reverseSource?.fps!==fps||src+len>a.reverseSource.frames||len>3*fps||a.width*a.height*len>90_000_000)return error('reverseLimit');
      if(c.maskSimilarity?.length)return error('mask');
      const sound=mode==='reverse-audio';
      if(sound&&(48000%fps||a.width*a.height*(len+src%fps)>90_000_000||(src+len)*(48000/fps)>Math.min(a.reverseAudioSamples??0,30*48000)||
         c.audioCrossfade||c.audioFadeIn||c.audioFadeOut||c.multicamGroup||
         c.audioFX&&Object.keys(c.audioFX).length))return error('reverseAudioLimit');
      return c.reverseVideo&&!!c.reverseAudio===sound?error('unchanged'):
        {reverseVideo:true,...(sound?{reverseAudio:true}:{}),source:[src+len-1,src]};
    }
    if(mode==='freeze'){
      const delta=frame(playhead,fps)-frame(c.start,fps);
      if(c.kind!=='video'||delta<0||delta>=len)return error('freezePosition');
      const hold=c.reverseVideo?src+len-1-delta:c.freezeAt==null?src+Math.floor(delta*(c.ratePercent??100)/100):frame(c.freezeAt,fps);
      if(hold<0||hold>=limit||src+len>limit)return error('available');
      const freezeAt=hold/fps;
      if(c.freezeAt===freezeAt)return error('unchanged');
      return {freezeAt,hold};
    }
    const percent=Number(mode);
    if(!rates.includes(percent)||src+sourceFrames(len,percent)>limit)return error('available');
    if(!c.frameInterpolation&&!c.reverseVideo&&c.freezeAt==null&&(c.ratePercent??100)===percent)return error('unchanged');
    return {percent,source:[src,src+sourceFrames(len,percent)]};
  }
  function mount({get,stop,apply,notify}){
    const launch=document.getElementById('clip-retime');
    if(!launch)return;
    function node(tag,parent,id){const el=document.createElement(tag);if(id)el.id=id; parent?.append(el);return el;}
    const dialog=node('dialog',document.body,'clip-retime-dialog');dialog.setAttribute('aria-labelledby','clip-retime-title');
    const head=node('header',dialog);head.className='modal-head';
    const heading=node('h2',head,'clip-retime-title'),close=node('button',head,'clip-retime-close');close.type='button';close.textContent='×';
    const form=node('form',dialog),target=node('p',form),note=node('p',form);
    const row=node('div',form);row.className='precision-edit-row';
    const wrap=node('label',row),name=node('span',wrap),select=node('select',wrap,'clip-retime-mode');
    const options=rates.map(r=>{const o=node('option',select);o.value=String(r);o.textContent=(r/100)+'×';return o;});
    const steps=[...twoSteps].map(([mode,config])=>{const opt=node('option',select);opt.value=mode;return [opt,config];});
    const curve=node('option',select);curve.value=CURVE;
    const ascending=node('option',select);ascending.value=ASCENDING;
    const custom=node('option',select);custom.value=CUSTOM;
    const customRow=node('label',row);customRow.hidden=true;
    const customLabel=node('span',customRow),customInput=node('input',customRow,'clip-curve-custom-start');
    customInput.type='number';customInput.min='25';customInput.max='175';customInput.step='1';
    const curveHold=node('option',select);curveHold.value=HOLD;
    const holdRow=node('div',form,'clip-curve-hold-fields');holdRow.className='precision-edit-row';holdRow.hidden=true;
    const holdPos=node('label',holdRow),holdPosLabel=node('span',holdPos),holdPosition=node('input',holdPos,'clip-curve-hold-position');
    const holdSize=node('label',holdRow),holdSizeLabel=node('span',holdSize),holdFrames=node('input',holdSize,'clip-curve-hold-frames');
    for(const input of [holdPosition,holdFrames]){input.type='number';input.step='1';}
    holdPosition.min='1';holdFrames.min='2';holdFrames.max='12';
    const audioRow=node('label',form);
    const audioToggle=node('input',audioRow,'clip-curve-audio');
    audioToggle.type='checkbox';
    const audioLabel=node('span',audioRow);

    const motion=node('option',select);motion.value=INTERPOLATE;
    const motionQuarter=node('option',select);motionQuarter.value=THREE_QUARTER;
    const reverse=node('option',select);reverse.value='reverse';
    const reverseAudio=node('option',select);reverseAudio.value='reverse-audio';
    const freeze=node('option',select);freeze.value='freeze';
    const result=node('p',form,'clip-retime-status');result.setAttribute('role','status');
    const actions=node('div',form);actions.className='form-actions';
    const submit=node('button',actions,'clip-retime-apply');submit.type='submit';submit.className='primary';
    let id,projectId,available=null,checking=false;
    function status(){
      const t=words(),x=get(), valid=x.clip?.id===id&&x.projectId===projectId;
      const allowsCurveAudio=curveMode(select.value)||select.value===CUSTOM;
      audioRow.hidden=!allowsCurveAudio;audioRow.style.display=allowsCurveAudio?'':'none';
      audioToggle.disabled=!allowsCurveAudio;
      const enabledAudio=allowsCurveAudio&&audioToggle.checked;
      const out=interpolationMode(select.value)&&available!==true?{error:available===null?'halfMotionChecking':'halfMotionEngine'}:
        valid?plan(x.clip,x.asset,x.locked,x.fps,x.playhead,select.value,x.neighbors,x.profile,{frame:holdPosition.valueAsNumber,frames:holdFrames.valueAsNumber},customInput.valueAsNumber,enabledAudio):{error:'selection'};
      result.dataset.error=out.error??'';submit.disabled=!!out.error;
      const english=t===en;
      customRow.hidden=select.value!==CUSTOM;customRow.style.display=customRow.hidden?'none':'';customInput.disabled=customRow.hidden;
      holdRow.hidden=select.value!==HOLD;holdRow.style.display=holdRow.hidden?'none':'';
      for(const input of [holdPosition,holdFrames])input.disabled=holdRow.hidden;
      note.textContent=twoSteps.has(select.value)?t.twoStepNote:select.value===CUSTOM?t.curveCustomNote:curveMode(select.value)?t.curveNote:select.value===HOLD?t.curveHoldNote:interpolationMode(select.value)?t.halfMotionNote:select.value==='reverse-audio'?t.reverseAudioNote:t.fixed;
      result.textContent=out.error?t[out.error]:out.twoStep?
        (english?'Timeline frames':'타임라인 프레임')+' ('+speeds(out.twoStep.map(part=>part.rate))+'): '+out.twoStep.map(part=>part.length).join(' + ')+
        ' · '+(english?'Source boundaries: ':'원본 경계: ')+out.source.join(' → ')
        :out.curveHold?t.holdSource+' '+out.heldSource+' · '+t.holdLength+' '+out.curveHold.frames+' · '+out.source.join(' → ')
        :out.hold!=null?(english?'Source frame ':'원본 프레임 ')+out.hold
        :(english?'Source frames ':'원본 프레임 ')+out.source.join(' → ')+(out.reverseVideo?(out.reverseAudio?(english?' (inclusive; audio export only)':' (양끝 포함, 소리는 내보내기 전용)'):(english?' (inclusive; silent)':' (양끝 포함, 무음)')):(english?' (end excluded)':' (끝 제외)'));
      if(enabledAudio)note.textContent=t.curveAudioNote;
      if(!out.error&&select.value===CUSTOM)result.textContent+=' · '+customInput.value+'% → '+(200-customInput.valueAsNumber)+'%';
      return out;
    }
    function localize(){
      const t=words();audioLabel.textContent=t.curveAudio;launch.textContent=heading.textContent=t.name;
      launch.title=t.name;close.setAttribute('aria-label',t.close);close.title=t.close;
      note.textContent=t.fixed;name.textContent=t.setting;submit.textContent=t.apply;
      for(const [opt,config] of steps)opt.textContent=t[config.label];
      motion.textContent=t.halfMotion;motionQuarter.textContent=t.threeQuarterMotion;curve.textContent=t.curve;ascending.textContent=t.curveAscending;custom.textContent=t.curveCustom;customLabel.textContent=t.curveStartRate;curveHold.textContent=t.curveHold;holdPosLabel.textContent=t.holdStart;holdSizeLabel.textContent=t.holdLength;reverse.textContent=t.reverse;reverseAudio.textContent=t.reverseAudio;freeze.textContent=t.position;options[rates.indexOf(100)].textContent=t.reset;
      if(dialog.open)status();
    }
    launch.addEventListener('click',()=>{
      stop();const x=get();id=x.clip?.id;projectId=x.projectId;
      target.textContent=x.label||'';freeze.disabled=reverse.disabled=reverseAudio.disabled=curve.disabled=ascending.disabled=custom.disabled=curveHold.disabled=motion.disabled=motionQuarter.disabled=x.clip?.kind!=='video';
      for(const [opt] of steps)opt.disabled=x.clip?.kind!=='video';
      holdPosition.value=x.clip?.curveHold?.frame??Math.max(0,frame(x.playhead,x.fps)-frame(x.clip?.start??0,x.fps));
      holdFrames.value=x.clip?.curveHold?.frames??4;
      audioToggle.checked=x.clip?.curveAudio===true;
      customInput.value=curveStart(x.clip?.speedCurve)??65;
      const initialCurve=x.clip?.speedCurve?.startsWith(CUSTOM+'-')?CUSTOM:x.clip?.speedCurve;
      select.value=x.clip?.frameInterpolation?(x.clip.ratePercent===75?THREE_QUARTER:INTERPOLATE):x.clip?.curveHold?HOLD:initialCurve??(x.clip?.reverseVideo?(x.clip?.reverseAudio?'reverse-audio':'reverse'):x.clip?.freezeAt!=null?'freeze':String(x.clip?.ratePercent??100));
      dialog.showModal();localize();select.focus();
      if(available===null&&!checking){
        checking=true;
        fetch('/api/retime-capabilities').then(r=>r.ok?r.json():null)
          .then(x=>{available=x?.motionInterpolation===true;},()=>{available=false;})
          .finally(()=>{checking=false;if(dialog.open)status();});
      }
    });
    audioToggle.addEventListener('change',status);
    customInput.addEventListener('input',status);
    select.addEventListener('change',status);for(const input of [holdPosition,holdFrames])input.addEventListener('input',status);
    close.addEventListener('click',()=>dialog.close());
    form.addEventListener('submit',ev=>{
      ev.preventDefault();const out=status();if(out.error)return;
      apply(id,out);dialog.close();notify(out.maskSourceSpan?words().trackedStepDone:out.twoStep?words().twoStepDone:out.curveAudio?words().curveAudioDone:out.speedCurve?words().curveDone:words().changed);
    });
    window.addEventListener('cutstudio:language',localize);localize();
  }
  const api={active,rate,time,plan,sourceFrames,interpolationConflict,curveConflict,curveMaskFits,curveMaskFraction,stepMaskFraction,words,mount};
  if(typeof module==='object')module.exports=api;
  else window.CutStudioRetime=api;
})();
