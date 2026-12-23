'use strict';
(() => {
 const SCHEMA='cut-studio.mask-extent.v1',FIELDS=['x','y','width','height'];
 const TOL=1e-12;
 const idOk=id=>typeof id==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(id);
 const fields=(x,expected)=>x&&typeof x==='object'&&!Array.isArray(x)&&Object.keys(x).sort().join()===expected.slice().sort().join();
 const bounded=(v,a,b)=>typeof v==='number'&&Number.isFinite(v)&&v>=a&&v<=b;
 const validKey=k=>fields(k,['t',...FIELDS])&&Number.isInteger(k.t)&&
   bounded(k.x,0,1)&&bounded(k.y,0,1)&&bounded(k.width,.01,1)&&bounded(k.height,.01,1)&&
   k.x-k.width/2>=-TOL&&k.x+k.width/2<=1+TOL&&k.y-k.height/2>=-TOL&&k.y+k.height/2<=1+TOL;
 function validate(doc){
   return fields(doc,['schema','version','id','assetId','width','height','fps','sourceInFrame','durationFrames','shape','keys'])&&
     doc.schema===SCHEMA&&doc.version===1&&doc.fps===30&&idOk(doc.id)&&idOk(doc.assetId)&&
     [doc.width,doc.height].every((n,i)=>Number.isInteger(n)&&n%2===0&&bounded(n,16,i?360:640))&&
     Number.isInteger(doc.sourceInFrame)&&bounded(doc.sourceInFrame,0,119)&&
     Number.isInteger(doc.durationFrames)&&bounded(doc.durationFrames,2,60)&&doc.sourceInFrame+doc.durationFrames<=120&&
     ['rectangle','ellipse'].includes(doc.shape)&&Array.isArray(doc.keys)&&bounded(doc.keys.length,2,15)&&
     doc.keys.every((k,i)=>validKey(k)&&(!i||k.t>doc.keys[i-1].t))&&doc.keys[0].t===0&&doc.keys.at(-1).t===doc.durationFrames-1;
 }
 function sample(doc,frame){
   if(!validate(doc)||!Number.isInteger(frame)||!bounded(frame,0,doc.durationFrames-1))throw Error('INVALID_MASK_EXTENT');
   const exact=doc.keys.find(k=>k.t===frame);
   if(exact)return Object.fromEntries(FIELDS.map(k=>[k,exact[k]]));
   const i=doc.keys.findIndex(k=>k.t>frame),a=doc.keys[i-1],b=doc.keys[i],u=(frame-a.t)/(b.t-a.t);
   return Object.fromEntries(FIELDS.map(k=>[k,a[k]+u*(b[k]-a[k])]));
 }
 function create(id,assetId,width,height,sourceInFrame,durationFrames){
   const doc={schema:SCHEMA,version:1,id,assetId,width,height,fps:30,sourceInFrame,durationFrames,shape:'rectangle',
     keys:[{t:0,x:.5,y:.5,width:.5,height:.5},{t:durationFrames-1,x:.5,y:.5,width:.75,height:.35}]};
   if(!validate(doc))throw Error('INVALID_MASK_EXTENT');return doc;
 }
 function insert(doc,t){
   if(!validate(doc)||doc.keys.length>=15||doc.keys.find(k=>k.t===t)||t<=0||t>=doc.durationFrames-1)throw Error('INVALID_KEY_FRAME');
   const out=structuredClone(doc);out.keys.push({t,...sample(doc,t)});out.keys.sort((a,b)=>a.t-b.t);return out;
 }
 const model=Object.freeze({validate,sample,create,insert});
 if(typeof module==='object'&&module.exports){module.exports=model;return;}
 const $=id=>document.getElementById('extent-'+id),en=()=>$('language').value==='en',tr=(ko,enText)=>en()?enText:ko;
 const words={
  title:'Mask extent keyframes (Experimental)',scope:'Separate protected test work, never changing ordinary projects. Edit independent center, width and height of rectangular or elliptical masks in a short, verified synthetic PNG or silent MP4 source range.',id:'Protected work ID',open:'Open saved work',createTitle:'New protected work',asset:'Protected registered source ID',file:'Synthetic test source PNG/MP4 file',register:'Approve selected file and register privately',width:'Source width',height:'Source height',sourceIn:'Source start frame',duration:'Range length (frames)',create:'Save new protected work',sourceCheck:'Check and explicitly approve selected source',shape:'Mask shape',rectangle:'Rectangle',ellipse:'Ellipse',add:'Add intermediate key',save:'Save protected work',hint:'Center X/Y and width/height are normalized 0–1 coordinates. Edit independently; the mask must stay within the frame. The first and last keys cannot move or be removed.',keyFrame:'Range frame',centerX:'Center X',centerY:'Center Y',maskWidth:'Width',maskHeight:'Height',actions:'Actions',previewFrame:'Preview frame',preview:'Preview actual saved masked source',export:'Export saved transparent PNG sequence ZIP'
 };
 let doc=null,busy=false,lastWitness=null,source=null,revision=null,dirty=false;
 const status=(ko,enText)=>$('status').textContent=tr(ko,enText);
 function language(){
   document.documentElement.lang=$('language').value;
   for(const el of document.querySelectorAll('[data-i18n]')){
     if(!el.dataset.ko)el.dataset.ko=el.textContent;
     el.textContent=en()?words[el.dataset.i18n]:el.dataset.ko;
   }
   $('canvas').setAttribute('aria-label',tr('마스크 결과','Masked result'));
   if(doc)drawRows();
 }
 $('language').onchange=()=>language();language();
 function sync(){
   for(const id of ['open','id','asset','source-check','file'])$(id).disabled=busy;
   $('register').disabled=busy||!$('file').files.length;
   for(const id of ['create','source-in','duration'])$(id).disabled=busy||!source;
   if(source&&['png','image'].includes(source.type))$('source-in').disabled=true;
   for(const id of ['shape','save','frame','preview','export','add'])$(id).disabled=busy||!doc;
   if(doc){$('preview').disabled=$('export').disabled=busy||dirty;$('save').disabled=busy||!dirty;$('add').disabled=busy||doc.keys.length>=15||doc.keys.length>=doc.durationFrames;
     for(const input of $('keys').querySelectorAll('input,button'))input.disabled=busy||input.dataset.fixed==='1';}
 }
 function showWitness(){if(lastWitness)$('witness').textContent=tr('알파 검사 (투명/불투명/부분): ','Alpha witness (transparent/opaque/partial): ')+lastWitness.join(' / ');}
 function clearPreview(){
   lastWitness=null;$('witness').textContent='';
   const canvas=$('canvas'),ctx=canvas.getContext('2d');ctx.clearRect(0,0,canvas.width,canvas.height);
   delete canvas.dataset.frame;
 }
 function error(){status('요청을 처리하지 못했어요. 입력 조건 또는 보호 작업을 확인하세요.','Could not process request. Check constraints or protected work.');}
 function action(fn){
   if(busy)return;busy=true;sync();
   Promise.resolve().then(fn).catch(error).finally(()=>{busy=false;sync();});
 }
 function renderSample(){
   if(!doc)return;
   try{
     const v=sample(doc,$('frame').valueAsNumber);
     $('interpolated').textContent=tr('보간값: ','Interpolated: ')+FIELDS.map(k=>k+'='+v[k].toFixed(6)).join(' · ');
   }catch{$('interpolated').textContent='';}
 }
 function rowNumber(kind,value,fixed,min,max,step,callback){
   const n=document.createElement('input');n.type='number';n.value=value;n.min=min;n.max=max;n.step=step;
   n.dataset.field=kind;if(fixed)n.dataset.fixed='1';n.setAttribute('aria-label',kind);
   n.addEventListener('change',()=>callback(n.valueAsNumber));return n;
 }
 function drawRows(){
   $('editor').hidden=!doc;if(!doc)return;
   $('shape').value=doc.shape;$('id').value=doc.id;
   $('info').textContent=doc.id+' · '+doc.width+'×'+doc.height+' · 30 fps · '+tr('원본 프레임 ','Source frame ')+doc.sourceInFrame+'–'+(doc.sourceInFrame+doc.durationFrames-1);
   $('frame').max=doc.durationFrames-1;
   if(!bounded($('frame').valueAsNumber,0,doc.durationFrames-1))$('frame').value=0;
   $('keys').replaceChildren();
   doc.keys.forEach((k,i)=>{
     const row=$('keys').insertRow();row.dataset.keyFrame=k.t;
     const fixed=i===0||i===doc.keys.length-1;
     for(const field of ['t',...FIELDS]){
       const n=rowNumber(field,k[field],field==='t'&&fixed,field==='t'?0:((field==='width'||field==='height') ? .01 : 0),field==='t'?doc.durationFrames-1:1,field==='t'?1:'any',value=>{
          const next=structuredClone(doc);next.keys[i][field]=value;
          if(!validate(next)){error();drawRows();return;}
          doc=next;edited();drawRows();
       });
       n.setAttribute('aria-label',(en()?{t:'Frame',x:'Center X',y:'Center Y',width:'Width',height:'Height'}:{t:'프레임',x:'중심 X',y:'중심 Y',width:'너비',height:'높이'})[field]+' '+k.t);
       row.insertCell().append(n);
     }
     const button=document.createElement('button');button.type='button';button.textContent=tr('삭제','Remove');button.dataset.remove=String(k.t);
     if(fixed)button.dataset.fixed='1';
     button.onclick=()=>{if(fixed)return;doc.keys.splice(i,1);edited();drawRows();};
     row.insertCell().append(button);
   });
   if(lastWitness)showWitness();
   renderSample();sync();
 }
 function edited(){dirty=true;clearPreview();status('저장되지 않은 수정이 있어요. 미리보기 전에 저장하세요.','Unsaved edits. Save before preview.');}
 function setProject(project){
   if(!project||!validate(project.document)||project.document.id!==project.id||!Number.isInteger(project.revision)||project.revision<1)
      throw Error('INVALID_PROTECTED_PROJECT');
   doc=structuredClone(project.document);revision=project.revision;dirty=false;$('frame').value=0;clearPreview();drawRows();
 }
 function allowDiscard(){
   return !dirty||window.confirm(tr('저장되지 않은 마스크 수정이 있어요. 다른 작업으로 이동할까요?','Unsaved mask edits. Switch work?'));
 }
 function clearSource(){source=null;$('source-info').textContent='';sync();}
 $('asset').oninput=()=>clearSource();
 $('file').onchange=()=>{clearSource();};
 function bindChecked(checked,id){
   if(!checked||!idOk(checked.assetId)||(id&&checked.assetId!==id)||!Number.isInteger(checked.width)||!Number.isInteger(checked.height)||
      checked.fps!==30||!Number.isInteger(checked.frames)||checked.frames<2||checked.frames>120||
      typeof checked.sourceToken!=='string'||!/^[a-f0-9]{64}$/.test(checked.sourceToken))throw Error();
   source=checked;$('asset').value=source.assetId;
   $('width').value=source.width;$('height').value=source.height;
   $('source-in').value=0;$('source-in').max=['png','image'].includes(source.type)?0:source.frames-2;
   $('duration').max=Math.min(60,source.frames);$('duration').value=Math.min(30,source.frames);
   $('source-info').textContent=source.width+'×'+source.height+' · '+source.frames+' '+tr('프레임','frames');
   status('보호 원본이 확인됐어요. 새 작업을 저장할 수 있어요.','Protected source verified. You can save a new work.');
 }
 $('register').onclick=()=>action(async()=>{
   clearSource();
   const file=$('file').files[0],type=file?.name?.split('.').pop().toLowerCase();
   if(!file||!['png','mp4'].includes(type))throw Error();
   const response=await fetch('/api/mask-extent/register-source',{method:'POST',headers:{
     'X-Cut-Studio':'local','X-Mask-Extent-Approve':'1','X-Mask-Extent-Type':type,'Content-Type':'application/octet-stream'
   },body:file});
   if(!response.ok)throw Error();
   const r=await response.json();bindChecked(r.source);
 });
 $('source-check').onclick=()=>action(async()=>{
   clearSource();const id=$('asset').value.trim();if(!idOk(id))throw Error();
   const r=await request('/api/mask-extent/source',{assetId:id,approve:true});bindChecked(r.source,id);
 });
 $('create').onclick=()=>{if(!allowDiscard())return;action(async()=>{
   if(!source)throw Error();
   const local=create('new',source.assetId,source.width,source.height,$('source-in').valueAsNumber,$('duration').valueAsNumber);
   if(local.sourceInFrame+local.durationFrames>source.frames)throw Error();
   const r=await request('/api/mask-extent/new',{assetId:source.assetId,sourceToken:source.sourceToken,
      sourceInFrame:local.sourceInFrame,durationFrames:local.durationFrames,shape:local.shape,keys:local.keys,approve:true});
   setProject(r.project);status('새 보호 작업을 저장했어요.','New protected work saved.');
 });};
 $('shape').onchange=()=>{if(!doc)return;doc.shape=$('shape').value;edited();drawRows();};
 $('add').onclick=()=>{
   if(!doc||busy)return;
   try{const t=$('frame').valueAsNumber;doc=insert(doc,t);edited();drawRows();}
   catch{status('미리보기 프레임을 키가 없는 중간 위치로 옮기세요.','Move the preview frame to an unused intermediate frame.');}
 };
 $('frame').onchange=()=>{clearPreview();renderSample();};
 // Protected endpoints are deliberately isolated from the ordinary editor.
 async function request(url,body,image=false){
   const options={headers:{'X-Cut-Studio':'local'}};
   if(body!==undefined){options.method='POST';options.headers['Content-Type']='application/json';options.body=JSON.stringify(body);}
   const response=await fetch(url,options);if(!response.ok)throw Error('PROTECTED_REQUEST');
   return image?response.blob():response.json();
 }
 // API bindings below use the protected workbench, not ordinary /api/save.
 $('open').onclick=()=>{if(!allowDiscard())return;action(async()=>{
   const id=$('id').value.trim();if(!/^[a-f0-9]{32}$/.test(id))throw Error();
   const r=await request('/api/mask-extent/projects/'+encodeURIComponent(id));setProject(r.project);
   status('보호 작업을 다시 열었어요.','Protected work reopened.');
 });};
 $('save').onclick=()=>action(async()=>{
   if(!validate(doc))throw Error();
   const r=await request('/api/mask-extent/save',{projectId:doc.id,expectedRevision:revision,shape:doc.shape,keys:doc.keys,approve:true});setProject(r.project);
   status('보호 작업을 저장했어요.','Protected work saved.');
 });
 $('preview').onclick=()=>action(async()=>{
   const frame=$('frame').valueAsNumber;if(!validate(doc)||dirty)throw Error();
   sample(doc,frame);clearPreview();
   const blob=await request('/api/mask-extent/render',{projectId:doc.id,expectedRevision:revision,frame,approve:true},true);
   if(blob.type!=='image/png')throw Error();
   const bitmap=await createImageBitmap(blob);
   try{
     if(bitmap.width!==doc.width||bitmap.height!==doc.height)throw Error();
     const c=$('canvas');c.width=bitmap.width;c.height=bitmap.height;
     const ctx=c.getContext('2d');ctx.clearRect(0,0,c.width,c.height);ctx.drawImage(bitmap,0,0);
     const a=ctx.getImageData(0,0,c.width,c.height).data;
     let transparent=0,opaque=0,partial=0;
     for(let i=3;i<a.length;i+=4){if(a[i]===0)transparent++;else if(a[i]===255)opaque++;else partial++;}
     lastWitness=[transparent,opaque,partial];showWitness();c.dataset.frame=frame;
     status('실제 보호 원본의 마스크 결과예요.','Masked result from the protected source.');
   }finally{bitmap.close();}
 });
 $('export').onclick=()=>action(async()=>{
   if(!validate(doc)||dirty)throw Error();
   const blob=await request('/api/mask-extent/export-sequence',{projectId:doc.id,expectedRevision:revision,approve:true},true);
   if(blob.type!=='application/zip'||blob.size<22||blob.size>64*1024*1024)throw Error();
   const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='mask-extent-sequence.zip';a.click();
   setTimeout(()=>URL.revokeObjectURL(url),2000);
   status('저장본 PNG 시퀀스 ZIP을 다운로드했어요.','Saved PNG sequence ZIP downloaded.');
 });
 window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
 sync();
})();
