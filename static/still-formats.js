/* Still frame formats consume the same transparent canvas as Frame PNG. */
(() => {
  'use strict';
  const cap=96*1024**2, maxDim=8192;
  function encodeTIFF(width,height,rgba){
    if (!Number.isInteger(width)||!Number.isInteger(height)||width<1||height<1||width>maxDim||height>maxDim||
        width*height*4>cap||!(rgba instanceof Uint8ClampedArray||rgba instanceof Uint8Array)||rgba.byteLength!==width*height*4)
      throw new RangeError('Invalid TIFF raster');
    // TIFF 6.0, little endian/chunky RGB, RGBA with straight (unassociated) alpha.
    const line=width*4, rows=Math.min(height,Math.max(1,Math.min(64,Math.floor(65536/line))));
    const strips=Math.ceil(height/rows), entries=15;
    const padded=(v)=>(v+3)&~3;
    const bits=padded(8+2+entries*12+4), dpi=bits+8;
    const offs=dpi+8, counts=offs+(strips>1?strips*4:0), raster=counts+(strips>1?strips*4:0);
    const header=new ArrayBuffer(raster), v=new DataView(header);
    const s=(at,n)=>v.setUint16(at,n,true), l=(at,n)=>v.setUint32(at,n,true);
    s(0,0x4949);s(2,42);l(4,8);s(8,entries);
    const tags=[
      [256,4,1,width],[257,4,1,height],[258,3,4,bits],[259,3,1,1],[262,3,1,2],
      [273,4,strips,strips===1?raster:offs],[274,3,1,1],[277,3,1,4],[278,4,1,rows],
      [279,4,strips,strips===1?rgba.byteLength:counts],[282,5,1,dpi],[283,5,1,dpi],
      [284,3,1,1],[296,3,1,2],[338,3,1,2]
    ];
    tags.forEach(([tag,type,count,value],i)=>{
      const at=10+i*12;
      s(at,tag);s(at+2,type);l(at+4,count);
      if(type===3&&count===1)s(at+8,value);else l(at+8,value);
    });
    // Last IFD pointer is zero. Four 8-bit channels; conventional 96 px/in metadata.
    for(let i=0;i<4;i++)s(bits+i*2,8);
    l(dpi,96);l(dpi+4,1);
    if(strips>1)for(let i=0;i<strips;i++){
      l(offs+i*4,raster+i*rows*line);
      l(counts+i*4,Math.min(rows,height-i*rows)*line);
    }
    return new Blob([header,rgba],{type:'image/tiff'});
  }
  const words={
    ko:{
      button:'정지 이미지',title:'정지 이미지 형식',hint:'현재 합성 프레임을 프로젝트 해상도로 저장합니다.',
      format:'파일 형식',png:'PNG · 투명도 유지',srgb:'sRGB 프루프 PNG · 제한 합성',srgbAlpha:'sRGB 프루프 PNG · 투명도 유지',srgbLinear16:'sRGB 16비트 프루프 PNG · 선형광 합성',jpeg:'JPEG · 배경색으로 합성',tiff:'TIFF · 투명도 유지',
      matte:'JPEG 배경색',matteHint:'투명한 부분은 이 색으로 합쳐지고, JPEG에는 투명도가 남지 않아요.',
      quality:'JPEG 품질',tiffHint:'8비트 RGBA로 투명도를 유지합니다. 압축하지 않아 파일이 클 수 있어요.',
      pngHint:'8비트 RGBA로 투명도를 유지합니다.',srgbLinear16Hint:'sRGB·Display P3 RGBA16 PNG 네 장까지 선형광 sRGB에서 합성한 뒤 출력에서만 색을 자릅니다. 가로 720p, 정수 위치, 레이어 불투명도와 일반 합성만 지원하며 작업 화면은 바뀌지 않아요.',srgbAlphaHint:'720p 프로젝트와 같은 크기의 sRGB·Display P3 RGBA PNG를 두 장까지 지원합니다. 색을 sRGB로 변환한 뒤 정수 위치에서 보통 합성으로 겹칩니다. 효과와 다른 혼합 모드는 지원하지 않습니다.',srgbHint:'확인된 sRGB·Display P3 불투명 PNG를 sRGB로 변환해 합성합니다. 가로 720p, 화면을 채우는 바탕 PNG, 원본 크기와 정수 위치, 효과 없는 프레임만 지원합니다.',save:'프레임 저장',saving:'프레임 저장 중…',close:'닫기',
      proofPreview:'선형광 프루프 미리보기',proofBusy:'선형광 프루프를 만드는 중…',proofAlt:'sRGB 16비트 선형광 프루프의 화면 표시',
      success:'현재 프레임을 {0}로 저장했어요.',failure:'현재 프레임을 저장하지 못했어요.',
    },
    en:{
      button:'Still',title:'Still image format',hint:'Save the current composite at the project resolution.',
      format:'File format',png:'PNG · preserve transparency',srgb:'sRGB proof PNG · limited composite',srgbAlpha:'sRGB proof PNG · preserve transparency',srgbLinear16:'sRGB 16-bit proof PNG · linear-light composite',jpeg:'JPEG · flatten to background',tiff:'TIFF · preserve transparency',
      matte:'JPEG background',matteHint:'Transparent areas are composited over this color. JPEG cannot retain transparency.',
      quality:'JPEG quality',tiffHint:'Keeps transparency as 8-bit RGBA. Uncompressed TIFF files can be large.',
      pngHint:'Keeps transparency as 8-bit RGBA.',srgbLinear16Hint:'Composite up to four 720p sRGB or Display P3 RGBA16 stills in linear-light sRGB, clipping color only at output. Integer positions and layer opacity, no effects or additional blends. The editing preview does not change.',srgbAlphaHint:'Converts up to two sRGB or Display P3 RGBA PNGs at the same 720p size and integer positions, then layers them in normal mode. Effects and other blend modes are not supported.',srgbHint:'Converts verified opaque sRGB and Display P3 PNGs to sRGB before compositing. Landscape 720p with a full-frame base PNG; native size, integer positions and no effects.',save:'Save frame',saving:'Saving frame…',close:'Close',
      proofPreview:'Preview linear-light proof',proofBusy:'Building the linear-light proof…',proofAlt:'Screen display of the sRGB16 linear-light proof',
      success:'Saved the current frame as {0}.',failure:'Could not save the current frame.',
    }
  };
  function mount({getFrameLayers,getSrgbFrame,notify,canOpen,onOpen,pngButton,workingColor}){
    if(!pngButton||document.getElementById('still-format-dialog'))return;
    const text=()=>words[document.documentElement.lang==='en'?'en':'ko'];
    const el=(tag,role)=>{const node=document.createElement(tag);if(role)node.id=role;return node;};
    const opener=el('button','open-still-formats');opener.type='button';opener.setAttribute('aria-haspopup','dialog');
    pngButton.after(opener);
    const dialog=el('dialog','still-format-dialog');dialog.setAttribute('aria-labelledby','still-formats-title');
    const header=el('header');header.className='modal-head';
    const heading=el('h2','still-formats-title'),close=el('button','close-still-formats');close.type='button';
    header.append(heading,close);
    const form=el('form','still-formats-form'), intro=el('p');
    const label=(id,node)=>{
      const l=el('label'), word=el('span',id);l.append(word,node);return [l,word];
    };
    const choose=el('select','still-format-select');
    const options=Object.fromEntries(['png','jpeg','tiff',...(getSrgbFrame?['srgb','srgbAlpha','srgbLinear16']:[])].map(key=>{const o=el('option');o.value=key;choose.append(o);return [key,o];}));
    const working=el('input','still-working-color');working.type='checkbox';
    const [workingField,workingLabel]=label('still-working-color-label',working);
    const workingHint=el('p','still-working-color-hint');
    working.setAttribute('aria-describedby',workingHint.id);
    const [format,formatLabel]=label('still-format-label',choose);
    const flatten=el('div','still-jpeg-options');
    const color=el('input','still-jpeg-matte');color.type='color';color.value='#ffffff';
    const [matte,matteLabel]=label('still-matte-label',color);
    const quality=el('input','still-jpeg-quality');quality.type='range';quality.min='70';quality.max='100';quality.value='95';
    const qPercent=el('output','still-jpeg-quality-value');qPercent.htmlFor=quality.id;
    const qualityFields=el('span');qualityFields.className='still-quality-fields';qualityFields.append(quality,qPercent);
    const [q,qLabel]=label('still-quality-label',qualityFields);
    // A labelled control even though the range and its numeric readout share a wrapper.
    quality.setAttribute('aria-labelledby',qLabel.id);
    flatten.append(matte,q);
    const note=el('p','still-format-hint');note.setAttribute('aria-live','polite');
    const status=el('p','still-format-status');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
    const save=el('button','save-still-format');save.type='submit';save.className='primary';
    const proofButton=el('button','preview-srgb16-linear');proofButton.type='button';
    const proofImage=el('img','image-srgb16-linear-proof');proofImage.className='still-linear-proof-image';proofImage.hidden=true;
    form.append(intro,workingField,workingHint,format,flatten,note,proofButton,proofImage,status,save);dialog.append(header,form);document.body.append(dialog);
    let busy=false,previewing=false,errorMessage='',lastProof=null,proofUrl=null,lastProject=null;
    function refresh(){
      const t=text(), english=document.documentElement.lang==='en';
      const profile=workingColor?.();
      const active=Boolean(profile?.active);
      workingField.hidden=workingHint.hidden=!profile;
      working.checked=active;
      working.disabled=busy||!profile?.supported;
      workingLabel.textContent=english?'Use 16-bit linear-light sRGB for this project’s still images':'이 프로젝트의 정지 이미지에 16비트 선형광 sRGB 사용';
      workingHint.textContent=english?'Saved with the project. Applies to Frame PNG and Still exports only. The proof preview shows the managed result; timeline playback, PSD and video are unchanged.':'프로젝트에 저장돼요. 프레임 PNG와 정지 이미지 저장에만 적용돼요. 프루프에서 관리된 색을 확인할 수 있으며 타임라인 재생, PSD, 영상에는 적용하지 않아요.';
      if(active)choose.value='srgbLinear16';
      const mt=choose.value;
      opener.textContent=t.button;opener.title=t.title;opener.setAttribute('aria-label',t.title);
      heading.textContent=t.title;close.textContent=t.close;intro.textContent=t.hint;
      formatLabel.textContent=t.format;matteLabel.textContent=t.matte;qLabel.textContent=t.quality;
      for(const key of Object.keys(options)){options[key].textContent=t[key];options[key].disabled=active&&key!=='srgbLinear16';}
      flatten.hidden=mt!=='jpeg';qPercent.textContent=quality.value+'%';
      note.textContent=mt==='jpeg'?t.matteHint:mt==='tiff'?t.tiffHint:mt==='srgb'?t.srgbHint:mt==='srgbAlpha'?t.srgbAlphaHint:mt==='srgbLinear16'?t.srgbLinear16Hint:t.pngHint;
      proofButton.textContent=t.proofPreview;proofButton.hidden=mt!=='srgbLinear16';
      proofImage.alt=t.proofAlt;proofButton.disabled=busy;
      status.textContent=previewing?t.proofBusy:busy?t.saving:errorMessage;
      save.textContent=busy?t.saving:t.save;
      save.disabled=close.disabled=color.disabled=quality.disabled=busy;choose.disabled=busy||active;
      form.setAttribute('aria-busy',String(busy));
    }
    const encodeCanvas=(canvas,type,qualityValue)=>new Promise((resolve,reject)=>{
      canvas.toBlob(b=>b&&b.type===type?resolve(b):reject(new Error(text().failure)),type,qualityValue);
    });
    async function encodeCanvasStill(canvas,type){
      if(type==='png')return encodeCanvas(canvas,'image/png');
      const w=canvas.width,h=canvas.height;
      if(type==='tiff'){
        const d=canvas.getContext('2d').getImageData(0,0,w,h).data;
        return encodeTIFF(w,h,d);
      }
      const flattened=el('canvas');
      flattened.width=w;flattened.height=h;
      const ctx=flattened.getContext('2d',{alpha:false});
      ctx.fillStyle=/^#[0-9a-f]{6}$/i.test(color.value)?color.value:'#ffffff';
      ctx.fillRect(0,0,w,h);ctx.drawImage(canvas,0,0);
      return encodeCanvas(flattened,'image/jpeg',Number(quality.value)/100);
    }
    opener.addEventListener('click',()=>{
      if(dialog.open||busy||!canOpen())return;
      onOpen?.();errorMessage='';
      const profile=workingColor?.();
      if(profile?.active)choose.value='srgbLinear16';
      else if(profile?.id!==lastProject)choose.value='png';
      lastProject=profile?.id;refresh();dialog.showModal();
    });
    close.addEventListener('click',()=>{if(!busy)dialog.close();});
    dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
    function clearProof(){
      lastProof=null;proofImage.hidden=true;proofImage.removeAttribute('src');
      if(proofUrl){URL.revokeObjectURL(proofUrl);proofUrl=null;}
    }
    dialog.addEventListener('close',clearProof);
    working.addEventListener('change',()=>{
      if(busy||!workingColor?.()?.supported){refresh();return;}
      workingColor(working.checked);
      if(!working.checked)choose.value='png';
      clearProof();errorMessage='';refresh();
    });
    choose.addEventListener('change',()=>{clearProof();errorMessage='';refresh();});
    proofButton.addEventListener('click',async()=>{
      if(busy||choose.value!=='srgbLinear16'||!dialog.open)return;
      busy=previewing=true;clearProof();errorMessage='';refresh();
      try{
        const candidate=await getSrgbFrame(false,true);
        if(!candidate.isCurrent()||!dialog.open)throw Error(text().failure);
        proofUrl=URL.createObjectURL(candidate.blob);
        proofImage.src=proofUrl;await proofImage.decode();
        if(!candidate.isCurrent()||!dialog.open)throw Error(text().failure);
        lastProof=candidate;proofImage.hidden=false;
      }catch(e){clearProof();errorMessage=e?.message||text().failure;notify(errorMessage,true);}
      finally{busy=previewing=false;refresh();}
    });
    quality.addEventListener('input',refresh);
    form.addEventListener('submit',async e=>{
      e.preventDefault();if(busy||!dialog.open)return;
      const mt=workingColor?.()?.active?'srgbLinear16':choose.value;
      if(!Object.hasOwn(options,mt))return;
      busy=true;errorMessage='';refresh();
      try{
        const managed=['srgb','srgbAlpha','srgbLinear16'].includes(mt);
        const result=managed?(mt==='srgbLinear16'&&lastProof?.isCurrent()?lastProof:
          await getSrgbFrame(mt==='srgbAlpha',mt==='srgbLinear16')):await getFrameLayers({stillCanvas:true});
        const {frame,isCurrent}=result;
        const blob=managed?result.blob:await encodeCanvasStill(result.canvas,mt);
        if(!isCurrent())throw new Error(document.documentElement.lang==='en'?'The project changed; the frame was not saved.':'프로젝트가 바뀌어 프레임을 저장하지 않았어요.');
        const a=el('a'),url=URL.createObjectURL(blob);
        a.href=url;a.download='cut-studio-frame-'+String(frame).padStart(6,'0')+(mt==='jpeg'?'.jpg':mt==='srgb'?'-srgb.png':mt==='srgbAlpha'?'-srgb-alpha.png':mt==='srgbLinear16'?'-srgb16-linear.png':'.'+mt);
        a.click();setTimeout(()=>URL.revokeObjectURL(url),2500);
        notify(text().success.replace('{0}',(mt==='srgbLinear16'?'sRGB 16-bit PNG':managed?'sRGB PNG':mt.toUpperCase())));dialog.close();
      }catch(ex){errorMessage=ex?.message||text().failure;notify(errorMessage,true);}
      finally{busy=false;refresh();}
    });
    window.addEventListener('cutstudio:language',refresh);
    refresh();
  }
  const api=Object.freeze({mount,encodeTIFF});
  if(typeof module==='object'&&module?.exports)module.exports=api;
  if(typeof window==='object')window.CutStudioStillFormats=api;
})();