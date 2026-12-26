/* Explicit bottom-first flat raster asset stack, no timeline/legacy PSD changes. */
(() => {
 'use strict';
 const PROFILE='bottom-first-raster-stack-v1',MIME='image/vnd.adobe.photoshop',LIMIT=8*1024*1024,MAX_PIXELS=1048576;
 const words={ko:{title:'호환 PSD 래스터 스택 (2–8장)',help:'타임라인이 아닌 등록 PNG 자산을 아래→위 순서로 지정합니다. 같은 크기(각 변 512px 이하, 총 레이어 픽셀 1,048,576 이하), 불투명 배경과 불투명 또는 0/255 알파 전경만 저장합니다. 모든 레이어는 표시, 불투명도 100%, 일반 혼합입니다. 숨김·부분 불투명도·스마트 객체·그룹·효과는 이 형식에서 지원하지 않아요. 기존 PSD 순서를 변경하지 않습니다.',add:'레이어 추가',remove:'마지막 레이어 제거',refresh:'자산 목록 새로고침',save:'스택 미리 확인 후 PSD 저장',choose:'선택하세요',name:'레이어 이름',layer:i=>i===0?'아래 배경 (1)':`위쪽 레이어 (${i+1})`,confirm:'지정한 자산만 아래→위 순서의 PSD로 저장할까요? 원본과 타임라인은 변경하지 않아요. Photoshop 전체 호환은 미검증입니다.',bad:'정확한 PNG 스택 조건을 확인하지 못했어요.',changed:'선택이나 프로젝트가 바뀌었어요. 다시 선택하세요.',done:'호환 PSD 래스터 스택을 저장했어요.',cancel:'작업을 취소했어요.'},
 en:{title:'Compatible PSD raster stack (2–8 layers)',help:'Choose registered PNG assets, bottom to top, not the timeline. Same size (max 512px per side, total layer pixels max 1,048,576), opaque base and opaque/binary-alpha upper layers only. All layers are visible, 100% opacity, normal blend. Hidden layers, fractional opacity, smart objects, groups and effects are unsupported. Existing PSD order is unchanged.',add:'Add layer',remove:'Remove last layer',refresh:'Refresh assets',save:'Preview and save PSD stack',choose:'Select…',name:'Layer name',layer:i=>i===0?'Bottom base (1)':`Upper layer (${i+1})`,confirm:'Save only the selected assets as a bottom-first PSD? Originals and timeline are unchanged. Full Photoshop compatibility is unverified.',bad:'Could not verify an exact PNG stack.',changed:'Selection or project changed. Select again.',done:'Saved the compatible PSD raster stack.',cancel:'Cancelled.'}};
 const exact=(v,keys)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
 const idOK=id=>typeof id==='string'&&/^[0-9a-f]{32}$/.test(id);
 const nameOK=s=>typeof s==='string'&&s.length>=1&&s.length<=65&&s.trim()===s&&!/^[.]|[.]$|[\\/:]/u.test(s)&&[...s].every(ch=>ch===' '||!/[\p{C}\p{Z}]/u.test(ch));
 const sizeOK=n=>Number.isSafeInteger(n)&&n>=1&&n<=512;
 const eligible=a=>a&&idOK(a.id)&&a.url==='/media/'+a.id&&a.type==='image'&&a.hasAudio===false&&typeof a.name==='string'&&/\.png$/i.test(a.name)&&sizeOK(a.width)&&sizeOK(a.height)&&!['previewUrl','previewFilename','colorConversion','nativeHdr10'].some(k=>k in a);
 const digestOK=s=>typeof s==='string'&&/^[0-9a-f]{64}$/.test(s);
 const need=v=>{if(!v)throw Error('bad');};
 function selected(c,rows){
   need(c&&typeof c.id==='string'&&Array.isArray(c.assets)&&c.assets.length<=500&&Array.isArray(rows)&&rows.length>=2&&rows.length<=8);
   const assets=rows.map(r=>{const found=c.assets.filter(a=>eligible(a)&&a.id===r.assetId);need(found.length===1&&nameOK(r.name));return found[0];});
   need(new Set(rows.map(r=>r.assetId)).size===rows.length&&new Set(rows.map(r=>r.name)).size===rows.length);
   const [a]=assets;need(assets.every(b=>b.width===a.width&&b.height===a.height)&&a.width*a.height*rows.length<=MAX_PIXELS);
   const req={profile:PROFILE,layers:rows.map(r=>({assetId:r.assetId,name:r.name}))};
   return {req,w:a.width,h:a.height,stamp:JSON.stringify([c.id,assets.map(a=>({id:a.id,name:a.name,width:a.width,height:a.height,url:a.url})),req])};
 }
 function previewOK(v,w,h,count){
   const r=v?.report;return exact(v,['digest','report'])&&digestOK(v.digest)&&exact(r,['profile','width','height','layerCount','wireOrder','visible','opacity','normalBlend','binaryAlphaOnly'])&&r.profile===PROFILE&&r.width===w&&r.height===h&&r.layerCount===count&&r.wireOrder==='bottom-to-top'&&r.visible===true&&r.opacity===255&&r.normalBlend===true&&r.binaryAlphaOnly===true;
 }
 function mount({notify,getContext}){
   const toolbar=document.querySelector('.media-toolbar');if(!toolbar||document.getElementById('psd-bottom-first-stack'))return;
   const t=()=>words[document.documentElement.lang==='en'?'en':'ko'];const make=(tag,id)=>{const e=document.createElement(tag);if(id)e.id=id;return e;};
   const panel=make('details','psd-bottom-first-stack'),summary=make('summary'),help=make('p'),container=make('div'),add=make('button','psd-stack-add'),remove=make('button','psd-stack-remove'),refreshButton=make('button','psd-stack-refresh'),save=make('button','psd-stack-save');
   for(const b of [add,remove,refreshButton,save])b.type='button';panel.append(summary,help,container,add,remove,refreshButton,save);toolbar.after(panel);
   let rows=[],busy=false;
   function getRows(){return rows.map(r=>({assetId:r.select.value,name:r.name.value}));}
   function assets(){const c=getContext();return Array.isArray(c?.assets)?c.assets.filter(eligible).filter((a,i,x)=>x.findIndex(b=>b.id===a.id)===i):[];}
   function refresh(){for(const r of rows){const old=r.select.value,list=assets();r.select.replaceChildren();const o=make('option');o.value='';o.textContent=t().choose;r.select.append(o);for(const a of list){const o=make('option');o.value=a.id;o.textContent=`${a.name} (${a.width}×${a.height})`;r.select.append(o);}r.select.value=list.some(a=>a.id===old)?old:'';}}
   function update(){const w=t();summary.textContent=w.title;help.textContent=w.help;for(const [i,r] of rows.entries()){r.label.textContent=w.layer(i);r.nameLabel.textContent=w.name;r.select.disabled=r.name.disabled=busy;}
     add.textContent=w.add;remove.textContent=w.remove;refreshButton.textContent=w.refresh;save.textContent=w.save;add.disabled=busy||rows.length>=8;remove.disabled=busy||rows.length<=2;refreshButton.disabled=save.disabled=busy;}
   function append(){if(rows.length>=8)return;const i=rows.length,label=make('label'),select=make('select','psd-stack-asset-'+i),nameLabel=make('label'),name=make('input','psd-stack-name-'+i),wrap=make('div');name.type='text';name.maxLength=65;label.htmlFor=select.id;nameLabel.htmlFor=name.id;wrap.append(label,select,nameLabel,name);container.append(wrap);rows.push({label,select,nameLabel,name,wrap});select.addEventListener('change',()=>{if(!name.value){const a=assets().find(a=>a.id===select.value);const n=a?.name.replace(/\.png$/i,'');if(nameOK(n))name.value=n;}});refresh();update();}
   append();append();add.addEventListener('click',()=>{if(!busy)append();});remove.addEventListener('click',()=>{if(!busy&&rows.length>2){rows.pop().wrap.remove();update();}});refreshButton.addEventListener('click',()=>{if(!busy)refresh();});panel.addEventListener('toggle',()=>{if(panel.open&&!busy)refresh();});
   function current(stamp){try{return selected(getContext(),getRows()).stamp===stamp;}catch{return false;}}
   save.addEventListener('click',async()=>{
     if(busy)return;busy=true;update();try{
       const s=selected(getContext(),getRows()),headers={'X-Cut-Studio':'local','Content-Type':'application/json'},call=body=>fetch('/api/psd/export-bottom-first-raster-stack',{method:'POST',headers,body:JSON.stringify(body)});
       const first=await call(s.req);need(first.status===409);const p=await first.json();need(previewOK(p,s.w,s.h,s.req.layers.length));if(!current(s.stamp))throw Error('changed');
       if(!window.confirm(t().confirm+'\n'+s.req.layers.map((r,i)=>`${i+1}. ${r.name}`).join('\n')+`\n${s.w}×${s.h}`)){notify(t().cancel);return;}
       if(!current(s.stamp))throw Error('changed');const response=await call({...s.req,confirmationDigest:p.digest});need(response.status===200&&response.headers.get('Content-Type')===MIME);
       if(!current(s.stamp))throw Error('changed');const blob=await response.blob();need(blob.type===MIME&&blob.size>=32&&blob.size<=LIMIT);
       const magic=new Uint8Array(await blob.slice(0,6).arrayBuffer());need(magic.length===6&&magic.every((v,i)=>v===[56,66,80,83,0,1][i]));if(!current(s.stamp))throw Error('changed');
       const url=URL.createObjectURL(blob),a=make('a');a.href=url;a.download='cut-studio-bottom-first-raster-stack.psd';try{a.click();}finally{setTimeout(()=>URL.revokeObjectURL(url),1500);}notify(t().done);
     }catch(e){notify(e?.message==='changed'?t().changed:t().bad,true);}finally{busy=false;refresh();update();}
   });
   new MutationObserver(()=>{update();if(!busy)refresh();}).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});update();
 }
 const api=Object.freeze({selected,previewOK,mount});if(typeof module==='object'&&module.exports)module.exports=api;else window.CutStudioPSDBottomFirstStack=api;
})();
