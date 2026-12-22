'use strict';
(() => {
  const $=id=>document.getElementById(id);
  const dict={title:'Protected project viewer (read only)',about:'Play a saved revision using the ordinary Cut Studio H.264/AAC renderer. This viewer cannot edit or overwrite the source project.',scope:'Nested still PNGs, 720p30, up to one minute. Download the same MP4 used for preview.',project:'Protected project ID',refresh:'Preview latest revision',revision:'Rendered revision',download:'Download MP4',workbench:'Open the nested workbench'};
  const video=$('preview'),idInput=$('identifier');
  let current=null,busy=false;
  const en=()=>$('language').value==='en';
  const t=(ko,english)=>en()?english:ko;
  function lang(){
    document.documentElement.lang=$('language').value;
    document.querySelectorAll('[data-text]').forEach(el=>{
      if(!el.dataset.ko)el.dataset.ko=el.textContent;
      el.textContent=en()?dict[el.dataset.text]:el.dataset.ko;
    });
  }
  $('language').value=localStorage.getItem('cutStudioLanguage')==='en'?'en':'ko';
  $('language').onchange=()=>{localStorage.setItem('cutStudioLanguage',$('language').value);lang();};lang();
  idInput.value=new URLSearchParams(location.search).get('id')||'';
  function status(message){$('status').textContent=message;}
  async function request(path,input){
    const options={cache:'no-store',headers:{'X-Cut-Studio':'local'}};
    if(input!==undefined){
      options.method='POST';options.headers['Content-Type']='application/json';options.body=JSON.stringify(input);
    }
    const response=await fetch(path,options);
    const data=await response.json();
    if(!response.ok)throw Error(data.error||response.statusText);
    return data;
  }
  function clear(){
    current=null;
    video.hidden=true;video.pause();video.removeAttribute('src');video.load();
    $('download').hidden=true;$('download').removeAttribute('href');
    $('revision').textContent='—';$('revision').dataset.revision='';
  }
  function saved(id){return request('/api/nested-native/'+encodeURIComponent(id));}
  async function verifyCurrent(){
    const snap=current;
    if(!snap||busy)return;
    try{
      const latest=await saved(snap.id);
      if(current===snap&&latest.revision!==snap.revision){
        clear();status(t('새 버전이 저장됐어요. 미리보기를 다시 만드세요.','A newer revision was saved. Refresh the preview.'));
      }
    }catch(e){if(current===snap){clear();status(e.message);}}
  }
  $('form').onsubmit=async event=>{
    event.preventDefault();
    if(busy)return;
    const id=idInput.value.trim();
    if(!/^nest-native-[A-Za-z0-9_-]{1,42}$/.test(id)){
      status(t('보호 프로젝트 ID를 확인하세요.','Enter a valid protected project ID.'));return;
    }
    busy=true;idInput.disabled=$('refresh').disabled=true;
    clear();
    try{
      status(t('저장된 버전을 다시 확인하는 중…','Reading the saved revision…'));
      const {revision}=await saved(id);
      const {id:job}=await request('/api/nested-native/render',{id,expectedRevision:revision});
      for(let tries=0;tries<600;tries++){
        const r=await request('/api/render/'+encodeURIComponent(job));
        if(r.state==='failed'||r.state==='cancelled')throw Error(r.error||r.state);
        if(r.state==='complete'){
          if((await saved(id)).revision!==revision)
            throw Error(t('렌더 중에 새 버전이 저장됐어요. 다시 미리보기를 누르세요.','The project changed during rendering. Refresh the preview.'));
          const out=new URL(r.url,location.origin);
          if(out.origin!==location.origin||!out.pathname.startsWith('/exports/'))throw Error('Export URL');
          const url=out.href;out.searchParams.set('download','');
          current={id,revision};video.src=url;video.hidden=false;
          $('download').href=out.href;$('download').hidden=false;
          $('revision').textContent=revision.slice(0,12);$('revision').dataset.revision=revision;
          status(t('미리보기가 준비됐어요.','Preview ready.'));
          history.replaceState(null,'','?id='+encodeURIComponent(id));
          return;
        }
        status(t('미리보기 렌더링 중…','Rendering preview…'));
        await new Promise(resolve=>setTimeout(resolve,250));
      }
      throw Error(t('미리보기 대기 시간이 지났어요.','Preview timed out.'));
    }catch(e){clear();status(e.message);}
    finally{busy=false;idInput.disabled=$('refresh').disabled=false;}
  };
  idInput.oninput=()=>{clear();status('');};
  addEventListener('focus',verifyCurrent);
  video.addEventListener('play',verifyCurrent);
})();
