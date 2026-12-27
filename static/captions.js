
window.CutStudioCaptions=(()=>{
  const codes={menu:['자막 파일','Caption files'],import:['SRT 가져오기','Import SRT'],export:['SRT 내보내기','Export SRT'],title:['자막','Captions'],
    imported:['SRT 자막을 가져왔어요.','SRT captions imported.'],exported:['SRT 자막을 저장했어요.','SRT captions exported.'],
    none:['SRT 내보낼 자막 트랙이 없어요.','No caption track to export.'],
    invalid:['SRT 시간을 읽을 수 없거나 지원 범위를 넘었어요.','Invalid SRT timecode or supported limits exceeded.'],
    noRoom:['새 자막 트랙이나 클립을 추가할 공간이 없어요.','No room for a new caption track or all its clips.'],
    file:['1MB 이하의 UTF-8 SRT 파일을 선택하세요.','Choose a UTF-8 SRT file up to 1 MB.']};
  Object.assign(codes,{
    plainImport:['WebVTT / SBV 가져오기 (문구·시간)','Import WebVTT / SBV (text and timing)'],
    plainFile:['1MB 이하의 UTF-8 VTT 또는 SBV 파일을 선택하세요.','Choose a UTF-8 VTT or SBV file up to 1 MB.'],
    plainInvalid:['시간이 겹치거나 지원하지 않는 형식·스타일이 있습니다. 일반 텍스트 자막만 지원합니다.','Overlapping cues or unsupported timing/style. Only plain text captions are supported.'],
    plainImported:['텍스트 자막을 가져왔어요.','Plain text captions imported.'],
    plainBusy:['다른 편집이나 저장이 진행 중이라 자막을 추가하지 않았어요.','Captions were not added because another edit or save is in progress.'],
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
  // Kept outside the DOM handler so an asynchronous file read can be tested
  // with a delayed File-like mock. No mutation unless the current editor
  // context still matches at the final synchronous insert boundary.
  async function importPlainFile(file,getContext,insert,parsePlain,title){
    if(typeof getContext!=='function')return 'plainBusy';
    const old=getContext();
    if(!old)return 'plainBusy';
    const format=/\.(vtt|sbv)$/i.exec(file?.name||'')?.[1].toLowerCase();
    if(!format||!Number.isSafeInteger(file.size)||file.size>1048576||file.size<=0)return 'plainFile';
    let raw;try{raw=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());}catch{return 'plainFile';}
    let rows;try{rows=parsePlain(raw,old.fps,format);}catch{return 'plainInvalid';}
    const current=getContext();
    if(!current)return 'plainBusy';
    if(current.project!==old.project||current.id!==old.id||current.fps!==old.fps||
      current.revision!==old.revision||current.generation!==old.generation||current.draft!==old.draft)return 'changed';
    // No asynchronous work between admission and insert: drag, save or a
    // project mutation cannot interleave in the same browser JS task.
    return insert(old.id,rows,title)?'plainImported':'noRoom';
  }
  function mount({project,plainContext,insert,applyStyle,notify}){
    const tool=document.querySelector('.top-actions');if(!tool||document.querySelector('#srt-menu'))return;
    const details=make('details');details.id='srt-menu';
    const head=make('summary','SRT'), menu=make('div'), load=make('button'), save=make('button'), style=make('button'), pick=make('input');
    const styles=styleDialog(project,applyStyle,notify);
    const plainLoad=make('button'),plainPick=make('input');
    plainLoad.id='plain-caption-import';plainLoad.type='button';
    plainPick.id='plain-caption-file';plainPick.type='file';plainPick.accept='.vtt,.sbv,text/vtt';plainPick.hidden=true;
    let plainPending=false;
    menu.className='srt-actions';load.type=save.type=style.type='button';style.id='srt-track-style';load.id='srt-import';save.id='srt-export';pick.id='srt-file';pick.type='file';pick.accept='.srt,application/x-subrip';pick.hidden=true;
    function update(){head.title=tr('menu');head.textContent=tr('title');plainLoad.textContent=tr('plainImport');load.textContent=tr('import');save.textContent=tr('export');style.textContent=tr('style');styles.locale();}
    update();window.addEventListener('cutstudio:language',update);
    details.append(head,menu,pick,plainPick);menu.append(load,plainLoad,save,style);tool.insertBefore(details,document.querySelector('#ui-language'));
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
    plainLoad.addEventListener('click',()=>{if(plainPending)return;details.open=false;plainPick.click();});
    plainPick.addEventListener('change',async()=>{
      const f=plainPick.files?.[0];plainPick.value='';if(!f||plainPending)return;
      plainPending=true;plainLoad.disabled=true;
      try{
        const result=await importPlainFile(f,plainContext,insert,window.CutStudioSrt.parsePlain,tr('title'));
        notify(tr(result),result!=='plainImported');
      }catch(e){notify(e.message,true);}
      finally{plainPending=false;plainLoad.disabled=false;}
    });
    save.addEventListener('click',()=>{
      details.open=false;
      const p=project(), output=window.CutStudioSrt.encode(p);
      if(!output){notify(tr('none'),true);return;}
      const uri=URL.createObjectURL(new Blob([output],{type:'application/x-subrip;charset=utf-8'}));
      const a=make('a');a.href=uri;a.download=(p.name.replace(/[\\/:*?"<>|]/g,'_')||'cut-studio')+'.srt';a.click();
      setTimeout(()=>URL.revokeObjectURL(uri),5000);notify(tr('exported'));
    });
  }
  return Object.freeze({mount,importPlainFile});
})();
