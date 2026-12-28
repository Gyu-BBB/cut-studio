(() => {
  const nativeText=value=>{
    if(typeof value!=='string')return null;
    const clean=value.replace(/\r\n?/g,'\n');
    return clean.trim()&&clean.length<=240&&clean.split('\n').length<=16&&
      !/[\u0000-\u0008\u000b-\u001f\u007f-\u009f\u202a-\u202e\u2066-\u2069]/.test(clean)?clean:null;
  };
  // A localized selection is a literal, exact strDB locale key, not a
  // language inference, translation or fallback. Never accept other control types.
  function localizedText(control,locale){
    if(control?.kind!=='text'||control.type!==6||typeof locale!=='string'||!Array.isArray(control.localizations)||
       control.localizations.length<1||control.localizations.length>32)return null;
    const seen=new Set();
    for(const row of control.localizations){
      if(!row||typeof row.locale!=='string'||!row.locale.length||row.locale.length>24||/[^A-Za-z0-9_-]/.test(row.locale)||seen.has(row.locale)||
         typeof row.text!=='string'||row.text.length>16384)return null;
      seen.add(row.locale);
    }
    if(!seen.has(control.defaultLocale)||control.localizations.find(r=>r.locale===control.defaultLocale)?.text!==control.value)return null;
    const value=nativeText(control.localizations.find(r=>r.locale===locale)?.text);
    return value===null||/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/.test(value)?null:value;
  }
  function localizedControls(controls,selections){
    if(!Array.isArray(controls)||!(selections instanceof Map))return null;
    for(const [i,locale] of selections){
      if(!Number.isSafeInteger(i)||i<0||i>=controls.length||controls[i]?.kind!=='text'||controls[i]?.type!==6||typeof locale!=='string')return null;
    }
    return controls.map((row,i)=>row?.kind==='text'?{...row,value:localizedText(row,selections.get(i))}:row);
  }
  // Match the persisted native title bound (title_size_edit.FONT_SIZE_MAX).
  // Retain the existing 24px minimum and 10%-of-canvas size where it fits.
  const titleFontSize=height=>Number.isSafeInteger(height)&&height>0?Math.min(240,Math.max(24,Math.round(height*.10))):null;
  // The single and batch entry points use the same destination, context,
  // geometry and native title validation. No template timing is inferred.
  function placementPlan({context,project,revision,at,maxTime=1800,font},values,color,drafts=null){
    if(!context||!project||context.id!==project.id||context.revision!==revision||context.at!==at||
       context.fps!==project.fps||![24,25,30,50,60].includes(project.fps)||
       !Number.isSafeInteger(revision)||!Number.isFinite(at)||!Number.isSafeInteger(maxTime)||maxTime<1||
       typeof font!=='string'||!font.trim()||!Array.isArray(values)||values.length<1||values.length>8||
       typeof color!=='string'||!/^#[0-9a-fA-F]{6}$/.test(color)||
       !Array.isArray(project.clips)||!Array.isArray(project.tracks)||project.tracks.length>16||
       project.clips.length+values.length>180)return null;
    const fontSize=titleFontSize(project.height);
    if(fontSize===null)return null;
    const texts=values.map(nativeText);
    if(texts.some(v=>v===null||/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/.test(v)))return null;
    const fps=project.fps,frameCount=n=>Math.round(n*fps),aligned=n=>typeof n==='number'&&Number.isFinite(n)&&Math.abs(n*fps-frameCount(n))<=1e-7;
    if(!aligned(at)||at<0)return null;
    const start=frameCount(at),durations=drafts?drafts.map(d=>Object.hasOwn(d,'durationFrames')?d.durationFrames:d.duration*fps):texts.map(()=>3*fps),end=start+durations.reduce((a,b)=>a+b,0);
    if(end>maxTime*fps)return null;
    // Never use a muted/locked/caption/matte or structured PSD track.
    const ids=new Set(project.tracks.map(t=>t?.id));
    if(ids.size!==project.tracks.length||project.tracks.some(t=>typeof t?.id!=='string'||!t.id))return null;
    if(project.clips.some(c=>!c||!ids.has(c.trackId)||!aligned(c.start)||!aligned(c.duration)||c.start<0||c.duration<=0))return null;
    const track=[...project.tracks].reverse().find(t=>t.type==='visual'&&!t.role&&!t.muted&&!t.locked&&!t.psdRaster&&
      !project.clips.some(c=>c.trackMatte?.track===t.id||c.trackId===t.id&&
        frameCount(c.start)<end&&frameCount(c.start)+frameCount(c.duration)>start));
    if(!track&&project.tracks.length>=16)return null;
    let next=start;
    return {trackId:track?.id??null,rows:texts.map((value,i)=>{
      const row={text:value,color:drafts?drafts[i].color:color,fontFamily:font,fontSize:drafts?drafts[i].fontSize:fontSize,start:next/fps,duration:durations[i]/fps};
      next+=durations[i];return row;
    })};
  }
  function singlePlan({value,color='#ffffff',...args}){
    return placementPlan(args,[value],color);
  }
  function sequencePlan({controls,indices,colorIndex=null,...args}){
    if(!Array.isArray(controls)||controls.length>64||!Array.isArray(indices)||indices.length<2||indices.length>8||
       new Set(indices).size!==indices.length||indices.some(i=>!Number.isSafeInteger(i)||i<0||i>=controls.length))return null;
    let color='#ffffff';
    if(colorIndex!==null){
      if(!Number.isSafeInteger(colorIndex)||colorIndex<0||colorIndex>=controls.length)return null;
      const c=controls[colorIndex];
      if(c?.kind!=='declared-color'||c.type!==4||!Array.isArray(c.rgba)||c.rgba.length!==4||c.rgba[3]!==1||
         c.rgba.some(v=>typeof v!=='number'||!Number.isFinite(v)||v<0||v>1)||
         c.swatch!=='#'+c.rgba.slice(0,3).map(v=>Math.floor(v*255+.5).toString(16).padStart(2,'0')).join(''))return null;
      color=c.swatch;
    }
    const values=[...indices].sort((a,b)=>a-b).map(i=>controls[i]?.kind==='text'&&controls[i].type===6?controls[i].value:null);
    return placementPlan(args,values,color);
  }
  // Explicit native values, never inferred from unrelated template sliders or
  // typography. Each eligible inspected literal is still required, and source
  // declaration order is preserved. No archive/project changes during planning.
  function draftPlan({controls,drafts,confirmed,...args}){
    if(confirmed!==true||![24,25,30,50,60].includes(args.project?.fps)||!Array.isArray(controls)||controls.length>64||!Array.isArray(drafts)||
       drafts.length<1||drafts.length>8)return null;
    const seen=new Set();
    for(const d of drafts){
      if(!d||typeof d!=='object'||Array.isArray(d)||Object.keys(d).length!==5||!['color','fontSize','index','text',Object.hasOwn(d,'durationFrames')?'durationFrames':'duration'].every(k=>Object.hasOwn(d,k))||
         !Number.isSafeInteger(d.index)||d.index<0||d.index>=controls.length||seen.has(d.index)||
         controls[d.index]?.kind!=='text'||controls[d.index]?.type!==6||
         nativeText(controls[d.index].value)===null||
         (Object.hasOwn(d,'durationFrames')?(!Number.isSafeInteger(d.durationFrames)||d.durationFrames<1||d.durationFrames>30*args.project.fps):
           (!Number.isSafeInteger(d.duration)||d.duration<1||d.duration>30))||
         !Number.isSafeInteger(d.fontSize)||d.fontSize<16||d.fontSize>240||
         typeof d.color!=='string'||!/^#[0-9a-f]{6}$/.test(d.color)||nativeText(d.text)===null)return null;
      if(/[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/.test(controls[d.index].value))return null;
      seen.add(d.index);
    }
    const ordered=[...drafts].sort((a,b)=>a.index-b.index);
    return placementPlan(args,ordered.map(d=>d.text),'#ffffff',ordered);
  }
  if(typeof module==='object'&&module.exports){module.exports={sequencePlan,singlePlan,draftPlan,titleFontSize,localizedText,localizedControls};return;}
  window.CutStudioMogrtSequencePlan=Object.freeze({sequencePlan,singlePlan,draftPlan,titleFontSize});
  const by=id=>document.getElementById(id);
  const dialog=by('mogrt-dialog'), picker=by('mogrt-file'), notice=by('mogrt-status'), report=by('mogrt-report');
  if(!dialog||!picker||!notice||!report)return;
  const en=()=>by('ui-language')?.value==='en';
  const lang=(ko,english)=>en()?english:ko;
  let request,getContext,addTitle,addSequence,addDraft,opening=null;
  const localeOption=document.createElement('label'), localeToggle=document.createElement('input'), localeLabel=document.createElement('span');
  localeToggle.type='checkbox';localeToggle.id='mogrt-localized-text';localeOption.append(localeToggle,localeLabel);
  picker.closest('label').after(localeOption);
  window.CutStudioMogrtText={mount:({context,add,sequence,draft})=>{getContext=context;addTitle=add;addSequence=sequence;addDraft=draft;}};
  const abort=()=>{const old=request;request=null;old?.abort();};
  const invalidate=()=>{opening=null;abort();};
  const close=()=>{invalidate();dialog.close();};
  const valid=(session,current)=>dialog.open&&opening===session&&request===current;
  const text=(tag,label,parent)=>{
    const node=document.createElement(tag); node.textContent=label; parent.append(node); return node;
  };
  by('mogrt-open').addEventListener('click',()=>{
    invalidate();
    by('mogrt-title').textContent=lang('MOGRT 템플릿 검사','Inspect MOGRT template');
    by('mogrt-hint').textContent=lang('템플릿 선언만 검사해요. 소스 텍스트와 직접 고른 색을 새 제목으로 넣을 수 있어요. MOGRT는 실행·설치하지 않아요.',
      'Inspects template declarations. Optionally create a native title with source text and a swatch you pick. MOGRTs are never run or installed.');
    const captured=getContext?.();opening=Object.freeze({context:captured?Object.freeze({...captured}):null});
    by('mogrt-label').textContent=lang('MOGRT 파일','MOGRT file');
    by('mogrt-close').setAttribute('aria-label',lang('닫기','Close'));
    localeToggle.checked=false;localeLabel.textContent=lang(' 선언된 언어별 소스 텍스트 선택',' Select declared Source Text locales');
    picker.value='';notice.textContent='';report.replaceChildren();dialog.showModal();
  });
  by('mogrt-close').addEventListener('click',close);
  dialog.addEventListener('cancel',invalidate);
  dialog.addEventListener('close',()=>{if(!dialog.open)invalidate();});
  localeToggle.addEventListener('change',()=>{abort();picker.value='';report.replaceChildren();notice.textContent=lang('MOGRT 파일을 다시 선택하세요.','Select the MOGRT file again.');});
  picker.addEventListener('change',async()=>{
    const session=opening;if(!session||!dialog.open)return;
    const context=session.context;
    abort();report.replaceChildren();const file=picker.files[0];picker.value='';
    if(!file)return;
    if(!/\.mogrt$/i.test(file.name)||file.size>16*1024**2){
      notice.textContent=lang('16 MiB 이하의 .mogrt 파일만 검사할 수 있어요.','Select a .mogrt file up to 16 MiB.');return;
    }
    const current=request=new AbortController(), localized=localeToggle.checked;
    notice.textContent=lang('정의를 검사 중…','Inspecting definition…');
    try{
      const response=await fetch(localized?'/api/exchange/mogrt/inspect-localized':'/api/exchange/mogrt/inspect',{method:'POST',headers:{
        'Content-Type':'application/octet-stream','X-Cut-Studio':'local'},body:file,signal:current.signal});
      if(!response.ok)throw Error();
      const data=await response.json();if(!valid(session,current))return;
      text('h3',data.name+' · API '+data.apiVersion,report);
      const list=text('dl','',report);
      // Manual selection only. An exposed color is not automatically related to
      // any particular source text, font, animation or other authored control.
      const selections=new Map();
      const hasEligible=c=>c.kind==='text'&&(localized?Array.isArray(c.localizations)&&c.localizations.some(r=>localizedText(c,r.locale)!==null):nativeText(c.value)!==null);
      const currentText=(c,i)=>localized?localizedText(c,selections.get(i)):nativeText(c.value);
      const swatches=data.controls.filter(c=>c.kind==='declared-color'&&c.rgba[3]===1&&/^#[a-f0-9]{6}$/.test(c.swatch));
      let chooseColor;
      if(swatches.length&&data.controls.some(hasEligible)){
        const label=text('label',lang('새 제목의 글자색을 직접 선택: ','Manually choose the new title color: '),report);
        chooseColor=document.createElement('select');chooseColor.id='mogrt-title-swatch';label.append(chooseColor);
        chooseColor.append(new Option(lang('흰색 기본값','Default white'),''));
        swatches.forEach((c,i)=>chooseColor.append(new Option(c.label+' · '+c.swatch,i)));
        list.before(label);
      }
      const checkboxes=[],draftRows=[];
      let draftButton,draftConsent;
      const refreshDraft=()=>{if(draftButton){const count=draftRows.filter(row=>row.check.checked&&!row.check.disabled).length;draftButton.disabled=!draftConsent.checked||count<1||count>8;}};
      const eligible=data.controls.filter(hasEligible).length;
      const batchAvailable=eligible>=2&&context&&addSequence;
      let batch,selectionCount;
      function refreshBatch(){
        if(!batch)return;
        const count=checkboxes.filter(c=>c.checked).length;
        batch.disabled=count<2||count>8;
        selectionCount.textContent=lang('선택한 텍스트: ','Selected texts: ')+count+' / 8';
      }
      for(const [controlIndex,c] of data.controls.entries()){
        text('dt',c.label||lang('이름 없음','Unnamed control'),list);
        const row=text('dd',c.kind==='text'?(localized?'':c.value):c.kind==='slider'?
          lang('슬라이더','Slider')+' '+c.value+' ('+c.min+'–'+c.max+')':
          c.kind==='declared-color'?lang('선언 색 ','Declared color ')+c.swatch+' · '+lang('알파 ','alpha ')+c.rgba[3]:
          lang('미지원 타입 ','Unsupported type ')+c.type,list);
        if(c.kind==='declared-color'&&/^#[a-f0-9]{6}$/.test(c.swatch)){
          const chip=text('span',' ■',row);chip.style.color=c.swatch;chip.style.opacity=String(c.rgba[3]);chip.setAttribute('aria-hidden','true');
          row.title='RGBA: '+c.rgba.join(', ');
        }
        let updateLocale, input, action, draftRow;
        if(localized&&c.kind==='text'){
          const localeSelect=document.createElement('select');localeSelect.dataset.mogrtSourceLocale=String(controlIndex);
          localeSelect.append(new Option(lang('언어를 직접 선택','Choose exact locale'),''));
          for(const variant of c.localizations||[])localeSelect.append(new Option(variant.locale,variant.locale));
          const label=text('label',lang('소스 텍스트 언어: ','Source Text locale: '),row);label.append(localeSelect);
          const preview=text('p',lang('언어 선택 전에는 제목을 추가하지 않아요.','Choose a locale before adding a title.'),row);
          updateLocale=()=>{
            if(!valid(session,current))return;
            selections.set(controlIndex,localeSelect.value);
            const value=currentText(c,controlIndex);
            preview.textContent=value??lang('선택한 언어는 제목으로 사용할 수 없어요.','The selected locale is not eligible for a title.');
            if(input){input.disabled=value===null;if(value===null)input.checked=false;refreshBatch();}
            if(action)action.disabled=value===null;
            if(draftRow){draftRow.check.checked=false;draftRow.check.disabled=value===null;draftRow.editor.value=value??'';if(draftConsent)draftConsent.checked=false;refreshDraft();}
          };
          localeSelect.addEventListener('change',updateLocale);
        }
        if(hasEligible(c)&&batchAvailable){
          const choice=text('label',lang(' 제목 시퀀스에 선택',' Select for title sequence'),row);
          input=document.createElement('input');input.type='checkbox';input.disabled=localized;
          input.dataset.mogrtSequenceIndex=String(controlIndex);
          choice.prepend(input);checkboxes.push(input);input.addEventListener('change',refreshBatch);
        }
        if(hasEligible(c)&&context&&addDraft){
          const section=text('section','',row);
          const choice=text('label',lang(' 새 제목 초안에 선택',' Select for native title draft'),section);
          const check=document.createElement('input');check.type='checkbox';check.disabled=localized;
          check.dataset.mogrtDraftIndex=String(controlIndex);choice.prepend(check);
          const field=(caption,tag,type,value,key)=>{
            const label=text('label',caption,section),field=document.createElement(tag);
            if(type)field.type=type;field.value=value;field.dataset[key]=String(controlIndex);label.append(field);return field;
          };
          const editor=field(lang('직접 편집할 새 텍스트: ','New text (editable): '),'textarea',null,currentText(c,controlIndex)??'','mogrtDraftText');
          editor.maxLength=240;
          const size=field(lang('새 글자 크기 (16~240 px): ','New font size (16–240 px): '),'input','number','72','mogrtDraftSize');size.min='16';size.max='240';size.step='1';
          const duration=field(lang('새 길이: ','New duration: '),'input','number','3','mogrtDraftDuration');duration.min='1';duration.max='30';duration.step='1';
          const unitLabel=text('label',lang(' 길이 단위: ',' Duration unit: '),section);
          const durationUnit=document.createElement('select');durationUnit.dataset.mogrtDraftDurationUnit=String(controlIndex);
          durationUnit.append(new Option(lang('초 (1~30)','Seconds (1–30)'),'seconds'),
            new Option(lang('프레임 (1~','Frames (1–')+String(30*context.fps)+')','frames'));
          durationUnit.value='seconds';unitLabel.append(durationUnit);
          durationUnit.disabled=![24,25,30,50,60].includes(context.fps);
          const color=field(lang('새 글자색: ','New text color: '),'input','color','#ffffff','mogrtDraftColor');
          draftRow={check,editor,size,duration,durationUnit,color,index:controlIndex};draftRows.push(draftRow);
          const modified=()=>{if(draftConsent)draftConsent.checked=false;refreshDraft();};
          check.addEventListener('change',modified);
          durationUnit.addEventListener('change',()=>{
            duration.max=String(durationUnit.value==='frames'?30*context.fps:30);
            duration.value=''; // Require a new explicit value; never reinterpret seconds as frames.
            modified();
          });
          for(const input of [editor,size,duration,color]){input.addEventListener('input',modified);input.addEventListener('change',modified);}
        }
        if(hasEligible(c)&&context&&addTitle){
          action=text('button',lang('일반 제목으로 추가','Add as plain title'),row);
          action.type='button';action.disabled=localized;action.dataset.mogrtPlainTitle='1';
          action.title=lang('텍스트와 직접 선택한 글자색만 사용해요. 디자인, 글꼴, 애니메이션, 효과는 가져오지 않아요.',
            'Uses the text and any manually chosen swatch. Template layout, font, animation, and effects are not carried over.');
          action.addEventListener('click',()=>{
            if(!valid(session,current))return;
            const swatch=chooseColor?.value?swatches[Number(chooseColor.value)]?.swatch:undefined;
            const value=currentText(c,controlIndex);if(value===null||action.disabled)return;
            if(addTitle(context,value,swatch))close();
            else notice.textContent=lang('프로젝트가 바뀌었거나 제목을 넣을 자리가 없어요.','The project changed or has no room for this title.');
          });
        }
      }
      if(batchAvailable){
        const group=text('section','',report);
        text('p',lang('텍스트 2~8개를 선택하면 선언 순서대로 각 3초씩 현재 캡처한 재생 위치부터 연속 제목을 넣어요. 템플릿의 타이밍·레이아웃은 복원하지 않아요.',
          'Select 2–8 texts to create consecutive 3-second native titles in declaration order, starting at the captured playhead. This does not restore template timing or layout.'),group);
        selectionCount=text('span','',group);
        batch=text('button',lang('선택한 텍스트를 제목 시퀀스로 추가','Add selected texts as title sequence'),group);
        batch.type='button';batch.dataset.mogrtTitleSequence='1';refreshBatch();
        batch.addEventListener('click',()=>{
          if(!valid(session,current)||batch.disabled)return;
          const indices=checkboxes.filter(c=>c.checked).map(c=>Number(c.dataset.mogrtSequenceIndex));
          const selectedColor=chooseColor?.value?swatches[Number(chooseColor.value)]:null;
          const colorIndex=selectedColor?data.controls.indexOf(selectedColor):null;
          if(chooseColor?.value&&!selectedColor)return;
          const controls=localized?localizedControls(data.controls,selections):data.controls;
          if(!controls)return;
          if(addSequence(context,controls,indices,colorIndex))close();
          else notice.textContent=lang('프로젝트 또는 재생 위치가 바뀌었거나 제목 시퀀스를 넣을 자리가 없어요. 아무 제목도 추가하지 않았어요.',
            'The project or playhead changed, or there is no room for this sequence. No titles were added.');
        });
        list.before(group);
      }
      if(draftRows.length){
        const group=text('section','',report);
        text('p',lang('새 제목 초안만 생성합니다. 선택한 소스 텍스트를 직접 편집하고 색·크기·길이를 별도로 지정하세요. 원본 파일은 변경되지 않으며, 원래 글꼴·위치·레이아웃·애니메이션·효과는 가져오지 않습니다.',
          'Creates new native title drafts only. Edit selected source text, color, size and duration independently. The original file is unchanged; its font, position, layout, animation and effects are not imported.'),group);
        const label=text('label',lang(' 원본과 다른 새 제목으로 생성하는 데 동의합니다.',' I agree to create new titles independently of the original design.'),group);
        draftConsent=document.createElement('input');draftConsent.type='checkbox';draftConsent.dataset.mogrtDraftConsent='1';label.prepend(draftConsent);
        draftButton=text('button',lang('선택한 새 제목 초안 적용 (1~8개)','Apply selected native title drafts (1–8)'),group);
        draftButton.type='button';draftButton.dataset.mogrtDraftApply='1';refreshDraft();
        draftConsent.addEventListener('change',refreshDraft);
        draftButton.addEventListener('click',()=>{
          if(!valid(session,current)||draftButton.disabled||!draftConsent.checked)return;
          const controls=localized?localizedControls(data.controls,selections):data.controls;
          const drafts=draftRows.filter(row=>row.check.checked&&!row.check.disabled).map(row=>({
            index:row.index,text:row.editor.value,fontSize:Number(row.size.value),color:row.color.value,
            ...(row.durationUnit.value==='frames'?{durationFrames:Number(row.duration.value)}:
              row.durationUnit.value==='seconds'?{duration:Number(row.duration.value)}:{durationFrames:NaN})
          }));
          if(!controls||!addDraft(context,controls,drafts,true))notice.textContent=lang('초안 값, 프로젝트 또는 제목 위치가 유효하지 않습니다. 아무 제목도 추가하지 않았어요.',
            'Invalid draft values, project or title placement. No titles were added.');
          else close();
        });
        list.before(group);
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
      if(valid(session,current))notice.textContent=lang('이 MOGRT의 정의 형식이나 구조는 지원하지 않아요.','This MOGRT definition or structure is not supported.');
    }
  });
})();
