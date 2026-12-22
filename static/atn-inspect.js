/* Inert, bounded Photoshop ATN v16 action set inspection. Translate only explicit safe image filter recipes; no Photoshop action dispatch. */
(() => {
'use strict';
const MAX_FILE=512*1024,MAX_ACTIONS=64,MAX_STEPS=2048;
const tidy=s=>s.replace(/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/g,'').trim();
class Reader{
 constructor(array){this.b=array;this.v=new DataView(array.buffer,array.byteOffset,array.byteLength);this.p=0;this.nodes=0;}
 fail(code){throw Object.assign(new Error(code),{at:this.p});}
 take(n){
  if(!Number.isSafeInteger(n)||n<0||n>this.b.length-this.p)this.fail('TRUNCATED');
  const p=this.p;this.p+=n;return this.b.subarray(p,this.p);
 }
 num(n,f){const p=this.p;this.take(n);return this.v[f](p);}
 u32(){return this.num(4,'getUint32');}
 i32(){return this.num(4,'getInt32');}
 tag(n){return String.fromCharCode(...this.take(n));}
 flag(){
  const x=this.take(1)[0];if(x>1)this.fail('ENCODING');return x===1;
 }
 count(limit){
  const n=this.u32();if(n>limit)this.fail('LIMIT');return n;
 }
 unicode(){
  const n=this.count(4096);return tidy(new TextDecoder('utf-16be').decode(this.take(n*2))).slice(0,240);
 }
 ascii(limit,zero=0){
  const n=this.count(limit)||zero;return tidy(this.tag(n)).slice(0,240);
 }
 id(){return this.tag(this.count(128)||4);}
 cls(){this.unicode();return this.id();}
 node(d){
  if(d>10||++this.nodes>20000)this.fail('LIMIT');
 }
 desc(d,event=null){
  this.node(d);const cls=this.cls();
  const n=this.count(256);
  const key=event==='blur'?'Rds ':event==='posterize'?'Lvls':null;
  let val=null;
  for(let i=0;i<n;i++){
   const id=this.id(),type=this.tag(4);
   if(d===0&&cls==='null'&&n===1&&id===key&&event==='blur'&&type==='UntF'){
    this.node(d+1);const unit=this.tag(4), number=this.num(8,'getFloat64');
    if(unit==='#Pxl')val=number;
   }else if(d===0&&cls==='null'&&n===1&&id===key&&event==='blur'&&type==='doub'){
    this.node(d+1);val=this.num(8,'getFloat64');
   }else if(d===0&&cls==='null'&&n===1&&id===key&&event==='posterize'&&type==='long'){
    this.node(d+1);val=this.i32();
   }else this.value(type,d+1);
  }
  if(d===0&&cls==='null'&&n===0&&event==='gray')return true;
  return val;
 }
 reference(d){
  const n=this.count(128);
  for(let i=0;i<n;i++){
   this.node(d);
   const t=this.tag(4);
   if(!['prop','Clss','Enmr','rele','Idnt','indx','name'].includes(t))this.fail('TYPE');
   this.cls();
   if(t==='prop')this.id();
   if(t==='Enmr'){this.id();this.id();}
   if(['rele','Idnt','indx'].includes(t))this.take(4);
   if(t==='name')this.unicode();
  }
 }
 value(t,d){
  this.node(d);
  if(t==='Objc'||t==='GlbO')return this.desc(d);
  if(t==='obj ')return this.reference(d);
  if(t==='VlLs'){
   const n=this.count(512);
   for(let i=0;i<n;i++)this.value(this.tag(4),d+1);
   return;
  }
  if(t==='TEXT')return void this.unicode();
  if(t==='enum'){this.id();this.id();return;}
  if(t==='type'||t==='GlbC')return this.cls();
  if(t==='doub'||t==='comp')return void this.take(8);
  if(t==='UntF')return void this.take(12);
  if(t==='long')return void this.take(4);
  if(t==='bool')return void this.flag();
  // File aliases and opaque descriptors are skipped, never surfaced or resolved.
  if(t==='alis'||t==='tdta')return void this.take(this.count(MAX_FILE));
  this.fail('TYPE');
 }
}
const eventId=id=>['Dstt','desaturate'].includes(id)?'gray':
 ['GsnB','gaussianBlur'].includes(id)?'blur':['Pstr','posterization'].includes(id)?'posterize':null;
function nativeEffect(event,marker,val){
 if(event==='gray'&&(marker===0||val===true))return {type:'photoGray',enabled:true};
 if(event==='blur'&&typeof val==='number'&&val>=.1&&val<=24)
  return {type:'gaussianBlur',enabled:true,x:val,y:val};
 if(event==='posterize'&&Number.isInteger(val)&&val>=2&&val<=32)return {type:'posterize',enabled:true,levels:val};
 return null;
}
function parse(array){
 if(!(array instanceof Uint8Array)||array.byteLength>MAX_FILE)throw Object.assign(Error('LIMIT'),{at:0});
 const r=new Reader(array),v=r.u32();
 if(v!==16)r.fail('VERSION');
 const setName=r.unicode();r.flag();
 const count=r.count(MAX_ACTIONS), actions=[];let max=MAX_STEPS;
 for(let i=0;i<count;i++){
  r.take(2);r.flag();r.flag();r.take(2);
  const name=r.unicode();r.flag();
  const n=r.count(max),steps=[],effects=[];max-=n;
  for(let j=0;j<n;j++){
   r.flag();const enabled=r.flag(),dialog=r.flag(),dialogOptions=r.take(1)[0];
   const token=r.tag(4);
   let raw;
   if(token==='long')raw=r.tag(4);
   else if(token==='TEXT')raw=r.tag(r.count(256));
   else r.fail('ENCODING');
   const label=r.ascii(4096), event=eventId(raw);
   const mark=r.i32();
   const val=mark===-1?r.desc(0,event):null;
   if(mark!==-1&&mark!==0)r.fail('ENCODING');
   if(n<=3&&enabled&&!dialog&&dialogOptions===0){
    const effect=nativeEffect(event,mark,val);
    if(effect)effects.push(effect);
   }
   steps.push({id:tidy(raw).slice(0,240),label,enabled,dialog,descriptor:mark===-1});
  }
  actions.push({name,steps,plan:n>0&&effects.length===n?effects:null});
 }
 if(r.p!==array.length)r.fail('TRAILING');
 return {version:v,setName,actions};
}
const $=s=>document.getElementById('atn-'+s);
function mount({get,preview,apply}={}){
 const panel=$('dialog'),file=$('file'),state=$('status'),result=$('report');
 if(!panel)return;
 const msg=(ko,en)=>document.documentElement.lang.startsWith('en')?en:ko;
 const node=(tag,content)=>{const el=document.createElement(tag);if(content)el.textContent=content;return el;};
 const note=(code)=>({
   VERSION:msg('Photoshop ATN v16만 볼 수 있어요.','Only Photoshop ATN v16 can be inspected.'),
   TYPE:msg('지원하지 않는 데이터 유형이에요.','Unsupported descriptor data type.'),
   LIMIT:msg('파일 또는 항목이 읽기 한도를 넘었어요.','The file or record count exceeds the inspection limit.'),
 }[code]??msg('ATN 파일 형식이 잘못됐거나 일부 데이터가 없어요.','The ATN is malformed, incomplete, or contains extra data.'));
 let generation=0;
 $('open').addEventListener('click',()=>{
  if(panel.open)return;
  generation++;file.value='';state.textContent='';result.replaceChildren();panel.showModal();
 });
 $('close').addEventListener('click',()=>panel.close());
 panel.addEventListener('close',()=>{generation++;file.value='';state.textContent='';result.replaceChildren();});
 file.addEventListener('change',async()=>{
  const input=file.files[0],ticket=++generation;
  result.replaceChildren();state.textContent='';
  if(!input)return;
  try{
   if(!/\.atn$/i.test(input.name))throw Object.assign(Error('VERSION'),{at:0});
   if(input.size>MAX_FILE)throw Object.assign(Error('LIMIT'),{at:0});
   const info=parse(new Uint8Array(await input.arrayBuffer()));
   if(ticket!==generation||!panel.open)return;
   const target=get?.();
   const n=info.actions.reduce((n,a)=>n+a.steps.length,0);
   state.textContent=msg('읽기 전용 검사: 액션 '+info.actions.length+'개, 단계 '+n+'개. 읽기만 했어요.','Read-only inspection: '+info.actions.length+' actions, '+n+' steps. Nothing has been applied.');
   result.append(node('h3',info.setName||msg('이름 없는 액션 세트','Unnamed action set')));
   const groups=node('ol');result.append(groups);
   for(const action of info.actions){
    const item=node('li'), section=node('details');
    section.append(node('summary',(action.name||msg('이름 없는 액션','Unnamed action'))+' ('+action.steps.length+')'));
    const steps=node('ol');
    for(const step of action.steps){
     const detail=[step.id,step.enabled?msg('활성','enabled'):msg('사용 안 함','disabled')];
     if(step.dialog)detail.push(msg('대화 상자','dialog'));
     if(step.descriptor)detail.push(msg('매개변수 있음','has parameters'));
     steps.append(node('li',(step.label||step.id||msg('이름 없는 단계','Unnamed step'))+' ['+detail.join(' · ')+']'));
    }
    section.append(steps);
    if(action.plan&&target&&target.count+action.plan.length<=8){
     const labels=action.plan.map(f=>f.type==='photoGray'?msg('흑백','Black and white'):
        f.type==='posterize'?msg('포스터화 '+f.levels+'단계','Posterize '+f.levels+' levels'):
        msg('가우시안 블러 '+f.x+' px','Gaussian blur '+f.x+' px'));
     const label=msg('컷 스튜디오 효과로 변환 (Photoshop과 동일한 픽셀을 보장하지 않아요).',
        'Convert to Cut Studio effects (not a Photoshop pixel-parity guarantee).');
     const before=node('button',msg('원본 이미지 효과 미리 보기','Preview image effects'));
     before.type='button';before.dataset.atnPreview='true';
     const commit=node('button',msg('세부 설정을 클립에 추가','Append translated effects'));
     commit.type='button';commit.dataset.atnApply='true';
     const media=node('div'),detail=node('p',labels.join(' → '));
     const current=()=>ticket===generation&&panel.open;
     before.addEventListener('click',async()=>{
      before.disabled=true;media.replaceChildren();
      try{
       const canvases=await preview?.(target,action.plan);
       if(current()){
        if(!canvases)throw Error();
        media.append(node('p',msg('효과 전 / 후 (클립 원본 기준)','Before / after (clip source only)')),...canvases);
       }
      }catch{if(current())media.textContent=msg('이미지 미리 보기를 만들 수 없어요.','Could not generate an image preview.');}
      finally{before.disabled=false;}
     });
     commit.addEventListener('click',()=>{
      if(!current()||!confirm(label+'\n'+labels.join(' → ')))return;
      if(apply?.(target,action.plan)){panel.close();}
      else state.textContent=msg('선택 또는 프로젝트가 바뀌어 적용하지 않았어요.','Selection or project changed. Nothing was applied.');
     });
     section.append(node('p',label),detail,before,commit,media);
    }
    item.append(section);groups.append(item);
   }
  }catch(e){
   if(ticket===generation&&panel.open)state.textContent=note(e.message)+(Number.isInteger(e.at)?' ('+msg('바이트 ','byte ')+e.at+')':'');
  }
 });
}
window.CutStudioATN=Object.freeze({parse,mount});
})();
