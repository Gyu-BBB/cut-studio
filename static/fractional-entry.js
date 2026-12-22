'use strict';
(() => {
 const link=document.getElementById('fractional-workbench-open'),language=document.getElementById('ui-language');
 if(!link||!language)return;
 function localize(){
  const en=language.value==='en';
  link.textContent=en?'Fractional FPS editor (Experimental)':'분수 FPS 편집 (실험)';
  link.title=en?'Opens a separate workspace. No conversion of the current project.':'현재 프로젝트를 변환하지 않고 별도 작업실을 열어요.';
 }
 language.addEventListener('change',localize);
 fetch('/api/fractional-capability',{cache:'no-store'}).then(async response=>{
  if(response.ok&&(await response.json()).enabled===true){localize();link.hidden=false;}
 }).catch(()=>{});
})();
