(() => {
  const by=id=>document.getElementById(id);
  const dialog=by('mogrt-dialog'), picker=by('mogrt-file'), notice=by('mogrt-status'), report=by('mogrt-report');
  if(!dialog||!picker||!notice||!report)return;
  const en=()=>by('ui-language')?.value==='en';
  const lang=(ko,english)=>en()?english:ko;
  let request;
  const abort=()=>{request?.abort();request=null;};
  const text=(tag,label,parent)=>{
    const node=document.createElement(tag); node.textContent=label; parent.append(node); return node;
  };
  by('mogrt-open').addEventListener('click',()=>{
    by('mogrt-title').textContent=lang('MOGRT 템플릿 검사','Inspect MOGRT template');
    by('mogrt-hint').textContent=lang('선언된 설정만 읽어요. 템플릿 실행·편집·설치 및 의존성 확인은 하지 않아요.',
      'Reads declarations only. The template is not run, edited, or installed; dependencies are not resolved.');
    by('mogrt-label').textContent=lang('MOGRT 파일','MOGRT file');
    by('mogrt-close').setAttribute('aria-label',lang('닫기','Close'));
    picker.value='';notice.textContent='';report.replaceChildren();dialog.showModal();
  });
  by('mogrt-close').addEventListener('click',()=>dialog.close());
  dialog.addEventListener('close',abort);
  picker.addEventListener('change',async()=>{
    abort();report.replaceChildren();const file=picker.files[0];picker.value='';
    if(!file)return;
    if(!/\.mogrt$/i.test(file.name)||file.size>16*1024**2){
      notice.textContent=lang('16 MiB 이하의 .mogrt 파일만 검사할 수 있어요.','Select a .mogrt file up to 16 MiB.');return;
    }
    const current=request=new AbortController();
    notice.textContent=lang('정의를 검사 중…','Inspecting definition…');
    try{
      const response=await fetch('/api/exchange/mogrt/inspect',{method:'POST',headers:{
        'Content-Type':'application/octet-stream','X-Cut-Studio':'local'},body:file,signal:current.signal});
      if(!response.ok)throw Error();
      const data=await response.json();if(request!==current||!dialog.open)return;
      text('h3',data.name+' · API '+data.apiVersion,report);
      const list=text('dl','',report);
      for(const c of data.controls){
        text('dt',c.label||lang('이름 없음','Unnamed control'),list);
        text('dd',c.kind==='text'?c.value:c.kind==='slider'?
          lang('슬라이더','Slider')+' '+c.value+' ('+c.min+'–'+c.max+')':
          lang('미지원 타입 ','Unsupported type ')+c.type,list);
      }
      const deps=text('dl','',report);
      for(const [label,items] of [[lang('선언된 글꼴','Declared fonts'),data.fonts],[lang('선언된 효과','Declared effects'),data.effects],
        [lang('선언된 미디어 종류','Declared file types'),data.fileTypes],[lang('선언된 렌더러','Declared renderers'),data.renderers]]){
        text('dt',label,deps);text('dd',items.join(', ')||lang('없음','None declared'),deps);
      }
      notice.textContent=lang('읽기 전용: ','Read only: ')+data.controls.length+lang('개 컨트롤 선언',' control declarations');
    }catch{
      if(request===current)notice.textContent=lang('이 MOGRT의 정의 형식이나 구조는 지원하지 않아요.','This MOGRT definition or structure is not supported.');
    }
  });
})();
