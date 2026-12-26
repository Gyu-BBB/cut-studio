/* Inert local-file VST3 envelope inspection; never loads/applies a plug-in. */
(() => {
 'use strict';
 const CAP=2*1024*1024, PROFILE='vst3-preset-envelope-v1', CLASS=/^[0-9A-F]{32}$/, SHA=/^[0-9a-f]{64}$/, KINDS=['Comp','Cont','Info'];
 const text={
  ko:{heading:'VST3 프리셋 구조 검사 / A·B 비교',help:'선택한 .vstpreset 파일의 프로세서 클래스 ID, 상태 블록 크기·해시만 확인합니다. 상태나 XML을 해석하지 않으며 플러그인 실행·적용·호스트 호환 검증은 하지 않습니다. 파일당 최대 2MiB.',a:'프리셋 A',b:'프리셋 B (선택)',expected:'대조할 프로세서 클래스 ID (선택, 직접 입력)',run:'로컬 검사 / 비교',bad:'지원하지 않거나 변경된 프리셋입니다.',same:'동일한 클래스 ID 선언',different:'서로 다른 클래스 ID 선언',match:'불투명 상태 바이트 일치',noMatch:'불투명 상태 바이트 불일치',notComparable:'다른 클래스: 상태 비교 불가',expectedYes:'입력한 ID와 일치',expectedNo:'입력한 ID와 불일치',comparisons:{identical:'동일',different:'상이','only-a':'A만 있음','only-b':'B만 있음','different-processor':'클래스 다름'}},
  en:{heading:'VST3 preset envelope inspector / A·B comparison',help:'Checks only processor class ID, opaque chunk sizes and hashes for chosen .vstpreset files. Does not interpret state or XML, load/apply a plug-in, or verify host compatibility. Max 2 MiB per file.',a:'Preset A',b:'Preset B (optional)',expected:'Expected processor class ID (optional, your declaration)',run:'Inspect / compare locally',bad:'Unsupported or changed preset.',same:'Same declared class ID',different:'Different declared class IDs',match:'Opaque state bytes match',noMatch:'Opaque state bytes differ',notComparable:'Different classes: state comparison unavailable',expectedYes:'Matches entered ID',expectedNo:'Does not match entered ID',comparisons:{identical:'Identical',different:'Different','only-a':'Only A','only-b':'Only B','different-processor':'Different class'}}
 };
 const exact=(v,keys)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).length===keys.length&&keys.every(k=>Object.hasOwn(v,k));
 const validSha=s=>typeof s==='string'&&SHA.test(s);
 const validId=s=>typeof s==='string'&&CLASS.test(s)&&s!=='0'.repeat(32);
 const validFile=f=>f&&typeof f.name==='string'&&/\.vstpreset$/i.test(f.name)&&Number.isSafeInteger(f.size)&&f.size>=77&&f.size<=CAP;
 function envelope(v,size,sha,expected){
  return exact(v,['processorClassId','expectedProcessorMatches','fileBytes','sha256','containerVersion','chunks'])&&validId(v.processorClassId)&&v.expectedProcessorMatches===(expected?expected===v.processorClassId:null)&&v.fileBytes===size&&validSha(v.sha256)&&v.sha256===sha&&v.containerVersion===1&&Array.isArray(v.chunks)&&v.chunks.length>=1&&v.chunks.length<=3&&v.chunks[0]?.kind==='Comp'&&v.chunks.every((c,i)=>exact(c,['kind','bytes','sha256'])&&KINDS.includes(c.kind)&&(!i||KINDS.indexOf(c.kind)>KINDS.indexOf(v.chunks[i-1].kind))&&Number.isSafeInteger(c.bytes)&&c.bytes<=(CAP)&&((c.kind==='Cont'&&c.bytes===0)||c.bytes>0)&&validSha(c.sha256))&&v.chunks.reduce((n,c)=>n+c.bytes,48+8+20*v.chunks.length)===size;
 }
 function resultOK(r,a,b,expected){
  if(!exact(r,['profile','a','b','comparison','stateDecoded','pluginLoaded','hostCompatibilityVerified','processorIdentityVerified','grantsApproval','projectWritten'])||r.profile!==PROFILE||['stateDecoded','pluginLoaded','hostCompatibilityVerified','processorIdentityVerified','grantsApproval','projectWritten'].some(k=>r[k]!==false)||!envelope(r.a,a.size,a.sha,expected))return false;
  if(!b)return r.b===null&&r.comparison===null;
  if(!envelope(r.b,b.size,b.sha,expected))return false;
  const c=r.comparison,same=r.a.processorClassId===r.b.processorClassId,aa=new Map(r.a.chunks.map(x=>[x.kind,x])),bb=new Map(r.b.chunks.map(x=>[x.kind,x]));
  const changes=KINDS.filter(k=>aa.has(k)||bb.has(k)).map(k=>({kind:k,status:!same?'different-processor':!bb.has(k)?'only-a':!aa.has(k)?'only-b':aa.get(k).sha256===bb.get(k).sha256&&aa.get(k).bytes===bb.get(k).bytes?'identical':'different'}));
  return exact(c,['sameProcessorClassDeclaration','sameFileBytes','chunks','opaqueStateBytesMatch'])&&c.sameProcessorClassDeclaration===same&&c.sameFileBytes===(a.sha===b.sha&&a.size===b.size)&&Array.isArray(c.chunks)&&c.chunks.length===changes.length&&c.chunks.every((x,i)=>exact(x,['kind','status'])&&x.kind===changes[i].kind&&x.status===changes[i].status)&&c.opaqueStateBytesMatch===(same?changes.filter(x=>x.kind!=='Info').every(x=>x.status==='identical'):null);
 }
 async function capture(f){const bytes=await f.arrayBuffer();if(bytes.byteLength!==f.size)throw Error();const d=await crypto.subtle.digest('SHA-256',bytes);return {bytes,size:bytes.byteLength,sha:[...new Uint8Array(d)].map(n=>n.toString(16).padStart(2,'0')).join('')};}
 function frame(a,b){const h=new Uint8Array(12);h.set([86,51,80,49]);const d=new DataView(h.buffer);d.setUint32(4,a.size,true);d.setUint32(8,b?.size||0,true);return new Blob(b?[h,a.bytes,b.bytes]:[h,a.bytes]);}
 function mount(){
  const toolbar=document.querySelector('.media-toolbar');if(!toolbar||document.getElementById('vst3-preset-envelope'))return;
  const el=(tag,id)=>{const n=document.createElement(tag);if(id)n.id=id;return n;};
  const panel=el('details','vst3-preset-envelope'),title=el('summary'),help=el('p'),la=el('label'),lb=el('label'),le=el('label'),fa=el('input','vst3-envelope-a'),fb=el('input','vst3-envelope-b'),exp=el('input','vst3-envelope-expected'),run=el('button','vst3-envelope-run'),out=el('pre','vst3-envelope-result');
  fa.type=fb.type='file';fa.accept=fb.accept='.vstpreset';exp.type='text';exp.maxLength=32;exp.spellcheck=false;run.type='button';out.setAttribute('role','status');out.style.whiteSpace='pre-wrap';out.style.overflowWrap='anywhere';
  la.htmlFor=fa.id;lb.htmlFor=fb.id;le.htmlFor=exp.id;
  panel.append(title,help,la,fa,lb,fb,le,exp,run,out);toolbar.after(panel);
  let busy=false,last=null;
  const t=()=>text[document.documentElement.lang==='en'?'en':'ko'];
  const refresh=()=>{const w=t();title.textContent=w.heading;help.textContent=w.help;la.textContent=w.a;lb.textContent=w.b;le.textContent=w.expected;run.textContent=w.run;fa.disabled=fb.disabled=exp.disabled=run.disabled=busy;if(last)display(last);};
  function display(r){const w=t(),lines=[];for(const [label,v] of [['A',r.a],['B',r.b]])if(v){lines.push(label+' · '+v.processorClassId+' · '+v.fileBytes+' B');if(v.expectedProcessorMatches!==null)lines.push(v.expectedProcessorMatches?w.expectedYes:w.expectedNo);for(const c of v.chunks)lines.push(c.kind+' · '+c.bytes+' B · SHA-256 '+c.sha256);}
   if(r.comparison){lines.push(r.comparison.sameProcessorClassDeclaration?w.same:w.different,r.comparison.opaqueStateBytesMatch===null?w.notComparable:r.comparison.opaqueStateBytesMatch?w.match:w.noMatch);for(const c of r.comparison.chunks)lines.push(c.kind+' · '+w.comparisons[c.status]);}out.textContent=lines.join('\n');}
  function changed(){last=null;out.textContent='';}
  fa.addEventListener('change',changed);fb.addEventListener('change',changed);exp.addEventListener('input',changed);
  run.addEventListener('click',async()=>{if(busy)return;busy=true;changed();refresh();
   const A=fa.files?.[0],B=fb.files?.[0],expected=exp.value.trim().toUpperCase();
   const current=()=>fa.files?.[0]===A&&fb.files?.[0]===B&&exp.value.trim().toUpperCase()===expected;
   try{if(!validFile(A)||(B&&!validFile(B))||(expected&&!validId(expected)))throw Error();
    const a=await capture(A),b=B?await capture(B):null;if(!current())return;
    const headers={'X-Cut-Studio':'local','Content-Type':'application/octet-stream'};if(expected)headers['X-VST3-Expected-Processor']=expected;
    const response=await fetch('/api/exchange/vst3-preset-envelope',{method:'POST',headers,body:frame(a,b)});if(!current())return;
    if(response.status!==200)throw Error();const r=await response.json();if(!current())return;if(!resultOK(r,a,b,expected))throw Error();last=r;display(r);
   }catch{if(current())out.textContent=t().bad;}finally{busy=false;refresh();}
  });
  new MutationObserver(refresh).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});refresh();
 }
 const api=Object.freeze({resultOK,frame,mount});
 if(typeof module==='object'&&module.exports)module.exports=api;
 else{window.CutStudioVST3Envelope=api;document.addEventListener('DOMContentLoaded',mount,{once:true});}
})();
