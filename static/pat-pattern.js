/* Bounded Adobe 8BPT RGB8 pattern reader. Imported bytes are data only. */
(() => {
'use strict';
const MAX_FILE=4*1024*1024, MAX_SIDE=512, MAX_RASTER=1920, MAX_REPEAT=16, MAX_SCALE=8;
const bad=()=>{throw Error('INVALID_PAT');};
const bounds=(x,a,b)=>Number.isInteger(x)&&x>=a&&x<=b;
class Reader {
 constructor(bytes){this.bytes=bytes;this.view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);this.at=0;}
 take(n){if(!bounds(n,0,this.bytes.length-this.at))bad();const b=this.bytes.subarray(this.at,this.at+n);this.at+=n;return b;}
 u8(){return this.take(1)[0];}
 u16(){const p=this.at;this.take(2);return this.view.getUint16(p);}
 u32(){const p=this.at;this.take(4);return this.view.getUint32(p);}
 end(){return this.at===this.bytes.length;}
 tag(s){return s.split('').every(x=>this.u8()===x.charCodeAt(0));}
}
function rect(r,w,h){if(r.u32()!==0||r.u32()!==0||r.u32()!==h||r.u32()!==w)bad();}
function unpack(src,w,h) {
 const table=Array.from({length:h},()=>src.u16()),out=new Uint8Array(w*h);
 for(let y=0;y<h;y++){
  const row=new Reader(src.take(table[y]));let x=0;
  while(!row.end()){
   const n=row.u8();
   if(n===128)continue;
   const size=n<=127?n+1:257-n;
   if(x+size>w)bad();
   if(n<=127)out.set(row.take(size),y*w+x);
   else out.fill(row.u8(),y*w+x,y*w+x+size);
   x+=size;
  }
  if(x!==w)bad();
 }
 if(!src.end())bad();
 return out;
}
function parse(bytes){
 if(!(bytes instanceof Uint8Array)||bytes.length>MAX_FILE)bad();
 const f=new Reader(bytes);
 if(!f.tag('8BPT')||f.u16()!==1||f.u32()!==1||f.u32()!==1||f.u32()!==3)bad();
 const height=f.u16(),width=f.u16();
 if(!bounds(width,1,MAX_SIDE)||!bounds(height,1,MAX_SIDE))bad();
 const nameUnits=f.u32();if(!bounds(nameUnits,0,256))bad();
 const name=new TextDecoder('utf-16be').decode(f.take(2*nameUnits)).replace(/[\u0000-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/g,'').trim();
 f.take(f.u8()); // Pascal identifier: not a path, never opened or persisted.
 if(f.u32()!==3)bad();
 const list=new Reader(f.take(f.u32()));
 rect(list,width,height);
 const count=list.u32();if(!bounds(count,3,32))bad();
 const planes=[];
 for(let i=0;i<count+2;i++){
  const written=list.u32();if(written===0){if(i<3)bad();continue;}
  if(written!==1||i>=3&&(i!==3&&i!==count+1||planes.length!==3))bad();
  const p=new Reader(list.take(list.u32()));
  if(p.u32()!==8)bad();rect(p,width,height);if(p.u16()!==8)bad();
  const compression=p.u8();
  if(compression!==0&&compression!==1)bad();
  const plane=compression===0?p.take(width*height):unpack(p,width,height);
  if(!p.end())bad();
  planes.push(plane);
 }
 if(!list.end()||planes.length<3)bad();
 // Optional pattern catalog hierarchy trailer. Treat as opaque and never traverse it.
 if(!f.end()){
   if(!f.tag('8BIMphry'))bad();const n=f.u32();if(n>65536)bad();f.take(n);
   if(!f.end())bad();
 }
 const rgba=new Uint8ClampedArray(width*height*4);
 for(let i=0;i<width*height;i++){rgba.set([planes[0][i],planes[1][i],planes[2][i],planes[3]?.[i]??255],4*i);}
 return {width,height,name,rgba};
}
function paint(canvas,pattern,scale,nx,ny){
 if(!bounds(scale,1,MAX_SCALE)||!bounds(nx,1,MAX_REPEAT)||!bounds(ny,1,MAX_REPEAT))bad();
 const w=pattern.width*scale*nx,h=pattern.height*scale*ny;
 if(w>MAX_RASTER||h>MAX_RASTER)bad();
 const cell=document.createElement('canvas');cell.width=pattern.width;cell.height=pattern.height;
 cell.getContext('2d').putImageData(new ImageData(pattern.rgba,pattern.width,pattern.height),0,0);
 canvas.width=w;canvas.height=h;
 const ctx=canvas.getContext('2d');ctx.imageSmoothingEnabled=false;
 const sw=pattern.width*scale,sh=pattern.height*scale;
 for(let y=0;y<ny;y++)for(let x=0;x<nx;x++)ctx.drawImage(cell,x*sw,y*sh,sw,sh);
}
function mount({get,commit,notify}) {
 const $=id=>document.getElementById('pat-'+id), dialog=$('dialog'), open=$('open'), format=$('file'), preview=$('preview');
 const msg=(a,b)=>document.documentElement.lang.startsWith('en')?b:a;
 const error=()=>msg('단일 RGB 8비트 Photoshop PAT(원본 또는 PackBits)만 지원해요. 파일 형식, 압축, 채널과 타일 크기를 확인하세요.','Only single RGB 8-bit Photoshop PAT files (raw or PackBits) are supported. Check the format, compression, channels and tile size.');
 let context=null, pattern=null, generation=0, busy=false;
 const redraw=()=>{
  $('save').disabled=true;preview.hidden=true;
  if(!pattern)return;
  try{
   paint(preview,pattern,$('scale').valueAsNumber,$('x').valueAsNumber,$('y').valueAsNumber);
   $('status').textContent=(pattern.name?pattern.name+' · ':'')+pattern.width+' × '+pattern.height+' → '+preview.width+' × '+preview.height;
   preview.hidden=false;$('save').disabled=busy;
  }catch{
   $('status').textContent=msg('크기는 정수이며, 최종 가로·세로는 1920px 이하여야 해요.','Use integer values and keep each final dimension at or below 1920 px.');
  }
 };
 open.addEventListener('click',()=>{
  if(dialog.open)return;
  context=get();if(!context)return;
  generation++;pattern=null;format.value='';$('status').textContent='';$('preview').hidden=true;$('save').disabled=true;
  $('scale').value='1';$('x').value=$('y').value='3';dialog.showModal();
 });
 $('close').addEventListener('click',()=>{if(!busy)dialog.close();});
 dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
 dialog.addEventListener('close',()=>{generation++;format.value='';pattern=null;});
 format.addEventListener('change',async()=>{
  const file=format.files[0],current=++generation;
  pattern=null;preview.hidden=true;$('save').disabled=true;$('status').textContent='';
  if(!file)return;
  try {
   if(!/\.pat$/i.test(file.name)||file.size>MAX_FILE)bad();
   const parsed=parse(new Uint8Array(await file.arrayBuffer()));
   if(!dialog.open||current!==generation)return;
   pattern=parsed;redraw();
  }catch{
   if(dialog.open&&current===generation)$('status').textContent=error();
  }
 });
 for(const key of ['scale','x','y'])$(key).addEventListener('input',redraw);
 $('form').addEventListener('submit',async ev=>{
  ev.preventDefault();if(busy||!pattern||$('save').disabled)return;
  busy=true;$('close').disabled=$('save').disabled=true;
  try{
   const raster=await new Promise(resolve=>preview.toBlob(resolve,'image/png'));
   if(!raster)throw Error(error());
   await commit(context,raster);dialog.close();notify(msg('패턴을 이미지 레이어로 추가했어요.','Added the pattern as an image layer.'));
  }catch(err){$('status').textContent=err.message;}
  finally{busy=false;$('close').disabled=false;$('save').disabled=!pattern;}
 });
}
window.CutStudioPatternImport=Object.freeze({parse,paint,mount});
})();
