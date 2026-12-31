
window.CutStudioCaptions=(()=>{
  const codes={menu:['SRT 자막','SRT captions'],import:['SRT 가져오기','Import SRT'],export:['모든 자막을 SRT 하나로 받기','Download all captions as one SRT'],title:['자막','Captions'],
    imported:['SRT 자막을 가져왔어요.','SRT captions imported.'],exported:['SRT 자막을 저장했어요.','SRT captions exported.'],
    none:['SRT 내보낼 자막 트랙이 없어요.','No caption track to export.'],
    invalid:['SRT 시간을 읽을 수 없거나 지원 범위를 넘었어요.','Invalid SRT timecode or supported limits exceeded.'],
    noRoom:['새 자막 트랙이나 클립을 추가할 공간이 없어요.','No room for a new caption track or all its clips.'],
    file:['1MB 이하의 UTF-8 SRT 파일을 선택하세요.','Choose a UTF-8 SRT file up to 1 MB.']};
  Object.assign(codes,{
    plainImport:['VTT / SBV (텍스트 자막) 가져오기','Import plain-text VTT / SBV'],
    plainFile:['1MB 이하의 UTF-8 VTT 또는 SBV 파일을 선택하세요.','Choose a UTF-8 VTT or SBV file up to 1 MB.'],
    plainInvalid:['겹치는 시간, 태그, 스타일 또는 위치 지정이 없는 텍스트 자막만 지원합니다.','Only plain-text cues without overlaps, markup, styling or positioning are supported.'],
    plainImported:['텍스트 자막을 가져왔어요.','Plain-text captions imported.'],
    plainVttExport:['VTT (텍스트 자막) 내보내기','Export plain-text VTT'],
    plainSbvExport:['SBV (텍스트 자막) 내보내기','Export plain-text SBV'],
    plainExported:['텍스트 자막을 저장했어요.','Plain-text captions exported.'],
    plainExportInvalid:['기본 스타일, 표시된 자막 트랙, 겹치지 않는 시간과 손실 없는 텍스트만 지원합니다. VTT의 & 문자는 지원하지 않아요.','Only default styling, visible tracks, non-overlapping timing and lossless plain text are supported. VTT does not support & in this subset.'],
    style:['자막 트랙 스타일','Caption track style'],
    note:['선택한 트랙의 모든 자막에 적용합니다. MP4에 적용되며 SRT에는 문구와 시간만 저장됩니다.','Applies to all cues on the selected track. MP4 includes styling; SRT keeps only text and timing.'],
    track:['자막 트랙','Caption track'],size:['글자 크기 (px)','Font size (px)'],
    horizontal:['가로 위치 (%)','Horizontal position (%)'],vertical:['세로 위치 (%)','Vertical position (%)'],
    color:['글자 색상','Text color'],spacing:['줄 간격 (px)','Line spacing (px)'],align:['정렬','Alignment'],
    left:['왼쪽','Left'],center:['가운데','Center'],right:['오른쪽','Right'],
    apply:['전체 자막에 적용','Apply to all cues'],cancel:['취소','Cancel'],
    noStyle:['편집할 수 있는 자막 트랙이 없어요.','No editable caption track.'],
    changed:['트랙이나 프로젝트가 바뀌어 적용하지 않았어요.','Nothing was changed because the track or project has changed.'],
    styled:['자막 트랙 전체에 스타일을 적용했어요.','Style applied to the caption track.']
  });
  const tr=k=>codes[k][document.documentElement.lang==='en'?1:0];
  const make=(tag,name)=>{const e=document.createElement(tag);if(name)e.textContent=name;return e;};
  function styleDialog(project,applyStyle,notify){
    const ui=make('dialog'), heading=make('h2'), note=make('p'), form=make('form'), fields={};
    ui.id='caption-style-dialog';heading.id='caption-style-title';ui.setAttribute('aria-labelledby',heading.id);
    form.id='caption-style-form';
    function translated(e,key){e.dataset.captionTranslation=key;return e;}
    translated(heading,'style');translated(note,'note');form.append(heading,note);
    function field(key,input){
      const label=make('label');
      label.append(translated(make('span'),key),input);
      input.name=key;input.required=true;fields[key]=input;form.append(label);
      return input;
    }
    function select(key,choices=[]){
      const input=field(key,make('select'));
      for(const choice of choices){const option=translated(make('option'),choice);option.value=choice;input.append(option);}
      return input;
    }
    function number(key,min,max){
      const input=field(key,make('input'));input.type='number';input.min=min;input.max=max;input.step='1';
    }
    const track=select('track');
    number('size',16,240);number('horizontal',0,100);number('vertical',0,100);
    field('color',make('input')).type='color';number('spacing',0,120);select('align',['left','center','right']);
    const buttons=make('div'),save=translated(make('button'),'apply'),cancel=translated(make('button'),'cancel');
    cancel.type='button';save.type='submit';buttons.append(cancel,save);form.append(buttons);ui.append(form);document.body.append(ui);
    let id=null;
    function locale(){for(const el of ui.querySelectorAll('[data-caption-translation]'))el.textContent=tr(el.dataset.captionTranslation);}
    cancel.addEventListener('click',()=>ui.close());
    ui.addEventListener('close',()=>{id=null;});
    function refill(){
      const p=project(),cue=p.clips.find(c=>c.trackId===track.value&&c.kind==='text');
      if(!cue)return;
      fields.size.value=cue.fontSize??Math.max(24,Math.round(p.height*.052));
      fields.horizontal.value=Math.round((cue.x??.5)*100);
      fields.vertical.value=Math.round((cue.y??.83)*100);
      fields.color.value=cue.color??'#ffffff';
      fields.spacing.value=cue.lineSpacing??8;
      fields.align.value=cue.textAlign??'center';
    }
    track.addEventListener('change',refill);
    form.addEventListener('submit',e=>{
      e.preventDefault();if(!form.reportValidity())return;
      const style={fontSize:+fields.size.value,x:+fields.horizontal.value/100,y:+fields.vertical.value/100,
        color:fields.color.value,lineSpacing:+fields.spacing.value,textAlign:fields.align.value};
      if(!applyStyle(id,track.value,style)){notify(tr('changed'),true);ui.close();return;}
      ui.close();notify(tr('styled'));
    });
    return {locale,open(){
      if(ui.open)return;
      const p=project(), ids=new Set(p.clips.filter(c=>c.kind==='text').map(c=>c.trackId));
      const tracks=p.tracks.filter(t=>t.role==='caption'&&!t.locked&&ids.has(t.id));
      if(!tracks.length){notify(tr('noStyle'),true);return;}
      id=p.id;
      track.replaceChildren(...tracks.map(t=>{const o=make('option',t.name);o.value=t.id;return o;}));
      refill();ui.showModal();
    }};
  }
  function mount({project,insert,applyStyle,notify}){
    const tool=document.querySelector('.top-actions');if(!tool||document.querySelector('#srt-menu'))return;
    const details=make('details');details.id='srt-menu';
    const head=make('summary','SRT'), menu=make('div'), load=make('button'), save=make('button'), style=make('button'), pick=make('input');
    const styles=styleDialog(project,applyStyle,notify);
    const plainLoad=make('button'),plainPick=make('input');plainLoad.type='button';plainLoad.id='plain-caption-import';plainPick.id='plain-caption-file';plainPick.type='file';plainPick.accept='.vtt,.sbv,text/vtt';plainPick.hidden=true;
    const plainVttSave=make('button'),plainSbvSave=make('button');
    plainVttSave.type=plainSbvSave.type='button';plainVttSave.id='plain-caption-vtt-export';plainSbvSave.id='plain-caption-sbv-export';
    let plainGeneration=0;
    menu.className='srt-actions';load.type=save.type=style.type='button';style.id='srt-track-style';load.id='srt-import';save.id='srt-export';pick.id='srt-file';pick.type='file';pick.accept='.srt,application/x-subrip';pick.hidden=true;
    function update(){head.title=tr('menu');load.textContent=tr('import');plainLoad.textContent=tr('plainImport');save.textContent=tr('export');plainVttSave.textContent=tr('plainVttExport');plainSbvSave.textContent=tr('plainSbvExport');style.textContent=tr('style');styles.locale();}
    update();window.addEventListener('cutstudio:language',update);
    details.append(head,menu,pick,plainPick);menu.append(load,plainLoad,save,plainVttSave,plainSbvSave,style);tool.insertBefore(details,document.querySelector('#ui-language'));
    style.addEventListener('click',()=>{details.open=false;styles.open();});
    load.addEventListener('click',()=>{details.open=false;pick.click();});
    pick.addEventListener('change',async()=>{
      const f=pick.files?.[0];pick.value='';if(!f)return;
      const old=project();
      try{
        if(f.size>1048576||!f.name.toLowerCase().endsWith('.srt'))throw Error(tr('file'));
        let raw;try{raw=new TextDecoder('utf-8',{fatal:true}).decode(await f.arrayBuffer());}catch{throw Error(tr('file'));}
        let rows;try{rows=window.CutStudioSrt.parse(raw,old.fps);}catch{throw Error(tr('invalid'));}
        if(project().id!==old.id)return;
        if(!insert(old.id,rows,tr('title')))throw Error(tr('noRoom'));
        notify(tr('imported'));
      }catch(e){notify(e.message,true);}
    });
    plainLoad.addEventListener('click',()=>{details.open=false;plainPick.click();});
    plainPick.addEventListener('change',async()=>{
      const f=plainPick.files?.[0];plainPick.value='';const generation=++plainGeneration;if(!f)return;
      const old=project(),id=old.id,fps=old.fps;
      try{
        const format=/\.(vtt|sbv)$/i.exec(f.name)?.[1].toLowerCase();
        if(!['vtt','sbv'].includes(format)||!Number.isSafeInteger(f.size)||f.size<=0||f.size>1048576)throw Error(tr('plainFile'));
        let raw;try{const bytes=await f.arrayBuffer();if(bytes.byteLength!==f.size)throw Error();raw=new TextDecoder('utf-8',{fatal:true}).decode(bytes);}catch{throw Error(tr('plainFile'));}
        if(generation!==plainGeneration||project()!==old||project().id!==id||project().fps!==fps)return;
        let rows;try{rows=window.CutStudioSrt.parsePlainTimed(raw,format,fps);}catch{throw Error(tr('plainInvalid'));}
        if(!insert(id,rows,tr('title')))throw Error(tr('noRoom'));
        notify(tr('plainImported'));
      }catch(e){if(generation===plainGeneration&&project()===old&&project().id===id&&project().fps===fps)notify(e.message,true);}
    });
    for(const [button,format,mime] of [[plainVttSave,'vtt','text/vtt'],[plainSbvSave,'sbv','text/plain']]){
      button.addEventListener('click',()=>{
        details.open=false;
        const p=project();let output;
        try{output=window.CutStudioSrt.encodePlainTimed(p,format);}catch{notify(tr('plainExportInvalid'),true);return;}
        if(!output){notify(tr('none'),true);return;}
        const uri=URL.createObjectURL(new Blob([output],{type:mime+';charset=utf-8'}));
        const a=make('a');a.href=uri;a.download=(p.name.replace(/[\\/:*?"<>|]/g,'_')||'cut-studio')+'.'+format;a.click();
        setTimeout(()=>URL.revokeObjectURL(uri),5000);notify(tr('plainExported'));
      });
    }
    save.addEventListener('click',()=>{
      details.open=false;
      const p=project(), output=window.CutStudioSrt.encode(p);
      if(!output){notify(tr('none'),true);return;}
      const uri=URL.createObjectURL(new Blob([output],{type:'application/x-subrip;charset=utf-8'}));
      const a=make('a');a.href=uri;a.download=(p.name.replace(/[\\/:*?"<>|]/g,'_')||'cut-studio')+'.srt';a.click();
      setTimeout(()=>URL.revokeObjectURL(uri),5000);notify(tr('exported'));
    });
  }
  return Object.freeze({mount});
})();
