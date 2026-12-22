/* Read-only, bounded Photoshop v6.2 bitmap brush subset. */
(() => {
'use strict';
const MAX_FILE=2*1024*1024, MAX_TIP=128, MAX_PRESETS=256, MAX_NATIVE_TIP_BYTES=256000;
const fail=()=>{throw Error('UNSUPPORTED_ABR');};
const between=(v,a,b)=>Number.isFinite(v)&&v>=a&&v<=b;
const clean=s=>s.replace(/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/g,'').trim().slice(0,96);
class Reader{
 constructor(b){this.b=b;this.d=new DataView(b.buffer,b.byteOffset,b.byteLength);this.i=0;this.items=0;}
 take(n){const from=this.i;if(!Number.isSafeInteger(n)||n<0||n>this.b.length-from)fail();this.i+=n;return this.b.subarray(from,this.i);}
 num(n,fn){const from=this.i;this.take(n);return this.d[fn](from);}
 end(){return this.i===this.b.length;}
 u8(){return this.num(1,'getUint8');}
 u16(){return this.num(2,'getUint16');}
 u32(){return this.num(4,'getUint32');}
 i32(){return this.num(4,'getInt32');}
 d64(){const n=this.num(8,'getFloat64');if(!Number.isFinite(n))fail();return n;}
 tag(n){if(n>128)fail();return String.fromCharCode(...this.take(n));}
 id(){return this.tag(this.u32()||4);}
 txt(){const n=this.u32();if(n>256)fail();return clean(new TextDecoder('utf-16be').decode(this.take(n*2)));}
 value(t,depth){
  if(depth>8||++this.items>20000)fail();
  if(t==='Objc')return this.desc(depth);
  if(t==='VlLs'){const n=this.u32();if(n>MAX_PRESETS)fail();return Array.from({length:n},()=>this.value(this.tag(4),depth+1));}
  if(t==='TEXT')return this.txt();
  if(t==='UntF')return {unit:this.tag(4),n:this.d64()};
  if(t==='enum')return {of:this.id(),value:this.id()};
  if(t==='long')return this.i32();
  if(t==='bool'){const v=this.u8();if(v>1)fail();return v===1;}
  if(t==='doub')return this.d64();
  if(t==='tdta'){const n=this.u32();if(n>65536)fail();this.take(n);return null;}
  fail();
 }
 desc(d){
  this.txt();const cls=this.id(),n=this.u32(),v=new Map();
  if(n>100)fail();
  for(let i=0;i<n;i++){
   const key=this.id();if(v.has(key))fail();
   v.set(key,this.value(this.tag(4),d+1));
  }
  return {cls,v};
 }
}
function zeros(r){
 const remains=r.b.length-r.i;
 if(remains>8||r.take(remains).some(Boolean))fail();
}
function decode(bitmap){
 const {h,w,compression,data}=bitmap, r=new Reader(data), img=new Uint8Array(w*h);
 if(compression===0){img.set(r.take(img.length));zeros(r);return img;}
 const length=Array.from({length:h},()=>r.u16());
 for(let y=0;y<h;y++){
  const row=new Reader(r.take(length[y]));let x=0;
  while(!row.end()){
   const k=row.u8();if(k===128)continue;
   const n=k<=127?k+1:257-k;if(x+n>w)fail();
   if(k<=127)img.set(row.take(n),y*w+x);else img.fill(row.u8(),y*w+x,y*w+x+n);
   x+=n;
  }
  if(x!==w)fail();
 }
 zeros(r);
 return img;
}
function sampled(block){
 const rows=new Reader(block),out=new Map();let count=0;
 while(!rows.end()){
  const size=rows.u32(),r=new Reader(rows.take(size));rows.take((4-size%4)%4);
  if(++count>MAX_PRESETS)fail();
  const id=r.tag(r.u8());r.take(264);
  const top=r.i32(),left=r.i32(),h=r.i32()-top,w=r.i32()-left,depth=r.u16(),compression=r.u8();
  if(!/^[0-9a-f-]{36}$/i.test(id)||out.has(id))fail();
  if(depth!==8||!between(h,1,MAX_TIP)||!between(w,1,MAX_TIP)||![0,1].includes(compression))continue;
  out.set(id,{width:w,height:h,w,h,compression,data:r.take(r.b.length-r.i)});
 }
 return out;
}
const disabledFlags=new Set(['useTipDynamics','useScatter','useTexture','usePaintDynamics','useColorDynamics','Wtdg','Nose','Rpt ','useBrushSize','useBrushPose']);
function supports(preset){
 if(preset?.cls!=='brushPreset')return null;
 const row=preset.v, tip=row.get('Brsh');
 if(tip?.cls!=='sampledBrush'||tip.v.size>10)return null;
 for(const [key,v] of row){
  if(key==='Nm  '||key==='Brsh')continue;
  if(disabledFlags.has(key)){if(v!==false)return null;continue;}
  if(key==='dualBrush'||key==='brushGroup'){
   const flag=key==='dualBrush'?'useDualBrush':'useBrushGroup';
   if(v?.cls!==key||v.v.size!==1||v.v.get(flag)!==false)return null;
   continue;
  }
  return null; // no silent inheritance of tool/dynamics/pose data
 }
 const a=tip.v, fields=['Dmtr','Angl','Rndn','Nm  ','Spcn','Intr','flipX','flipY','sampledData'];
 if([...a.keys()].some(k=>!fields.includes(k)))return null;
 const unit=(key,u,min,max)=>{const v=a.get(key);return v?.unit===u&&between(v.n,min,max)?v.n:null;};
 const diameter=unit('Dmtr','#Pxl',2,180),spacing=unit('Spcn','#Prc',5,100);
 if(!Number.isInteger(diameter)||!Number.isInteger(spacing)||diameter*spacing<150||unit('Angl','#Ang',0,0)!==0||
    unit('Rndn','#Prc',100,100)!==100||a.get('Intr')!==true||a.get('flipX')!==false||a.get('flipY')!==false)return null;
 const sample=a.get('sampledData');
 if(typeof sample!=='string')return null;
 return {name:row.get('Nm  ')||a.get('Nm  ')||'Bitmap brush',sample,spacing,diameter};
}
function parse(data){
 if(!(data instanceof Uint8Array)||data.length>MAX_FILE)fail();
 const f=new Reader(data),blocks=new Map();
 if(f.u16()!==6||f.u16()!==2)fail();
 while(!f.end()){
  if(f.b.length-f.i<=3){if(f.take(f.b.length-f.i).some(Boolean))fail();break;}
  if(f.tag(4)!=='8BIM')fail();
  const key=f.tag(4), size=f.u32();
  if(blocks.has(key)||!['samp','desc','patt','phry'].includes(key)||blocks.size>=4)fail();
  blocks.set(key,f.take(size));
 }
 if(!blocks.has('samp')||!blocks.has('desc')||blocks.get('patt')?.length)fail();
 const samples=sampled(blocks.get('samp')), desc=new Reader(blocks.get('desc'));
 if(desc.u32()!==16)fail();
 const root=desc.desc(0);
 if(!desc.end()||root.cls!=='null'||root.v.size!==1||!Array.isArray(root.v.get('Brsh')))fail();
 const rows=root.v.get('Brsh'), list=[];
 for(const row of rows){
  const p=supports(row);
  if(p&&samples.has(p.sample))list.push({...p,bitmap:samples.get(p.sample)});
 }
 return {list,skipped:rows.length-list.length};
}
function select(row){
 const alpha=decode(row.bitmap);
 return {name:row.name,spacing:row.spacing,diameter:row.diameter,
   bitmap:{width:row.bitmap.w,height:row.bitmap.h,alpha:btoa(String.fromCharCode(...alpha))}};
}
window.CutStudioABR=Object.freeze({parse,select,MAX_FILE,MAX_NATIVE_TIP_BYTES});
})();
