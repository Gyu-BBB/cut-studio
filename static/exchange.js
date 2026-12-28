/* Local bounded FCP 7 exchange. No network references from XML are fetched. */
window.CutStudioExchange=Object.freeze({mount({api,json,notify,getProject,loadProject,openUnsavedProject,safeToChange}){
  const tr=(ko,en)=>document.documentElement.lang==='en'?en:ko;
  const toolbar=document.querySelector('.top-actions');
  if(!toolbar||document.getElementById('exchange-menu'))return;
  const host=document.createElement('details');host.id='exchange-menu';host.style.position='relative';
  const summary=document.createElement('summary');summary.style.cssText='cursor:pointer;white-space:nowrap;padding:6px 7px;border:1px solid #343740;border-radius:7px;font-size:11px';
  const list=document.createElement('div');list.style.cssText='position:absolute;z-index:20;right:0;top:calc(100% + 6px);display:grid;gap:5px;padding:7px;min-width:155px;background:#1e1f27;border:1px solid #494855;border-radius:8px;box-shadow:0 12px 28px #0008';
  const buttons=['export','import'].map(()=>{const b=document.createElement('button');b.type='button';list.append(b);return b;});
  const picker=document.createElement('input');picker.type='file';picker.accept='.xml,text/xml,application/xml';picker.hidden=true;
  const linkedButton=document.createElement('button');linkedButton.type='button';linkedButton.id='xml-editable-audio-import';
  const linkedPicker=document.createElement('input');linkedPicker.type='file';linkedPicker.id='xml-editable-audio-file';
  linkedPicker.accept=picker.accept;linkedPicker.hidden=true;
  const linkedExport=document.createElement('button');linkedExport.type='button';linkedExport.id='xml-editable-audio-export';
  list.append(linkedButton,linkedExport);
  host.append(summary,list,picker,linkedPicker);toolbar.insertBefore(host,document.querySelector('#ui-language')||null);
  const refresh=()=>{
    summary.textContent='XML';summary.title=tr('프로젝트 교환 (FCP 7 XML)','Project exchange (FCP 7 XML)');
    buttons[0].textContent=tr('컷·제목·마커 XML 내보내기','Export cuts, titles and markers XML');buttons[1].textContent=tr('컷·제목·마커 XML 가져오기','Import cuts, titles and markers XML');
    linkedButton.textContent=tr('XML 연결 오디오를 별도 트랙으로 가져오기','Import XML with separate linked audio');
    linkedExport.textContent=tr('연결 오디오 포함 XML 내보내기','Export XML with linked audio');
    linkedButton.title=tr('정확히 일치하는 영상·음성을 편집 가능한 별도 트랙으로 가져와요.','Import exactly matching linked picture and sound as separate editable tracks.');
  };
  refresh();window.addEventListener('cutstudio:language',refresh);
  const safeFilename=s=>String(s).replace(/[\\/:*?"<>|\u0000-\u001f]/g,'_').slice(0,80)||'cut-studio';
  const handleError=e=>notify(e?.message||String(e),true);
  const originLabel=p=>{
    const stamp=p?.aafTimecode, fps=stamp?.fps, start=stamp?.startFrame;
    if(![24,25,30].includes(fps)||fps!==p.fps||!Number.isSafeInteger(start)||start<=0||start>=86400*fps)return '';
    const seconds=Math.floor(start/fps);
    const time=[Math.floor(seconds/3600),Math.floor(seconds/60)%60,seconds%60,start%fps].map(n=>String(n).padStart(2,'0')).join(':');
    return tr('보존되는 시퀀스 시작 타임코드 (NDF, 컷 위치는 상대 시간 유지): ','Preserved sequence start timecode (NDF, cut positions stay relative): ')+time+' · '+fps+' fps';
  };
  const xmlWarnings=report=>{
    const labels={
      'title-generator':['미지원 제목 생성기 또는 문구','Unsupported title generator or text'],
      'title-style':['제목 글꼴 스타일','Title font style'],
      'title-font':['미지원 제목 글꼴 이름','Unsupported title font label'],
      'title-size':['제목 크기 범위','Title size outside supported range'],
      'title-alignment':['제목 정렬','Title alignment'],
      'title-color':['제목 색상','Title color'],
      'title-alpha':['제목 색상의 알파','Title color alpha'],
      'title-layout':['제목 위치·캡션 역할 또는 추가 스타일','Title layout, caption role or extra styling'],
      'title-other':['추가 제목 매개변수 또는 효과','Additional title parameters or effects'],
      'disabled-clip':['비활성 클립','Disabled clips'],
      'audio-filter':['미지원 오디오 클립 효과','Unsupported audio clip effects'],
      'video-filter':['미지원 영상 클립 효과','Unsupported video clip effects'],
      'linked-audio':['분리한 원본 오디오 클립','Detached source audio clips'],
      'track-mix':['트랙 믹스·솔로 설정','Track mix or solo settings'],
      'markers':['마커','Markers'],
      'xml-point-markers':['미지원 범위 또는 위치의 시퀀스 마커','Unsupported range or out-of-bounds sequence markers'],
      'xml-marker-annotations':['마커 색상·설명','Marker colors or comments'],
      'xml-clip-markers':['클립·소스에 붙은 마커','Clip or source markers'],
      'xml-sequence-tail':['마지막 지원 컷 이후의 시퀀스 빈 구간','Sequence tail after the last supported clip'],
      'export-range':['별도 내보내기 범위','Separate export range'],
      'other-clips':['제외되는 다른 클립','Other clips omitted'],
      'local-media-paths':['이 컴퓨터의 원본 경로 포함','Local source paths included'],
      'video-effects':['영상 효과·전환이 빠지는 컷','Cuts losing visual effects or transitions'],
      'source-audio':['원본 오디오가 빠지는 컷','Cuts losing source audio'],
      'audio-edits':['오디오 믹스·효과가 빠지는 컷','Cuts losing audio mix or effects'],
    };
    return Object.entries(report??{}).filter(([k,v])=>labels[k]&&Number.isInteger(v)&&v>0)
      .map(([k,v])=>'• '+tr(...labels[k])+': '+v);
  };
  const exportXml=async(linked)=>{
    const p=getProject();host.open=false;
    try{
      const reply=await json(linked?'/api/exchange/export-linked':'/api/exchange/export',p);
      if(getProject().id!==p.id)return;
      const report=xmlWarnings(reply.omittedItems);
      if(report.length&&!window.confirm(tr('다음 항목이 제외된 XML을 다운로드할까요?','Download the XML without these items?')+'\n'+report.join('\n')))return;
      const url=URL.createObjectURL(new Blob([reply.xml],{type:'application/xml;charset=utf-8'}));
      const a=document.createElement('a');a.download=safeFilename(p.name)+'-cuts.xml';a.href=url;a.click();
      setTimeout(()=>URL.revokeObjectURL(url),5000);
      const message=report.length?tr('알림의 미지원 항목을 제외하고 XML을 내보냈어요.','XML exported without the listed unsupported items.'):tr('컷·제목·마커 XML을 내보냈어요.','Cuts, titles and markers XML exported.');
      const origin=originLabel(p);notify(origin?message+' '+origin:message);
    }catch(e){handleError(e);}
  };
  buttons[0].addEventListener('click',()=>exportXml(false));
  linkedExport.addEventListener('click',()=>exportXml(true));
  buttons[1].addEventListener('click',()=>{host.open=false;picker.click();});
  linkedButton.addEventListener('click',()=>{host.open=false;linkedPicker.click();});
  const importXml=async(input,preserveLinkedAudio)=>{
    const file=input.files?.[0];input.value='';if(!file)return;
    if(file.size>1_500_000){notify(tr('XML 파일은 1.5MB 이하만 지원해요.','XML must be no larger than 1.5 MB.'),true);return;}
    const p=getProject();
    try{
      const result=await json('/api/exchange/import',{xml:await file.text(),assetIds:p.assets.map(a=>a.id),preserveLinkedAudio});
      if(getProject().id!==p.id)return;
      const warning=xmlWarnings(result.omittedItems);
      const omission=warning.length?'\n'+tr('가져오지 않는 항목:','Items not imported:')+'\n'+warning.join('\n'):'';
      const origin=originLabel(result.project);
      if(!window.confirm(tr('이 XML을 별도의 새 프로젝트로 열까요? 원래 프로젝트는 덮어쓰지 않아요.','Open this XML as a new project? The original will not be overwritten.')+(origin?'\n'+origin:'')+omission)||!safeToChange())return;
      const saved=await json('/api/save',result.project);
      loadProject(saved.project);
      notify(tr('XML 컷과 지원하는 제목·마커를 새 프로젝트로 가져왔어요.','Imported XML cuts and supported titles and markers as a new project.'));
    }catch(e){handleError(e);}
  };
  picker.addEventListener('change',()=>importXml(picker,false));
  linkedPicker.addEventListener('change',()=>importXml(linkedPicker,true));
  let busy=false;
  const otio=document.createElement('button');otio.type='button';otio.dataset.action='export-otio';list.append(otio);
  function otioWords(){otio.textContent=tr('영상 컷 OTIO 내보내기','Export video cuts OTIO');}
  otioWords();window.addEventListener('cutstudio:language',otioWords);
  otio.addEventListener('click',async()=>{
    const p=getProject();host.open=false;
    try{
      const reply=await json('/api/exchange/otio/export',p);
      if(getProject().id!==p.id)return;
      const origin=originLabel(p);
      if(!window.confirm(tr(
        'OTIO는 단일 무음 영상 트랙의 컷과 이 컴퓨터의 원본 파일 경로를 포함합니다. 다른 컴퓨터에서는 원본을 다시 연결해야 할 수 있어요. 파일을 저장할까요?',
        'OTIO includes cuts from one silent video track and original file paths on this computer. Another computer may need relinking. Save the file?')+(origin?'\n'+origin:'')))return;
      const url=URL.createObjectURL(new Blob([reply.otio],{type:'application/json;charset=utf-8'}));
      const link=document.createElement('a');link.download=safeFilename(p.name)+'-cuts.otio';link.href=url;link.click();
      setTimeout(()=>URL.revokeObjectURL(url),5000);
      notify(tr('영상 컷 OTIO를 내보냈어요.','Video cuts OTIO exported.'));
    }catch(e){handleError(e);}
  });
  const otioImport=document.createElement('button');otioImport.type='button';otioImport.dataset.action='import-otio';
  const otioPicker=document.createElement('input');otioPicker.type='file';otioPicker.accept='.otio';otioPicker.hidden=true;
  list.append(otioImport);host.append(otioPicker);
  const refreshOtioImport=()=>{otioImport.textContent=tr('영상 컷 OTIO 가져오기','Import video cuts OTIO');};
  refreshOtioImport();window.addEventListener('cutstudio:language',refreshOtioImport);
  otioImport.addEventListener('click',()=>{if(!busy){host.open=false;otioPicker.click();}});
  otioPicker.addEventListener('change',async()=>{
    const file=otioPicker.files?.[0];otioPicker.value='';if(!file||busy)return;
    if(file.size>1_000_000){notify(tr('OTIO 파일은 1MB 이하만 지원해요.','OTIO must be no larger than 1 MB.'),true);return;}
    busy=true;
    try{
      const {id,fps,width,height,assets}=getProject();
      const assetIds=assets.map(a=>a.id);
      const reply=await json('/api/exchange/otio/import-preview',{otio:await file.text(),fps,width,height,assetIds});
      const latest=getProject();
      if(latest.id!==id||latest.fps!==fps||latest.width!==width||latest.height!==height||
          JSON.stringify(latest.assets.map(a=>a.id))!==JSON.stringify(assetIds))return;
      const summary=tr('단일 무음 영상 트랙을 새 프로젝트로 가져올까요? 원래 프로젝트는 덮어쓰지 않아요.',
        'Import one silent video track as a new project? The original will not be overwritten.');
      const details=tr('컷 / 공백 / 전체 프레임: ','Cuts / gaps / total frames: ')+
        [reply.cuts,reply.gaps,reply.frames].join(' / ')+' ('+reply.project.fps+' FPS)';
      const origin=originLabel(reply.project);
      if(!window.confirm(summary+'\n'+details+(origin?'\n'+origin:''))||!safeToChange())return;
      const saved=await json('/api/save',reply.project);loadProject(saved.project);
      notify(tr('OTIO 영상 컷을 새 프로젝트로 가져왔어요.','Imported OTIO video cuts as a new project.'));
    }catch(e){handleError(e);}
    finally{busy=false;}
  });
  // Strict documented elementary MLT, not a general Kdenlive project reader.
  const mltOpen=document.createElement('button'),mltFile=document.createElement('input');
  mltOpen.type='button';mltOpen.id='mlt-elementary-open';mltFile.type='file';mltFile.accept='.mlt,.xml';mltFile.hidden=true;
  const mltOpenV2=document.createElement('button');mltOpenV2.type='button';mltOpenV2.id='mlt-native-profile-open';
  const MLT_V1='cut-studio-mlt-elementary-v1',MLT_V2='cut-studio-mlt-elementary-native-profiles-v2';
  let mltImportForm=MLT_V1;list.append(mltOpen,mltOpenV2);host.append(mltFile);
  const mltDialog=document.createElement('dialog'),mltTitle=document.createElement('h2'),mltStatus=document.createElement('p'),mltFields=document.createElement('div'),mltApply=document.createElement('button'),mltClose=document.createElement('button');
  mltDialog.id='mlt-elementary-dialog';mltTitle.id='mlt-elementary-heading';mltDialog.setAttribute('aria-labelledby',mltTitle.id);
  mltDialog.style.cssText='width:min(580px,95vw);background:#1e1f27;color:#e9edf3;border:1px solid #494855;padding:16px';
  mltStatus.setAttribute('role','status');mltApply.type=mltClose.type='button';mltApply.disabled=true;
  mltApply.id='mlt-elementary-apply';mltClose.id='mlt-elementary-close';mltFields.id='mlt-elementary-sources';
  mltDialog.append(mltTitle,mltStatus,mltFields,mltApply,mltClose);document.body.append(mltDialog);
  let mltTicket=0,mltReview=null,mltBusy=false,mltState='idle';
  const mltCurrent=()=>{const p=getProject();return JSON.stringify([p.id,p.fps,p.width,p.height,p.assets.map(a=>[a.id,a.name,a.type,a.hasAudio])]);};
  function mltReadyText(r){return tr('원본 번호별로 동일한 무음 영상을 직접 선택하세요. 리치 Kdenlive 프로젝트는 지원하지 않아요. 원본 동일성 및 화면·공백 렌더링은 미검증입니다.','Select the corresponding silent video for every source ordinal. Rich Kdenlive projects are unsupported. Source identity and picture/gap rendering are unverified.')+'\n'+tr('컷 / 공백 / 전체 프레임: ','Cuts / gaps / total frames: ')+[r.cuts.length,r.gapCount,r.frames].join(' / ')+' · '+r.fps+' fps';}
  function mltWords(){
    mltOpen.textContent=tr('기본 MLT 영상 컷 가져오기','Import elementary MLT picture cuts');
    mltOpenV2.textContent=tr('네이티브 해상도·50/60fps MLT 컷 가져오기','Import native-size / 50–60fps MLT cuts');mltTitle.textContent=mltImportForm===MLT_V2?mltOpenV2.textContent:mltOpen.textContent;
    mltApply.textContent=tr('선택 원본 확인 및 열기','Verify sources and open');mltClose.textContent=tr('닫기','Close');
    if(mltState==='checking')mltStatus.textContent=tr('구조 확인 중…','Checking structure…');
    if(mltState==='ready'&&mltReview)mltStatus.textContent=mltReadyText(mltReview.report);
    if(mltState==='probing')mltStatus.textContent=tr('선택 영상의 프레임 확인 중…','Checking selected video frame clocks…');
    if(mltState==='bad')mltStatus.textContent=tr('지원하는 기본 MLT 형식 또는 선택 영상을 확인하지 못했어요.','Could not verify the supported elementary MLT format or selected sources.');
    for(const label of mltFields.querySelectorAll('label[data-mlt-source]'))label.firstChild.textContent=tr('원본 ','Source ')+label.dataset.mltSource+' · '+label.dataset.frames+tr(' 프레임',' frames')+' ';
    for(const option of mltFields.querySelectorAll('option[value=""]'))option.textContent=tr('직접 선택','Choose explicitly');
  }
  function mltReset(){mltTicket++;mltReview=null;mltBusy=false;mltState='idle';mltFields.replaceChildren();mltApply.disabled=true;mltClose.disabled=false;mltStatus.textContent='';}
  mltWords();window.addEventListener('cutstudio:language',mltWords);
  const chooseMltForm=form=>{if(!document.querySelector('dialog[open]')){mltImportForm=form;host.open=false;mltFile.click();}};
  mltOpen.addEventListener('click',()=>chooseMltForm(MLT_V1));mltOpenV2.addEventListener('click',()=>chooseMltForm(MLT_V2));
  mltDialog.addEventListener('close',()=>{if(!mltDialog.open)mltReset();});
  mltDialog.addEventListener('cancel',e=>{if(mltBusy)e.preventDefault();});
  mltClose.addEventListener('click',()=>{if(!mltBusy){mltReset();mltDialog.close();}});
  mltFile.addEventListener('change',async()=>{
    const file=mltFile.files?.[0];mltFile.value='';if(!file||document.querySelector('dialog[open]'))return;
    mltReset();const t=mltTicket,snapshot=mltCurrent(),form=mltImportForm;mltState='checking';mltWords();mltDialog.showModal();
    const current=()=>t===mltTicket&&mltDialog.open&&mltCurrent()===snapshot;
    try{
      if(!/\.(mlt|xml)$/i.test(file.name)||!file.size||file.size>131072)throw Error();
      const bytes=new Uint8Array(await file.arrayBuffer());if(bytes.length!==file.size||!current())return;
      let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
      const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)),b=>b.toString(16).padStart(2,'0')).join('');
      const body={profile:form,projectBase64:btoa(binary),projectSha256:digest};if(!current())return;
      const report=await json('/api/exchange/mlt-elementary/inspect',body);if(!current())return;
      if(report.profile!==form||report.projectSha256!==digest||!Array.isArray(report.sources)||!report.sources.length||report.sources.length>4)throw Error();
      const candidates=getProject().assets.filter(a=>a.type==='video'&&a.hasAudio===false);
      const selects=[];
      for(const src of report.sources){
        const label=document.createElement('label'),text=document.createTextNode(''),select=document.createElement('select');
        label.dataset.mltSource=String(src.sourceOrdinal);label.dataset.frames=String(src.declaredFrames);label.style.display='block';
        const placeholder=document.createElement('option');placeholder.value='';select.append(placeholder);
        for(const a of candidates){const o=document.createElement('option');o.value=a.id;o.textContent=a.name||a.id;select.append(o);}
        select.addEventListener('change',()=>{const values=selects.map(s=>s.value);mltApply.disabled=mltBusy||!current()||values.some(v=>!v)||new Set(values).size!==values.length;});
        label.append(text,select);mltFields.append(label);selects.push(select);
      }
      mltReview={body,report,snapshot,selects,t};mltState='ready';mltWords();
    }catch{if(current()){mltState='bad';mltWords();}}
  });
  mltApply.addEventListener('click',async()=>{
    const r=mltReview;if(!r||mltBusy||!mltDialog.open||r.t!==mltTicket||mltCurrent()!==r.snapshot)return;
    const ids=r.selects.map(s=>s.value);if(ids.some(v=>!v)||new Set(ids).size!==ids.length)return;
    if(!window.confirm(tr('직접 선택한 원본의 프레임·해상도만 확인합니다. 원본 경로는 읽지 않으며, 동일한 미디어라는 사실과 공백 배경·화면 일치는 직접 판단해야 합니다. 계속할까요?','Verify only the selected media frame clock and dimensions. Original paths are not read; exact source identity and gap/picture rendering are your responsibility. Continue?')))return;
    mltBusy=true;mltApply.disabled=true;mltClose.disabled=true;for(const s of r.selects)s.disabled=true;mltState='probing';mltWords();
    const current=()=>r===mltReview&&r.t===mltTicket&&mltDialog.open&&mltCurrent()===r.snapshot;
    try{
      const mapping=r.report.sources.map((s,i)=>({sourceOrdinal:s.sourceOrdinal,assetId:ids[i]}));
      const reply=await json('/api/exchange/mlt-elementary/preview',{...r.body,mapping,assetIds:getProject().assets.map(a=>a.id),acknowledged:true});
      if(!current()||reply.profile!==r.body.profile||reply.projectSha256!==r.body.projectSha256||!reply.project||reply.projectSaved!==false)return;
      if(!window.confirm(tr('검증한 컷을 별도의 새 편집 프로젝트로 열까요? 저장된 프로젝트 파일은 생성하지 않으므로 직접 저장하세요. 기존 자동 복구 사본은 남을 수 있으며 현재 프로젝트를 덮어쓰지 않아요.','Open verified cuts in a separate new editable project? Save manually; the existing recovery mechanism may keep a draft, but no saved project is created or overwritten.'))||!safeToChange()||!current())return;
      if(typeof openUnsavedProject!=='function')throw Error();
      mltReset();mltDialog.close();openUnsavedProject(reply.project);notify(tr('기본 MLT 영상 컷을 새 프로젝트로 열었어요.','Opened elementary MLT picture cuts as a new project.'));
    }catch{if(current()){mltState='bad';mltWords();}}
    finally{if(r===mltReview&&r.t===mltTicket&&mltDialog.open){if(!current()){mltReset();mltDialog.close();}else{mltBusy=false;mltClose.disabled=false;for(const s of r.selects)s.disabled=false;mltApply.disabled=false;if(mltState==='probing'){mltState='ready';mltWords();}}}}
  });
  const mltExport=document.createElement('button');mltExport.type='button';mltExport.id='mlt-elementary-export';list.append(mltExport);
  const mltExportV2=document.createElement('button');mltExportV2.type='button';mltExportV2.id='mlt-native-profile-export';list.append(mltExportV2);
  const mltExportWords=()=>{mltExport.textContent=tr('기본 MLT 영상 컷 내보내기','Export elementary MLT picture cuts');mltExportV2.textContent=tr('네이티브 해상도·50/60fps MLT 컷 내보내기','Export native-size / 50–60fps MLT cuts');};
  mltExportWords();window.addEventListener('cutstudio:language',mltExportWords);
  let mltExportBusy=false;
  const exportMltForm=async form=>{
    if(mltExportBusy||document.querySelector('dialog[open]'))return;
    host.open=false;mltExportBusy=true;mltExport.disabled=mltExportV2.disabled=true;
    try{
      const snapshot=JSON.stringify(getProject()),p=JSON.parse(snapshot);
      const current=()=>JSON.stringify(getProject())===snapshot;
      const ids=[...new Set(p.clips.map(c=>c.assetId))];
      if(p.tracks.length!==1||p.tracks[0].type!=='visual'||!ids.length||ids.length>4||p.assets.length!==ids.length||p.clips.some(c=>c.kind!=='video')
        ||ids.some(id=>!p.assets.some(a=>a.id===id&&a.type==='video'&&a.hasAudio===false)))throw Error();
      const mapping=[];
      for(const id of ids){
        const name=p.assets.find(a=>a.id===id).name||id;
        const resource=window.prompt(tr('선택 원본에 사용할 영문 파일명(MP4/MOV, 경로 없이 직접 지정): ','Enter a basename (MP4/MOV, no path) for selected source: ')+name,'');
        if(resource===null||!current())return;
        if(!/^[A-Za-z0-9_-]{1,80}\.(mp4|mov)$/i.test(resource)||mapping.some(r=>r.resource.toLowerCase()===resource.toLowerCase()))throw Error();
        mapping.push({assetId:id,resource});
      }
      if(!window.confirm(tr('무음 영상의 컷과 공백 타이밍만 내보냅니다. 프로젝트·트랙 이름, ID, 미디어 메타데이터 및 원본 파일 자체는 포함되지 않습니다. 지정한 이름의 영상 파일을 직접 준비해야 하며 Kdenlive 호스트 및 렌더링 일치는 미검증입니다. 계속할까요?','Export only silent picture cuts and gap timing. Project/track names, IDs, media metadata and the source files themselves are not included. Prepare media with the specified basenames yourself. Kdenlive host and rendering parity are unverified. Continue?'))||!current())return;
      const reply=await json('/api/exchange/mlt-elementary/export',{profile:form,project:p,mapping,acknowledged:true});
      if(!current())return;
      if(reply.profile!==form||typeof reply.xml!=='string'||reply.hostVerified!==false||reply.renderParityVerified!==false||
        reply.selectedSourceClockVerified!==true||reply.sourceLabelsOperatorDeclared!==true||reply.originalPathsUsed!==false||reply.projectSaved!==false)throw Error();
      const url=URL.createObjectURL(new Blob([reply.xml],{type:'application/xml;charset=utf-8'}));
      const a=document.createElement('a');a.download='picture-cuts.mlt';a.href=url;a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);
      notify(tr('기본 MLT 영상 컷을 내보냈어요.','Exported elementary MLT picture cuts.'));
    }catch{notify(tr('지원하는 기본 MLT 컷 또는 선택 원본을 확인하지 못했어요.','Could not verify supported elementary MLT cuts or selected sources.'),true);}
    finally{mltExportBusy=false;mltExport.disabled=mltExportV2.disabled=false;}
  };
  mltExport.addEventListener('click',()=>exportMltForm(MLT_V1));mltExportV2.addEventListener('click',()=>exportMltForm(MLT_V2));
  const premiere=document.createElement('button');premiere.type='button';premiere.id='premiere-cut-import';list.append(premiere);
  const premiereOut=document.createElement('button');premiereOut.type='button';premiereOut.id='premiere-cut-export';list.append(premiereOut);
  function mountUxpManifestInspector(hostName,prefix,photoshop,versions){
    const uxpButton=document.createElement('button');uxpButton.type='button';uxpButton.id=prefix+'-assess';list.append(uxpButton);
    const uxpPicker=document.createElement('input');uxpPicker.type='file';uxpPicker.id=prefix+'-manifest-file';
    uxpPicker.accept='.json,application/json';uxpPicker.hidden=true;host.append(uxpPicker);
    const uxpDialog=document.createElement('dialog');uxpDialog.id=prefix+'-dialog';
    uxpDialog.setAttribute('aria-labelledby',prefix+'-title');
    uxpDialog.style.cssText='width:min(540px,95vw);background:#1e1f27;color:#e9edf3;border:1px solid #494855;padding:16px';
    const uxpTitle=document.createElement('h2');uxpTitle.id=prefix+'-title';
    const uxpStatus=document.createElement('p');uxpStatus.id=prefix+'-status';uxpStatus.setAttribute('role','status');
    const uxpReport=document.createElement('ul');uxpReport.id=prefix+'-report';
    const uxpClose=document.createElement('button');uxpClose.type='button';uxpClose.id=prefix+'-close';
    uxpDialog.append(uxpTitle,uxpStatus,uxpReport,uxpClose);document.body.append(uxpDialog);
    let uxpSerial=0,uxpResult=null;
    function showUxp(result){
      uxpReport.replaceChildren();
      const rows=[
        ['minimumHostVersion',tr('최소 '+hostName+' 버전','Minimum '+hostName+' version'),result.minimumHostVersion],
        ['panelCount',tr('패널','Panels'),result.panelCount],['commandCount',tr('명령','Commands'),result.commandCount],
        ['localFilesDeclared',tr('선언한 로컬 파일 범위','Declared local file scope'),result.localFilesDeclared],
        ['networkDeclared',tr('선언한 네트워크 범위','Declared network scope'),result.networkDeclared],
        ['listedDomainCount',tr('선언한 도메인 수','Declared domain count'),result.listedDomainCount],
        ['alternative',tr('별도 대안','Separate alternative'),photoshop?tr('컷 스튜디오 레이어 수동 편집','Edit native Cut Studio layers manually'):tr('저장된 컷 스튜디오 타임라인 읽기','Read a saved Cut Studio timeline')]
      ];
      if(photoshop){rows.splice(1,0,['manifestVersion',tr('매니페스트 버전','Manifest version'),result.manifestVersion],['apiVersionDeclared',tr('선언한 Photoshop API 버전','Declared Photoshop API version'),result.apiVersionDeclared]);}
      for(const [key,label,value] of rows){
        const li=document.createElement('li');li.dataset.key=key;li.dataset.value=key==='alternative'?result.alternative:String(value);
        li.textContent=label+': '+value;uxpReport.append(li);
      }
      uxpStatus.dataset.result=result.directCompatibility;
      uxpStatus.textContent=tr('직접 실행은 지원하지 않아요. 선언만 읽었으며 권한을 허용하지 않았어요.',
        'Direct execution is unsupported. Only declarations were read; no permissions were granted.');
    }
    function uxpWords(){
      uxpButton.textContent=uxpTitle.textContent=tr(hostName+' UXP 매니페스트 검사','Inspect '+hostName+' UXP manifest');
      uxpClose.textContent=tr('닫기','Close');if(uxpResult)showUxp(uxpResult);
    }
    uxpWords();window.addEventListener('cutstudio:language',uxpWords);
    uxpButton.addEventListener('click',()=>{if(!document.querySelector('dialog[open]'))uxpPicker.click();});
    uxpClose.addEventListener('click',()=>uxpDialog.close());
    // A dialog close event is queued; a fast reopen may already be checking a new file.
    uxpDialog.addEventListener('close',()=>{if(!uxpDialog.open){uxpSerial++;uxpResult=null;}});
    uxpPicker.addEventListener('change',async()=>{
      const file=uxpPicker.files?.[0];uxpPicker.value='';if(!file||document.querySelector('dialog[open]'))return;
      const request=++uxpSerial;uxpResult=null;host.open=false;uxpReport.replaceChildren();
      uxpStatus.dataset.result='checking';uxpStatus.textContent=tr('검사 중…','Checking…');uxpDialog.showModal();
      const current=()=>request===uxpSerial&&uxpDialog.open;
      try{
        if(!file.name.toLowerCase().endsWith('.json')||!file.size||file.size>4096)throw Error();
        const body=await file.arrayBuffer();if(!current())return;
        const result=await api('/api/exchange/'+prefix+'/assess',body,{'Content-Type':'application/json'});
        if(current()){uxpResult=result;showUxp(result);}
      }catch{
        if(current()){
          uxpStatus.dataset.result='rejected';
          uxpStatus.textContent=tr('지원하는 '+hostName+' UXP '+versions+' 매니페스트 JSON만 검사할 수 있어요.',
            'This checker only inspects the supported '+hostName+' UXP '+versions+' manifest JSON subset.');
        }
      }
    });
  }
  mountUxpManifestInspector('Premiere','premiere-uxp',false,'v5');
  mountUxpManifestInspector('Photoshop','photoshop-uxp',true,'v4/v5');
  const premierePicker=document.createElement('input');premierePicker.type='file';premierePicker.id='premiere-cut-file';
  premierePicker.accept='.json,application/json';premierePicker.hidden=true;host.append(premierePicker);
  const premierePanel=document.createElement('dialog');premierePanel.id='premiere-cut-dialog';premierePanel.setAttribute('aria-labelledby','premiere-cut-heading');
  premierePanel.style.cssText='width:min(540px,95vw);background:#1e1f27;color:#e9edf3;border:1px solid #494855;padding:16px';
  const premiereHeading=document.createElement('h2');premiereHeading.id='premiere-cut-heading';
  const premiereHelp=document.createElement('p'),premiereFields=document.createElement('div'),premiereForm=document.createElement('form');
  const premiereCancel=document.createElement('button');premiereCancel.type='button';
  const premiereSubmit=document.createElement('button');premiereSubmit.type='submit';
  premiereForm.append(premiereFields,premiereCancel,premiereSubmit);
  premierePanel.append(premiereHeading,premiereHelp,premiereForm);document.body.append(premierePanel);
  premiereOut.addEventListener('click',async()=>{
    if(busy)return;
    host.open=false;
    const project=getProject();
    if(!window.confirm(tr(
      '파일 이름과 컷 타이밍만 JSON으로 내보냅니다. 오디오, 자막, 마커, 효과, 변형, 색상, 원본 경로는 빠집니다. Premiere에서 직접 가져오기는 지원하지 않아요. 계속할까요?',
      'Export only file names and picture-cut timing to JSON? Audio, captions, markers, effects, transforms, color and source paths are omitted. Premiere cannot import this directly.'
    )))return;
    busy=true;
    try{
      const result=await json('/api/exchange/premiere-cuts/export',project);
      if(getProject().id!==project.id)return;
      const url=URL.createObjectURL(new Blob([result.manifest],{type:'application/json;charset=utf-8'}));
      const a=document.createElement('a');a.href=url;a.download=safeFilename(project.name)+'-premiere-cuts.json';a.click();
      setTimeout(()=>URL.revokeObjectURL(url),5000);
      notify(tr('경로가 없는 영상 컷 JSON을 내보냈어요.','Exported path-free picture cuts JSON.'));
    }catch(e){handleError(e);}
    finally{busy=false;}
  });
  const premiereWords=()=>{
    premiere.textContent=tr('Premiere UXP 영상 컷 JSON 가져오기','Import Premiere UXP picture-cuts JSON');
    premiereHeading.textContent=premiere.textContent;
    premiereOut.textContent=tr("Premiere UXP 영상 컷 JSON 내보내기","Export Premiere UXP picture-cuts JSON");
    premiereCancel.textContent=tr('취소','Cancel');
    premiereSubmit.textContent=tr('확인 후 새 프로젝트로 가져오기','Verify and import as new project');
  };
  premiereWords();window.addEventListener('cutstudio:language',premiereWords);
  let premierePending=null;
  premiereCancel.addEventListener('click',()=>premierePanel.close());
  premierePanel.addEventListener('close',()=>{premierePending=null;});
  premiere.addEventListener('click',()=>{if(!busy){host.open=false;premierePicker.click();}});
  premierePicker.addEventListener('change',async()=>{
    const file=premierePicker.files?.[0];premierePicker.value='';if(!file||busy)return;
    if(file.size>262144){notify(tr('JSON은 256KB 이하만 지원해요.','JSON must be no larger than 256 KB.'),true);return;}
    const p=getProject(), videos=p.assets.filter(a=>a.type==='video');
    if(!videos.length){notify(tr('먼저 원본 영상을 현재 프로젝트에 등록하세요.','Register the original video files in this project first.'),true);return;}
    busy=true;
    try{
      const manifest=await file.text();
      const result=await json('/api/exchange/premiere-cuts/inspect',{manifest});
      if(getProject().id!==p.id)return;
      premiereFields.replaceChildren();
      premiereHelp.textContent=tr(
        '각 원본을 직접 연결하세요. 컷 타이밍만 가져옵니다. 오디오, 자막, 마커, 효과, 변형, 색상, 원본 경로는 가져오지 않습니다. 실제 Premiere 호환성은 미검증입니다.',
        'Assign each source yourself. Only cut timings are imported. Audio, captions, markers, effects, transforms, color and source paths are excluded. Actual Premiere host compatibility is unverified.'
      )+' '+result.cuts+' / '+result.frames+' @ '+result.fps+' fps';
      const fields=result.sources.map(source=>{
        const label=document.createElement('label'),name=document.createElement('span'),select=document.createElement('select');
        label.style.cssText='display:grid;grid-template-columns:1fr 1fr;gap:8px;margin:8px 0';
        select.required=true;select.name=source.id;name.textContent=source.name;
        const placeholder=document.createElement('option');placeholder.value='';placeholder.textContent=tr('원본 선택','Choose a source');
        select.append(placeholder);
        for(const asset of videos){
          const op=document.createElement('option');op.value=asset.id;op.textContent=(asset.name||asset.filename||asset.id)+' · '+asset.id.slice(0,8);select.append(op);
        }
        label.append(name,select);premiereFields.append(label);return select;
      });
      premierePending={id:p.id,manifest,fields,assetIds:videos.map(x=>x.id)};
      premierePanel.showModal();
    }catch(e){handleError(e);}
    finally{busy=false;}
  });
  premiereForm.addEventListener('submit',async event=>{
    event.preventDefault();
    const job=premierePending;if(!job||busy)return;
    busy=true;premiereSubmit.disabled=true;
    const sameProject=()=>{
      const current=getProject();
      return current.id===job.id&&JSON.stringify(current.assets.filter(a=>a.type==='video').map(a=>a.id))===JSON.stringify(job.assetIds);
    };
    try{
      if(!sameProject())throw Error(tr('현재 프로젝트의 미디어가 바뀌었어요. 다시 열어 주세요.','Project media changed. Reopen the importer.'));
      const mapping=Object.fromEntries(job.fields.map(f=>[f.name,f.value]));
      const reply=await json('/api/exchange/premiere-cuts/preview',{manifest:job.manifest,mapping,assetIds:job.assetIds,acknowledged:true});
      if(!premierePanel.open||!sameProject()||!safeToChange())return;
      const saved=await json('/api/save',reply.project);
      premierePanel.close();loadProject(saved.project);
      notify(tr('영상 컷을 별도의 무음 프로젝트로 가져왔어요.','Imported picture cuts as a separate silent project.'));
    }catch(e){handleError(e);}
    finally{busy=false;premiereSubmit.disabled=false;}
  });
  window.CutStudioPremiereDeclaredDraft?.mount({list,host,tr,json,notify,getProject,openUnsavedProject,safeToChange});
  window.CutStudioPremiereDeclaredDraft?.mount({list,host,tr,json,notify,getProject,openUnsavedProject,safeToChange,multitrack:true});
  window.CutStudioPremiereDeclaredExport?.mount({list,host,tr,json,notify,getProject});
  window.CutStudioPrivateCopyEnvelope?.mount({list,host,tr,json,notify,getProject,openUnsavedProject,safeToChange});
  const edlButtons=['export-edl','import-edl'].map(action=>{const b=document.createElement('button');b.type='button';b.dataset.action=action;list.append(b);return b;});
  const edlPicker=document.createElement('input');edlPicker.type='file';edlPicker.accept='.edl,text/plain';edlPicker.hidden=true;
  host.append(edlPicker);
  const panel=document.createElement('dialog');panel.id='edl-import-dialog';panel.setAttribute('aria-labelledby','edl-title');
  panel.style.cssText='width:min(470px,95vw);color:#e9edf3;background:#1e1f27;border:1px solid #494855;border-radius:9px;padding:17px';
  const heading=document.createElement('h2');heading.id='edl-title';
  const help=document.createElement('p');help.style.cssText='margin:8px 0 12px;line-height:1.45';
  const lines=document.createElement('div');lines.style.cssText='display:grid;gap:5px;margin-bottom:10px';
  const form=document.createElement('form');const groups=[];
  const field=(key,input)=>{
    const row=document.createElement('label'), span=document.createElement('span');
    input.name=key;input.required=true;row.style.cssText='display:grid;grid-template-columns:1fr minmax(120px,1fr);align-items:center;gap:8px';
    row.append(span,input);lines.append(row);groups.push(span);return input;
  };
  const rates=field('fps',document.createElement('select'));
  for(const n of [24,25,30]){const op=document.createElement('option');op.value=String(n);op.textContent=n+' fps';rates.append(op);}
  const timeField=key=>{
    const input=field(key,document.createElement('input'));input.type='text';input.maxLength=11;input.pattern='[0-9]{2}:[0-9]{2}:[0-9]{2}:[0-9]{2}';return input;
  };
  const rec=timeField('recordOrigin'),src=timeField('sourceOrigin');
  const dfConfirm=document.createElement('label'),dfAgree=document.createElement('input'),dfConfirmText=document.createElement('span');
  dfAgree.id='edl-df-conform-confirm';dfAgree.type='checkbox';dfConfirm.append(dfAgree,dfConfirmText);dfConfirm.hidden=true;

  const reelButton=document.createElement('button');reelButton.type='button';reelButton.id='edl-link-reels';
  const reelFields=document.createElement('div');reelFields.id='edl-reel-fields';
  reelFields.style.cssText='display:grid;gap:5px;margin:8px 0;max-height:32vh;overflow:auto';
  const issue=document.createElement('p');issue.setAttribute('role','status');issue.style.cssText='color:#ffb9aa;min-height:1.25em;margin-bottom:8px';
  const actions=document.createElement('div');actions.style.cssText='display:flex;justify-content:flex-end;gap:6px';
  const cancel=document.createElement('button');cancel.type='button';cancel.addEventListener('click',()=>panel.close());
  const apply=document.createElement('button');apply.type='submit';actions.append(cancel,apply);
  form.append(lines,dfConfirm,reelButton,reelFields,issue,actions);panel.append(heading,help,form);document.body.append(panel);
  const dfPanel=document.createElement('dialog');dfPanel.id='edl-df-report';dfPanel.setAttribute('aria-labelledby','edl-df-title');
  dfPanel.style.cssText='width:min(780px,95vw);max-height:84vh;color:#e9edf3;background:#1e1f27;border:1px solid #494855;border-radius:9px;padding:17px';
  const dfTitle=document.createElement('h2');dfTitle.id='edl-df-title';
  const dfNotice=document.createElement('p');
  const dfStatus=document.createElement('p');dfStatus.id='edl-df-status';dfStatus.setAttribute('role','status');
  const dfTable=document.createElement('table');dfTable.id='edl-df-rows';dfTable.style.cssText='width:100%;border-spacing:8px 5px;text-align:left';
  const dfHead=dfTable.createTHead().insertRow(),dfBody=dfTable.createTBody();
  const dfClose=document.createElement('button');dfClose.id='edl-df-close';dfClose.type='button';dfClose.addEventListener('click',()=>dfPanel.close());
  const dfSave=document.createElement('button');dfSave.id='edl-df-save-timing';dfSave.type='button';dfSave.disabled=true;
  const dfImport=document.createElement('button');dfImport.id='edl-df-conform-open';dfImport.type='button';dfImport.disabled=true;
  let dfTiming=null,dfInput=null;
  function clearDFTiming(){dfTiming=null;dfInput=null;dfSave.disabled=true;dfImport.disabled=true;}
  dfImport.addEventListener('click',()=>{
    if(!dfInput||!dfPanel.open||busy)return;
    const original=dfInput;dfPanel.close();openImport(original,true);
  });
  dfPanel.addEventListener('close',clearDFTiming);
  dfSave.addEventListener('click',()=>{if(dfPanel.open&&dfTiming)saveDownload(dfTiming,'cut-studio','-df-timing-only.edl');});
  dfPanel.append(dfTitle,dfNotice,dfStatus,dfTable,dfClose,dfSave,dfImport);document.body.append(dfPanel);
  const dfWords=()=>{
    dfTitle.textContent=tr('29.97 드롭 프레임 EDL 검사','Inspect 29.97 drop-frame EDL');
    dfNotice.textContent=tr(
      '읽기 전용입니다. 프로젝트에 가져오지 않았어요. 소스와 레코드 모두 30000/1001 DF로 보고, 끝을 포함하지 않는 절대 프레임 번호를 표시합니다. 사본에는 컷의 타임코드와 릴만 남으며 원본 이름·경로는 제외돼요.',
      'Read only. Nothing was imported. Source and record are both treated as 30000/1001 DF. Absolute frame indices exclude the end. The copy keeps cut timing and reel IDs, not source names or paths.');
    dfImport.textContent=tr('30fps 변환 소스로 편집용 가져오기','Import with conformed 30 fps media');
    dfClose.textContent=tr('닫기','Close');
    dfSave.textContent=tr('타임코드만 담은 EDL 사본 저장','Save timing-only EDL copy');
    dfSave.title=tr('릴과 타임코드만 담아요. 원본 이름과 경로는 저장하지 않아요.',
                    'Keeps reels and timecodes only. Original names and paths are not saved.');
    const labels=[tr('파일 행','File line'),tr('릴','Reel'),tr('소스 (절대 프레임)','Source (absolute frames)'),
                  tr('레코드 (절대 프레임)','Record (absolute frames)'),tr('길이 (프레임)','Length (frames)')];
    dfHead.replaceChildren(...labels.map(label=>{const th=document.createElement('th');th.scope='col';th.textContent=label;return th;}));
  };
  let pendingEdl=null;
  async function showDropFrameReport(data){
    busy=true;
    clearDFTiming();dfBody.replaceChildren();dfTable.hidden=true;
    dfStatus.textContent=tr('드롭 프레임 컷을 확인하는 중…','Checking drop-frame cuts…');
    dfWords();dfPanel.showModal();
    try{
      const report=await json('/api/exchange/edl/inspect-df',{edl:data});
      if(!dfPanel.open)return;
      for(const row of report.rows){
        const cells=[row.line,row.reel,
          row.sourceLabels.join(' → ')+' ('+row.sourceFrames.join(' → ')+')',
          row.recordLabels.join(' → ')+' ('+row.recordFrames.join(' → ')+')',row.frames];
        const tr=dfBody.insertRow();
        for(const value of cells)tr.insertCell().textContent=String(value);
      }
      dfTable.hidden=false;
      if(typeof report.timingOnlyEdl==='string'&&report.rate==='30000/1001'){
        dfTiming=report.timingOnlyEdl;dfInput=data;dfSave.disabled=false;dfImport.disabled=false;
      }
      dfStatus.textContent=tr('영상 컷 또는 블랙 구간: ','Video cuts or black gaps: ')+report.rows.length;
    }catch(e){
      dfStatus.textContent=e?.message||String(e);
    }finally{busy=false;}
  }
  const refreshEDL=()=>{
    const label=tr('교환','Exchange');summary.textContent=label;summary.title=tr('프로젝트 교환 (XML / EDL)','Project exchange (XML / EDL)');
    edlButtons[0].textContent=tr('영상 컷 EDL 내보내기','Export video cuts EDL');
    edlButtons[1].textContent=tr('영상 컷 EDL 가져오기','Import video cuts EDL');
    dfWords();
    heading.textContent=pendingEdl?.df?tr('29.97 DF 영상 컷 가져오기','Import 29.97 DF picture cuts'):tr('CMX3600 EDL 가져오기','Import CMX3600 EDL');
    dfConfirmText.textContent=tr(
      '이미 29.97 원본을 프레임 1:1로 시간만 변환한 30fps 무음 영상을 연결합니다. 이 프로젝트는 실제 시간으로 약 0.1% 빠르며, EDL은 DF 라벨을 유지합니다.',
      'I am using silent 30 fps sources already conformed frame-for-frame from 29.97. This local project runs about 0.1% faster in real time; its EDL keeps DF labels.');

    help.textContent=tr('원본 영상은 현재 프로젝트에 먼저 가져오세요. 한 영상 트랙의 논드롭 컷과 제한된 디졸브를 지원합니다. 시작값은 EDL 작성 시의 타임코드와 맞춰야 하며, 모든 소스에 하나의 소스 시작값을 적용합니다.',
      'Import source videos into the current project first. One non-drop video track with cuts and limited dissolves is supported. Set the original timecode origins; one source origin applies to all media.');
    groups[0].textContent=tr('프레임 속도','Frame rate');groups[1].textContent=tr('타임라인 시작값','Timeline origin');groups[2].textContent=tr('소스 시작값','Source origin');
    reelButton.textContent=tr('등록 영상에 릴 직접 연결','Link reels to registered videos');
    for(const select of reelFields.querySelectorAll('select'))select.options[0].textContent=tr('이름으로 자동 연결','Match automatically');
    cancel.textContent=tr('취소','Cancel');apply.textContent=tr('새 프로젝트로 가져오기','Import as new project');
  };
  refreshEDL();window.addEventListener('cutstudio:language',refreshEDL);
  panel.addEventListener('close',()=>{pendingEdl=null;issue.textContent='';});
  const saveDownload=(payload,name,suffix='-cuts.edl')=>{
    const url=URL.createObjectURL(new Blob([payload],{type:'text/plain;charset=utf-8'}));
    const a=document.createElement('a');a.download=safeFilename(name)+suffix;a.href=url;a.click();
    setTimeout(()=>URL.revokeObjectURL(url),5000);
  };
  edlButtons[0].addEventListener('click',async()=>{
    if(busy)return;host.open=false;busy=true;
    try{
      const p=getProject(), reply=await json('/api/exchange/edl/export',p);
      if(getProject()!==p)return;
      const omitted=xmlWarnings({
        'other-clips':reply.omittedClips,'video-effects':reply.omittedEffects,'source-audio':reply.omittedSourceAudio,
        'audio-edits':reply.omittedAudioEdits,'markers':reply.omittedMarkers,'export-range':Number(reply.ignoredRange)
      });
      if(omitted.length&&!window.confirm(tr(
        'EDL에는 활성 영상 트랙 하나의 컷과 제한된 디졸브만 담겨요. 다음 항목을 제외하고 저장할까요?',
        'EDL carries cuts and limited dissolves from one enabled video track. Download without these items?')+'\n'+omitted.join('\n')))return;
      if(reply.dfConform&&!window.confirm(tr(
        '30fps 편집본의 프레임 순서를 29.97 DF 라벨로 기록합니다. 원래 29.97 원본의 프레임과 1:1일 때만 사용하세요. 저장할까요?',
        'Write 29.97 DF labels for the 30 fps edit. Use only when each frame corresponds one-for-one to the original 29.97 media. Save the EDL?')))return;
      saveDownload(reply.edl,p.name,reply.dfConform?'-df-cuts.edl':'-cuts.edl');notify(tr('영상 컷 EDL을 내보냈어요.','Video cuts EDL exported.'));
    }catch(e){handleError(e);}finally{busy=false;}
  });
  edlButtons[1].addEventListener('click',()=>{if(!busy){host.open=false;edlPicker.click();}});
  edlPicker.addEventListener('change',async()=>{
    const f=edlPicker.files?.[0];edlPicker.value='';if(!f||busy)return;
    if(f.size>220_000){notify(tr('EDL 파일은 220KB 이하만 지원해요.','EDL must be no larger than 220 KB.'),true);return;}
    try{
      const data=await f.text();
      if(/^\s*FCM:\s*DROP FRAME\s*$/im.test(data)){
        await showDropFrameReport(data);return;
      }
      openImport(data,false);
    }catch(e){handleError(e);}
  });
  function openImport(data,df){
      const p=getProject();
      const custom=key=>data.match(new RegExp('^\\s*\\*\\s*CUT STUDIO '+key+':\\s*([^\\r\\n]*)','im'))?.[1]?.trim();
      const origin=key=>custom(key)||(df?'00:00:00;00':'00:00:00:00');
      const fcm=String(p.fps);
      rates.value=df?'30':custom('FPS')||(['24','25','30'].includes(fcm)?fcm:'30');
      rates.disabled=df;dfAgree.required=df;dfAgree.checked=false;dfConfirm.hidden=!df;
      rec.value=origin('RECORD ORIGIN');src.value=origin('SOURCE ORIGIN');
      rec.pattern=src.pattern=df?'[0-9]{2}:[0-9]{2}:[0-9]{2}[:;][0-9]{2}':'[0-9]{2}:[0-9]{2}:[0-9]{2}:[0-9]{2}';
      pendingEdl={data,projectId:p.id,df};reelFields.replaceChildren();issue.textContent='';refreshEDL();panel.showModal();
  }
  reelButton.addEventListener('click',async()=>{
    if(!pendingEdl||busy)return;
    const pending=pendingEdl,p=getProject();
    if(pending.projectId!==p.id)return;
    busy=true;apply.disabled=true;reelButton.disabled=true;issue.textContent='';
    try{
      const {reels}=await json('/api/exchange/edl/inspect-reels',{edl:pending.data});
      if(!panel.open||pending!==pendingEdl||getProject().id!==pending.projectId)return;
      const assets=p.assets.filter(a=>a.type==='video');
      if(!assets.length)throw new Error(tr('먼저 현재 프로젝트에 원본 영상을 가져오세요.','Import source videos into the current project first.'));
      const choices=Object.fromEntries([...reelFields.querySelectorAll('select')].map(s=>[s.dataset.reel,s.value]));
      reelFields.replaceChildren();
      for(const item of reels){
        const row=document.createElement('label'),s=document.createElement('select');
        const name=document.createElement('span');name.textContent=item.reel+' ('+item.cuts+')';
        row.style.cssText='display:grid;grid-template-columns:1fr minmax(120px,2fr);align-items:center;gap:8px';
        s.dataset.reel=item.reel;
        s.append(new Option(tr('이름으로 자동 연결','Match automatically'),''));
        for(const a of assets)s.append(new Option(a.name+' · '+a.id.slice(0,8),a.id));
        s.value=choices[item.reel]??'';
        row.append(name,s);reelFields.append(row);
      }
    }catch(e){if(panel.open&&pending===pendingEdl)issue.textContent=e?.message||String(e);}
    finally{busy=false;apply.disabled=false;reelButton.disabled=false;}
  });
  form.addEventListener('submit',async ev=>{
    ev.preventDefault();if(!pendingEdl||busy)return;
    if(pendingEdl.df&&!dfAgree.checked)return;
    const p=getProject();if(pendingEdl.projectId!==p.id){panel.close();return;}
    busy=true;apply.disabled=true;issue.textContent='';
    try{
      const result=await json('/api/exchange/edl/import',{edl:pendingEdl.data,fps:Number(rates.value),
        recordOrigin:rec.value,sourceOrigin:src.value,...(pendingEdl.df?{conform29df:true}:{}),width:p.width,height:p.height,assetIds:p.assets.map(a=>a.id),
        reelAssets:Object.fromEntries([...reelFields.querySelectorAll('select')].filter(s=>s.value).map(s=>[s.dataset.reel,s.value]))});
      if(!safeToChange())return;
      const saved=await json('/api/save',result.project);
      panel.close();loadProject(saved.project);
      notify(tr('EDL 영상 컷을 새 프로젝트로 가져왔어요.','Imported EDL video cuts as a new project.'));
    }catch(e){issue.textContent=e?.message||String(e);}
    finally{busy=false;apply.disabled=false;}
  });
  const fcpButton=document.createElement('button');fcpButton.type='button';fcpButton.dataset.action='import-fcpxml';
  const fcpFile=document.createElement('input');fcpFile.type='file';fcpFile.accept='.fcpxml,.xml,text/xml,application/xml';fcpFile.hidden=true;
  const fcpOriginButton=document.createElement('button');fcpOriginButton.type='button';fcpOriginButton.dataset.action='import-fcpxml-origin';
  let preserveFcpOrigin=false;
  list.append(fcpButton,fcpOriginButton);host.append(fcpFile);
  const refreshFCP=()=>{
    fcpButton.textContent=tr('Final Cut 영상 컷 가져오기','Import Final Cut video cuts');
    fcpOriginButton.textContent=tr('Final Cut 컷 + NDF 시작점 가져오기','Import Final Cut cuts + NDF origin');
    fcpOriginButton.title=tr('24/25/30fps 비영 시작점을 보존합니다.','Preserve nonzero 24/25/30fps sequence origin.');
    fcpButton.title=tr('FCPXML 1.9~1.14. 지원하는 연결 WAV를 포함합니다. 번들은 Info.fcpxml을 선택하세요.',
      'FCPXML 1.9–1.14, including supported connected WAV. For bundles, pick Info.fcpxml.');
    summary.title=tr('프로젝트 교환 (XML / EDL / FCPXML)','Project exchange (XML / EDL / FCPXML)');
  };
  refreshFCP();window.addEventListener('cutstudio:language',refreshFCP);
  fcpButton.addEventListener('click',()=>{if(!busy){preserveFcpOrigin=false;host.open=false;fcpFile.click();}});
  fcpOriginButton.addEventListener('click',()=>{if(!busy){preserveFcpOrigin=true;host.open=false;fcpFile.click();}});
  fcpFile.addEventListener('change',async()=>{
    const file=fcpFile.files?.[0];fcpFile.value='';if(!file||busy)return;
    if(file.size>1_000_000){notify(tr('FCPXML 파일은 1MB 이하만 지원해요.','FCPXML must be no larger than 1 MB.'),true);return;}
    busy=true;
    const preserve=preserveFcpOrigin;
    try{
      const p=getProject();
      const result=await json('/api/exchange/fcpxml/import',{xml:await file.text(),assetIds:p.assets.map(a=>a.id),...(preserve?{preserveNdfOrigin:true}:{})});
      if(getProject().id!==p.id)return;
      const warnings=result.warnings||{};
      const report=[result.audioCuts?tr(
        '영상 컷과 지원되는 연결 WAV를 편집 가능한 트랙으로 가져와요. 원본 프로젝트는 그대로 둡니다.',
        'Import video cuts and supported connected WAV into editable tracks in a new project. The original is kept.'):tr(
        '기본 스토리라인의 영상 컷과 간격만 별도 무음 프로젝트로 가져와요. 원본 프로젝트는 그대로 둡니다.',
        'Import only main-storyline video cuts and gaps into a new silent project. The original project is kept.')];
      if(result.audioCuts)report.push(tr('연결 WAV 컷: ','Connected WAV cuts: ')+result.audioCuts);
      if(preserve&&result.project.aafTimecode)report.push(tr('보존한 NDF 시작 프레임: ','Preserved NDF start frame: ')+result.project.aafTimecode.startFrame);
      if(warnings.mutedAudio)report.push(tr('소스 오디오를 제외한 컷: ','Cuts with source audio omitted: ')+warnings.mutedAudio);
      if(warnings.omittedRoles)report.push(tr('제외한 역할·오디오 편집 또는 설정: ','Omitted roles, audio edits or settings: ')+warnings.omittedRoles);
      if(warnings.omittedMetadata)report.push(tr('제외한 마커·메타데이터: ','Omitted markers and metadata: ')+warnings.omittedMetadata);
      if(!window.confirm(report.join('\n'))||!safeToChange())return;
      const saved=await json('/api/save',result.project);loadProject(saved.project);
      notify(result.audioCuts?tr('Final Cut 영상과 WAV 컷을 새 프로젝트로 가져왔어요.','Imported Final Cut video and WAV cuts as a new project.'):tr('Final Cut 영상 컷을 새 프로젝트로 가져왔어요.','Imported Final Cut video cuts as a new project.'));
    }catch(e){handleError(e);}
    finally{busy=false;}
  });
  const fcpExport=document.createElement('button');fcpExport.type='button';fcpExport.dataset.action='export-fcpxml';list.insertBefore(fcpExport,fcpButton);
  const fcpExportWav=document.createElement('button');fcpExportWav.type='button';fcpExportWav.dataset.action='export-fcpxml-wav';list.insertBefore(fcpExportWav,fcpButton);
  const fcpOriginExport=document.createElement('button');fcpOriginExport.type='button';fcpOriginExport.dataset.action='export-fcpxml-origin';list.insertBefore(fcpOriginExport,fcpButton);
  const fcpOriginWav=document.createElement('button');fcpOriginWav.type='button';fcpOriginWav.dataset.action='export-fcpxml-origin-wav';list.insertBefore(fcpOriginWav,fcpButton);
  const refreshFCPExport=()=>{
    fcpExport.textContent=tr('Final Cut 영상 컷 내보내기','Export Final Cut video cuts');
    fcpExportWav.textContent=tr('Final Cut 영상 + WAV 내보내기','Export Final Cut video + WAV');
    fcpOriginExport.textContent=tr('Final Cut 컷 + NDF 시작점 내보내기','Export Final Cut cuts + NDF origin');
    fcpOriginWav.textContent=tr('Final Cut 컷 + WAV + NDF 시작점 내보내기','Export Final Cut cuts + WAV + NDF origin');
    fcpExportWav.title=tr('FCPXML 1.10: 정확히 보존할 수 있는 연결 WAV만 내보냅니다.','FCPXML 1.10: connected WAV is exported only when it can be preserved.');

    fcpExport.title=tr('FCPXML 1.14: 한 트랙의 컷과 빈 구간만, 원본 파일은 포함하지 않아요.',
      'FCPXML 1.14: cuts and gaps from one video track; media files are not bundled.');
  };
  refreshFCPExport();window.addEventListener('cutstudio:language',refreshFCPExport);
  async function downloadFcp(includeWav,preserve=false){
    if(busy)return;host.open=false;busy=true;
    try{
      const p=getProject(), result=await json(preserve?(includeWav?'/api/exchange/fcpxml/export-origin-with-wav':'/api/exchange/fcpxml/export-origin'):(includeWav?'/api/exchange/fcpxml/export-with-wav':'/api/exchange/fcpxml/export'),p);
      if(getProject().id!==p.id)return;
      const report=[includeWav?tr(
        '영상 컷과 지원되는 연결 WAV를 FCPXML로 내보냅니다. 원본의 로컬 파일 주소만 기록하고 파일은 포함되지 않습니다.',
        'Export video cuts and supported connected WAV as FCPXML. Local file addresses are recorded; the source files are not included.'):tr(
        '한 영상 트랙의 컷과 간격만 FCPXML로 내보냅니다. 이 맥에 보관된 원본의 로컬 파일 주소가 기록되지만 원본 파일은 포함되지 않습니다.',
        'Export cuts and gaps from one video track. FCPXML records local source file addresses on this Mac, but the media files are not included.')];
      if(includeWav)report.push(tr('연결 WAV 컷: ','Connected WAV cuts: ')+result.audioCuts);
      if(preserve&&p.aafTimecode)report.push(tr('보존한 NDF 시작 프레임: ','Preserved NDF start frame: ')+p.aafTimecode.startFrame);
      if(result.omittedClips)report.push(tr('제외한 다른 트랙·이미지·텍스트·오디오 클립: ','Other track, image, text and audio clips omitted: ')+result.omittedClips);
      if(result.omittedEffects)report.push(tr('영상 효과·전환이 빠진 컷: ','Cuts with visual effects or transitions omitted: ')+result.omittedEffects);
      if(result.omittedAudioCuts||result.omittedAudioEdits)report.push(tr(
        '영상의 내장 오디오와 믹스·페이드 설정은 포함되지 않습니다.',
        'Embedded source audio, mix settings and audio fades are not included.'));
      if(result.omittedMarkers||result.ignoredRange)report.push(tr('마커와 별도 내보내기 범위는 포함되지 않습니다.','Markers and the export range are not included.'));
      if(!window.confirm(report.join('\n')))return;
      const blob=new Blob([result.xml],{type:'application/xml;charset=utf-8'});
      const url=URL.createObjectURL(blob);const a=document.createElement('a');
      a.download=safeFilename(p.name)+(includeWav?'-cuts-wav.fcpxml':'-cuts.fcpxml');a.href=url;a.click();
      setTimeout(()=>URL.revokeObjectURL(url),5000);
      notify(includeWav?tr('Final Cut 영상과 WAV를 내보냈어요.','Final Cut video and WAV exported.'):tr('Final Cut 영상 컷을 내보냈어요.','Final Cut video cuts exported.'));
    }catch(e){handleError(e);}
    finally{busy=false;}
  }
  fcpExport.addEventListener('click',()=>downloadFcp(false));
  fcpExportWav.addEventListener('click',()=>downloadFcp(true));
  fcpOriginExport.addEventListener('click',()=>downloadFcp(false,true));
  fcpOriginWav.addEventListener('click',()=>downloadFcp(true,true));
  const fcpOpacityIn=document.createElement('button'),fcpOpacityOut=document.createElement('button'),fcpOpacityFile=document.createElement('input');
  fcpOpacityIn.type=fcpOpacityOut.type='button';fcpOpacityIn.id='fcpxml-opacity-import';fcpOpacityOut.id='fcpxml-opacity-export';fcpOpacityFile.type='file';fcpOpacityFile.accept='.fcpxml,.xml';fcpOpacityFile.hidden=true;
  list.append(fcpOpacityIn,fcpOpacityOut);host.append(fcpOpacityFile);
  const opacityProfile='fcpxml-static-normal-opacity-v1';
  const opacityWords=()=>{fcpOpacityIn.textContent=tr('Final Cut 컷 + 고정 불투명도 가져오기','Import Final Cut cuts + static opacity');fcpOpacityOut.textContent=tr('Final Cut 컷 + 고정 불투명도 내보내기','Export Final Cut cuts + static opacity');};
  opacityWords();window.addEventListener('cutstudio:language',opacityWords);
  const opacityCurrent=()=>JSON.stringify(getProject());
  const opacityScope=()=>tr('한 무음 영상 트랙, 최대 8개의 등록 원본(각 64MiB, 합계 128MiB 이하), 일반 혼합의 고정 불투명도(0–100%, 소수점 셋째 자리까지의 0–1 값), 지원되는 컷·빈 구간·NDF 시작점만 보존합니다. 효과·애니메이션·오디오는 지원하지 않습니다. 선택 원본의 프레임은 검증하지만 실제 원본 동일성 및 Final Cut 호스트·렌더 호환은 미검증입니다.',
    'Preserves one silent picture track, up to eight registered sources (64MiB each, 128MiB total), normal static opacity (0–1 to three decimal places), supported cuts, gaps and NDF origin. Effects, animation and audio are unsupported. Selected source clocks are checked, not original source identity or actual Final Cut host/render compatibility.');
  const validOpacityResult=r=>r?.profile===opacityProfile&&r.version==='1.14'&&r.hostVerified===false&&r.selectedRegistryClockVerified===true&&r.originalSourceIdentityVerified===false&&r.audioCuts===0&&Number.isSafeInteger(r.cuts)&&r.cuts>=1&&r.cuts<=180&&Number.isSafeInteger(r.opacityCuts)&&r.opacityCuts>=0&&r.opacityCuts<=r.cuts;
  fcpOpacityIn.addEventListener('click',()=>{if(!busy&&!document.querySelector('dialog[open]')){host.open=false;fcpOpacityFile.click();}});
  fcpOpacityFile.addEventListener('change',async()=>{
    const file=fcpOpacityFile.files?.[0];fcpOpacityFile.value='';if(!file||busy||document.querySelector('dialog[open]'))return;
    busy=true;const snapshot=opacityCurrent(),p=JSON.parse(snapshot),current=()=>opacityCurrent()===snapshot;
    try{
      if(!/\.(fcpxml|xml)$/i.test(file.name)||!Number.isSafeInteger(file.size)||file.size<1||file.size>1_000_000)throw Error();
      const xml=await file.text();if(!current())return;
      const ids=p.assets.filter(a=>a.type==='video'&&a.hasAudio===false).map(a=>a.id);
      const r=await json('/api/exchange/fcpxml/import-static-opacity',{profile:opacityProfile,xml,assetIds:ids});
      if(!current())return;
      const q=r?.project;
      if(!validOpacityResult(r)||r.projectSaved!==false||!q||typeof q.id!=='string'||q.id===p.id||!Array.isArray(q.tracks)||q.tracks.length!==1||q.tracks[0].type!=='visual'||!Array.isArray(q.clips)||q.clips.length!==r.cuts
        ||!q.clips.every(c=>c.kind==='video'&&ids.includes(c.assetId)&&c.volume===1&&Number.isFinite(c.opacity)&&c.opacity>=0&&c.opacity<=1&&Math.abs(c.opacity-Math.round(c.opacity*1000)/1000)<1e-12)
        ||q.clips.filter(c=>c.opacity!==1).length!==r.opacityCuts)throw Error();
      const message=opacityScope()+'\n'+tr('불투명도 컷: ','Opacity cuts: ')+r.opacityCuts+' / '+r.cuts+'\n'+tr('별도의 미저장 프로젝트로 열며 기존 저장 프로젝트는 덮어쓰지 않습니다. 직접 저장하세요. 자동 복구 사본은 남을 수 있습니다.',
        'Open as a separate unsaved project without overwriting an existing saved project. Save manually; ordinary recovery may retain a draft.');
      if(!window.confirm(message)||!current()||!safeToChange()||!current()||typeof openUnsavedProject!=='function')return;
      openUnsavedProject(q);notify(tr('고정 불투명도 컷을 새 미저장 프로젝트로 열었어요.','Opened static opacity cuts as a new unsaved project.'));
    }catch{if(current())notify(tr('지원하는 고정 불투명도 형식이 아니에요.','Unsupported exact static opacity profile.'),true);}
    finally{busy=false;}
  });
  fcpOpacityOut.addEventListener('click',async()=>{
    if(busy||document.querySelector('dialog[open]'))return;host.open=false;busy=true;
    const snapshot=opacityCurrent(),p=JSON.parse(snapshot),current=()=>opacityCurrent()===snapshot;
    try{
      const r=await json('/api/exchange/fcpxml/export-static-opacity',{profile:opacityProfile,project:p});
      if(!current())return;
      if(!validOpacityResult(r)||typeof r.xml!=='string'||!r.xml||r.xml.length>1_000_000||['omittedClips','omittedEffects','omittedMarkers','omittedAudioCuts','ignoredRange','omittedAudioEdits'].some(k=>r[k]!==0&&r[k]!==false))throw Error();
      if(!window.confirm(opacityScope()+'\n'+tr('불투명도 컷: ','Opacity cuts: ')+r.opacityCuts+' / '+r.cuts+'\n'+tr('원본 로컬 파일 주소가 기록되며 파일은 포함하지 않습니다.','Local source addresses are recorded; media files are not bundled.'))||!current())return;
      const blob=new Blob([r.xml],{type:'application/xml;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');
      a.download=safeFilename(p.name)+'-static-opacity.fcpxml';a.href=url;a.click();setTimeout(()=>URL.revokeObjectURL(url),5000);
      notify(tr('고정 불투명도 FCPXML을 내보냈어요.','Exported static opacity FCPXML.'));
    }catch{if(current())notify(tr('지원하는 고정 불투명도 형식이 아니에요.','Unsupported exact static opacity profile.'),true);}
    finally{busy=false;}
  });
  const checkButton=document.createElement('button');checkButton.type='button';checkButton.id='exchange-preflight-open';
  checkButton.setAttribute('aria-haspopup','dialog');list.prepend(checkButton);
  const checkDialog=document.createElement('dialog');checkDialog.id='exchange-preflight-dialog';
  checkDialog.setAttribute('aria-labelledby','exchange-preflight-heading');
  const checkHeader=document.createElement('header');checkHeader.className='modal-head';
  const checkHeading=document.createElement('h2');checkHeading.id='exchange-preflight-heading';
  const checkClose=document.createElement('button');checkClose.type='button';checkClose.id='exchange-preflight-close';
  checkHeader.append(checkHeading,checkClose);
  const checkBody=document.createElement('div');checkBody.className='exchange-preflight-body';
  const checkLabel=document.createElement('label');checkLabel.htmlFor='exchange-preflight-format';
  const checkFormat=document.createElement('select');checkFormat.id='exchange-preflight-format';
  for(const [key,label] of [['fcpxml','Final Cut FCPXML'],['fcpxml-with-wav','Final Cut FCPXML + WAV'],['fcpxml-origin','Final Cut FCPXML + NDF origin'],['fcpxml-origin-with-wav','Final Cut FCPXML + WAV + NDF origin'],['xml','FCP 7 XML'],['edl','CMX3600 EDL'],['otio','OpenTimelineIO'],['aaf','AAF'],['aaf-stereo','AAF · L/R'],['aaf-audio-only','AAF · Audio only']])
    checkFormat.append(new Option(label,key));
  const checkNote=document.createElement('p');
  const checkRun=document.createElement('button');checkRun.type='button';checkRun.id='exchange-preflight-run';
  const checkStatus=document.createElement('p');checkStatus.id='exchange-preflight-status';checkStatus.setAttribute('role','status');
  const checkList=document.createElement('ul');checkList.id='exchange-preflight-warnings';
  checkBody.append(checkLabel,checkFormat,checkNote,checkRun,checkStatus,checkList);
  checkDialog.append(checkHeader,checkBody);document.body.append(checkDialog);
  let serial=0;
  function languageCheck(){
    checkButton.textContent=checkHeading.textContent=tr('프로젝트 교환 사전점검','Project exchange preflight');
    checkClose.textContent=tr('닫기','Close');checkLabel.textContent=tr('점검할 형식','Format to check');
    checkNote.textContent=tr('현재 프로젝트와 로컬 원본을 점검할 뿐, 파일을 만들거나 다른 편집기 호환을 확인하지는 않습니다.',
      'Checks the current project and local source media. It creates no file and does not verify compatibility in another editor.');
    checkRun.textContent=tr('점검 시작','Run check');
    for(const [key,ko,en] of [
      ['fcpxml-with-wav','Final Cut FCPXML + WAV','Final Cut FCPXML + WAV'],
      ['fcpxml-origin','Final Cut FCPXML + NDF 시작점','Final Cut FCPXML + NDF origin'],
      ['fcpxml-origin-with-wav','Final Cut FCPXML + WAV + NDF 시작점','Final Cut FCPXML + WAV + NDF origin']])
      Array.from(checkFormat.options).find(o=>o.value===key).textContent=tr(ko,en);
    Array.from(checkFormat.options).find(o=>o.value==='aaf-audio-only').textContent=tr('AAF · 음성 전용','AAF · Audio only');
  }
  const aafReasons={
    scope:['영상과 WAV 컷의 수·트랙 또는 프로젝트 FPS가 오프라인 AAF 지원 범위를 벗어났어요.','The cuts, track layout or project frame rate are outside the offline AAF scope.'],
    unsupported:['오프라인 AAF가 보존할 수 없는 효과, 믹스, 레이어, 마커 또는 구간이 있어요.','Offline AAF cannot preserve these effects, mix settings, layers, markers or range.'],
    video:['프로젝트와 FPS가 같은 검증된 무음 BT.709 H.264 원본을 사용하세요.','Use a verified silent BT.709 H.264 source at the project frame rate.'],
    audio:['별도 오디오 컷에 지원되는 48kHz PCM16 WAV 원본을 다시 연결하거나 가져오세요.','Relink or import a supported 48 kHz PCM16 WAV source for the separate audio cuts.'],
    timing:['원본 구간 또는 타임라인의 프레임·샘플 위치를 그대로 보존할 수 없어요.','The source ranges or timeline frame/sample positions cannot be preserved.'],
    pairedStereo:['좌우 분리 AAF에는 검증된 스테레오 WAV 원본만 사용할 수 있어요.','Paired L/R AAF requires verified stereo WAV sources.'],
    parser:['별도 로컬 AAF 작업기가 설정되지 않았거나 실행 파일에 접근할 수 없어요. 자동 설치하지 않아요.','The local AAF worker is not configured or executable. Nothing is installed automatically.'],
  };
  function showAafCheck(result){
    const blocked=result.status==='blocked',reason=aafReasons[result.reason]??aafReasons.scope;
    checkStatus.textContent=blocked?tr(...reason):tr('컷 계획 검증을 통과했어요. 작업기의 설정만 확인했으며 실제 AAF를 생성하지 않았어요.','Cut planning passed. The worker configuration was checked without launching it or creating an AAF.');
    const notices=[];
    if(Number.isInteger(result.videoCuts)&&Number.isInteger(result.audioCuts))
      notices.push(tr('영상 컷 ','Video cuts: ')+result.videoCuts+' · '+tr('오디오 컷 ','Audio cuts: ')+result.audioCuts);
    if(result.manualRelink)
      notices.push(tr('대상 편집기에서 원본을 수동으로 연결해야 해요. AAF에는 미디어와 파일 경로가 포함되지 않아요.','Relink the originals manually in the destination editor. This AAF contains no media or file paths.'));
    for(const text of notices){const li=document.createElement('li');li.textContent=text;checkList.append(li);}
  }
  languageCheck();window.addEventListener('cutstudio:language',languageCheck);
  function resetCheck(){serial++;checkRun.disabled=false;checkStatus.textContent='';checkList.replaceChildren();}
  checkButton.addEventListener('click',()=>{
    if(document.querySelector('dialog[open]'))return;
    host.open=false;resetCheck();checkDialog.showModal();
  });
  checkDialog.addEventListener('close',resetCheck);
  checkClose.addEventListener('click',()=>checkDialog.close());
  checkFormat.addEventListener('change',resetCheck);
  checkRun.addEventListener('click',async()=>{
    const project=getProject();const attempt=++serial;
    checkRun.disabled=true;checkList.replaceChildren();checkStatus.textContent=tr('점검 중…','Checking…');
    const current=()=>serial===attempt&&checkDialog.open&&getProject()===project;
    try{
      const result=await json('/api/exchange/preflight',{format:checkFormat.value,project});
      if(!current())return;
      if(result.format==='aaf'||result.format==='aaf-stereo'||result.format==='aaf-audio-only'){showAafCheck(result);return;}
      const cuts=(Number.isInteger(result.cuts)?' · '+tr('영상 컷 ','Video cuts: ')+result.cuts:'')+
        (Number.isInteger(result.audioCuts)?' · '+tr('연결 WAV 컷: ','Connected WAV cuts: ')+result.audioCuts:'');
      if(result.status==='blocked'){
        checkStatus.textContent=tr('내보낼 수 없어요: ','Cannot export: ')+(window.CutStudioLocale?.error(result.issue)??result.issue);return;
      }
      checkStatus.textContent=(result.status==='review'?
        tr('제외 항목을 확인하세요.','Review omitted items.'):
        tr('현재 범위에서 제외 항목을 발견하지 못했어요.','No omissions detected in this supported scope.'))+cuts;
      const labels=xmlWarnings(Object.fromEntries((result.warnings||[]).map(({code,count})=>[code,count])));
      for(const label of labels){const li=document.createElement('li');li.textContent=label.replace(/^• /,'');checkList.append(li);}
    }catch(e){if(current())checkStatus.textContent=tr('점검 실패: ','Check failed: ')+String(e?.message||e);}
    finally{if(current())checkRun.disabled=false;}
  });
}});
