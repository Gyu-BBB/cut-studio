'use strict';
(() => {
 const idOk=v=>typeof v==='string'&&/^[a-f0-9]{32}$/.test(v),digestOk=v=>typeof v==='string'&&/^[a-f0-9]{64}$/.test(v);
 const projectOk=v=>typeof v==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(v);
 const profile='experimental-chunked-hevc-v1';
 const planOk=(v,id)=>v&&v.projectId===id&&projectOk(v.projectId)&&digestOk(v.revision)&&digestOk(v.binding)&&
   v.eligible===true&&v.frames===90&&v.segmentCount===3&&v.profile===profile&&v.pixelIdentical===false;
 const jobOk=v=>v&&idOk(v.jobId)&&digestOk(v.binding)&&Number.isInteger(v.completedSegments)&&
   v.completedSegments>=0&&v.completedSegments<=3&&v.segmentCount===3&&
   ['paused','ready','complete'].includes(v.state)&&
   ((v.state==='paused'&&v.completedSegments<3)||(['ready','complete'].includes(v.state)&&v.completedSegments===3))&&
   v.downloadReady===(v.state==='complete');
 const can=(job,action)=>jobOk(job)&&({step:job.state==='paused',finalize:job.state==='ready',
   download:job.state==='complete'&&job.downloadReady,discard:true}[action]===true);
 const model=Object.freeze({idOk,digestOk,projectOk,planOk,jobOk,can});
 if(typeof module==='object'&&module.exports){module.exports=model;return;}
 const $=id=>document.getElementById('chunk-'+id),en=()=>$('language').value==='en',tr=(ko,english)=>en()?english:ko;
 const STORAGE='cutStudioExperimentalChunkJobV1';
 const words={title:'Checkpoint export (Experimental)',
  scope:'Select only your own already saved synthetic test project. This bounded experiment exports three one-second simple picture cuts as a separate 720p30 HEVC copy. It does not modify ordinary projects or originals; pixel identity and general export performance are not verified.',
  manual:'Explicitly run one segment at a time. Verified segments can be reopened after closing the browser. Nothing runs automatically.',
  newTitle:'New experimental export',source:'Saved synthetic project ID',preflight:'Check selected project',clear:'Cancel check',
  createApprove:'Approve creating a test checkpoint copy for this project only.',create:'Create checkpoint',
  reopenTitle:'Reopen existing checkpoint',jobId:'Job ID',binding:'Job verification key',reopen:'Check saved job status / reopen',
  workTitle:'Verified checkpoint',progress:'Completed segments',
  pauseNote:'Not running the next segment pauses work. You cannot request another segment or deletion while a request is underway.',
  stepApprove:'Approve exporting just one next one-second segment.',step:'Run one next segment',
  finalizeApprove:'Approve combining the three verified segments into the final video.',finalize:'Finalize',
  downloadApprove:'Approve downloading a completed file copy.',download:'Download completed MP4',
  discardApprove:'Approve deleting only this experimental checkpoint and its temporary/completed output.',discard:'Cancel and discard checkpoint'};
 let selectedPlan=null,job=null,busy=false,message=null,uncertain=false;
 const actions=['step','finalize','download','discard'];
 function say(ko,english){message=[ko,english];$('status').textContent=tr(...message);}
 function language(){
   document.documentElement.lang=$('language').value;
   for(const node of document.querySelectorAll('[data-i18n]')){
     if(!node.dataset.ko)node.dataset.ko=node.textContent;
     node.textContent=en()?words[node.dataset.i18n]:node.dataset.ko;
   }
   if(message)$('status').textContent=tr(...message);
   draw();
 }
 function showPlan(){
   $('plan').textContent=selectedPlan?
     tr('검사 통과: ','Preflight eligible: ')+selectedPlan.frames+tr(' 프레임 · 3개 구간 · 720p30 HEVC · 픽셀 완전 동일 미검증',' frames · 3 segments · 720p30 HEVC · pixel identity unverified'):'';
 }
 function clearApprovals(){for(const action of ['create',...actions])$(action+'-approve').checked=false;}
 function remember(value){
   try{
     if(value)localStorage.setItem(STORAGE,JSON.stringify({jobId:value.jobId,binding:value.binding}));
     else localStorage.removeItem(STORAGE);
   }catch{}
 }
 function draw(){
   showPlan();$('work').hidden=!job;
   if(job){
     $('progress').value=job.completedSegments;
     $('count').textContent=job.completedSegments+' / '+job.segmentCount;
     $('state').textContent=uncertain?tr('상태 확인 필요','Status must be checked'):
       ({paused:tr('일시 정지 · 다음 구간을 직접 실행하세요.','Paused · manually run the next segment.'),
         ready:tr('세 구간 확인됨 · 최종 결합 대기','Three segments verified · ready to finalize'),
         complete:tr('최종 파일 완료','Final file complete')}[job.state]);
   }
   for(const key of ['project','job-id','binding','reopen','preflight'])$(key).disabled=busy;
   $('preflight').disabled=busy||!projectOk($('project').value.trim());
   $('reopen').disabled=busy||!idOk($('job-id').value.trim())||!digestOk($('binding').value.trim());
   $('clear').disabled=busy||!selectedPlan;
   const retained=idOk($('job-id').value.trim())&&digestOk($('binding').value.trim());
   $('create-approve').disabled=busy||!selectedPlan||!!job||retained;
   $('create').disabled=busy||!selectedPlan||!!job||retained||!$('create-approve').checked;
   for(const action of actions){
     $(action+'-approve').disabled=busy||uncertain||!can(job,action);
     $(action).disabled=busy||uncertain||!can(job,action)||!$(action+'-approve').checked;
   }
 }
 function adopt(value,expected=null){
   if(!jobOk(value)||expected&&(value.jobId!==expected.jobId||value.binding!==expected.binding))throw Error('INVALID_JOB');
   job={...value};uncertain=false;
   $('job-id').value=job.jobId;$('binding').value=job.binding;remember(job);
   clearApprovals();draw();
 }
 async function request(route,body,blob=false){
   const r=await fetch('/api/chunk-export/'+route,{method:'POST',
     headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(body)});
   if(!r.ok)throw Error('REQUEST_FAILED');
   if(blob){
     if(!/^video\/mp4(?:;|$)/i.test(r.headers.get('Content-Type')||''))throw Error('OUTPUT_INVALID');
     const b=await r.blob();if(!b.size||b.size>64*1024*1024)throw Error('OUTPUT_INVALID');return b;
   }
   return r.json();
 }
 function action(fn,{mayChangeJob=false}={}){
   if(busy)return;
   busy=true;draw();
   Promise.resolve().then(fn).catch(()=>{
     if(mayChangeJob&&job)uncertain=true;
     say(mayChangeJob?'요청 결과를 확인하지 못했어요. 다시 열기로 상태를 먼저 확인하세요.':'요청이 거절되었거나 사용할 수 없어요.',
       mayChangeJob?'Request outcome unknown. Reopen and check state before proceeding.':'Request rejected or unavailable.');
   }).finally(()=>{busy=false;clearApprovals();draw();});
 }
 $('language').addEventListener('change',language);
 $('project').addEventListener('input',()=>{selectedPlan=null;clearApprovals();draw();});
 for(const id of ['job-id','binding'])$(id).addEventListener('input',()=>draw());
 for(const action of ['create',...actions])$(action+'-approve').addEventListener('change',draw);
 $('clear').addEventListener('click',()=>{if(busy)return;selectedPlan=null;clearApprovals();say('검사를 취소했어요.','Preflight cleared.');draw();});
 $('preflight').addEventListener('click',()=>action(async()=>{
   const id=$('project').value.trim();if(!projectOk(id))throw Error();
   selectedPlan=null;
   const result=await request('preflight',{id});
   if(!planOk(result,id))throw Error();
   selectedPlan=result;say('확인된 프로젝트입니다. 출력은 시작하지 않았어요.','Project eligible. Export has not started.');
 }));
 $('create').addEventListener('click',()=>action(async()=>{
   if(!selectedPlan||job||idOk($('job-id').value.trim())&&digestOk($('binding').value.trim())||!$('create-approve').checked)throw Error();
   const result=await request('create',{id:selectedPlan.projectId,revision:selectedPlan.revision,binding:selectedPlan.binding,approve:true});
   if(!jobOk(result)||result.binding!==selectedPlan.binding||result.completedSegments!==0||result.state!=='paused')throw Error();
   adopt(result);selectedPlan=null;
   say('체크포인트를 만들었어요. 아직 구간을 실행하지 않았어요.','Checkpoint created. No segment has run yet.');
 },{mayChangeJob:true}));
 $('reopen').addEventListener('click',()=>action(async()=>{
   const expected={jobId:$('job-id').value.trim(),binding:$('binding').value.trim()};
   if(!idOk(expected.jobId)||!digestOk(expected.binding))throw Error();
   const result=await request('status',expected);
   adopt(result,expected);selectedPlan=null;
   say('저장된 작업 상태를 확인했어요. 자동으로 실행하지 않았어요.','Saved state checked. Nothing was run automatically.');
 },{mayChangeJob:true}));
 for(const name of ['step','finalize','discard','download'])$(name).addEventListener('click',()=>action(async()=>{
   if(uncertain||!can(job,name)||!$(name+'-approve').checked)throw Error();
   const old=job,expected={jobId:old.jobId,binding:old.binding};
   const result=await request(name,{...expected,approve:true},name==='download');
   if(name==='discard'){
     if(result?.discarded!==true)throw Error();
     job=null;remember(null);$('job-id').value=$('binding').value='';selectedPlan=null;uncertain=false;
     say('이 체크포인트를 취소하고 삭제했어요.','This checkpoint was cancelled and discarded.');return;
   }
   if(name==='download'){
     const url=URL.createObjectURL(result),a=document.createElement('a');a.href=url;a.download='cut-studio-checkpoint.mp4';a.click();
     setTimeout(()=>URL.revokeObjectURL(url),2000);
     say('완료된 MP4 사본 받기를 요청했어요.','Requested download of the completed MP4 copy.');return;
   }
   if(!jobOk(result)||(name==='step'&&result.completedSegments!==old.completedSegments+1)||
     (name==='finalize'&&result.state!=='complete'))throw Error();
   adopt(result,expected);
   if(name==='step')say('구간 하나가 완료됐어요. 다음 실행을 기다립니다.','One segment completed. Waiting for explicit next action.');
   else say('세 구간 결합을 완료했어요.','All three segments finalized.');
 },{mayChangeJob:name!=='download'}));
 // Only display the remembered handle. Status and render always require clicks.
 try{
   const saved=JSON.parse(localStorage.getItem(STORAGE)||'null');
   if(saved&&idOk(saved.jobId)&&digestOk(saved.binding)){$('job-id').value=saved.jobId;$('binding').value=saved.binding;}
 }catch{}
 language();draw();
})();
