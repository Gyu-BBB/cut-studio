(() => {
  'use strict';
  const words={ko:{
    open:'PSD 레이어 가져오기',help:'RGB 8비트 PSD의 일반 픽셀 레이어를 각각 트랙에 넣습니다.',
    wait:'PSD 레이어를 분석하고 있어요…',cancelled:'PSD 가져오기를 취소했어요.',done:'PSD 픽셀 레이어를 새 트랙에 넣었어요.',
    room:'PSD 레이어를 넣을 수 있는 여유 트랙이 없어요.', size:'PSD 파일은 96 MiB 이하여야 해요.',
    fail:'PSD 픽셀 레이어를 가져오지 못했어요. RGB 8비트 일반 픽셀 레이어만 지원해요. 또는 PSD 합성 이미지 가져오기를 써보세요.',
    switched:'가져오는 중 프로젝트가 바뀌어 현재 타임라인에는 레이어를 넣지 않았어요.'
  },en:{
    open:'Import PSD layers', help:'Import normal 8-bit RGB Photoshop pixel layers as separate tracks.',
    wait:'Reading PSD layers…',cancelled:'PSD import cancelled.',done:'PSD pixel layers were added as separate tracks.',
    room:'There are no available tracks for PSD layers.',size:'PSD files are limited to 96 MiB.',
    fail:'Pixel-layer import failed. Use an 8-bit RGB document with normal raster layers, or import the PSD composite.',
    switched:'The active project changed; the layers were not inserted in this timeline.'
  }};
  // Exact v2/stray-group exclusion before any publishing layer import.
  // Schema, load generation, revision and object identity are all bound to
  // this preview; the same check is used before consent and after response.
  const positionedContextAllowed=c=>!!c&&c.projectVersion===1&&c.hasClipGroups===false&&
    Number.isSafeInteger(c.projectRevision)&&Number.isSafeInteger(c.projectGeneration)&&
    !!c.projectRef&&typeof c.projectRef==='object'&&c.projectRef.id===c.id;
  const samePositionedContext=(before,now)=>positionedContextAllowed(before)&&positionedContextAllowed(now)&&
    now.id===before.id&&now.projectRef===before.projectRef&&now.projectRevision===before.projectRevision&&now.projectGeneration===before.projectGeneration;
  function mount({notify,getContext,getProject,getSelectedClip,addLayers,addComposite}){
    const toolbar=document.querySelector('.media-toolbar');
    if(!toolbar||document.getElementById('psd-layers-button'))return;
    const b=document.createElement('button');b.type='button';b.id='psd-layers-button';
    const input=document.createElement('input');input.id='psd-layers-input';input.type='file';input.accept='.psd,image/vnd.adobe.photoshop';input.hidden=true;
    const maskButton=document.createElement('button');maskButton.type='button';maskButton.id='psd-raster-matte-button';
    const maskInput=document.createElement('input');maskInput.type='file';maskInput.id='psd-raster-matte-input';maskInput.accept=input.accept;maskInput.hidden=true;
    const blendButton=document.createElement('button');blendButton.type='button';blendButton.id='psd-blend-pair-button';
    const blendInput=document.createElement('input');blendInput.type='file';blendInput.id='psd-blend-pair-input';blendInput.accept=input.accept;blendInput.hidden=true;
    const folderButton=document.createElement('button');folderButton.type='button';folderButton.id='psd-folder-children-button';
    const folderInput=document.createElement('input');folderInput.type='file';folderInput.id='psd-folder-children-input';folderInput.accept=input.accept;folderInput.hidden=true;
    const invertButton=document.createElement('button');invertButton.type='button';invertButton.id='psd-invert-button';
    const invertInput=document.createElement('input');invertInput.type='file';invertInput.id='psd-invert-input';invertInput.accept=input.accept;invertInput.hidden=true;
    const vectorMaskButton=document.createElement('button');vectorMaskButton.type='button';vectorMaskButton.id='psd-vector-rectangle-button';
    const vectorMaskInput=document.createElement('input');vectorMaskInput.type='file';vectorMaskInput.id='psd-vector-rectangle-input';
    vectorMaskInput.accept=input.accept;vectorMaskInput.hidden=true;
    const titleCopyButton=document.createElement('button');titleCopyButton.type='button';titleCopyButton.id='psd-visible-title-copy-button';
    const titleCopyInput=document.createElement('input');titleCopyInput.type='file';titleCopyInput.id='psd-visible-title-copy-input';titleCopyInput.accept=input.accept;titleCopyInput.hidden=true;
    const styledTitleButton=document.createElement('button');styledTitleButton.type='button';styledTitleButton.id='psd-styled-title-copy-button';
    const styledTitleInput=document.createElement('input');styledTitleInput.type='file';styledTitleInput.id='psd-styled-title-copy-input';styledTitleInput.accept=input.accept;styledTitleInput.hidden=true;
    const smartButton=document.createElement('button');smartButton.type='button';smartButton.id='psd-smart-raster-button';
    const smartInput=document.createElement('input');smartInput.type='file';smartInput.id='psd-smart-raster-input';
    smartInput.accept=input.accept;smartInput.hidden=true;
    const psbButton=document.createElement('button');psbButton.type='button';psbButton.id='psb-editable-layers-button';
    const psbInput=document.createElement('input');psbInput.type='file';psbInput.id='psb-editable-layers-input';psbInput.accept='.psb,image/vnd.adobe.photoshop';psbInput.hidden=true;
    const rgb16Button=document.createElement('button');rgb16Button.type='button';rgb16Button.id='psd-rgb16-copy-button';
    const rgb16Input=document.createElement('input');rgb16Input.type='file';rgb16Input.id='psd-rgb16-copy-input';rgb16Input.accept=input.accept;rgb16Input.hidden=true;
    const sourceButton=document.createElement('button');sourceButton.type='button';sourceButton.id='psd-rgb16-source-button';
    const edit16=document.createElement('button');edit16.type='button';edit16.id='psd-rgb16-edit-export';
    const sourceProof=document.createElement('button');sourceProof.type='button';sourceProof.id='psd-rgb16-layer-proof';
    const floatEdit=document.createElement('button');floatEdit.type='button';floatEdit.id='psd-float-edit-button';
    const floatEditInput=document.createElement('input');floatEditInput.type='file';floatEditInput.accept='.psd';
    floatEditInput.hidden=true;floatEditInput.id='psd-float-edit-input';
    const floatProof=document.createElement('button');floatProof.type='button';floatProof.id='psd-float-proof';
    const floatInput=document.createElement('input');floatInput.type='file';floatInput.accept='.psd';floatInput.hidden=true;
    floatInput.id='psd-float-proof-input';
    const combinedButton=document.createElement('button');combinedButton.type='button';combinedButton.id='psd-masked-blend-button';
    const combinedInput=document.createElement('input');combinedInput.type='file';combinedInput.accept=input.accept;
    combinedInput.id='psd-masked-blend-input';combinedInput.hidden=true;
    const normalButton=document.createElement('button');normalButton.type='button';normalButton.id='psd-normal-matte-button';
    const normalInput=document.createElement('input');normalInput.type='file';normalInput.accept=input.accept;normalInput.hidden=true;normalInput.id='psd-normal-matte-input';
    const nestedButton=document.createElement('button');nestedButton.type='button';nestedButton.id='psd-nested-folders-button';
    const nestedInput=document.createElement('input');nestedInput.type='file';nestedInput.accept=input.accept;nestedInput.hidden=true;nestedInput.id='psd-nested-folders-input';
    const standardNestedButton=document.createElement('button');standardNestedButton.type='button';standardNestedButton.id='psd-standard-nested-button';
    const standardNestedInput=document.createElement('input');standardNestedInput.type='file';standardNestedInput.accept=input.accept;standardNestedInput.hidden=true;standardNestedInput.id='psd-standard-nested-input';
    const hiddenNestedButton=document.createElement('button');hiddenNestedButton.type='button';hiddenNestedButton.id='psd-hidden-nested-button';
    const hiddenNestedInput=document.createElement('input');hiddenNestedInput.type='file';hiddenNestedInput.accept=input.accept;hiddenNestedInput.hidden=true;hiddenNestedInput.id='psd-hidden-nested-input';
    const psbNestedButton=document.createElement('button');psbNestedButton.type='button';psbNestedButton.id='psb-nested-folders-button';
    const psbNestedInput=document.createElement('input');psbNestedInput.type='file';psbNestedInput.accept='.psb';psbNestedInput.hidden=true;psbNestedInput.id='psb-nested-folders-input';
    const ordinaryButton=document.createElement('button');ordinaryButton.type='button';ordinaryButton.id='psd-ordinary-exact-button';
    const ordinaryInput=document.createElement('input');ordinaryInput.type='file';ordinaryInput.accept=input.accept;ordinaryInput.hidden=true;ordinaryInput.id='psd-ordinary-exact-input';
    const psbOrdinaryButton=document.createElement('button');psbOrdinaryButton.type='button';psbOrdinaryButton.id='psb-ordinary-exact-button';
    const psbBottomButton=document.createElement('button');psbBottomButton.type='button';psbBottomButton.id='psb-ordinary-bottom-first-button';
    const psbBottomInput=document.createElement('input');psbBottomInput.type='file';psbBottomInput.accept='.psb';psbBottomInput.hidden=true;psbBottomInput.id='psb-ordinary-bottom-first-input';
    const psbOrdinaryInput=document.createElement('input');psbOrdinaryInput.type='file';psbOrdinaryInput.accept='.psb';psbOrdinaryInput.hidden=true;psbOrdinaryInput.id='psb-ordinary-exact-input';
    const ordinaryHiddenButton=document.createElement('button');ordinaryHiddenButton.type='button';ordinaryHiddenButton.id='psd-ordinary-hidden-button';
    const ordinaryHiddenInput=document.createElement('input');ordinaryHiddenInput.type='file';ordinaryHiddenInput.accept=input.accept;ordinaryHiddenInput.hidden=true;ordinaryHiddenInput.id='psd-ordinary-hidden-input';
    const smartExactButton=document.createElement('button');smartExactButton.type='button';smartExactButton.id='psd-smart-exact-button';
    const smartExactInput=document.createElement('input');smartExactInput.type='file';smartExactInput.accept=input.accept;smartExactInput.hidden=true;smartExactInput.id='psd-smart-exact-input';
    const smartExactExport=document.createElement('button');smartExactExport.type='button';smartExactExport.id='psd-smart-exact-export';
    const positionedPsbButton=document.createElement('button');positionedPsbButton.type='button';positionedPsbButton.id='psb-positioned-mask-button';
    const positionedPsbInput=document.createElement('input');positionedPsbInput.type='file';positionedPsbInput.accept='.psb';positionedPsbInput.hidden=true;positionedPsbInput.id='psb-positioned-mask-input';
    const positionedButton=document.createElement('button');positionedButton.type='button';positionedButton.id='psd-positioned-mask-button';
    const positionedInput=document.createElement('input');positionedInput.type='file';positionedInput.accept=input.accept;positionedInput.hidden=true;positionedInput.id='psd-positioned-mask-input';
    const en=()=>document.documentElement.lang==='en';
    const label=()=>words[en()?'en':'ko'];
    let busy=false;
    const positionedWarning=kind=>kind==='registered'?(en()?'PSD/PSB media was registered but not applied to this timeline. Inspect registered media and the project before retrying. Do not delete files to retry.':'PSD/PSB 미디어는 등록됐지만 이 타임라인에는 적용되지 않았습니다. 재시도 전에 등록 미디어와 프로젝트를 확인하세요. 재시도를 위해 파일을 삭제하지 마세요.'):(en()?'PSD/PSB media publication may be incomplete or already done. Inspect registered media and the project before retrying. Do not delete files to retry.':'PSD/PSB 미디어 등록이 불완전하거나 이미 끝났을 수 있습니다. 재시도 전에 등록 미디어와 프로젝트를 확인하세요. 재시도를 위해 파일을 삭제하지 마세요.');
    const warnPositioned=kind=>{window.CutStudioPSDReport.markPublicationInspection();notify(positionedWarning(kind),true);};
    const refresh=()=>{b.textContent=label().open;b.title=label().help;b.disabled=maskButton.disabled=psbButton.disabled=blendButton.disabled=folderButton.disabled=rgb16Button.disabled=sourceButton.disabled=sourceProof.disabled=edit16.disabled=floatProof.disabled=floatEdit.disabled=combinedButton.disabled=normalButton.disabled=nestedButton.disabled=standardNestedButton.disabled=hiddenNestedButton.disabled=psbNestedButton.disabled=ordinaryButton.disabled=psbOrdinaryButton.disabled=psbBottomButton.disabled=ordinaryHiddenButton.disabled=smartExactButton.disabled=smartExactExport.disabled=positionedButton.disabled=positionedPsbButton.disabled=invertButton.disabled=smartButton.disabled=vectorMaskButton.disabled=titleCopyButton.disabled=styledTitleButton.disabled=busy;
      rgb16Button.textContent=en()?'Import PSD 16-bit as 8-bit layers':'PSD 16비트 → 8비트 레이어 가져오기';
      positionedPsbButton.textContent=en()?'Import exact positioned PSB mask':'정밀 위치 지정 PSB 마스크 가져오기';
      positionedButton.textContent=en()?'Import exact positioned PSD mask':'정밀 위치 지정 PSD 마스크 가져오기';
      positionedButton.title=en()?'Preserve authored rectangle, outside default, source alpha and opacity':'원본 마스크 영역과 바깥쪽 기본값, 소스 알파 및 불투명도를 유지합니다.';
      smartExactButton.textContent=en()?'Import exact embedded smart PNG':'정밀 내장 스마트 PNG 가져오기';
      smartExactButton.title=en()?'Exact local opaque or binary-alpha embedded PNG identity source, no external links':'외부 링크 없는 불투명 또는 이진 알파 내장 PNG 원본';
      smartExactExport.textContent=en()?'Export selected smart PNG source PSD':'선택한 스마트 PNG 원본 PSD 저장';
      smartExactExport.title=en()?'Export the selected linked image source, not the timeline frame':'타임라인 화면이 아닌 선택된 연결 이미지 원본을 저장합니다.';
      ordinaryButton.textContent=en()?'Import exact multilayer PSD (RAW/RLE/ZIP)':'정밀 PSD 레이어 가져오기 (RAW/RLE/ZIP)';
      psbOrdinaryButton.textContent=en()?'Import exact ordinary PSB (experimental top-down)':'정밀 일반 PSB 가져오기 (실험적 위→아래)';
      psbOrdinaryButton.title=en()?'Experimental top-down PSB, not externally verified; visible RGB8, 3–5 layers':'외부 호환 미검증 실험적 위→아래 PSB, 표시 RGB8 3~5 레이어';
      psbBottomButton.textContent=en()?'Import ordinary PSB (bottom-first, experimental)':'일반 PSB 가져오기 (아래→위, 실험적)';
      psbBottomButton.title=en()?'Explicit bottom-first physical record order, not externally verified; visible RGB8, 3–5 layers':'아래→위 물리 기록 순서 지정, 외부 호환 미검증 표시 RGB8 3~5 레이어';
      ordinaryHiddenButton.textContent=en()?'Import exact PSD incl. one hidden layer':'숨은 레이어 1개 포함 정밀 PSD 가져오기';
      ordinaryHiddenButton.title=en()?'Includes recoverable hidden source pixels; the layer remains hidden':'숨은 원본 픽셀도 보관하며 레이어는 숨김 상태를 유지합니다.';
      ordinaryButton.title=en()?'Keep authored raster bounds, opacity and layer order; RAW, RLE or ZIP input':'원본 레이어 영역, 불투명도, 순서를 보존합니다. RAW/RLE/ZIP 지원';
      nestedButton.textContent=en()?'Import nested PSD folders':'PSD 중첩 폴더 가져오기';
      standardNestedButton.textContent=en()?'Import standard-order nested PSD':'표준 순서 PSD 중첩 폴더 가져오기';
      hiddenNestedButton.textContent=en()?'Import nested PSD incl. one hidden child':'숨은 자식 레이어 1개 포함 PSD 중첩 폴더 가져오기';
      hiddenNestedButton.title=en()?'Includes recoverable hidden source pixels; child remains hidden':'숨은 원본 픽셀도 보관하며 자식은 숨김 상태를 유지합니다.';
      standardNestedButton.title=en()?'Top-down PSD v1 layer and folder record order; exact RAW/RLE/ZIP RGB8 Pass Through subset only':'위에서 아래로 기록된 PSD v1 레이어와 폴더 순서, RAW/RLE/ZIP RGB8 통과 혼합 범위만 지원';
      psbNestedButton.textContent=en()?'Import nested PSB folders':'PSB 중첩 폴더 가져오기';
      psbNestedButton.title=en()?'Exact visible RGB8 RAW raster folders, up to two levels and 1 million canvas pixels':'원본 RGB8 RAW 레이어와 두 단계 폴더, 캔버스 최대 100만 픽셀';
      nestedButton.title=en()?'Exact visible raster layers in two Pass Through levels':'두 단계 통과 혼합 폴더와 원본 레이어 유지';
      normalButton.textContent=en()?'Import exact normal PSD matte pair':'PSD 일반 레이어·매트 가져오기';
      normalButton.title=en()?'Preserve both opaque rasters, separate partial alpha matte and byte-exact upper opacity':'불투명한 두 레이어와 부분 알파 매트, 위 레이어 불투명도를 별도로 유지합니다.';
      combinedButton.textContent=en()?'Import masked PSD blend pair':'마스크가 있는 PSD 혼합 레이어 가져오기';
      combinedButton.title=en()?'Normal base + Multiply/Screen with independent raster alpha mask':'기본 레이어와 래스터 마스크가 있는 곱하기·스크린 레이어를 각각 가져오기';
      floatProof.textContent=en()?'Inspect original float32 PSD layer':'32비트 PSD 원본 레이어 검사';
      floatProof.title=en()?'Read supported raster samples as floating-point TIFF, without importing the document.':
        '지원되는 레이어의 원본 부동소수점 TIFF를 받습니다. 프로젝트에 추가하지 않습니다.';
      edit16.textContent=en()?'Export editable RGB16 PSD':'편집 레이어 16비트 PSD 저장';
      edit16.title=en()?'Use archived 16-bit pixels, preserving layer names, visibility, byte-exact opacity and one supported sRGB Multiply layer. The preview stays 8-bit.':
        '보관된 16비트 픽셀과 레이어 이름·표시·sRGB 곱하기 레이어 하나·정확한 불투명도와 sRGB 곱하기 레이어 하나를 저장해요. 미리보기는 8비트예요.';
      floatEdit.textContent=en()?'Edit float32 PSD layers':'32비트 PSD 레이어 편집';
      floatEdit.title=en()?'Rename layers and show or hide one overlay without 8-bit conversion':'8비트 변환 없이 레이어 이름과 위 레이어 표시 여부 수정';
      sourceProof.textContent=en()?'Download selected original RGB16 layer':'선택한 RGB16 원본 레이어 받기';
      sourceProof.title=en()?'Original cropped RGB16 PNG with source ICC and unbaked alpha. The project edit is not exported.':
        '원본 색상 프로파일과 알파를 유지한 16비트 PNG입니다. 편집 결과가 아닙니다.';
      sourceButton.textContent=en()?'Download unchanged RGB16 PSD source':'편집 전 RGB16 PSD 원본 받기';
      sourceButton.title=en()?'Downloads the original bytes, not an edited PSD export':'편집 결과가 아니라 가져온 원본 파일을 그대로 받습니다.';
      rgb16Button.title=en()?'Convert eligible sRGB or Display P3 layers without changing the source':'원본을 유지하고 지원되는 sRGB 또는 Display P3 레이어를 각각 변환';
      folderButton.textContent=en()?'Import layers from grouped PSD':'폴더가 있는 PSD의 레이어 가져오기';
      vectorMaskButton.textContent=en()?'Import PSD vector rectangle':'PSD 벡터 사각형 가져오기';
      vectorMaskButton.title=en()?'Simple vector rectangle, optionally above an opaque raster with a flat covered patch matching its adjacent pixels; matching blank canvas':'같은 크기의 빈 캔버스에서 단순 벡터 사각형과 선택적 불투명 래스터 배경, 가려진 부분과 인접 경계가 동일한 단색';
      styledTitleButton.textContent=en()?'Copy declared PSD text style':'PSD 선언 스타일 편집 제목 사본';
      styledTitleButton.title=en()?'One explicit supported style only; source raster stays visible, native title hidden. Rendering/layout may differ.':'명시된 한 스타일만 복사. 원본 래스터 표시, 새 제목 숨김. 렌더와 배치가 다를 수 있습니다.';
      titleCopyButton.textContent=en()?'Copy visible PSD text to native title':'PSD 보이는 문자 제목 사본 만들기';
      titleCopyButton.title=en()?'Experimental synthetic CUT glyph profile only; source raster stays visible, native title starts hidden.':'실험용 CUT 글자 패턴만 지원: 원본 래스터 표시 유지, 새 제목은 처음 숨김';
      smartButton.textContent=en()?'Import PSD embedded PNG':'PSD 내장 PNG 가져오기';
      smartButton.title=en()?'Verified identity raster only. Keep its original PNG as a restorable linked template.':
        '변형되지 않은 래스터만 가져오고 원본 PNG를 복귀 가능한 이미지 소스로 연결해요.';
      invertButton.textContent=en()?'Import PSD Invert / Posterize':'PSD 색 반전·포스터화 가져오기';
      invertButton.title=en()?'Imports one opaque RGB8 raster and one editable full-canvas Invert or Posterize adjustment':'불투명 RGB8 레이어와 캔버스 전체 색 반전 또는 포스터화 조정을 각각 가져오기';
      folderButton.title=en()?'Imports folder names and membership while keeping each raster layer separately editable':'폴더 이름과 소속을 보존하고 각 픽셀 레이어는 별도 트랙으로 가져오기';
      psbButton.textContent=en()?'Import PSB raster layers':'PSB 픽셀 레이어 가져오기';
      psbButton.title=en()?'Up to three dense RGB8 or exact cropped 720p layers; up to eight cropped Full HD or QHD layers on matching canvases':'RGB8 레이어 최대 세 장(정확한 720p 잘린 레이어 포함), 같은 Full HD·QHD 캔버스에서는 잘린 레이어 포함 최대 여덟 장';
      blendButton.textContent=en()?'Import PSD blend pair':'PSD 혼합 레이어 쌍 가져오기';
      blendButton.title=en()?'Two native sRGB layers on an empty matching canvas':'같은 크기의 빈 타임라인에 sRGB 혼합 레이어 두 장 가져오기';
      maskButton.textContent=en()?'Import PSD raster mask':'PSD 래스터 마스크 가져오기';
      maskButton.title=en()?'One simple positioned or full-canvas alpha matte, kept separately':'전체 또는 일부 영역의 단순 마스크 하나를 별도 매트로 보존';};
    toolbar.after(b,input,maskButton,maskInput,psbButton,psbInput,blendButton,blendInput,folderButton,folderInput,invertButton,invertInput,smartButton,smartInput,vectorMaskButton,vectorMaskInput,titleCopyButton,titleCopyInput,styledTitleButton,styledTitleInput,rgb16Button,rgb16Input,sourceButton,sourceProof,edit16,floatProof,floatInput,floatEdit,floatEditInput,combinedButton,combinedInput,normalButton,normalInput,nestedButton,nestedInput,standardNestedButton,standardNestedInput,hiddenNestedButton,hiddenNestedInput,psbNestedButton,psbNestedInput,ordinaryButton,ordinaryInput,psbOrdinaryButton,psbOrdinaryInput,psbBottomButton,psbBottomInput,ordinaryHiddenButton,ordinaryHiddenInput,smartExactButton,smartExactInput,smartExactExport,positionedButton,positionedInput,positionedPsbButton,positionedPsbInput);
    const smartExactLabelOK=value=>typeof value==='string'&&value.length>=1&&value.length<=65&&
      value.trim()===value&&!/^[.]|[.]$|[\/\\:]/u.test(value)&&
      [...value].every(ch=>ch===' '||!/[\p{C}\p{Z}]/u.test(ch));
    smartExactExport.addEventListener('click',async()=>{
      if(busy)return;
      const clipId=getSelectedClip();
      if(!clipId)return notify(en()?'Select a linked still image.':'연결된 이미지를 선택하세요.',true);
      busy=true;refresh();
      try{
        const project=getProject();
        const clips=project.clips.filter(c=>c.id===clipId);
        const tracks=project.tracks.filter(t=>clips.length===1&&t.id===clips[0].trackId);
        if(tracks.length!==1||!smartExactLabelOK(tracks[0].name))throw Error();
        const snapshot=JSON.stringify(project);
        const response=await fetch('/api/psd/export-smart-exact',{method:'POST',headers:{
          'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify({project,clipId})});
        if(!response.ok||JSON.stringify(getProject())!==snapshot||getSelectedClip()!==clipId)throw Error();
        const blob=await response.blob();
        if(JSON.stringify(getProject())!==snapshot||getSelectedClip()!==clipId)throw Error();
        const url=URL.createObjectURL(blob),a=document.createElement('a');
        a.href=url;a.download='cut-studio-embedded-smart-source.psd';a.click();
        setTimeout(()=>URL.revokeObjectURL(url),2000);
        notify(en()?'Saved the selected editable embedded smart PNG source.':'선택한 편집 가능 스마트 PNG 원본을 저장했어요.');
      }catch{notify(en()?'Requires an exact local linked PNG source without authored effects.':'효과가 없는 정확한 로컬 연결 PNG 원본만 지원합니다.',true);}
      finally{busy=false;refresh();}
    });
    rgb16Button.addEventListener('click',()=>rgb16Input.click());
    sourceButton.addEventListener('click',async()=>{
      if(busy)return;
      busy=true;refresh();
      const local=(ko,enText)=>en()?enText:ko;
      try{
        const snapshot=JSON.stringify(getProject());
        const response=await fetch('/api/psd/rgb16-source',{method:'POST',headers:{
          'X-Cut-Studio':'local','Content-Type':'application/json'},body:snapshot});
        if(!response.ok)throw Error('No untouched local archive');
        if(JSON.stringify(getProject())!==snapshot)throw Error('Project changed');
        const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');
        a.href=url;a.download='cut-studio-original-rgb16.psd';a.click();
        setTimeout(()=>URL.revokeObjectURL(url),1500);
        notify(local('가져온 16비트 PSD 원본을 그대로 받았어요.','Downloaded the unchanged original 16-bit PSD.'));
      }catch(e){notify(local('아직 편집하지 않은 원본 레이어와 이 맥에 보관된 PSD가 있어야 해요.',
        'Requires the original unedited layer stack and its locally archived PSD.'),true);}
      finally{busy=false;refresh();}
    });
    edit16.addEventListener('click',async()=>{
      if(busy)return;
      busy=true;refresh();
      try{
        const snapshot=JSON.stringify(getProject());
        const response=await fetch('/api/psd/rgb16-edit-export',{method:'POST',headers:{
          'X-Cut-Studio':'local','Content-Type':'application/json'},body:snapshot});
        if(!response.ok||JSON.stringify(getProject())!==snapshot)throw Error();
        const blob=await response.blob();
        if(JSON.stringify(getProject())!==snapshot)throw Error();
        const url=URL.createObjectURL(blob),a=document.createElement('a');
        a.href=url;a.download='cut-studio-edited-rgb16.psd';a.click();
        setTimeout(()=>URL.revokeObjectURL(url),1500);
        notify(en()?'Saved exact original RGB16 pixels with layer edits.':'원본 16비트 픽셀을 유지한 채 레이어 편집을 저장했어요.');
      }catch{notify(en()?'Requires an archived RGB16 PSD with an opaque unchanged base. Edit only names, visibility, one sRGB Multiply layer, or byte-exact opacity (for example 20%, 40%, 60% or 80%).':
        '보관된 16비트 PSD와 불투명한 기본 레이어가 필요해요. 이름·표시·sRGB 곱하기 레이어 하나·정확한 불투명도(예: 20%, 40%, 60%, 80%)만 바꿀 수 있어요.',true);}
      finally{busy=false;refresh();}
    });
    sourceProof.addEventListener('click',async()=>{
      if(busy)return;
      const selected=getSelectedClip?.();
      if(!selected){notify(en()?'Select one layer from the original RGB16 PSD copy.':'16비트 PSD 원본 사본의 레이어를 선택하세요.',true);return;}
      busy=true;refresh();
      try{
        const snapshot=JSON.stringify(getProject());
        const response=await fetch('/api/psd/rgb16-layer-proof',{method:'POST',headers:{
          'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify({project:JSON.parse(snapshot),clipId:selected})});
        if(!response.ok||JSON.stringify(getProject())!==snapshot||getSelectedClip()!==selected)throw Error();
        const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');
        a.href=url;a.download='cut-studio-original-rgb16-layer.png';a.click();
        setTimeout(()=>URL.revokeObjectURL(url),1500);
        notify(en()?'Downloaded original layer pixels and ICC. This is not the edited image.':'원본 레이어 픽셀과 색상 프로파일을 받았어요. 편집 결과는 아닙니다.');
      }catch{notify(en()?'Select an unedited layer from its archived RGB16 PSD.':'보관된 RGB16 PSD의 편집하지 않은 레이어를 선택하세요.',true);}
      finally{busy=false;refresh();}
    });
    const say=(ko,eng)=>en()?eng:ko;
    async function requestFloat(file,options){
      const req=new TextEncoder().encode(JSON.stringify(options)),head=new ArrayBuffer(4);
      new DataView(head).setUint32(0,req.byteLength,false);
      const response=await fetch('/api/psd/float-edit',{method:'POST',headers:{
        'X-Cut-Studio':'local','Content-Type':'application/octet-stream'},body:new Blob([head,req,file])});
      if(!response.ok)throw Error();
      return response;
    }
    floatEdit.addEventListener('click',()=>floatEditInput.click());
    floatEditInput.addEventListener('change',async()=>{
      const file=floatEditInput.files?.[0];floatEditInput.value='';
      if(!file||busy)return;
      const refusal=()=>notify(say('불투명한 기본 레이어와 일반 위 레이어, 지원하는 ICC가 있는 단순 32비트 PSD만 편집할 수 있어요.',
        'Only simple Float32 PSDs with an opaque base, normal overlay and supported ICC can be edited.'),true);
      if(file.size>8*1024**2){refusal();return;}
      busy=true;refresh();
      try{
        const data=await (await requestFloat(file,{operation:'inspect'})).json();
        if(!Array.isArray(data.layers)||data.layers.length!==2)throw Error();
        const d=document.createElement('dialog'),title=document.createElement('h2'),desc=document.createElement('p'),status=document.createElement('p');
        d.id='psd-float-edit-dialog';title.textContent=say('32비트 PSD 레이어 편집','Edit float32 PSD layers');
        desc.textContent=say('레이어 이름과 위 레이어의 표시 여부만 변경해요. 원본 픽셀과 ICC는 그대로 유지하고 현재 프로젝트는 바꾸지 않아요.',
          'Edit names and overlay visibility only. Original pixels and ICC are preserved; the current project is not changed.');
        status.setAttribute('role','status');d.append(title,desc);
        const rows=data.layers.map((row,i)=>{
          const group=document.createElement('fieldset'), label=document.createElement('legend');
          const nameLabel=document.createElement('label'),name=document.createElement('input');
          const showLabel=document.createElement('label'),show=document.createElement('input');
          label.textContent=i?say('기본 레이어','Base layer'):say('위 레이어','Overlay');
          nameLabel.textContent=say('이름','Name');name.value=row.name;name.maxLength=80;name.required=true;
          name.dataset.floatName=String(i);nameLabel.append(name);
          show.type='checkbox';show.checked=row.visible;show.disabled=i===1;show.dataset.floatVisible=String(i);
          showLabel.append(show,document.createTextNode(say('표시','Visible')));group.append(label,nameLabel,showLabel);d.append(group);
          return {name,show};
        });
        const make=(id,caption)=>{const b=document.createElement('button');b.type='button';b.id=id;b.textContent=caption;return b;};
        const psd=make('psd-float-edit-download',say('편집 PSD 저장','Save edited PSD')),
          tiff=make('psd-float-edit-proof',say('32비트 합성 TIFF 받기','Download float32 composite TIFF')),
          close=make('psd-float-edit-close',say('닫기','Close'));
        const deliver=async operation=>{
          if(psd.disabled)return;
          psd.disabled=tiff.disabled=true;status.textContent='';
          try{
            const edits=rows.map(x=>({name:x.name.value,visible:x.show.checked}));
            const response=await requestFloat(file,{operation,digest:data.digest,edits});
            const blob=await response.blob();if(!d.open)return;
            const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;
            a.download=operation==='psd'?'cut-studio-edited-float32.psd':'cut-studio-float32-composite.tiff';a.click();
            setTimeout(()=>URL.revokeObjectURL(url),1500);
          }catch{status.textContent=say('편집 값을 저장할 수 없어요. 레이어 이름과 표시 상태를 확인해 주세요.','Cannot save this edit. Check the names and visibility.');}
          finally{psd.disabled=tiff.disabled=false;}
        };
        psd.addEventListener('click',()=>deliver('psd'));tiff.addEventListener('click',()=>deliver('tiff'));close.addEventListener('click',()=>d.close());
        d.append(psd,tiff,close,status);document.body.append(d);
        await new Promise(resolve=>{d.addEventListener('close',resolve,{once:true});d.showModal();});d.remove();
      }catch{refusal();}
      finally{busy=false;refresh();}
    });
    floatProof.addEventListener('click',()=>floatInput.click());
    const futureSelection=data=>new Promise(resolve=>{
      const panel=document.createElement('dialog'),title=document.createElement('h2'),help=document.createElement('p');
      panel.id='psd-float-proof-report';
      title.textContent=en()?'PSD float32 source layer proof':'32비트 PSD 원본 레이어 확인';
      help.textContent=en()?'Original cropped IEEE float32 RGBA TIFF only. Layer opacity is not baked; the project remains unchanged.':
        '원본 사각 영역을 32비트 부동소수점 RGBA TIFF로 저장해요. 레이어 불투명도는 따로 기록하며 프로젝트는 변경하지 않아요.';
      const choose=document.createElement('select'),cancel=document.createElement('button'),download=document.createElement('button');
      choose.id='psd-float-proof-layer';download.id='psd-float-proof-download';
      choose.setAttribute('aria-label',en()?'Source layer':'원본 레이어');
      choose.append(new Option(en()?'Select one layer':'레이어 선택',''));
      for(const [i,row] of data.layers.entries()){
        choose.append(new Option(row.name+' · '+row.bounds.join(', ')+' · '+(row.visible?'':'('+ (en()?'hidden':'숨김')+') ') + row.opacity+'/255',String(i)));
      }
      cancel.textContent=en()?'Cancel':'취소';download.textContent=en()?'Download TIFF':'TIFF 저장';download.disabled=true;
      choose.addEventListener('change',()=>download.disabled=choose.value==='');
      cancel.addEventListener('click',()=>panel.close(''));download.addEventListener('click',()=>panel.close(choose.value));
      panel.append(title,help,choose,cancel,download);document.body.append(panel);
      panel.addEventListener('close',()=>{const value=panel.returnValue;panel.remove();resolve(value||null);},{once:true});
      try{panel.showModal();}catch(e){panel.remove();resolve(null);}
    });
    floatInput.addEventListener('change',async()=>{
      const file=floatInput.files?.[0];floatInput.value='';
      if(!file||busy)return;
      if(!/\.psd$/i.test(file.name)||file.size>8*1024**2){
        notify(en()?'Choose a PSD up to 8 MiB.':'8 MiB 이하의 PSD 파일을 선택하세요.',true);return;
      }
      busy=true;refresh();
      const request=headers=>fetch('/api/psd/float-layer-proof',{method:'POST',headers:{
        'X-Cut-Studio':'local','Content-Type':'application/octet-stream',...headers},body:file});
      try{
        const checked=await request({});if(!checked.ok)throw Error();
        const data=await checked.json(), index=await futureSelection(data);
        if(index===null)return;
        const reply=await request({'X-PSD-Float-Layer':index,'X-PSD-Float-Digest':data.digest});
        if(!reply.ok)throw Error();
        const url=URL.createObjectURL(await reply.blob()),a=document.createElement('a');
        a.href=url;a.download='cut-studio-original-float32-layer.tiff';a.click();
        setTimeout(()=>URL.revokeObjectURL(url),1500);
        notify(en()?'Saved original float32 layer samples.':'32비트 원본 레이어 값을 저장했어요.');
      }catch{notify(en()?'Unsupported PSD float32 source proof.':'지원하지 않는 32비트 PSD 원본 형식이에요.',true);}
      finally{busy=false;refresh();}
    });
    invertButton.addEventListener('click',()=>invertInput.click());
    smartButton.addEventListener('click',()=>smartInput.click());
    styledTitleButton.addEventListener('click',()=>styledTitleInput.click());
    styledTitleInput.addEventListener('change',()=>selected(styledTitleInput,'styled-title-copy'));
    titleCopyButton.addEventListener('click',()=>titleCopyInput.click());
    titleCopyInput.addEventListener('change',()=>selected(titleCopyInput,'visible-title-copy'));
    vectorMaskButton.addEventListener('click',()=>vectorMaskInput.click());
    folderButton.addEventListener('click',()=>folderInput.click());
    blendButton.addEventListener('click',()=>blendInput.click());
    psbButton.addEventListener('click',()=>psbInput.click());
    b.addEventListener('click',()=>input.click());
    maskButton.addEventListener('click',()=>maskInput.click());
    async function selected(picker,mode,includeHidden=false,standardLayerOrder=false){
      const file=picker.files?.[0];picker.value='';
      if(!file||busy)return;
      const ctx=getContext();
      if(!positionedContextAllowed(ctx)){
        notify(en()?'Save an ordinary project copy before importing PSD/PSB layers.':'PSD/PSB 레이어를 가져오기 전에 일반 프로젝트 사본을 저장하세요.',true);return;
      }
      if(!window.CutStudioPSDReport.confirmPublicationInspection())return;
      if(mode==='psb-positioned-mask'&&ctx.assets){notify(en()?'Use a blank project without other registered assets.':'다른 등록 미디어가 없는 빈 프로젝트를 사용해 주세요.',true);return;}
      if(['blend-pair','folder-children','nested-folders','psb-nested-folders','ordinary-exact','psb-ordinary-exact','psb-ordinary-bottom-first','psb-layers','rgb16-copy','masked-blend','normal-matte','positioned-mask','psb-positioned-mask','invert-adjustment','smart-raster','smart-exact','vector-rectangle','visible-title-copy','styled-title-copy'].includes(mode)&&ctx.clips){notify(en()?'Open an empty timeline first.':'먼저 빈 타임라인을 열어 주세요.',true);return;}
      if(mode==='styled-title-copy'&&ctx.stillWorkingColor){notify(label().fail,true);return;}
      if(mode==='folder-children'&&(ctx.hasNestedPsd||ctx.hasOrdinaryExactPsd||ctx.hasPositionedMask)){notify(en()?'Open a separate blank timeline for one-level PSD folders.':'한 단계 PSD 폴더는 별도의 빈 타임라인으로 가져와 주세요.',true);return;}
      if(['normal-matte','nested-folders','psb-nested-folders','ordinary-exact','psb-ordinary-exact','psb-ordinary-bottom-first','positioned-mask','psb-positioned-mask'].includes(mode)&&(ctx.hasAdjustment||ctx.stillWorkingColor||['nested-folders','psb-nested-folders','ordinary-exact','psb-ordinary-exact','psb-ordinary-bottom-first','positioned-mask','psb-positioned-mask'].includes(mode)&&ctx.hasPsdRaster)){notify(en()?'Open an empty timeline without adjustments.':'조정 레이어 없는 빈 타임라인을 열어 주세요.',true);return;}
      if(['vector-rectangle','visible-title-copy','styled-title-copy'].includes(mode)&&(ctx.width!==1280||ctx.height!==720||ctx.hasAdjustment)){notify(en()?'Use an empty 1280 × 720 canvas without adjustments.':'조정 레이어 없는 빈 1280 × 720 캔버스를 사용하세요.',true);return;}
      const room=Math.min(16-ctx.tracks,180-ctx.clips,500-ctx.assets);
      if(mode==='invert-adjustment'&&(room<2||ctx.hasAdjustment)){notify(en()?'Open a timeline with two free tracks and no existing adjustment.':'트랙 두 개를 추가할 수 있고 기존 조정이 없는 타임라인을 열어 주세요.',true);return;}
      if(room<(['positioned-mask','psb-positioned-mask'].includes(mode)?2:['normal-matte','nested-folders','psb-nested-folders','ordinary-exact','psb-ordinary-exact','psb-ordinary-bottom-first','positioned-mask','psb-positioned-mask'].includes(mode)?3:['visible-title-copy','styled-title-copy'].includes(mode)?2:1)){notify(label().room,true);return;}
      const qhd=ctx.width===2560&&ctx.height===1440,psbMiB=qhd?32:24;
      if(file.size>(mode==='vector-rectangle'?12:['invert-adjustment','smart-raster','smart-exact','visible-title-copy','styled-title-copy'].includes(mode)?8:['nested-folders','psb-nested-folders','ordinary-exact','psb-ordinary-exact','psb-ordinary-bottom-first'].includes(mode)?24:['masked-blend','normal-matte','positioned-mask','psb-positioned-mask'].includes(mode)?16:mode==='psb-layers'?psbMiB:mode==='rgb16-copy'?24:96)*1024**2){notify(mode==='vector-rectangle'?(en()?'Vector rectangle PSD is limited to 12 MiB.':'벡터 사각형 PSD는 12 MiB까지만 지원해요.'):['smart-raster','smart-exact'].includes(mode)?(en()?'Embedded PNG PSD is limited to 8 MiB.':'내장 PNG PSD는 8 MiB까지만 지원해요.'):mode==='psb-layers'?(en()?'This PSB layer import is limited to '+psbMiB+' MiB.':'이 PSB 레이어 가져오기는 '+psbMiB+' MiB까지만 지원해요.'):mode==='invert-adjustment'?(en()?'Adjustment PSD is limited to 8 MiB.':'조정 PSD는 8 MiB까지만 지원해요.'):mode==='styled-title-copy'?(en()?'Styled title PSD is limited to 8 MiB.':'스타일 문자 PSD는 8 MiB까지만 지원해요.'):['nested-folders','psb-nested-folders','ordinary-exact','psb-ordinary-exact','psb-ordinary-bottom-first'].includes(mode)?(en()?'Exact layered PSD/PSB is limited to 24 MiB.':'정밀 레이어 PSD/PSB는 24 MiB까지만 지원해요.'):['masked-blend','normal-matte','positioned-mask','psb-positioned-mask'].includes(mode)?(en()?'Masked PSD is limited to 16 MiB.':'마스크 혼합 PSD는 16 MiB까지만 지원해요.'):['psb-layers','rgb16-copy'].includes(mode)?(en()?'This layer import is limited to 24 MiB.':'이 레이어 가져오기는 24 MiB까지만 지원해요.'):label().size,true);return;}
      busy=true;refresh();notify(label().wait);let positionedRegistered=false;
      try{
        const same=()=>{const now=getContext();return now.id===ctx.id&&
          samePositionedContext(ctx,now)&&
          (mode==='layers'||now.width===ctx.width&&now.height===ctx.height)&&(mode!=='invert-adjustment'||!now.hasAdjustment&&now.tracks<=14)&&
          (!['vector-rectangle','visible-title-copy','styled-title-copy','normal-matte','nested-folders','psb-nested-folders','ordinary-exact','psb-ordinary-exact','psb-ordinary-bottom-first','positioned-mask','psb-positioned-mask'].includes(mode)||!now.hasAdjustment)&&
          (!['normal-matte','nested-folders','psb-nested-folders','ordinary-exact','psb-ordinary-exact','psb-ordinary-bottom-first','positioned-mask','psb-positioned-mask','styled-title-copy'].includes(mode)||!now.stillWorkingColor)&&(!['nested-folders','psb-nested-folders','ordinary-exact','psb-ordinary-exact','psb-ordinary-bottom-first','positioned-mask','psb-positioned-mask'].includes(mode)||!now.hasPsdRaster)&&(mode!=='folder-children'||!now.hasNestedPsd&&!now.hasOrdinaryExactPsd&&!now.hasPositionedMask)&&
          (!['vector-rectangle','normal-matte','nested-folders','psb-nested-folders','ordinary-exact','psb-ordinary-exact','psb-ordinary-bottom-first','smart-exact','styled-title-copy','positioned-mask','psb-positioned-mask'].includes(mode)||(now.tracks===ctx.tracks&&now.assets===ctx.assets&&now.clips===ctx.clips))&&
          (!['blend-pair','folder-children','nested-folders','psb-nested-folders','ordinary-exact','psb-ordinary-exact','psb-ordinary-bottom-first','psb-layers','rgb16-copy','masked-blend','normal-matte','positioned-mask','psb-positioned-mask','invert-adjustment','smart-raster','smart-exact','vector-rectangle','visible-title-copy','styled-title-copy'].includes(mode)||!now.clips);};
        const r=await window.CutStudioPSDReport.request(file,mode,room,same,ctx,includeHidden,standardLayerOrder);
        if(!r){notify(label().cancelled);return;}
        positionedRegistered=r.mode!=='changed';
        if(r.mode==='changed'||!same()){if(positionedRegistered)warnPositioned('registered');else notify(label().switched,true);return;}
        if(r.mode==='composite'&&r.asset){
          if(addComposite?.(r.asset,ctx.id)!==true){warnPositioned('registered');return;}
          const done=document.documentElement.lang==='en'?'The flattened PSD was added to Media.':'PSD 합성 이미지를 미디어에 넣었어요.';
          notify(done);return;
        }
        const {layers}=r;
        if(!Array.isArray(layers)||!layers.length)throw Error(label().fail);
        if(addLayers(layers,ctx.id,mode==='psb-positioned-mask'?'positioned-mask':mode==='psb-nested-folders'?'nested-folders':['psb-ordinary-exact','psb-ordinary-bottom-first'].includes(mode)?'ordinary-exact':mode,includeHidden)===false){if(positionedRegistered)warnPositioned('registered');else notify(label().room,true);return;}
        notify(['visible-title-copy','styled-title-copy'].includes(mode)?(en()?'Original raster and hidden editable native title copy imported.':'원본 래스터와 숨겨진 편집 제목 사본을 가져왔어요.'):mode==='vector-rectangle'?(en()?'Editable vector rectangle imported.':'편집 가능한 벡터 사각형을 가져왔어요.'):mode==='masked-layers'?(en()?'PSD layer and separate alpha matte imported.':'PSD 레이어와 분리된 알파 매트를 가져왔어요.'):label().done);
      }catch(e){if(positionedRegistered||e?.positionedPublication==='uncertain')warnPositioned(positionedRegistered?'registered':'uncertain');else{const message=String(e?.message||'');notify(document.documentElement.lang==='en'&&message?message:label().fail,true);}}
      finally{busy=false;refresh();}
    }
    input.addEventListener('change',()=>selected(input,'layers'));
    rgb16Input.addEventListener('change',()=>selected(rgb16Input,'rgb16-copy'));
    smartInput.addEventListener('change',()=>selected(smartInput,'smart-raster'));
    smartExactButton.addEventListener('click',()=>smartExactInput.click());
    smartExactInput.addEventListener('change',()=>selected(smartExactInput,'smart-exact'));
    vectorMaskInput.addEventListener('change',()=>selected(vectorMaskInput,'vector-rectangle'));
    invertInput.addEventListener('change',()=>selected(invertInput,'invert-adjustment'));
    folderInput.addEventListener('change',()=>selected(folderInput,'folder-children'));
    nestedButton.addEventListener('click',()=>nestedInput.click());
    nestedInput.addEventListener('change',()=>selected(nestedInput,'nested-folders'));
    standardNestedButton.addEventListener('click',()=>standardNestedInput.click());
    standardNestedInput.addEventListener('change',()=>selected(standardNestedInput,'nested-folders',false,true));
    hiddenNestedButton.addEventListener('click',()=>hiddenNestedInput.click());
    hiddenNestedInput.addEventListener('change',()=>selected(hiddenNestedInput,'nested-folders',true,true));
    psbNestedButton.addEventListener('click',()=>psbNestedInput.click());
    psbNestedInput.addEventListener('change',()=>selected(psbNestedInput,'psb-nested-folders'));
    ordinaryButton.addEventListener('click',()=>ordinaryInput.click());
    ordinaryInput.addEventListener('change',()=>selected(ordinaryInput,'ordinary-exact'));
    psbBottomButton.addEventListener('click',()=>psbBottomInput.click());
    psbBottomInput.addEventListener('change',()=>selected(psbBottomInput,'psb-ordinary-bottom-first'));
    psbOrdinaryButton.addEventListener('click',()=>psbOrdinaryInput.click());
    psbOrdinaryInput.addEventListener('change',()=>selected(psbOrdinaryInput,'psb-ordinary-exact'));
    ordinaryHiddenButton.addEventListener('click',()=>ordinaryHiddenInput.click());
    ordinaryHiddenInput.addEventListener('change',()=>selected(ordinaryHiddenInput,'ordinary-exact',true));
    psbInput.addEventListener('change',()=>selected(psbInput,'psb-layers'));
    blendInput.addEventListener('change',()=>selected(blendInput,'blend-pair'));
    combinedButton.addEventListener('click',()=>combinedInput.click());
    combinedInput.addEventListener('change',()=>selected(combinedInput,'masked-blend'));
    normalButton.addEventListener('click',()=>normalInput.click());
    normalInput.addEventListener('change',()=>selected(normalInput,'normal-matte'));
    maskInput.addEventListener('change',()=>selected(maskInput,'masked-layers'));
    positionedPsbButton.addEventListener('click',()=>positionedPsbInput.click());
    positionedPsbInput.addEventListener('change',()=>selected(positionedPsbInput,'psb-positioned-mask'));
    positionedButton.addEventListener('click',()=>positionedInput.click());
    positionedInput.addEventListener('change',()=>selected(positionedInput,'positioned-mask'));
    new MutationObserver(refresh).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
    refresh();
  }
  window.CutStudioPSDLayers={mount,positionedContextAllowed,samePositionedContext};
})();
