/* Native-only manual handoff. Never generates Premiere XML or changes a project. */
(() => {
  'use strict';
  const CAP=32*1024, FILE='cut-studio-premiere-opacity-handoff.json';
  const NEUTRAL=Object.freeze({x:.5,y:.5,endX:null,endY:null,rotation:0,scale:1,brightness:0,contrast:1,saturation:1,cropLeft:0,cropRight:0,cropTop:0,cropBottom:0});
  const need=ok=>{if(!ok)throw Error('UNSUPPORTED_NATIVE_OPACITY_PRESET');};
  const exact=(v,keys)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
  const safeName=s=>typeof s==='string'&&s.length>=1&&s.length<=80&&s.trim()===s&&!/[\p{C}]/u.test(s);
  function parse(text){
    need(typeof text==='string'&&text.length>0&&new TextEncoder().encode(text).length<=CAP);
    const p=JSON.parse(text);
    // Only exact native serializer bytes. Duplicate keys, BOM, arbitrary
    // whitespace, escaped alternatives and noncanonical numerals refuse.
    need(JSON.stringify(p,null,2)+'\n'===text);
    need(exact(p,['schema','version','name','settings'])||exact(p,['schema','version','name','settings','release']));
    need(p.schema==='cut-studio.visual-preset'&&p.version===1&&safeName(p.name));
    if('release' in p)need(Number.isSafeInteger(p.release)&&p.release>=1&&p.release<=9999);
    const s=p.settings;
    need(exact(s,[...Object.keys(NEUTRAL),'opacity','effects','motionKeys','transformKeys']));
    for(const [k,v] of Object.entries(NEUTRAL))need(s[k]===v);
    need(Array.isArray(s.effects)&&s.effects.length===0&&Array.isArray(s.motionKeys)&&s.motionKeys.length===0&&exact(s.transformKeys,[]));
    need(typeof s.opacity==='number'&&Number.isFinite(s.opacity)&&s.opacity>=0&&s.opacity<=1);
    // Restrict to exact integer percentages; no lossy rounding or presumed
    // Premiere SDK/on-disk value/unit mapping.
    const percent=Math.round(s.opacity*100);need(s.opacity===percent/100);
    return {preset:p,percent};
  }
  async function create(text,hash){
    const {preset,percent}=parse(text),nativePresetSha256=await hash(new TextEncoder().encode(text));
    need(typeof nativePresetSha256==='string'&&/^[0-9a-f]{64}$/.test(nativePresetSha256));
    return {schema:'cut-studio.premiere-opacity-manual-handoff',version:1,nativePreset:preset,nativePresetSha256,
      operatorOpacityPercent:percent,operatorInstruction:{ko:'별도 Premiere 시험 클립에서 표시된 정적 불투명도 백분율을 직접 입력하세요. 호스트의 효과 프리셋 메뉴 또는 별도 호스트 패널로 저장하고, 독립 생성된 .prfpset 참조를 PRFPSET 검사에서 비교하세요.',en:'Manually set static Opacity in a separate Premiere test clip using the displayed percentage. Export with the host Effects preset UI or the separate host export panel. Compare independently created .prfpset references using Inspect PRFPSET.'},
      standalonePremierePreset:false,nativeToPremiereMappingVerified:false,hostCompatibilityVerified:false,projectMutated:false};
  }
  const digest=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),v=>v.toString(16).padStart(2,'0')).join('');
  const words={ko:{title:'Premiere 불투명도 수동 전달 (JSON)',open:'Premiere 불투명도 전달',close:'닫기',help:'컷 스튜디오의 정적 불투명도만 담은 정확한 .cutpreset.json을 선택하세요. 다른 효과·키프레임·LUT·변형값은 허용하지 않아요. Premiere 파일을 생성하거나 적용하지 않아요.',pick:'컷 스튜디오 프리셋 파일',save:'수동 전달 JSON 저장',ready:p=>`별도 Premiere 시험 클립에서 불투명도 ${p}%를 직접 입력하세요. Premiere의 프리셋 저장 기능 또는 별도 호스트 패널로 생성한 파일과 수동 생성 참조를 기존 PRFPSET 검사에서 비교하세요. 실제 호환성·SDK 값 단위는 미검증입니다.`,confirm:'수동 입력 안내용 JSON만 저장할까요? 프리미어 .prfpset이 아니며 프로젝트는 변경하지 않습니다.',bad:'정확한 정적 불투명도 전용 프리셋을 확인하지 못했어요.',done:'수동 전달 JSON을 저장했어요.'},
    en:{title:'Premiere opacity manual handoff (JSON)',open:'Premiere opacity handoff',close:'Close',help:'Choose an exact Cut Studio .cutpreset.json containing static opacity only. Other effects, keyframes, LUTs and transforms are refused. No Premiere preset is generated or applied.',pick:'Cut Studio preset file',save:'Save manual handoff JSON',ready:p=>`Manually set Opacity to ${p}% on a separate Premiere test clip. Use the host Effects preset menu or separate host export panel; compare independent references in Inspect PRFPSET. Host compatibility and SDK units are unverified.`,confirm:'Save only the manual handoff JSON? This is not a Premiere .prfpset and does not change the project.',bad:'Could not verify an exact static-opacity-only preset.',done:'Saved the manual handoff JSON.'}};
  function mount(){
    const opener=document.getElementById('premiere-opacity-handoff-open');
    if(!opener||document.getElementById('prfpset-opacity-handoff'))return;
    const panel=document.createElement('dialog');panel.id='prfpset-opacity-handoff';panel.setAttribute('aria-labelledby','prfpset-opacity-handoff-heading');
    const header=document.createElement('header');header.className='modal-head';
    const summary=document.createElement('h2'),close=document.createElement('button'),section=document.createElement('section'),help=document.createElement('p'),label=document.createElement('label'),picker=document.createElement('input'),button=document.createElement('button'),status=document.createElement('p');
    summary.id='prfpset-opacity-handoff-heading';close.type='button';close.id='prfpset-opacity-handoff-close';close.addEventListener('click',()=>panel.close());
    header.append(summary,close);panel.append(header,section);document.body.append(panel);opener.addEventListener('click',()=>{if(!panel.open)panel.showModal();});
    picker.id='prfpset-opacity-handoff-file';picker.type='file';picker.accept='.cutpreset.json,application/json';label.htmlFor=picker.id;
    button.id='prfpset-opacity-handoff-save';button.type='button';button.disabled=true;status.setAttribute('role','status');status.setAttribute('aria-live','polite');
    section.append(help,label,picker,button,status);
    let ticket=0,receipt=null,state='';const tr=()=>words[document.documentElement.lang==='en'?'en':'ko'];
    function localize(){const a=tr();summary.textContent=a.title;opener.textContent=a.open;close.textContent=a.close;help.textContent=a.help;label.textContent=a.pick;button.textContent=a.save;status.textContent=state==='ready'?a.ready(receipt.operatorOpacityPercent):state?a[state]:'';}
    function reset(){ticket++;receipt=null;state='';picker.value='';button.disabled=true;localize();}
    panel.addEventListener('close',reset);
    picker.addEventListener('change',async()=>{
      const file=picker.files?.[0],t=++ticket;receipt=null;state='';button.disabled=true;localize();if(!file)return;
      try{
        need(typeof file.name==='string'&&/\.cutpreset\.json$/i.test(file.name)&&Number.isSafeInteger(file.size)&&file.size>0&&file.size<=CAP);
        const raw=await file.arrayBuffer();need(raw.byteLength===file.size);
        const result=await create(new TextDecoder('utf-8',{fatal:true,ignoreBOM:true}).decode(raw),digest);
        if(t!==ticket||!panel.open||picker.files?.[0]!==file)return;
        receipt=result;state='ready';button.disabled=false;localize();
      }catch{if(t===ticket&&panel.open){state='bad';localize();}}
    });
    button.addEventListener('click',()=>{
      const r=receipt,t=ticket;if(!r||!panel.open||!window.confirm(tr().confirm)||r!==receipt||t!==ticket||!panel.open)return;
      const url=URL.createObjectURL(new Blob([JSON.stringify(r,null,2)+'\n'],{type:'application/json;charset=utf-8'}));
      const a=document.createElement('a');a.href=url;a.download=FILE;try{a.click();}finally{setTimeout(()=>URL.revokeObjectURL(url),1500);}
      state='done';localize();
    });
    new MutationObserver(localize).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});localize();
  }
  const api=Object.freeze({parse,create,mount,FILE});
  if(typeof module==='object'&&module.exports)module.exports=api;else window.CutStudioPremiereOpacityHandoff=api;
})();
