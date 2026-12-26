/* Explicit bottom-first flat raster asset stack, no timeline/legacy PSD changes. */
(() => {
 'use strict';
 const VISIBILITY_PROFILE='bottom-first-raster-stack-visibility-v1',VISIBILITY_IMPORT='bottom-first-raster-stack-visibility-import-v1';
 const IMPORT_PROFILE='bottom-first-raster-stack-import-v1',PROFILE='bottom-first-raster-stack-v1',OPACITY_PROFILE='bottom-first-raster-stack-opacity-v1',MIME='image/vnd.adobe.photoshop',LIMIT=8*1024*1024,MAX_PIXELS=1048576;
 const words={ko:{title:'호환 PSD 래스터 스택 (2–8장)',help:'타임라인이 아닌 등록 PNG 자산을 아래→위 순서로 지정합니다. 같은 크기(각 변 512px 이하, 총 레이어 픽셀 1,048,576 이하), 불투명 배경과 불투명 또는 0/255 알파 전경만 저장합니다. 일반 혼합이며 배경은 표시, 불투명도 255/255로 고정합니다. 위쪽 레이어의 표시 체크를 끄면 원본 픽셀·불투명도는 유지하고 합성에서만 제외합니다. 위쪽 레이어는 각각 0–255 불투명도 바이트를 지정할 수 있습니다. 255는 100%, 0은 0%입니다. 표시된 레이어의 255 외 불투명도는 별도 불투명도 형식, 숨김 레이어가 있으면 전용 표시 상태 형식을 사용합니다(합성 미리보기의 외부 호환 미검증). 부분 픽셀 알파·스마트 객체·그룹·효과는 지원하지 않아요. 기존 PSD 순서를 변경하지 않습니다.',add:'레이어 추가',remove:'마지막 레이어 제거',refresh:'자산 목록 새로고침',save:'스택 미리 확인 후 PSD 저장',choose:'선택하세요',name:'레이어 이름',opacity:'불투명도 (0–255)',opacityConfirm:'불투명도는 0–255 바이트로 보존하며 합성 미리보기의 외부 호환은 아직 검증되지 않았어요.',layer:i=>i===0?'아래 배경 (1)':`위쪽 레이어 (${i+1})`,confirm:'지정한 자산만 아래→위 순서의 PSD로 저장할까요? 원본과 타임라인은 변경하지 않아요. Photoshop 전체 호환은 미검증입니다.',bad:'정확한 PNG 스택 조건을 확인하지 못했어요.',changed:'선택이나 프로젝트가 바뀌었어요. 다시 선택하세요.',done:'호환 PSD 래스터 스택을 저장했어요.',cancel:'작업을 취소했어요.'},
 en:{title:'Compatible PSD raster stack (2–8 layers)',help:'Choose registered PNG assets, bottom to top, not the timeline. Same size (max 512px per side, total layer pixels max 1,048,576), opaque base and opaque/binary-alpha upper layers only. Normal blend; the base is always visible at opacity 255/255. Uncheck an upper layer to retain its pixels and opacity but exclude it from the composite. Each upper layer has its own opacity byte from 0–255 (0%–100%). Visible layers with opacity other than 255 use the opacity profile; any hidden layer uses the visibility profile. External recomposition is unverified. Fractional pixel alpha, smart objects, groups and effects are unsupported. Existing PSD order is unchanged.',add:'Add layer',remove:'Remove last layer',refresh:'Refresh assets',save:'Preview and save PSD stack',choose:'Select…',name:'Layer name',opacity:'Opacity (0–255)',opacityConfirm:'Opacity is stored as an exact 0–255 byte; external recomposition of the preview is unverified.',layer:i=>i===0?'Bottom base (1)':`Upper layer (${i+1})`,confirm:'Save only the selected assets as a bottom-first PSD? Originals and timeline are unchanged. Full Photoshop compatibility is unverified.',bad:'Could not verify an exact PNG stack.',changed:'Selection or project changed. Select again.',done:'Saved the compatible PSD raster stack.',cancel:'Cancelled.'}};
 const exact=(v,keys)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
 const idOK=id=>typeof id==='string'&&/^[0-9a-f]{32}$/.test(id);
 const nameOK=s=>typeof s==='string'&&s.length>=1&&s.length<=65&&s.trim()===s&&!/^[.]|[.]$|[\\/:]/u.test(s)&&[...s].every(ch=>ch===' '||!/[\p{C}\p{Z}]/u.test(ch));
 const opacityOK=n=>Number.isInteger(n)&&n>=0&&n<=255;
 const opacityValue=s=>typeof s==='string'&&/^(?:0|[1-9][0-9]{0,2})$/.test(s)&&Number(s)<=255?Number(s):NaN;
 const sizeOK=n=>Number.isSafeInteger(n)&&n>=1&&n<=512;
 const eligible=a=>a&&idOK(a.id)&&a.url==='/media/'+a.id&&a.type==='image'&&a.hasAudio===false&&typeof a.name==='string'&&/\.png$/i.test(a.name)&&sizeOK(a.width)&&sizeOK(a.height)&&!['previewUrl','previewFilename','colorConversion','nativeHdr10'].some(k=>k in a);
 const digestOK=s=>typeof s==='string'&&/^[0-9a-f]{64}$/.test(s);
 const need=v=>{if(!v)throw Error('bad');};
 function selected(c,rows){
   need(c&&typeof c.id==='string'&&Array.isArray(c.assets)&&c.assets.length<=500&&Array.isArray(rows)&&rows.length>=2&&rows.length<=8);
   const assets=rows.map(r=>{const found=c.assets.filter(a=>eligible(a)&&a.id===r.assetId);need(found.length===1&&nameOK(r.name));return found[0];});
   need(new Set(rows.map(r=>r.assetId)).size===rows.length&&new Set(rows.map(r=>r.name)).size===rows.length);
   const [a]=assets;need(assets.every(b=>b.width===a.width&&b.height===a.height)&&a.width*a.height*rows.length<=MAX_PIXELS);
   const ops=rows.map(r=>Object.hasOwn(r,'opacityByte')?r.opacityByte:255);need(ops.every(opacityOK)&&ops[0]===255);
   const vis=rows.map(r=>Object.hasOwn(r,'visible')?r.visible:true);need(vis.every(v=>typeof v==='boolean')&&vis[0]===true);
   const hidden=vis.some(v=>!v),fractional=ops.some(op=>op!==255);
   const req={profile:hidden?VISIBILITY_PROFILE:fractional?OPACITY_PROFILE:PROFILE,layers:rows.map((r,i)=>hidden?({assetId:r.assetId,name:r.name,opacityByte:ops[i],visible:vis[i]}):fractional?({assetId:r.assetId,name:r.name,opacityByte:ops[i]}):({assetId:r.assetId,name:r.name}))};
   return {req,w:a.width,h:a.height,stamp:JSON.stringify([c.id,assets.map(a=>({id:a.id,name:a.name,width:a.width,height:a.height,url:a.url})),req])};
 }
 const visOK=(v,count)=>Array.isArray(v)&&v.length===count&&v.every(x=>typeof x==='boolean')&&v[0]===true&&v.some(x=>!x);
 function visibilityReportOK(r,w,h,count,ops,vis){return exact(r,['profile','width','height','layerCount','wireOrder','opacityBytes','visibilities','normalBlend','binaryAlphaOnly','previewRounding'])&&r.profile===VISIBILITY_PROFILE&&r.width===w&&r.height===h&&r.layerCount===count&&r.wireOrder==='bottom-to-top'&&r.normalBlend===true&&r.binaryAlphaOnly===true&&r.previewRounding==='exact-rational-nearest-byte'&&Array.isArray(r.opacityBytes)&&r.opacityBytes.length===count&&r.opacityBytes.every((op,i)=>opacityOK(op)&&op===ops[i])&&visOK(r.visibilities,count)&&r.visibilities.every((v,i)=>v===vis[i]);}
 function previewOK(v,w,h,count,ops=null,vis=null){
   const r=v?.report;
   if(vis!==null)return exact(v,['digest','report'])&&digestOK(v.digest)&&visibilityReportOK(r,w,h,count,ops,vis);
   if(ops!==null)return exact(v,['digest','report'])&&digestOK(v.digest)&&exact(r,['profile','width','height','layerCount','wireOrder','visible','opacityBytes','normalBlend','binaryAlphaOnly','previewRounding'])&&r.profile===OPACITY_PROFILE&&r.width===w&&r.height===h&&r.layerCount===count&&r.wireOrder==='bottom-to-top'&&r.visible===true&&r.normalBlend===true&&r.binaryAlphaOnly===true&&r.previewRounding==='exact-rational-nearest-byte'&&Array.isArray(r.opacityBytes)&&r.opacityBytes.length===count&&r.opacityBytes.every((op,i)=>opacityOK(op)&&op===ops[i]);
   return exact(v,['digest','report'])&&digestOK(v.digest)&&exact(r,['profile','width','height','layerCount','wireOrder','visible','opacity','normalBlend','binaryAlphaOnly'])&&r.profile===PROFILE&&r.width===w&&r.height===h&&r.layerCount===count&&r.wireOrder==='bottom-to-top'&&r.visible===true&&r.opacity===255&&r.normalBlend===true&&r.binaryAlphaOnly===true;
 }
 function importPreviewOK(v,capacity,hidden=false){const r=v?.report;
   if(hidden){
     if(!exact(v,['digest','report'])||!digestOK(v.digest)||!exact(r,['profile','width','height','layerCount','wireOrder','sourceProfile','names','opacityBytes','visibilities','normalBlend','binaryAlphaOnly','previewRounding'])||r.profile!==VISIBILITY_IMPORT||r.sourceProfile!==VISIBILITY_PROFILE||!sizeOK(r.width)||!sizeOK(r.height)||!Number.isInteger(r.layerCount)||r.layerCount<2||r.layerCount>capacity||r.width*r.height*r.layerCount>MAX_PIXELS||!Array.isArray(r.names)||r.names.length!==r.layerCount||!r.names.every(nameOK)||new Set(r.names).size!==r.layerCount||!Array.isArray(r.opacityBytes)||r.opacityBytes[0]!==255||!visOK(r.visibilities,r.layerCount))return false;
     const {sourceProfile,names,...rest}=r;return visibilityReportOK({...rest,profile:VISIBILITY_PROFILE},r.width,r.height,r.layerCount,r.opacityBytes,r.visibilities);
   }
   return exact(v,['digest','report'])&&digestOK(v.digest)&&exact(r,['profile','width','height','layerCount','wireOrder','sourceProfile','names','opacityBytes','normalBlend','binaryAlphaOnly'])
    &&r.profile===IMPORT_PROFILE&&sizeOK(r.width)&&sizeOK(r.height)&&Number.isInteger(r.layerCount)&&r.layerCount>=2&&r.layerCount<=capacity&&r.width*r.height*r.layerCount<=MAX_PIXELS
    &&r.wireOrder==='bottom-to-top'&&r.normalBlend===true&&r.binaryAlphaOnly===true&&Array.isArray(r.names)&&r.names.length===r.layerCount&&r.names.every(nameOK)&&new Set(r.names).size===r.layerCount
    &&Array.isArray(r.opacityBytes)&&r.opacityBytes.length===r.layerCount&&r.opacityBytes[0]===255&&r.opacityBytes.every(opacityOK)
    &&r.sourceProfile===(r.opacityBytes.every(o=>o===255)?PROFILE:OPACITY_PROFILE);
 }
 function importResultOK(v,p,hidden=false){const r=p.report;
   return exact(v,['mode','report','digest','layers'])&&v.mode===(hidden?VISIBILITY_IMPORT:IMPORT_PROFILE)&&v.digest===p.digest&&importPreviewOK({digest:v.digest,report:v.report},r.layerCount,hidden)
    &&JSON.stringify(v.report)===JSON.stringify(r)&&Array.isArray(v.layers)&&v.layers.length===r.layerCount&&new Set(v.layers.map(x=>x.asset?.id)).size===r.layerCount
    &&v.layers.every((x,i)=>exact(x,['originalLayerIndex','name','opacityByte','asset','visible','sourceSha256'])&&x.originalLayerIndex===i&&x.name===r.names[i]&&x.opacityByte===r.opacityBytes[i]
      &&x.visible===(hidden?r.visibilities[i]:true)&&digestOK(x.sourceSha256)&&eligible(x.asset)&&x.asset.width===r.width&&x.asset.height===r.height&&x.asset.duration===5&&x.asset.name==='PSD layer '+String(i+1).padStart(2,'0')+'.png');
 }
 function mount({notify,getContext,addAssets}){
   const toolbar=document.querySelector('.media-toolbar');if(!toolbar||document.getElementById('psd-bottom-first-stack'))return;
   const t=()=>words[document.documentElement.lang==='en'?'en':'ko'];const make=(tag,id)=>{const e=document.createElement(tag);if(id)e.id=id;return e;};
   const panel=make('details','psd-bottom-first-stack'),summary=make('summary'),help=make('p'),container=make('div'),add=make('button','psd-stack-add'),remove=make('button','psd-stack-remove'),refreshButton=make('button','psd-stack-refresh'),save=make('button','psd-stack-save');
   for(const b of [add,remove,refreshButton,save])b.type='button';const importLabel=make('label'),importFile=make('input','psd-stack-import-file'),importButton=make('button','psd-stack-import'),hiddenImportLabel=make('label'),hiddenImport=make('input','psd-stack-hidden-import');hiddenImport.type='checkbox';hiddenImport.checked=false;hiddenImportLabel.htmlFor=hiddenImport.id;importFile.type='file';importFile.accept='.psd';importLabel.htmlFor=importFile.id;importButton.type='button';
   panel.append(summary,help,container,add,remove,refreshButton,save,importLabel,importFile,hiddenImportLabel,hiddenImport,importButton);toolbar.after(panel);
   let rows=[],busy=false;
   function getRows(){return rows.map(r=>({assetId:r.select.value,name:r.name.value,opacityByte:opacityValue(r.opacity.value),visible:r.visible.checked}));}
   function assets(){const c=getContext();return Array.isArray(c?.assets)?c.assets.filter(eligible).filter((a,i,x)=>x.findIndex(b=>b.id===a.id)===i):[];}
   function refresh(){for(const r of rows){const old=r.select.value,list=assets();r.select.replaceChildren();const o=make('option');o.value='';o.textContent=t().choose;r.select.append(o);for(const a of list){const o=make('option');o.value=a.id;o.textContent=`${a.name} (${a.width}×${a.height})`;r.select.append(o);}r.select.value=list.some(a=>a.id===old)?old:'';}}
   function update(){const w=t();summary.textContent=w.title;help.textContent=w.help;for(const [i,r] of rows.entries()){r.label.textContent=w.layer(i);r.nameLabel.textContent=w.name;r.opacityLabel.textContent=w.opacity;r.select.disabled=r.name.disabled=busy;r.opacity.disabled=busy||i===0;r.visible.disabled=busy||i===0;r.visibleLabel.textContent=document.documentElement.lang==='en'?'Visible':'표시';}
     add.textContent=w.add;remove.textContent=w.remove;refreshButton.textContent=w.refresh;save.textContent=w.save;add.disabled=busy||rows.length>=8;remove.disabled=busy||rows.length<=2;refreshButton.disabled=save.disabled=busy;importLabel.textContent=document.documentElement.lang==='en'?'Explicit bottom-first stack file (not a timeline)':'전용 아래→위 스택 파일 (타임라인 아님)';importButton.textContent=document.documentElement.lang==='en'?'Review and import stack sources':'스택 원본 미리 확인 후 가져오기';hiddenImportLabel.textContent=document.documentElement.lang==='en'?'Import exact hidden-layer stack profile':'숨김 레이어 전용 스택 형식 가져오기';importFile.disabled=importButton.disabled=hiddenImport.disabled=busy;}
   function append(){if(rows.length>=8)return;const i=rows.length,label=make('label'),select=make('select','psd-stack-asset-'+i),nameLabel=make('label'),name=make('input','psd-stack-name-'+i),opacityLabel=make('label'),opacity=make('input','psd-stack-opacity-'+i),visibleLabel=make('label'),visible=make('input','psd-stack-visible-'+i),wrap=make('div');opacity.type='number';opacity.min='0';opacity.max='255';opacity.step='1';opacity.value='255';opacityLabel.htmlFor=opacity.id;visible.type='checkbox';visible.checked=true;visibleLabel.htmlFor=visible.id;name.type='text';name.maxLength=65;label.htmlFor=select.id;nameLabel.htmlFor=name.id;wrap.append(label,select,nameLabel,name,opacityLabel,opacity,visibleLabel,visible);container.append(wrap);rows.push({label,select,nameLabel,name,opacityLabel,opacity,visibleLabel,visible,wrap});select.addEventListener('change',()=>{if(!name.value){const a=assets().find(a=>a.id===select.value);const n=a?.name.replace(/\.png$/i,'');if(nameOK(n))name.value=n;}});refresh();update();}
   append();append();add.addEventListener('click',()=>{if(!busy)append();});remove.addEventListener('click',()=>{if(!busy&&rows.length>2){rows.pop().wrap.remove();update();}});refreshButton.addEventListener('click',()=>{if(!busy)refresh();});panel.addEventListener('toggle',()=>{if(panel.open&&!busy)refresh();});
   function current(stamp){try{return selected(getContext(),getRows()).stamp===stamp;}catch{return false;}}
   save.addEventListener('click',async()=>{
     if(busy)return;busy=true;update();try{
       const s=selected(getContext(),getRows()),hidden=s.req.profile===VISIBILITY_PROFILE,partial=hidden||s.req.profile===OPACITY_PROFILE,ops=partial?s.req.layers.map(r=>r.opacityByte):null,vis=hidden?s.req.layers.map(r=>r.visible):null,headers={'X-Cut-Studio':'local','Content-Type':'application/json'},call=body=>fetch(hidden?'/api/psd/export-bottom-first-raster-stack-visibility':partial?'/api/psd/export-bottom-first-raster-stack-opacity':'/api/psd/export-bottom-first-raster-stack',{method:'POST',headers,body:JSON.stringify(body)});
       const first=await call(s.req);need(first.status===409);const p=await first.json();need(previewOK(p,s.w,s.h,s.req.layers.length,ops,vis));if(!current(s.stamp))throw Error('changed');
       if(!window.confirm(t().confirm+(partial?'\n'+t().opacityConfirm:'')+'\n'+s.req.layers.map((r,i)=>`${i+1}. ${r.name}${partial?' ('+r.opacityByte+'/255'+(hidden&&!r.visible?(document.documentElement.lang==='en'?', hidden':', 숨김'):'')+')':''}`).join('\n')+`\n${s.w}×${s.h}`)){notify(t().cancel);return;}
       if(!current(s.stamp))throw Error('changed');const response=await call({...s.req,confirmationDigest:p.digest});need(response.status===200&&response.headers.get('Content-Type')===MIME);
       if(!current(s.stamp))throw Error('changed');const blob=await response.blob();need(blob.type===MIME&&blob.size>=32&&blob.size<=LIMIT);
       const magic=new Uint8Array(await blob.slice(0,6).arrayBuffer());need(magic.length===6&&magic.every((v,i)=>v===[56,66,80,83,0,1][i]));if(!current(s.stamp))throw Error('changed');
       const url=URL.createObjectURL(blob),a=make('a');a.href=url;a.download=hidden?'cut-studio-bottom-first-raster-stack-visibility.psd':partial?'cut-studio-bottom-first-raster-stack-opacity.psd':'cut-studio-bottom-first-raster-stack.psd';try{a.click();}finally{setTimeout(()=>URL.revokeObjectURL(url),1500);}notify(t().done);
     }catch(e){notify(e?.message==='changed'?t().changed:t().bad,true);}finally{busy=false;refresh();update();}
   });
   const iw=()=>document.documentElement.lang==='en'?{consent:'Import this exact bottom-first raster profile only? Registers PNG sources and restores stack order/opacity/visibility, not timeline clips. Existing legacy PSD order is unchanged; Photoshop host and partial-opacity recomposition are unverified.',done:'Imported exact PNG sources and restored the stack selection. Timeline unchanged.',uncertain:'The server may have registered some PNGs, but this project was not changed. Check media before retrying.',capacity:'Project needs room for at least two assets.'}:{consent:'이 전용 아래→위 래스터 형식만 가져올까요? PNG 원본을 등록하고 스택 순서·불투명도·표시 상태를 복원하지만 타임라인 클립은 추가하지 않습니다. 기존 PSD 순서는 유지되며 Photoshop 및 부분 불투명도 재합성 호환은 미검증입니다.',done:'정확한 PNG 원본을 등록하고 스택 선택을 복원했어요. 타임라인은 그대로입니다.',uncertain:'서버에 PNG가 일부 등록됐을 수 있으나 프로젝트는 변경하지 않았어요. 다시 시도하기 전에 미디어를 확인하세요.',capacity:'프로젝트 미디어 공간이 두 장 이상 필요해요.'};
   importButton.addEventListener('click',async()=>{
     if(busy)return;busy=true;update();let confirmed=false;
     try{
       const c=getContext(),original=importFile.files?.[0],hidden=hiddenImport.checked;need(typeof hidden==='boolean');need(c&&typeof c.id==='string'&&Array.isArray(c.assets));
       const capacity=Math.min(8,500-c.assets.length);if(capacity<2){notify(iw().capacity,true);return;}
       need(original&&typeof original.name==='string'&&/\.psd$/i.test(original.name)&&Number.isSafeInteger(original.size)&&original.size>=32&&original.size<=LIMIT);
       const previousIds=c.assets.map(a=>a.id),stamp=JSON.stringify([c.id,c.assets]);
       const same=()=>{const q=getContext();return JSON.stringify([q.id,q.assets])===stamp&&importFile.files?.[0]===original&&hiddenImport.checked===hidden;};
       const call=extra=>fetch(hidden?'/api/psd/import-bottom-first-raster-stack-visibility':'/api/psd/import-bottom-first-raster-stack',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-PSD-Stack-Import-Profile':hidden?VISIBILITY_IMPORT:IMPORT_PROFILE,'X-PSD-Max-Layers':String(capacity),...extra},body:original});
       const first=await call({});need(first.status===409);const p=await first.json();need(importPreviewOK(p,capacity,hidden));if(!same())throw Error('changed');
       if(!window.confirm(iw().consent+'\n'+p.report.width+'×'+p.report.height+'\n'+p.report.names.map((n,i)=>`${i+1}. ${n} (${p.report.opacityBytes[i]}/255${hidden&&!p.report.visibilities[i]?(document.documentElement.lang==='en'?', hidden':', 숨김'):''})`).join('\n'))){notify(t().cancel);return;}
       if(!same())throw Error('changed');confirmed=true;
       const response=await call({'X-PSD-Confirm-Loss':'1','X-PSD-Stack-Import-Digest':p.digest});need(response.status===201);const result=await response.json();need(importResultOK(result,p,hidden));if(!same())throw Error('changed');
       const assets=result.layers.map(({asset:a})=>({id:a.id,name:a.name,type:a.type,duration:a.duration,width:a.width,height:a.height,hasAudio:a.hasAudio,url:a.url}));
       need(assets.every(a=>!previousIds.includes(a.id))&&typeof addAssets==='function'&&addAssets(assets,c.id,previousIds));
       confirmed=false;while(rows.length>2)rows.pop().wrap.remove();while(rows.length<assets.length)append();refresh();
       for(let i=0;i<rows.length;i++){rows[i].select.value=assets[i].id;rows[i].name.value=result.layers[i].name;rows[i].opacity.value=String(result.layers[i].opacityByte);rows[i].visible.checked=result.layers[i].visible;}
       importFile.value='';notify(iw().done);
     }catch(e){notify(confirmed?iw().uncertain:e?.message==='changed'?t().changed:t().bad,true);}finally{busy=false;refresh();update();}
   });
   new MutationObserver(()=>{update();if(!busy)refresh();}).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});update();
 }
 const api=Object.freeze({selected,previewOK,importPreviewOK,importResultOK,mount});if(typeof module==='object'&&module.exports)module.exports=api;else window.CutStudioPSDBottomFirstStack=api;
})();
