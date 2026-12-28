/* Operator-authored relative opacity curve from exact read-only reference. */
(() => {
 'use strict';
 const CAP=512*1024,FILE='operator-opacity-keys-draft.cutpreset.json',RECEIPT='operator-opacity-keys-reference.json';
 const need=v=>{if(!v)throw Error('UNSUPPORTED_OPACITY_KEYS_REFERENCE');};
 const validHash=s=>typeof s==='string'&&/^[0-9a-f]{64}$/.test(s);
 const integer=(s,max)=>typeof s==='string'&&/^(?:0|[1-9][0-9]{0,4})$/.test(s)&&Number(s)<=max;
 const token=s=>typeof s==='string'&&/^[+-]?(?:[0-9]{1,12}(?:\.[0-9]{0,18})?|\.[0-9]{1,18})(?:e[+-]?[0-9]{1,2})?$/i.test(s)&&Number.isFinite(Number(s))&&Math.abs(Number(s))<=1e9;
 const time=s=>typeof s==='string'&&/^-?(?:0|[1-9][0-9]{0,17})$/.test(s);
 const exact=(v,keys)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
 const serialize=p=>JSON.stringify(p,null,2)+'\n';
 const verified=new WeakSet();
 const nativeEases=Object.freeze(['linear','easeIn','easeOut','smooth','hold']);
 const digest=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');
 function referenceCopy(r){
   need(exact(r,['presetName','matchName','parameterName','recordedScalar','recordedUnits','recordedTimingCode','recordedAnchorIn','recordedAnchorOut','recordedKeys','rawUnitsUnverified','sourceInterpolationVerified','mappingVerified'])&&
     typeof r.presetName==='string'&&r.presetName.length>0&&r.presetName.length<=96&&/^[\p{L}\p{M}\p{N} ._()\-+%°]+$/u.test(r.presetName)&&
     r.matchName==='AE.ADBE Opacity'&&r.parameterName==='Opacity'&&r.recordedUnits==='%'&&token(r.recordedScalar)&&
     typeof r.recordedTimingCode==='string'&&/^[0-9]{1,3}$/.test(r.recordedTimingCode)&&time(r.recordedAnchorIn)&&time(r.recordedAnchorOut)&&
     r.rawUnitsUnverified===true&&r.sourceInterpolationVerified===false&&r.mappingVerified===false&&
     Array.isArray(r.recordedKeys)&&r.recordedKeys.length>=2&&r.recordedKeys.length<=16);
   const keys=r.recordedKeys.map((row,i)=>{need(Array.isArray(row)&&row.length===8&&time(row[0])&&row.slice(1).every(token)&&
     (!i||BigInt(row[0])>BigInt(r.recordedKeys[i-1][0])));return Object.freeze(row.slice());});
   return Object.freeze({...r,recordedKeys:Object.freeze(keys)});
 }
 async function inspect(raw,parser,hash){
   need(raw instanceof Uint8Array&&raw.byteLength>0&&raw.byteLength<=CAP);
   const captured=raw.slice(),text=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(captured),reference=referenceCopy(parser(text)),sourceSha256=await hash(captured);
   need(validHash(sourceSha256));const proof=Object.freeze({reference,sourceSha256});verified.add(proof);return proof;
 }
 function selected(proof,rows,interpolation){
   need(verified.has(proof)&&nativeEases.includes(interpolation)&&Array.isArray(rows)&&rows.length===proof.reference.recordedKeys.length);
   const inputs=rows.map((r,i)=>{
     need(exact(r,['positionBasisPoints','opacityPercent'])&&integer(r.positionBasisPoints,10000)&&integer(r.opacityPercent,100));
     const pos=Number(r.positionBasisPoints),op=Number(r.opacityPercent);
     need((i!==0||pos===0)&&(i!==rows.length-1||pos===10000)&&(!i||pos>Number(rows[i-1].positionBasisPoints)));
     return {positionBasisPoints:pos,opacityPercent:op};
   });
   return inputs;
 }
 async function draft(proof,rows,interpolation,approved,hash){
   need(approved===true&&validHash(proof?.sourceSha256));const inputs=selected(proof,rows,interpolation);
   const keys=inputs.map(r=>({t:r.positionBasisPoints/10000,v:r.opacityPercent/100,ease:interpolation}));
   const preset={schema:'cut-studio.visual-preset',version:1,name:'Operator opacity keys draft',settings:{x:.5,y:.5,endX:null,endY:null,rotation:0,scale:1,opacity:keys[0].v,brightness:0,contrast:1,saturation:1,cropLeft:0,cropRight:0,cropTop:0,cropBottom:0,effects:[],motionKeys:[],transformKeys:{opacity:keys}}};
   const nativePresetSha256=await hash(new TextEncoder().encode(serialize(preset)));need(validHash(nativePresetSha256));
   return {preset,receipt:{schema:'cut-studio.premiere-opacity-keys-operator-reference',version:1,sourceSha256:proof.sourceSha256,recordedReference:proof.reference,nativePresetSha256,
     nativePositionUnits:'clip-duration-basis-points-0-to-10000',nativeOpacityUnits:'integer-percent-0-to-100',nativeInterpolation:interpolation,operatorEnteredKeys:inputs,operatorConfirmed:true,
     automaticTimingConversion:false,automaticInterpolationConversion:false,sourceRewritten:false,projectMutated:false,rawUnitsUnverified:true,nativeToPremiereMappingVerified:false,hostCompatibilityVerified:false}};
 }
 const words={
 ko:{open:'Premiere 불투명도 키 초안',title:'직접 지정하는 불투명도 키프레임 초안',close:'닫기',help:'명시적 단일 Opacity 애니메이션 참조(2–16개 키)만 읽습니다. Adobe 시간·값·보간의 의미는 검증되지 않았고 자동으로 변환하지 않습니다. 각 참조 키 순서에 맞춰 컷 스튜디오 상대 재생 위치(0–10000, 클립 전체 길이의 1/10000 단위)와 불투명도(0–100%)를 빈칸에 직접 입력하세요. 첫 위치는 0, 마지막은 10000이며 엄격히 증가해야 합니다. 적용할 클립의 길이에 비례하므로 절대 프레임이나 초가 아닙니다. 보간은 직접 선택하는 네이티브 선형·천천히 시작·천천히 끝·부드럽게·유지 중 하나를 모든 구간에 적용합니다. 원본 보간은 복원하지 않습니다. 파일 생성은 프로젝트를 바꾸지 않지만, 나중에 전체 시각 프리셋을 적용하면 다른 위치·크기·회전·크롭·시각 설정을 기본값으로 교체하고 효과·모션 및 기존 변형 키·LUT를 제거해 새 불투명도 키만 남깁니다. 불투명도만 변경하는 패치가 아닙니다.',file:'읽기 전용 PRFPSET 참조',pos:'상대 위치 (0–10000)',opacity:'불투명도 (0–100%)',ease:'직접 지정한 네이티브 보간',choose:'선택하세요',linear:'선형',easeIn:'천천히 시작',easeOut:'천천히 끝',smooth:'부드럽게',hold:'유지',save:'네이티브 키프레임 프리셋 초안 저장',receipt:'참조/초안 SHA-256 확인서 저장',bad:'지원되는 애니메이션 Opacity 참조 또는 직접 입력값을 확인하지 못했어요.',ready:(r,h)=>'참조: '+r.presetName+' · '+r.recordedKeys.length+'개 키 · 기록 문자열만 표시 (의미 미검증) · SHA-256 '+h,confirm:'직접 입력한 상대 위치와 불투명도, 선택한 네이티브 보간을 저장할까요? Adobe 시간·값·보간 변환이 아니며 호환성 미검증입니다. 나중에 전체 프리셋을 적용하면 위치·크기·회전·크롭 및 다른 시각 설정을 기본값으로 교체하고 효과·모션 및 기존 변형 키·LUT를 제거합니다. 지금 원본 및 프로젝트는 변경하지 않아요. 불투명도만 변경하는 패치가 아닙니다.',done:'네이티브 키프레임 초안을 저장했어요.'},
 en:{open:'Premiere opacity keys draft',title:'Operator-entered opacity keyframe draft',close:'Close',help:'Reads a single explicit animated Opacity reference with 2–16 keys. Adobe timing, values and interpolation are unverified and never converted automatically. For each reference key in declaration order, enter your chosen Cut Studio relative position (0–10000, units of 1/10000 of the clip duration) and opacity (0–100%) in blank fields. Positions must strictly increase from 0 to 10000. They scale with the applied clip duration; they are not absolute frames or seconds. Choose one native interpolation for every segment: linear, ease in, ease out, ease in/out or hold. Original interpolation is not restored. Generating the file changes no project. Applying the full visual preset later replaces other position, scale, rotation, crop and visual settings with defaults, and clears effects, motion and existing transform keys, and LUTs, leaving the new opacity keys. It is not an opacity-only patch.',file:'Read-only PRFPSET reference',pos:'Relative position (0–10000)',opacity:'Opacity (0–100%)',ease:'Operator-selected native interpolation',choose:'Select…',linear:'Linear',easeIn:'Ease in',easeOut:'Ease out',smooth:'Ease in/out',hold:'Hold',save:'Save native keyframe preset draft',receipt:'Save reference/draft SHA-256 receipt',bad:'Could not verify the exact animated Opacity reference or entered values.',ready:(r,h)=>'Reference: '+r.presetName+' · '+r.recordedKeys.length+' keys · recorded tokens only (semantics unverified) · SHA-256 '+h,confirm:'Save your explicitly entered relative positions, opacity and selected native interpolation? This is not an Adobe timing, value or interpolation conversion; compatibility is unverified. Applying the full preset later replaces position, scale, rotation, crop and other visual settings with defaults, and clears effects, motion and existing transform keys, and LUTs. The source and project are unchanged now. It is not an opacity-only patch.',done:'Saved the native keyframe draft.'}};
 function mount(){
   const opener=document.getElementById('premiere-opacity-keys-draft-open');if(!opener||document.getElementById('premiere-opacity-keys-draft'))return;
   const make=(tag,id)=>{const e=document.createElement(tag);if(id)e.id=id;return e;};
   const panel=make('dialog','premiere-opacity-keys-draft'),head=make('header'),title=make('h2','premiere-opacity-keys-heading'),close=make('button'),section=make('section'),help=make('p'),fileLabel=make('label'),file=make('input','premiere-opacity-keys-file'),fields=make('div'),easeLabel=make('label'),ease=make('select','premiere-opacity-keys-ease'),blank=make('option'),save=make('button','premiere-opacity-keys-save'),receipt=make('button','premiere-opacity-keys-receipt'),status=make('p','premiere-opacity-keys-status');
   panel.setAttribute('aria-labelledby',title.id);head.className='modal-head';file.type='file';file.accept='.prfpset';fileLabel.htmlFor=file.id;easeLabel.htmlFor=ease.id;blank.value='';const options=nativeEases.map(value=>{const e=make('option');e.value=value;return e;});ease.append(blank,...options);ease.value='';save.type=receipt.type=close.type='button';status.setAttribute('role','status');status.setAttribute('aria-live','polite');
   head.append(title,close);section.append(help,fileLabel,file,fields,easeLabel,ease,save,receipt,status);panel.append(head,section);document.body.append(panel);
   let generation=0,proof=null,completed=null,busy=false,state='',rows=[];const tr=()=>words[document.documentElement.lang==='en'?'en':'ko'];
   const currentRows=()=>rows.map(r=>({positionBasisPoints:r.pos.value,opacityPercent:r.opacity.value}));
   function canSave(){try{selected(proof,currentRows(),ease.value);return true;}catch{return false;}}
   function refresh(){const w=tr();opener.textContent=w.open;title.textContent=w.title;close.textContent=w.close;help.textContent=w.help;fileLabel.textContent=w.file;easeLabel.textContent=w.ease;blank.textContent=w.choose;for(const opt of options)opt.textContent=w[opt.value];save.textContent=w.save;receipt.textContent=w.receipt;
     for(const row of rows){row.posLabel.textContent=w.pos;row.opacityLabel.textContent=w.opacity;row.pos.disabled=row.opacity.disabled=busy;}
     ease.disabled=busy||!proof;save.disabled=busy||!canSave();receipt.disabled=busy||!completed;status.textContent=state==='ready'?w.ready(proof.reference,proof.sourceSha256):state?w[state]:'';}
   function clearRows(){rows=[];fields.replaceChildren();ease.value='';}
   function reset(){generation++;proof=null;completed=null;busy=false;state='';file.value='';clearRows();refresh();}
   function changed(){generation++;completed=null;if(proof){state='ready';busy=false;}refresh();}
   function renderRows(ref){clearRows();ref.recordedKeys.forEach((tokens,i)=>{
     const row=make('div'),desc=make('p'),posLabel=make('label'),pos=make('input','premiere-opacity-keys-pos-'+i),opacityLabel=make('label'),opacity=make('input','premiere-opacity-keys-value-'+i);
     desc.textContent=(i+1)+'. '+tokens.join(', ');pos.type=opacity.type='text';pos.inputMode=opacity.inputMode='numeric';pos.maxLength=5;opacity.maxLength=3;posLabel.htmlFor=pos.id;opacityLabel.htmlFor=opacity.id;pos.value=opacity.value='';
     row.append(desc,posLabel,pos,opacityLabel,opacity);fields.append(row);rows.push({posLabel,pos,opacityLabel,opacity});pos.addEventListener('input',changed);opacity.addEventListener('input',changed);
   });}
   opener.addEventListener('click',()=>{if(!panel.open){reset();panel.showModal();}});close.addEventListener('click',()=>panel.close());panel.addEventListener('close',reset);ease.addEventListener('change',changed);
   file.addEventListener('change',async()=>{
     const original=file.files?.[0],t=++generation;proof=null;completed=null;state='';clearRows();busy=!!original;refresh();if(!original)return;
     try{need(/\.prfpset$/i.test(original.name)&&Number.isSafeInteger(original.size)&&original.size>0&&original.size<=CAP);
       const bytes=new Uint8Array(await original.arrayBuffer());need(bytes.byteLength===original.size);
       const result=await inspect(bytes,window.CutStudioPremierePreset.manualOpacityKeysText,digest);
       if(t!==generation||!panel.open||file.files?.[0]!==original)return;proof=result;renderRows(proof.reference);state='ready';
     }catch{if(t===generation&&panel.open)state='bad';}finally{if(t===generation){busy=false;refresh();}}
   });
   function download(data,name){const url=URL.createObjectURL(new Blob([serialize(data)],{type:'application/json;charset=utf-8'}));const a=make('a');a.href=url;a.download=name;try{a.click();}finally{setTimeout(()=>URL.revokeObjectURL(url),1500);}}
   save.addEventListener('click',async()=>{
     if(save.disabled||!panel.open)return;const current=proof,values=currentRows(),interpolation=ease.value,stamp=JSON.stringify(values),t=++generation;busy=true;completed=null;refresh();
     try{if(!window.confirm(tr().confirm+'\n'+tr().ease+': '+tr()[interpolation]+'\n'+values.map(r=>r.positionBasisPoints+'/10000 → '+r.opacityPercent+'%').join('\n')))return;
       const result=await draft(current,values,interpolation,true,digest);
       if(t!==generation||!panel.open||proof!==current||ease.value!==interpolation||JSON.stringify(currentRows())!==stamp)return;
       download(result.preset,FILE);completed=result.receipt;state='done';
     }catch{if(t===generation&&panel.open)state='bad';}finally{if(t===generation){busy=false;refresh();}}
   });
   receipt.addEventListener('click',()=>{if(!receipt.disabled&&panel.open&&completed)download(completed,RECEIPT);});
   new MutationObserver(refresh).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});reset();
 }
 const api=Object.freeze({inspect,draft,selected,mount,serialize,FILE,RECEIPT});
 if(typeof module==='object'&&module.exports)module.exports=api;else window.CutStudioPremiereOpacityKeysDraft=api;
})();
