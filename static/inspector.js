/* Cut Studio UI translations. Project content stays in its original language. */
window.CutStudioLocale = (() => {
  'use strict';
  const data=window.CutStudioLocaleData;
  const preference=data.storageKey;
  let lang=data.defaultLanguage;
  try { lang=data.chooseLanguage(localStorage.getItem(preference)); } catch {}
  const tr=(key,...args)=>data.translate(lang,key,...args);
  const error = value => {
    const message = String(value ?? '');
    const prefix = 'FFmpeg 내보내기 실패: ';
    if (message.startsWith(prefix)) return tr('FFmpeg 내보내기 실패: {0}', message.slice(prefix.length));
    return tr(message);
  };
  const choice = document.querySelector('#ui-language');
  const staticLabels = [];
  // Capture the shipped UI only, before the editor inserts media, project data or status.
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const node = walk.currentNode, original = node.data, key = original.trim();
    if (data.hasTranslation(key) && !node.parentElement.closest('#ui-language')) {
      staticLabels.push(() => { node.data = original.replace(key, () => tr(key)); });
    }
  }
  for (const el of document.querySelectorAll('[title],[aria-label],[placeholder],[alt]')) {
    for (const attr of ['title', 'aria-label', 'placeholder', 'alt']) {
      const key = el.getAttribute(attr);
      if (data.hasTranslation(key)) staticLabels.push(() => el.setAttribute(attr, tr(key)));
    }
  }
  const refresh = () => {
    document.documentElement.lang = lang;
    if (choice) choice.value = lang;
    for (const update of staticLabels) update();
  };
  refresh();
  choice?.addEventListener('change', () => {
    lang = data.chooseLanguage(choice.value);
    try { localStorage.setItem(preference, lang); } catch {}
    refresh();
    window.dispatchEvent(new Event('cutstudio:language'));
  });
  return Object.freeze({tr, error, locale: () => lang === 'en' ? 'en-US' : 'ko-KR'});
})();
/* Cut Studio · integrated clip inspector. No imports or remote assets. */
(() => {
  'use strict';
  const {tr} = window.CutStudioLocale;
  const css=`
  .ceInspector{color:var(--text,#f0f3f7);min-width:0;font:inherit}
  .ceInspector *{box-sizing:border-box}
  .ceInspector [hidden]{display:none!important}
  .ceInspector .ceiHead{display:flex;align-items:flex-start;justify-content:space-between;gap:8px;padding:2px 0 13px}
  .ceInspector .ceiName{margin:0;font-size:15px;font-weight:700;overflow-wrap:anywhere}
  .ceInspector .ceiMeta,.ceInspector .ceiHint{margin:4px 0 0;color:var(--muted,#aeb8cb);font-size:11px;line-height:1.55}
  .ceInspector .ceiBadge{flex:none;padding:3px 7px;background:#203b37;color:#c1f6df;border:1px solid #37574d;border-radius:6px;font-size:10px;font-weight:750;white-space:nowrap}
  .ceInspector .ceiSection{padding:12px 0;border-top:1px solid var(--line,#333947)}
  .ceInspector h3{margin:0 0 8px;font-size:12px}
  .ceInspector .ceiGrid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:7px}
  .ceInspector .ceiSpan{grid-column:1/-1}
  .ceInspector .ceiField{display:grid;gap:4px;min-width:0}
  .ceInspector .ceiField>span{font-size:11px;color:var(--muted,#aeb8cb)}
  .ceInspector input:not([type=checkbox]),.ceInspector textarea{
    width:100%;min-width:0;border:1px solid var(--line,#434a59);border-radius:6px;background:var(--field,#171a21);color:inherit;
    padding:6px 7px;min-height:28px;font:inherit;font-size:12px;
  }
  .ceInspector input[type=color]{padding:3px 5px}
  .ceInspector select{width:100%;min-height:28px;background:#171a21;color:inherit;border:1px solid var(--line,#434a59);border-radius:6px;padding:4px;font:inherit}
  .ceInspector textarea{resize:vertical;line-height:1.5}
  .ceInspector .ceiSwitch{display:flex;align-items:center;gap:6px;font-size:12px;color:var(--text,#f0f3f7);padding-bottom:5px}
  .ceInspector .ceiSwitch input{accent-color:#a7edcd}
  .ceInspector .ceiActions{display:flex;gap:6px;flex-wrap:wrap}
  .ceInspector button{font:inherit;font-size:12px;font-weight:650;border-radius:7px;padding:5px 9px;border:1px solid var(--line,#434a59);background:var(--field,#222732);color:inherit;cursor:pointer}
  .ceInspector button:hover{filter:brightness(1.18)}
  .ceInspector button:focus-visible,.ceInspector input:focus-visible,.ceInspector textarea:focus-visible{outline:2px solid #a7edcd;outline-offset:2px}
  .ceInspector button.ceiDanger{color:#ffc4c4}
  .ceInspector .ceiFontCompare figure{margin:0;min-width:0}
  .ceInspector .ceiFontCompare canvas{width:100%;height:auto;background:#12171d;border:1px solid #535a65;border-radius:4px}
  .ceInspector .ceiEmpty{border:1px dashed var(--line,#434a59);border-radius:8px;padding:14px;margin:4px 0;font-size:12px;color:var(--muted,#aeb8cb);line-height:1.6}
  `;
  const kindLabel={video:tr('영상'),audio:tr('오디오'),image:tr('이미지'),text:tr('텍스트')};
  const round=(n,p=4)=>Number(n.toFixed(p));
  const num=(input,fallback)=>Number.isFinite(input)&&input!==null?input:fallback;
  const clamp=(n,a,b)=>Math.max(a,Math.min(n,b));

  const make=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e;};
  function mount(root, actions){
    if(!root||typeof actions?.updateClip!=='function')throw new TypeError('Inspector mount needs a root and updateClip callback.');
    if(!document.getElementById('cutStudioInspectorStyles')){const style=make('style');style.id='cutStudioInspectorStyles';style.textContent=css;document.head.append(style);}
    root.classList.add('ceInspector');root.replaceChildren();
    const empty=make('p','ceiEmpty',tr('타임라인에서 클립을 선택하면 위치, 길이, 효과를 조절할 수 있어요.'));
    const pane=make('section'), head=make('header','ceiHead'), about=make('div');
    const name=make('h2','ceiName'),meta=make('p','ceiMeta'), badge=make('span','ceiBadge');
    about.append(name,meta);head.append(about,badge);pane.append(head);root.append(empty,pane);
    const all=new Map();
    let project=null,clip=null,asset=null,track=null,signature='',stagedFont=null;
    function group(title){
      const section=make('section','ceiSection');section.append(make('h3','',title));const grid=make('div','ceiGrid');section.append(grid);pane.append(section);return {section,grid};
    }
    function field(grid,label,key,opt={}){
      const wrapper=make('label','ceiField'+(opt.wide?' ceiSpan':''));wrapper.append(make('span','',label));
      const input=make(opt.options?'select':opt.type==='textarea'?'textarea':'input');input.dataset.clipField=key;input.autocomplete='off';
      if(opt.options){for(const [key,label] of opt.options){const item=make('option',null,tr(label));item.value=key;input.append(item);}}
      else if(opt.type==='textarea'){input.rows=3;input.maxLength=240;input.placeholder=tr('화면에 표시할 문구');}
      else {input.type=opt.type||'number';if(opt.bounds){input.min=String(opt.bounds[0]);input.max=String(opt.bounds[1]);}if(opt.step!=null)input.step=String(opt.step);}
      wrapper.append(input);grid.append(wrapper);all.set(key,{wrapper,input,opt});
      input.addEventListener('change',()=>commit(key,input));
      input.addEventListener('keydown',e=>{
        if(e.key==='Enter'&&e.target.tagName==='INPUT'&&e.target.type==='number'){e.preventDefault();e.target.blur();}
        if(e.key==='Escape'){e.preventDefault();if(key==='fontFamily'&&stagedFont){stagedFont=null;refreshFontPreview();}e.target.value=display(key,opt);e.target.blur();}
      });
      if(opt.type==='color'&&key==='color')window.CutStudioASE?.bind(input,wrapper);
      return wrapper;
    }
    const timing=group(tr('타임라인'));
    field(timing.grid,tr('시작 (초)'),'start',{bounds:[0,86400],step:.001,def:0});
    field(timing.grid,tr('길이 (초)'),'duration',{bounds:[.001,86400],step:.001,def:1});
    field(timing.grid,tr('소스 시작 (초)'),'sourceIn',{bounds:[0,86400],step:.001,def:0});
    const transform=group(tr('화면 변형'));
    field(transform.grid,tr('X 위치 (%)'),'x',{bounds:[0,100],step:1,def:.5,factor:100});
    field(transform.grid,tr('Y 위치 (%)'),'y',{bounds:[0,100],step:1,def:.5,factor:100});
    field(transform.grid,tr('크기 (%)'),'scale',{bounds:[5,400],step:1,def:1,factor:100});
    field(transform.grid,tr('회전 (°)'),'rotation',{bounds:[-180,180],step:1,def:0});
    field(transform.grid,tr('불투명도 (%)'),'opacity',{bounds:[0,100],step:1,def:1,factor:100});
    field(transform.grid,tr('혼합 모드'),'blendMode',{def:'normal',options:[['normal','보통'],['multiply','곱하기'],['screen','스크린'],['overlay','오버레이']]});
    const motion=group(tr('위치 애니메이션'));
    const toggleLabel=make('label','ceiSwitch ceiSpan'), toggle=make('input');
    toggle.type='checkbox';toggle.dataset.clipField='positionMotion';toggleLabel.append(toggle,document.createTextNode(tr('종료 위치 사용')));motion.grid.append(toggleLabel);
    field(motion.grid,tr('끝 X 위치 (%)'),'endX',{bounds:[0,100],step:1,def:.5,factor:100});
    field(motion.grid,tr('끝 Y 위치 (%)'),'endY',{bounds:[0,100],step:1,def:.5,factor:100});
    motion.section.append(make('p','ceiHint',tr('시작 위치에서 종료 위치까지 직선으로 이동해요.')));
    const tone=group(tr('이미지 보정'));
    field(tone.grid,tr('밝기 (%)'),'brightness',{bounds:[-50,50],step:1,def:0,factor:100});
    for(const [key,label] of [['contrast','대비 (%)'],['saturation','채도 (%)']])
      field(tone.grid,tr(label),key,{bounds:[key==='contrast'?50:0,key==='contrast'?150:200],step:1,def:1,factor:100});
    const lutPick=make('input');lutPick.type='file';lutPick.accept='.cube';lutPick.hidden=true;lutPick.id='clip-lut-file';
    const lutLabel=make('p','ceiHint ceiSpan');
    const lutImport=make('button',null,tr('3D LUT 가져오기')),lutClear=make('button',null,tr('LUT 제거'));
    const lutBrowse=make('button','ceiSpan',tr('LUT 라이브러리'));lutBrowse.id='browse-clip-lut';lutBrowse.type='button';
    lutBrowse.setAttribute('aria-haspopup','dialog');
    lutBrowse.addEventListener('click',()=>{if(clip)actions.openLutLibrary?.(clip.id);});
    lutImport.type=lutClear.type='button';tone.grid.append(lutImport,lutClear,lutBrowse,lutLabel,lutPick);
    lutImport.addEventListener('click',()=>lutPick.click());
    lutPick.addEventListener('change',()=>{const f=lutPick.files?.[0];if(f&&clip)actions.importLut?.(clip.id,f);lutPick.value='';});
    lutClear.addEventListener('click',()=>{if(clip)actions.updateClip(clip.id,{lutId:null,lutName:null});});
    const crop=group(tr('가장자리 자르기'));
    for(const [key,label] of [['cropLeft','왼쪽 (%)'],['cropRight','오른쪽 (%)'],['cropTop','위쪽 (%)'],['cropBottom','아래쪽 (%)']])
      field(crop.grid,tr(label),key,{bounds:[0,45],step:1,def:0,factor:100});
    const mask=group(tr('레이어 마스크'));
    field(mask.grid,tr('마스크 모양'),'maskShape',{wide:true,def:'none',options:[['none','없음'],['rectangle','사각형'],['ellipse','타원'],['polygon','다각형']]});
    for(const [key,label,d] of [['maskX','중심 X (%)',.5],['maskY','중심 Y (%)',.5],['maskWidth','폭 (%)',.7],['maskHeight','높이 (%)',.7]])
      field(mask.grid,tr(label),key,{bounds:[key==='maskWidth'||key==='maskHeight'?5:0,100],step:1,def:d,factor:100});
    field(mask.grid,tr('페더 (px)'),'maskFeather',{bounds:[0,120],step:1,def:0});
    const invertWrapper=make('label','ceiSwitch ceiSpan'), maskInvert=make('input');
    maskInvert.type='checkbox';maskInvert.dataset.clipField='maskInvert';
    invertWrapper.append(maskInvert,document.createTextNode(tr('마스크 반전')));mask.grid.append(invertWrapper);
    maskInvert.addEventListener('change',()=>{if(clip)actions.updateClip(clip.id,{maskInvert:maskInvert.checked});});
    const featherHint=make('p','ceiHint ceiSpan',tr('페더 픽셀은 애니메이션 배율 적용 전 클립을 기준으로 합니다.'));
    mask.grid.append(featherHint);
    const poly=make('button',null,tr('다각형 점 편집'));poly.type='button';poly.className='ceiSpan';
    poly.addEventListener('click',()=>{if(clip)actions.openPolygon?.(clip.id);});mask.grid.append(poly);
    const trackMask=make('button',null,tr('마스크 추적')), clearTrack=make('button',null,tr('추적 끄기'));
    const similarityTrack=make('button',null,tr('회전·크기 추적'));similarityTrack.dataset.maskSimilarity='track';
    similarityTrack.addEventListener('click',()=>{if(clip)actions.trackMask?.(clip.id,'similarity');});
    const multiPatchTrack=make('button',null,tr('다중 영역 추적 (실험적)'));multiPatchTrack.dataset.maskMultiPatch='track';
    multiPatchTrack.addEventListener('click',()=>{if(clip)actions.trackMask?.(clip.id,'multiPatchSimilarity');});
    const cycleTrack=make('button',null,tr('다중 영역 왕복 검증 (실험적)'));cycleTrack.dataset.maskMultiPatchCycle='track';
    cycleTrack.addEventListener('click',()=>{if(clip)actions.trackMask?.(clip.id,'multiPatchCycle');});
    for(const b of [trackMask,similarityTrack,multiPatchTrack,cycleTrack,clearTrack]){b.type='button';b.className='ceiSpan';mask.grid.append(b);}
    trackMask.dataset.maskTranslation='track';
    trackMask.addEventListener('click',()=>{if(clip)actions.trackMask?.(clip.id);});
    clearTrack.addEventListener('click',()=>{if(clip)actions.updateClip(clip.id,{maskKeys:null,maskSimilarity:null});});
    const fade=group(tr('화면 페이드'));
    for(const [key,label] of [['fadeIn','페이드 인 (초)'],['fadeOut','페이드 아웃 (초)']])
      field(fade.grid,tr(label),key,{bounds:[0,900],step:.01,def:0});
    const typ=group(tr('텍스트'));
    field(typ.grid,tr('문구'),'text',{type:'textarea',wide:true,def:''});
    field(typ.grid,tr('제목 글꼴'),'fontFamily',{wide:true,def:'Apple SD Gothic Neo',options:(actions.titleFonts??[]).map(f=>[f,f])});
    const fontWarning=make('p','ceiHint ceiSpan',tr('임시 대체 글꼴로 미리 보고 있어요. 글꼴을 고르면 줄 너비가 달라질 수 있어요.'));
    fontWarning.setAttribute('role','status');typ.grid.append(fontWarning);
    const comparison=make('div','ceiFontCompare ceiGrid ceiSpan');
    const proof=make('p','ceiHint ceiSpan',tr('임시 대체 글꼴과 후보 글꼴의 제목 크기를 비교합니다. 원래 글꼴은 이 환경에서 측정할 수 없어요.'));
    const faces=[0,1].map(()=>{
      const figure=make('figure'), canvas=make('canvas'), caption=make('figcaption','ceiHint');
      canvas.width=240;canvas.height=86;canvas.setAttribute('aria-hidden','true');figure.append(canvas,caption);
      comparison.append(figure);return {canvas,caption};
    });
    const delta=make('p','ceiHint ceiSpan');delta.dataset.fontBounds='';delta.setAttribute('role','status');
    const applyFont=make('button',null,tr('이 제목에 글꼴 적용'));
    const cancelFont=make('button',null,tr('선택 취소'));
    applyFont.type=cancelFont.type='button';applyFont.dataset.fontApply='';cancelFont.dataset.fontCancel='';
    comparison.prepend(proof);comparison.append(delta,applyFont,cancelFont);
    comparison.hidden=true;typ.grid.append(comparison);
    function refreshFontPreview(){
      comparison.hidden=!stagedFont;
      if(!stagedFont||!clip)return;
      const families=[actions.titleFonts[0],stagedFont], bounds=[];
      const px=Math.max(9,Math.round(clip.fontSize*clip.scale));
      const lines=clip.text.replaceAll('\t','    ').split('\n',16), spacing=clip.lineSpacing??8;
      const align=['left','center','right'].includes(clip.textAlign)?clip.textAlign:'center';
      const plans=faces.map(({canvas,caption},i)=>{
        const ctx=canvas.getContext('2d'), family=families[i];
        caption.textContent=tr(i?'후보 글꼴: {0}':'임시 글꼴: {0}',family);
        ctx.font=family?`${px}px "${family}"`:`${px}px sans-serif`;
        ctx.textAlign=align;ctx.textBaseline='alphabetic';
        const rows=lines.map((line,row)=>[line,px*.32+(row-(lines.length-1)/2)*(px+spacing)]);
        let left=Infinity,right=-Infinity,top=Infinity,bottom=-Infinity;
        for(const [line,y] of rows){
          if(!line.trim())continue;
          const m=ctx.measureText(line);
          left=Math.min(left,-m.actualBoundingBoxLeft);right=Math.max(right,m.actualBoundingBoxRight);
          top=Math.min(top,y-m.actualBoundingBoxAscent);bottom=Math.max(bottom,y+m.actualBoundingBoxDescent);
        }
        if(!Number.isFinite(left))left=right=top=bottom=0;
        bounds.push([Math.ceil(right-left),Math.ceil(bottom-top)]);
        return {ctx,canvas,left,right,top,bottom,rows};
      });
      // Use one shared scale and coordinate system so wider titles really appear wider.
      const minX=Math.min(...plans.map(q=>q.left)),maxX=Math.max(...plans.map(q=>q.right));
      const minY=Math.min(...plans.map(q=>q.top)),maxY=Math.max(...plans.map(q=>q.bottom));
      const fit=Math.min(1,224/Math.max(1,maxX-minX),70/Math.max(1,maxY-minY));
      for(const {ctx,canvas,rows} of plans){
        ctx.clearRect(0,0,canvas.width,canvas.height);
        ctx.save();ctx.translate(120-fit*(minX+maxX)/2,43-fit*(minY+maxY)/2);ctx.scale(fit,fit);ctx.fillStyle='#fff';
        for(const [line,y] of rows)ctx.fillText(line,0,y);
        ctx.restore();
      }
      const [a,b]=bounds, signed=n=>(n>0?'+':'')+n;
      delta.textContent=tr('제목 범위 {0} × {1} px → {2} × {3} px (변화 {4} × {5} px)',...a,...b,signed(b[0]-a[0]),signed(b[1]-a[1]));
    }
    applyFont.addEventListener('click',()=>{
      if(clip?.kind!=='text'||!stagedFont||!actions.titleFonts.includes(stagedFont)||track?.locked)return;
      actions.updateClip(clip.id,{fontFamily:stagedFont});
    });
    cancelFont.addEventListener('click',()=>{
      stagedFont=null;all.get('fontFamily').input.value=display('fontFamily',all.get('fontFamily').opt);
      refreshFontPreview();
    });
    field(typ.grid,tr('제목 정렬'),'textAlign',{def:'center',options:[['left','왼쪽 정렬'],['center','가운데 정렬'],['right','오른쪽 정렬']]});
    field(typ.grid,tr('줄 간격 (px)'),'lineSpacing',{bounds:[0,120],step:1,def:8});
    typ.grid.append(make('p','ceiHint ceiSpan',tr('X 위치는 정렬 기준점이에요. 문구는 최대 16줄이에요.')));
    field(typ.grid,tr('글자 크기 (px)'),'fontSize',{bounds:[16,240],step:1,def:64});
    field(typ.grid,tr('글자색'),'color',{type:'color',def:'#ffffff'});
    const audio=group(tr('오디오'));
    const audioFx=window.CutStudioAudioFX?.mount(audio.section,actions.updateClip);
    field(audio.grid,tr('볼륨 (%)'),'volume',{bounds:[0,200],step:1,def:1,factor:100});
    for(const [key,label] of [['audioFadeIn','페이드 인 (초)'],['audioFadeOut','페이드 아웃 (초)']])
      field(audio.grid,tr(label),key,{bounds:[0,900],step:.01,def:0});
    const commands=group(tr('클립 관리'));
    const buttons=make('div','ceiActions ceiSpan');commands.grid.append(buttons);
    const duplicate=make('button',null,tr('클립 복제')), remove=make('button','ceiDanger',tr('클립 삭제'));
    for(const b of [duplicate,remove])b.type='button';
    const ripple=make('button',null,tr('리플 삭제'));ripple.type='button';
    ripple.hidden=typeof actions.rippleDelete!=='function';
    ripple.addEventListener('click',()=>{if(clip)actions.rippleDelete(clip.id);});
    const dissolve=make('button',null,tr('겹친 클립 디졸브'));dissolve.type='button';
    dissolve.addEventListener('click',()=>{if(clip)actions.dissolveOverlap?.(clip.id);});
    buttons.append(duplicate,remove,ripple,dissolve);
    duplicate.hidden=typeof actions.duplicateClip!=='function';remove.hidden=typeof actions.removeClip!=='function';
    commands.section.hidden=duplicate.hidden&&remove.hidden;
    duplicate.addEventListener('click',()=>{if(clip)actions.duplicateClip?.(clip.id);});
    remove.addEventListener('click',()=>{if(clip)actions.removeClip?.(clip.id);});
    toggle.addEventListener('change',()=>{
      if(!clip)return;
      actions.updateClip(clip.id,toggle.checked
        ? {endX:num(clip.x,.5),endY:num(clip.y,.5)}
        : {endX:null,endY:null});
    });
    function display(key,opt){
      const v=clip?.[key]??((key==='endX'||key==='endY')?(clip?.[key.slice(-1).toLowerCase()]??opt.def):opt.def);
      return typeof v==='number'?String(round(v*(opt.factor||1),opt.factor?2:3)):v;
    }
    function commit(key,input){
      if(!clip)return;
      const opt=all.get(key).opt;
      let value;
      if(opt.options){value=input.value;if(!opt.options.some(([k])=>k===value))return; if(key==='maskShape'&&value==='polygon'&&!clip.maskPath?.length){actions.openPolygon?.(clip.id);input.value=display(key,opt);return;}}
      else if(opt.type==='textarea')value=input.value.slice(0,240);
      else if(opt.type==='color')value=/^#[0-9a-f]{6}$/i.test(input.value)?input.value:opt.def;
      else {
        const n=Number(input.value), [min,max]=opt.bounds;
        if(input.value.trim()===''||!Number.isFinite(n)){input.value=display(key,opt);return;}
        value=round(clamp(n,min,max)/(opt.factor||1));
        if(['start','duration','sourceIn'].includes(key)){
          const fps=Number(project.fps)||30, one=1/fps;
          value=round(Math.round(value*fps)/fps,6);
          if(key==='duration')value=Math.max(1/fps,value);
          if(['video','audio'].includes(clip.kind)&&asset?.duration>0){
            if(key==='duration')value=Math.min(value,Math.max(one,asset.duration-num(clip.sourceIn,0)));
            if(key==='sourceIn')value=Math.min(value,Math.max(0,asset.duration-num(clip.duration,one)));
          }
        }
      }
      if(key==='fontFamily'&&!actions.titleFonts.includes(clip.fontFamily??opt.def)){
        stagedFont=value;refreshFontPreview();return;
      }
      if (/^(audio)?fade(in|out)$/i.test(key)) value=Math.min(value,clip.duration/2);
      if(clip[key]===value)return;
      actions.updateClip(clip.id,{[key]:value});
      input.value=display(key,opt);
    }
    function render(doc,id){
      project=doc;clip=doc?.clips?.find(c=>c.id===id)??null;
      asset=doc?.assets?.find(a=>a.id===clip?.assetId);track=doc?.tracks?.find(t=>t.id===clip?.trackId);
      empty.hidden=!!clip;pane.hidden=!clip;if(!clip){signature='';stagedFont=null;return;}
      const sig=clip.id+':'+clip.kind;
      const changed=signature!==sig;signature=sig;if(changed)stagedFont=null;
      name.textContent=clip.kind==='text'?(clip.text||tr('텍스트')).split('\n')[0].slice(0,58):(asset?.name||tr('미디어 클립'));
      meta.textContent=[track?.name,asset?.width&&asset?.height?asset.width+' × '+asset.height:null].filter(Boolean).join(' · ');
      badge.textContent=kindLabel[clip.kind]||tr('클립');
      const visual=clip.kind!=='audio', media=clip.kind==='audio'||clip.kind==='video';
      const animated=Number.isFinite(clip.endX)&&Number.isFinite(clip.endY);
      all.get('sourceIn').wrapper.hidden=!media;
      all.get('blendMode').wrapper.hidden=clip.kind!=='image';
      transform.section.hidden=!visual;motion.section.hidden=!visual;
      crop.section.hidden=!['video','image'].includes(clip.kind);
      mask.section.hidden=!['video','image'].includes(clip.kind);
      for(const k of ['maskX','maskY','maskWidth','maskHeight'])
        all.get(k).wrapper.hidden=!['ellipse','rectangle'].includes(clip.maskShape);
      all.get('maskFeather').wrapper.hidden=invertWrapper.hidden=featherHint.hidden=!['ellipse','rectangle','polygon'].includes(clip.maskShape);
      maskInvert.checked=clip.maskInvert===true;
      dissolve.hidden=!visual||typeof actions.dissolveOverlap!=='function';
      trackMask.hidden=clip.kind!=='video'||Boolean(clip.maskCompound)||!(['ellipse','rectangle'].includes(clip.maskShape)||clip.maskShape==='polygon'&&clip.maskPath?.length>=3);
      similarityTrack.hidden=trackMask.hidden||clip.maskShape==='polygon';
      multiPatchTrack.hidden=similarityTrack.hidden;cycleTrack.hidden=similarityTrack.hidden||clip.duration<.67||clip.duration>3;
      clearTrack.hidden=clip.kind!=='video'||!clip.maskKeys?.length;
      fade.section.hidden=!visual;
      tone.section.hidden=clip.kind!=='video'&&clip.kind!=='image';
      lutClear.disabled=!clip.lutId;lutLabel.textContent=clip.lutName||'';
      typ.section.hidden=clip.kind!=='text';
      const fontInput=all.get('fontFamily').input;
      const requested=clip.fontFamily??'Apple SD Gothic Neo';
      const unavailable=clip.kind==='text'&&!actions.titleFonts?.includes(requested);
      fontWarning.hidden=!unavailable;
      if(!unavailable)stagedFont=null;
      applyFont.disabled=track?.locked===true;
      refreshFontPreview();
      fontInput.querySelector('[data-missing-font]')?.remove();
      if(unavailable){
        const placeholder=make('option',null,tr('누락 글꼴: {0}',requested));
        placeholder.value=requested;placeholder.disabled=true;placeholder.dataset.missingFont='true';
        fontInput.prepend(placeholder);
      }
      audio.section.hidden=clip.kind!=='audio'&&!(clip.kind==='video'&&asset?.hasAudio&&!clip.audioDetached);
      audioFx?.render(clip,audio.section.hidden);
      toggle.checked=animated;all.get('endX').wrapper.hidden=!animated;all.get('endY').wrapper.hidden=!animated;
      for(const [key,{input,opt}] of all)if(changed||document.activeElement!==input)input.value=key==='fontFamily'&&stagedFont?stagedFont:display(key,opt);
    }
    render(null,null);
    return {render};
  }
  window.CutStudioInspector=Object.freeze({mount});
})();
