(() => {
  const by=id=>document.getElementById(id);
  const dialog=by('mogrt-dialog'), picker=by('mogrt-file'), notice=by('mogrt-status'), report=by('mogrt-report');
  if(!dialog||!picker||!notice||!report)return;
  const en=()=>by('ui-language')?.value==='en';
  const lang=(ko,english)=>en()?english:ko;
  let request,getContext,addTitle,context;
  const nativeText=value=>{
    if(typeof value!=='string')return null;
    const clean=value.replace(/\r\n?/g,'\n');
    return clean.trim()&&clean.length<=240&&clean.split('\n').length<=16&&
      !/[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/.test(clean)?clean:null;
  };
  window.CutStudioMogrtText={mount:({context,add})=>{getContext=context;addTitle=add;}};
  const abort=()=>{request?.abort();request=null;};
  const text=(tag,label,parent)=>{
    const node=document.createElement(tag); node.textContent=label; parent.append(node); return node;
  };
  by('mogrt-open').addEventListener('click',()=>{
    by('mogrt-title').textContent=lang('MOGRT 템플릿 검사','Inspect MOGRT template');
    by('mogrt-hint').textContent=lang('템플릿 선언만 검사해요. 소스 텍스트와 직접 고른 색을 새 제목으로 넣을 수 있어요. MOGRT는 실행·설치하지 않아요.',
      'Inspects template declarations. Optionally create a native title with source text and a swatch you pick. MOGRTs are never run or installed.');
    context=getContext?.();
    by('mogrt-label').textContent=lang('MOGRT 파일','MOGRT file');
    by('mogrt-close').setAttribute('aria-label',lang('닫기','Close'));
    picker.value='';notice.textContent='';report.replaceChildren();dialog.showModal();
  });
  by('mogrt-close').addEventListener('click',()=>dialog.close());
  dialog.addEventListener('close',()=>{if(!dialog.open)abort();});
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
      // Manual selection only. An exposed color is not automatically related to
      // any particular source text, font, animation or other authored control.
      const swatches=data.controls.filter(c=>c.kind==='declared-color'&&c.rgba[3]===1&&/^#[a-f0-9]{6}$/.test(c.swatch));
      let chooseColor;
      if(swatches.length&&data.controls.some(c=>c.kind==='text'&&nativeText(c.value))){
        const label=text('label',lang('새 제목의 글자색을 직접 선택: ','Manually choose the new title color: '),report);
        chooseColor=document.createElement('select');chooseColor.id='mogrt-title-swatch';label.append(chooseColor);
        chooseColor.append(new Option(lang('흰색 기본값','Default white'),''));
        swatches.forEach((c,i)=>chooseColor.append(new Option(c.label+' · '+c.swatch,i)));
        list.before(label);
      }
      for(const c of data.controls){
        text('dt',c.label||lang('이름 없음','Unnamed control'),list);
        const row=text('dd',c.kind==='text'?c.value:c.kind==='slider'?
          lang('슬라이더','Slider')+' '+c.value+' ('+c.min+'–'+c.max+')':
          c.kind==='declared-color'?lang('선언 색 ','Declared color ')+c.swatch+' · '+lang('알파 ','alpha ')+c.rgba[3]:
          lang('미지원 타입 ','Unsupported type ')+c.type,list);
        if(c.kind==='declared-color'&&/^#[a-f0-9]{6}$/.test(c.swatch)){
          const chip=text('span',' ■',row);chip.style.color=c.swatch;chip.style.opacity=String(c.rgba[3]);chip.setAttribute('aria-hidden','true');
          row.title='RGBA: '+c.rgba.join(', ');
        }
        const value=c.kind==='text'?nativeText(c.value):null;
        if(value&&context&&addTitle){
          const action=text('button',lang('일반 제목으로 추가','Add as plain title'),row);
          action.type='button';action.dataset.mogrtPlainTitle='1';
          action.title=lang('텍스트와 직접 선택한 글자색만 사용해요. 디자인, 글꼴, 애니메이션, 효과는 가져오지 않아요.',
            'Uses the text and any manually chosen swatch. Template layout, font, animation, and effects are not carried over.');
          action.addEventListener('click',()=>{
            if(!dialog.open||request!==current)return;
            const swatch=chooseColor?.value?swatches[Number(chooseColor.value)]?.swatch:undefined;
            if(addTitle(context,value,swatch))dialog.close();
            else notice.textContent=lang('프로젝트가 바뀌었거나 제목을 넣을 자리가 없어요.','The project changed or has no room for this title.');
          });
        }
      }
      if(report.querySelector('[data-mogrt-plain-title]')){
        const note=text('p',lang('일반 제목은 글자와 직접 선택한 색만 사용해요. 원본 레이아웃·글꼴·애니메이션·효과는 포함되지 않아요.',
          'A plain title uses text and an optional manually chosen color. Original layout, fonts, animation, and effects are not included.'),report);
        list.before(note);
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
