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
  function mount({notify,getContext,addLayers,addComposite}){
    const toolbar=document.querySelector('.media-toolbar');
    if(!toolbar||document.getElementById('psd-layers-button'))return;
    const b=document.createElement('button');b.type='button';b.id='psd-layers-button';
    const input=document.createElement('input');input.id='psd-layers-input';input.type='file';input.accept='.psd,image/vnd.adobe.photoshop';input.hidden=true;
    const label=()=>words[document.documentElement.lang==='en'?'en':'ko'];
    let busy=false;
    const refresh=()=>{b.textContent=label().open;b.title=label().help;b.disabled=busy;};
    toolbar.after(b,input);
    b.addEventListener('click',()=>input.click());
    input.addEventListener('change',async()=>{
      const file=input.files?.[0];input.value='';
      if(!file||busy)return;
      const ctx=getContext();
      const room=Math.min(16-ctx.tracks,180-ctx.clips,500-ctx.assets);
      if(room<1){notify(label().room,true);return;}
      if(file.size>96*1024**2){notify(label().size,true);return;}
      busy=true;refresh();notify(label().wait);
      try{
        const same=()=>getContext().id===ctx.id;
        const r=await window.CutStudioPSDReport.request(file,'layers',room,same);
        if(!r){notify(label().cancelled);return;}
        if(r.mode==='changed'||!same()){notify(label().switched,true);return;}
        if(r.mode==='composite'&&r.asset){
          if(addComposite?.(r.asset,ctx.id)!==true){notify(label().room,true);return;}
          const done=document.documentElement.lang==='en'?'The flattened PSD was added to Media.':'PSD 합성 이미지를 미디어에 넣었어요.';
          notify(done);return;
        }
        const {layers}=r;
        if(!Array.isArray(layers)||!layers.length)throw Error(label().fail);
        if(addLayers(layers,ctx.id)===false){notify(label().room,true);return;}
        notify(label().done);
      }catch(e){const message=String(e?.message||'');notify(document.documentElement.lang==='en'&&message?message:label().fail,true);}
      finally{busy=false;refresh();}
    });
    new MutationObserver(refresh).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
    refresh();
  }
  window.CutStudioPSDLayers={mount};
})();
