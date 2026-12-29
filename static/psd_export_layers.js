(() => {
  'use strict';
  const words={
    ko:{title:'레이어 PSD',help:'현재 프레임의 영상·이미지·제목 트랙을 각각 픽셀 레이어로 PSD에 저장합니다.',busy:'PSD 레이어를 내보내고 있어요…',saved:'현재 프레임을 레이어 PSD로 저장했어요.',none:'현재 프레임에 저장할 영상·이미지·텍스트 레이어가 없어요.',large:'선택한 레이어와 해상도가 PSD 저장 한도를 넘어요. 트랙을 숨기거나 해상도를 낮춰 주세요.',failed:'레이어 PSD를 저장하지 못했어요. 미리보기가 로드된 다음 다시 시도하세요.'},
    en:{title:'Layered PSD',help:'Save visible video, image, and title tracks at the current frame as raster PSD layers.',busy:'Exporting PSD layers…',saved:'The current frame was saved as a layered PSD.',none:'No visible video, image or title layers at the current frame.',large:'The resolution or layer count exceeds the PSD export limit. Hide tracks or reduce the project resolution.',failed:'Layered PSD export failed. Try again after the preview finishes loading.'}
  };
  function mount({notify,getFrameLayers,getMatteRequest,getVectorRequest}){
    const anchor=document.querySelector('#psd-export-button');
    const viewer=document.querySelector('.viewer-panel .panel-head');
    if(!viewer||document.getElementById('psd-layered-export'))return;
    const button=document.createElement('button');button.type='button';button.id='psd-layered-export';
    const t=()=>words[document.documentElement.lang==='en'?'en':'ko'];
    let busy=false;
    const refresh=()=>{button.textContent=t().title;button.title=t().help;button.disabled=busy;};
    if(anchor)anchor.after(button);else viewer.append(button);
    const known=(text)=>new Error(text);
    function pixels(source,w,h){
      if(source instanceof Uint8Array||source instanceof Uint8ClampedArray){
        if(source.byteLength!==w*h*4)throw known(t().failed);
        return source;
      }
      if(!source)throw known(t().failed);
      const canvas=document.createElement('canvas');canvas.width=w;canvas.height=h;
      const ctx=canvas.getContext('2d',{willReadFrequently:true});
      ctx.drawImage(source,0,0,w,h);
      return ctx.getImageData(0,0,w,h,{colorSpace:"srgb",pixelFormat:"rgba-unorm8"}).data;
    }
    button.addEventListener('click',async()=>{
      if(busy)return;
      busy=true;refresh();notify(t().busy);
      try{
        const {width,height,composite,layers}=await getFrameLayers();
        if(!Array.isArray(layers)||!layers.length)throw known(t().none);
        if(!Number.isInteger(width)||!Number.isInteger(height)||Math.min(width,height)<1||Math.max(width,height)>8192||
           width*height>12e6||layers.length>16||(layers.length+1)*width*height*4>96*1024**2)throw known(t().large);
        const names=layers.map((l,i)=>Array.from(String(l.name||'Layer '+(i+1))).slice(0,80).join(''));
        const manifest=new TextEncoder().encode(JSON.stringify({width,height,names,...(layers[1]?.blendMode?{upperBlend:layers[1].blendMode}:layers.some(l=>l.opacity!=null)?{opacities:layers.map(l=>l.opacity??255)}:{})}));
        const header=new ArrayBuffer(4);new DataView(header).setUint32(0,manifest.byteLength,false);
        const sources=[pixels(composite,width,height),...layers.map(l=>pixels(l.canvas,width,height))];
        const resp=await fetch('/api/psd/export-layers',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream'},body:new Blob([header,manifest,...sources])});
        if(!resp.ok){
          const error=await resp.json().catch(()=>null);
          throw known(document.documentElement.lang==='en'&&error?.error?error.error:error?.error?.startsWith('Editable PSD blending')?'불투명한 배경에서 미리보기와 일치하는 혼합만 보존할 수 있어요. 합성 PNG로 저장하세요.':t().failed);
        }
        const url=URL.createObjectURL(await resp.blob()),a=document.createElement('a');a.href=url;a.download='cut-studio-layers.psd';a.click();
        setTimeout(()=>URL.revokeObjectURL(url),2000);notify(t().saved);
      }catch(e){
        const fallback=t().failed;
        const allowed=[t().none,t().large,t().failed,'레이어 PSD에는 이미지 두 장의 곱하기·스크린 혼합만 보존할 수 있어요. 다른 혼합은 합성 PNG로 저장하세요.','불투명한 배경에서 미리보기와 일치하는 혼합만 보존할 수 있어요. 합성 PNG로 저장하세요.'];
        notify(allowed.includes(e?.message)||document.documentElement.lang==='en'&&e?.message?e.message:fallback,true);
      }finally{busy=false;refresh();}
    });
    if(getMatteRequest){
      const hidden=document.createElement('button');hidden.type='button';hidden.id='psd-hidden-export';button.after(hidden);
      const en=()=>document.documentElement.lang==='en';
      const words=()=>en()?[
        'PSD including hidden layer',
        'Export two fully opaque visible PNGs and one muted binary-alpha PNG at native size. RGB endpoint pixels only; hidden pixels remain recoverable; not redaction.',
        'Hidden pixels will remain recoverable in this PSD. Do not share it as a redacted image. Export the hidden layer too?',
        'Saved PSD including one editable hidden layer. Its pixels remain in the file.',
        'Requires a 1280×720 project with two fully opaque visible PNG layers and one muted binary-alpha PNG layer at native size. Hidden pixels are not redaction.'
      ]:[
        '숨긴 레이어 포함 PSD',
        'RGB 채널이 0 또는 255이고, 불투명한 표시 PNG 2장과 이진 알파 숨긴 PNG 1장을 원본 크기로 저장합니다. 숨긴 픽셀은 복구할 수 있어 익명화가 아닙니다.',
        '숨긴 픽셀도 PSD에 남아 복구할 수 있어요. 가림 처리한 파일로 공유하면 안 됩니다. 숨긴 레이어도 저장할까요?',
        '편집 가능한 숨긴 레이어를 포함해 PSD를 저장했어요. 숨긴 픽셀은 파일에 남아 있어요.',
        '1280×720 프로젝트의 현재 프레임에 원본 크기·완전 불투명 표시 PNG 2장과 이진 알파 숨긴 PNG 1장이 필요해요. 숨김은 익명화가 아닙니다.'
      ];
      const parity=()=>en()?'Visible Canvas composite differs from the verified hidden PSD model; no file was saved.':'화면 합성과 검증된 숨긴 레이어 PSD 합성이 달라 파일을 저장하지 않았어요.';
      const label=()=>{[hidden.textContent,hidden.title]=words();};
      label();new MutationObserver(label).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      hidden.addEventListener('click',async()=>{
        if(hidden.disabled||!window.confirm(words()[2]))return;
        hidden.disabled=true;
        try{
          // Bind exact default visible Canvas capture to unchanged project/frame.
          const before=JSON.stringify(getMatteRequest()),requested=JSON.parse(before);
          const snap=await getFrameLayers({visibleCompositeOnly:true});
          if(!snap.isCurrent?.()||snap.frame!==requested.frame||JSON.stringify(getMatteRequest())!==before||
             snap.width!==1280||snap.height!==720)throw Error(words()[4]);
          const manifest=new TextEncoder().encode(JSON.stringify({...requested,includeHidden:true}));
          const header=new ArrayBuffer(4);new DataView(header).setUint32(0,manifest.byteLength,false);
          const response=await fetch('/api/psd/export-hidden-layers',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream'},body:new Blob([header,manifest,pixels(snap.composite,snap.width,snap.height)])});

          if(!response.ok){
            const fault=await response.json().catch(()=>null);
            if(fault?.error==='Visible Canvas composite differs from the verified hidden PSD model; no file was saved.')throw Error(parity());
            throw Error(words()[4]);
          }
          const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');
          a.href=url;a.download='cut-studio-includes-hidden-layers.psd';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
          notify(words()[3]);
        }catch(e){notify(e?.message===parity()?parity():words()[4],true);}
        finally{hidden.disabled=false;}
      });
    }
    if(getVectorRequest){
      const vector=document.createElement('button');vector.type='button';vector.id='psd-vector-mask-export';button.after(vector);
      const words=()=>document.documentElement.lang==='en'?[
        'PSD vector mask','Saved ordinary 720p project with one exact, already transparent rectangle image',
        'The vector mask is preserved; no hidden pixels are restored. Only the current image and rectangle are exported (not the project or its timing). Photoshop compatibility is unverified. Download?',
        'Saved a PSD with an editable rectangle mask.','Cannot export this vector mask. Save a 720p project with one exact rectangular image and unchanged source. Project and media were not changed.']:[
        'PSD 벡터 마스크','정확한 사각형과 이미 투명한 이미지 한 장이 있는 저장된 720p 일반 프로젝트',
        '벡터 마스크를 보존하지만 숨겨진 픽셀을 복구하지 않아요. 현재 이미지와 사각형만 저장하고 프로젝트 및 시간 정보는 저장하지 않아요. Photoshop 호환성은 아직 검증되지 않았어요. 다운로드할까요?',
        '편집 가능한 사각형 마스크 PSD를 저장했어요.','벡터 마스크를 저장할 수 없어요. 이미지 한 장과 정확한 사각형, 원본이 바뀌지 않은 720p 프로젝트를 저장해 주세요. 프로젝트와 미디어는 변경하지 않았어요.'];
      const text=()=>{[vector.textContent,vector.title]=words();};text();
      new MutationObserver(text).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      vector.addEventListener('click',async()=>{
        if(vector.disabled)return;
        vector.disabled=true;
        try{
          const snapshot=getVectorRequest();
          if(!snapshot?.isCurrent())throw Error();
          const body=snapshot.body;
          const headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
          const preview=await fetch('/api/psd/export-vector-mask/preview',{method:'POST',headers,body});
          if(!preview.ok||!snapshot.isCurrent())throw Error();
          const proof=await preview.json();
          if(!snapshot.isCurrent()||typeof proof.digest!=='string'||!(/^[a-f0-9]{64}$/).test(proof.digest)||
             proof.width!==1280||proof.height!==720||proof.sourceVerified!==true||proof.projectWritten!==false||
             proof.photoshopHostVerified!==false||!Array.isArray(proof.bounds)||proof.bounds.length!==4||
             !proof.bounds.every(Number.isInteger)||!Number.isInteger(proof.byteLength)||proof.byteLength<=0||proof.byteLength>8*1024**2)
            throw Error();
          if(!window.confirm(words()[2]))return;
          if(!snapshot.isCurrent())throw Error();
          const response=await fetch('/api/psd/export-vector-mask/confirm',{method:'POST',headers,
            body:JSON.stringify({...JSON.parse(body),digest:proof.digest,acknowledged:true})});
          if(!response.ok||!snapshot.isCurrent()||response.headers.get('Content-Type')!=='image/vnd.adobe.photoshop'||
             response.headers.get('Content-Length')!==String(proof.byteLength))throw Error();
          const blob=await response.blob();
          if(!snapshot.isCurrent()||blob.size!==proof.byteLength)throw Error();
          const url=URL.createObjectURL(blob),a=document.createElement('a');
          a.href=url;a.download='cut-studio-vector-mask.psd';a.click();
          setTimeout(()=>URL.revokeObjectURL(url),2000);notify(words()[3]);
        }catch{notify(words()[4],true);}
        finally{vector.disabled=false;}
      });
    }
    if(getMatteRequest){
      const matte=document.createElement('button');matte.type='button';matte.id='psd-matte-export';button.after(matte);
      const words=()=>document.documentElement.lang==='en'?['PSD raster mask','One full-canvas image and its separate alpha matte','Cannot preserve an editable PSD mask for this frame. Use PNG for the flattened result.','Saved an editable PSD raster mask.']:['PSD 래스터 마스크 저장','전체 캔버스 이미지와 별도 알파 매트만 지원','이 프레임의 PSD 마스크를 편집 가능한 상태로 저장할 수 없어요. 합성 결과만 필요하면 PNG를 선택하세요.','편집 가능한 PSD 래스터 마스크를 저장했어요.'];
      const text=()=>{[matte.textContent,matte.title]=words();};
      new MutationObserver(text).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});text();
      matte.addEventListener('click',async()=>{
        if(matte.disabled)return;
        matte.disabled=true;
        try{
          const response=await fetch('/api/psd/export-raster-mask',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(getMatteRequest())});
          if(!response.ok)throw Error(words()[2]);
          const url=URL.createObjectURL(await response.blob()), a=document.createElement('a');
          a.href=url;a.download='cut-studio-raster-mask.psd';a.click();
          setTimeout(()=>URL.revokeObjectURL(url),2000);notify(words()[3]);
        }catch{notify(words()[2],true);}
        finally{matte.disabled=false;}
      });
    }
    if(getMatteRequest){
      const psb=document.createElement('button');psb.type='button';psb.id='psb-layered-export';viewer.append(psb);
      const words=()=>document.documentElement.lang==='en'?['Layered PSB','Up to three dense or exact cropped 720p layers; eight cropped Full HD or QHD layers with exact native placement','Editable PSB requires an opaque PNG base and exactly placed, unmodified overlays within the raster budget.','Saved editable PSB raster layers.']:
        ['레이어 PSB','정확한 위치의 일반 레이어 최대 세 장(720p 잘린 레이어 포함), Full HD·QHD에서 잘린 레이어 포함 최대 여덟 장','불투명한 기본 PNG와 위치가 정확하고 효과 없는 오버레이가 필요하며, 픽셀 예산 내에서 저장돼요.','편집 가능한 PSB 픽셀 레이어를 저장했어요.'];
      const refreshPsb=()=>{[psb.textContent,psb.title]=words();};refreshPsb();
      new MutationObserver(refreshPsb).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      psb.addEventListener('click',async()=>{
        if(psb.disabled)return;
        psb.disabled=true;
        try{
          const response=await fetch('/api/psb/export-layers',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(getMatteRequest())});
          if(!response.ok)throw Error();
          const url=URL.createObjectURL(await response.blob()), a=document.createElement('a');
          a.href=url;a.download='cut-studio-layers.psb';a.click();
          setTimeout(()=>URL.revokeObjectURL(url),2000);notify(words()[3]);
        }catch{notify(words()[2],true);}
        finally{psb.disabled=false;}
      });
    }
    if(getMatteRequest){
      const button=document.createElement('button');button.type='button';button.id='psd-masked-blend-export';viewer.append(button);
      const en=()=>document.documentElement.lang==='en';
      const words=()=>{button.textContent=en()?'Masked blend PSD':'마스크 혼합 PSD';};words();
      new MutationObserver(words).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      button.addEventListener('click',async()=>{
        if(button.disabled)return;
        button.disabled=true;
        try{
          const response=await fetch('/api/psd/export-masked-blend',{method:'POST',headers:{
            'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(getMatteRequest())});
          if(!response.ok)throw Error();
          const url=URL.createObjectURL(await response.blob()), a=document.createElement('a');
          a.href=url;a.download='cut-studio-masked-blend.psd';a.click();
          setTimeout(()=>URL.revokeObjectURL(url),2000);
          notify(en()?'Saved two PSD layers and the separate raster mask.':'PSD 레이어 두 장과 래스터 마스크를 따로 저장했어요.');
        }catch{notify(en()?'Requires an opaque base and one ordinary Multiply/Screen PNG with a full-canvas alpha matte.':
          '불투명한 기본 레이어와 전체 알파 매트가 있는 곱하기·스크린 PNG가 필요해요.',true);}
        finally{button.disabled=false;}
      });
    }
    if(getMatteRequest){
      const normal=document.createElement('button');normal.type='button';normal.id='psd-normal-matte-export';viewer.append(normal);
      const en=()=>document.documentElement.lang==='en';
      const labels=()=>{normal.textContent=en()?'Exact normal matte PSD':'PSD 일반 레이어·매트 저장';};labels();
      new MutationObserver(labels).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      normal.addEventListener('click',async()=>{
        if(normal.disabled)return;
        normal.disabled=true;
        try{
          const response=await fetch('/api/psd/export-normal-matte',{method:'POST',headers:{
            'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(getMatteRequest())});
          if(!response.ok)throw Error();
          const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');
          a.href=url;a.download='cut-studio-normal-matte.psd';a.click();
          setTimeout(()=>URL.revokeObjectURL(url),2000);
          notify(en()?'Saved both raster layers, opacity and separate alpha mask.':'두 레이어와 불투명도, 별도 알파 매트를 저장했어요.');
        }catch{notify(en()?'Requires an exact opaque normal raster pair and an everywhere-partial matte.':'불투명 원본 일반 레이어 두 장과 부분 알파 매트가 필요해요.',true);}
        finally{normal.disabled=false;}
      });
    }
    if(getMatteRequest){
      const nested=document.createElement('button');nested.type='button';nested.id='psd-nested-folders-export';viewer.append(nested);
      const en=()=>document.documentElement.lang==='en';
      const labels=()=>{nested.textContent=en()?'Nested folder PSD':'PSD 중첩 폴더 저장';};labels();
      new MutationObserver(labels).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      nested.addEventListener('click',async()=>{
        if(nested.disabled)return;
        nested.disabled=true;
        try{
          const response=await fetch('/api/psd/export-nested-folders',{method:'POST',headers:{
            'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(getMatteRequest())});
          if(!response.ok)throw Error();
          const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');
          a.href=url;a.download='cut-studio-nested-folders.psd';a.click();
          setTimeout(()=>URL.revokeObjectURL(url),2000);
          notify(en()?'Saved editable nested folder hierarchy and raster layers.':'편집 가능한 중첩 폴더와 레이어를 저장했어요.');
        }catch{notify(en()?'Requires the exact visible nested folder raster project.':'원본 레이어를 유지하는 중첩 폴더 프로젝트만 지원해요.',true);}
        finally{nested.disabled=false;}
      });
    }
    if(getMatteRequest){
      const standard=document.createElement('button');standard.type='button';standard.id='psd-standard-nested-export';viewer.append(standard);
      const en=()=>document.documentElement.lang==='en';
      const labels=()=>{standard.textContent=en()?'Standard-order nested PSD':'표준 순서 PSD 중첩 폴더 저장';};labels();
      new MutationObserver(labels).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      standard.addEventListener('click',async()=>{
        if(standard.disabled)return;
        standard.disabled=true;
        try{
          const request={...getMatteRequest(),standardLayerOrder:true};
          const hidden=(request.project.tracks||[]).filter(t=>t.muted===true&&(request.project.clips||[]).some(c=>c.trackId===t.id));
          if(hidden.length){
            if(hidden.length!==1||!hidden[0].psdRaster?.folderPath?.length)throw Error();
            if(!window.confirm(en()?'Include recoverable hidden child pixels in this editable PSD? The child remains hidden but can be revealed. Do not use as a redacted sharing copy.':'숨은 자식 레이어의 원본 픽셀도 편집 PSD에 포함할까요? 숨김 상태지만 표시할 수 있습니다. 가림 처리된 공유용 사본으로 사용하지 마세요.'))return;
            request.includeHidden=true;
          }
          const response=await fetch('/api/psd/export-nested-folders',{method:'POST',headers:{
            'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(request)});
          if(!response.ok)throw Error();
          const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');
          a.href=url;a.download=request.includeHidden?'cut-studio-nested-folders-includes-hidden.psd':'cut-studio-nested-folders-top-down.psd';a.click();
          setTimeout(()=>URL.revokeObjectURL(url),2000);
          notify(en()?'Saved top-down PSD layer records and editable folder hierarchy.':'위-아래 순서 PSD 레이어 기록과 편집 가능한 중첩 폴더를 저장했어요.');
        }catch{notify(en()?'Requires the exact visible nested folder raster project.':'원본 레이어를 유지하는 중첩 폴더 프로젝트만 지원해요.',true);}
        finally{standard.disabled=false;}
      });
    }
    if(getMatteRequest){
      const nested=document.createElement('button');nested.type='button';nested.id='psb-nested-folders-export';viewer.append(nested);
      const en=()=>document.documentElement.lang==='en';
      const labels=()=>{nested.textContent=en()?'Nested folder PSB':'PSB 중첩 폴더 저장';};labels();
      new MutationObserver(labels).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      nested.addEventListener('click',async()=>{
        if(nested.disabled)return;
        nested.disabled=true;
        try{
          const response=await fetch('/api/psb/export-nested-folders',{method:'POST',headers:{
            'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(getMatteRequest())});
          if(!response.ok)throw Error();
          const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');
          a.href=url;a.download='cut-studio-nested-folders.psb';a.click();
          setTimeout(()=>URL.revokeObjectURL(url),2000);
          notify(en()?'Saved editable nested folder hierarchy and raster layers.':'편집 가능한 중첩 폴더와 레이어를 저장했어요.');
        }catch{notify(en()?'Requires the exact visible nested folder raster project.':'원본 레이어를 유지하는 중첩 폴더 프로젝트만 지원해요.',true);}
        finally{nested.disabled=false;}
      });
    }
    if(getMatteRequest){
      const exact=document.createElement('button');exact.type='button';exact.id='psd-ordinary-exact-export';viewer.append(exact);
      const en=()=>document.documentElement.lang==='en';
      const labels=()=>{exact.textContent=en()?'Exact multilayer PSD':'정밀 PSD 레이어 저장';};labels();
      new MutationObserver(labels).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      exact.addEventListener('click',async()=>{
        if(exact.disabled)return;
        exact.disabled=true;
        try{
          const request=getMatteRequest();
          const hidden=request.project.tracks.filter(t=>t.muted===true&&request.project.clips.some(c=>c.trackId===t.id));
          if(hidden.length){
            if(hidden.length!==1||hidden[0].psdRaster?.ordinaryExact!==true)throw Error();
            if(!window.confirm(en()?'Include recoverable hidden layer pixels in this editable PSD? They remain hidden but can be revealed. Do not use this as a redacted sharing copy.':'숨은 레이어의 원본 픽셀도 편집 PSD에 포함할까요? 숨김 상태지만 표시할 수 있습니다. 가림 처리된 공유용 사본으로 사용하지 마세요.'))return;
            request.includeHidden=true;
          }
          const response=await fetch('/api/psd/export-ordinary-exact',{method:'POST',headers:{
            'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(request)});
          if(!response.ok)throw Error();
          const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');
          a.href=url;a.download=request.includeHidden?'cut-studio-ordinary-exact-includes-hidden.psd':'cut-studio-ordinary-exact.psd';a.click();
          setTimeout(()=>URL.revokeObjectURL(url),2000);
          notify(en()?'Saved original raster bounds, layer pixels and opacity.':'원본 레이어 영역과 픽셀, 불투명도를 저장했어요.');
        }catch{notify(en()?'Requires an exact ordinary raster layer project.':'정밀 일반 래스터 레이어 프로젝트만 지원합니다.',true);}
        finally{exact.disabled=false;}
      });
    }
    if(getMatteRequest){
      const exactPsb=document.createElement('button');exactPsb.type='button';exactPsb.id='psb-ordinary-exact-export';viewer.append(exactPsb);
      const en=()=>document.documentElement.lang==='en';
      const labels=()=>{exactPsb.textContent=en()?'Exact ordinary PSB (experimental top-down RAW)':'정밀 일반 PSB 저장 (실험적 위→아래 RAW)';};labels();
      new MutationObserver(labels).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      exactPsb.addEventListener('click',async()=>{
        if(exactPsb.disabled)return;exactPsb.disabled=true;
        try{
          const original=getMatteRequest(),ids=new Set(original.project.clips.map(c=>c.assetId));
          const request={...original,project:{...original.project,assets:original.project.assets.filter(a=>ids.has(a.id))}};
          if(request.project.tracks.some(t=>t.muted===true&&request.project.clips.some(c=>c.trackId===t.id)))throw Error();
          const response=await fetch('/api/psb/export-ordinary-exact',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(request)});
          if(!response.ok)throw Error();
          const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');
          a.href=url;a.download='cut-studio-ordinary-exact.psb';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
          notify(en()?'Saved exact visible ordinary raster PSB in RAW format.':'표시 일반 레이어의 픽셀·영역을 RAW PSB로 저장했어요.');
        }catch{notify(en()?'Requires an exact visible ordinary raster project.':'정밀 표시 일반 래스터 프로젝트만 지원합니다.',true);}
        finally{exactPsb.disabled=false;}
      });
    }
    if(getMatteRequest){
      const bottomPsb=document.createElement('button');bottomPsb.type='button';bottomPsb.id='psb-ordinary-bottom-first-export';viewer.append(bottomPsb);
      const en=()=>document.documentElement.lang==='en';
      const labels=()=>{bottomPsb.textContent=en()?'Ordinary PSB (experimental bottom-first RAW)':'일반 PSB 저장 (실험적 아래→위 RAW)';};labels();
      new MutationObserver(labels).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      bottomPsb.addEventListener('click',async()=>{
        if(bottomPsb.disabled)return;bottomPsb.disabled=true;
        try{
          const original=getMatteRequest(),ids=new Set(original.project.clips.map(c=>c.assetId));
          const request={...original,project:{...original.project,assets:original.project.assets.filter(a=>ids.has(a.id))}};
          if(request.project.tracks.some(t=>t.muted===true&&request.project.clips.some(c=>c.trackId===t.id)))throw Error();
          const response=await fetch('/api/psb/export-ordinary-bottom-first',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(request)});
          if(!response.ok)throw Error();
          const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');
          a.href=url;a.download='cut-studio-ordinary-bottom-first.psb';a.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
          notify(en()?'Saved bottom-first ordinary PSB in RAW format; external compatibility is unverified.':'아래→위 일반 PSB를 RAW로 저장했어요. 외부 호환은 미검증입니다.');
        }catch{notify(en()?'Requires an exact visible ordinary raster project.':'정밀 표시 일반 래스터 프로젝트만 지원합니다.',true);}
        finally{bottomPsb.disabled=false;}
      });
    }
    if(getMatteRequest){
      const positioned=document.createElement('button');positioned.type='button';positioned.id='psd-positioned-mask-export';viewer.append(positioned);
      const en=()=>document.documentElement.lang==='en';
      const labels=()=>{positioned.textContent=en()?'Positioned bitmap mask PSD':'위치 지정 PSD 마스크 저장';};labels();
      new MutationObserver(labels).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      positioned.addEventListener('click',async()=>{
        if(positioned.disabled)return;
        positioned.disabled=true;
        try{
          const response=await fetch('/api/psd/export-positioned-mask',{method:'POST',headers:{
            'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(getMatteRequest())});
          if(!response.ok)throw Error();
          const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');
          a.href=url;a.download='cut-studio-positioned-mask.psd';a.click();
          setTimeout(()=>URL.revokeObjectURL(url),2000);
          notify(en()?'Saved the authored mask rectangle and outside default.':'원본 마스크 영역과 바깥쪽 기본값을 저장했어요.');
        }catch{notify(en()?'Requires the exact positioned matte and original source geometry.':'원본 영역을 유지하는 정확한 위치 지정 매트가 필요합니다.',true);}
        finally{positioned.disabled=false;}
      });
    }
    if(getMatteRequest){
      const positionedPsb=document.createElement('button');positionedPsb.type='button';positionedPsb.id='psb-positioned-mask-export';viewer.append(positionedPsb);
      const en=()=>document.documentElement.lang==='en';
      const labels=()=>{positionedPsb.textContent=en()?'Positioned bitmap mask PSB':'위치 지정 PSB 마스크 저장';};labels();
      new MutationObserver(labels).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      positionedPsb.addEventListener('click',async()=>{
        if(positionedPsb.disabled)return;
        positionedPsb.disabled=true;
        try{
          const response=await fetch('/api/psb/export-positioned-mask',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(getMatteRequest())});
          if(!response.ok)throw Error();
          const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');a.href=url;a.download='cut-studio-positioned-mask.psb';a.click();
          setTimeout(()=>URL.revokeObjectURL(url),2000);notify(en()?'Saved exact positioned bitmap mask PSB.':'정밀 위치 지정 PSB 마스크를 저장했어요.');
        }catch{notify(en()?'Requires the exact positioned matte and original source geometry.':'원본 영역을 유지하는 정확한 위치 지정 매트가 필요합니다.',true);}
        finally{positionedPsb.disabled=false;}
      });
    }
    if(getMatteRequest){
      const invert=document.createElement('button');invert.type='button';invert.id='psd-invert-export';viewer.append(invert);
      const en=()=>document.documentElement.lang==='en';
      const labels=()=>{invert.textContent=en()?'Editable adjustment PSD':'색 반전·포스터화 PSD 저장';};labels();
      new MutationObserver(labels).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      invert.addEventListener('click',async()=>{
        if(invert.disabled)return;
        invert.disabled=true;
        try{
          const response=await fetch('/api/psd/export-invert',{method:'POST',headers:{
            'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(getMatteRequest())});
          if(!response.ok)throw Error();
          const url=URL.createObjectURL(await response.blob()), a=document.createElement('a');
          a.href=url;a.download='cut-studio-adjustment.psd';a.click();
          setTimeout(()=>URL.revokeObjectURL(url),2000);
          notify(en()?'Saved the original raster and editable PSD adjustment.':'원본 레이어와 편집 가능한 조정 레이어을 PSD에 저장했어요.');
        }catch{notify(en()?'Editable adjustment PSD requires an opaque full-canvas PNG and one separate Invert or Posterize adjustment. Choose PNG for a flattened image.':
          '불투명한 전체 크기 PNG와 별도의 색 반전 또는 포스터화 조정이 하나씩 있어야 해요. 합성 결과만 필요하면 PNG를 선택하세요.',true);}
        finally{invert.disabled=false;}
      });
    }
    if(getMatteRequest){
      const folders=document.createElement('button');folders.type='button';folders.id='psd-folders-export';viewer.append(folders);
      const en=()=>document.documentElement.lang==='en';
      function labels(){folders.textContent=en()?'PSD with folders':'PSD 폴더 포함 저장';}labels();
      new MutationObserver(labels).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      folders.addEventListener('click',async()=>{
        if(folders.disabled)return;
        folders.disabled=true;
        try{
          const response=await fetch('/api/psd/export-folders',{method:'POST',headers:{
            'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(getMatteRequest())});
          if(!response.ok)throw Error();
          const url=URL.createObjectURL(await response.blob()),a=document.createElement('a');
          a.href=url;a.download='cut-studio-folders.psd';a.click();
          setTimeout(()=>URL.revokeObjectURL(url),2000);
          notify(en()?'Saved PSD raster layers and their folder structure.':'PSD 픽셀 레이어와 폴더 구조를 저장했어요.');
        }catch{notify(en()?'This frame cannot preserve the original PSD folders. Use composite PNG for an edited snapshot.':
          '이 프레임에서는 원래의 PSD 폴더를 유지할 수 없어요. 합성 결과만 필요하면 PNG를 선택하세요.',true);}
        finally{folders.disabled=false;}
      });
    }
    new MutationObserver(refresh).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
    refresh();
  }
  window.CutStudioPSDExportLayers={mount};
})();
