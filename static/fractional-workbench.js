'use strict';
(() => {
 const $=id=>document.getElementById('frac-'+id), prefix='/api/fractional/';
 const dict={title:'29.97 fps experimental editor',scope:'30000/1001 · drop frame · up to 4 cuts / 120 frames. Matching SDR Rec.709 H.264 MP4 only. Audio requires 48 kHz stereo AAC and five-frame boundaries. This separate project cannot be opened in the ordinary editor.',name:'Project name',size:'Resolution',create:'Create blank project',id:'Project ID',open:'Open saved project',asset:'Import original media',add:'Add cut',source:'Media ID',time:'Sequence start (DF)',trim:'First source frame',length:'Frame count',change:'Order/delete',save:'Save edits',render:'Preview/export saved revision',download:'Download file'};
 let project=null,busy=false,dirty=false,media=null,result=null;
 const korean=new Map([...document.querySelectorAll('[data-i18n]')].map(n=>[n.dataset.i18n,n.textContent]));
 const en=()=>$('language').value==='en',w=(ko,eng)=>en()?eng:ko;
 function status(ko,eng=ko){$('status').textContent=w(ko,eng);}
 function language(){
  document.documentElement.lang=$('language').value;
  for(const n of document.querySelectorAll('[data-i18n]'))n.textContent=en()?dict[n.dataset.i18n]:korean.get(n.dataset.i18n);
  draw();
 }
 $('language').value=localStorage.getItem('cutStudioLanguage')==='en'?'en':'ko';
 $('language').onchange=()=>{localStorage.setItem('cutStudioLanguage',$('language').value);language();};
 function videoClear(){
  const v=$('preview');v.pause();v.removeAttribute('src');v.load();v.hidden=true;
  $('download').removeAttribute('href');$('download').hidden=true;
  if(result)URL.revokeObjectURL(result);result=null;
 }
 function changed(){dirty=true;videoClear();controls();clock();status('저장하지 않은 변경이 있어요.','Unsaved changes.');}
 function controls(){
  for(const key of ['new','open','id','name','size'])$(key).disabled=busy;
  $('upload').disabled=busy||!project;$('add').disabled=busy||!project||!media||project.cuts.length>=4;
  $('save').disabled=busy||!project||!dirty;
  $('render').disabled=busy||!project||dirty||project.cuts.length===0;
  document.querySelectorAll('#frac-cuts input,#frac-cuts button').forEach(e=>{e.disabled=busy;});
 }
 function labels(n){return window.CutStudioTimecode.toLabel(n,'2997-df');}
 function clock(){
  if(!project)return;
  let point=0;
  [...$('cuts').rows].forEach((row,i)=>{
   row.cells[1].textContent=labels(point)+' · '+point;
   point+=project.cuts[i].lengthFrames||0;
  });
  $('clock').textContent='30000/1001 fps · '+point+w('프레임 · 끝점 ',' frames · exclusive Out ')+labels(point);
 }
 function draw(){
  $('project').hidden=!project;controls();
  if(!project)return;
  $('project-name').textContent=project.name+' · '+project.width+'×'+project.height+' · r'+project.revision;
  $('cuts').replaceChildren();
  project.cuts.forEach((clip,index)=>{
   const row=$('cuts').insertRow();
   row.insertCell().textContent=clip.assetId;
   row.insertCell();
   for(const [k,min,max] of [['sourceInFrame',0,239],['lengthFrames',1,120]]){
    const e=document.createElement('input');e.type='number';e.min=min;e.max=max;e.step=1;e.required=true;
    e.value=clip[k];e.dataset.field=k;e.setAttribute('aria-label',k+' '+(index+1));
    e.oninput=()=>{clip[k]=Number.isInteger(e.valueAsNumber)&&e.valueAsNumber>=min&&e.valueAsNumber<=max?e.valueAsNumber:null;changed();};
    row.insertCell().append(e);
   }
   const actions=row.insertCell();
   const button=(text,action)=>{const b=document.createElement('button');b.type='button';b.textContent=text;b.onclick=action;actions.append(b);};
   if(index)button('↑',()=>{[project.cuts[index-1],project.cuts[index]]=[clip,project.cuts[index-1]];changed();draw();});
   if(index+1<project.cuts.length)button('↓',()=>{[project.cuts[index+1],project.cuts[index]]=[clip,project.cuts[index+1]];changed();draw();});
   button(w('삭제','Remove'),()=>{project.cuts.splice(index,1);changed();draw();});
  });
  clock();controls();
 }
 async function request(route,data,blob=false){
  const options={cache:'no-store',headers:{'X-Cut-Studio':'local'}};
  if(data!==undefined){options.method='POST';options.headers['Content-Type']='application/json';options.body=JSON.stringify(data);}
  const response=await fetch(prefix+route,options);
  if(!response.ok){const result=await response.json();throw Error(result.error||response.statusText);}
  return blob?response.blob():response.json();
 }
 function replace(p){
  videoClear();project=p;dirty=false;media=null;$('id').value=p.id;
  history.replaceState(null,'','?id='+encodeURIComponent(p.id));draw();
 }
 function run(action){return async()=>{
  if(busy)return;
  busy=true;controls();
  try{await action();}
  catch(e){status(e.message);}
  finally{busy=false;controls();}
 };}
 const discard=()=>!dirty||confirm(w('저장하지 않은 편집을 버릴까요?','Discard unsaved edits?'));
 $('new').onclick=run(async()=>{
  if(!discard())return;
  const [width,height]=$('size').value.split('x').map(Number);
  const result=await request('new',{name:$('name').value.trim(),width,height});
  replace(result.project);status('빈 29.97 fps 프로젝트를 만들었어요.','Created a blank 29.97 fps project.');
 });
 $('open').onclick=run(async()=>{
  if(!discard())return;
  const result=await request('projects/'+encodeURIComponent($('id').value.trim()));
  replace(result.project);status('저장된 편집을 열었어요.','Opened the saved edit.');
 });
 $('upload').onchange=run(async()=>{
  const file=$('upload').files[0];$('upload').value='';
  if(!file||!project)return;
  if(!/\.mp4$/i.test(file.name)||file.size>24*1024*1024)throw Error(w('24 MiB 이하 MP4만 가져올 수 있어요.','A local MP4 up to 24 MiB is required.'));
  const response=await fetch('/api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','X-Filename':encodeURIComponent(file.name),
   'Content-Type':'application/octet-stream'},body:file});
  const data=await response.json();if(!response.ok)throw Error(data.error);
  media=data.asset.id;
  status(w('미디어 등록: ','Media registered: ')+file.name+w(' · 컷 추가 후 저장하면 정속·색상·무음을 검증해요.',' · adding and saving a cut verifies rate, color and no audio.'));
 });
 $('add').onclick=()=>{
  if(busy||!media||!project||project.cuts.length>=4)return;
  project.cuts.push({assetId:media,sourceInFrame:0,lengthFrames:1});changed();draw();
 };
 $('save').onclick=run(async()=>{
  const result=await request('save',project);project=result.project;dirty=false;draw();
  status('정확한 프레임 범위를 확인하고 저장했어요.','Verified exact source frame boundaries and saved.');
 });
 $('render').onclick=run(async()=>{
  if(dirty||!project)return;
  videoClear();status('29.97 fps로 미리보기·출력 중…','Rendering at exact 29.97 fps…');
  const file=await request('render',{id:project.id,revision:project.revision},true);
  result=URL.createObjectURL(file);
  const audio=file.type==='video/quicktime';
  $('download').download='fractional-2997.'+(audio?'mov':'mp4');
  $('download').href=result;$('download').hidden=false;
  $('preview').onerror=()=>{
   $('preview').hidden=true;
   status('이 브라우저에서 이 파일을 미리볼 수 없어요. 결과 파일을 받아 재생하세요.',
     'This browser cannot preview the file. Download it to play it locally.');
  };
  $('preview').src=result;$('preview').hidden=false;
  if(audio)status('검증된 29.97 fps PCM MOV를 만들었어요.','Verified the 29.97 fps PCM MOV.');
  else status('검증된 29.97 fps MP4를 만들었어요.','Verified the 29.97 fps MP4.');
 });
 $('id').value=new URLSearchParams(location.search).get('id')||'';language();
})();
