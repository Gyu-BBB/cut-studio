/* Local FCP 7 cuts exchange. No network references from XML are fetched. */
window.CutStudioExchange=Object.freeze({mount({api,json,notify,getProject,loadProject,safeToChange}){
  const tr=(ko,en)=>document.documentElement.lang==='en'?en:ko;
  const toolbar=document.querySelector('.top-actions');
  if(!toolbar||document.getElementById('exchange-menu'))return;
  const host=document.createElement('details');host.id='exchange-menu';host.style.position='relative';
  const summary=document.createElement('summary');summary.style.cssText='cursor:pointer;white-space:nowrap;padding:6px 7px;border:1px solid #343740;border-radius:7px;font-size:11px';
  const list=document.createElement('div');list.style.cssText='position:absolute;z-index:20;right:0;top:calc(100% + 6px);display:grid;gap:5px;padding:7px;min-width:155px;background:#1e1f27;border:1px solid #494855;border-radius:8px;box-shadow:0 12px 28px #0008';
  const buttons=['export','import'].map(()=>{const b=document.createElement('button');b.type='button';list.append(b);return b;});
  const picker=document.createElement('input');picker.type='file';picker.accept='.xml,text/xml,application/xml';picker.hidden=true;
  host.append(summary,list,picker);toolbar.insertBefore(host,document.querySelector('#ui-language')||null);
  const refresh=()=>{
    summary.textContent='XML';summary.title=tr('프로젝트 교환 (FCP 7 XML)','Project exchange (FCP 7 XML)');
    buttons[0].textContent=tr('컷 XML 내보내기','Export cuts XML');buttons[1].textContent=tr('컷 XML 가져오기','Import cuts XML');
  };
  refresh();window.addEventListener('cutstudio:language',refresh);
  const safeFilename=s=>String(s).replace(/[\\/:*?"<>|\u0000-\u001f]/g,'_').slice(0,80)||'cut-studio';
  const handleError=e=>notify(e?.message||String(e),true);
  buttons[0].addEventListener('click',async()=>{
    const p=getProject();host.open=false;
    const hasOmissions=p.clips.some(c=>c.kind==='text'||c.maskShape&&c.maskShape!=='none'||c.cropLeft||c.cropRight||c.cropTop||c.cropBottom||c.keyframes?.length||c.motionKeys?.length||c.maskPath?.length||c.lutId||c.effects?.length||c.endX!=null||c.endY!=null||c.fadeIn||c.fadeOut||c.audioFadeIn||c.audioFadeOut||c.brightness||c.rotation||(c.saturation??1)!==1||(c.contrast??1)!==1||c.x!==.5||c.y!==.5||c.scale!==1||c.opacity!==1||c.volume!==1);
    if(hasOmissions&&!window.confirm(tr('XML에는 컷만 들어가고 제목·효과는 빠집니다. 계속할까요?','The XML carries cuts only. Titles and effects will be omitted. Continue?')))return;
    try{
      const reply=await json('/api/exchange/export',p);
      const url=URL.createObjectURL(new Blob([reply.xml],{type:'application/xml;charset=utf-8'}));
      const a=document.createElement('a');a.download=safeFilename(p.name)+'-cuts.xml';a.href=url;a.click();
      setTimeout(()=>URL.revokeObjectURL(url),5000);
      const omitted=(reply.titlesOmitted||0)+(reply.effectsOmitted||0);
      notify(omitted?tr('XML을 내보냈어요. 제목 또는 효과가 빠진 클립: ','XML exported. Clips with omitted titles or effects: ')+omitted:tr('컷 XML을 내보냈어요.','Cuts XML exported.'));
    }catch(e){handleError(e);}
  });
  buttons[1].addEventListener('click',()=>{host.open=false;picker.click();});
  picker.addEventListener('change',async()=>{
    const file=picker.files?.[0];picker.value='';if(!file)return;
    if(file.size>1_500_000){notify(tr('XML 파일은 1.5MB 이하만 지원해요.','XML must be no larger than 1.5 MB.'),true);return;}
    const p=getProject();
    try{
      const result=await json('/api/exchange/import',{xml:await file.text(),assetIds:p.assets.map(a=>a.id)});
      const omission=result.ignoredFeatures?tr(' 일부 비활성 클립 또는 효과는 제외됩니다.',' Some disabled clips or effects will be omitted.'):'';
      if(!window.confirm(tr('이 XML을 별도의 새 프로젝트로 열까요? 원래 프로젝트는 덮어쓰지 않아요.','Open this XML as a new project? The original will not be overwritten.')+omission)||!safeToChange())return;
      const saved=await json('/api/save',result.project);
      loadProject(saved.project);
      notify(tr('XML 컷을 새 프로젝트로 가져왔어요.','Imported the XML cuts as a new project.'));
    }catch(e){handleError(e);}
  });
}});
