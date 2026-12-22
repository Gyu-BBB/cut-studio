'use strict';
(() => {
 const $=id=>document.getElementById('frac-'+id), prefix='/api/fractional/';
 const dict={title:'23.976 / 29.97 / 59.94 fps experimental editor',scope:'Up to 4 cuts / 120 frames. Matching SDR Rec.709 H.264 MP4 and 48 kHz stereo AAC only. Audio boundaries are every frame at 23.976 NDF, every five frames at 29.97/59.94 DF. This separate project cannot be opened in the ordinary editor.',saved:'Saved experimental projects',refresh:'Refresh list',name:'Project name',size:'Resolution',rate:'Project frame rate',create:'Create blank project',id:'Project ID',open:'Open saved project',asset:'Import original media',add:'Add cut',source:'Media ID',time:'Sequence start',trim:'First source frame',length:'Frame count',gapBefore:'Gap before (frames)',tailGap:'End gap (frames)',upperTitle:'Upper video track',upperHint:'A silent original covers the picture in its interval; lower video audio remains.',upperAdd:'Add selected original to upper track',audioTitle:'Separate audio track (PCM WAV)',audioHint:'48 kHz stereo PCM16/24 WAV. Gain is applied before mixing with embedded sound; output refuses clipping.',audioFile:'Audio original',audioAdd:'Add audio clip',embeddedGain:'Embedded audio gain (dB)',embeddedMute:'Mute embedded audio',overlayGain:'WAV track gain (dB)',overlayMute:'Mute WAV track',change:'Order/delete',save:'Save edits',render:'Preview/export saved revision',download:'Download file',startTc:'Sequence start timecode',startApply:'Apply sequence timecode',prev:'Previous source frame',next:'Next source frame',markIn:'Mark shown frame as In',markOut:'Mark shown frame as Out (exclusive)',clearMarks:'Clear marks',
  edlTitle:'29.97 DF cut exchange (up to four silent sources)',edlHint:'Import the originals to link first. In an empty project, check the EDL, explicitly select an original per reel, then add cuts and save separately. No names, paths, audio, effects or transitions are exchanged.',
  edlFile:'Check DF EDL',edlCheckReels:'Verify sources and cuts for every reel',edlApply:'Add checked cuts',edlReel:'Export reel',edlExport:'Download saved cuts as EDL'};
 let project=null,busy=false,dirty=false,media=null,result=null,source=null,edlPlan=null,edlScan=null,projects=[],audioSource=null;
 const edlCandidates=new Map();
 const tc=window.CutStudioTimecode;
 const rates={
  '60000/1001':{mode:'5994-df',type:'DF',zero:'00:00:00;00',last:'23:59:59;59',ticks:60000,short:'5994',name:'59.94'},
  '30000/1001':{mode:'2997-df',type:'DF',zero:'00:00:00;00',last:'23:59:59;29',ticks:30000,short:'2997',name:'29.97'},
  '24000/1001':{mode:'23976-ndf',type:'NDF',zero:'00:00:00:00',last:'23:59:59:23',ticks:24000,short:'23976',name:'23.976'},
 };
 const profile=()=>rates[project?.frameRate??'30000/1001'];
 const timecode=(base,n,{mode,last})=>tc.toLabel((tc.toIndex(base,mode)+n)%(tc.toIndex(last,mode)+1),mode);
 const frameTime=(n,rate)=>n*1001/rates[rate].ticks;
 const korean=new Map([...document.querySelectorAll('[data-i18n]')].map(n=>[n.dataset.i18n,n.textContent]));
 const en=()=>$('language').value==='en',w=(ko,eng)=>en()?eng:ko;
 function status(ko,eng=ko){$('status').textContent=w(ko,eng);}
 function language(){
  document.documentElement.lang=$('language').value;
  for(const n of document.querySelectorAll('[data-i18n]'))n.textContent=en()?dict[n.dataset.i18n]:korean.get(n.dataset.i18n);
  draw();drawSource();drawEdl();drawList();
 }
 $('language').value=localStorage.getItem('cutStudioLanguage')==='en'?'en':'ko';
 $('language').onchange=()=>{localStorage.setItem('cutStudioLanguage',$('language').value);language();};
 function videoClear(){
  const v=$('preview');v.pause();v.removeAttribute('src');v.load();v.hidden=true;
  $('download').removeAttribute('href');$('download').hidden=true;
  if(result)URL.revokeObjectURL(result);result=null;
 }
 function changed(){
  dirty=true;edlPlan=null;edlScan=null;updateReelInputs();
  // A manual import of a previously unmapped source invalidates the complete
  // reel map; removing/reordering mapped cuts keeps the remaining assignments.
  if(project?.edlReels){
   const aids=[...new Set(project.cuts.map(c=>c.assetId))];
   if(aids.length&&aids.every(id=>Object.hasOwn(project.edlReels,id)))
    project.edlReels=Object.fromEntries(aids.map(id=>[id,project.edlReels[id]]));
   else delete project.edlReels;
  }
  videoClear();controls();clock();status('저장하지 않은 변경이 있어요.','Unsaved changes.');
 }
 const trackNames=['embedded','overlay'];
 const mixerState=()=>project?.audioMixer??Object.fromEntries(trackNames.map(lane=>[lane,{gainDb:0,muted:false}]));
 function hasAudioMixer(){return Boolean(project?.audioMixer&&Object.values(project.audioMixer).some(s=>s.gainDb!==0||s.muted));}
 function hasUpper(){return Boolean(project?.upperCuts?.length);}
 function hasAudioClips(){return Boolean(project?.audioClips?.length);}
 function hasGaps(){return Boolean(project?.tailGapFrames||project?.cuts.some(clip=>clip.gapBeforeFrames));}
 function cutSources(){return [...new Set(project?.cuts.map(c=>c.assetId)??[])];}
 function pickedReels(){
  return Object.fromEntries([...$('edl-picks').querySelectorAll('select')].map(e=>[e.dataset.reel,e.value]));
 }
 function canMapReels(){
  if(!edlScan)return false;
  const choices=Object.values(pickedReels());
  return choices.length===edlScan.reels.length&&choices.every(Boolean)&&new Set(choices).size===choices.length;
 }
 function updateReelInputs(){
  const prior=pickedReels(),host=$('edl-picks');host.replaceChildren();
  if(!edlScan)return;
  for(const reel of edlScan.reels){
   const label=document.createElement('label'),select=document.createElement('select');
   label.textContent=reel+' ';select.dataset.reel=reel;
   select.append(new Option(w('원본을 선택하세요','Select original'),''));
   for(const [id,choice] of edlCandidates)
    select.append(new Option(choice.name+' · '+choice.clock+' · '+id.slice(0,8),id));
   select.value=edlCandidates.has(prior[reel])?prior[reel]:'';
   select.onchange=()=>{edlPlan=null;drawEdl();};
   label.append(select);host.append(label);
  }
 }
 function drawEdl(){
  const enabled=project?.frameRate==='30000/1001',ids=cutSources();
  const canImport=enabled&&!dirty&&project.cuts.length===0&&edlCandidates.size>0;
  $('edl-tools').hidden=!enabled;
  $('edl-input').disabled=busy||!canImport;
  $('edl-bindings').hidden=!edlScan;
  $('edl-check-bindings').disabled=busy||!canImport||!canMapReels();
  for(const e of $('edl-picks').querySelectorAll('select'))e.disabled=busy;
  $('edl-apply').disabled=busy||!canImport||!edlPlan;
  const loss=hasGaps()||hasAudioClips()||hasAudioMixer()||hasUpper();
  $('edl-export').disabled=busy||!enabled||dirty||!ids.length||loss||(ids.length>1&&!project.edlReels);
  $('edl-export').title=loss?w('빈 구간, 위 영상 트랙 또는 오디오 편집이 있으면 EDL로 내보낼 수 없어요.',
   'EDL does not drop gaps, an upper track or audio edits.'):'';

  $('edl-single-label').hidden=ids.length>1;
  $('edl-reel').disabled=!enabled||busy||ids.length>1;
  $('edl-plan').textContent=edlPlan?
   (edlPlan.sourceClocks?.map(r=>r.reel+' '+r.clock).join(' · ')??edlPlan.reel+' · '+edlPlan.sourceStartTimecode)+
   ' → '+edlPlan.startTimecode+' · '+edlPlan.cuts.map(c=>c.sourceInFrame+'+'+c.lengthFrames).join(', '):'';
 }
 function controls(){
  for(const key of ['new','open','id','name','size','rate','list','refresh'])$(key).disabled=busy;
  $('upload').disabled=busy||!project;$('add').disabled=busy||!project||!media||project.cuts.length>=4||!selectedSourceRange();
  $('start-tc').disabled=$('start-apply').disabled=busy||!project;
  $('tail-gap').disabled=busy||!project?.cuts.length;
  $('audio-upload').disabled=busy||!project?.cuts.length;
  $('audio-add').disabled=busy||!newAudioClip();
  $('upper-add').disabled=busy||!newUpperClip();
  for(const lane of trackNames){
   $(lane+'-gain').disabled=busy||!project;
   $(lane+'-mute').disabled=busy||!project;
  }
  $('save').disabled=busy||!project||!dirty;
  $('render').disabled=busy||!project||dirty||project.cuts.length===0;
  document.querySelectorAll('#frac-cuts input,#frac-cuts button,#frac-audio-clips input,#frac-audio-clips button,#frac-upper-cuts input,#frac-upper-cuts button').forEach(e=>{e.disabled=busy;});
  drawEdl();
 }
 function labels(n){return timecode(project?.startTimecode??profile().zero,n,profile());}
 function originalLabel(n){
  const base=source?.proof?.startTimecode;
  return base?timecode(base,n,rates[source.proof.frameRate]):null;
 }
 function sourceTag(n){const label=originalLabel(n);return label?label+' · '+n:String(n);}
 function selectedSourceRange(){
  if(!source||source.proof.assetId!==media)return null;
  if(source.in===null&&source.out===null)return [0,1];
  if(source.in===null||source.out===null||source.out<=source.in||source.out-source.in>120)return null;
  return [source.in,source.out-source.in];
 }
 function visibleSourceFrame(){
  const v=$('source-preview');
  if(!source||source.pending!==null||v.seeking||source.pts===null)return null;
  const frame=Math.round(source.pts*rates[source.proof.frameRate].ticks/1001);
  return frame>=0&&frame<source.proof.frameCount&&Math.abs(source.pts-frameTime(frame,source.proof.frameRate))<=.000002?frame:null;
 }
 function drawSource(){
  const n=visibleSourceFrame();
  $('source-panel').hidden=!source;
  for(const which of ['in','out'])$('source-'+which).disabled=busy||n===null;
  $('source-prev').disabled=busy||n===null||n===0;
  $('source-next').disabled=busy||n===null||n>=source.proof.frameCount-1;
  if(!source)return;
  const info=n===null?w('검증된 표시 프레임을 기다리는 중…','Waiting for a verified presented frame…'):
   sourceTag(n)+w(' · 원본 프레임',' · source frame')+(source.proof.startTimecode?' · '+rates[source.proof.frameRate].type:w(' · 원본 태그 없음',' · untagged source'));
  $('source-clock').textContent=info;
  $('source-marks').textContent='In: '+(source.in===null?'—':sourceTag(source.in))+' / Out: '+(source.out===null?'—':sourceTag(source.out));
  controls();
 }
 function closeSource(){
  const v=$('source-preview');
  if(source?.callback!=null)v.cancelVideoFrameCallback?.(source.callback);
  if(source?.timer)clearTimeout(source.timer);
  source=null;media=null;edlPlan=null;v.pause();v.removeAttribute('src');v.load();drawSource();
 }
 async function showSource(assetId){
  closeSource();
  const proof=(await request('source',{assetId,width:project.width,height:project.height,frameRate:project.frameRate})).source;
  const v=$('source-preview');
  const current={proof,in:null,out:null,pending:null,pts:null,timer:null,callback:null};
  source=current;media=assetId;v.src='/media/'+encodeURIComponent(assetId);
  if(typeof v.requestVideoFrameCallback==='function'){
   const observe=(_now,meta)=>{
    if(source!==current)return;
    current.pts=meta.mediaTime;
    if(current.pending!==null&&Math.abs(meta.mediaTime-frameTime(current.pending,current.proof.frameRate))<=.000002){
     clearTimeout(current.timer);current.pending=null;
    }
    drawSource();current.callback=v.requestVideoFrameCallback(observe);
   };
   current.callback=v.requestVideoFrameCallback(observe);
  }
  drawSource();
 }
 function stepSource(delta){
  const n=visibleSourceFrame(),v=$('source-preview');
  if(n===null||n+delta<0||n+delta>=source.proof.frameCount)return;
  const current=source;v.pause();current.pending=n+delta;current.pts=null;
  current.timer=setTimeout(()=>{if(source===current){current.pending=null;current.pts=null;drawSource();}},2200);
  // Chromium may not present paused frames while the source is scrolled
  // out of view. Bring the source into view before making a labelled step.
  v.scrollIntoView({block:'nearest'});
  requestAnimationFrame(()=>{if(source===current&&current.pending===n+delta)v.currentTime=frameTime(n+delta+.15,current.proof.frameRate);});
  drawSource();
 }
 $('source-preview').onerror=()=>{if(source){source.pts=null;drawSource();}};
 $('source-preview').onseeking=()=>{if(source&&source.pending===null){source.pts=null;drawSource();}};
 $('source-preview').onseeked=drawSource;
 $('source-prev').onclick=()=>stepSource(-1);$('source-next').onclick=()=>stepSource(1);
 for(const which of ['in','out'])$('source-'+which).onclick=()=>{
  const n=visibleSourceFrame();if(n===null)return;
  source[which]=n;drawSource();
 };
 $('source-clear').onclick=()=>{if(source){source.in=source.out=null;drawSource();}};

 function sequenceLength(){
  return (project?.tailGapFrames||0)+(project?.cuts.reduce((sum,c)=>sum+(c.gapBeforeFrames||0)+(c.lengthFrames||0),0)??0);
 }
 function audioStep(){return profile().ticks===24000?1:5;}
 function newAudioClip(){
  if(!project||!audioSource||(project.audioClips?.length??0)>=4)return null;
  const step=audioStep(),max=Math.floor(sequenceLength()/step)*step;
  if(max<step||audioSource.samples<step*1001*48000/profile().ticks)return null;
  const rows=project.audioClips??[];
  for(let frame=0;frame+step<=max;frame+=step){
   if(rows.every(c=>(c.timelineFrame??0)+c.lengthFrames<=frame||(c.timelineFrame??0)>=frame+step))
    return {assetId:audioSource.assetId,timelineFrame:frame,sourceInFrame:0,lengthFrames:step};
  }
  return null;
 }
 function newUpperClip(){
  if(!project||source?.proof.hasAudio!==false||!project.cuts.length||(project.upperCuts?.length??0)>=4)return null;
  const range=selectedSourceRange();
  if(!range)return null;
  const [sourceInFrame,lengthFrames]=range,max=sequenceLength(),cuts=project.upperCuts??[];
  for(let i=0;i+lengthFrames<=max;i++){
   if(cuts.every(c=>c.timelineFrame+c.lengthFrames<=i||c.timelineFrame>=i+lengthFrames))
    return {assetId:source.proof.assetId,timelineFrame:i,sourceInFrame,lengthFrames};
  }
  return null;
 }
 function drawUpper(){
  const list=$('upper-cuts');list.replaceChildren();
  for(const [i,clip] of (project?.upperCuts??[]).entries()){
   const row=list.insertRow();row.insertCell().textContent=clip.assetId;
   for(const [key,min,max] of [['timelineFrame',0,119],['sourceInFrame',0,239],['lengthFrames',1,120]]){
    const input=document.createElement('input');input.type='number';input.min=min;input.max=max;input.step=1;
    input.value=clip[key]??'';input.dataset.field=key;input.setAttribute('aria-label',key+' upper '+(i+1));
    input.oninput=()=>{const v=input.valueAsNumber;clip[key]=Number.isInteger(v)&&v>=min&&v<=max?v:null;changed();};
    row.insertCell().append(input);
   }
   const b=document.createElement('button');b.type='button';b.textContent=w('삭제','Remove');
   b.onclick=()=>{project.upperCuts.splice(i,1);if(!project.upperCuts.length)delete project.upperCuts;changed();drawUpper();};
   row.insertCell().append(b);
  }
 }
 $('upper-add').onclick=()=>{
  const clip=newUpperClip();if(busy||!clip)return;
  (project.upperCuts??=[]).push(clip);changed();drawUpper();
 };
 function drawMixer(){
  const state=mixerState();
  for(const lane of trackNames){
   $(lane+'-gain').value=state[lane].gainDb??'';
   $(lane+'-mute').checked=state[lane].muted;
  }
 }
 function editMixer(lane,key,value){
  if(!project||busy)return;
  const states=mixerState();
  states[lane][key]=value;
  project.audioMixer=states;
  if(!hasAudioMixer())delete project.audioMixer;
  changed();
 }
 for(const lane of trackNames){
  $(lane+'-gain').oninput=()=>{
   const v=$(lane+'-gain').valueAsNumber;
   editMixer(lane,'gainDb',Number.isInteger(v)&&v>=-24&&v<=12?v:null);
  };
  $(lane+'-mute').onchange=()=>editMixer(lane,'muted',$(lane+'-mute').checked);
 }
 function drawAudio(){
  drawMixer();
  $('audio-source').textContent=audioSource?audioSource.name+' · '+audioSource.samples+w(' 샘플',' samples'):'';
  const body=$('audio-clips');body.replaceChildren();
  for(const [i,clip] of (project?.audioClips??[]).entries()){
   const row=body.insertRow();
   row.insertCell().textContent=clip.assetId;
   for(const [key,min,max] of [['timelineFrame',0,119],['sourceInFrame',0,239],['lengthFrames',audioStep(),120]]){
    const input=document.createElement('input');input.type='number';input.min=min;input.max=max;input.step=audioStep();
    input.value=clip[key]??'';input.dataset.field=key;input.setAttribute('aria-label',key+' '+(i+1));
    input.oninput=()=>{const v=input.valueAsNumber;clip[key]=Number.isInteger(v)&&v>=min&&v<=max?v:null;changed();};
    row.insertCell().append(input);
   }
   const b=document.createElement('button');b.type='button';b.textContent=w('삭제','Remove');
   b.onclick=()=>{project.audioClips.splice(i,1);if(!project.audioClips.length)delete project.audioClips;changed();drawAudio();};
   row.insertCell().append(b);
  }
 }
 function clock(){
  if(!project)return;
  let point=0;
  [...$('cuts').rows].forEach((row,i)=>{
   point+=project.cuts[i].gapBeforeFrames||0;
   row.cells[1].textContent=labels(point)+' · '+point;
   point+=project.cuts[i].lengthFrames||0;
  });
  point+=project.tailGapFrames||0;
  $('clock').textContent=project.frameRate+' fps · '+profile().type+' · '+point+w('프레임 · 끝점 ',' frames · exclusive Out ')+labels(point);
 }
 function draw(){
  $('project').hidden=!project;controls();
  if(!project)return;
  $('project-name').textContent=project.name+' · '+project.width+'×'+project.height+' · r'+project.revision;
  $('start-tc').value=project.startTimecode??profile().zero;
  $('tail-gap').value=project.tailGapFrames??0;
  $('cuts').replaceChildren();
  project.cuts.forEach((clip,index)=>{
   const row=$('cuts').insertRow();
   row.insertCell().textContent=clip.assetId;
   row.insertCell();
   for(const [k,min,max] of [['sourceInFrame',0,239],['lengthFrames',1,120],['gapBeforeFrames',0,120]]){
    const e=document.createElement('input');e.type='number';e.min=min;e.max=max;e.step=1;e.required=true;
    e.value=clip[k]??(k==='gapBeforeFrames'&&!Object.hasOwn(clip,k)?0:'');e.dataset.field=k;e.setAttribute('aria-label',k+' '+(index+1));
    e.oninput=()=>{
     const n=e.valueAsNumber;
     if(k==='gapBeforeFrames'&&n===0)delete clip[k];
     else clip[k]=Number.isInteger(n)&&n>=min&&n<=max?n:null;
     changed();
    };
    row.insertCell().append(e);
   }
   const actions=row.insertCell();
   const button=(text,action)=>{const b=document.createElement('button');b.type='button';b.textContent=text;b.onclick=action;actions.append(b);};
   if(index)button('↑',()=>{[project.cuts[index-1],project.cuts[index]]=[clip,project.cuts[index-1]];changed();draw();});
   if(index+1<project.cuts.length)button('↓',()=>{[project.cuts[index+1],project.cuts[index]]=[clip,project.cuts[index+1]];changed();draw();});
   button(w('원본 열기','Open source'),run(()=>showSource(clip.assetId)));
   button(w('삭제','Remove'),()=>{
    if(project.cuts.length===1&&(hasAudioClips()||hasUpper())){
     status('마지막 기본 영상 컷을 지우기 전에 위 영상과 오디오 클립을 먼저 지우세요.',
      'Remove upper video and audio clips before deleting the last base cut.');return;
    }
    project.cuts.splice(index,1);if(!project.cuts.length)delete project.tailGapFrames;changed();draw();});
  });
  drawUpper();drawAudio();clock();controls();
 }
 $('tail-gap').oninput=()=>{
  if(!project||busy||!project.cuts.length)return;
  const n=$('tail-gap').valueAsNumber;
  if(n===0)delete project.tailGapFrames;else project.tailGapFrames=Number.isInteger(n)&&n>=0&&n<=120?n:null;
  changed();
 };
 async function request(route,data,blob=false){
  const options={cache:'no-store',headers:{'X-Cut-Studio':'local'}};
  if(data!==undefined){options.method='POST';options.headers['Content-Type']='application/json';options.body=JSON.stringify(data);}
  const response=await fetch(prefix+route,options);
  if(!response.ok){const result=await response.json();throw Error(result.error||response.statusText);}
  return blob?response.blob():response.json();
 }
 function drawList(){
  const prior=$('id').value.trim();
  const select=$('list');
  const prompt=document.createElement('option');prompt.value='';
  prompt.textContent=projects.length?w('프로젝트 선택','Select a project'):w('저장된 프로젝트 없음','No saved projects');
  select.replaceChildren(prompt);
  for(const item of projects){
   const option=document.createElement('option');option.value=item.id;
   option.textContent=item.name+' · '+rates[item.frameRate].name+' fps · '+item.width+'×'+item.height+' · r'+item.revision;
   select.append(option);
  }
  if(projects.some(item=>item.id===prior))select.value=prior;
 }
 async function refresh(){
  projects=(await request('projects')).projects;
  drawList();
 }
 $('list').onchange=()=>{if($('list').value)$('id').value=$('list').value;};
 function replace(p){
  videoClear();closeSource();edlCandidates.clear();edlScan=null;updateReelInputs();project=p;dirty=false;audioSource=null;$('edl-reel').value=Object.values(p.edlReels??{})[0]??'FRAC001';$('id').value=p.id;$('rate').value=p.frameRate;
  history.replaceState(null,'','?id='+encodeURIComponent(p.id));draw();
 }
 function run(action){return async()=>{
  if(busy)return;
  busy=true;controls();
  try{await action();}
  catch(e){status(e.message);}
  finally{busy=false;drawSource();controls();}
 };}
 const discard=()=>!dirty||confirm(w('저장하지 않은 편집을 버릴까요?','Discard unsaved edits?'));
 $('new').onclick=run(async()=>{
  if(!discard())return;
  const [width,height]=$('size').value.split('x').map(Number);
  const result=await request('new',{name:$('name').value.trim(),width,height,frameRate:$('rate').value});
  replace(result.project);await refresh();status('빈 '+profile().name+' fps 프로젝트를 만들었어요.','Created a blank '+profile().name+' fps project.');
 });
 $('open').onclick=run(async()=>{
  if(!discard())return;
  const result=await request('projects/'+encodeURIComponent($('id').value.trim()));
  replace(result.project);drawList();status('저장된 편집을 열었어요.','Opened the saved edit.');
 });
 $('refresh').onclick=run(refresh);
 $('edl-input').onchange=run(async()=>{
  const file=$('edl-input').files[0];$('edl-input').value='';
  edlPlan=null;edlScan=null;updateReelInputs();drawEdl();
  if(!file||project?.frameRate!=='30000/1001'||dirty||project.cuts.length||!edlCandidates.size)return;
  if(file.size>3000)throw Error(w('3KB 이하의 단순 EDL만 지원해요.','This workflow supports simple EDL files up to 3KB.'));
  const text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());
  const scan=await request('edl-scan',{id:project.id,revision:project.revision,edl:text});
  if(scan.reels.length===1&&source?.proof.startTimecode&&!source.proof.hasAudio&&edlCandidates.size===1){
   edlPlan=await request('edl-preview',{id:project.id,revision:project.revision,assetId:source.proof.assetId,edl:text});
   $('edl-reel').value=edlPlan.reel;
   status('컷을 검사했어요. 추가하기 전에는 아무것도 변경하지 않아요.','Cuts checked. Nothing changes until you add them.');
  }else{
   edlScan={...scan,text};updateReelInputs();
   status('릴마다 해당 원본을 선택한 뒤 검증하세요.','Choose the matching original for each reel, then verify.');
  }
 });
 $('edl-check-bindings').onclick=run(async()=>{
  if(!edlScan||!canMapReels()||dirty||project.cuts.length)return;
  edlPlan=null;
  edlPlan=await request('edl-preview',{id:project.id,revision:project.revision,sources:pickedReels(),edl:edlScan.text});
  status('릴별 원본과 컷을 확인했어요. 추가하기 전에는 아무것도 변경하지 않아요.','Verified each reel and its cuts. Nothing changes until you add them.');
 });
 $('edl-apply').onclick=()=>{
  if($('edl-apply').disabled||!edlPlan)return;
  project.cuts=edlPlan.cuts;project.startTimecode=edlPlan.startTimecode;
  project.edlReels=edlPlan.edlReels??{[edlPlan.cuts[0].assetId]:edlPlan.reel};
  $('edl-reel').value=Object.values(project.edlReels)[0];
  changed();draw();status('컷을 추가했어요. 아직 저장하지 않았어요.','Cuts added to draft, not saved.');
 };
 $('edl-export').onclick=run(async()=>{
  if(project?.frameRate!=='30000/1001'||dirty||!project.cuts.length||hasGaps()||hasAudioClips()||hasAudioMixer()||hasUpper())return;
  const reel=$('edl-reel').value.trim().toUpperCase();
  const reply=await request('edl-export',{id:project.id,revision:project.revision,...(cutSources().length===1?{reel}:{})});
  const url=URL.createObjectURL(new Blob([reply.edl],{type:'text/plain'}));
  const link=document.createElement('a');link.href=url;link.download='cut-studio-2997-native.edl';
  link.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
  status('검증된 네이티브 29.97 DF 컷을 저장했어요.','Verified native 29.97 DF cuts downloaded.');
 });
 $('start-apply').onclick=()=>{
  if(!project||busy)return;
  const label=$('start-tc').value.trim();
  try{tc.toIndex(label,profile().mode);}catch{status('올바른 '+profile().type+' 타임코드를 입력하세요.','Enter a valid '+profile().type+' label.');return;}
  if(label===(project.startTimecode??profile().zero))return;
  project.startTimecode=label;changed();
 };
 $('upload').onchange=run(async()=>{
  const file=$('upload').files[0];$('upload').value='';
  if(!file||!project)return;
  if(!/\.mp4$/i.test(file.name)||file.size>24*1024*1024)throw Error(w('24 MiB 이하 MP4만 가져올 수 있어요.','A local MP4 up to 24 MiB is required.'));
  const response=await fetch('/api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','X-Filename':encodeURIComponent(file.name),
   'Content-Type':'application/octet-stream'},body:file});
  const data=await response.json();if(!response.ok)throw Error(data.error);
  await showSource(data.asset.id);
  if(source?.proof.frameRate==='30000/1001'&&source.proof.startTimecode&&!source.proof.hasAudio){
   edlCandidates.set(data.asset.id,{name:file.name,clock:source.proof.startTimecode});updateReelInputs();
  }
  status(w('미디어 등록: ','Media registered: ')+file.name+w(' · 컷 추가 후 저장하면 정속·색상·오디오 범위를 검증해요.',' · adding and saving a cut verifies rate, color and audio bounds.'));
 });
 $('audio-upload').onchange=run(async()=>{
  const file=$('audio-upload').files[0];$('audio-upload').value='';
  if(!file||!project)return;
  audioSource=null;drawAudio();
  if(!/\.wav$/i.test(file.name)||file.size>4*1024*1024)
   throw Error(w('4 MiB 이하 PCM WAV만 가져올 수 있어요.','A PCM WAV up to 4 MiB is required.'));
  const response=await fetch('/api/assets',{method:'POST',headers:{'X-Cut-Studio':'local','X-Filename':encodeURIComponent(file.name),
   'Content-Type':'application/octet-stream'},body:file});
  const data=await response.json();if(!response.ok)throw Error(data.error);
  const verified=await request('audio-source',{assetId:data.asset.id});
  audioSource={...verified.source,name:file.name};drawAudio();
  status('PCM WAV 원본을 확인했어요.','Verified a PCM WAV original.');
 });
 $('audio-add').onclick=()=>{
  const clip=newAudioClip();if(busy||!clip)return;
  (project.audioClips??=[]).push(clip);changed();drawAudio();
 };
 $('add').onclick=()=>{
  if(busy||!media||!project||project.cuts.length>=4)return;
  const range=selectedSourceRange();if(!range)return;
  project.cuts.push({assetId:media,sourceInFrame:range[0],lengthFrames:range[1]});
  source.in=source.out=null;changed();draw();drawSource();
 };
 $('save').onclick=run(async()=>{
  const result=await request('save',project);project=result.project;dirty=false;draw();await refresh();
  status('정확한 프레임 범위를 확인하고 저장했어요.','Verified exact source frame boundaries and saved.');
 });
 $('render').onclick=run(async()=>{
  if(dirty||!project)return;
  videoClear();status(profile().name+' fps로 미리보기·출력 중…','Rendering at exact '+profile().name+' fps…');
  const file=await request('render',{id:project.id,revision:project.revision},true);
  result=URL.createObjectURL(file);
  const audio=file.type==='video/quicktime';
  $('download').download='fractional-'+profile().short+'.'+(audio?'mov':'mp4');
  $('download').href=result;$('download').hidden=false;
  $('preview').onerror=()=>{
   $('preview').hidden=true;
   status('이 브라우저에서 이 파일을 미리볼 수 없어요. 결과 파일을 받아 재생하세요.',
     'This browser cannot preview the file. Download it to play it locally.');
  };
  $('preview').src=result;$('preview').hidden=false;
  if(audio)status('검증된 '+profile().name+' fps PCM MOV를 만들었어요.','Verified the '+profile().name+' fps PCM MOV.');
  else status('검증된 '+profile().name+' fps MP4를 만들었어요.','Verified the '+profile().name+' fps MP4.');
 });
 $('id').value=new URLSearchParams(location.search).get('id')||'';language();run(refresh)();
})();
