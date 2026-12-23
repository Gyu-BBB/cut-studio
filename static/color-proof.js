(() => {
  'use strict';
  const words={
    ko:{title:'원본 ICC · sRGB 프루프',detail:'이 미리보기만 sRGB로 변환합니다. 프로젝트 작업 색공간이나 출력은 바뀌지 않아요. 화면 미리보기는 알려진 sRGB/Display P3 ICC의 불투명 RGB8 PNG만 지원해요. RGB16 PNG는 아래 저장 버튼을 사용하세요.',
      button:'원본 확인 · sRGB 프루프 보기',loading:'원본 ICC를 확인하고 있어요…',ready:'원본 ICC: {0} · 프루프: sRGB (ColorSync, 상대 색도계)',preview:'sRGB 프루프',
      format:'이 파일 형식은 프루프를 지원하지 않아요.',untagged:'내장 ICC가 없어 색공간을 가정하지 않았어요.',unverified:'알 수 없는 ICC는 읽어서 변환하지 않아요.',
      mode:'애니메이션, 투명도, 고심도 및 일반 RGB8이 아닌 PNG는 지원하지 않아요.',size:'8 MiB 및 변당 2048픽셀 이내의 PNG만 프루프를 지원해요.',
      signal:'충돌하거나 별도의 색공간 신호가 있어 프루프하지 않았어요.',malformed:'PNG 또는 ICC 구조를 확인하지 못했어요.',engine:'로컬 ColorSync 프루프를 만들지 못했어요.',busy:'다른 프루프가 진행 중이에요. 다시 시도하세요.'},
    en:{title:'Source ICC · sRGB proof',detail:'This proof only changes the source preview, not the project working space or exports. The screen preview supports opaque RGB8 PNG with a known sRGB/Display P3 ICC. Use the separate download button for RGB16 PNG.',
      button:'Check source and view sRGB proof',loading:'Checking the source ICC…',ready:'Source ICC: {0} · Proof: sRGB (ColorSync, relative colorimetric)',preview:'sRGB proof',
      format:'This file format cannot be soft-proofed.',untagged:'No embedded ICC. A source space was not assumed.',unverified:'This unknown ICC was not used for conversion.',
      mode:'Animated, transparent, high-bit-depth, and other non-RGB8 PNG files are unsupported.',size:'Proofing is limited to PNGs of 8 MiB and at most 2048 pixels per side.',
      signal:'Conflicting or separate color signaling prevents proofing.',malformed:'The PNG or ICC structure could not be verified.',engine:'The local ColorSync proof could not be produced.',busy:'Another proof is running. Try again.'},
  };
  const $=id=>document.getElementById('icc-proof-'+id);
  const panel=$('section'),button=$('start'),result=$('image'),status=$('status');
  let asset=null,epoch=0,epoch16=0,url=null,last=null;
  const w=()=>words[document.documentElement.lang==='en'?'en':'ko'];
  function say(key,name){last=[key,name];status.textContent=key?(w()[key]??w().engine).replace('{0}',()=>name??''):'';}
  const p16={
    ko:{button:'원본 sRGB 16비트 프루프 저장',tip:'알려진 sRGB 또는 Display P3 ICC의 RGB·RGBA 16비트 PNG만 지원합니다. 원본 및 타임라인은 그대로이며, P3에서 sRGB로 옮길 때 일부 색은 잘립니다.',
      ready:'{0} 원본에서 sRGB 16비트 PNG를 저장했어요.',mode:'RGB 또는 RGBA 16비트 PNG만 지원해요.',size:'최대 8 MiB, 변당 2048픽셀, 총 200만 픽셀까지 지원해요.'},
    en:{button:'Download source sRGB 16-bit proof',tip:'Requires a known sRGB or Display P3 RGB/RGBA16 PNG. The original and timeline are unchanged; conversion from Display P3 clips colors outside sRGB.',
      ready:'Saved a 16-bit sRGB PNG proof from {0}.',mode:'Only RGB or RGBA 16-bit PNG is supported.',size:'Up to 8 MiB, 2048 pixels per side and 2 million total pixels.'}
  };
  const p16text=()=>p16[document.documentElement.lang==='en'?'en':'ko'];
  function translate(){
    const t=w();
    $('title').textContent=t.title;$('detail').textContent=t.detail;button.textContent=t.button;result.alt=t.preview;
    $('save16').textContent=p16text().button;$('save16').title=p16text().tip;
    if(last)say(...last);
  }
  function setSource(a){
    asset=a;nativeSet(a);epoch++;epoch16++;if(url)URL.revokeObjectURL(url);url=null;
    panel.hidden=a?.type!=='image';panel.open=false;result.hidden=true;result.removeAttribute('src');
    button.disabled=$('save16').disabled=false;say(null);$('status16').textContent='';
  }
  async function ask(){
    if(!asset||button.disabled)return;
    button.disabled=true;const current=++epoch;
    if(url){URL.revokeObjectURL(url);url=null;}
    result.hidden=true;result.removeAttribute('src');say('loading');
    const route='/api/color-proof/'+encodeURIComponent(asset.id);
    try{
      const info=await fetch(route,{cache:'no-store'}).then(async r=>({ok:r.ok,data:await r.json()}));
      if(current!==epoch)return;
      if(!info.ok){say(info.data.reason??'engine');return;}
      const answer=await fetch(route+'/srgb',{cache:'no-store'});
      if(!answer.ok){const data=await answer.json();if(current===epoch)say(data.reason??'engine');return;}
      const image=await answer.blob();
      if(current!==epoch)return;
      url=URL.createObjectURL(image);result.src=url;await result.decode();
      if(current===epoch){result.hidden=false;say('ready',info.data.source);}
    }catch{if(current===epoch)say('engine');}
    finally{if(current===epoch)button.disabled=false;}
  }
  button.addEventListener('click',()=>void ask());
  $('save16').addEventListener('click',async()=>{
    if(!asset||$('save16').disabled)return;
    const current=asset.id,run=++epoch16,target=$('status16');
    $('save16').disabled=true;target.textContent=w().loading;
    try{
      const response=await fetch('/api/color-proof/'+encodeURIComponent(current)+'/srgb16',{cache:'no-store'});
      if(epoch16!==run)return;
      if(!response.ok){
        const {reason}=await response.json();
        if(epoch16===run)target.textContent=p16text()[reason]??w()[reason]??w().engine;
        return;
      }
      const png=await response.blob();
      if(epoch16!==run)return;
      const a=document.createElement('a'), downloadUrl=URL.createObjectURL(png);
      a.href=downloadUrl;a.download='sRGB16-source-proof.png';a.click();
      setTimeout(()=>URL.revokeObjectURL(downloadUrl),1500);
      target.textContent=p16text().ready.replace('{0}',response.headers.get('X-Cut-Source-ICC')??'sRGB');
    }catch{if(epoch16===run)target.textContent=w().engine;}
    finally{if(epoch16===run)$('save16').disabled=false;}
  });
  document.getElementById('source-overlay').addEventListener('close',()=>setSource(null));
  window.addEventListener('cutstudio:language',translate);
  const cmWords={
    ko:{title:'CMYK TIFF 색상 프루프',detail:'이 Mac의 Generic CMYK ICC가 포함된 비압축 8·16비트 CMYK TIFF 한 장을 ColorSync로 sRGB 미리보기합니다. 미리보기만으로는 원본이나 프로젝트가 바뀌지 않아요. 8비트는 편집용 사본을 추가하고, 16비트는 별도 프루프 PNG로 저장할 수 있어요. 인쇄 색상 교정이나 종이색 시뮬레이션은 아닙니다.',
      save16:'16비트 프루프 PNG 저장',ready16:'원본 ICC: Generic CMYK · 16비트 sRGB 프루프 (상대 색도계)',label:'프루프할 TIFF', loading:'ColorSync로 확인하고 있어요…',ready:'원본 ICC: Generic CMYK · 프루프: sRGB (상대 색도계)',close:'닫기',alt:'CMYK에서 변환한 sRGB 프루프',
      tiff:'지원하지 않는 TIFF 구조입니다. 단일 스트립·비압축·8/16비트·4채널 CMYK만 프루프할 수 있어요.',size:'최대 8 MiB, 변당 2048픽셀의 TIFF를 사용하세요.',
      unverified:'이 Mac의 Generic CMYK ICC와 일치하지 않아요.',add:'편집용 sRGB PNG 추가',saving:'편집용 사본을 가져오는 중…',added:'편집용 sRGB PNG를 미디어에 추가했어요. 원본 TIFF는 그대로예요.',changed:'파일이 미리보기 때와 달라졌어요. 다시 선택하세요.',capacity:'현재 프로젝트에 미디어를 추가할 수 없어요.'},
    en:{title:'CMYK TIFF color proof',detail:'Preview one uncompressed 8- or 16-bit CMYK TIFF carrying this Mac’s Generic CMYK ICC as sRGB via ColorSync. Previewing does not change the original or the project. Add an editable copy for 8-bit, or download a separate 16-bit proof PNG. This is not a print or paper-white simulation.',
      save16:'Save 16-bit proof PNG',ready16:'Source ICC: Generic CMYK · 16-bit sRGB proof (relative colorimetric)',label:'TIFF to proof',loading:'Checking with ColorSync…',ready:'Source ICC: Generic CMYK · Proof: sRGB (relative colorimetric)',close:'Close',alt:'sRGB proof converted from CMYK',
      tiff:'Unsupported TIFF structure. Proofing requires uncompressed, single-strip 8- or 16-bit CMYK with four channels.',size:'Use a TIFF of at most 8 MiB and 2048 pixels per side.',
      unverified:'The embedded ICC does not match this Mac’s Generic CMYK profile.',add:'Add editable sRGB PNG',saving:'Importing editable copy…',added:'Added an editable sRGB PNG to Media. The TIFF is unchanged.',changed:'Source changed since proofing. Select it again.',capacity:'Media cannot be added to the current project.'},
  };
  const cmText=()=>cmWords[document.documentElement.lang==='en'?'en':'ko'];
  const cm=id=>document.getElementById('cmyk-proof-'+id);
  let token=0,cmUrl=null,key=null,approved=null,accept=null,canAdd=null,saving=false;
  const cmShow=(k)=>{key=k;cm('status').textContent=k?(cmText()[k]??w()[k]??w().engine):'';};
  function cmLabels(){
    const t=cmText();
    for(const [id,name] of [['open','title'],['heading','title'],['detail','detail'],['label','label'],['import','add'],['download','save16']])cm(id).textContent=t[name];
    cm('close').setAttribute('aria-label',t.close);cm('image').alt=t.alt;cmShow(key);
  }
  function cmClear(){
    token++;
    if(cmUrl)URL.revokeObjectURL(cmUrl);
    approved=null;cm('import').hidden=true;cm('download').hidden=true;cm('download').removeAttribute('href');cmUrl=null;cm('image').hidden=true;cm('image').removeAttribute('src');
    cm('input').value='';cmShow(null);
  }
  cm('open').addEventListener('click',()=>{cmClear();cm('dialog').showModal();});
  cm('close').addEventListener('click',()=>cm('dialog').close());
  cm('dialog').addEventListener('close',cmClear);
  cm('dialog').addEventListener('cancel',event=>{if(saving)event.preventDefault();});
  cm('import').addEventListener('click',async()=>{
    if(!approved||saving)return;
    const context=canAdd?.();
    if(!context){cmShow('capacity');return;}
    const {file,revision}=approved;
    saving=true;
    for(const part of ['input','import','close'])cm(part).disabled=true;
    cmShow('saving');
    try{
      const response=await fetch('/api/color-proof-cmyk/import',{method:'POST',headers:{
        'X-Cut-Studio':'local','Content-Type':'application/octet-stream',
        'X-Filename':encodeURIComponent(file.name),'X-Cut-Revision':revision,
      },body:file,cache:'no-store'});
      const data=await response.json();
      if(!response.ok){cmShow(data.reason??'engine');return;}
      if(!accept?.(data.asset,context)){cmShow('capacity');return;}
      approved=null;cm('import').hidden=true;cmShow('added');
    }catch{cmShow('engine');}
    finally{saving=false;for(const part of ['input','import','close'])cm(part).disabled=false;}
  });
  cm('input').addEventListener('change',async()=>{
    const picked=cm('input').files?.[0];
    cmClear();if(!picked)return;
    const current=token;if(picked.size>8*1024**2){cmShow('size');return;}
    cmShow('loading');
    try{
      const response=await fetch('/api/color-proof-cmyk',{method:'POST',headers:{
        'X-Cut-Studio':'local','Content-Type':'application/octet-stream',
      },body:picked,cache:'no-store'});
      if(!response.ok){
        const data=await response.json();if(current===token)cmShow(data.reason??'engine');return;
      }
      const bytes=await response.blob();if(current!==token)return;
      cmUrl=URL.createObjectURL(bytes);cm('image').src=cmUrl;await cm('image').decode();
      if(current===token){
        cm('image').hidden=false;
        if(response.headers.get('X-Cut-PNG-Depth')==='16'){
          const link=cm('download');link.href=cmUrl;
          link.download=picked.name.replace(/\.tiff?$/i,'')+'-srgb16-proof.png';link.hidden=false;
          cmShow('ready16');return;
        }
        cmShow('ready');
        const revision=response.headers.get('X-Cut-Revision');
        if(canAdd&&/^[a-f0-9]{64}$/.test(revision??'')&&/\.tiff?$/i.test(picked.name)){
          approved={file:picked,revision};cm('import').hidden=false;
        }
      }
    }catch{if(current===token)cmShow('engine');}
  });
  cmLabels();window.addEventListener('cutstudio:language',cmLabels);
  const nt=id=>document.getElementById('native-tone-'+id);
  const nWords={
    ko:{title:'네이티브 효과 사본',videoDetail:'Frei0r 색 반전만 지원해요. 2초 이하이고 가로·세로가 8의 배수인 512픽셀 이하의 SDR BT.709 H.264 정속 영상이 필요해요.',detail:'최대 512×512의 단일 RGB/RGBA 8비트 PNG만 지원해요. macOS의 앱 전용 네이티브 작업기로 원본을 바꾸지 않고 새 미디어를 만들어요.',
      label:'효과',mono:'흑백',contrast:'대비 강화',invert0r:'Frei0r Invert0r · 색 반전',neutral:'색 변화 없는 사본',create:'미디어에 사본 추가',working:'사본을 만드는 중…',added:'새 미디어를 추가했어요. 원본은 그대로예요.',
      unavailable:'등록된 앱 작업기가 없거나 검증되지 않았어요. 터미널에서 선택형 작업기를 빌드하세요.',engine:'작업을 안전하게 완료하지 못해 사본을 추가하지 않았어요.',
      externalVideo:'검증된 2초 이하 SDR BT.709 정속 영상과 지원되는 AAC 음성만 사용할 수 있어요.',externalUnavailable:'검증된 선택형 Frei0r Invert0r가 등록되지 않았어요.',externalGeometry:'Frei0r는 가로·세로가 8의 배수이고 512 이하인 PNG만 지원해요.',
      missing:'고정 Frei0r 작업기 등록이 없어요.',rejected:'고정 Frei0r 작업기 등록이 검증되지 않았어요.',verified:'고정 Frei0r 등록을 확인했어요.',
      'process-only':'별도 프로세스로 실행되며 OS 샌드박스 모드는 꺼져 있어요.',
      'legacy-required':'macOS 샌드박스 모드가 필요해요. 사전 조건만 확인하며 적용은 실행 전 검증되지 않아요.',
      legacyUnavailable:'macOS 샌드박스 모드에 필요한 런타임을 확인하지 못했어요.',invalid:'실행 제한 설정이 잘못돼 효과를 비활성화했어요.',
      size:'한 변이 최대 512픽셀인 PNG를 사용하세요.',format:'지원하지 않는 PNG 구조 또는 색상 프로필이에요.',busy:'다른 네이티브 작업이 진행 중이에요.',capacity:'현재 프로젝트에 미디어를 추가할 수 없어요.'},
    en:{title:'Native effect copy',videoDetail:'Frei0r RGB inversion only. Use a verified SDR BT.709 H.264 constant-rate clip up to two seconds, with both sides divisible by 8 and at most 512.',detail:'Use a single RGB/RGBA 8-bit PNG up to 512×512. An app-owned native worker on macOS creates a new media item without modifying the source.',
      label:'Effect',mono:'Monochrome',contrast:'Increase contrast',invert0r:'Frei0r Invert0r · Invert RGB',neutral:'Copy without color changes',create:'Add a copy to Media',working:'Creating a copy…',added:'Added a new media item. The source is unchanged.',
      unavailable:'The optional app worker is missing or unverified. Build it explicitly in Terminal.',engine:'The operation did not complete safely. No copy was added.',
      externalVideo:'Use a verified SDR BT.709 constant-rate video up to two seconds with eligible AAC audio.',externalUnavailable:'The verified optional Frei0r Invert0r is not registered.',externalGeometry:'Frei0r requires dimensions divisible by 8 and at most 512.',
      missing:'The fixed Frei0r worker is not registered.',rejected:'The fixed Frei0r registration did not verify.',verified:'The fixed Frei0r registration verified.',
      'process-only':'The worker runs in a separate process; OS sandbox mode is off.',
      'legacy-required':'macOS sandbox mode is required. Only prerequisites were checked; enforcement has not been tested here.',
      legacyUnavailable:'The runtime required for macOS sandbox mode is unavailable.',invalid:'Invalid isolation policy; the effect is disabled.',
      size:'Use a PNG up to 512 pixels per side.',format:'Unsupported PNG structure or color profile.',busy:'Another native operation is running.',capacity:'Media cannot be added to the current project.'}
  };
  let nativeAccept=null;
  let activeNative=null, nativeBusy=false, nativeStatus='', nativeAvailable=false,
      externalAvailable=false, externalCapability=null, nativeEpoch=0;
  const nativeCanCreate=()=>nt('mode').value==='invert0r'?externalAvailable:nativeAvailable;
  const canUseExternal=()=>externalAvailable&&activeNative?.width>=8&&activeNative?.width<=512&&
    activeNative?.height>=8&&activeNative?.height<=512&&activeNative.width%8===0&&activeNative.height%8===0&&
    (activeNative.type!=='video'||activeNative.duration<=2);
  function chooseNative(){
    nt('create').disabled=nativeBusy||!nativeCanCreate()||(nt('mode').value==='invert0r'&&!canUseExternal());
    nt('mode').disabled=nativeBusy;
  }
  function nativeText(){
    const t=nWords[document.documentElement.lang==='en'?'en':'ko'];
    for(const k of ['title','detail','label','create'])nt(k).textContent=k==='detail'&&activeNative?.type==='video'?t.videoDetail:t[k];
    for(const o of nt('mode').options)o.textContent=t[o.value];
    const capability=nt('capability');
    capability.hidden=nt('mode').value!=='invert0r'||!externalCapability;
    if(capability.hidden)capability.textContent='';
    else {
      const {registration,isolationPolicy,legacySandboxPrerequisitesPresent:hasLegacy}=externalCapability;
      capability.textContent=[t[registration],t[isolationPolicy==='legacy-required'&&!hasLegacy?'legacyUnavailable':isolationPolicy]].filter(Boolean).join(' ');
    }
    nt('status').textContent=nativeStatus?(t[nativeStatus]??t.engine):'';
  }
  function nativeSet(a){
    activeNative=a;nativeAvailable=externalAvailable=false;externalCapability=null;const current=++nativeEpoch;
    const isVideo=a?.type==='video', ext=String(a?.filename??a?.name??'').toLowerCase();
    nt('section').hidden=!(a?.type==='image'&&ext.endsWith('.png')||isVideo&&/\.(mp4|m4v)$/i.test(ext));
    nt('section').open=false;nt('mode').value=isVideo?'invert0r':'mono';nativeStatus='';
    for(const o of nt('mode').options)o.disabled=isVideo&&o.value!=='invert0r';
    nt('create').disabled=nt('mode').disabled=true;nativeText();
    if(!nt('section').hidden)void fetch('/api/native-tone-capabilities',{cache:'no-store'})
      .then(async r=>r.ok?await r.json():{}).catch(()=>({})).then(result=>{
        if(current!==nativeEpoch)return;
        nativeAvailable=result.available===true;externalAvailable=result.externalInvert===true;externalCapability=result.externalVideoCapability??null;
        nativeStatus=isVideo?(!externalAvailable?'externalUnavailable':!canUseExternal()?'externalVideo':''):(nativeAvailable?'':'unavailable');
        chooseNative();nativeText();
      });
  }
  nt('mode').addEventListener('change',()=>{
    nativeStatus=nt('mode').value==='invert0r'?(!externalAvailable?'externalUnavailable':!canUseExternal()?'externalGeometry':''):
      (nativeAvailable?'':'unavailable');
    chooseNative();nativeText();
  });
  nt('create').addEventListener('click',async()=>{
    const source=activeNative,context=canAdd?.();
    if(!source||nativeBusy||!nativeCanCreate()||(nt('mode').value==='invert0r'&&!canUseExternal()))return;
    if(!context){nativeStatus='capacity';nativeText();return;}
    nativeBusy=true;nt('create').disabled=nt('mode').disabled=true;
    document.getElementById('source-close').disabled=true;
    nativeStatus='working';nativeText();
    try{
      const response=await fetch('/api/native-tone-copy',{method:'POST',headers:{
        'X-Cut-Studio':'local','Content-Type':'application/json',
      },body:JSON.stringify({assetId:source.id,mode:nt('mode').value}),cache:'no-store'});
      const data=await response.json();
      nativeStatus=!response.ok?data.reason??'engine':nativeAccept?.(data.asset,context)?'added':'capacity';
    }catch{nativeStatus='engine';}
    finally{
      if(nativeStatus==='unavailable')nativeAvailable=false;
      if(nativeStatus==='externalUnavailable')externalAvailable=false;
      nativeBusy=false;chooseNative();
      document.getElementById('source-close').disabled=false;nativeText();
    }
  });
  document.getElementById('source-overlay').addEventListener('cancel',event=>{if(nativeBusy)event.preventDefault();});
  nativeText();translate();window.addEventListener('cutstudio:language',nativeText);
  window.CutStudioColorProof=Object.freeze({setSource,mountCMYK({getContext,addAsset}){canAdd=getContext;accept=addAsset;},mountNative(addAsset){nativeAccept=addAsset;}});
})();
