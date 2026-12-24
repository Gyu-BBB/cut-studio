/* Explicit, in-memory aggregate pen input check. No coordinates or identity in reports. */
(function(root){
  'use strict';
  const MAX_EVENTS=2048;
  const finite=(v,min,max)=>typeof v==='number'&&Number.isFinite(v)&&v>=min&&v<=max;
  const round=v=>Math.round(v*1000)/1000;
  function recorder({pointerEventsAvailable,captureAvailable,brushPressure}){
    const available=pointerEventsAvailable===true;
    const canCapture=captureAvailable===true&&available;
    let phase=available?'idle':'unsupported',active=null,pendingLost=null,counts,ranges;
    const init=()=>{
      active=null;pendingLost=null;
      counts={events:0,penContacts:0,otherContacts:0,penContactSamples:0,validPressureSamples:0,
              trustedPenSamples:0,untrustedPenSamples:0,tiltXSamples:0,tiltYSamples:0,
              captureAttempts:0,captureAcquired:0,gotCapture:0,lostCapture:0,
              completedContacts:0,cancelledContacts:0,interruptedContacts:0};
      ranges={pointerPressure:null,nativeBrushPressure:null,tiltX:null,tiltY:null};
    };
    init();
    function setRange(key,n){
      n=round(n);const prior=ranges[key];
      ranges[key]=prior?[Math.min(prior[0],n),Math.max(prior[1],n)]:[n,n];
    }
    function sample(e){
      counts.penContactSamples++;
      counts[e.isTrusted===true?'trustedPenSamples':'untrustedPenSamples']++;
      if(finite(e.pressure,0,1)){
        counts.validPressureSamples++;setRange('pointerPressure',e.pressure);
        // Use the editor's actual normalization, not an inferred device force.
        const mapped=typeof brushPressure==='function'?brushPressure({pointerType:'pen',pressure:e.pressure}):null;
        if(finite(mapped,.01,1))setRange('nativeBrushPressure',mapped);
      }
      if(finite(e.tiltX,-90,90)){counts.tiltXSamples++;setRange('tiltX',e.tiltX);}
      if(finite(e.tiltY,-90,90)){counts.tiltYSamples++;setRange('tiltY',e.tiltY);}
    }
    function stop(reason='stopped'){
      if(phase!=='recording')return;
      if(active!==null)counts.interruptedContacts++;
      active=null;pendingLost=null;phase=reason;
    }
    function handle(e,inside,capture){
      if(phase!=='recording'||!e||!Number.isSafeInteger(e.pointerId))return false;
      const id=e.pointerId;
      let accepted=false;
      if(e.type==='pointerdown'&&inside&&active===null){
        accepted=true;pendingLost=null;
        if(e.pointerType!=='pen')counts.otherContacts++;
        else{
          active=id;counts.penContacts++;sample(e);
          if(canCapture){
            counts.captureAttempts++;
            try{if(capture(id)===true)counts.captureAcquired++;}catch(_){/* no raw error */}
          }
        }
      }else if(e.type==='pointermove'&&active===id&&e.pointerType==='pen'&&inside){
        accepted=true;sample(e);
      }else if((e.type==='pointerup'||e.type==='pointercancel')&&active===id&&e.pointerType==='pen'){
        accepted=true;
        counts[e.type==='pointerup'?'completedContacts':'cancelledContacts']++;
        pendingLost=id;active=null;
      }else if(e.type==='gotpointercapture'&&active===id&&e.pointerType==='pen'){
        accepted=true;counts.gotCapture++;
      }else if(e.type==='lostpointercapture'&&e.pointerType==='pen'&&(active===id||pendingLost===id)){
        accepted=true;counts.lostCapture++;
        if(active===id){counts.interruptedContacts++;active=null;}
        pendingLost=null;
      }
      if(accepted){
        counts.events++;
        if(counts.events>=MAX_EVENTS)stop('sample_limit');
      }
      return accepted;
    }
    function report(){
      const r={};for(const k of Object.keys(ranges))r[k]=ranges[k]===null?null:[...ranges[k]];
      return {schemaVersion:1,kind:'cut_studio_pen_input_diagnostic',status:phase,
        pointerEventsAvailable:available,captureAvailable:canCapture,nativeBrushNormalizationAvailable:typeof brushPressure==='function',
        fixtureStatus:counts.untrustedPenSamples?'untrusted_pen_events_observed':
          counts.trustedPenSamples?'browser_reported_pen_only_unverified':'no_pen_contact_samples',
        physicalHardwareVerified:false,counts:{...counts},ranges:r,sampleLimit:MAX_EVENTS};
    }
    return {start(){init();phase=available?'recording':'unsupported';},stop,
      clear(){init();phase=available?'idle':'unsupported';},handle,report,activePointer:()=>active};
  }

  function mount(doc,win){
    const by=id=>doc.getElementById(id),pad=by('pen-pad'),out=by('pen-report'),
      start=by('pen-start'),stop=by('pen-stop'),clear=by('pen-reset'),
      save=by('pen-download'),lang=by('pen-language'),label=by('pen-status');
    const inputAvailable=typeof win.PointerEvent==='function';
    const captureAvailable=['setPointerCapture','hasPointerCapture','releasePointerCapture'].every(k=>typeof pad[k]==='function');
    const rec=recorder({pointerEventsAvailable:inputAvailable,captureAvailable,
      brushPressure:typeof win.CutStudioBrushTip?.pressure==='function'?e=>win.CutStudioBrushTip.pressure(e):null});
    const strings={
      ko:{title:'펜 태블릿 입력 진단',overview:'실제 태블릿이 연결되어 있다면 시작을 누른 뒤 아래 영역에서 약하게, 강하게 그려 보세요. 펜을 기울이고 떼는 동작도 시험하세요. 영역 밖의 좌표와 원본 압력 순서는 저장하지 않으며, 결과는 집계만 포함합니다.',
        limitation:'브라우저나 개발자 도구가 보낸 펜 이벤트와 실제 하드웨어를 이 페이지에서 구별할 수 없습니다. 이 보고서는 실제 태블릿 검수 완료를 인증하지 않습니다.',
        pad:'이 영역 내부에서만 펜 접촉을 시험하세요. 그림이나 원본 좌표는 저장하지 않습니다.',start:'시작',stop:'종료',clear:'초기화',save:'집계 JSON 저장',
        idle:'시작을 누르세요.',recording:'시험 중',stopped:'시험 종료. 보고서를 직접 저장할 수 있습니다.',sample_limit:'안전한 입력 상한에 도달했습니다. 시험이 종료되었습니다.',unsupported:'이 환경에서 PointerEvent를 확인할 수 없습니다.'},
      en:{title:'Pen tablet input diagnostic',overview:'If a physical tablet is connected, press Start and make light and firm contact on the pad. Try tilting and lifting the pen. Positions and original pressure sequences are not retained; only aggregates are reported.',
        limitation:'This page cannot distinguish actual hardware from browser or DevTools-generated pen input. The report does not certify a physical tablet acceptance test.',
        pad:'Test pen contact inside this area only. No drawing or original positions are retained.',start:'Start',stop:'Stop',clear:'Reset',save:'Save aggregate JSON',
        idle:'Press Start.',recording:'Testing',stopped:'Test stopped. You can save the report explicitly.',sample_limit:'Input sample limit reached. Test stopped.',unsupported:'PointerEvent is unavailable in this environment.'}
    };
    function release(id){
      if(id===null||!captureAvailable)return;
      try{if(pad.hasPointerCapture(id))pad.releasePointerCapture(id);}catch(_){/* no raw error */}
    }
    let lastLanguage=null;
    function update(){
      const r=rec.report(),s=strings[lang.value]||strings.ko;
      if(lastLanguage!==lang.value){
        for(const node of doc.querySelectorAll('[data-pen-i18n]'))node.textContent=s[node.dataset.penI18n];
        doc.documentElement.lang=lang.value==='en'?'en':'ko';doc.title=s.title;lastLanguage=lang.value;
      }
      if(label.textContent!==s[r.status])label.textContent=s[r.status];
      out.textContent=JSON.stringify(r,null,2);
      start.disabled=r.status==='recording'||!inputAvailable;
      stop.disabled=r.status!=='recording';
      save.disabled=!['stopped','sample_limit'].includes(r.status);
      pad.dataset.recording=String(r.status==='recording');
    }
    function inside(e){
      const r=pad.getBoundingClientRect();
      return finite(e.clientX,r.left,r.right)&&finite(e.clientY,r.top,r.bottom);
    }
    function contact(e){
      const prior=rec.activePointer();
      const accepted=rec.handle(e,inside(e),id=>{
        pad.setPointerCapture(id);return pad.hasPointerCapture(id);
      });
      if(!accepted)return;
      // Coordinates are used only by the immediate boundary comparison above.
      if(rec.report().status==='sample_limit')release(rec.activePointer()??prior??e.pointerId);
      if(e.type==='pointerdown'&&e.pointerType==='pen'&&e.cancelable)e.preventDefault();
      update();
    }
    for(const kind of ['pointerdown','pointermove','pointerup','pointercancel','gotpointercapture','lostpointercapture'])
      pad.addEventListener(kind,contact);
    start.addEventListener('click',()=>{const prior=rec.activePointer();rec.start();release(prior);update();});
    stop.addEventListener('click',()=>{const prior=rec.activePointer();rec.stop();release(prior);update();});
    clear.addEventListener('click',()=>{const prior=rec.activePointer();rec.clear();release(prior);update();});
    lang.addEventListener('change',update);
    save.addEventListener('click',()=>{
      const r=rec.report();if(!['stopped','sample_limit'].includes(r.status))return;
      const href=win.URL.createObjectURL(new win.Blob([JSON.stringify(r,null,2)+String.fromCharCode(10)],{type:'application/json'}));
      const a=doc.createElement('a');a.href=href;a.download='cut-studio-pen-diagnostic.json';
      doc.body.append(a);a.click();a.remove();win.setTimeout(()=>win.URL.revokeObjectURL(href),1000);
    });
    update();
    return rec;
  }
  if(typeof module==='object'&&module.exports)module.exports={recorder,mount,MAX_EVENTS};
  else root.addEventListener('DOMContentLoaded',()=>mount(root.document,root),{once:true});
})(typeof window==='undefined'?null:window);
