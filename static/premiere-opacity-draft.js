/* Explicit operator-authored native draft from read-only reference evidence. */
(() => {
 'use strict';
 const CAP=512*1024,FILE='operator-opacity-draft.cutpreset.json',RECEIPT='operator-opacity-draft-reference.json';
 const need=v=>{if(!v)throw Error('UNSUPPORTED_OPACITY_REFERENCE');};
 const validHash=s=>typeof s==='string'&&/^[0-9a-f]{64}$/.test(s);
 const validPercent=s=>typeof s==='string'&&/^(?:0|[1-9][0-9]?|100)$/.test(s);
 const serialize=p=>JSON.stringify(p,null,2)+'\n';
 const verified=new WeakSet();
 const digest=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');
 async function inspect(raw,parser,hash){
   need(raw instanceof Uint8Array&&raw.byteLength>0&&raw.byteLength<=CAP);
   const text=new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(raw),reference=parser(text),sha256=await hash(raw);
   need(validHash(sha256)&&reference?.matchName==='AE.ADBE Opacity'&&reference.parameterName==='Opacity'&&reference.recordedUnits==='%'&&reference.mappingVerified===false&&reference.rawUnitsUnverified===true);
   const proof=Object.freeze({reference:Object.freeze(reference),sourceSha256:sha256});verified.add(proof);return proof;
 }
 async function draft(proof,entered,approved,hash){
   need(approved===true&&validPercent(entered)&&verified.has(proof)&&validHash(proof?.sourceSha256)&&proof.reference?.mappingVerified===false);
   const percent=Number(entered),preset={schema:'cut-studio.visual-preset',version:1,name:'Operator opacity draft',settings:{x:.5,y:.5,endX:null,endY:null,rotation:0,scale:1,opacity:percent/100,brightness:0,contrast:1,saturation:1,cropLeft:0,cropRight:0,cropTop:0,cropBottom:0,effects:[],motionKeys:[],transformKeys:{}}};
   const nativePresetSha256=await hash(new TextEncoder().encode(serialize(preset)));need(validHash(nativePresetSha256));
   return {preset,receipt:{schema:'cut-studio.premiere-opacity-operator-draft-reference',version:1,sourceSha256:proof.sourceSha256,recordedReference:{...proof.reference},nativePresetSha256,operatorEnteredOpacityPercent:percent,operatorConfirmed:true,sourceRewritten:false,projectMutated:false,rawUnitsUnverified:true,nativeToPremiereMappingVerified:false,hostCompatibilityVerified:false}};
 }
 const words={ko:{open:'Premiere 불투명도 초안',title:'직접 입력하는 불투명도 초안',close:'닫기',help:'정적 Opacity 단일 스칼라가 명시된 정확한 PRFPSET 참조만 검사합니다. 다른 효과·키·미표현 내용은 거절합니다. Adobe 값을 자동 변환하지 않아요. 비어 있는 입력칸에 원하는 컷 스튜디오 불투명도(0–100%)를 직접 입력하세요. 생성만으로는 프로젝트가 바뀌지 않지만, 나중에 이 전체 시각 프리셋을 적용하면 불투명도뿐 아니라 위치·크기·회전·크롭과 다른 시각 설정도 기본값으로 바뀌고 효과·모션/변형 키프레임·LUT가 제거돼요. 불투명도만 변경하는 패치가 아닙니다.',file:'읽기 전용 PRFPSET 참조',percent:'직접 입력한 불투명도 (%)',preview:'참조 검사',save:'컷 스튜디오 프리셋 초안 저장',receipt:'참조와 초안의 SHA-256 확인서 저장',bad:'지원되는 명시적 정적 Opacity 참조 또는 직접 입력값을 확인하지 못했어요.',confirm:p=>`원본 수치의 자동 변환이 아닌 직접 입력한 ${p}%를 컷 스튜디오 초안으로 저장할까요? 지금 원본·프로젝트는 변경하지 않으며 Premiere 호환성은 미검증입니다. 나중에 전체 프리셋을 적용하면 위치·크기·회전·크롭 등 시각 설정이 기본값으로 바뀌고 효과·모션/변형 키프레임·LUT가 제거돼요. 불투명도만 변경하는 패치가 아닙니다.`,ready:(r,h)=>`참조: ${r.presetName} · 기록 문자열 ${r.recordedScalar} ${r.recordedUnits} (단위 의미 미검증) · SHA-256 ${h}. 저장 값은 직접 입력해야 합니다.`,done:'네이티브 초안을 저장했어요. 원본과 초안의 SHA-256 확인서를 별도로 저장할 수 있어요.'},
 en:{open:'Premiere opacity draft',title:'Operator-entered opacity draft',close:'Close',help:'Only an exact PRFPSET reference declaring a single static Opacity scalar is inspected. Other effects, keys and unrepresented content are refused. No Adobe value is converted. Enter your chosen Cut Studio opacity (0–100%) in the blank field. Generating this file does not change the project. Applying this full visual preset later replaces position, scale, rotation, crop and other visual settings with defaults, and clears effects, motion/transform keyframes and LUTs. It is not an opacity-only patch.',file:'Read-only PRFPSET reference',percent:'Operator-entered opacity (%)',preview:'Inspect reference',save:'Save Cut Studio preset draft',receipt:'Save reference/draft SHA-256 receipt',bad:'Could not verify the exact static Opacity reference or entered value.',confirm:p=>`Save your explicitly entered ${p}% as a Cut Studio draft, not an automatic conversion? The source and project remain unchanged now; Premiere compatibility is unverified. Applying the full preset later replaces position, scale, rotation, crop and other visual settings with defaults, and clears effects, motion/transform keyframes and LUTs. It is not an opacity-only patch.`,ready:(r,h)=>`Reference: ${r.presetName} · recorded token ${r.recordedScalar} ${r.recordedUnits} (unit semantics unverified) · SHA-256 ${h}. Enter the desired native value manually.`,done:'Saved the native draft. You can save its separate reference/draft SHA-256 receipt.'}};
 function mount(){
   const opener=document.getElementById('premiere-opacity-draft-open');if(!opener||document.getElementById('premiere-opacity-draft'))return;
   const make=(tag,id)=>{const e=document.createElement(tag);if(id)e.id=id;return e;};
   const panel=make('dialog','premiere-opacity-draft'),head=make('header'),title=make('h2','premiere-opacity-draft-heading'),close=make('button'),section=make('section'),help=make('p'),fileLabel=make('label'),file=make('input','premiere-opacity-draft-file'),percentLabel=make('label'),percent=make('input','premiere-opacity-draft-percent'),save=make('button','premiere-opacity-draft-save'),receipt=make('button','premiere-opacity-draft-receipt'),status=make('p','premiere-opacity-draft-status');
   panel.setAttribute('aria-labelledby',title.id);head.className='modal-head';file.type='file';file.accept='.prfpset';fileLabel.htmlFor=file.id;percent.type='text';percent.inputMode='numeric';percent.maxLength=3;percentLabel.htmlFor=percent.id;save.type=receipt.type=close.type='button';status.setAttribute('role','status');status.setAttribute('aria-live','polite');
   head.append(title,close);section.append(help,fileLabel,file,percentLabel,percent,save,receipt,status);panel.append(head,section);document.body.append(panel);
   let generation=0,proof=null,completed=null,busy=false,state='';const tr=()=>words[document.documentElement.lang==='en'?'en':'ko'];
   function refresh(){const w=tr();opener.textContent=w.open;title.textContent=w.title;close.textContent=w.close;help.textContent=w.help;fileLabel.textContent=w.file;percentLabel.textContent=w.percent;save.textContent=w.save;receipt.textContent=w.receipt;percent.disabled=busy||!proof;save.disabled=busy||!proof||!validPercent(percent.value);receipt.disabled=busy||!completed;status.textContent=state==='ready'?w.ready(proof.reference,proof.sourceSha256):state?w[state]:'';}
   function reset(){generation++;proof=null;completed=null;busy=false;state='';file.value='';percent.value='';refresh();}
   opener.addEventListener('click',()=>{if(!panel.open){reset();panel.showModal();}});close.addEventListener('click',()=>panel.close());panel.addEventListener('close',reset);
   file.addEventListener('change',async()=>{
     const original=file.files?.[0],t=++generation;proof=null;completed=null;state='';percent.value='';busy=!!original;refresh();if(!original)return;
     try{need(/\.prfpset$/i.test(original.name)&&Number.isSafeInteger(original.size)&&original.size>0&&original.size<=CAP);const bytes=new Uint8Array(await original.arrayBuffer());need(bytes.byteLength===original.size);
       const result=await inspect(bytes,window.CutStudioPremierePreset.manualOpacityText,digest);if(t!==generation||!panel.open||file.files?.[0]!==original)return;proof=result;state='ready';}
     catch{if(t===generation&&panel.open)state='bad';}finally{if(t===generation){busy=false;refresh();}}
   });
   percent.addEventListener('input',()=>{generation++;completed=null;if(proof){state='ready';busy=false;}else if(busy){busy=false;}refresh();});
   function download(data,name){const url=URL.createObjectURL(new Blob([serialize(data)],{type:'application/json;charset=utf-8'}));const a=make('a');a.href=url;a.download=name;try{a.click();}finally{setTimeout(()=>URL.revokeObjectURL(url),1500);}}
   save.addEventListener('click',async()=>{
     if(save.disabled||!panel.open)return;const current=proof,value=percent.value,t=++generation;busy=true;completed=null;refresh();
     try{if(!window.confirm(tr().confirm(value)))return;const result=await draft(current,value,true,digest);if(t!==generation||!panel.open||proof!==current||percent.value!==value)return;download(result.preset,FILE);completed=result.receipt;state='done';}
     catch{if(t===generation&&panel.open)state='bad';}finally{if(t===generation){busy=false;refresh();}}
   });
   receipt.addEventListener('click',()=>{if(!receipt.disabled&&panel.open&&completed)download(completed,RECEIPT);});
   new MutationObserver(refresh).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});reset();
 }
 const api=Object.freeze({inspect,draft,mount,serialize,FILE,RECEIPT});if(typeof module==='object'&&module.exports)module.exports=api;else window.CutStudioPremiereOpacityDraft=api;
})();
