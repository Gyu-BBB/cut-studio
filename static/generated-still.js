/* Fixed original RGB still-source generator. No user media or audio. */
(function(root){
 'use strict';
 const dimensions=['640x360','1280x720','720x720'],MAX_BYTES=3*1024*1024,prepared=new WeakMap();
 const palette=[[255,255,255],[255,255,0],[0,255,255],[0,255,0],[255,0,255],[255,0,0],[0,0,255]];
 const error=()=>{throw Error('INVALID_GENERATED_STILL');};
 function concat(parts){const n=parts.reduce((a,b)=>a+b.length,0),out=new Uint8Array(n);let at=0;for(const p of parts){out.set(p,at);at+=p.length;}return out;}
 const u32=n=>new Uint8Array([(n>>>24)&255,(n>>>16)&255,(n>>>8)&255,n&255]);
 const table=Uint32Array.from({length:256},(_,i)=>{let c=i;for(let k=0;k<8;k++)c=c&1?(c>>>1)^0xedb88320:c>>>1;return c>>>0;});
 function crc(data){let c=0xffffffff;for(const b of data)c=(c>>>8)^table[(c^b)&255];return (c^0xffffffff)>>>0;}
 function chunk(type,data){const payload=concat([Uint8Array.from(type,s=>s.charCodeAt(0)),data]);return concat([u32(data.length),payload,u32(crc(payload))]);}
 function storedZlib(raw){
  const parts=[new Uint8Array([0x78,0x01])];let a=1,b=0;
  for(const x of raw){a=(a+x)%65521;b=(b+a)%65521;}
  for(let at=0;at<raw.length;){const n=Math.min(65535,raw.length-at),last=at+n===raw.length,inv=(~n)&65535;
   parts.push(new Uint8Array([last?1:0,n&255,n>>>8,inv&255,inv>>>8]),raw.subarray(at,at+n));at+=n;}
  parts.push(u32((b*65536+a)>>>0));return concat(parts);
 }
 function request(value){
  if(!value||Array.isArray(value)||typeof value!=='object'||!['solid','bars'].includes(value.mode)||
     !dimensions.includes(value.dimensions)||Object.keys(value).sort().join(',')!==(value.mode==='solid'?'color,dimensions,mode':'dimensions,mode'))error();
  const [width,height]=value.dimensions.split('x').map(Number);
  if(value.mode==='solid'&&(typeof value.color!=='string'||!/^#[a-fA-F0-9]{6}$/.test(value.color)))error();
  const color=value.mode==='solid'?value.color.toUpperCase():null;
  return Object.freeze({mode:value.mode,width,height,color,name:(value.mode==='solid'?'solid-':'test-bars-')+value.dimensions+'.png'});
 }
 function generate(value){
  const plan=request(value),{width:w,height:h}=plan,stride=1+w*3,row=new Uint8Array(stride);
  const solid=plan.color?plan.color.slice(1).match(/../g).map(x=>parseInt(x,16)):null;
  for(let x=0;x<w;x++)row.set(solid??palette[Math.floor(x*palette.length/w)],1+x*3);
  const raw=new Uint8Array(stride*h);for(let y=0;y<h;y++)raw.set(row,y*stride);
  const ihdr=concat([u32(w),u32(h),new Uint8Array([8,2,0,0,0])]);
  const bytes=concat([new Uint8Array([137,80,78,71,13,10,26,10]),chunk('IHDR',ihdr),chunk('sRGB',new Uint8Array([0])),chunk('IDAT',storedZlib(raw)),chunk('IEND',new Uint8Array())]);
  if(bytes.length>MAX_BYTES)error();
  const generated=Object.freeze({plan,bytes});prepared.set(generated,bytes.slice());return generated;
 }
 // One claim of an actual locally generated object. Pin all bytes before
 // the async upload: neither a forged object nor mutated exposed bytes
 // can enter the generated-source registration path.
 function claim(generated){
  const captured=prepared.get(generated);if(!captured)return null;prepared.delete(generated);
  if(generated.bytes.length!==captured.length||captured.some((byte,i)=>byte!==generated.bytes[i]))return null;
  return {plan:generated.plan,bytes:captured};
 }
 const words={
 ko:{open:'생성 소스',title:'생성 PNG 미디어',mode:'종류',solid:'단색',bars:'7색 테스트 바',size:'크기',color:'단색 RGB',hint:'원본 사진·영상 없이 생성한 정지 PNG입니다. 표준 SMPTE 테스트 패턴이 아니며 소리는 없어요.',create:'확인 후 미디어에 추가',close:'닫기',confirm:'이 생성 PNG를 현재 프로젝트 미디어에 등록할까요?',busy:'등록 중…',attached:'현재 미디어에 등록했어요.',stale:'프로젝트가 바뀌어 연결하지 않았어요. 등록이 끝났을 수 있습니다. 자동 재시도하지 않아요.',uncertain:'등록 결과를 확인하지 못했어요. 같은 등록을 자동으로 재시도하지 않아요.',refused:'현재 프로젝트 상태에선 등록할 수 없어요.'},
 en:{open:'Generated source',title:'Generated PNG media',mode:'Type',solid:'Solid color',bars:'Seven diagnostic color bars',size:'Dimensions',color:'Solid RGB',hint:'An original still PNG, without source photos/video or audio. Not a standardized SMPTE test pattern.',create:'Confirm and add to media',close:'Close',confirm:'Register this generated PNG in the current project media bin?',busy:'Registering…',attached:'Registered in the current media bin.',stale:'Project changed; not attached. Registration may have completed. No automatic retry.',uncertain:'Could not confirm registration. No automatic retry.',refused:'Registration unavailable in the current project state.'}};
 function mount({getContext,create}){
  const open=document.getElementById('generated-still-open');if(!open||document.getElementById('generated-still-dialog'))return;
  const make=(tag,id,parent)=>{const n=document.createElement(tag);if(id)n.id=id;parent?.append(n);return n;};
  const dialog=make('dialog','generated-still-dialog',document.body),head=make('header',null,dialog);head.className='modal-head';
  const title=make('h2','generated-still-heading',head),close=make('button',null,head);
  dialog.setAttribute('aria-labelledby',title.id);
  const panel=make('section',null,dialog),hint=make('p',null,panel);
  function field(id){const label=make('label',null,panel),caption=make('span',null,label),control=make(id==='color'?'input':'select','generated-still-'+id,label);return {caption,control};}
  const mode=field('mode'),size=field('dimensions'),color=field('color'),go=make('button','generated-still-create',panel),status=make('p','generated-still-status',panel);
  color.control.type='color';color.control.value='#336699';go.type=close.type='button';status.setAttribute('role','status');status.setAttribute('aria-live','polite');
  for(const v of ['solid','bars']){const o=make('option',null,mode.control);o.value=v;}
  for(const v of dimensions){const o=make('option',null,size.control);o.value=o.textContent=v;}
  mode.control.value='solid';size.control.value='640x360';let pending=false,state='';
  const w=()=>words[document.documentElement.lang==='en'?'en':'ko'];
  function refresh(){const l=w();open.textContent=l.open;title.textContent=l.title;hint.textContent=l.hint;close.textContent=l.close;
   mode.caption.textContent=l.mode;size.caption.textContent=l.size;color.caption.textContent=l.color;
   for(const o of mode.control.options)o.textContent=l[o.value];
   mode.control.disabled=size.control.disabled=go.disabled=close.disabled=pending;
   color.control.disabled=pending||mode.control.value!=='solid';go.textContent=l.create;status.textContent=state?l[state]:'';
  }
  for(const control of [mode.control,size.control,color.control])control.addEventListener('change',()=>{state='';refresh();});
  open.addEventListener('click',()=>{if(!pending&&!dialog.open){state='';refresh();dialog.showModal();}});
  close.addEventListener('click',()=>{if(!pending)dialog.close();});
  dialog.addEventListener('cancel',e=>{if(pending)e.preventDefault();});
  go.addEventListener('click',async()=>{
   if(pending||!dialog.open)return;const context=getContext();if(!context){state='refused';refresh();return;}
   const value={mode:mode.control.value,dimensions:size.control.value,...(mode.control.value==='solid'?{color:color.control.value}:{})};
   let plan;try{plan=request(value);}catch{state='refused';refresh();return;}
   if(!window.confirm(w().confirm+' '+plan.name+(plan.color?' · '+plan.color:'')))return;
   pending=true;state='busy';refresh();
   try{state=await create(context,generate(value));if(!['attached','stale','uncertain','refused'].includes(state))state='uncertain';}
   catch{state='uncertain';}finally{pending=false;refresh();}
  });
  window.addEventListener('cutstudio:language',refresh);refresh();
 }
 const api=Object.freeze({request,generate,claim,mount});if(typeof module==='object'&&module.exports)module.exports=api;if(root)root.CutStudioGeneratedStill=api;
})(typeof window==='object'?window:null);
