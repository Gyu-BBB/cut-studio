(() => {
  'use strict';
  const words={
    ko:{title:'원본 ICC · sRGB 프루프',detail:'이 미리보기만 sRGB로 변환합니다. 프로젝트 작업 색공간이나 출력은 바뀌지 않아요. 알려진 sRGB/Display P3 ICC가 포함된 8비트 불투명 RGB PNG만 지원해요. CMYK는 지원하지 않아요.',
      button:'원본 확인 · sRGB 프루프 보기',loading:'원본 ICC를 확인하고 있어요…',ready:'원본 ICC: {0} · 프루프: sRGB (ColorSync, 상대 색도계)',preview:'sRGB 프루프',
      format:'이 파일 형식은 프루프를 지원하지 않아요.',untagged:'내장 ICC가 없어 색공간을 가정하지 않았어요.',unverified:'알 수 없는 ICC는 읽어서 변환하지 않아요.',
      mode:'애니메이션, 투명도, 고심도 및 일반 RGB8이 아닌 PNG는 지원하지 않아요.',size:'8 MiB 및 변당 2048픽셀 이내의 PNG만 프루프를 지원해요.',
      signal:'충돌하거나 별도의 색공간 신호가 있어 프루프하지 않았어요.',malformed:'PNG 또는 ICC 구조를 확인하지 못했어요.',engine:'로컬 ColorSync 프루프를 만들지 못했어요.',busy:'다른 프루프가 진행 중이에요. 다시 시도하세요.'},
    en:{title:'Source ICC · sRGB proof',detail:'This proof only changes the source preview, not the project working space or exports. Only opaque RGB8 PNG with a known sRGB/Display P3 ICC is supported. CMYK is not supported.',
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
  window.CutStudioColorProof=Object.freeze({setSource});
})();
