// Caption languages: a project can hold several caption tracks, each with a language (BCP 47), a name,
// a shared style and a choice of what the export does with it. The cues stay ordinary text clips.
(() => {
  'use strict';
  const MAX_TRACKS=16,MAX_CLIPS=180,MAX_STYLES=32,MAX_TEXT=240,MAX_LINES=16;
  const OUTPUTS=['view','burn','file','both','off'],FORMATS=['srt','vtt','sbv','ass'];
  const FONTS=['Apple SD Gothic Neo','AppleGothic','AppleMyungjo','Arial','Georgia','Times New Roman'];
  const LOOK=['fontFamily','fontSize','color','opacity','rotation','lineSpacing'];
  // [tag, Korean name, English name, other codes used in file names]
  const COMMON=[
    ['ko','한국어','Korean','kor'],['en','영어','English','eng'],['ja','일본어','Japanese','jpn jp'],
    ['zh-Hans','중국어(간체)','Chinese (Simplified)','chs zho chi'],['zh-Hant','중국어(번체)','Chinese (Traditional)','cht'],
    ['es','스페인어','Spanish','spa'],['fr','프랑스어','French','fra fre'],['de','독일어','German','deu ger'],
    ['it','이탈리아어','Italian','ita'],['pt','포르투갈어','Portuguese','por'],['pt-BR','포르투갈어(브라질)','Portuguese (Brazil)','pob'],
    ['ru','러시아어','Russian','rus'],['uk','우크라이나어','Ukrainian','ukr'],['pl','폴란드어','Polish','pol'],
    ['nl','네덜란드어','Dutch','nld dut'],['sv','스웨덴어','Swedish','swe'],['tr','튀르키예어','Turkish','tur'],
    ['vi','베트남어','Vietnamese','vie'],['th','태국어','Thai','tha'],['id','인도네시아어','Indonesian','ind'],
    ['ms','말레이어','Malay','msa may'],['fil','필리핀어','Filipino','tgl'],['mn','몽골어','Mongolian','mon'],
    ['hi','힌디어','Hindi','hin'],['ar','아랍어','Arabic','ara']
  ];
  const TAG=/^([a-z]{2,3})(?:-([a-z]{4}))?(?:-([a-z]{2}|[0-9]{3}))?((?:-(?:[a-z0-9]{5,8}|[0-9][a-z0-9]{3}))*)((?:-x(?:-[a-z0-9]{1,8})+)?)$/;

  // Canonical BCP 47 tag (language, script, region, variants, private use), or null.
  function tag(value){
    const text=typeof value==='string'?value.trim().replace(/_/g,'-').toLowerCase():'';
    const m=text.length<=35?TAG.exec(text):null;
    if(!m)return null;
    return m[1]+(m[2]?'-'+m[2][0].toUpperCase()+m[2].slice(1):'')+(m[3]?'-'+m[3].toUpperCase():'')+m[4]+m[5];
  }
  // What a person types: a tag, a three-letter code or a language name in Korean or English.
  function parseLanguage(value){
    const text=String(value??'').trim().toLowerCase();
    const known=COMMON.find(([,ko,en,codes])=>ko===text||en.toLowerCase()===text||codes.split(' ').includes(text));
    return known?known[0]:tag(text);
  }
  function languageName(value,english=false){
    if(value==='und')return english?'Language not set':'언어 미지정';
    const known=COMMON.find(row=>row[0]===value);
    if(known)return known[english?2:1];
    try{return new Intl.DisplayNames([english?'en':'ko'],{type:'language',fallback:'none'}).of(value)??value;}
    catch{return value;}
  }
  const familiar=value=>COMMON.some(row=>row[0].split('-')[0]===value.split('-')[0]);
  // "movie.ko.srt", "movie_en.vtt", "movie [pt-BR].ass"; otherwise the script of the text itself.
  function guessLanguage(filename,text=''){
    const last=String(filename??'').replace(/\.[^.]*$/,'').split(/[.\s_[\]()]+/).filter(Boolean).at(-1)??'';
    for(const part of [last,last.split('-').at(-1)]){
      const found=parseLanguage(part);
      if(found&&familiar(found))return found;
    }
    const count=pattern=>(text.match(pattern)??[]).length;
    const hangul=count(/[가-힣]/g),kana=count(/[ぁ-ヿ]/g),letters=count(/\p{L}/gu);
    if(kana&&kana>=hangul)return 'ja';
    return hangul&&hangul*5>=letters?'ko':'und';
  }

  const tracksOf=p=>p.tracks.filter(track=>track.type==='visual'&&track.role==='caption');
  const cuesOf=(p,trackId)=>p.clips.filter(clip=>clip.trackId===trackId&&clip.kind==='text');
  const info=track=>({language:'und',style:'',output:'view',format:'srt',...track?.caption});
  // The saved form keeps only what differs from the defaults.
  function stored({language,style,output,format}){
    const row={language:language??'und'};
    if(style)row.style=style;
    if(output&&output!=='view')row.output=output;
    if(format&&format!=='srt')row.format=format;
    return row;
  }
  const change=(track,patch)=>{track.caption=stored({...info(track),...patch});};
  function uniqueName(names,base,limit=80){
    const first=Array.from(base).slice(0,limit-4).join('');
    for(let n=1;;n++){const name=n===1?first:first+' '+n;if(!names.includes(name))return name;}
  }

  // -- Text geometry shared with the preview and the renderer ----------------
  const lineCount=text=>Math.min(MAX_LINES,String(text).split('\n').length);
  const blockHeight=(lines,look)=>lines*look.fontSize+(lines-1)*look.lineSpacing;
  const unit=value=>Math.floor(Math.min(1,Math.max(0,value))*1e6+.5)/1e6;
  const standardSize=p=>Math.max(24,Math.round(p.height*.052));
  // How a cue looks at its start, with its scale worked into the font size as the renderer does.
  function lookOf(clip,p){
    const from=clip.motionKeys?.[0]??clip;
    return {fontFamily:clip.fontFamily??FONTS[0],fontSize:Math.max(9,Math.round((clip.fontSize??standardSize(p))*(clip.scale??1))),
      color:clip.color??'#ffffff',opacity:clip.opacity??1,rotation:clip.rotation??0,lineSpacing:clip.lineSpacing??8,
      x:from.x??.5,y:from.y??.5,textAlign:clip.textAlign??'center'};
  }
  // Centre of a text block whose edge or corner (1-9 as on a number pad, the ASS alignment) sits at x, y in pixels.
  function centre(x,y,align,look,lines,{width,height}){
    const side=1-Math.floor((align-1)/3),half=blockHeight(lines,look)/2,angle=look.rotation*Math.PI/180;
    return {x:unit((x+side*half*Math.sin(angle))/width),y:unit((y-side*half*Math.cos(angle))/height),
      textAlign:['left','center','right'][(align-1)%3]};
  }
  // Where a style puts a cue. A style read from an ASS file keeps its alignment and margins, so a longer cue
  // grows away from that edge; every other style is centred on x, y like a title.
  function place(style,lines,size){
    const align=Number(style.ass?.Alignment??0);
    if(!align)return {x:style.x,y:style.y,textAlign:style.textAlign};
    const margin=key=>Number(style.ass[key]??0),left=margin('MarginL'),right=size.width-margin('MarginR'),edge=margin('MarginV');
    return centre([left,(left+right)/2,right][(align-1)%3],[size.height-edge,size.height/2,edge][Math.floor((align-1)/3)],align,style,lines,size);
  }
  const homeOf=(style,look,text,p)=>place({...style,fontSize:look.fontSize,lineSpacing:look.lineSpacing,rotation:look.rotation},lineCount(text),p);
  const near=(a,b,{width,height})=>Math.abs(a.x-b.x)*width<.5&&Math.abs(a.y-b.y)*height<.5&&a.textAlign===b.textAlign;

  // -- Named styles ----------------------------------------------------------
  const styleName=text=>Array.from(String(text??'').replace(/[\x00-\x1f\x7f]/g,' ').replaceAll(',',' ').trim()).slice(0,64).join('').trim();
  const stylesOf=p=>p.captionStyles??[];
  const findStyle=(p,name)=>stylesOf(p).find(style=>style.name===name);
  const styleNameOf=(p,clip)=>clip.captionStyle??p.tracks.find(track=>track.id===clip.trackId)?.caption?.style??'';
  const styleOf=(p,clip)=>findStyle(p,styleNameOf(p,clip));
  function styleFromCue(p,clip,name){
    const look=lookOf(clip,p);
    return {name,...look,fontSize:Math.min(240,Math.max(16,look.fontSize)),x:unit(look.x),y:unit(look.y)};
  }
  function setStyles(p,styles){if(styles.length)p.captionStyles=styles;else delete p.captionStyles;}
  function dress(clip,key,value){
    clip[key]=value;
    if(key==='fontSize')clip.scale=1;
  }
  function wear(clip,style,p,position){
    for(const key of LOOK)dress(clip,key,style[key]);
    if(position)Object.assign(clip,homeOf(style,style,clip.text,p));
  }
  // Text can change the number of lines; a cue that still sits where its style puts it stays there.
  function setText(clip,text,p){
    const style=styleOf(p,clip),look=lookOf(clip,p),home=style&&near(look,homeOf(style,look,clip.text,p),p);
    clip.text=text;
    if(home)Object.assign(clip,homeOf(style,look,text,p));
  }
  const users=(p,name)=>{
    const captions=new Set(tracksOf(p).map(track=>track.id));
    return p.clips.filter(clip=>captions.has(clip.trackId)&&styleNameOf(p,clip)===name);
  };
  function assignStyle(p,trackId,name,position=false){
    const track=p.tracks.find(row=>row.id===trackId),style=findStyle(p,name);
    change(track,{style:name});
    for(const clip of cuesOf(p,trackId)){
      delete clip.captionStyle;
      if(style)wear(clip,style,p,position);
    }
  }
  // A shared style changes only what still follows it: a cue with its own colour or place keeps it.
  function editStyle(p,name,patch){
    const before=findStyle(p,name),after={...before,...patch};
    const moved=['x','y','textAlign'].some(key=>after[key]!==before[key]),renamed=after.name!==name;
    if(before.ass){
      after.ass={...before.ass};
      if(moved)for(const key of ['Alignment','MarginL','MarginR','MarginV'])delete after.ass[key];
      if(after.fontFamily!==before.fontFamily)delete after.ass.Fontname;
    }
    for(const clip of users(p,name)){
      const look=lookOf(clip,p),home=near(look,homeOf(before,look,clip.text,p),p);
      for(const key of LOOK)if(look[key]===before[key]&&after[key]!==before[key])dress(clip,key,after[key]);
      if(home)Object.assign(clip,homeOf(after,lookOf(clip,p),clip.text,p));
      if(renamed&&clip.captionStyle)clip.captionStyle=after.name;
    }
    if(renamed)for(const track of tracksOf(p))if(info(track).style===name)change(track,{style:after.name});
    p.captionStyles=stylesOf(p).map(style=>style===before?after:style);
  }
  function removeStyle(p,name){
    for(const clip of users(p,name))delete clip.captionStyle;
    for(const track of tracksOf(p))if(info(track).style===name)change(track,{style:''});
    setStyles(p,stylesOf(p).filter(style=>style.name!==name));
  }

  // -- Tracks ----------------------------------------------------------------
  // Why `tracks` more caption tracks and `cues` more cues cannot be added, or null.
  function room(p,tracks,cues){
    if(p.version!==1)return ['클립 그룹이나 서브클립을 쓰는 프로젝트에는 자막 트랙을 넣을 수 없어요. 일반 프로젝트 사본에서 하세요.',
      'A project with clip groups or subclips cannot hold caption tracks. Use an ordinary project copy.'];
    if(p.tracks.length+tracks>MAX_TRACKS)return [`트랙은 ${MAX_TRACKS}개까지 쓸 수 있어요. 지금 ${p.tracks.length}개예요.`,
      `A project can hold ${MAX_TRACKS} tracks; it has ${p.tracks.length}.`];
    if(p.clips.length+cues>MAX_CLIPS)return [`클립과 자막은 모두 ${MAX_CLIPS}개까지예요. 자막 ${cues}개를 넣기에는 ${MAX_CLIPS-p.clips.length}자리만 남았어요.`,
      `Clips and cues share a limit of ${MAX_CLIPS}. There is room for ${MAX_CLIPS-p.clips.length}, not ${cues}.`];
    return null;
  }
  // Within one track a later array item is drawn on top, so the array follows the cue layers.
  function sortLayers(p,trackId){
    const slots=p.clips.flatMap((clip,index)=>clip.trackId===trackId?[index]:[]);
    const rows=slots.map(index=>p.clips[index]).sort((a,b)=>(a.captionLayer??0)-(b.captionLayer??0));
    slots.forEach((slot,index)=>{p.clips[slot]=rows[index];});
  }
  function addTrack(p,{name,language,style='',clips=[]},uid){
    const track={id:uid(),name,type:'visual',role:'caption',muted:false,caption:stored({language,style})};
    p.tracks.push(track);
    p.clips.push(...clips.map(clip=>({...clip,trackId:track.id})));
    sortLayers(p,track.id);
    return track;
  }
  // Raises a language above the other visible ones, so that two can be read at the same time.
  function lift(p,trackId){
    const span=clip=>{
      const look=lookOf(clip,p),half=blockHeight(lineCount(clip.text),look)/2;
      return {clip,top:look.y*p.height-half,bottom:look.y*p.height+half};
    };
    const lower=ids=>ids.flatMap(id=>cuesOf(p,id)).map(span).filter(row=>row.bottom>p.height/2);
    const others=lower(tracksOf(p).filter(track=>track.id!==trackId&&!track.muted).map(track=>track.id)),own=lower([trackId]);
    if(!others.length||!own.length)return false;
    const top=Math.min(...others.map(row=>row.top)),bottom=Math.max(...others.map(row=>row.bottom));
    const ownTop=Math.min(...own.map(row=>row.top)),ownBottom=Math.max(...own.map(row=>row.bottom));
    if(ownBottom<=top||ownTop>=bottom)return false;
    const distance=ownBottom-top+Math.round(p.height*.01);
    if(ownTop-distance<0)return false;
    for(const {clip} of own)clip.y=unit(lookOf(clip,p).y-distance/p.height);
    return true;
  }
  // Same cues and timing under another language: the starting point of a translation.
  function duplicate(p,trackId,{language,name,together},uid){
    const at=p.tracks.findIndex(track=>track.id===trackId),source=p.tracks[at];
    const track={...structuredClone(source),id:uid(),name,muted:false,locked:false};
    change(track,{language,output:'view'});
    const clips=cuesOf(p,trackId).map(clip=>({...structuredClone(clip),id:uid(),trackId:track.id}));
    p.tracks.splice(at+1,0,track);p.clips.push(...clips);
    if(together)lift(p,track.id);else source.muted=true;
    return track;
  }
  function removeTrack(p,trackId){
    p.tracks=p.tracks.filter(track=>track.id!==trackId);
    p.clips=p.clips.filter(clip=>clip.trackId!==trackId);
  }
  // Swaps with the next caption track, so picture tracks keep their places. step 1 brings it forward.
  function layerNeighbour(p,trackId,step){
    const order=tracksOf(p);return order[order.findIndex(track=>track.id===trackId)+step]??null;
  }
  function moveLayer(p,trackId,step){
    const i=p.tracks.findIndex(track=>track.id===trackId),j=p.tracks.indexOf(layerNeighbour(p,trackId,step));
    [p.tracks[i],p.tracks[j]]=[p.tracks[j],p.tracks[i]];
  }
  function showOnly(p,trackId){for(const track of tracksOf(p))track.muted=track.id!==trackId;}
  // The caption track after the visible one, from the back to the front and round again.
  function nextLanguage(p){
    const order=tracksOf(p),shown=order.findIndex(track=>!track.muted);
    return order.length?order[(shown+1)%order.length].id:null;
  }

  // -- Export ----------------------------------------------------------------
  // What the export does with every caption track. Without an explicit choice it follows the preview.
  function exportPlan(p){
    return tracksOf(p).map(track=>{
      const {language,output,format}=info(track);
      return {id:track.id,name:track.name,language,format,output,cues:cuesOf(p,track.id).length,
        burn:output==='view'?!track.muted:output==='burn'||output==='both',file:output==='file'||output==='both'};
    });
  }
  // The renderer draws every caption track that is not muted.
  function exportProject(p){
    const burn=new Map(exportPlan(p).map(row=>[row.id,row.burn]));
    if(!p.tracks.some(track=>burn.has(track.id)&&!!track.muted===burn.get(track.id)))return p;
    return {...p,tracks:p.tracks.map(track=>burn.has(track.id)?{...track,muted:!burn.get(track.id)}:track)};
  }

  // Runs once the browser has moved the focus on. While the pointer is down it waits, because replacing the button
  // under it would swallow the click that ended the typing.
  let pressed=false;
  const whenSettled=run=>setTimeout(()=>{if(pressed)whenSettled(run);else run();},pressed?40:0);
  // Draws a dialog again and puts the focus back on the control with the same data-key.
  function refreshDialog(dialog){
    const focused=document.activeElement,key=dialog.body.contains(focused)?focused.dataset.key:null;
    dialog.refresh();
    if(key)dialog.body.querySelector('[data-key="'+CSS.escape(key)+'"]')?.focus();
  }

  const api=Object.freeze({MAX_TRACKS,MAX_CLIPS,MAX_STYLES,MAX_TEXT,MAX_LINES,OUTPUTS,FORMATS,FONTS,LOOK,COMMON,
    tag,parseLanguage,languageName,guessLanguage,tracksOf,cuesOf,info,stored,change,uniqueName,
    lineCount,blockHeight,unit,standardSize,lookOf,centre,place,homeOf,near,
    styleName,stylesOf,findStyle,styleNameOf,styleOf,styleFromCue,setStyles,wear,setText,users,assignStyle,editStyle,removeStyle,
    room,sortLayers,addTrack,lift,duplicate,removeTrack,layerNeighbour,moveLayer,showOnly,nextLanguage,exportPlan,exportProject,whenSettled,refreshDialog});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  const F=window.CutStudioFeatures,ui=F.ui;
  window.CutStudioCaptionLanguages=api;
  F.declareRootField('captionStyles');
  for(const [type,down] of [['pointerdown',true],['pointerup',false],['pointercancel',false]])window.addEventListener(type,()=>{pressed=down;},true);

  const OUTPUT_LABELS={view:['화면에 보이는 대로','As shown'],burn:['영상에 넣기','Burn in'],file:['파일로 저장','Save as a file'],
    both:['영상에 넣고 파일도 저장','Burn in and save a file'],off:['내보내지 않기','Leave out']};
  const LOCKED=['잠긴 트랙이에요. 먼저 잠금을 해제하세요.','This track is locked. Unlock it first.'];
  ui.style('caption-languages',`
.feature-body li.caption-track{display:grid;gap:8px}
.caption-track>header{display:flex;flex-wrap:wrap;align-items:center;gap:8px}
.caption-track>header strong{font-size:13px;overflow-wrap:anywhere}
.caption-track>header small{color:var(--muted)}
.caption-fields{display:grid;grid-template-columns:repeat(auto-fit,minmax(130px,1fr));gap:8px}
.caption-badge{flex:none;padding:1px 3px;border:1px solid #6a5a92;border-radius:4px;font:9px/1.2 var(--mono);color:#e4dbff}
.srt-actions .is-separate{border-top:1px solid #494855;padding-top:5px;display:grid;gap:5px}
.srt-actions [hidden]{display:none}
#caption-export{border:1px solid #393746;border-radius:8px;padding:8px 10px;margin:0;display:grid;gap:7px;min-width:0;font-size:12px}
#caption-export[hidden]{display:none}
#caption-export p{margin:0;color:var(--muted);line-height:1.45}
#caption-export>div{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.3fr) 76px;gap:6px;align-items:center}
#caption-export strong{overflow-wrap:anywhere}
#caption-export select{width:100%;min-width:0;padding:5px 6px;background:#14151c;color:var(--text);border:1px solid #464454;border-radius:6px;font:inherit}
#caption-export select:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.caption-files{display:flex;flex-wrap:wrap;gap:4px 10px}
`);

  F.register('caption-languages',host=>{
    const nameOf=value=>languageName(value,document.documentElement.lang==='en');
    const describe=track=>nameOf(info(track).language)+' · '+track.name;
    const refuse=pair=>{host.notify(ui.pick(pair),true);return false;};
    const trackById=id=>host.project.tracks.find(track=>track.id===id&&track.role==='caption');
    const locked=ids=>ids.some(id=>host.trackLocked(id));
    // Every edit below looks its track up again: the project object is replaced by undo and by loading.
    function edit(id,label,step,{allowLocked=false}={}){
      const track=trackById(id);
      if(!track)return refuse(['자막 트랙이 바뀌었어요. 다시 고르세요.','The caption track has changed. Choose it again.']);
      if(!allowLocked&&locked([id]))return refuse(LOCKED);
      host.mutate(()=>step(host.project,track),label);
      return true;
    }
    const codes=ui.node('datalist');codes.id='caption-language-codes';document.body.append(codes);
    const fillCodes=()=>codes.replaceChildren(...COMMON.map(([value])=>{const option=ui.node('option',null,nameOf(value));option.value=value;return option;}));
    fillCodes();ui.onLanguage(fillCodes);
    function languageInput(value){
      const input=ui.input('text',value==='und'?'':value,{maxLength:35,autocomplete:'off',spellcheck:false,placeholder:'ko, en, pt-BR'});
      input.setAttribute('list','caption-language-codes');return input;
    }
    const readLanguage=input=>input.value.trim()?parseLanguage(input.value):'und';
    const BAD_LANGUAGE=['언어는 ko, en, zh-Hant처럼 BCP 47 코드로 적으세요.','Write the language as a BCP 47 code such as ko, en or zh-Hant.'];

    // -- Export choice, used in this dialog and in the export settings --------
    function outputControls(row,key,allowFile=true){
      const output=ui.select(OUTPUTS.map(value=>[value,ui.pick(OUTPUT_LABELS[value])]),row.output);
      const format=ui.select(FORMATS.map(value=>[value,value.toUpperCase()]),row.format);
      output.dataset.key=key+':output';format.dataset.key=key+':format';
      output.setAttribute('aria-label',row.name+' · '+host.text('내보낼 때','On export'));
      format.setAttribute('aria-label',row.name+' · '+host.text('파일 형식','File format'));
      format.disabled=!row.file||!allowFile;
      output.addEventListener('change',()=>edit(row.id,['자막 내보내기 선택','Caption export choice'],(_,track)=>change(track,{output:output.value}),{allowLocked:true}));
      format.addEventListener('change',()=>edit(row.id,['자막 파일 형식','Caption file format'],(_,track)=>change(track,{format:format.value}),{allowLocked:true}));
      return [output,format];
    }
    function drawExportChoices(){
      const box=document.getElementById('caption-export');if(!box)return;
      const plan=exportPlan(host.project).reverse(),key=document.activeElement?.dataset?.key;
      box.hidden=!plan.length;box.replaceChildren(ui.node('legend',null,host.text('자막','Captions')));
      for(const row of plan){
        const line=ui.node('div');
        line.append(ui.node('strong',null,nameOf(row.language)+' · '+row.name),...outputControls(row,'export:'+row.id));
        box.append(line);
      }
      box.append(ui.node('p',null,host.text('파일로 저장한 자막은 영상 파일 옆에 같은 이름으로 저장되고, 렌더 작업에서 받을 수 있어요. 소리만 내보낼 때는 저장하지 않아요.',
        'A caption file is saved next to the video with the same name and appears under Render jobs. Audio-only exports do not write one.')));
      if(key?.startsWith('export:'))box.querySelector('[data-key="'+CSS.escape(key)+'"]')?.focus();
    }
    const presets=document.getElementById('export-presets');
    if(presets){
      const box=ui.node('fieldset');box.id='caption-export';presets.before(box);
      document.getElementById('export-format-open')?.addEventListener('click',drawExportChoices);
      ui.onLanguage(drawExportChoices);
    }
    F.addFilter('exportPayload',payload=>exportProject(payload));

    // -- Languages dialog ------------------------------------------------------
    let withPosition=false;
    // The dialog gives the focus back once it has closed, so the editor opens after that.
    function closeForEditor(api,trackId){
      api.root.addEventListener('close',()=>window.CutStudioCaptionEditor?.open(trackId),{once:true});
      api.close();
    }
    function trackItem(row,api){
      const track=trackById(row.id),item=ui.node('li','caption-track'),head=ui.node('header'),fields=ui.node('div','caption-fields');
      const isLocked=locked([track.id]),keyed=(node,key)=>{node.dataset.key=track.id+':'+key;return node;};
      const visible=keyed(ui.input('checkbox',!track.muted),'visible');
      visible.setAttribute('aria-label',describe(track)+' · '+host.text('화면에 표시','Show'));
      fields.setAttribute('role','group');fields.setAttribute('aria-label',describe(track));
      visible.addEventListener('change',()=>edit(track.id,['자막 표시 바꾸기','Show or hide captions'],(_,t)=>{t.muted=!visible.checked;},{allowLocked:true}));
      head.append(ui.field(host.text('화면에 표시','Show'),visible,{inline:true}),ui.node('strong',null,describe(track)),
        ui.node('small',null,host.text(row.cues+'개',row.cues+(row.cues===1?' cue':' cues'))+(isLocked?' · '+host.text('잠김','Locked'):'')));

      const name=keyed(ui.input('text',track.name,{maxLength:80}),'name');
      name.addEventListener('change',()=>{
        const value=name.value.trim();
        if(!value||value===track.name){name.value=track.name;return;}
        if(!edit(track.id,['자막 트랙 이름','Caption track name'],(_,t)=>{t.name=value;}))name.value=track.name;
      });
      const language=keyed(languageInput(row.language),'language');
      language.addEventListener('change',()=>{
        const value=readLanguage(language);
        if(!value){language.value=row.language==='und'?'':row.language;api.say(ui.pick(BAD_LANGUAGE),true);return;}
        api.say('');
        if(value!==row.language)edit(track.id,['자막 언어','Caption language'],(_,t)=>change(t,{language:value}));
      });
      const current=info(track).style,known=stylesOf(host.project).map(style=>[style.name,style.name]);
      if(current&&!findStyle(host.project,current))known.push([current,current+' '+host.text('(없는 스타일)','(missing)')]);
      const style=keyed(ui.select([['',host.text('스타일 없음','No style')],...known],current),'style');
      style.addEventListener('change',()=>{
        if(!edit(track.id,['공통 스타일 지정','Assign caption style'],p=>assignStyle(p,track.id,style.value,withPosition)))style.value=current;
      });
      name.disabled=language.disabled=style.disabled=isLocked;
      const [output,format]=outputControls(row,track.id);
      fields.append(ui.field(host.text('이름','Name'),name),ui.field(host.text('언어','Language'),language),ui.field(host.text('공통 스타일','Shared style'),style),
        ui.field(host.text('내보낼 때','On export'),output),ui.field(host.text('파일 형식','File format'),format));

      const act=(ko,en,key,run,options)=>keyed(ui.button(host.text(ko,en),run,options),key);
      const forward=layerNeighbour(host.project,track.id,1),back=layerNeighbour(host.project,track.id,-1);
      const move=step=>()=>{
        const other=layerNeighbour(host.project,track.id,step);
        if(!other||locked([other.id])){refuse(LOCKED);return;}
        edit(track.id,['자막 순서 바꾸기','Reorder captions'],p=>moveLayer(p,track.id,step));
      };
      const buttons=ui.actions(
        act('이 언어만 보기','Show only this','only',()=>edit(track.id,['자막 언어 전환','Switch caption language'],p=>showOnly(p,track.id),{allowLocked:true})),
        act('앞으로','Forward','forward',move(1),{disabled:isLocked||!forward||forward.locked===true}),
        act('뒤로','Back','back',move(-1),{disabled:isLocked||!back||back.locked===true}),
        act('자막 편집','Edit cues','edit',()=>closeForEditor(api,track.id)),
        act('복제해서 번역','Duplicate to translate','duplicate',()=>openDuplicate(track.id),{disabled:!row.cues}),
        act('파일로 받기','Download','download',()=>window.CutStudioCaptionFormats?.openExport(track.id),{disabled:!row.cues}),
        act('삭제','Delete','delete',()=>{
          if(host.project.tracks.length<2){refuse(['프로젝트에는 트랙이 하나 이상 있어야 해요.','A project needs at least one track.']);return;}
          if(!edit(track.id,['자막 언어 삭제','Delete caption language'],p=>removeTrack(p,track.id)))return;
          if(!host.project.clips.some(clip=>clip.id===host.selected))host.select(null);
          if(!host.project.tracks.some(row=>row.id===host.activeTrack))host.setActiveTrack(host.project.tracks.at(-1).id);
          host.notify(host.text('자막 언어를 삭제했어요. 실행 취소로 되돌릴 수 있어요.','Caption language deleted. Undo brings it back.'));
        },{danger:true,disabled:isLocked})
      );
      item.append(head,fields,buttons);return item;
    }
    function styleItem(style){
      const item=ui.node('li'),text=ui.node('span','grow'),count=users(host.project,style.name).length;
      text.append(ui.node('strong',null,style.name),document.createElement('br'),
        ui.node('small',null,[style.fontFamily,style.fontSize+'px',style.color,host.text('자막 '+count+'개',count+(count===1?' cue':' cues'))].join(' · ')));
      const all=ui.button(host.text('모든 언어에 적용','Use for every language'),()=>{
        const ids=tracksOf(host.project).map(track=>track.id);
        if(locked(ids)){refuse(['잠긴 자막 트랙이 있어요. 먼저 잠금을 해제하세요.','A caption track is locked. Unlock it first.']);return;}
        host.mutate(()=>{for(const id of ids)assignStyle(host.project,id,style.name,withPosition);},['공통 스타일 지정','Assign caption style']);
      });
      const editButton=ui.button(host.text('편집','Edit'),()=>openStyle(style.name));
      const remove=ui.button(host.text('삭제','Delete'),()=>{
        if(locked(users(host.project,style.name).map(clip=>clip.trackId))){refuse(LOCKED);return;}
        host.mutate(()=>removeStyle(host.project,style.name),['자막 스타일 삭제','Delete caption style']);
      },{danger:true});
      all.dataset.key='style:'+style.name+':all';editButton.dataset.key='style:'+style.name+':edit';remove.dataset.key='style:'+style.name+':delete';
      item.append(text,all,editButton,remove);return item;
    }
    const languages=ui.dialog({id:'caption-languages',ko:'자막 언어와 스타일',en:'Caption languages and styles',wide:true,build(body,api){
      const plan=exportPlan(host.project).reverse();
      body.append(ui.node('p',null,plan.length
        ?host.text('위에 있는 언어가 영상에서 앞에 보여요. 여러 언어를 함께 표시할 수 있어요.','The first language is drawn in front. Several languages can be shown together.')
        :host.text('아직 자막 트랙이 없어요. 파일을 가져오거나 새 언어를 추가하세요.','There are no caption tracks yet. Import a file or add a language.')));
      const list=ui.node('ul');list.append(...plan.map(row=>trackItem(row,api)));body.append(list);
      const styles=ui.node('fieldset'),rows=ui.node('ul');
      styles.append(ui.node('legend',null,host.text('공통 스타일','Shared styles')),
        ui.node('p',null,host.text('여러 언어가 같은 글꼴, 크기, 색을 함께 써요. 스타일을 고치면 그 스타일을 쓰는 자막이 한꺼번에 바뀌어요.',
          'Languages can share one font, size and colour. Editing a style changes every cue that follows it.')));
      rows.append(...stylesOf(host.project).map(styleItem));
      const position=ui.input('checkbox',withPosition);position.dataset.key='position';
      position.addEventListener('change',()=>{withPosition=position.checked;});
      const create=ui.button(host.text('선택한 자막으로 새 스타일','New style from the selected cue'),()=>openStyle(null));
      create.dataset.key='style:new';
      styles.append(rows,ui.field(host.text('스타일을 지정할 때 위치도 맞추기','Also apply the position when assigning a style'),position,{inline:true}),ui.actions(create));
      body.append(styles,ui.actions(
        ui.button(host.text('새 언어 추가','Add a language'),()=>openNew()),
        ui.button(host.text('파일 가져오기','Import files'),()=>window.CutStudioCaptionFormats?.openImport()),
        ui.button(host.text('자막 편집창','Caption editor'),()=>closeForEditor(api),{disabled:!plan.length})
      ));
    }});
    let queued=false;
    F.on('render',()=>{
      const exportOpen=document.getElementById('export-format-dialog')?.open;
      if(queued||!languages.isOpen&&!exportOpen)return;
      queued=true;
      whenSettled(()=>{
        queued=false;
        if(exportOpen)drawExportChoices();
        if(languages.isOpen)refreshDialog(languages);
      });
    });

    // -- New language, duplicate and style forms -------------------------------
    let form={};
    function formDialog(id,ko,en,fill,submit){
      return ui.dialog({id,ko,en,build(body,api){
        fill(body);
        body.append(ui.actions(ui.button(host.text('취소','Cancel'),api.close),
          ui.button(host.text('적용','Apply'),()=>{const problem=submit();if(problem)api.say(ui.pick(problem),true);else api.close();},{primary:true})));
      }});
    }
    const languageFields=body=>{
      form.language=languageInput(form.start);form.name=ui.input('text','',{maxLength:80,placeholder:nameOf(form.start)});
      form.language.addEventListener('input',()=>{const value=readLanguage(form.language);form.name.placeholder=value?nameOf(value):'';});
      body.append(ui.field(host.text('언어','Language'),form.language),ui.field(host.text('트랙 이름','Track name'),form.name));
    };
    function languageResult(){
      const language=readLanguage(form.language);
      if(!language)return {problem:BAD_LANGUAGE};
      return {language,name:uniqueName(host.project.tracks.map(track=>track.name),form.name.value.trim()||nameOf(language))};
    }
    const added=(name,track)=>{host.setActiveTrack(track.id);host.notify(host.text(name+' 자막 트랙을 추가했어요.','Added the '+name+' caption track.'));};
    const newLanguage=formDialog('caption-new-language','새 자막 언어','New caption language',languageFields,()=>{
      const {problem,language,name}=languageResult(),full=problem??room(host.project,1,0);
      if(full)return full;
      let track;
      host.mutate(()=>{track=addTrack(host.project,{name,language},host.uid);},['자막 언어 추가','Add caption language']);
      added(name,track);return null;
    });
    function openNew(){
      const full=room(host.project,1,0);if(full){refuse(full);return;}
      form={start:tracksOf(host.project).some(track=>info(track).language==='ko')?'en':'ko'};newLanguage.open();
    }
    const duplicateDialog=formDialog('caption-duplicate','다른 언어로 복제','Duplicate to another language',body=>{
      const source=trackById(form.source);
      body.append(ui.node('p',null,host.text('‘'+describe(source)+'’의 자막과 시간을 그대로 복사해요. 복사한 문구를 번역문으로 바꾸면 돼요.',
        'Copies the cues and timing of “'+describe(source)+'”. Replace the copied text with the translation.')));
      languageFields(body);
      form.together=ui.select([['yes',host.text('원본 위에 함께 표시','Show together, above the original')],['no',host.text('같은 자리에 놓고 원본 숨기기','Same place, hide the original')]],'yes');
      body.append(ui.field(host.text('화면 배치','Placement'),form.together));
    },()=>{
      const source=trackById(form.source),{problem,language,name}=languageResult();
      if(!source)return ['원본 자막 트랙이 바뀌었어요.','The original caption track has changed.'];
      const full=problem??room(host.project,1,cuesOf(host.project,source.id).length);
      if(full)return full;
      let track;
      host.mutate(()=>{track=duplicate(host.project,source.id,{language,name,together:form.together.value==='yes'},host.uid);},['자막 언어 복제','Duplicate caption language']);
      added(name,track);return null;
    });
    function openDuplicate(id){
      const track=trackById(id);if(!track)return;
      form={source:id,start:info(track).language==='en'?'ko':'en'};duplicateDialog.open();
    }

    const styleDialog=formDialog('caption-style-edit','자막 스타일','Caption style',body=>{
      const {values}=form,grid=ui.node('div','caption-fields'),fonts=[...new Set([...(host.titleFonts().length?host.titleFonts():FONTS),values.fontFamily])];
      form.inputs={
        name:ui.input('text',values.name,{maxLength:64}),
        fontFamily:ui.select(fonts.map(font=>[font,font]),values.fontFamily),
        fontSize:ui.input('number',values.fontSize,{min:16,max:240,step:1}),
        color:ui.input('color',values.color),
        opacity:ui.input('number',Math.round(values.opacity*100),{min:0,max:100,step:1}),
        lineSpacing:ui.input('number',values.lineSpacing,{min:0,max:120,step:1}),
        textAlign:ui.select([['left',host.text('왼쪽','Left')],['center',host.text('가운데','Center')],['right',host.text('오른쪽','Right')]],values.textAlign),
        x:ui.input('number',Math.round(values.x*1000)/10,{min:0,max:100,step:.1}),
        y:ui.input('number',Math.round(values.y*1000)/10,{min:0,max:100,step:.1})
      };
      form.shown=Object.fromEntries(Object.entries(form.inputs).map(([key,input])=>[key,input.value]));
      const labels={name:['스타일 이름','Style name'],fontFamily:['글꼴','Font'],fontSize:['글자 크기 (px)','Font size (px)'],color:['글자 색','Text colour'],
        opacity:['불투명도 (%)','Opacity (%)'],lineSpacing:['줄 간격 (px)','Line spacing (px)'],textAlign:['정렬','Alignment'],x:['가로 위치 (%)','Horizontal position (%)'],y:['세로 위치 (%)','Vertical position (%)']};
      for(const [key,input] of Object.entries(form.inputs))grid.append(ui.field(ui.pick(labels[key]),input));
      body.append(grid);
      if(values.ass)body.append(ui.node('p',null,host.text('ASS 파일에서 온 스타일이에요. 굵게, 외곽선, 그림자처럼 화면에 보이지 않는 값은 그대로 보관했다가 ASS로 내보낼 때 다시 써요. 위치나 정렬을 바꾸면 파일의 여백 대신 이 값을 써요.',
        'This style came from an ASS file. Values that are not drawn here, such as bold, outline and shadow, are kept and written back to ASS. Changing the position or alignment replaces the margins of the file.')));
    },()=>{
      const {inputs,shown,values,original}=form,p=host.project;
      const invalid=Object.values(inputs).find(input=>!input.checkValidity());
      if(invalid){invalid.focus();return ['표시된 범위 안의 값을 적으세요.','Enter a value inside the allowed range.'];}
      const name=styleName(inputs.name.value);
      if(!name)return ['스타일 이름을 적으세요.','Enter a style name.'];
      if(name!==original&&findStyle(p,name))return ['같은 이름의 스타일이 있어요.','A style with this name already exists.'];
      const read={fontFamily:v=>v,fontSize:v=>Math.round(Number(v)),color:v=>v.toLowerCase(),opacity:v=>Number(v)/100,lineSpacing:v=>Math.round(Number(v)),
        textAlign:v=>v,x:v=>unit(Number(v)/100),y:v=>unit(Number(v)/100)};
      // Rounded numbers on screen must not move a style whose field was not touched.
      const next={name};
      for(const [key,convert] of Object.entries(read))next[key]=inputs[key].value===shown[key]?values[key]:convert(inputs[key].value);
      if(original===null){
        if(stylesOf(p).length>=MAX_STYLES)return ['스타일은 '+MAX_STYLES+'개까지 만들 수 있어요.','A project can hold '+MAX_STYLES+' caption styles.'];
        host.mutate(()=>setStyles(host.project,[...stylesOf(host.project),{...values,...next}]),['자막 스타일 추가','Add caption style']);
        return null;
      }
      if(!findStyle(p,original))return ['스타일이 바뀌었어요. 다시 여세요.','The style has changed. Open it again.'];
      if(locked(users(p,original).map(clip=>clip.trackId)))return ['이 스타일을 쓰는 트랙이 잠겨 있어요. 먼저 잠금을 해제하세요.','A track that uses this style is locked. Unlock it first.'];
      host.mutate(()=>editStyle(host.project,original,next),['자막 스타일 편집','Edit caption style']);
      return null;
    });
    function openStyle(name){
      const p=host.project;
      if(name===null){
        const captions=new Set(tracksOf(p).map(track=>track.id)),cues=p.clips.filter(clip=>captions.has(clip.trackId)&&clip.kind==='text');
        const cue=cues.find(clip=>clip.id===host.selected)??cues[0];
        form={original:null,values:styleFromCue(p,cue??{y:.83},uniqueName(stylesOf(p).map(style=>style.name),host.text('자막 스타일','Caption style'),64))};
      }else form={original:name,values:structuredClone(findStyle(p,name))};
      styleDialog.open();
    }

    // -- Timeline badge and the files a finished export wrote ------------------
    F.on('trackRow',({head,track})=>{
      if(track.role!=='caption')return;
      const {language,output,format}=info(track),badge=ui.node('span','caption-badge',language==='und'?'CC':language.split('-')[0].toUpperCase());
      badge.title=nameOf(language)+' · '+host.text('내보낼 때: ','On export: ')+ui.pick(OUTPUT_LABELS[output])+(output==='file'||output==='both'?' ('+format.toUpperCase()+')':'');
      head.firstElementChild?.after(badge);
    });
    const announced=new WeakSet();
    F.on('renderJob',({job,node})=>{
      const files=job.companions??[],key=document.documentElement.lang+files.length+(job.companionError??'');
      let box=node.querySelector('.caption-files');
      if(!files.length&&!job.companionError||box?.dataset.key===key)return;
      box?.remove();box=ui.node('div','caption-files');box.dataset.key=key;
      const stem=job.output?.filename.replace(/\.[^.]*$/,'')??'';
      for(const file of files){
        const link=ui.node('a',null,host.text('자막 받기: ','Download captions: ')+file.filename.slice(stem.length+1));
        link.href=file.url+'?download=1';link.download=file.filename;box.append(link);
      }
      if(job.companionError)box.append(ui.node('span',null,job.companionError));
      node.append(box);
      if(announced.has(job))return;
      announced.add(job);
      const text=job.companionError||host.text('자막 파일 '+files.length+'개도 저장했어요. 렌더 작업에서 받을 수 있어요.',files.length+' caption '+(files.length===1?'file':'files')+' saved too. Download them under Render jobs.');
      queueMicrotask(()=>host.notify(text,!!job.companionError));
    });

    // -- Menu and commands -----------------------------------------------------
    const menu=document.querySelector('#srt-menu .srt-actions');
    if(menu){
      const box=menu.parentElement,title=box.querySelector('summary'),older=ui.node('div','is-separate');
      const rows=[['languages','언어와 스타일','Languages and styles'],['editor','자막 편집창','Caption editor'],
        ['import','파일 가져오기 (SRT·VTT·SBV·ASS)','Import files (SRT, VTT, SBV, ASS)'],['export','언어별 파일로 받기','Download by language']];
      const buttons=rows.map(([name])=>{
        const button=ui.button('',()=>{box.open=false;F.run('captions.'+name);});button.id='caption-'+name+'-open';return button;
      });
      // The new import and export replace these plain-text entries.
      for(const id of ['srt-import','plain-caption-import','plain-caption-vtt-export','plain-caption-sbv-export'])document.getElementById(id).hidden=true;
      older.append(...menu.children);menu.append(...buttons,older);
      const label=()=>{
        title.textContent=title.title=host.text('자막','Captions');
        buttons.forEach((button,index)=>{button.textContent=ui.pick(rows[index].slice(1));});
      };
      label();ui.onLanguage(label);
      box.addEventListener('toggle',()=>{
        for(const [index,button] of buttons.entries())button.disabled=!F.isEnabled(F.commands().find(command=>command.id==='captions.'+rows[index][0]));
      });
    }
    const hasCaptions=()=>tracksOf(host.project).length>0;
    F.command({id:'captions.languages',ko:'자막 언어와 스타일',en:'Caption languages and styles',group:'text',
      keywords:'subtitle language translation style layer 번역 레이어 자막 언어',run:()=>languages.open()});
    F.command({id:'captions.next-language',ko:'다음 자막 언어만 보기',en:'Show only the next caption language',group:'text',
      keywords:'subtitle switch language 자막 전환',enabled:()=>tracksOf(host.project).length>1,
      run(){
        const id=nextLanguage(host.project);
        edit(id,['자막 언어 전환','Switch caption language'],p=>showOnly(p,id),{allowLocked:true});
        host.notify(host.text('화면에 보이는 자막: ','Captions shown: ')+describe(trackById(id)));
      }});
    F.command({id:'captions.duplicate-language',ko:'자막을 다른 언어로 복제',en:'Duplicate captions to another language',group:'text',
      keywords:'subtitle translate 번역 복제',enabled:hasCaptions,
      run(){const tracks=tracksOf(host.project);openDuplicate((tracks.find(track=>track.id===host.activeTrack)??tracks.at(-1)).id);}});
  });
})();
