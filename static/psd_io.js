(() => {
  'use strict';
  const words = {
    ko: {
      select:'PSD·PSB 합성 이미지 가져오기', importHelp:'Photoshop PSD·PSB의 합성 이미지를 가져옵니다. 레이어는 분리하지 않습니다.',
      save:'PSD 프레임 저장', exportHelp:'현재 미리보기 한 프레임을 Photoshop PSD 이미지로 저장합니다.',
      wait:'PSD 처리 중…',cancelled:'PSD 가져오기를 취소했어요.',changed:'프로젝트가 바뀌어 PSD를 가져오지 않았어요.', loaded:'Photoshop 합성 이미지를 미디어에 넣었어요.', saved:'현재 프레임을 PSD로 저장했어요.',
      error:'PSD 작업을 완료하지 못했어요.', large:'PSD 파일은 최대 96 MiB까지 가져올 수 있어요.',
      png:'PSD의 합성 이미지를 읽지 못했어요. Photoshop에서 호환성을 최대로 저장해 다시 시도하세요.',
    },
    en: {
      select:'Import PSD/PSB composite',importHelp:'Import the embedded Photoshop composite; individual layers are not imported.',
      save:'Save PSD frame',exportHelp:'Save the current preview frame as a flattened Photoshop PSD.',
      wait:'Processing PSD…',cancelled:'PSD import cancelled.',changed:'The project changed; no PSD media was added.',loaded:'The flattened Photoshop image was added to Media.',saved:'The current frame was saved as a PSD.',
      error:'The PSD operation could not be completed.',large:'PSD imports are limited to 96 MiB.',
      png:'The embedded PSD composite could not be read. Save with Maximize Compatibility in Photoshop.',
    },
  };
  function mount({notify,getCanvas,addAssets,getContext}){
    const toolbar=document.querySelector('.media-toolbar'), viewer=document.querySelector('.viewer-panel .panel-head');
    if(!toolbar||!viewer||document.querySelector('#psd-import-button'))return;
    const input=document.createElement('input');input.type='file';input.accept='.psd,.psb,image/vnd.adobe.photoshop';input.hidden=true;
    const button=document.createElement('button');button.type='button';button.id='psd-import-button';
    const output=document.createElement('button');output.type='button';output.id='psd-export-button';
    const maxSize=96*1024*1024;
    const text=()=>words[document.documentElement.lang==='en'?'en':'ko'];
    let busy=false;
    const refresh=()=>{
      const t=text();button.textContent=t.select;button.title=t.importHelp;output.textContent=t.save;output.title=t.exportHelp;
      button.disabled=output.disabled=busy;
    };
    const fail=e=>{
      const t=text(), message=String(e?.message||'');
      notify(message.includes('embedded PSD composite')?t.png:(text()===words.en&&message?message:t.error),true);
    };
    toolbar.after(button,input);viewer.append(output);
    button.addEventListener('click',()=>input.click());
    input.addEventListener('change',async()=>{
      const file=input.files?.[0];input.value='';
      if(!file||busy)return;
      const ctx=getContext?.(),boundary=window.CutStudioPSDLayers;
      if(!boundary?.positionedContextAllowed(ctx)){notify(document.documentElement.lang==='en'?'Save an ordinary project copy before importing PSD/PSB.':'PSD/PSB를 가져오기 전에 일반 프로젝트 사본을 저장하세요.',true);return;}
      if(!window.CutStudioPSDReport.confirmPublicationInspection())return;
      const warn=registered=>{
        window.CutStudioPSDReport.markPublicationInspection();
        notify(document.documentElement.lang==='en'?(registered?'PSD/PSB media was registered but not applied. Inspect registered media and project before retrying.':'PSD/PSB publication may be incomplete or already done. Inspect registered media and project before retrying.'):(registered?'PSD/PSB 미디어는 등록됐지만 적용되지 않았습니다. 재시도 전에 등록 미디어와 프로젝트를 확인하세요.':'PSD/PSB 미디어 등록이 불완전하거나 이미 끝났을 수 있습니다. 재시도 전에 등록 미디어와 프로젝트를 확인하세요.'),true);
      };
      let registered=false;busy=true;refresh();notify(text().wait);
      try{
        const same=()=>boundary.samePositionedContext(ctx,getContext?.());
        if(await window.CutStudioPSDReport.psbHeaderBlocked(file)){notify(text().cancelled);return;}
        if(!same()){notify(text().changed,true);return;}
        if(file.size>maxSize){notify(text().large,true);return;}
        const r=await window.CutStudioPSDReport.request(file,'composite',16,same);
        if(!r){notify(text().cancelled);return;}
        registered=r.mode!=='changed';
        if(r.mode==='changed'||!same()){if(registered)warn(true);else notify(text().changed,true);return;}
        if(!r.asset||addAssets([r.asset])!==true){warn(registered);return;}notify(text().loaded);
      }catch(e){if(registered||e?.positionedPublication==='uncertain')warn(registered);else fail(e);}finally{busy=false;refresh();}
    });
    output.addEventListener('click',async()=>{
      const canvas=getCanvas();
      if(!canvas||!canvas.width||!canvas.height||busy)return;
      busy=true;refresh();notify(text().wait);
      try{
        const {width,height}=canvas;
        const rgba=canvas.getContext('2d').getImageData(0,0,width,height,{colorSpace:"srgb",pixelFormat:"rgba-unorm8"}).data;
        const blob=new Blob([rgba],{type:'application/octet-stream'});
        const response=await fetch('/api/psd/export',{method:'POST',headers:{
          'Content-Type':'application/octet-stream','X-Cut-Studio':'local','X-PSD-Width':String(width),'X-PSD-Height':String(height)
        },body:blob});
        if(!response.ok){
          const err=await response.json().catch(()=>null);
          throw new Error(err?.error||text().error);
        }
        const url=URL.createObjectURL(await response.blob()), a=document.createElement('a');
        a.href=url;a.download='cut-studio-frame.psd';a.click();
        setTimeout(()=>URL.revokeObjectURL(url),2000);notify(text().saved);
      }catch(e){fail(e);}finally{busy=false;refresh();}
    });
    new MutationObserver(refresh).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
    refresh();
  }
  window.CutStudioPSD={mount};
})();
