/* Data-only Photoshop 8BGR v5 descriptor subset. No imported code, path or network operations. */
(() => {
'use strict';
const MAX_FILE=128*1024,END=4096,MAX_STOPS=16;
const check=(x,a,b)=>Number.isFinite(x)&&x>=a&&x<=b;
const invalid=()=>{throw Error('GRD_INVALID');};
const unsupported=()=>{throw Error('GRD_UNSUPPORTED');};
class Reader{
 constructor(b){if(!(b instanceof Uint8Array)||b.length>MAX_FILE)invalid();this.b=b;this.v=new DataView(b.buffer,b.byteOffset,b.byteLength);this.p=0;this.items=0;}
 at(n){if(!Number.isSafeInteger(n)||n<0||n>this.b.length-this.p)invalid();const ix=this.p;this.p+=n;return ix;}
 un(n){return this.b.subarray(this.at(n),this.p);}
 tag(n){return String.fromCharCode(...this.un(n));}
 u16(){return this.v.getUint16(this.at(2));}
 u32(){return this.v.getUint32(this.at(4));}
 i32(){return this.v.getInt32(this.at(4));}
 d64(){const n=this.v.getFloat64(this.at(8));if(!Number.isFinite(n))invalid();return n;}
 id(){const n=this.u32()||4;if(n>64)unsupported();return this.tag(n);}
 string(){const n=this.u32();if(n>256)unsupported();return new TextDecoder('utf-16be').decode(this.un(2*n)).replace(/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/g,'').trim();}
 budget(depth){
  if(depth>7||++this.items>700)unsupported();
 }
 desc(depth){
  this.budget(depth);this.string();const cls=this.id(),count=this.u32(),v=new Map();
  if(count>24)unsupported();
  for(let i=0;i<count;i++){
   const key=this.id();
   if(v.has(key))invalid();
   v.set(key,this.value(this.tag(4),depth+1));
  }
  return {cls,v};
 }
 value(type,d){
  this.budget(d);
  if(type==='Objc')return this.desc(d);
  if(type==='VlLs'){
   const n=this.u32();if(n>MAX_STOPS)unsupported();
   return Array.from({length:n},()=>this.value(this.tag(4),d+1));
  }
  if(type==='TEXT')return this.string();
  if(type==='long')return this.i32();
  if(type==='doub')return this.d64();
  if(type==='enum')return {of:this.id(),value:this.id()};
  if(type==='UntF')return {unit:this.tag(4),amount:this.d64()};
  unsupported();
 }
}
function keys(o,cls,expected) {
 if(o?.cls!==cls||o.v.size!==expected.length||!expected.every(k=>o.v.has(k)))unsupported();
 return k=>o.v.get(k);
}
const enumerated=(e,of,value)=>e?.of===of&&e.value===value;
function ordered(list){
 if(!Array.isArray(list)||list.length<2||list.length>MAX_STOPS||list[0].at!==0||list.at(-1).at!==END||
    list.some((s,i)=>i>0&&s.at<=list[i-1].at))unsupported();
 return list;
}
const loc=v=>{if(!Number.isInteger(v)||!check(v,0,END))unsupported();return v;};
const hex=channels=>'#'+channels.map(v=>Math.round(v).toString(16).padStart(2,'0')).join('');
function pack(data){
 const f=new Reader(data);
 if(f.tag(4)!=='8BGR'||f.u16()!==5||f.u32()!==16)unsupported();
 const src=keys(f.desc(0),'null',['GrdL'])('GrdL');
 if(f.p!==f.b.length||!Array.isArray(src)||src.length<1||src.length>16)unsupported();
 return src;
}
function entry(source){
 const grad=keys(keys(source,'Grdn',['Grad'])('Grad'),'Grdn',['Nm  ','GrdF','Intr','Clrs','Trns']);
 if(!enumerated(grad('GrdF'),'GrdF','CstS')||!check(grad('Intr'),0,END)||typeof grad('Nm  ')!=='string'||
    !Array.isArray(grad('Clrs'))||!Array.isArray(grad('Trns')))unsupported();
 const colors=ordered(grad('Clrs').map(stop=>{
  const row=keys(stop,'Clrt',['Type','Clr ','Lctn','Mdpn']);
  if(!enumerated(row('Type'),'Clry','UsrS')||!check(row('Mdpn'),0,100))unsupported();
  const rgb=keys(row('Clr '),'RGBC',['Rd  ','Grn ','Bl  ']);
  const v=['Rd  ','Grn ','Bl  '].map(rgb);
  if(!v.every(c=>check(c,0,255)))unsupported();
  return {at:loc(row('Lctn')),value:hex(v),midpoint:row('Mdpn')};
 }));
 const alphas=ordered(grad('Trns').map(stop=>{
  const row=keys(stop,'TrnS',['Opct','Lctn','Mdpn']),o=row('Opct');
  if(o?.unit!=='#Prc'||!check(o.amount,0,100)||!check(row('Mdpn'),0,100))unsupported();
  return {at:loc(row('Lctn')),value:o.amount,midpoint:row('Mdpn')};
 }));
 return {name:grad('Nm  ').slice(0,120),smoothness:grad('Intr'),colors,alphas};
}
function parse(data){
 const rows=pack(data);if(rows.length!==1)unsupported();
 return entry(rows[0]);
}
function inspect(data){
 return pack(data).map(source=>{
  try{
   const preset=entry(source);
   const smooth=preset.smoothness!==0;
   const midpoint=[...preset.colors,...preset.alphas].some(s=>s.midpoint!==50);
   return {name:preset.name,preset,smooth,midpoint,editable:!smooth&&!midpoint};
  }catch(error){
   if(error.message!=='GRD_UNSUPPORTED')throw error;
   const raw=source?.v?.get('Grad')?.v?.get('Nm  ');
   return {name:typeof raw==='string'?raw.slice(0,120):'',editable:false};
  }
 });
}
function toEditable(preset){
 if(preset.smoothness!==0||[...preset.colors,...preset.alphas].some(s=>s.midpoint!==50))throw Error('GRD_INTERPOLATION');
 return {name:preset.name,colors:preset.colors.map(({at,value})=>({at,value})),
    alphas:preset.alphas.map(({at,value})=>({at,value}))};
}
function validatePreset(preset){
 if(!preset||typeof preset.name!=='string'||preset.name.length>120)unsupported();
 if(preset.smoothness!==undefined&&preset.smoothness!==0)unsupported();
 for(const [list,isColor] of [[preset.colors,true],[preset.alphas,false]]){
  if(!Array.isArray(list)||list.some(x=>!x||typeof x!=='object'))unsupported();
  ordered(list);
  for(const row of list){
   loc(row.at);
   if(row.midpoint!==undefined&&row.midpoint!==50)unsupported();
   if(isColor?typeof row.value!=='string'||!/^#[\da-f]{6}$/i.test(row.value):!check(row.value,0,100))unsupported();
  }
 }
}
function encodeCollection(presets){
 if(!Array.isArray(presets)||presets.length<1||presets.length>16)unsupported();
 presets.forEach(validatePreset);
 const output=[];
 const n=(v,size)=>{const a=new ArrayBuffer(size),d=new DataView(a);if(size===2)d.setUint16(0,v);else d.setUint32(0,v);output.push(...new Uint8Array(a));};
 const text=(v)=>{for(const ch of v)output.push(ch.charCodeAt(0));};
 const id=(v)=>{n(v.length===4?0:v.length,4);text(v);};
 const string=(v)=>{n(v.length+1,4);for(let j=0;j<v.length;j++)n(v.charCodeAt(j),2);n(0,2);};
 const double=(v)=>{const a=new ArrayBuffer(8);new DataView(a).setFloat64(0,v);output.push(...new Uint8Array(a));};
 const field=(key,type,write)=>{id(key);text(type);write();};
 const object=(cls,fields)=>{string('');id(cls);n(fields.length,4);for(const f of fields)field(...f);};
 const list=(rows,write)=>{n(rows.length,4);for(const row of rows){text('Objc');write(row);}};
 const enumValue=(type,value)=>{id(type);id(value);};
 const location=at=>['Lctn','long',()=>n(at,4)],mid=['Mdpn','long',()=>n(50,4)];
 const writeColor=({at,value})=>object('Clrt',[
  ['Type','enum',()=>enumValue('Clry','UsrS')],location(at),mid,
  ['Clr ','Objc',()=>object('RGBC',['Rd  ','Grn ','Bl  '].map((key,i)=>[key,'doub',()=>double(parseInt(value.slice(1+2*i,3+2*i),16))]))]
 ]);
 const writeAlpha=({at,value})=>object('TrnS',[location(at),mid,['Opct','UntF',()=>{text('#Prc');double(value);}]]);
 const writeGradient=preset=>object('Grdn',[
  ['Nm  ','TEXT',()=>string(preset.name.replace(/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/g,'').trim())],['GrdF','enum',()=>enumValue('GrdF','CstS')],
  ['Intr','doub',()=>double(0)],['Clrs','VlLs',()=>list(preset.colors,writeColor)],
  ['Trns','VlLs',()=>list(preset.alphas,writeAlpha)]
 ]);
 text('8BGR');n(5,2);n(16,4);
 object('null',[['GrdL','VlLs',()=>list(presets,preset=>object('Grdn',[['Grad','Objc',()=>writeGradient(preset)]]))]]);
 const encoded=Uint8Array.from(output);
 // Do not emit a collection this reader cannot reopen within its byte/item/depth limits.
 if(pack(encoded).length!==presets.length)unsupported();
 return encoded;
}
const encode=preset=>encodeCollection([preset]);
function raster(canvas,g,angle,opacity){
 const w=canvas.width,h=canvas.height,ctx=canvas.getContext('2d'),img=ctx.createImageData(w,h),px=img.data;
 const channels=s=>[1,3,5].map(v=>parseInt(s.slice(v,v+2),16));
 const cs=g.colors.map(s=>({...s,value:channels(s.value)}));
 const as=g.alphas.map(s=>({...s,value:[s.value*2.55*opacity]}));
 const lut=new Uint8ClampedArray((END+1)*4);
 for(const [series,start] of [[cs,0],[as,3]]){
  let j=0;
  for(let i=0;i<=END;i++){
   while(j+1<series.length-1&&i>series[j+1].at)j++;
   const a=series[j],b=series[j+1],u=(i-a.at)/(b.at-a.at);
   for(let c=0;c<a.value.length;c++)lut[4*i+start+c]=Math.round(a.value[c]+(b.value[c]-a.value[c])*u+1e-9);
  }
 }
 const theta=angle*Math.PI/180, ca=Math.cos(theta),sa=Math.sin(theta);
 const span=Math.max(1,Math.abs(ca)*(w-1)+Math.abs(sa)*(h-1));
 for(let y=0;y<h;y++)for(let x=0;x<w;x++){
  const t=(ca*(x-(w-1)/2)+sa*(y-(h-1)/2))/span+.5;
  const from=4*Math.max(0,Math.min(END,Math.round(END*t))),i=4*(y*w+x);
  px[i]=lut[from];px[i+1]=lut[from+1];px[i+2]=lut[from+2];px[i+3]=lut[from+3];
 }
 ctx.putImageData(img,0,0);
}
window.CutStudioGRD=Object.freeze({parse,inspect,toEditable,encode,encodeCollection,raster,MAX_FILE});
})();
