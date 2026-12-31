
window.CutStudioFx=(()=>{
  'use strict';
  const K={search:['효과 검색','Search effects'],searchHint:['한글·영문·별칭으로 검색','Search Korean, English, or aliases'],
    reset:['기본값으로','Reset to defaults'],byDefault:['기본값','default'],favoritesOnly:['즐겨찾기만','Favorites only'],favorite:['즐겨찾기에 추가','Add to favorites'],unfavorite:['즐겨찾기에서 제거','Remove from favorites'],
    empty:['일치하는 효과가 없어요.','No matching effects.'],results:['검색 결과','Results'],
    storageWarning:['즐겨찾기를 이 세션에만 저장했어요.','Favorites saved for this session only.'],
    title:['효과 스택','Effect stack'],add:['효과 추가','Add effect'],gaussianBlur:['가우시안 블러','Gaussian Blur'],posterize:['포스터화','Posterize'],sharpen:['선명하게 (언샵 마스크)','Sharpen (unsharp mask)'],
    photoGray:['흑백','Black and white'],photoEmboss:['엠보스','Emboss'],
    privacyMosaic:['모자이크 (프라이버시)','Mosaic (privacy)'],
    mosaicSize:['블록 크기 (짧은 변 %)', 'Block size (short side %)'],
    mosaicLeft:['영역 왼쪽 (%)','Region left (%)'],mosaicTop:['영역 위쪽 (%)','Region top (%)'],
    mosaicWidth:['영역 너비 (%)','Region width (%)'],mosaicHeight:['영역 높이 (%)','Region height (%)'],
    mosaicHint:['원본 기준 고정 영역입니다. 움직이는 대상은 자동으로 추적하지 않아요. 민감한 내용은 합성 파일에서 빠짐없이 가려졌는지 확인하세요.','Fixed source region; it does not track subjects. Verify the coverage throughout the flattened export.'],
    highlightGlow:['하이라이트 글로우','Highlight glow'],glowThreshold:['밝기 임계값 (%)','Brightness threshold (%)'],
    glowRadius:['확산 반경 (레이어 px)','Spread radius (layer px)'],glowStrength:['글로우 강도 (%)','Glow strength (%)'],
    glowHint:['밝은 부분의 빛을 번지게 하되 원래 투명도는 유지해요.','Spreads light from bright regions while preserving the original transparency.'],
    noiseGrain:['노이즈 감소·필름 그레인','Noise reduction and film grain'],noiseReduction:['노이즈 감소 (%)','Noise reduction (%)'],grainAmount:['그레인 강도 (%)','Grain amount (%)'],grainSeed:['그레인 패턴 번호','Grain seed'],
    grainAnimate:['프레임마다 그레인 변경','Change grain every frame'],
    grainAnimateLimit:['전환·안정화가 없는, 시퀀스와 같은 프레임률의 1× 영상에서만 사용할 수 있어요.','Requires normal-speed video matching the sequence frame rate, without stabilization or transitions.'],
    noiseHint:['원본 알파를 유지하고 대비가 큰 경계를 보호해요. 기본 그레인은 같은 패턴 번호에서 고정돼요.','Preserves source alpha and protects strong edges. Grain is fixed by default for a given seed.'],
    lensWarp:['렌즈 왜곡·보정','Lens distortion and correction'],lensAmount:['왜곡 계수 (%)','Distortion coefficient (%)'],
    lensHint:['양수와 음수는 반대 방향으로 휘게 해요. 보정 강도는 직접 맞추며, 영상 밖은 투명하게 유지해요.','Positive and negative values bend in opposite directions. Adjust manually; out-of-source edges stay transparent.'],
    rgbCurves:['RGB 곡선·색상 휠','RGB curves and color wheels'],
    curveRed:['빨강 곡선 가운데 (%)','Red curve midpoint (%)'],curveGreen:['초록 곡선 가운데 (%)','Green curve midpoint (%)'],
    curveBlue:['파랑 곡선 가운데 (%)','Blue curve midpoint (%)'],
    shadow:['암부','Shadows'], mid:['중간톤','Midtones'], light:['명부','Highlights'],
    shadowX:['암부 온도 축','Shadow warmth'],shadowY:['암부 틴트 축','Shadow tint'],
    midX:['중간톤 온도 축','Midtone warmth'],midY:['중간톤 틴트 축','Midtone tint'],
    lightX:['명부 온도 축','Highlight warmth'],lightY:['명부 틴트 축','Highlight tint'],
    curveHint:['SDR 채널 곡선은 끝점을 유지하고 가운데를 움직입니다. 휠을 누르거나 축 값을 입력하세요. 사용을 끄면 전후를 비교할 수 있어요.','SDR channel curves hold the endpoints and move the midpoint. Pick on a wheel or type axis values. Toggle Enabled to compare.'],
    sdrGrade:['기본 색 보정 (SDR)','Basic color correction (SDR)'],
    exposure:['노출 (EV)','Exposure (EV)'],temperature:['온도 (상대값)','Temperature (relative)'],
    tint:['틴트 (상대값)','Tint (relative)'],highlights:['하이라이트 강도','Highlight strength'],
    gradeHint:['온도: 파랑 ↔ 주황 · 틴트: 초록 ↔ 자홍. 가져온 LUT는 이 효과보다 먼저 적용돼요.','Temperature: blue ↔ orange · Tint: green ↔ magenta. Imported LUTs apply before this effect.'],
    directionalBlur:['방향 블러','Directional blur'],radialBlur:['방사형 블러 (줌)','Radial blur (zoom)'],spinBlur:['방사형 블러 (회전)','Radial blur (spin)'],spinDegrees:['회전 범위 (°)','Rotation span (°)'],
    angle:['각도 (°)','Angle (°)'],length:['길이 (레이어 px)','Span (layer px)'],
    centeredVignette:['비네팅 (가장자리 어둡게)','Centered vignette'],vignetteStrength:['비네팅 강도 (%)','Vignette strength (%)'],
    binaryThreshold:['흑백 임계값','Binarize'],binCut:['임계값 코드 (0–255)','Threshold code (0–255)'],
    binAlpha:['휘도 대신 투명도 비교','Compare alpha instead of luma'],binInvert:['흑백 뒤집기','Invert black and white'],
    binHint:['BT.709 제한 휘도 코드(16–235) 또는 알파(0–255)로 흑백을 결정합니다. 기존 알파는 유지해요.','Compares BT.709 limited luma (16–235) or alpha (0–255), preserving the original alpha.'],
    rgbChannelRoute:['RGB 채널 바꾸기','RGB channel routing'],
    fromRed:['빨강 출력의 원본','Red output source'],fromGreen:['초록 출력의 원본','Green output source'],fromBlue:['파랑 출력의 원본','Blue output source'],
    routeRed:['빨강 (R)','Red (R)'],routeGreen:['초록 (G)','Green (G)'],routeBlue:['파랑 (B)','Blue (B)'],
    mirrorHorizontal:['좌우 반전','Flip horizontally'],mirrorVertical:['상하 반전','Flip vertically'],
    centerX:['중심 X (%)','Center X (%)'],centerY:['중심 Y (%)','Center Y (%)'],strength:['강도 (%)','Strength (%)'],
    blurHint:['세로·가로 긴 변 1024px 이하에서 효과를 계산합니다. 미리보기와 출력 경계가 약간 다를 수 있어요.','Blur is calculated at up to 1024 px on the long edge; preview and output edges can differ slightly.'],
    chromaKey:['크로마 키','Chroma key'],keyColor:['제거할 색','Key color'],tolerance:['색 허용 범위 (%)','Tolerance (%)'],
    softness:['경계 부드러움 (%)','Softness (%)'],spill:['초록·파랑 번짐 제거 (%)','Green/blue spill reduction (%)'],
    keyHint:['이 클립을 위 트랙에, 새 배경을 아래 트랙에 놓으세요. 피사체가 사라지면 허용 범위를 줄이세요.','Place this clip over the new background. Reduce tolerance if the subject disappears.'],
    x:['가로 반경','Horizontal radius'],y:['세로 반경','Vertical radius'],levels:['단계','Levels'],amount:['강도 (%)','Amount (%)'],radius:['반경 (픽셀)','Radius (px)'],threshold:['임계값','Threshold'],
    up:['위로','Move up'],down:['아래로','Move down'],remove:['제거','Remove'],enabled:['사용','Enabled']};
  const options={
    photoGray:{},photoEmboss:{},
    privacyMosaic:{mosaicSize:[3,50,15],mosaicLeft:[0,95,25],mosaicTop:[0,95,25],mosaicWidth:[5,100,50],mosaicHeight:[5,100,50]},
    highlightGlow:{glowThreshold:[0,100,65],glowRadius:[1,24,8],glowStrength:[0,200,70]},
    gaussianBlur:{x:[0,24,4],y:[0,24,4]},
    noiseGrain:{noiseReduction:[0,100,75],grainAmount:[0,100,0],grainSeed:[0,255,23]},
    lensWarp:{lensAmount:[-30,30,15]},
    rgbCurves:{curveRed:[5,95,50],curveGreen:[5,95,50],curveBlue:[5,95,50],
      shadowX:[-50,50,0],shadowY:[-50,50,0],midX:[-50,50,0],midY:[-50,50,0],lightX:[-50,50,0],lightY:[-50,50,0]},
    sdrGrade:{exposure:[-3,3,0],temperature:[-100,100,0],tint:[-100,100,0],highlights:[-100,100,0]},
    directionalBlur:{angle:[0,179,0],length:[0,72,18]},
    centeredVignette:{vignetteStrength:[0,100,60]},
    binaryThreshold:{binCut:[0,255,128]},
    rgbChannelRoute:{fromRed:[0,2,0],fromGreen:[0,2,1],fromBlue:[0,2,2]},
    mirrorHorizontal:{},mirrorVertical:{},
    spinBlur:{centerX:[0,100,50],centerY:[0,100,50],spinDegrees:[0,90,30]},
    radialBlur:{centerX:[0,100,50],centerY:[0,100,50],strength:[0,55,20]},
    posterize:{levels:[2,32,5]},
    sharpen:{amount:[0,200,75],radius:[1,6,1],threshold:[0,64,4]},
    chromaKey:{keyColor:[null,null,'#00ff00'],tolerance:[1,100,28],softness:[0,100,16],spill:[0,100,40]},
  };
  // Effects added by feature modules (effect-registry.js). They share this stack, its search and its limits.
  const extra=window.CutStudioEffectRegistry??null;
  for(const def of extra?.all()??[]){options[def.type]={};K[def.type]=[def.ko,def.en];}
  const sampled=f=>f.type==='directionalBlur'?f.length>0:f.type==='radialBlur'?f.strength>0:f.type==='spinBlur'&&f.spinDegrees>0;
  const curveActive=f=>f.type==='rgbCurves'&&Object.entries(options.rgbCurves).some(([k,[,,d]])=>(f[k]??d)!==d);
  const gradeActive=f=>f.type==='sdrGrade'&&Boolean(f.exposure||f.temperature||f.tint||f.highlights);
  const glow=f=>f.type==='highlightGlow'&&(f.glowStrength??70)>0&&(f.glowThreshold??65)<100;
  const rgbRoute=f=>f.type==='rgbChannelRoute'&&Object.entries(options.rgbChannelRoute).some(([k,[,,d]])=>(f[k]??d)!==d);
  const effective=f=>extra?.has(f.type)?extra.effective(f):f.enabled!==false&&(rgbRoute(f)||(f.type==='centeredVignette'&&(f.vignetteStrength??60)>0)||sampled(f)||curveActive(f)||gradeActive(f)||glow(f)||(f.type==='noiseGrain'&&Boolean((f.noiseReduction??75)||(f.grainAmount??0)))||(f.type==='lensWarp'&&(f.lensAmount??15)!==0)||(
    f.type==='keyedSoftFocus'?f.mix>0:f.type==='gaussianBlur'?Boolean(f.x||f.y):f.type==='sharpen'?f.amount>0:['posterize','chromaKey','privacyMosaic','photoGray','photoEmboss','mirrorHorizontal','mirrorVertical','binaryThreshold'].includes(f.type)));
  const tr=k=>K[k][document.documentElement.lang==='en'?1:0];
  const el=(tag,label)=>{const n=document.createElement(tag);if(label)n.textContent=label;return n;};
  const aliases=Object.freeze({
    photoGray:'무채색 그레이스케일 모노크롬 grayscale greyscale monochrome',
    photoEmboss:'양각 부조 relief stamp',
    noiseGrain:'잡음 노이즈 필름 입자 그레인 denoise noise reduction film grain',
    lensWarp:'렌즈 보정 배럴 핀쿠션 radial distortion barrel pincushion',
    privacyMosaic:'마스킹 픽셀화 검열 pixelate pixelation censor masking',
    highlightGlow:'광선 발광 빛 번짐 블룸 bloom halo light diffusion',
    gaussianBlur:'가우시안 흐림 소프트 포커스 soften soft focus',
    rgbCurves:'RGB 커브 컬러 휠 암부 중간톤 명부 채널 color wheel curves split tone',
    sdrGrade:'색보정 노출 화이트 밸런스 컬러 그레이딩 color grading colour exposure white balance tint',
    directionalBlur:'모션 블러 움직임 motion blur streak',
    centeredVignette:'비넷 비네트 가장자리 어둡게 vignette dark edges',
    binaryThreshold:'이진화 흑백 임계 휘도 마스크 threshold binarization matte',
    rgbChannelRoute:'RGB 채널 교환 배치 색상 스왑 channel mixer swap route',
    mirrorHorizontal:'좌우 거울 수평 horizontal mirror hflip',
    mirrorVertical:'상하 거울 수직 vertical mirror vflip',
    spinBlur:'회전 블러 방사형 원형 spin blur rotation rotational circular',
    radialBlur:'줌 블러 초점 확대 zoom blur zooming',
    posterize:'포스터 포스터라이즈 색상 단계 posterise color steps colour steps',
    sharpen:'샤프닝 샤픈 언샵 디테일 sharpness unsharp detail',
    chromaKey:'그린스크린 녹색 배경 제거 블루스크린 green screen green-screen blue screen keying',
    ...Object.fromEntries((extra?.all()??[]).map(def=>[def.type,def.aliases])),
  });
  const preferenceKey='cutStudioEffectFavoritesV1';
  const favoriteTypes=new Set();
  try{
    const saved=JSON.parse(localStorage.getItem(preferenceKey)||'[]');
    if(Array.isArray(saved)) for(const type of saved)if(Object.hasOwn(options,type))favoriteTypes.add(type);
  }catch{}
  const words=value=>value.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}]+/gu,' ').trim();
  const catalog=()=>Object.keys(options).map(type=>({type,labels:[...K[type]],aliases:aliases[type]??''}));
  function create(type){
    if(!Object.hasOwn(options,type))return null;
    if(extra?.has(type))return extra.create(type);
    const params=Object.fromEntries(Object.entries(options[type]).map(([key,[,,value]])=>[key,value]));
    return {type,enabled:true,...params};
  }
  const searchIndex=Object.fromEntries(Object.keys(options).map(type=>[type,words([...K[type],aliases[type]??'',type].join(' '))]));
  function matches(type,query){
    const terms=words(query),index=searchIndex[type];
    return !terms||terms.split(' ').every(term=>index.includes(term))||index.replaceAll(' ','').includes(terms.replaceAll(' ',''));
  }

  // One data-only filter shared by the native panel and the opt-in local
  // MCP adapter. The latter provides its own explicit favorite set.
  const matchingTypes=(query,favorites,only)=>Object.keys(options)
    .filter(type=>(!only||favorites.has(type))&&matches(type,query));
  function searchCatalog(language,query,declaredFavorites,favoritesOnly){
    const favorites=new Set(declaredFavorites);
    return matchingTypes(query,favorites,favoritesOnly)
      .map(type=>({type,label:K[type][language==='en'?1:0],favorite:favorites.has(type)}));
  }

  const canAnimate=(c,a,fps)=>c.kind==='video'&&a?.reverseSource?.fps===fps&&
    (c.ratePercent??100)===100&&c.freezeAt==null&&!c.speedCurve&&!c.frameInterpolation&&!c.reverseVideo&&!c.multicamGroup&&!c.stabilization&&!c.transition;
  const canVignette=(c,a,fps,workingColor=null)=>{
    if(workingColor!=null||!a||a.type!==c?.kind||a.nativeHdr10!=null||a.colorConversion!=null||
      ['frei0rStillInvert','frei0rVideoInvert','stabilization','transition','speedCurve','frameInterpolation','reverseVideo','reverseAudio','multicamGroup','layerShadow','layerOutline','layerGloss'].some(k=>c[k])||
      (c.ratePercent??100)!==100||c.freezeAt!=null)return false;
    const color=a.sourceColor??{};
    if(['smpte2084','arib-std-b67','linear'].includes(color.color_transfer)||['bt2020','smpte431','smpte432'].includes(color.color_primaries))return false;
    return c.kind==='image'&&(c.sourceIn??0)===0&&typeof a.name==='string'&&/\.png$/i.test(a.name)&&
      [undefined,'rgb24','rgba'].includes(color.pix_fmt);
  };
  function render(root,c,update,projectRate=null,asset=null,workingColor=null,ids='fx'){
    if(!root)return;
    root.querySelector('#'+ids+'-stack')?.remove();
    if(!c||!['video','image'].includes(c.kind))return;
    const choices=c.effects||[], panel=el('section');panel.className='ceiSection';panel.id=ids+'-stack';
    panel.append(el('h3',tr('title')));
    const browser=el('div');browser.className='fx-browser';
    const searchLabel=el('label',tr('search'));searchLabel.htmlFor=ids+'-search';
    const search=el('input');search.id=ids+'-search';search.type='search';search.maxLength=96;search.placeholder=tr('searchHint');search.autocomplete='off';
    const filterLabel=el('label',tr('favoritesOnly'));
    const filter=el('input');filter.id=ids+'-favorites-only';filter.type='checkbox';filterLabel.prepend(filter);
    const line=el('div');line.className='ceiActions';
    const pick=el('select');pick.id=ids+'-type';pick.setAttribute('aria-label',tr('add'));
    const star=el('button');star.type='button';star.id=ids+'-favorite';
    const push=el('button',tr('add'));push.type='button';push.id=ids+'-add';
    const status=el('p');status.className='ceiHint';status.id=ids+'-search-status';status.setAttribute('role','status');
    let sessionOnly=false;
    const syncButtons=()=>{
      const visible=Object.hasOwn(options,pick.value),fav=favoriteTypes.has(pick.value);
      push.disabled=!visible||choices.length>=8;
      star.disabled=!visible;
      star.textContent=fav?'★':'☆';star.setAttribute('aria-pressed',String(fav));
      star.title=tr(fav?'unfavorite':'favorite');star.setAttribute('aria-label',star.title);
    };
    const refresh=()=>{
      const selected=pick.value;
      const found=matchingTypes(search.value,favoriteTypes,filter.checked).filter(type=>type!=='centeredVignette'||canVignette(c,asset,projectRate,workingColor));
      const visible=found.includes(selected)?selected:found[0];
      pick.replaceChildren();
      for(const type of found){const o=el('option',tr(type));o.value=type;pick.append(o);}
      if(!found.length){const o=el('option',tr('empty'));o.value='';pick.append(o);}
      pick.disabled=!found.length;
      pick.value=visible||'';
      status.textContent=(found.length?`${tr('results')}: ${found.length}`:tr('empty'))+(sessionOnly?' '+tr('storageWarning'):'');
      syncButtons();
    };
    search.addEventListener('input',refresh);filter.addEventListener('change',refresh);pick.addEventListener('change',syncButtons);
    star.addEventListener('click',()=>{
      const type=pick.value;if(!Object.hasOwn(options,type))return;
      if(favoriteTypes.has(type))favoriteTypes.delete(type);else favoriteTypes.add(type);
      try{localStorage.setItem(preferenceKey,JSON.stringify([...favoriteTypes]));sessionOnly=false;}catch{sessionOnly=true;}
      refresh();
    });
    push.addEventListener('click',()=>{
      const effect=create(pick.value);
      if(choices.length>=8||!effect||effect.type==='centeredVignette'&&!canVignette(c,asset,projectRate,workingColor))return;
      update(c.id,{effects:[...choices,effect]});
    });
    line.append(pick,star,push);browser.append(searchLabel,search,filterLabel,line,status);panel.append(browser);
    refresh();
    for(const [i,f] of choices.entries()){
      if(!Object.hasOwn(options,f.type))continue;
      const row=el('fieldset');row.className='fx-row';row.dataset.fxType=f.type;
      row.append(el('legend',tr(f.type)));
      const change=p=>update(c.id,{effects:choices.map((x,j)=>i===j?{...x,...p}:x)});
      const active=el('input');active.type='checkbox';active.checked=f.enabled!==false;active.className='fx-enabled';active.addEventListener('change',()=>change({enabled:active.checked}));
      const enabled=el('label',tr('enabled'));enabled.prepend(active);row.append(enabled);
      if(f.type==='chromaKey'||f.type==='directionalBlur'||f.type==='radialBlur'||f.type==='spinBlur'||f.type==='sdrGrade'){
        const hint=el('p',tr(f.type==='chromaKey'?'keyHint':f.type==='sdrGrade'?'gradeHint':'blurHint'));hint.className='ceiHint';row.append(hint);
      }
      if(['privacyMosaic','highlightGlow','lensWarp','noiseGrain'].includes(f.type)){const hint=el('p',tr(f.type==='highlightGlow'?'glowHint':f.type==='lensWarp'?'lensHint':f.type==='noiseGrain'?'noiseHint':'mosaicHint'));hint.className='ceiHint';row.append(hint);}
      if(f.type==='noiseGrain'&&c.kind==='video'){
        const animation=el('input');animation.type='checkbox';animation.checked=f.grainAnimate===true;
        animation.dataset.fxField='grainAnimate';
        animation.disabled=!animation.checked&&!canAnimate(c,asset,projectRate);
        const setting=el('label',tr('grainAnimate'));setting.prepend(animation);
        if(animation.disabled)setting.title=tr('grainAnimateLimit');
        animation.addEventListener('change',()=>change({grainAnimate:animation.checked?true:undefined}));
        row.append(setting);
      }
      if(f.type==='rgbCurves'){
        const hint=el('p',tr('curveHint'));hint.className='ceiHint';row.append(hint);
        const svg=(name,attrs)=>{
          const node=document.createElementNS('http://www.w3.org/2000/svg',name);
          for(const [k,v] of Object.entries(attrs))node.setAttribute(k,v);
          return node;
        };
        const graph=svg('svg',{viewBox:'0 0 100 100',width:'96',height:'96','aria-hidden':'true',style:'display:block;background:#161924;border:1px solid #4b5166;margin:4px'});
        graph.append(svg('path',{d:'M0 100L100 0 M50 0V100 M0 50H100',stroke:'#505368',fill:'none'}));
        for(const [key,color] of [['curveRed','#ff7582'],['curveGreen','#7efaad'],['curveBlue','#8bafff']]){
          graph.append(svg('polyline',{points:'0,100 50,'+(100-(f[key]??50))+' 100,0',fill:'none',stroke:color,'stroke-width':'1.6'}));
        }
        row.append(graph);
        const wheels=el('div');wheels.className='ceiActions';
        for(const tone of ['shadow','mid','light']){
          const wrap=el('span',tr(tone));wrap.style.cssText='display:grid;justify-items:center;gap:3px;';
          const wheel=el('button');wheel.type='button';wheel.dataset.fxWheel=tone;
          wheel.setAttribute('aria-label',tr(tone)+' · '+tr('rgbCurves'));
          wheel.style.cssText='position:relative;width:42px;height:42px;padding:0;border-radius:50%;background:conic-gradient(from 0deg,#db61cd,#e9a54c,#69bd7a,#5e88df,#db61cd)';
          const pin=el('span');pin.style.cssText='position:absolute;width:7px;height:7px;pointer-events:none;border:2px solid #fff;border-radius:50%;background:#23232e;transform:translate(-50%,-50%)';
          pin.style.left=(50+(f[tone+'X']??0)*.8)+'%';pin.style.top=(50-(f[tone+'Y']??0)*.8)+'%';wheel.append(pin);
          wheel.addEventListener('click',e=>{
            if(!e.detail)return; // labeled numeric controls are the keyboard input path
            const box=wheel.getBoundingClientRect(),x=2*(e.clientX-box.left)/box.width-1,y=1-2*(e.clientY-box.top)/box.height;
            const m=Math.max(1,Math.hypot(x,y));
            change({[tone+'X']:Math.round(50*x/m),[tone+'Y']:Math.round(50*y/m)});
          });
          wrap.append(wheel);wheels.append(wrap);
        }
        row.append(wheels);
      }
      if(f.type==='binaryThreshold'){
        row.append(el('p',tr('binHint')));
        for(const key of ['binAlpha','binInvert']){
          const field=el('label',tr(key)), input=el('input');input.type='checkbox';
          input.dataset.fxField=key;input.checked=f[key]===true;
          input.addEventListener('change',()=>change({[key]:input.checked}));field.prepend(input);row.append(field);
        }
      }
      if(extra?.has(f.type))extraFields(row,extra.normalize(f),change);
      for(const [k,[lo,hi,fallback]] of Object.entries(options[f.type])){
        if(f.type==='rgbChannelRoute'){
          const field=el('label',tr(k)), select=el('select');select.dataset.fxField=k;
          for(const [i,key] of ['routeRed','routeGreen','routeBlue'].entries()){
            const option=el('option',tr(key));option.value=i;select.append(option);
          }
          select.value=f[k]??fallback;select.addEventListener('change',()=>change({[k]:Number(select.value)}));
          field.append(select);row.append(field);continue;
        }
        const field=el('label',tr(k)), input=el('input');input.type='number';input.className='fx-field';input.dataset.fxField=k;
        if(k==='keyColor'){
          input.type='color';input.value=f[k]??fallback;
          input.addEventListener('change',()=>change({[k]:input.value}));
        }else{
          const precision=k==='exposure'?10:1;
          input.min=lo;input.max=hi;input.step=1/precision;input.value=f[k]??fallback;input.title=`${lo}~${hi} · ${tr('byDefault')} ${fallback}`;
          input.addEventListener('change',()=>{if(Number.isFinite(input.valueAsNumber))change({[k]:Math.max(lo,Math.min(hi,Math.round(input.valueAsNumber*precision)/precision))});});
        }
        field.append(input);row.append(field);
      }
      const buttons=el('div');buttons.className='ceiActions';
      for(const [k,delta] of [['up',-1],['down',1],['remove',0]]){
        const b=el('button',tr(k));b.type='button';b.dataset.fxAction=k;b.disabled=delta!==0&&(i+delta<0||i+delta>=choices.length);
        b.addEventListener('click',()=>{
          const next=choices.slice();if(delta)[next[i],next[i+delta]]=[next[i+delta],next[i]];else next.splice(i,1);
          update(c.id,{effects:next});
        });buttons.append(b);
      }
      const reset=el('button',tr('reset'));reset.type='button';reset.dataset.fxAction='reset';
      reset.addEventListener('click',()=>update(c.id,{effects:choices.map((x,j)=>i===j?{...create(f.type),enabled:x.enabled!==false}:x)}));
      buttons.append(reset);row.append(buttons);panel.append(row);
    }
    root.append(panel);
  }
  function extraFields(row,f,change){
    const def=extra.get(f.type),en=document.documentElement.lang==='en';
    if(def.exact===false){const hint=el('p',en?'The preview is approximate; the export is exact.':'미리보기는 근사값이고, 내보낸 결과가 정확해요.');hint.className='ceiHint';row.append(hint);}
    if(def.hint){const hint=el('p',def.hint[en?1:0]);hint.className='ceiHint';row.append(hint);}
    for(const [key,p] of Object.entries(def.params)){
      const kind=p.kind??'number',field=el('label',(en?p.en:p.ko)+(p.unit?' ('+p.unit+')':''));
      const input=el(kind==='select'?'select':'input');input.dataset.fxField=key;
      if(kind==='select')for(const [value,ko,label] of p.choices){const o=el('option',en?label:ko);o.value=value;input.append(o);}
      else input.type=kind==='toggle'?'checkbox':kind;
      if(kind==='toggle')input.checked=f[key];else input.value=f[key];
      if(kind==='number'){input.className='fx-field';input.min=p.min;input.max=p.max;input.step=p.step??1;input.title=`${p.min}~${p.max}${p.unit?' '+p.unit:''} · ${tr('byDefault')} ${p.value}`;}
      input.addEventListener('change',()=>{
        const value=kind==='toggle'?input.checked:kind==='number'?input.valueAsNumber:input.value;
        if(kind==='number'&&!Number.isFinite(value)){input.value=f[key];return;}
        change({[key]:extra.normalize({...f,[key]:value})[key]});
      });
      if(kind==='toggle')field.prepend(input);else field.append(input);
      row.append(field);
    }
  }
  let gl,canvas,w=0,h=0,prog,src,targets,glowScratch,framebuffer,U,failed=false;
  function makeTex(){
    const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    return t;
  }
  function init(){
    canvas=document.createElement('canvas');gl=canvas.getContext('webgl2',{alpha:true,premultipliedAlpha:false,preserveDrawingBuffer:true});
    if(!gl)throw Error('no GL');
    const shader=(kind,code)=>{const s=gl.createShader(kind);gl.shaderSource(s,code);gl.compileShader(s);return s;};
    prog=gl.createProgram();
    gl.attachShader(prog,shader(gl.VERTEX_SHADER,'#version 300 es\nout vec2 uv;void main(){vec2 p=vec2(float(gl_VertexID&1),float(gl_VertexID>>1));uv=p;gl_Position=vec4(p*2.-1.,0.,1.);}'));
    gl.attachShader(prog,shader(gl.FRAGMENT_SHADER,'#version 300 es\nprecision highp float;precision highp int;in vec2 uv;uniform sampler2D tex;uniform sampler2D glowBase;uniform ivec2 glowStep;uniform int glowRadius;uniform int op;uniform vec2 offs;uniform float levels;uniform float threshold;uniform vec3 keyRgb;uniform vec4 keySettings;uniform vec2 blurCenter;uniform vec4 sdrGrade;uniform vec3 curveMid;uniform vec3 wheelX;uniform vec3 wheelY;uniform vec4 mosaicBounds;uniform vec2 mosaicGrid;out vec4 c;vec3 toLinear(vec3 p){return mix(pow((p+.055)/1.055,vec3(2.4)),p/12.92,lessThanEqual(p,vec3(.04045)));}vec3 toCode(vec3 p){p=clamp(p,0.,1.);return mix(1.055*pow(p,vec3(1./2.4))-.055,12.92*p,lessThanEqual(p,vec3(.0031308)));}vec3 grade(vec3 p){vec3 luma=vec3(.2126,.7152,.0722);float warm=.6*sdrGrade.y,mag=sdrGrade.z;vec3 wb=exp2(vec3(warm+.4*mag,-.35*mag,-warm+.4*mag));vec3 v=toLinear(p)*wb*(exp2(sdrGrade.x)/dot(wb,luma));return toCode(v*exp2(1.25*sdrGrade.w*smoothstep(.18,.88,dot(v,luma))));}vec4 pm(vec4 a){return vec4(a.rgb*a.a,a.a);}vec4 atPM(ivec2 p,ivec2 s){return pm(texelFetch(tex,clamp(p,ivec2(0),s-ivec2(1)),0));}vec4 premultTap(vec2 at){ivec2 s=textureSize(tex,0);vec2 f=at*vec2(s)-.5;ivec2 p=ivec2(floor(f));vec2 d=fract(f);return mix(mix(atPM(p,s),atPM(p+ivec2(1,0),s),d.x),mix(atPM(p+ivec2(0,1),s),atPM(p+ivec2(1),s),d.x),d.y);}vec3 tap(vec4 p,vec2 at){if(any(lessThan(at,vec2(0.)))||any(greaterThan(at,vec2(1.))))return p.rgb;vec4 a=texture(tex,at);return mix(p.rgb,a.rgb,a.a);}void main(){vec4 p=texture(tex,uv);if(op==1){vec4 sum=vec4(0.);float n=0.;for(int k=-12;k<=12;k++){float f=float(k);float weight=exp(-0.5*f*f/16.);vec4 a=texture(tex,uv+offs*f);sum+=vec4(a.rgb*a.a,a.a)*weight;n+=weight;}sum/=n;c=vec4(sum.a>0.00001?sum.rgb/sum.a:vec3(0.),sum.a);}else if(op==2){c=vec4(floor(p.rgb*levels+0.5)/levels,p.a);}else if(op==3){vec2 dx=vec2(offs.x,0.),dy=vec2(0.,offs.y);vec3 diff=p.rgb-(tap(p,uv+dx)+tap(p,uv-dx)+tap(p,uv+dy)+tap(p,uv-dy))*0.25;c=vec4(clamp(p.rgb+levels*diff*step(vec3(threshold-0.000001),abs(diff)),0.,1.),p.a);}else if(op==4){vec3 d=abs(p.rgb-keyRgb);float dist=max(d.r,max(d.g,d.b));float matte=keySettings.y>0.?clamp((dist-keySettings.x)/keySettings.y,0.,1.):float(dist>keySettings.x+0.0000001);if(keySettings.w==1.)p.g-=max(p.g-max(p.r,p.b),0.)*keySettings.z;else if(keySettings.w==2.)p.b-=max(p.b-max(p.r,p.g),0.)*keySettings.z;c=vec4(p.rgb,p.a*matte);}else if(op==5){c=premultTap(uv);}else if(op==6||op==7){vec4 a=vec4(0.);for(int k=0;k<=6;k++){float t=float(k)/6.;vec2 d=op==6?offs*(t-.5):(blurCenter-uv)*(t*levels);a+=texture(tex,uv+d);}a/=7.;c=vec4(a.a>0.00001?a.rgb/a.a:vec3(0.),a.a);}else if(op==24){ivec2 size=textureSize(tex,0),xy=ivec2(uv*vec2(size));p=texelFetch(tex,xy,0);vec2 d=(2.*vec2(xy)+1.-vec2(size))/vec2(size);float gain=1.-levels*.5*dot(d,d);c=vec4(floor(p.rgb*255.*gain+.5)/255.,p.a);}else if(op==23){float v=offs.x>.5?floor(p.a*255.+.5):floor(16.5+219.*dot(p.rgb,vec3(.2126,.7152,.0722)));float k=step(levels,v);if(offs.y>.5)k=1.-k;c=vec4(vec3(k),p.a);}else if(op==22){c=vec4(p[int(offs.x)],p[int(offs.y)],p[int(levels)],p.a);}else if(op==20||op==21){ivec2 size=textureSize(tex,0),q=ivec2(uv*vec2(size));if(op==20)q.x=size.x-1-q.x;else q.y=size.y-1-q.y;c=texelFetch(tex,q,0);}else if(op==19){vec2 d=uv-blurCenter;vec4 a=vec4(0.);for(int k=0;k<7;k++){float theta=(float(k)/6.-.5)*levels;float co=cos(theta),si=sin(theta);vec2 at=blurCenter+vec2(co*d.x-si*d.y*offs.y,si*d.x*offs.x+co*d.y);a+=texture(tex,at);}a/=7.;c=vec4(a.a>0.00001?a.rgb/a.a:vec3(0.),a.a);}else if(op==8){c=vec4(grade(p.rgb),p.a);}else if(op==9){vec2 size=vec2(textureSize(tex,0));vec2 xy=floor(vec2(uv.x,1.-uv.y)*size);vec2 local=xy-mosaicBounds.xy;if(any(lessThan(local,vec2(0.)))||any(greaterThanEqual(xy,mosaicBounds.zw))){c=p;}else{ivec2 span=ivec2(mosaicBounds.zw-mosaicBounds.xy), grid=ivec2(mosaicGrid);ivec2 up=(grid*65536+span/2)/span;ivec2 dn=(span*65536+grid/2)/grid;ivec2 cell=min(grid-1,(ivec2(local)*up+up/2)/65536);ivec2 at=ivec2(mosaicBounds.xy)+min(span-1,(cell*dn+dn/2)/65536);ivec2 q=ivec2(at.x,int(size.y)-1-at.y);c=texelFetch(tex,q,0);}}else if(op==10){float peak=max(max(p.r,p.g),p.b);c=vec4(p.rgb*p.a*clamp((peak-threshold)/max(1./255.,1.-threshold),0.,1.),1.);}else if(op==11){ivec2 size=textureSize(tex,0),xy=ivec2(uv*vec2(size));vec3 sum=vec3(0.);for(int k=-24;k<=24;k++){if(abs(k)>glowRadius)continue;ivec2 t=xy+k*glowStep;t=ivec2(t.x<0?-1-t.x:t.x,t.y<0?-1-t.y:t.y);t=ivec2(t.x>=size.x?2*size.x-t.x-1:t.x,t.y>=size.y?2*size.y-t.y-1:t.y);sum+=texelFetch(tex,t,0).rgb;}c=vec4(sum/float(2*glowRadius+1),1.);}else if(op==12){vec4 base=texture(glowBase,uv);c=vec4(clamp(base.rgb+levels*p.rgb,0.,1.),base.a);}else if(op==13){vec2 size=vec2(textureSize(tex,0));vec2 d=(uv-.5)*size;float r2=4.*dot(d,d)/dot(size,size);ivec2 pos=ivec2(floor(size*.5+d*(1.+levels*r2)));if(any(lessThan(pos,ivec2(0)))||any(greaterThanEqual(pos,ivec2(size))))c=vec4(0.);else c=texelFetch(tex,pos,0);}else if(op==14){ivec2 size=textureSize(tex,0);ivec2 xy=ivec2(uv*vec2(size));p=texelFetch(tex,xy,0);if(p.a==0.){c=vec4(0.);}else{vec3 diff=vec3(0.);for(int i=0;i<4;++i){ivec2 d=i==0?ivec2(-1,0):i==1?ivec2(1,0):i==2?ivec2(0,-1):ivec2(0,1);vec4 v=texelFetch(tex,clamp(xy+d,ivec2(0),size-ivec2(1)),0);vec3 q=v.rgb-p.rgb;vec3 z=abs(q);if(v.a>=254./255.&&max(z.r,max(z.g,z.b))<28.01/255.)diff+=q;}int t=(73*xy.x+137*(size.y-1-xy.y)+int(offs.y))%4093;float n=(float((t*(t+17))%4093)/4092.*2.-1.)*offs.x*24./255.;c=vec4(clamp(floor((p.rgb+diff*levels*.25+n)*255.+.50001)/255.,0.,1.),p.a);}}else if(op==15){vec3 lum=vec3(.2126,.7152,.0722);float l=dot(p.rgb,lum);vec3 w=clamp(1.-abs(vec3(l)-vec3(.16,.50,.84))/.16,0.,1.);w=w*w*(3.-2.*w);float x=dot(w,wheelX),y=dot(w,wheelY);vec3 d=vec3(x+.5*y,-.7*y,-x+.5*y);vec3 v=mix(2.*curveMid*p.rgb,curveMid+2.*(1.-curveMid)*(p.rgb-.5),greaterThan(p.rgb,vec3(.5)));c=vec4(clamp(v+.24*(d-dot(d,lum)),0.,1.),p.a);}else if(op==16||op==17){ivec2 size=textureSize(tex,0),xy=ivec2(uv*vec2(size));p=texelFetch(tex,xy,0);vec3 k=vec3(.2126,.7152,.0722);float r=dot(p.rgb,k);if(op==17){vec4 a=texelFetch(tex,clamp(xy+ivec2(1,-1),ivec2(0),size-ivec2(1)),0),b=texelFetch(tex,clamp(xy+ivec2(-1,1),ivec2(0),size-ivec2(1)),0);r=128./255.+(a.a>0.?dot(a.rgb,k):r)-(b.a>0.?dot(b.rgb,k):r);}c=vec4(vec3(clamp(floor(r*255.+.50001)/255.,0.,1.)),p.a);}else if(op==18){ivec2 size=textureSize(tex,0),xy=ivec2(uv*vec2(size));p=texelFetch(tex,xy,0);ivec2 d=ivec2(offs);vec3 sum=vec3(0.);for(int i=0;i<4;i++){ivec2 step=i==0?ivec2(d.x,0):i==1?ivec2(-d.x,0):i==2?ivec2(0,d.y):ivec2(0,-d.y);vec4 n=texelFetch(tex,clamp(xy+step,ivec2(0),size-ivec2(1)),0);sum+=(n.rgb-p.rgb)*n.a;}c=vec4(clamp(floor((p.rgb+levels*sum/8.)*255.+.50001)/255.,0.,1.),p.a);}else{c=p;}}'));
    gl.linkProgram(prog);if(!gl.getProgramParameter(prog,gl.LINK_STATUS))throw Error('failed filter program');
    gl.useProgram(prog);U=Object.fromEntries(['op','offs','levels','threshold','keyRgb','keySettings','blurCenter','sdrGrade','curveMid','wheelX','wheelY','mosaicBounds','mosaicGrid','glowBase','glowStep','glowRadius'].map(k=>[k,gl.getUniformLocation(prog,k)]));
    src=makeTex();targets=[makeTex(),makeTex()];gl.uniform1i(U.glowBase,1);framebuffer=gl.createFramebuffer();
  }
  function applyNative(media,aw,ah,scale,effects,focusScale=scale,clipFrame=0,{limit=null,full=false}={}){
    if(failed||!effects.some(effective))return media;
    try{
      if(!gl)init();
      // `full` asks for exactly this size; otherwise the limit can only lower the usual preview size.
      const cap=full?limit:Math.min(limit??1280,effects.some(f=>effective(f)&&sampled(f))?1024:1280);
      const ratio=Math.min(1,cap/Math.max(aw,ah)), W=Math.max(1,Math.round(aw*ratio)),H=Math.max(1,Math.round(ah*ratio));
      const newGlow=!glowScratch&&effects.some(f=>effective(f)&&glow(f));
      if(newGlow)glowScratch=[makeTex(),makeTex()];
      if(w!==W||h!==H||newGlow){
        w=canvas.width=W;h=canvas.height=H;gl.viewport(0,0,w,h);
        for(const t of [...targets,...(glowScratch??[])]){gl.bindTexture(gl.TEXTURE_2D,t);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,null);}
      }
      gl.bindTexture(gl.TEXTURE_2D,src);gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,true);
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,media);
      let from=src,index=0;
      function pass(op,dx=0,dy=0,lev=1,destination=null,threshold=0){
        gl.bindFramebuffer(gl.FRAMEBUFFER,destination?framebuffer:null);
        if(destination)gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,destination,0);
        gl.bindTexture(gl.TEXTURE_2D,from);gl.uniform1i(U.op,op);gl.uniform2f(U.offs,dx,dy);gl.uniform1f(U.levels,lev);gl.uniform1f(U.threshold,threshold);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);
        if(destination)from=destination;
      }
      for(const f of effects){
        if(!effective(f))continue;
        if(f.type==='gaussianBlur'){
          if(f.x>0)pass(1,f.x/Math.max(1,aw*scale)/4,0,1,targets[index++%2]);
          if(f.y>0)pass(1,0,f.y/Math.max(1,ah*scale)/4,1,targets[index++%2]);
        }else if(f.type==='keyedSoftFocus'){
          const ow=Math.max(2,Math.round(aw*focusScale/2)*2),oh=Math.max(2,Math.round(ah*focusScale/2)*2);
          pass(18,Math.round(4*W/ow),Math.round(4*H/oh),f.mix,targets[index++%2]);
        }else if(f.type==='highlightGlow'){
          const outW=Math.max(2,Math.round(aw*scale/2)*2),outH=Math.max(2,Math.round(ah*scale/2)*2);
          const r=Math.min(f.glowRadius??8,Math.floor(outW/2),Math.floor(outH/2));
          const rx=Math.min(Math.floor(W/2),Math.round(r*W/outW)),ry=Math.min(Math.floor(H/2),Math.round(r*H/outH));
          gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,from);gl.activeTexture(gl.TEXTURE0);
          pass(10,0,0,1,glowScratch[0],(f.glowThreshold??65)/100);
          for(let k=0;k<2;k++){
            gl.uniform1i(U.glowRadius,rx);gl.uniform2i(U.glowStep,1,0);pass(11,0,0,1,glowScratch[1]);
            gl.uniform1i(U.glowRadius,ry);gl.uniform2i(U.glowStep,0,1);pass(11,0,0,1,glowScratch[0]);
          }
          pass(12,0,0,(f.glowStrength??70)/100,targets[index++%2]);
          gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,null);gl.activeTexture(gl.TEXTURE0);
        }else if(f.type==='centeredVignette'){
          pass(24,0,0,(f.vignetteStrength??60)/100,targets[index++%2]);
        }else if(f.type==='binaryThreshold'){
          pass(23,f.binAlpha===true?1:0,f.binInvert===true?1:0,f.binCut??128,targets[index++%2]);
        }else if(f.type==='rgbChannelRoute'){
          pass(22,f.fromRed??0,f.fromGreen??1,f.fromBlue??2,targets[index++%2]);
        }else if(f.type==='mirrorHorizontal'||f.type==='mirrorVertical'){
          pass(f.type==='mirrorHorizontal'?20:21,0,0,1,targets[index++%2]);
        }else if(f.type==='photoGray'||f.type==='photoEmboss'){
          pass(f.type==='photoGray'?16:17,0,0,1,targets[index++%2]);
        }else if(f.type==='noiseGrain'){
          const phase=(93*(f.grainSeed??23)+(f.grainAnimate===true?307*clipFrame:0))%4093;
          pass(14,(f.grainAmount??0)/100,phase,(f.noiseReduction??75)/100,targets[index++%2]);
        }else if(f.type==='lensWarp'){
          pass(13,0,0,(f.lensAmount??15)/100,targets[index++%2]);
        }else if(f.type==='privacyMosaic'){
          const value=k=>{const [low,high,d]=options.privacyMosaic[k];return Number.isFinite(f[k])?Math.max(low,Math.min(high,Math.round(f[k]))):d;};
          const px=(x,n)=>Math.floor((x*n+50)/100);
          const left=value('mosaicLeft'),top=value('mosaicTop');
          const x=Math.min(W-1,px(left,W)),y=Math.min(H-1,px(top,H));
          const r=Math.min(W,Math.max(x+1,px(left+value('mosaicWidth'),W)));
          const b=Math.min(H,Math.max(y+1,px(top+value('mosaicHeight'),H)));
          const block=Math.max(2,px(value('mosaicSize'),Math.min(W,H)));
          gl.uniform4f(U.mosaicBounds,x,y,r,b);
          gl.uniform2f(U.mosaicGrid,Math.max(1,Math.floor((r-x)/block)),Math.max(1,Math.floor((b-y)/block)));
          pass(9,0,0,1,targets[index++%2]);
        }else if(f.type==='rgbCurves'){
          gl.uniform3f(U.curveMid,(f.curveRed??50)/100,(f.curveGreen??50)/100,(f.curveBlue??50)/100);
          gl.uniform3f(U.wheelX,(f.shadowX??0)/100,(f.midX??0)/100,(f.lightX??0)/100);
          gl.uniform3f(U.wheelY,(f.shadowY??0)/100,(f.midY??0)/100,(f.lightY??0)/100);
          pass(15,0,0,1,targets[index++%2]);
        }else if(f.type==='sdrGrade'){
          gl.uniform4f(U.sdrGrade,f.exposure||0,(f.temperature||0)/100,(f.tint||0)/100,(f.highlights||0)/100);
          pass(8,0,0,1,targets[index++%2]);
        }else if(f.type==='directionalBlur'||f.type==='radialBlur'||f.type==='spinBlur'){
          pass(5,0,0,1,targets[index++%2]); // premultiplied intermediate; don't filter hidden RGB.
          if(f.type==='directionalBlur'){
            const a=f.angle*Math.PI/180;
            pass(6,Math.cos(a)*f.length/Math.max(2,Math.round(aw*scale/2)*2),
              -Math.sin(a)*f.length/Math.max(2,Math.round(ah*scale/2)*2),1,targets[index++%2]);
          }else{
            gl.uniform2f(U.blurCenter,f.centerX/100,1-f.centerY/100);
            if(f.type==='spinBlur'){
              const aspect=Math.max(2,Math.round(aw*scale/2)*2)/Math.max(2,Math.round(ah*scale/2)*2);
              pass(19,aspect,1/aspect,f.spinDegrees*Math.PI/180,targets[index++%2]);
            }else pass(7,0,0,f.strength/100,targets[index++%2]);
          }
        }else if(f.type==='posterize')pass(2,0,0,Math.max(1,f.levels-1),targets[index++%2]);
        else if(f.type==='sharpen')pass(3,f.radius/Math.max(2,Math.round(aw*scale/2)*2),
          f.radius/Math.max(2,Math.round(ah*scale/2)*2),f.amount/100,targets[index++%2],f.threshold/255);
        else if(f.type==='chromaKey'){
          const hex=/^#[0-9a-f]{6}$/i.test(f.keyColor)?f.keyColor:'#00ff00';
          const [r,g,b]=[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16));
          const mode=g>=Math.max(r,b)+32?1:b>=Math.max(r,g)+32?2:0;
          gl.uniform3f(U.keyRgb,r/255,g/255,b/255);
          gl.uniform4f(U.keySettings,f.tolerance/100,f.softness/100,f.spill/100,mode);
          pass(4,0,0,1,targets[index++%2]);
        }
      }
      pass(0);
      if(effects.some(f=>f.type==='privacyMosaic'&&effective(f))&&(gl.isContextLost()||gl.getError()!==gl.NO_ERROR))return media;
      return canvas;
    }catch{failed=true;return media;}
  }
  let handoff;
  // Runs built-in GL effects and registered effects in stack order. Returning the
  // input object itself tells the compositor that the stack could not be previewed.
  function apply(media,aw,ah,scale,effects,focusScale=scale,clipFrame=0,context={}){
    if(!extra||!effects.some(f=>extra.has(f.type)&&extra.effective(f)))
      return applyNative(media,aw,ah,scale,effects.filter(f=>!extra?.has(f.type)),focusScale,clipFrame,context);
    let current=media,run=[];
    const flush=()=>{
      const rows=run;run=[];
      if(!rows.some(effective))return true;
      const next=applyNative(current,aw,ah,scale,rows,focusScale,clipFrame,context);
      if(next===current)return false;
      handoff??=document.createElement('canvas');handoff.width=next.width;handoff.height=next.height;
      handoff.getContext('2d').drawImage(next,0,0);current=handoff;return true;
    };
    for(const f of effects){
      if(!extra.has(f.type)){run.push(f);continue;}
      if(!extra.effective(f))continue;
      if(!flush())return media;
      let next=null;
      try{next=extra.apply(current,f,{sourceWidth:aw,sourceHeight:ah,scale,frame:clipFrame,fps:context.fps,clip:context.clip,limit:context.limit});}catch(error){console.error('[effect]',f.type,error);}
      if(!next)return media;
      current=next;
    }
    return flush()?current:media;
  }
  return Object.freeze({render,apply,effective,catalog,create,searchCatalog,canVignette});
})();
