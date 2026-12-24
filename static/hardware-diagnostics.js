(() => {
  'use strict';
  // Flags from successful drawImage calls, not capability probes.
  const GL_LUT=1,GL_FX=2,MISSING_LUT=4,MISSING_FX=8;
  const word={
    ko:{title:'처리 경로 진단',preview:'미리보기 합성',effects:'마지막 미리보기 효과',canvas:'Canvas 2D',unknown:'확인하지 못했어요.',
      observed:'이 프레임에 사용된 WebGL2 출력',fallback:'이 프레임에 적용한 결과를 확인하지 못한 효과',noFx:'표시된 프레임에서 WebGL2 효과가 관측되지 않았어요.',
      browserNote:'Canvas 2D와 WebGL2는 처리 API입니다. 브라우저 내부의 GPU·CPU 배분은 확인할 수 없어요.',lut:'LUT',fx:'효과',
      export:'영상 인코딩',h264:'H.264 MP4 (소프트웨어)',h264Hardware:'H.264 MP4 (VideoToolbox 전용)',hevc:'HEVC MP4 (VideoToolbox)',hevcSoft:'HEVC MP4 (libx265)',prores:'ProRes 422 / 4444 Alpha MOV',
      software:'소프트웨어 인코더',vt:'VideoToolbox · 소프트웨어 대체 비허용',vtUncertain:'VideoToolbox · 소프트웨어 대체 여부 미확인',
      listed:'FFmpeg 빌드 목록에 있음',missing:'FFmpeg 빌드 목록에 없음',cannotCheck:'빌드 목록 확인 불가',
      completed:'현재 실행에서 같은 경로로 실제 내보내기 완료',noComplete:'현재 실행에서 완료 기록 없음',last:'최근 상태',
      queued:'대기 중',rendering:'진행 중',failed:'실패',cancelled:'취소',complete:'완료',none:'시도 없음',
      loading:'FFmpeg 목록을 확인하고 있어요.',refresh:'다시 확인',readOnly:'진단 자체는 설정을 바꾸거나 인코딩을 실행하지 않아요. 목록에 있다는 사실만으로 실행은 보장되지 않으며, 내보내기 실패가 하드웨어 미지원이라는 뜻도 아니에요. 영상 인코딩 외 효과·합성의 GPU 사용을 뜻하지 않습니다.'},
    en:{title:'Processing path diagnostics',preview:'Preview compositor',effects:'Effects in the last preview frame',canvas:'Canvas 2D',unknown:'Not observed.',
      observed:'WebGL2 output used in this frame',fallback:'Output not observed for these requested effects in this frame',noFx:'No WebGL2 effects were observed in the displayed frame.',
      browserNote:'Canvas 2D and WebGL2 are APIs. Browser-internal GPU or CPU use is not determined here.',lut:'LUT',fx:'effects',
      export:'Video encoding',h264:'H.264 MP4 (software)',h264Hardware:'H.264 MP4 (VideoToolbox only)',hevc:'HEVC MP4 (VideoToolbox)',hevcSoft:'HEVC MP4 (libx265)',prores:'ProRes 422 / 4444 Alpha MOV',
      software:'Software encoder',vt:'VideoToolbox · software fallback disallowed',vtUncertain:'VideoToolbox · software fallback unknown',
      listed:'Listed in the FFmpeg build',missing:'Not listed in the FFmpeg build',cannotCheck:'Build list unavailable',
      completed:'An actual export completed on this path in this app session',noComplete:'No completed export observed in this app session',last:'Latest status',
      queued:'Queued',rendering:'Rendering',failed:'Failed',cancelled:'Cancelled',complete:'Completed',none:'Not attempted',
      loading:'Checking the FFmpeg build list…',refresh:'Check again',readOnly:'This diagnostic readout does not change settings or start an encode. A listed encoder is not proof it can run; a failed export is not proof the hardware is unsupported. The video encoding result does not determine GPU use for compositing or effects.'}
  };
  const words=()=>word[document.documentElement.lang==='en'?'en':'ko'];
  const node=(tag,value)=>{const n=document.createElement(tag);if(value!==undefined)n.textContent=value;return n;};
  let details=null,previewBody=null,fxBody=null,used=null,lastFlags=null,raf=0;
  function observe(flags){
    if(lastFlags===flags)return;
    lastFlags=flags;
    if(details?.open&&details.closest('dialog')?.open&&!raf){
      raf=requestAnimationFrame(()=>{raf=0;drawPreview();});
    }
  }
  function drawPreview(){
    if(!previewBody)return;
    const w=words();
    previewBody.textContent=used?.()?w.canvas:w.unknown;
    fxBody.replaceChildren();
    if(lastFlags===null){fxBody.textContent=w.unknown;return;}
    const parts=(a,b)=>[lastFlags&a?w.lut:null,lastFlags&b?w.fx:null].filter(Boolean).join(', ');
    const observed=parts(GL_LUT,GL_FX),missing=parts(MISSING_LUT,MISSING_FX);
    if(observed)fxBody.append(node('span',w.observed+': '+observed));
    if(missing)fxBody.append(node('span',w.fallback+': '+missing));
    if(!observed&&!missing)fxBody.textContent=w.noFx;
  }
  function mount(getCanvasPath){
    const dialog=document.getElementById('export-format-dialog'), form=document.getElementById('export-format-form');
    if(!dialog||!form||details)return;
    used=getCanvasPath;
    details=node('details');details.id='processing-diagnostics';
    const summary=node('summary'), preview=node('dl'), pTitle=node('dt'), fxTitle=node('dt'), note=node('p');
    previewBody=node('dd');fxBody=node('dd');
    previewBody.id='processing-canvas-path';fxBody.id='processing-effects-path';
    preview.append(pTitle,previewBody,fxTitle,fxBody);
    const heading=node('h3'), enc=node('dl'), outNote=node('p'),refresh=node('button');
    refresh.type='button';refresh.id='processing-diagnostics-refresh';enc.id='processing-export-paths';
    details.append(summary,preview,note,heading,enc,outNote,refresh);form.append(details);
    let fetched=null,checking=false, generation=0;
    const redraw=()=>{
      const w=words();
      summary.textContent=w.title;pTitle.textContent=w.preview;fxTitle.textContent=w.effects;note.textContent=w.browserNote;
      heading.textContent=w.export;outNote.textContent=w.readOnly;refresh.textContent=w.refresh;refresh.disabled=checking;
      drawPreview();enc.replaceChildren();
      for(const [title,key] of [[w.h264,'mp4'],[w.h264Hardware,'mp4Hardware'],[w.hevc,'hevc'],[w.hevcSoft,'hevcSoftware'],[w.prores,'prores422']]){
        const d=node('dd'), profile=fetched?.profiles?.[key];
        d.dataset.diagnosticProfile=key;
        enc.append(node('dt',title),d);
        if(!profile){d.textContent=checking?w.loading:w.unknown;continue;}
        const paths={software:w.software,'videotoolbox-nosw':w.vt,videotoolbox:w.vtUncertain,unknown:w.unknown};
        const list={listed:w.listed,'not-listed':w.missing,unknown:w.cannotCheck};
        const pathsText=paths[profile.path]||w.unknown;
        d.append(node('span',pathsText+(profile.encoder?' ('+profile.encoder+')':'')));
        d.append(node('span',list[profile.build]||w.cannotCheck));
        if(key==='mp4Hardware'||key==='hevc'||key==='hevcSoftware'){
          d.append(node('span',profile.completed?w.completed:w.noComplete));
          d.append(node('span',w.last+': '+(w[profile.lastState]||w.none)));
        }
      }
    };
    async function check(){
      if(checking)return;
      const request=++generation;
      checking=true;redraw();
      try{
        const response=await fetch('/api/hardware-diagnostics',{signal:AbortSignal.timeout(4500)});
        if(!response.ok)throw Error();
        const value=await response.json();
        if(request===generation)fetched=value;
      }catch{if(request===generation)fetched=null;}
      finally{if(request===generation){checking=false;redraw();}}
    }
    details.addEventListener('toggle',()=>{if(details.open){redraw();check();}});
    refresh.addEventListener('click',check);
    // Opening a formerly expanded dialog should also refresh its session evidence.
    new MutationObserver(()=>{if(dialog.open&&details.open){redraw();check();}}).observe(dialog,{attributeFilter:['open']});
    new MutationObserver(redraw).observe(document.documentElement,{attributeFilter:['lang']});
    redraw();
  }
  window.CutStudioHardwareDiagnostics=Object.freeze({observe,mount});
})();
