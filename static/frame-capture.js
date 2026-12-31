// Adds the current program frame to the media list as a PNG. It is the picture of the still
// PNG export: original sources at full project size, never the reduced preview canvas.
(() => {
  'use strict';
  const LINEAR='srgb-linear-16';
  // "Demo 00-01-12-05 f2165.png" says where the picture is from and is a safe file name.
  function fileName(project,timecode,frame){
    const name=String(project??'').normalize('NFC').replace(/[\\/:*?"<>|\u0000-\u001f\u007f]+/g,' ').replace(/\s+/g,' ').trim();
    return `${[...name].slice(0,60).join('').trim()||'program'} ${timecode.replaceAll(':','-')} f${frame}.png`;
  }
  const sameBytes=(a,b)=>a.length===b.length&&a.every((v,i)=>v===b[i]);
  const api=Object.freeze({fileName,sameBytes});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  const F=window.CutStudioFeatures;
  F.register('frame-capture',host=>{
    const {button}=F.ui,text=host.text;
    let running=false;
    const stale=()=>Error(text('프로젝트가 바뀌어 프레임을 추가하지 않았어요.','The project changed, so the frame was not added.'));
    // Linear-light projects are composed by the server, exactly as their PNG export.
    async function linearStill(){
      const frame=Math.min(host.frameCount(host.playhead),host.frameCount(host.duration())-1);
      const response=await fetch('/api/srgb16-linear-frame',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify({project:host.project,frame})});
      if(!response.ok)throw Error((await response.json().catch(()=>({}))).error||text('프레임을 만들지 못했어요.','The frame could not be composed.'));
      return {frame,blob:await response.blob()};
    }
    async function capture(){
      if(running)return;
      if(host.busy){host.notify(text('진행 중인 작업이 끝난 뒤 다시 시도하세요.','Try again when the current operation has finished.'),true);return;}
      running=open.disabled=true;
      try{
        host.stop();
        const {project,revision,generation}=host;
        const {blob,frame}=project.stillWorkingColor===LINEAR?await linearStill():await host.getFrameLayers({png:true});
        if(host.project!==project||host.revision!==revision||host.generation!==generation)throw stale();
        const before=new Set(project.assets.map(a=>a.id)),name=fileName(project.name,host.timecode(frame/project.fps),frame);
        // The normal import path: one new media item, one undo step, no change to any clip.
        await host.upload([new File([blob],name,{type:'image/png'})]);
        const added=host.generation===generation?host.project.assets.filter(a=>!before.has(a.id)):[];
        if(added.length!==1)return;
        const response=await fetch(added[0].url,{cache:'no-store'});
        if(!response.ok||!sameBytes(new Uint8Array(await response.arrayBuffer()),new Uint8Array(await blob.arrayBuffer())))
          throw Error(text('저장된 파일이 캡처한 프레임과 달라요. 미디어 목록에서 지우고 다시 시도하세요.','The stored file differs from the captured frame. Remove it from the media list and try again.'));
        host.notify(text(`현재 프레임을 미디어 목록에 추가했어요: ${name}`,`Added the current frame to the media list: ${name}`));
      }catch(error){host.alertError(error);}
      finally{running=open.disabled=false;}
    }
    const open=button('',()=>void capture());open.id='frame-capture';
    document.getElementById('monitor-bar').append(open);
    const relabel=()=>{
      open.textContent=text('프레임 캡처','Capture frame');
      open.title=text('현재 프레임을 PNG로 만들어 미디어 목록에 바로 추가해요. 타임라인은 바뀌지 않아요.','Add the current frame to the media list as a PNG. The timeline does not change.');
    };
    F.ui.onLanguage(relabel);relabel();
    F.command({id:'frame-capture.bin',ko:'현재 프레임을 미디어 목록에 PNG로 추가',en:'Add the current frame to the media list as PNG',group:'media',keywords:'still capture screenshot 스틸 캡처 정지 이미지',run:()=>capture()});
  });
})();
