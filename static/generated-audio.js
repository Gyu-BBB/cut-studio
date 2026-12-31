/* Original bounded diagnostic white-noise WAV source; no input media or playback. */
(function(root){
 'use strict';
 const RATE=48000,SECONDS=Object.freeze([1,2,5]),MAX_SEED=0xffffffff,MAX_BYTES=44+5*RATE*2,prepared=new WeakMap();
 function request(value){
  if(!value||Array.isArray(value)||typeof value!=='object'||Object.keys(value).sort().join(',')!=='seconds,seed'||
     !SECONDS.includes(value.seconds)||!Number.isInteger(value.seed)||value.seed<0||value.seed>MAX_SEED)throw Error('INVALID_GENERATED_AUDIO');
  return Object.freeze({seconds:value.seconds,seed:value.seed,sampleRate:RATE,channels:1,sampleCount:value.seconds*RATE,
   name:'white-noise-'+value.seconds+'s-seed'+value.seed+'.wav'});
 }
 function seedText(value){
  if(typeof value!=='string'||!/^(0|[1-9][0-9]{0,9})$/.test(value))throw Error('INVALID_GENERATED_AUDIO');
  const n=Number(value);if(n>MAX_SEED)throw Error('INVALID_GENERATED_AUDIO');return n;
 }
 function generate(value){
  const plan=request(value),bytes=new Uint8Array(44+2*plan.sampleCount),view=new DataView(bytes.buffer);
  if(bytes.length>MAX_BYTES)throw Error('INVALID_GENERATED_AUDIO');
  const ascii=(at,text)=>{for(let i=0;i<text.length;i++)bytes[at+i]=text.charCodeAt(i);};
  ascii(0,'RIFF');view.setUint32(4,bytes.length-8,true);ascii(8,'WAVE');ascii(12,'fmt ');view.setUint32(16,16,true);
  view.setUint16(20,1,true);view.setUint16(22,1,true);view.setUint32(24,RATE,true);view.setUint32(28,RATE*2,true);
  view.setUint16(32,2,true);view.setUint16(34,16,true);ascii(36,'data');view.setUint32(40,plan.sampleCount*2,true);
  // Fixed LCG, unsigned 32-bit arithmetic, upper 12 bits centered around zero.
  // -2048..2047 PCM (~-24 dBFS peak), intentionally diagnostic, not a song.
  let state=plan.seed;
  for(let i=0;i<plan.sampleCount;i++){state=(Math.imul(state,1664525)+1013904223)>>>0;view.setInt16(44+2*i,(state>>>20)-2048,true);}
  const result=Object.freeze({plan,bytes});prepared.set(result,bytes.slice());return result;
 }
 function claim(generated){
  const captured=prepared.get(generated);if(!captured)return null;prepared.delete(generated);
  if(generated.bytes.length!==captured.length||captured.some((b,i)=>b!==generated.bytes[i]))return null;
  return {plan:generated.plan,bytes:captured};
 }
 const words={
  ko:{open:'화이트노이즈 생성',title:'진단용 화이트노이즈 WAV',duration:'길이 (초)',seed:'재현 시드 (0~4294967295)',hint:'48 kHz 모노 16비트 PCM입니다. 같은 길이와 시드로 같은 파일을 생성해요. 최대 진폭 약 -24 dBFS. 자동으로 재생하지 않아요.',create:'확인 후 미디어에 추가',close:'닫기',confirm:'다음 진단용 WAV를 현재 미디어 목록에 등록할까요?',busy:'등록 중…',attached:'현재 미디어에 등록했어요.',stale:'프로젝트가 바뀌어 연결하지 않았어요. 등록이 끝났을 수 있습니다. 자동 재시도하지 않아요.',uncertain:'등록 결과를 확인하지 못했어요. 같은 등록을 자동으로 재시도하지 않아요.',refused:'길이·시드 또는 현재 프로젝트 상태를 확인하세요.'},
  en:{open:'Generate white noise',title:'Diagnostic white-noise WAV',duration:'Duration (seconds)',seed:'Reproducible seed (0–4294967295)',hint:'48 kHz mono 16-bit PCM. Same duration and seed produce the same file. Peak approximately -24 dBFS. No automatic playback.',create:'Confirm and add to media',close:'Close',confirm:'Register this diagnostic WAV in the current media bin?',busy:'Registering…',attached:'Registered in the current media bin.',stale:'Project changed; not attached. Registration may have completed. No automatic retry.',uncertain:'Could not confirm registration. No automatic retry.',refused:'Check duration, seed or current project state.'}
 };
 function mount({getContext,create}){
  const open=document.getElementById('generated-audio-open');if(!open||document.getElementById('generated-audio-dialog'))return;
  const make=(tag,id,parent)=>{const n=document.createElement(tag);if(id)n.id=id;parent?.append(n);return n;};
  const dialog=make('dialog','generated-audio-dialog',document.body),head=make('header',null,dialog);head.className='modal-head';
  const title=make('h2','generated-audio-heading',head),close=make('button',null,head);dialog.setAttribute('aria-labelledby',title.id);
  const panel=make('section',null,dialog),hint=make('p',null,panel);
  function field(id,tag){const label=make('label',null,panel),caption=make('span',null,label),control=make(tag,'generated-audio-'+id,label);return {caption,control};}
  const duration=field('duration','select'),seed=field('seed','input'),go=make('button','generated-audio-create',panel),status=make('p','generated-audio-status',panel);
  seed.control.type='text';seed.control.inputMode='numeric';seed.control.maxLength=10;seed.control.value='1';
  for(const v of SECONDS){const option=make('option',null,duration.control);option.value=option.textContent=String(v);}
  duration.control.value='2';go.type=close.type='button';status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  let pending=false,state='';const w=()=>words[document.documentElement.lang==='en'?'en':'ko'];
  function refresh(){const l=w();open.textContent=l.open;title.textContent=l.title;hint.textContent=l.hint;close.textContent=l.close;
   duration.caption.textContent=l.duration;seed.caption.textContent=l.seed;duration.control.disabled=seed.control.disabled=go.disabled=close.disabled=pending;
   go.textContent=l.create;status.textContent=state?l[state]:'';}
  for(const control of [duration.control,seed.control])control.addEventListener('input',()=>{state='';refresh();});
  open.addEventListener('click',()=>{if(!pending&&!dialog.open){state='';refresh();dialog.showModal();}});
  close.addEventListener('click',()=>{if(!pending)dialog.close();});
  dialog.addEventListener('cancel',e=>{if(pending)e.preventDefault();});
  go.addEventListener('click',async()=>{
   if(pending||!dialog.open)return;const context=getContext();if(!context){state='refused';refresh();return;}
   let value,plan;try{if(!['1','2','5'].includes(duration.control.value))throw Error('INVALID_GENERATED_AUDIO');
    value={seconds:Number(duration.control.value),seed:seedText(seed.control.value)};plan=request(value);}
   catch{state='refused';refresh();return;}
   if(!window.confirm(w().confirm+' '+plan.name))return;
   pending=true;state='busy';refresh();
   try{state=await create(context,generate(value));if(!['attached','stale','uncertain','refused'].includes(state))state='uncertain';}
   catch{state='uncertain';}finally{pending=false;refresh();}
  });
  window.addEventListener('cutstudio:language',refresh);refresh();
 }
 const api=Object.freeze({request,seedText,generate,claim,mount});if(typeof module==='object'&&module.exports)module.exports=api;if(root)root.CutStudioGeneratedAudio=api;
})(typeof window==='object'?window:null);
