(() => {
  'use strict';
  const words={
    ko:{title:'원본 ICC · sRGB 프루프',detail:'이 미리보기만 sRGB로 변환합니다. 프로젝트 작업 색공간이나 출력은 바뀌지 않아요. 알려진 sRGB/Display P3 ICC가 포함된 8비트 불투명 RGB PNG만 지원해요. CMYK TIFF는 별도 프루프를 사용하세요.',
      button:'원본 확인 · sRGB 프루프 보기',loading:'원본 ICC를 확인하고 있어요…',ready:'원본 ICC: {0} · 프루프: sRGB (ColorSync, 상대 색도계)',preview:'sRGB 프루프',
      format:'이 파일 형식은 프루프를 지원하지 않아요.',untagged:'내장 ICC가 없어 색공간을 가정하지 않았어요.',unverified:'알 수 없는 ICC는 읽어서 변환하지 않아요.',
      mode:'애니메이션, 투명도, 고심도 및 일반 RGB8이 아닌 PNG는 지원하지 않아요.',size:'8 MiB 및 변당 2048픽셀 이내의 PNG만 프루프를 지원해요.',
      signal:'충돌하거나 별도의 색공간 신호가 있어 프루프하지 않았어요.',malformed:'PNG 또는 ICC 구조를 확인하지 못했어요.',engine:'로컬 ColorSync 프루프를 만들지 못했어요.',busy:'다른 프루프가 진행 중이에요. 다시 시도하세요.'},
    en:{title:'Source ICC · sRGB proof',detail:'This proof only changes the source preview, not the project working space or exports. Only opaque RGB8 PNG with a known sRGB/Display P3 ICC is supported. Use the separate proof for CMYK TIFF.',
      button:'Check source and view sRGB proof',loading:'Checking the source ICC…',ready:'Source ICC: {0} · Proof: sRGB (ColorSync, relative colorimetric)',preview:'sRGB proof',
      format:'This file format cannot be soft-proofed.',untagged:'No embedded ICC. A source space was not assumed.',unverified:'This unknown ICC was not used for conversion.',
      mode:'Animated, transparent, high-bit-depth, and other non-RGB8 PNG files are unsupported.',size:'Proofing is limited to PNGs of 8 MiB and at most 2048 pixels per side.',
      signal:'Conflicting or separate color signaling prevents proofing.',malformed:'The PNG or ICC structure could not be verified.',engine:'The local ColorSync proof could not be produced.',busy:'Another proof is running. Try again.'},
  };
  const $=id=>document.getElementById('icc-proof-'+id);
  const panel=$('section'),button=$('start'),result=$('image'),status=$('status');
  let asset=null,epoch=0,url=null,last=null;
  const w=()=>words[document.documentElement.lang==='en'?'en':'ko'];
  function say(key,name){last=[key,name];status.textContent=key?(w()[key]??w().engine).replace('{0}',()=>name??''):'';}
  function translate(){
    const t=w();
    $('title').textContent=t.title;$('detail').textContent=t.detail;button.textContent=t.button;result.alt=t.preview;
    if(last)say(...last);
  }
  function setSource(a){
    asset=a;epoch++;if(url)URL.revokeObjectURL(url);url=null;
    panel.hidden=a?.type!=='image';panel.open=false;result.hidden=true;result.removeAttribute('src');
    button.disabled=false;say(null);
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
  document.getElementById('source-overlay').addEventListener('close',()=>setSource(null));
  window.addEventListener('cutstudio:language',translate);
  translate();
  const cmWords={
    ko:{title:'CMYK TIFF 색상 프루프',detail:'이 Mac의 Generic CMYK ICC가 포함된 비압축 8비트 CMYK TIFF 한 장을 ColorSync로 sRGB 미리보기합니다. 원본은 바뀌지 않으며 프로젝트나 미디어에 추가하지 않아요. 인쇄 색상 교정이나 종이색 시뮬레이션은 아닙니다.',
      label:'프루프할 TIFF', loading:'ColorSync로 확인하고 있어요…',ready:'원본 ICC: Generic CMYK · 프루프: sRGB (상대 색도계)',close:'닫기',alt:'CMYK에서 변환한 sRGB 프루프',
      tiff:'지원하지 않는 TIFF 구조입니다. 단일 스트립·비압축·8비트·4채널 CMYK만 프루프할 수 있어요.',size:'최대 8 MiB, 변당 2048픽셀의 TIFF를 사용하세요.',
      unverified:'이 Mac의 Generic CMYK ICC와 일치하지 않아요.'},
    en:{title:'CMYK TIFF color proof',detail:'Preview one uncompressed 8-bit CMYK TIFF carrying this Mac’s Generic CMYK ICC as sRGB via ColorSync. The original is untouched and nothing is added to the project or Media. This is not a print or paper-white simulation.',
      label:'TIFF to proof',loading:'Checking with ColorSync…',ready:'Source ICC: Generic CMYK · Proof: sRGB (relative colorimetric)',close:'Close',alt:'sRGB proof converted from CMYK',
      tiff:'Unsupported TIFF structure. Proofing requires uncompressed, single-strip 8-bit CMYK with four channels.',size:'Use a TIFF of at most 8 MiB and 2048 pixels per side.',
      unverified:'The embedded ICC does not match this Mac’s Generic CMYK profile.'},
  };
  const cmText=()=>cmWords[document.documentElement.lang==='en'?'en':'ko'];
  const cm=id=>document.getElementById('cmyk-proof-'+id);
  let token=0,cmUrl=null,key=null;
  const cmShow=(k)=>{key=k;cm('status').textContent=k?(cmText()[k]??w()[k]??w().engine):'';};
  function cmLabels(){
    const t=cmText();
    for(const [id,name] of [['open','title'],['heading','title'],['detail','detail'],['label','label']])cm(id).textContent=t[name];
    cm('close').setAttribute('aria-label',t.close);cm('image').alt=t.alt;cmShow(key);
  }
  function cmClear(){
    token++;
    if(cmUrl)URL.revokeObjectURL(cmUrl);
    cmUrl=null;cm('image').hidden=true;cm('image').removeAttribute('src');
    cm('input').value='';cmShow(null);
  }
  cm('open').addEventListener('click',()=>{cmClear();cm('dialog').showModal();});
  cm('close').addEventListener('click',()=>cm('dialog').close());
  cm('dialog').addEventListener('close',cmClear);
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
      if(current===token){cm('image').hidden=false;cmShow('ready');}
    }catch{if(current===token)cmShow('engine');}
  });
  cmLabels();window.addEventListener('cutstudio:language',cmLabels);
  window.CutStudioColorProof=Object.freeze({setSource});
})();
