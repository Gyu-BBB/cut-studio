/* Explicit local private copy conversion; downloads only, never opens/saves an editor project. */
window.CutStudioPrivateCopyEnvelope=(()=>{
  // The selected source has already passed the native strict canonical
  // parser. For browser readback, allow exactly one literal canonical ID
  // token; any ambiguity (including same token in another object) refuses.
  // Compare original UTF-8 bytes except the fixed 32-digit ID substitution.
  function exactDraftBytes(original,oldId,newId,returned){
    const ids=/^[0-9a-f]{32}$/;
    if(typeof oldId!=='string'||typeof newId!=='string'||!ids.test(oldId)||!ids.test(newId)||oldId===newId
      ||!original||!returned||original.length<1||original.length>2*1024*1024||returned.length!==original.length)return false;
    try{
      const encoder=new TextEncoder(),text=new TextDecoder('utf-8',{fatal:true}).decode(original);
      const raw=encoder.encode(text);
      if(raw.length!==original.length||!raw.every((v,i)=>v===original[i]))return false;
      const token='"id":"'+oldId+'"',at=text.indexOf(token);
      if(at<0||text.lastIndexOf(token)!==at)return false;
      const expected=encoder.encode(text.slice(0,at)+'"id":"'+newId+'"'+text.slice(at+token.length));
      return expected.length===returned.length&&expected.every((v,i)=>v===returned[i]);
    }catch{return false;}
  }
  return Object.freeze({exactDraftBytes,mount({list,host,tr,json,notify,getProject}){
  const profile='cut-studio-private-copy-unsaved-v1',prefix='/api/private-copy-envelope/',max=2*1024*1024+128;
  const hex=/^[0-9a-f]{64}$/,id=/^[0-9a-f]{32}$/;
  const make=(tag,name)=>{const e=document.createElement(tag);if(name)e.id=name;return e;};
  const open=make('button','private-copy-envelope-open'),file=make('input','private-copy-envelope-file');
  open.type='button';file.type='file';file.accept='.private-copy-envelope';file.hidden=true;list.append(open);host.append(file);
  const dialog=make('dialog','private-copy-envelope-dialog'),title=make('h2','private-copy-envelope-title'),scope=make('p'),status=make('p'),summary=make('p');
  const approve=make('button','private-copy-envelope-confirm'),close=make('button','private-copy-envelope-close');
  approve.type=close.type='button';dialog.setAttribute('aria-labelledby',title.id);status.setAttribute('role','status');
  dialog.style.cssText='width:min(560px,95vw);background:#1e1f27;color:#e9edf3;border:1px solid #494855;padding:16px';
  dialog.append(title,scope,status,summary,approve,close);document.body.append(dialog);
  let ticket=0,pending=null,busy=false,phase='idle';
  const snapshot=()=>{const p=getProject();return {p,text:JSON.stringify(p)};};
  const current=j=>!!j&&pending===j&&j.ticket===ticket&&dialog.open&&getProject()===j.snapshot.p&&JSON.stringify(getProject())===j.snapshot.text;
  const validPreview=r=>r&&r.profile===profile&&typeof r.confirmationDigest==='string'&&hex.test(r.confirmationDigest)
    &&[24,25,30,50,60].includes(r.fps)&&Number.isInteger(r.noteCount)&&r.noteCount>=1&&r.noteCount<=50
    &&r.nativeGraphExact===true&&r.approvalRequired===true&&r.sourceAuthenticated===false&&r.operatorAuthenticated===false&&r.noteTextReturned===false&&r.projectSaved===false;
  const utf8=new TextDecoder('utf-8',{fatal:true});
  const decodeBase64=s=>{if(typeof s!=='string'||!s.length||s.length>4*Math.ceil(max/3))throw Error();const b=atob(s);if(btoa(b)!==s)throw Error();return Uint8Array.from(b,c=>c.charCodeAt(0));};
  async function hash(bytes){const out=new Uint8Array(await crypto.subtle.digest('SHA-256',bytes));return Array.from(out,b=>b.toString(16).padStart(2,'0')).join('');}
  function equal(a,b){
    if(a===b)return true;
    if(!a||!b||typeof a!=='object'||typeof b!=='object'||Array.isArray(a)!==Array.isArray(b))return false;
    const ka=Object.keys(a).sort(),kb=Object.keys(b).sort();
    return ka.length===kb.length&&ka.every((k,i)=>k===kb[i]&&equal(a[k],b[k]));
  }
  async function sourceGraph(bytes){
    const prefixBytes=new TextEncoder().encode('CUTSTUDIO PRIVATE COPY 1\n');
    if(!prefixBytes.every((b,i)=>bytes[i]===b)||bytes.length<=prefixBytes.length+65||bytes[prefixBytes.length+64]!==10)throw Error();
    const digest=utf8.decode(bytes.subarray(prefixBytes.length,prefixBytes.length+64)),payload=bytes.subarray(prefixBytes.length+65);
    if(!hex.test(digest)||await hash(payload)!==digest)throw Error();
    const p=JSON.parse(utf8.decode(payload));if(!p||typeof p!=='object'||Array.isArray(p)||typeof p.id!=='string'||!id.test(p.id))throw Error();
    return {p,payload:payload.slice()};
  }
  function labels(){
    title.textContent=open.textContent=tr('비공개 편집 사본 변환','Convert private edit copy');
    scope.textContent=tr('선택한 파일의 제한된 일반 프로젝트만 확인합니다. 해시는 무결성 확인이며 작성자나 원본을 인증하지 않습니다. 승인하면 네이티브 초안 JSON 다운로드만 요청합니다. 현재 프로젝트는 변경하지 않으며 앱에서 자동으로 열거나 저장하지 않습니다. 새 ID는 예약되지 않아 나중에 열거나 저장할 때 충돌할 수 있습니다.',
      'Only the restricted ordinary project in your selected file is checked. The digest checks integrity, not author or source identity. Approval requests only a native draft JSON download. The current project is not changed, and the app does not automatically open or save the draft. The new ID is not reserved and may collide if you import or save it later.');
    approve.textContent=tr('확인 후 초안 JSON 다운로드','Confirm and download draft JSON');close.textContent=tr('닫기','Close');
    status.textContent=({idle:'',reading:tr('선택한 파일 확인 중…','Checking selected file…'),ready:tr('검토 후 명시적으로 승인하세요.','Review and explicitly approve.'),confirming:tr('선택한 파일 다시 확인 중…','Rechecking selected file…'),bad:tr('파일이 올바르지 않거나 프로젝트가 변경되었어요. 다시 선택하세요.','Invalid file or changed project. Select again.')})[phase];
    const r=pending?.receipt;summary.textContent=r?tr('초당 프레임: ','FPS: ')+r.fps+' · '+tr('노트 수: ','Notes: ')+r.noteCount:'';
    approve.disabled=busy||!r||!current(pending);close.disabled=false;
  }
  function reset(){ticket++;pending=null;busy=false;phase='idle';labels();}
  function failure(j){if(pending!==j)return;pending=null;busy=false;phase='bad';labels();}
  open.addEventListener('click',()=>{if(!busy&&!document.querySelector('dialog[open]')){host.open=false;file.click();}});
  close.addEventListener('click',()=>{reset();dialog.close();});dialog.addEventListener('close',reset);
  file.addEventListener('change',async()=>{
    const selected=file.files?.[0];file.value='';if(!selected||busy||document.querySelector('dialog[open]'))return;
    reset();const j={ticket,snapshot:snapshot(),receipt:null};pending=j;busy=true;phase='reading';dialog.showModal();labels();
    try{
      if(!selected.name.endsWith('.private-copy-envelope')||selected.size<=0||selected.size>max)throw Error();
      const bytes=new Uint8Array(await selected.arrayBuffer());if(!current(j)||bytes.length!==selected.size)throw Error();
      const source=await sourceGraph(bytes);j.original=source.p;j.payload=source.payload;if(!current(j))throw Error();
      let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
      j.body=Object.freeze({profile,envelopeBase64:btoa(binary)});
      const r=await json(prefix+'preview',j.body);if(!current(j)||!validPreview(r))throw Error();
      j.receipt=r;busy=false;phase='ready';labels();
    }catch{failure(j);}
  });
  approve.addEventListener('click',async()=>{
    const j=pending;if(busy||!current(j)||!validPreview(j.receipt))return;
    busy=true;phase='confirming';labels();
    try{
      const r=await json(prefix+'confirm',{...j.body,confirmationDigest:j.receipt.confirmationDigest,acknowledged:true,activeProjectId:j.snapshot.p.id});
      if(!current(j)||!r||r.profile!==profile||r.confirmationDigest!==j.receipt.confirmationDigest||r.projectSaved!==false||r.sourceAuthenticated!==false||r.operatorAuthenticated!==false||r.idReserved!==false||typeof r.draftSha256!=='string'||!hex.test(r.draftSha256))throw Error();
      const bytes=decodeBase64(r.draftBase64);
      if(bytes.length>2*1024*1024||await hash(bytes)!==r.draftSha256||!current(j))throw Error();
      const p=JSON.parse(utf8.decode(bytes));
      if(!p||typeof p.id!=='string'||!id.test(p.id)||p.id===j.snapshot.p.id||p.id===j.original.id
        ||!equal(p,{...j.original,id:p.id})||!exactDraftBytes(j.payload,j.original.id,p.id,bytes)||p.fps!==j.receipt.fps||p.projectNotes?.length!==j.receipt.noteCount)throw Error();
      // Exact validated server bytes, only a local browser download request.
      // No project installation, dirty-state transition or save route.
      const url=URL.createObjectURL(new Blob([bytes],{type:'application/json'}));
      try{
        const link=make('a');link.href=url;link.download='private-draft-'+p.id+'.cutstudio.json';
        document.body.append(link);try{link.click();}finally{link.remove();}
      }finally{setTimeout(()=>URL.revokeObjectURL(url),1000);}
      reset();dialog.close();notify(tr('초안 JSON 다운로드를 요청했어요. 현재 프로젝트는 그대로예요.','Requested draft JSON download. Current project unchanged.'));

    }catch{failure(j);}
  });
  labels();window.addEventListener('cutstudio:language',labels);
}});
})();
