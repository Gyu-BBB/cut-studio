/* Explicit synthetic declared-clock profile; no automatic Adobe mapping. */
window.CutStudioPremiereDeclaredDraft=Object.freeze({mount({list,host,tr,json,notify,getProject,openUnsavedProject,safeToChange,multitrack=false}){
  const profile=multitrack?'cut-studio-premiere-declared-clock-native-draft-v2-multitrack':'cut-studio-premiere-declared-clock-native-draft-v1',planProfile=multitrack?'cut-studio-premiere-declared-clock-plan-v2-multitrack':'cut-studio-premiere-declared-clock-plan-v1';
  const prefix=multitrack?'/api/exchange/premiere-declared-clock-multitrack/':'/api/exchange/premiere-declared-clock/',hex=/^[0-9a-f]{64}$/,id=/^[A-Za-z0-9_-]{1,64}$/,ticks=/^(0|[1-9][0-9]{0,18})$/;
  const rates=[24,25,30,50,60],sizes=['1920x1080','1080x1920','1080x1080','1280x720','720x1280','720x720','3840x2160','2160x3840'];
  const make=(tag,name)=>{const e=document.createElement(tag);if(name)e.id=multitrack?name+'-multi':name;return e;};
  const button=make('button','premiere-declared-draft-open'),file=make('input','premiere-declared-draft-file');
  button.type='button';file.type='file';file.accept='.prproj';file.hidden=true;list.append(button);host.append(file);
  const dlg=make('dialog','premiere-declared-draft-dialog'),heading=make('h2','premiere-declared-draft-heading'),scope=make('p'),status=make('p'),fields=make('div'),review=make('pre');
  dlg.setAttribute('aria-labelledby',heading.id);dlg.style.cssText='width:min(760px,95vw);max-height:90vh;overflow:auto;background:#1e1f27;color:#e9edf3;border:1px solid #494855;padding:16px';
  status.setAttribute('role','status');review.style.cssText='white-space:pre-wrap;overflow-wrap:anywhere;max-height:32vh;overflow:auto';
  const inspect=make('button','premiere-declared-draft-preview'),confirm=make('button','premiere-declared-draft-confirm'),close=make('button','premiere-declared-draft-close');
  for(const b of [inspect,confirm,close])b.type='button';
  dlg.append(heading,scope,status,fields,review,inspect,confirm,close);document.body.append(dlg);
  let ticket=0,job=null,busy=false,phase='idle';
  const snapshot=()=>JSON.stringify(getProject());
  const active=j=>!!j&&job===j&&j.ticket===ticket&&dlg.open&&snapshot()===j.snapshot;
  const scopeText=()=>multitrack?tr('제한된 합성 Premiere 구조(38/45, 무음 영상 2–4 트랙, 일반 컷/공백). 트랙 번호는 V1 아래, V2 위 순서로 직접 선언합니다. 원본 시간 원점·대응·캔버스를 직접 지정하세요. 효과/음성/전환은 거부하며 Premiere 호환은 미검증입니다.','Restricted synthetic Premiere structure (38/45, 2–4 silent picture tracks, cuts/gaps). You declare track stack bottom-first (V1 below V2). Declare source origins, mapping and canvas. Effects/audio/transitions are refused; Premiere compatibility is unverified.'):tr('제한된 합성 Premiere 구조(38/45, 무음 영상 한 트랙, 일반 컷/공백)만 지원합니다. 실제 Premiere 프로젝트 호환은 검증되지 않았습니다. 원본 시작 tick·프레임 수·영상 대응·캔버스는 직접 지정해야 하며 원본 경로를 사용하지 않습니다. 효과/전환/음성/복잡한 구조는 거부합니다.',
    'Only the restricted synthetic Premiere structure (38/45, one silent picture track, ordinary cuts/gaps) is supported. Real Premiere project compatibility is unverified. Declare source origin ticks, frame count, source mapping and canvas yourself; original paths are ignored. Effects, transitions, audio and richer structures are refused.');
  const labels=()=>{button.textContent=heading.textContent=multitrack?tr('Premiere 다중 트랙 선언 초안 (제한)','Premiere multitrack declared draft (limited)'):tr('Premiere 선언 컷 초안 (제한)','Premiere declared cuts draft (limited)');scope.textContent=scopeText();
    inspect.textContent=tr('선택 원본 및 컷 확인','Verify selected sources and cuts');confirm.textContent=tr('확인 후 새 초안 열기','Confirm and open new draft');close.textContent=tr('닫기','Close');
    status.textContent=({idle:'',reading:tr('구조 확인 중…','Checking structure…'),mapping:tr('원본 번호별 직접 선택 및 시간 원점 선언','Explicitly select and declare each source origin'),
      probing:tr('정확한 프레임·등록 파일 확인 중…','Checking exact frames and registered files…'),
      ready:tr('선택 원본/컷/확인 해시를 검토하세요.','Review selected sources, cuts and confirmation digest.'),
      confirming:tr('선택 원본을 다시 확인 중…','Rechecking selected sources…'),
      bad:tr('지원하지 않는 구조, 변경된 원본 또는 잘못된 입력입니다.','Unsupported structure, changed source, or invalid input.')})[phase];
    if(job?.controls){job.canvasLabel.textContent=tr('캔버스 직접 선택','Choose canvas explicitly');
      for(const r of job.controls){r.label.textContent=tr('원본 ','Source ')+r.ordinal+' · '+r.min+'–'+r.max+' ticks';r.originLabel.textContent=tr('원점 tick (직접 선언)','Origin tick (declare manually)');r.countLabel.textContent=tr('전체 프레임 수','Total frame count');r.assetLabel.textContent=tr('등록한 무음 영상','Registered silent video');r.empty.textContent=tr('직접 선택','Choose explicitly');}
      if(job.canvasEmpty)job.canvasEmpty.textContent=tr('직접 선택','Choose explicitly');}
    if(job?.verified){const r=job.verified.reply;
      review.textContent=(multitrack?tr('트랙 번호(아래→위) / ','Track ordinal (bottom to top) / '):'')+tr('컷 [원본, 시작, 끝(제외), 원본 시작, 원본 끝(제외)]','Cuts [source, start, end exclusive, source in, source out exclusive]')+'\n'
        +cutRows(r.cuts).map(c=>c.join(' / ')).join('\n')+'\n'+tr('선택 원본·등록 SHA-256','Selected source / registration SHA-256')+'\n'
        +r.sources.map(s=>s.mediaObjectOrdinal+' · '+s.assetId+' · '+s.frameCount+' · '+s.sourceSha256+' · '+s.metadataSha256).join('\n')
        +'\n'+tr('확인 해시','Confirmation digest')+': '+r.confirmationDigest;
    }
    inspect.disabled=busy||!job?.controls||!active(job);confirm.disabled=busy||!job?.verified||!active(job);close.disabled=false;};
  const reset=()=>{ticket++;job=null;busy=false;phase='idle';fields.replaceChildren();review.textContent='';labels();};
  const option=(value,text)=>{const o=make('option');o.value=value;o.textContent=text;return o;};
  const field=(parent,input)=>{const l=make('label'),s=make('span');l.style.cssText='display:block;margin:6px 0';l.append(s,input);parent.append(l);return s;};
  const invalidate=j=>{if(!active(j))return;j.verified=null;review.textContent='';phase='mapping';labels();};
  function controls(j,report){
    const canvas=make('select','premiere-declared-draft-canvas'),canvasEmpty=option('','');canvas.append(canvasEmpty,...sizes.map(s=>option(s,s.replace('x',' × '))));
    j.canvas=canvas;j.canvasEmpty=canvasEmpty;j.canvasLabel=field(fields,canvas);canvas.addEventListener('change',()=>invalidate(j));
    j.controls=[];
    const videos=getProject().assets.filter(a=>a?.type==='video'&&a.hasAudio===false&&typeof a.id==='string'&&id.test(a.id));
    if(new Set(videos.map(a=>a.id)).size!==videos.length)throw Error();
    for(const r of report.sources){
      const row=make('fieldset'),label=make('legend');row.append(label);fields.append(row);
      const origin=make('input'),count=make('input'),asset=make('select');
      origin.type=count.type='text';origin.inputMode=count.inputMode='numeric';origin.maxLength=19;count.maxLength=5;origin.required=count.required=asset.required=true;
      const originLabel=field(row,origin),countLabel=field(row,count),assetLabel=field(row,asset),empty=option('','');
      asset.append(empty,...videos.map(a=>option(a.id,String(a.name||a.id).slice(0,160)+' ('+a.id+')')));
      for(const c of [origin,count,asset]){c.addEventListener('input',()=>invalidate(j));c.addEventListener('change',()=>invalidate(j));}
      j.controls.push({ordinal:r.mediaObjectOrdinal,min:r.minDeclaredSourceInTicks,max:r.maxDeclaredSourceOutTicks,label,origin,count,asset,originLabel,countLabel,assetLabel,empty});
    }
    j.assets=videos.map(a=>a.id);
  }
  const digest=v=>typeof v==='string'&&hex.test(v);
  const tickText=v=>typeof v==='string'&&ticks.test(v);
  const int=(v,min,max)=>Number.isSafeInteger(v)&&v>=min&&v<=max;
  const cutKeys=[...(multitrack?['trackOrdinal']:[]),'mediaObjectOrdinal','startFrame','endFrameExclusive','declaredSourceInFrame','declaredSourceOutFrameExclusive'];
  const cutRows=rows=>rows.map(c=>cutKeys.map(k=>c[k]));
  function validCuts(rows,j,declarations){
    if(!Array.isArray(rows)||rows.length!==j.report.cutCount)return false;
    let end=0,track=0;
    const valid=rows.every(c=>{if(multitrack){if(!int(c?.trackOrdinal,1,j.report.trackCount))return false;if(c.trackOrdinal!==track){if(c.trackOrdinal!==track+1)return false;track=c.trackOrdinal;end=0;}}const n=c?.mediaObjectOrdinal,s=c?.startFrame,e=c?.endFrameExclusive,a=c?.declaredSourceInFrame,b=c?.declaredSourceOutFrameExclusive;
      const ok=int(n,1,j.report.mediaObjectCount)&&int(s,end,j.report.fps*1800)&&int(e,s+1,j.report.fps*1800)&&int(a,0,10800)&&int(b,a+1,declarations[n-1].frameCount)&&e-s===b-a;end=e;return ok;});
    return valid&&(!multitrack||track===j.report.trackCount);
  }
  function body(j){
    if(!active(j)||!sizes.includes(j.canvas.value))throw Error();
    const [width,height]=j.canvas.value.split('x').map(Number),sourceClocks=[],mapping=[];
    for(const r of j.controls){
      const originTicks=r.origin.value,frameCount=Number(r.count.value),assetId=r.asset.value;
      if(!tickText(originTicks)||!/^[1-9][0-9]{0,4}$/.test(r.count.value)||!int(frameCount,1,10800)||!j.assets.includes(assetId))throw Error();
      sourceClocks.push({mediaObjectOrdinal:r.ordinal,originTicks,frameCount,rateNumerator:j.report.fps,rateDenominator:1});
      mapping.push({mediaObjectOrdinal:r.ordinal,assetId});
    }
    if(new Set(mapping.map(r=>r.assetId)).size!==mapping.length)throw Error();
    return {profile,...(multitrack?{trackOrder:'bottom-first'}:{}),declaredPlan:{profile:planProfile,projectBase64:j.base64,projectSha256:j.sha,sourceClocks},width,height,mapping,acknowledged:true};
  }
  const sameBody=(j,b)=>{try{return JSON.stringify(body(j))===JSON.stringify(b);}catch{return false;}};
  function validReply(r,b,j,plan){
    return r?.profile===profile&&r.planDigest===plan.planDigest&&digest(r.confirmationDigest)&&r.width===b.width&&r.height===b.height&&r.fps===j.report.fps
      &&(!multitrack||(r.trackCount===j.report.trackCount&&r.trackOrder==='bottom-first'))&&r.selectedRegistryBytesAndClockVerified===true&&r.sourceOriginsAndAssociationOperatorDeclared===true&&r.originalAdobeSourceIdentityVerified===false&&r.hostVerified===false&&r.projectSaved===false
      &&validCuts(r.cuts,j,b.declaredPlan.sourceClocks)&&JSON.stringify(cutRows(r.cuts))===JSON.stringify(cutRows(plan.cuts))
      &&Array.isArray(r.sources)&&r.sources.length===b.mapping.length&&r.sources.every((s,i)=>s.mediaObjectOrdinal===b.mapping[i].mediaObjectOrdinal&&s.assetId===b.mapping[i].assetId
        &&s.frameCount===b.declaredPlan.sourceClocks[i].frameCount&&digest(s.sourceSha256)&&digest(s.metadataSha256)&&int(s.byteCount,1,64*1024*1024));
  }
  function validProject(p,v,j){
    const b=v.body,rows=v.reply.cuts;
    return p&&p.version===1&&typeof p.id==='string'&&id.test(p.id)&&p.id!==getProject().id&&p.width===b.width&&p.height===b.height&&p.fps===j.report.fps
      &&Array.isArray(p.tracks)&&p.tracks.length===(multitrack?j.report.trackCount:1)&&p.tracks.every((t,i)=>t.id==='v'+(i+1)&&t.type==='visual')
      &&Array.isArray(p.assets)&&p.assets.length===b.mapping.length&&JSON.stringify(p.assets.map(a=>a.id).sort())===JSON.stringify(b.mapping.map(a=>a.assetId).sort())
      &&Array.isArray(p.clips)&&p.clips.length===rows.length&&p.clips.every((c,i)=>{const r=rows[i];return c.id==='picture-'+(i+1)&&c.trackId===('v'+(multitrack?r.trackOrdinal:1))&&c.kind==='video'
          &&c.assetId===b.mapping[r.mediaObjectOrdinal-1].assetId&&c.start===r.startFrame/p.fps&&c.sourceIn===r.declaredSourceInFrame/p.fps&&c.duration===(r.endFrameExclusive-r.startFrame)/p.fps&&c.volume===0;});
  }
  button.addEventListener('click',()=>{if(!busy&&!document.querySelector('dialog[open]')){host.open=false;file.click();}});
  dlg.addEventListener('close',reset);
  close.addEventListener('click',()=>{reset();dlg.close();});
  file.addEventListener('change',async()=>{
    const f=file.files?.[0];file.value='';if(!f||document.querySelector('dialog[open]'))return;
    reset();const j={ticket,snapshot:snapshot()};job=j;busy=true;phase='reading';dlg.showModal();labels();
    try{
      if(!/\.prproj$/i.test(f.name)||!int(f.size,1,2*1024*1024))throw Error();
      const bytes=new Uint8Array(await f.arrayBuffer());if(!active(j))return;if(bytes.length!==f.size)throw Error();
      let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
      j.base64=btoa(binary);j.sha=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
      if(!active(j))return;
      const r=await json(prefix+'native-draft-describe',{profile,projectBase64:j.base64,projectSha256:j.sha});
      if(!active(j))return;
      if(r?.profile!==profile||r.projectSha256!==j.sha||![38,45,'38','45'].includes(r.projectRevision)||!rates.includes(r.fps)||!int(r.mediaObjectCount,1,8)||!int(r.cutCount,1,64)
        ||(multitrack&&!int(r.trackCount,2,4))||r.sourceOriginsOperatorDeclared!==true||r.mediaOpened!==false||r.hostVerified!==false||r.projectSaved!==false
        ||!Array.isArray(r.sources)||r.sources.length!==r.mediaObjectCount||!r.sources.every((s,i)=>s.mediaObjectOrdinal===i+1&&tickText(s.minDeclaredSourceInTicks)&&tickText(s.maxDeclaredSourceOutTicks)))throw Error();
      j.report=r;controls(j,r);phase='mapping';
    }catch{if(active(j))phase='bad';}
    finally{if(job===j){busy=false;labels();}}
  });
  inspect.addEventListener('click',async()=>{
    const j=job;if(!active(j)||busy||!j.controls)return;j.verified=null;review.textContent='';
    let b;try{b=body(j);}catch{phase='bad';labels();return;}
    if(!window.confirm((multitrack?tr('트랙 번호는 V1 아래에서 V2 위 순서로 직접 선언합니다. ','You declare ordinal track stack V1 below V2. '):'')+tr('입력한 원점·원본 대응·캔버스를 직접 선언하며, 선택된 등록 파일만 검사합니다. 실제 Adobe 원본 동일성과 호환은 미검증입니다. 계속할까요?',
      'You explicitly declare the origins, source mapping and canvas; only the selected registered files will be checked. Adobe original identity and compatibility remain unverified. Continue?'))||!active(j)||!sameBody(j,b))return;
    busy=true;phase='probing';labels();
    try{
      const plan=await json(prefix+'preview',b.declaredPlan);
      if(!active(j)||!sameBody(j,b))return;
      if(plan?.profile!==planProfile||plan.fps!==j.report.fps||plan.mediaObjectCount!==j.report.mediaObjectCount||plan.cutCount!==j.report.cutCount||!digest(plan.planDigest)
        ||(multitrack&&plan.trackCount!==j.report.trackCount)||plan.sourceIdentityVerified!==false||plan.mediaOpened!==false||plan.nativeImportSupported!==false||plan.projectModified!==false||!validCuts(plan.cuts,j,b.declaredPlan.sourceClocks))throw Error();
      const request={...b,planDigest:plan.planDigest};
      const r=await json(prefix+'native-draft-preview',request);
      if(!active(j)||!sameBody(j,b))return;
      if(!validReply(r,request,j,plan)||'project'in r)throw Error();
      j.verified={body:request,input:b,plan,reply:r};phase='ready';
    }catch{if(active(j))phase='bad';}
    finally{if(job===j){busy=false;if(phase==='probing')phase='mapping';labels();}}
  });
  confirm.addEventListener('click',async()=>{
    const j=job,v=j?.verified;if(!j||!v||busy||!active(j)||!sameBody(j,v.input))return;
    if(!window.confirm(tr('확인된 컷을 저장하지 않은 별도 편집 초안으로 열까요? 기존 저장 프로젝트는 덮어쓰지 않고, 자동 복구 사본은 남을 수 있습니다. 직접 저장하세요.',
      'Open these verified cuts as a separate unsaved editable draft? Existing saved projects are not overwritten; ordinary recovery may retain a draft. Save manually.'))||!active(j)||!sameBody(j,v.input))return;
    busy=true;phase='confirming';labels();
    try{
      const r=await json(prefix+'native-draft-confirm',{...v.body,confirmationDigest:v.reply.confirmationDigest});
      if(!active(j)||!sameBody(j,v.input))return;
      if(!validReply(r,v.body,j,v.plan)||r.confirmationDigest!==v.reply.confirmationDigest||JSON.stringify(r.sources)!==JSON.stringify(v.reply.sources)||!validProject(r.project,v,j))throw Error();
      if(typeof openUnsavedProject!=='function'||!safeToChange()||!active(j)||!sameBody(j,v.input))return;
      reset();dlg.close();openUnsavedProject(r.project);
      notify(tr('제한된 선언 컷을 새 미저장 프로젝트로 열었어요.','Opened the limited declared cuts as a new unsaved project.'));
    }catch{if(active(j)){j.verified=null;phase='bad';}}
    finally{if(job===j){busy=false;if(phase==='confirming')phase='ready';labels();}}
  });
  labels();window.addEventListener('cutstudio:language',labels);
}});
