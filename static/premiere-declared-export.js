/* Explicit path-free synthetic declared interchange export. Not Adobe compatibility. */
window.CutStudioPremiereDeclaredExport=Object.freeze({mount({list,host,tr,json,notify,getProject}){
  const profile='cut-studio-declared-picture-interchange-export-v1',prefix='/api/exchange/premiere-declared-export/',hex=/^[0-9a-f]{64}$/;
  const button=document.createElement('button');button.type='button';button.id='premiere-declared-export';list.append(button);
  let busy=false;const labels=()=>{button.textContent=tr('Premiere 선언형 컷 교환 ZIP (제한)','Premiere declared-cut interchange ZIP (limited)');button.disabled=busy;};
  const digest=v=>typeof v==='string'&&hex.test(v);
  const valid=(r,n)=>r?.profile===profile&&digest(r.confirmationDigest)&&digest(r.sourceConfirmationDigest)&&r.adobeHostVerified===false&&r.originalAdobeIdentityVerified===false&&r.projectModified===false&&Number.isSafeInteger(r.trackCount)&&r.trackCount>=1&&r.trackCount<=4&&Number.isSafeInteger(r.cutCount)&&r.cutCount>=1&&r.cutCount<=64&&Array.isArray(r.sourceReceipts)&&r.sourceReceipts.length===n&&r.sourceReceipts.every((s,i)=>s.mediaObjectOrdinal===i+1&&digest(s.sourceSha256)&&Number.isSafeInteger(s.frameCount)&&s.frameCount>=1&&s.frameCount<=10800&&Number.isSafeInteger(s.byteCount)&&s.byteCount>0);
  button.addEventListener('click',async()=>{
    if(busy||document.querySelector('dialog[open]'))return;host.open=false;
    let p,snapshot,mapping;
    try{
      snapshot=JSON.stringify(getProject());p=JSON.parse(snapshot);
      if(!Array.isArray(p.assets)||p.assets.length<1||p.assets.length>8)throw Error();
      mapping=p.assets.map((a,i)=>{const frames=Math.round(a.duration*p.fps);if(a.type!=='video'||a.hasAudio!==false||!Number.isSafeInteger(frames)||frames<1||frames>10800||Math.abs(a.duration-frames/p.fps)>.00000051)throw Error();return {mediaObjectOrdinal:i+1,assetId:a.id,originTicks:'0',frameCount:frames};});
    }catch{notify(tr('단순 무음 영상 프로젝트만 지원해요.','Only simple silent picture projects are supported.'),true);return;}
    const current=()=>JSON.stringify(getProject())===snapshot;
    const sourceLines=p.assets.map((a,i)=>(i+1)+' · '+String(a.name||'').slice(0,160)+' · '+mapping[i].frameCount).join('\n');
    if(!window.confirm(tr('제한된 합성 Premiere 구조를 교환용으로만 내보냅니다. Adobe에서 직접 열 수 있다고 보장하지 않습니다. 프로젝트/트랙/클립 이름과 ID, 원본 경로와 영상, 원본 분석 메타데이터는 제외됩니다. 지원하지 않는 편집은 거부합니다. 트랙 순서는 V1부터 아래→위, 표시된 원본과 프레임 수는 0 tick 기준으로 선언합니다. ZIP에는 영상 SHA-256과 원점/프레임 수가 남습니다. 계속할까요?','Export a limited synthetic Premiere structure for declared interchange only. Adobe opening is not supported/verified. Project, track, clip names and IDs, source paths, media binaries, and read-only source metadata are excluded; unsupported edits are refused. Declare tracks bottom-first, these selected sources and frame counts at origin tick zero. ZIP includes source SHA-256, origins and counts. Continue?')+'\n'+sourceLines)||!current())return;
    busy=true;labels();
    try{
      const req={profile,project:p,mapping,acknowledged:true,trackOrder:'bottom-first'};
      const preview=await json(prefix+'preview',req);if(!current())return;
      if(!valid(preview,mapping.length)||'archiveBase64'in preview||preview.sourceReceipts.some((s,i)=>s.frameCount!==mapping[i].frameCount))throw Error();
      if(!window.confirm(tr('확인된 선언형 교환 ZIP을 다운로드할까요? Premiere 호환 파일이 아니라 컷 스튜디오의 제한된 선언형 가져오기용입니다.','Download the verified declared interchange ZIP? This is for Cut Studio’s limited declared importer, not an Adobe-compatible project.')+'\n'+preview.sourceReceipts.map(s=>s.mediaObjectOrdinal+' · '+s.sourceSha256).join('\n'))||!current())return;
      const r=await json(prefix+'confirm',{...req,confirmationDigest:preview.confirmationDigest,sourceConfirmationDigest:preview.sourceConfirmationDigest});if(!current())return;
      if(!valid(r,mapping.length)||r.confirmationDigest!==preview.confirmationDigest||r.sourceConfirmationDigest!==preview.sourceConfirmationDigest||r.trackCount!==preview.trackCount||r.cutCount!==preview.cutCount||JSON.stringify(r.sourceReceipts)!==JSON.stringify(preview.sourceReceipts)||!digest(r.archiveSha256)||typeof r.archiveBase64!=='string'||r.archiveBase64.length>350000||!/^[A-Za-z0-9+/]+={0,2}$/.test(r.archiveBase64))throw Error();
      const bytes=Uint8Array.from(atob(r.archiveBase64),c=>c.charCodeAt(0)),hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
      if(hash!==r.archiveSha256||bytes.length<22||bytes.length>262144||!current())throw Error();
      const url=URL.createObjectURL(new Blob([bytes],{type:'application/zip'}));const link=document.createElement('a');link.href=url;link.download='cut-studio-declared-interchange.zip';link.click();setTimeout(()=>URL.revokeObjectURL(url),5000);
      notify(tr('선언형 교환 ZIP을 내보냈어요. 원본 영상은 포함되지 않아요.','Exported declared interchange ZIP, without source media.'));
    }catch(e){notify(tr('지원하지 않는 편집 또는 변경된 원본입니다.','Unsupported edits or changed sources.'),true);}
    finally{busy=false;labels();}
  });
  labels();window.addEventListener('cutstudio:language',labels);
}});
