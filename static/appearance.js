// Theme, contrast, interface size, target size and focus rings. The light and high-contrast
// themes are derived from the colours of the loaded style sheets, so that every module follows
// them without a second set of rules. The program picture itself is never recoloured.
(() => {
  'use strict';
  const SCALES=Object.freeze([100,110,125,150]);
  const DEFAULTS=Object.freeze({theme:'dark',contrast:'normal',scale:100,targets:'normal',focus:'normal'});
  const CHOICES=Object.freeze({theme:['dark','light','system'],contrast:['normal','high'],scale:SCALES,targets:['normal','large'],focus:['normal','strong']});
  const settingsFrom=raw=>Object.fromEntries(Object.entries(CHOICES).map(([k,rows])=>[k,rows.includes(raw?.[k])?raw[k]:DEFAULTS[k]]));
  const clamp=(n,lo,hi)=>Math.min(hi,Math.max(lo,n));

  // Colours: [red, green, blue] from 0 to 1 and an alpha value.
  function parse(text){
    if(/^(white|black)$/i.test(text))return {rgb:/w/i.test(text)?[1,1,1]:[0,0,0],alpha:1};
    const hex=/^#([0-9a-f]{3,8})$/i.exec(text)?.[1];
    if(hex&&[3,4,6,8].includes(hex.length)){
      const full=hex.length<6?[...hex].map(c=>c+c).join(''):hex,at=i=>parseInt(full.slice(i,i+2),16)/255;
      return {rgb:[at(0),at(2),at(4)],alpha:full.length===8?at(6):1};
    }
    const parts=/^rgba?\(([^)]*)\)$/i.exec(text)?.[1].split(/[\s,/]+/).filter(Boolean);
    if(!parts||parts.length<3)return null;
    const [r,g,b]=parts.map(Number),alpha=parts[3]===undefined?1:parts[3].endsWith('%')?parseFloat(parts[3])/100:Number(parts[3]);
    return [r,g,b,alpha].every(Number.isFinite)?{rgb:[r/255,g/255,b/255],alpha}:null;
  }
  const linear=v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4;
  const encoded=v=>v<=.0031308?12.92*v:1.055*v**(1/2.4)-.055;
  const luminance=rgb=>{const [r,g,b]=rgb.map(linear);return .2126*r+.7152*g+.0722*b;};
  function contrast(a,b){const [x,y]=[luminance(a),luminance(b)].sort((p,q)=>q-p);return (x+.05)/(y+.05);}
  function toLab(rgb){
    const [r,g,b]=rgb.map(linear);
    const l=Math.cbrt(.4122214708*r+.5363325363*g+.0514459929*b),m=Math.cbrt(.2119034982*r+.6806995451*g+.1073969566*b),s=Math.cbrt(.0883024619*r+.2817188376*g+.6299787005*b);
    return [.2104542553*l+.793617785*m-.0040720468*s,1.9779984951*l-2.428592205*m+.4505937099*s,.0259040371*l+.7827717662*m-.808675766*s];
  }
  function fromLab([L,a,b]){
    const l=(L+.3963377774*a+.2158037573*b)**3,m=(L-.1055613458*a-.0638541728*b)**3,s=(L-.0894841775*a-1.291485548*b)**3;
    return [4.0767416621*l-3.3077115913*m+.2309699292*s,-1.2684380046*l+2.6097574011*m-.3413193965*s,-.0041960863*l-.7034186147*m+1.707614701*s].map(v=>encoded(clamp(v,0,1)));
  }
  // The new lightness of one colour. `role` is ink (text and icons), edge or surface.
  function lightness(L,role,{light,high}){
    let next=light?clamp(1.17-L,.17,.995):L;
    if(!high)return next;
    if(role==='surface')return next<.6?next*.55:1-(1-next)*.3;
    if(role==='edge')return light?Math.min(next,.5):Math.max(next,.68);
    return next>=.5?next+(1-next)*.65:next*.6;
  }
  const recolour=(rgb,role,options)=>{const [L,a,b]=toLab(rgb),next=lightness(L,role,options);return next===L?rgb:fromLab([next,a,b]);};
  // Moves text away from its background until the wanted ratio is reached.
  function readable(ink,surface,ratio){
    if(contrast(ink,surface)>=ratio)return ink;
    let [L,a,b]=toLab(ink);
    const up=contrast([1,1,1],surface)>=contrast([0,0,0],surface);
    for(let i=0;i<50;i++){
      L=clamp(L+(up?.02:-.02),0,1);const next=fromLab([L,a,b]);
      if(contrast(next,surface)>=ratio)return next;
    }
    return up?[1,1,1]:[0,0,0];
  }
  const print=(rgb,alpha)=>{const v=rgb.map(n=>Math.round(clamp(n,0,1)*255));return alpha<1?'rgba('+v.join(',')+','+Number(alpha.toFixed(3))+')':'rgb('+v.join(',')+')';};
  const COLOUR=/#[0-9a-f]{3,8}\b|rgba?\([^)]*\)|\b(?:white|black)\b/gi;
  const INK=new Set(['color','fill','stroke','caret-color','accent-color','-webkit-text-fill-color']);
  const role=name=>INK.has(name)||/^--(text|muted|accent|focus)$/.test(name)?'ink':/^(border|outline|column-rule|text-decoration)/.test(name)||name==='--line'?'edge':
    /^(background|scrollbar-color)/.test(name)||name.startsWith('--')?'surface':null;
  // Pictures, clips on the timeline and drawings keep their own colours in every theme.
  const KEEP=/viewer-stage|canvas|::backdrop|tl-(overview-)?clip|[-_.#]wave|scope|histogram|filmstrip/;
  const PANEL=parse('#1e2127').rgb,LINE='#30333c';
  const only=value=>{const found=value.match(COLOUR);return found?.length===1?parse(found[0]):null;};
  // The colour declarations of one rule in the chosen theme, in their original order. Rules that
  // only clear a colour are repeated too, because the derived sheet comes after the others.
  // options.vars: the colour variables of :root as written, to know the fill behind a text.
  function themed(selector,declarations,options){
    const plain=!options.light&&!options.high,keep=KEEP.test(selector),rows=[],ratio=options.high?7:4.5;
    const entry=/(^|[\s,>(])(input|select|textarea)\b/.test(selector),panel=plain?PANEL:recolour(PANEL,'surface',options);
    let surface=null;
    for(const [name,value] of declarations){
      const kind=role(name),boundary=entry&&!keep&&kind==='edge'&&name.startsWith('border');
      if(!kind||name.startsWith('--')&&value.search(COLOUR)<0)continue;
      const source=boundary?value.replace(/var\(--line\)/g,LINE):value;
      const next=keep?value:source.replace(COLOUR,text=>{
        const c=parse(text);
        if(!c)return text;
        const mapped=plain?c.rgb:recolour(c.rgb,kind,options);
        // The outline of an entry field is what shows where to type.
        return print(boundary&&c.alpha===1?readable(mapped,panel,3):mapped,c.alpha);
      });
      if(/^background(-color)?$/.test(name)){
        const variable=/^var\((--[\w-]+)\)/.exec(value)?.[1],c=only(variable?options.vars?.[variable]??'':value);
        surface=c?.alpha===1?plain?c.rgb:recolour(c.rgb,variable?role(variable):'surface',options):null;
      }
      if(!plain||name==='color'||boundary)rows.push([name,next]);
    }
    if(!keep)for(const row of rows){
      if(row[0]!=='color')continue;
      const ink=parse(row[1].replace(/\s*!important$/,''));
      if(!ink||ink.alpha<1)continue;
      // Text without its own fill sits on a panel, unless it is meant for a coloured fill.
      const under=surface??((toLab(ink.rgb)[0]>.5)===!options.light?panel:null);
      if(under)row[1]=print(readable(ink.rgb,under,ratio),1)+(row[1].includes('!important')?' !important':'');
    }
    return rows;
  }
  const declarationsOf=text=>text.split(/;(?![^(]*\))/).map(part=>{const at=part.indexOf(':');return at<0?null:[part.slice(0,at).trim(),part.slice(at+1).trim()];}).filter(Boolean);
  function rootColours(rules,vars={}){
    for(const rule of rules)if(rule.selectorText===':root')for(const [name,value] of declarationsOf(rule.style.cssText))if(name.startsWith('--')&&only(value))vars[name]=value;
    return vars;
  }
  function deriveRules(rules,options){
    let css='';
    for(const rule of rules){
      if(rule.selectorText&&rule.style){
        const rows=themed(rule.selectorText,declarationsOf(rule.style.cssText),options);
        if(rows.length)css+=rule.selectorText+'{'+rows.map(r=>r.join(':')).join(';')+'}\n';
      }else if(rule.cssRules&&typeof rule.conditionText==='string'){
        const inner=deriveRules(rule.cssRules,options),kind=rule.media?'@media ':rule.containerQuery!=null?'@container ':'@supports ';
        if(inner)css+=kind+rule.conditionText+'{'+inner+'}\n';
      }
    }
    return css;
  }
  const pure={DEFAULTS,CHOICES,settingsFrom,parse,contrast,recolour,readable,themed,declarationsOf,rootColours,deriveRules};
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze(pure);return;}

  const F=window.CutStudioFeatures,STORE='cutStudioAppearance-v1';
  F.register('appearance',host=>{
    const {field,select,node,button}=F.ui,t=host.text,root=document.documentElement;
    let settings=DEFAULTS;
    try{settings=settingsFrom(JSON.parse(localStorage.getItem(STORE)));}catch{}
    const system=window.matchMedia('(prefers-color-scheme: light)'),more=window.matchMedia('(prefers-contrast: more)');
    F.ui.style('appearance',`
:root{--ui-scale:1;--target:24px;--focus:#ffd47f}
:root[data-ui-light]{color-scheme:light}
:root[data-targets=large]{--target:36px}
:where(button:not(:empty,.tl-line *),select,summary,input:not([type=range],[type=checkbox],[type=radio],.sr)){min-height:var(--target)}
:where(button:not(:empty,.tl-line *)){min-width:var(--target)}
.tl-label :is(button,select),.proxy-asset,.hardware-proxy-asset,.asset-usage-open{min-height:24px}
.tl-label button,.proxy-asset,.hardware-proxy-asset,.top-actions #export-format-open{min-width:24px}
:root[data-targets=large] :is(button:not(:empty,.tl-line *,.tl-label *),select:not(.tl-label *),summary,input:not([type=range],[type=checkbox],[type=radio],.sr)){min-height:36px}
:root[data-targets=large] button:not(:empty,.tl-line *,.tl-label *){min-width:36px}
:root[data-targets=large] :is(input[type=checkbox],input[type=radio]){width:24px;height:24px}
:root[data-targets=large] .timeline-toolbar{padding-block:4px}
:is(button,input,select,textarea,summary,a,[tabindex]):focus-visible{outline:2px solid var(--focus)}
:where(select,textarea,summary):focus-visible{outline-offset:2px}
:root[data-focus=strong] :is(button,input,select,textarea,summary,a,[tabindex]):focus-visible{outline-width:4px;outline-offset:0}
#timeline-scroll{scroll-padding:30px 24px 24px 160px}
dialog{scroll-padding-block:64px 24px}
:root:is([data-ui-scaled],[data-targets=large]) body{grid-template-rows:auto minmax(0,1fr) auto}
.topbar,.footbar,.timeline-toolbar,.media-panel>:not(.workspace-splitter),.properties-panel>:not(.workspace-splitter),.viewer-panel>:not(#viewer-stage,.workspace-splitter),
.tl-clip-label,.tl-track-name,.feature-dialog>*,.feature-menu,#open-overlay>*,#export-overlay>*,#new-overlay>*,#shortcut-dialog>*,#command-search-dialog>*,#marks-dialog>*,#tracks-overlay>*{zoom:var(--ui-scale)}
@media(max-height:620px){body{overflow:auto}}
:where(:root[data-ui-light] canvas:not(.tl-clip *)){background-color:#17191e}
#project-status[data-state=error]:not(:empty)::before,.feature-status[data-state=error]:not(:empty)::before{content:"⚠ "}
.tl-track.is-active .tl-track-name{text-decoration:underline;text-underline-offset:3px}
.tl-track.is-locked .tl-track-name::before{content:"";display:inline-block;width:9px;height:11px;margin-inline-end:4px;vertical-align:-1px;background:currentColor;
clip-path:polygon(evenodd,0 45%,14% 45%,14% 25%,30% 5%,70% 5%,86% 25%,86% 45%,100% 45%,100% 100%,0 100%,0 45%,34% 45%,34% 30%,42% 20%,58% 20%,66% 30%,66% 45%,34% 45%)}
.tl-clip.is-selected::after{content:"✓";content:"✓" / "";position:absolute;right:9px;top:1px;font-size:10px;line-height:1.2;pointer-events:none}
.asset-card:is(.selected,.is-selected) .asset-name::before{content:"✓ ";content:"✓ " / ""}
button[aria-pressed=true]{box-shadow:inset 0 -2px 0 currentColor}
html[lang=en] .asset-list:empty::after{content:"Import media to start editing."}
html[lang=en] #project-list:empty::after{content:"No saved projects."}`);

    const derived=node('style');derived.id='derived-theme';
    let pending=0;
    function derive(){
      pending=0;
      const options={light:settings.theme==='light'||settings.theme==='system'&&system.matches,high:settings.contrast==='high'||more.matches};
      root.toggleAttribute('data-ui-light',options.light);
      // A sheet added by a browser extension may refuse to be read.
      const rulesOf=sheet=>{try{return sheet.cssRules;}catch{return [];}};
      const sheets=[...document.styleSheets].filter(sheet=>sheet.ownerNode!==derived&&!sheet.disabled);
      options.vars={};for(const sheet of sheets)rootColours(rulesOf(sheet),options.vars);
      derived.textContent=sheets.map(sheet=>{
        const css=deriveRules(rulesOf(sheet),options);
        return css&&sheet.media?.length?'@media '+sheet.media.mediaText+'{'+css+'}\n':css;
      }).join('');
      if(document.head.lastElementChild!==derived)document.head.append(derived);
    }
    const later=()=>{pending||=setTimeout(derive,120);};
    function apply(){
      root.style.setProperty('--ui-scale',String(settings.scale/100));root.toggleAttribute('data-ui-scaled',settings.scale!==100);
      root.dataset.targets=settings.targets;root.dataset.focus=settings.focus;derive();
    }
    function change(patch){settings=settingsFrom({...settings,...patch});try{localStorage.setItem(STORE,JSON.stringify(settings));}catch{}apply();}
    // Modules add their style sheets when they first draw something.
    new MutationObserver(rows=>{if(rows.some(r=>[...r.addedNodes].some(n=>n!==derived&&['STYLE','LINK'].includes(n.nodeName))))later();}).observe(document.head,{childList:true});
    system.addEventListener('change',later);more.addEventListener('change',later);

    const panel=F.ui.dialog({id:'appearance-options',ko:'화면과 접근성 설정',en:'Appearance and accessibility',build(body){
      const choose=(name,rows,ko,en)=>{
        const s=select(rows.map(([v,a,b])=>[String(v),t(a,b)]),String(settings[name]));
        s.addEventListener('change',()=>change({[name]:name==='scale'?Number(s.value):s.value}));
        body.append(field(t(ko,en),s));
      };
      choose('theme',[['dark','어둡게','Dark'],['light','밝게','Light'],['system','시스템 설정 따르기','Follow the system']],'테마','Theme');
      choose('contrast',[['normal','보통 (시스템의 대비 높이기를 따라요)','Normal (follows increased contrast of the system)'],['high','높게','High']],'대비','Contrast');
      choose('scale',SCALES.map(n=>[n,n+'%',n+'%']),'버튼과 글자 크기','Size of controls and text');
      choose('targets',[['normal','보통 (24px 이상)','Normal (24 px or more)'],['large','크게 (36px 이상)','Large (36 px or more)']],'누르는 영역','Target size');
      choose('focus',[['normal','보통','Normal'],['strong','굵게','Thick']],'포커스 테두리','Focus ring');
      const status=window.CutStudioStatus;
      if(status){
        const s=select([['all',t('모두 읽기','Everything')],['important',t('편집 결과·오류·작업만','Edits, errors and jobs only')],['off',t('읽지 않기','Nothing')]],status.level);
        s.addEventListener('change',()=>status.setLevel(s.value));
        body.append(field(t('화면 읽기 프로그램 알림','Screen reader announcements'),s));
      }
      body.append(node('p',null,t('프로그램 모니터의 영상 색은 테마와 관계없이 그대로예요.','The picture in the program monitor keeps its colours in every theme.')),
        F.ui.actions(button(t('기본값 복원','Restore defaults'),()=>{change(DEFAULTS);panel.refresh();panel.body.querySelector('.feature-actions button')?.focus();})));
    }});
    F.command({id:'view.appearance',ko:'화면과 접근성 설정',en:'Appearance and accessibility',group:'view',keywords:'theme contrast zoom 테마 대비 밝은 어두운 글자 크기 고대비',run:()=>panel.open()});
    F.command({id:'view.theme',ko:'밝은/어두운 테마 전환',en:'Switch between light and dark',group:'view',keywords:'theme 테마',
      run:()=>change({theme:root.hasAttribute('data-ui-light')?'dark':'light'})});
    apply();
  },950);
})();
