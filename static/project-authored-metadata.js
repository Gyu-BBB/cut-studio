(function(root){
  'use strict';
  const keys=['author','description','copyright'];
  const limits={author:[120,480],description:[600,2400],copyright:[120,480]};
  function normalize(value){
    if(!value||typeof value!=='object'||Array.isArray(value)||Object.keys(value).some(k=>!keys.includes(k)&&k!=='includeInExport'))return null;
    const enabled=Object.hasOwn(value,'includeInExport')?value.includeInExport:false;
    if(typeof enabled!=='boolean')return null;
    const out={};
    for(const key of keys){
      if(!Object.hasOwn(value,key))continue;
      const text=value[key];if(typeof text!=='string')return null;
      const [count,bytes]=limits[key],chars=[...text];
      if(chars.length>count)return null;
      if(!text)continue;
      if(!text.trim()||chars.some(c=>(/\p{C}|\p{Zl}|\p{Zp}/u.test(c))&&!(key==='description'&&c==='\n'))||
         new TextEncoder().encode(text).length>bytes)return null;
      out[key]=text;
    }
    if(!Object.keys(out).length)return enabled?null:{};
    return {...out,includeInExport:enabled};
  }
  function mount({get,apply,notify}){
    const document=root.document,$=id=>document.getElementById(id),tr=root.CutStudioLocale.tr;
    const dialog=$('project-metadata-dialog'),form=$('project-metadata-form'),status=$('project-metadata-status');
    let captured=null;
    const text=message=>{status.textContent=tr(message);};
    $('project-metadata-open').addEventListener('click',()=>{
      if(dialog.open)return;
      const current=get();captured={id:current.id,revision:current.revision,metadata:normalize(current.metadata)};
      if(!captured.metadata){notify('프로젝트 메타데이터 형식이나 길이가 올바르지 않아요.',true);captured=null;return;}
      for(const key of keys)form.elements[key].value=captured.metadata[key]??'';
      form.elements.includeInExport.checked=captured.metadata.includeInExport===true;status.textContent='';
      dialog.showModal();
    });
    $('project-metadata-close').addEventListener('click',()=>dialog.close());
    dialog.addEventListener('close',()=>{if(!dialog.open)captured=null;});
    form.addEventListener('submit',event=>{
      event.preventDefault();
      const now=get();
      if(!dialog.open||!captured||now.id!==captured.id||now.revision!==captured.revision){
        text('프로젝트가 변경됐어요. 메타데이터 창을 다시 열어 주세요.');return;
      }
      const next=normalize(Object.fromEntries([...keys.map(k=>[k,form.elements[k].value]),['includeInExport',form.elements.includeInExport.checked]]));
      if(!next){text('프로젝트 메타데이터 형식이나 길이가 올바르지 않아요.');return;}
      if(JSON.stringify(next)!==JSON.stringify(captured.metadata)){apply(next);notify('프로젝트 메타데이터를 적용했어요.');}
      dialog.close();
    });
  }
  const entry={normalize,mount};
  if(typeof module==='object'&&module.exports)module.exports=entry;
  if(root)root.CutStudioProjectAuthoredMetadata=entry;
})(typeof window==='object'?window:null);
