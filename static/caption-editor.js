// Caption editor: a panel that lists the cues of one language in step with the playhead and edits text and timing
// in place. It is not a dialog, so the preview and the timeline stay usable next to it.
(() => {
  'use strict';
  const node=typeof module==='object'&&module.exports;
  const L=node?require('./caption-languages.js'):window.CutStudioCaptionLanguages;
  const C=node?require('./caption-formats.js'):window.CutStudioCaptionFormats;
  const SPEED={ko:12,ja:4,zh:9},SPEED_OTHER=17,WIDE_LETTERS=['ko','ja','zh'];
  const primary=language=>language.split('-')[0];
  const usualSpeed=language=>SPEED[primary(language)]??SPEED_OTHER;
  const frameOf=(seconds,fps)=>Math.floor(seconds*fps+.5+1e-8);

  // Cues of a track in time order, with whole frames.
  function cueRows(p,trackId){
    return L.cuesOf(p,trackId).map((clip,index)=>{
      const begin=frameOf(clip.start,p.fps);
      return {clip,id:clip.id,index,begin,end:begin+frameOf(clip.duration,p.fps)};
    }).sort((a,b)=>a.begin-b.begin||a.index-b.index);
  }
  // "MM:SS:FF" as the timeline shows it, "HH:MM:SS:FF", or seconds such as "3.5", "1:03.5" and "0:01:03.500".
  function parseTime(text,fps){
    const value=String(text).trim().replaceAll(';',':').replaceAll(',','.'),parts=value.split(':'),framed=!value.includes('.')&&parts.length>=3;
    if(parts.length>(framed?4:3)||!parts.every((part,index)=>/^\d{1,4}$/.test(part)||index===parts.length-1&&/^\d{1,4}\.\d{1,3}$/.test(part)))return null;
    const numbers=parts.map(Number),frames=framed?numbers.pop():0;
    if(framed&&frames>=fps||numbers.slice(1).some(part=>part>=60))return null;
    const seconds=numbers.reduce((sum,part)=>sum*60+part,0);
    return framed?seconds*fps+frames:C.toFrame(Math.round(seconds*1000),fps);
  }
  // Letters as subtitle guides count them: line breaks are free, and next to full-width text a half-width letter is a half.
  function letters(text,language){
    const half=WIDE_LETTERS.includes(primary(language));
    return [...text.replaceAll('\n','')].reduce((sum,letter)=>sum+(half&&/[\x20-\x7e]/.test(letter)?.5:1),0);
  }
  const speedOf=(row,fps,language)=>letters(row.clip.text.trim(),language)*fps/(row.end-row.begin);
  // What to look at in each cue: {id: [[Korean, English], ...]}.
  function warnings(rows,p,{language,limit}){
    const found=Object.fromEntries(rows.map(row=>[row.id,[]]));
    rows.forEach((row,index)=>{
      const {clip,id}=row,speed=speedOf(row,p.fps,language);
      if(!clip.text.trim())found[id].push(['문구가 비어 있어요','The text is empty']);
      if(speed>limit)found[id].push([`읽기에 빨라요. 초당 ${speed.toFixed(1)}자예요 (기준 ${limit}자)`,`Fast to read: ${speed.toFixed(1)} characters a second (limit ${limit})`]);
      if(C.tooWide(clip.text,L.lookOf(clip,p),p.width))found[id].push(['화면보다 긴 줄이 있어요','A line is wider than the frame']);
      for(const next of rows.slice(index+1)){
        if(next.begin>=row.end)break;
        if((next.clip.captionLayer??0)!==(clip.captionLayer??0))continue;
        const frames=Math.min(row.end,next.end)-next.begin;
        found[next.id].push([`앞 자막과 ${frames}프레임 겹쳐요`,`Overlaps an earlier cue by ${frames} ${frames===1?'frame':'frames'}`]);
      }
    });
    return found;
  }

  // Text before and after a cut. Lines stay whole when there are several; one line is cut at the nearest word gap or
  // after the nearest full-width mark, and a single word stays on both sides because there is nothing to separate.
  function splitText(text,ratio,firstLine=false){
    const lines=text.split('\n');
    if(lines.length>1){
      const count=firstLine?1:Math.min(lines.length-1,Math.max(1,Math.round(lines.length*ratio)));
      return [lines.slice(0,count).join('\n'),lines.slice(count).join('\n')];
    }
    const places=[...text.matchAll(/[、。，．！？]+\s*|\s+/g)].map(gap=>({end:gap.index+gap[0].trimEnd().length,next:gap.index+gap[0].length}))
      .filter(({end,next})=>text.slice(0,end).trim()&&text.slice(next).trim());
    if(!places.length)return [text,text];
    const distance=place=>Math.abs(place.end-text.length*ratio),best=places.reduce((near,place)=>distance(place)<distance(near)?place:near);
    return [text.slice(0,best.end),text.slice(best.next)];
  }
  // Called while the editor cuts a caption clip: `other` is the later half, still with the whole text.
  function splitCue(p,clip,other,{ratio,leftFrames,firstLine=false}){
    const [before,after]=splitText(clip.text,ratio,firstLine),half=leftFrames/p.fps/2;
    L.setText(other,after,p);L.setText(clip,before,p);
    for(const key of ['fadeIn','fadeOut'])if(clip[key]>half)clip[key]=half;
  }
  // Where to cut so that the first line goes first: at the playhead inside the cue, otherwise by the length of the text.
  function firstLineFrame(row,playhead){
    if(playhead>row.begin&&playhead<row.end)return playhead;
    const lines=row.clip.text.split('\n'),total=lines.join('').length||1,length=row.end-row.begin;
    return row.begin+Math.min(length-1,Math.max(1,Math.round(length*lines[0].length/total)));
  }
  const mergedText=(first,second)=>first===second||!second.trim()?first:first.trim()?first+'\n'+second:second;
  const tooLong=text=>text.length>L.MAX_TEXT||text.split('\n').length>L.MAX_LINES;
  function mergeCues(p,firstId,secondId){
    const first=p.clips.find(clip=>clip.id===firstId),second=p.clips.find(clip=>clip.id===secondId);
    const begin=frameOf(first.start,p.fps),end=Math.max(...[first,second].map(clip=>frameOf(clip.start,p.fps)+frameOf(clip.duration,p.fps)));
    L.setText(first,mergedText(first.text,second.text),p);
    first.duration=(end-begin)/p.fps;
    p.clips=p.clips.filter(clip=>clip!==second);
  }
  // Free time for a new cue at the playhead: up to two seconds, after a cue that is already there. Null without room.
  function freeSpan(rows,playhead,fps,limit){
    let begin=playhead;
    for(const row of rows)if(row.begin<=begin&&begin<row.end)begin=row.end;
    const next=rows.find(row=>row.begin>=begin),end=Math.min(limit,begin+2*fps,next?.begin??limit);
    return end>begin?{begin,end}:null;
  }
  // A new cue looks like the one before it, or like the style of its track.
  function newLook(p,track,source,text){
    if(source){
      const look=structuredClone(source);
      for(const key of ['id','start','duration','motionKeys','transformKeys','endX','endY','fadeIn','fadeOut'])delete look[key];
      L.setText(look,text,p);return look;
    }
    const look={trackId:track.id,kind:'text',text,...C.plainStyle(p)},style=L.findStyle(p,L.info(track).style);
    delete look.name;
    if(style)L.wear(look,style,p,true);
    return look;
  }
  // Cues that start inside [from, to) in the given tracks, and why they cannot move by `frames`.
  function shiftPlan(p,trackIds,{from,to,frames,limit}){
    const rows=trackIds.flatMap(id=>cueRows(p,id)).filter(row=>row.begin>=from&&row.begin<to);
    const early=Math.min(...rows.map(row=>row.begin)),late=Math.max(...rows.map(row=>row.end));
    const problem=!rows.length?['옮길 자막이 없어요.','There is no cue to move.']
      :early+frames<0?['첫 자막이 0초보다 앞으로 가요. 옮길 시간을 줄이세요.','The first cue would start before zero. Move by less.']
      :late+frames>limit?['마지막 자막이 30분을 넘어요. 옮길 시간을 줄이세요.','The last cue would end after 30 minutes. Move by less.']:null;
    return {ids:rows.map(row=>row.id),problem};
  }
  const finder=(find,matchCase)=>new RegExp(find.replace(/[.*+?^${}()|[\]\\]/g,'\\$&'),matchCase?'gu':'giu');
  // Every match in the rows as {id, at, length}, in time order.
  function matches(rows,find,matchCase){
    return find?rows.flatMap(({id,clip})=>[...clip.text.matchAll(finder(find,matchCase))].map(m=>({id,at:m.index,length:m[0].length}))):[];
  }
  // New texts by cue, leaving out the ones that would become too long.
  function replacements(rows,find,put,matchCase){
    const texts=new Map(),skipped=[];
    let count=0;
    for(const {id,clip} of find?rows:[]){
      let here=0;
      const text=clip.text.replace(finder(find,matchCase),()=>{here++;return put;});
      if(!here||text===clip.text)continue;
      if(tooLong(text)){skipped.push(id);continue;}
      texts.set(id,text);count+=here;
    }
    return {texts,count,skipped};
  }

  const pure=Object.freeze({cueRows,parseTime,letters,usualSpeed,warnings,splitText,splitCue,firstLineFrame,mergedText,mergeCues,freeSpan,newLook,shiftPlan,matches,replacements});
  if(node){module.exports=pure;return;}
  const F=window.CutStudioFeatures,ui=F.ui,STORE='cutStudioCaptionEditor';
  ui.style('caption-editor',`
#caption-editor{position:fixed;z-index:16;top:66px;right:8px;width:clamp(330px,36vw,560px);max-width:calc(100vw - 16px);display:grid;grid-template-rows:auto auto minmax(0,1fr) auto;background:#1b1c24;border:1px solid #4b465b;border-radius:11px;box-shadow:0 10px 40px #000a;font-size:12px}
#caption-editor[hidden]{display:none}
#caption-editor.is-left{right:auto;left:8px}
#caption-editor>header{display:flex;align-items:center;gap:6px;padding:7px 10px;border-bottom:1px solid #3a3d49}
#caption-editor>header h2{flex:1;font-size:13px}
.caption-tools{display:grid;gap:6px;padding:8px 10px;border-bottom:1px solid #3a3d49}
.caption-tools>div{display:flex;flex-wrap:wrap;gap:5px;align-items:center}
.caption-tools label{display:flex;align-items:center;gap:5px;min-width:0;flex:1}
.caption-tools label.is-inline{flex:none}
.caption-tools [hidden]{display:none}
#caption-editor button{border:1px solid #464454;border-radius:6px;background:#2a2c36;color:var(--text);padding:4px 8px;font-size:11px}
#caption-editor button.danger{border-color:#a85a55;color:#ffc9c2}
#caption-editor button:disabled{opacity:.5;cursor:default}
#caption-editor :is(input:not([type=checkbox]),select,textarea){min-width:0;padding:4px 6px;background:#14151c;color:var(--text);border:1px solid #464454;border-radius:6px;font:inherit}
.caption-tools :is(select,input[type=text]){flex:1}
#caption-editor :is(button,input,select,textarea):focus-visible{outline:2px solid var(--accent);outline-offset:1px}
#caption-cues{list-style:none;margin:0;padding:8px;overflow:auto;display:grid;gap:6px;align-content:start}
.caption-cue{display:grid;grid-template-columns:auto minmax(0,1fr);gap:5px 8px;padding:6px 8px;border:1px solid #343742;border-left-width:4px;border-radius:7px;background:#191b22}
.caption-cue.is-selected{border-left:9px solid var(--accent);padding-left:3px}
.caption-cue.is-now{background:#29243c}
.caption-cue.is-now .caption-go::before{content:'▶ '}
.caption-times{display:flex;flex-wrap:wrap;align-items:center;gap:4px}
#caption-editor .caption-time{width:78px;font:11px var(--mono);text-align:center}
#caption-editor .caption-cue textarea{grid-column:1/-1;width:100%;resize:vertical;line-height:1.4;font-size:13px}
.caption-cue small{color:var(--muted)}
.caption-compare{grid-column:1/-1;margin:0;color:#c9c1e8;white-space:pre-wrap;overflow-wrap:anywhere}
.caption-compare:empty,.caption-warnings:empty{display:none}
.caption-warnings{grid-column:1/-1;margin:0;padding:0;list-style:none;color:#ffcf9c}
.caption-warnings li::before{content:'⚠ '}
#caption-editor>footer{display:flex;flex-wrap:wrap;align-items:center;gap:6px;padding:6px 10px;border-top:1px solid #3a3d49}
#caption-editor>footer p{flex:1;min-width:120px;margin:0}
#caption-editor>footer p[data-state=error]{color:#ffbcae}
#caption-editor>footer input{width:52px}
.caption-tools summary{cursor:pointer;color:var(--muted)}
.caption-tools summary:focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.caption-tools details p{margin:4px 0 0;color:var(--muted);line-height:1.5}
.caption-empty{padding:14px;display:grid;gap:10px;align-content:start}
@media(max-width:590px){#caption-editor{width:calc(100vw - 16px)}}
`);

  F.register('caption-editor',host=>{
    const panel=ui.node('section');panel.id='caption-editor';panel.hidden=true;panel.tabIndex=-1;panel.setAttribute('aria-labelledby','caption-editor-title');
    document.body.append(panel);
    const t=(ko,en)=>host.text(ko,en),fps=()=>host.project.fps,limit=()=>host.UPPER_TIME*fps(),now=()=>host.frameCount(host.playhead);
    let trackId=null,compareId='',activeId=null,draft=null,saveTime=null,firstLine=false,back=null,items=new Map(),spans=[],nowKey='',parts=null,find={open:false,text:'',put:'',matchCase:false,everywhere:false,last:null};
    let prefs={left:false,tall:false,speed:{}};
    try{prefs={...prefs,...JSON.parse(localStorage.getItem(STORE)??'{}')};}catch{}
    const keep=()=>{try{localStorage.setItem(STORE,JSON.stringify(prefs));}catch{}};

    // -- Current state. Clips are looked up by id every time: undo replaces the whole project.
    const trackOf=id=>L.tracksOf(host.project).find(track=>track.id===id);
    const rows=()=>trackId?cueRows(host.project,trackId):[];
    const clipOf=id=>host.project.clips.find(clip=>clip.id===id);
    const languageOf=id=>L.info(trackOf(id)).language;
    const label=track=>L.languageName(L.info(track).language,document.documentElement.lang==='en')+' · '+track.name;
    const speedLimit=language=>prefs.speed?.[primary(language)]??usualSpeed(language);
    const say=(text,error=false)=>{if(parts){parts.status.textContent=text;parts.status.dataset.state=error?'error':'normal';}};
    const fresh=run=>()=>{say('');run();};
    const refuse=pair=>{say(ui.pick(pair),true);return false;};
    const unlocked=ids=>ids.some(id=>host.trackLocked(id))?refuse(['잠긴 트랙이에요. 먼저 잠금을 해제하세요.','This track is locked. Unlock it first.']):true;
    function chooseTrack(){
      const tracks=L.tracksOf(host.project),selected=clipOf(host.selected)?.trackId;
      if(!trackOf(trackId))trackId=(tracks.find(track=>track.id===selected)??tracks.find(track=>track.id===host.activeTrack)??tracks.findLast(track=>!track.muted)??tracks.at(-1))?.id??null;
      if(!trackOf(compareId)||compareId===trackId)compareId='';
    }
    // The cue the buttons and shortcuts work on.
    function current(){
      const list=rows();
      return list.find(row=>row.id===activeId)??list.find(row=>row.id===host.selected)??list.find(row=>row.begin<=now()&&now()<row.end)??null;
    }
    const need=()=>current()??(refuse(['먼저 자막을 고르세요.','Choose a cue first.']),null);

    // -- Edits. What is being typed is saved first, so nothing is lost and every step is one undo.
    function commit(){
      saveTime?.();
      if(!draft)return;
      const {id,area}=draft,clip=clipOf(id);
      draft=null;
      if(!clip)return;
      const lines=area.value.replace(/[\x00-\x08\x0b-\x1f\x7f]/g,'').split('\n');
      const text=lines.length>L.MAX_LINES?[...lines.slice(0,L.MAX_LINES-1),lines.slice(L.MAX_LINES-1).join(' ')].join('\n'):lines.join('\n');
      if(lines.length>L.MAX_LINES)say(t('자막은 16줄까지예요. 넘친 줄은 마지막 줄에 이어 붙였어요.','A cue can have 16 lines. The rest was joined to the last line.'),true);
      if(text===clip.text)return;
      if(!unlocked([clip.trackId])){area.value=clip.text;return;}
      host.mutate(()=>L.setText(clipOf(id),text,host.project),['자막 문구 편집','Edit cue text']);
    }
    // Saving draws the timeline again. While the pointer is down on it, for example to move the playhead, that waits.
    const lanes=document.getElementById('timeline');
    let onTimeline=false;
    window.addEventListener('pointerdown',ev=>{onTimeline=!!lanes?.contains(ev.target);},true);
    for(const type of ['pointerup','pointercancel'])window.addEventListener(type,()=>{onTimeline=false;},true);
    const leave=save=>{if(onTimeline)L.whenSettled(save);else save();};
    function setTimes(row,begin,end,name=['자막 시간 편집','Edit cue timing']){
      if(begin===row.begin&&end===row.end)return true;
      if(!unlocked([trackId]))return false;
      if(begin<0||end>limit())return refuse(['자막은 0초부터 30분 안에 있어야 해요.','A cue must stay between zero and 30 minutes.']);
      if(end<=begin)return refuse(['시작 시간이 끝 시간보다 빨라야 해요.','The start must come before the end.']);
      host.mutate(()=>{const clip=clipOf(row.id);clip.start=begin/fps();clip.duration=(end-begin)/fps();host.normaliseClip(clip);},name);
      say('');return true;
    }
    function nudge(frames){
      commit();const row=need();
      if(row)setTimes(row,row.begin+frames,row.end+frames,['자막 이동','Move cue']);
    }
    function edgeToPlayhead(edge){
      commit();const row=need();
      if(row)setTimes(row,edge==='begin'?now():row.begin,edge==='end'?now():row.end);
    }
    function cut(row,frame,byLine){
      if(!unlocked([trackId]))return;
      const full=L.room(host.project,0,1);
      if(full){refuse(full);return;}
      host.select(row.id);
      if(frame!==now())host.setTime(frame/fps());
      firstLine=byLine;
      try{host.splitClip();}finally{firstLine=false;}
      if(host.selected!==row.id)focusCue(host.selected);
    }
    function splitHere(){
      commit();const row=need();
      if(!row)return;
      if(now()<=row.begin||now()>=row.end){refuse(['재생 위치를 이 자막의 시작과 끝 사이에 놓으세요.','Put the playhead between the start and the end of this cue.']);return;}
      cut(row,now(),false);
    }
    function splitFirstLine(){
      commit();const row=need();
      if(!row)return;
      if(!row.clip.text.includes('\n')){refuse(['두 줄 이상인 자막만 첫 줄에서 나눌 수 있어요.','Only a cue with two or more lines can be split after its first line.']);return;}
      if(row.end-row.begin<2){refuse(['한 프레임짜리 자막은 나눌 수 없어요.','A one-frame cue cannot be split.']);return;}
      cut(row,firstLineFrame(row,now()),true);
    }
    function mergeNext(){
      commit();const row=need(),list=rows(),next=row&&list[list.findIndex(one=>one.id===row.id)+1];
      if(!row||!unlocked([trackId]))return;
      if(!next){refuse(['뒤에 합칠 자막이 없어요.','There is no later cue to merge.']);return;}
      if(tooLong(mergedText(row.clip.text,next.clip.text))){refuse(['합치면 240자나 16줄을 넘어요. 먼저 문구를 줄이세요.','The merged text would pass 240 characters or 16 lines. Shorten it first.']);return;}
      host.mutate(()=>{mergeCues(host.project,row.id,next.id);host.normaliseClip(clipOf(row.id));},['자막 합치기','Merge cues']);
      host.select(row.id);focusCue(row.id);
    }
    function add(){
      commit();
      if(!trackId||!unlocked([trackId]))return;
      const full=L.room(host.project,0,1),list=rows(),span=freeSpan(list,now(),fps(),limit());
      if(full){refuse(full);return;}
      if(!span){refuse(['여기에는 빈 시간이 없어요. 재생 위치를 옮기세요.','There is no free time here. Move the playhead.']);return;}
      const source=(list.findLast(row=>row.begin<=span.begin)??list[0])?.clip,id=host.uid();
      host.mutate(()=>{
        const p=host.project,look=newLook(p,trackOf(trackId),source,t('새 자막','New caption'));
        p.clips.push(host.normaliseClip({...host.baseClip(),...look,id,start:span.begin/p.fps,duration:(span.end-span.begin)/p.fps}));
        L.sortLayers(p,trackId);
      },['자막 추가','Add cue']);
      focusCue(id,true);
    }
    function remove(){
      const row=need();
      if(!row||!unlocked([trackId]))return;
      if(draft?.id===row.id)draft=null;else commit();
      const list=rows(),at=list.findIndex(one=>one.id===row.id),near=list[at+1]??list[at-1];
      host.mutate(()=>{host.project.clips=host.project.clips.filter(clip=>clip.id!==row.id);},['자막 삭제','Delete cue']);
      host.select(near?.id??null);
      if(near)focusCue(near.id);else{activeId=null;draw();panel.focus();}
    }
    function step(delta){
      commit();
      const list=rows(),at=list.findIndex(row=>row.id===current()?.id),next=at<0?list[0]:list[at+delta];
      if(next)focusCue(next.id);
    }
    F.on('split',({clip,other,ratio,leftFrames})=>{
      if(clip.kind==='text'&&trackOf(clip.trackId))splitCue(host.project,clip,other,{ratio,leftFrames,firstLine});
    });

    // -- Rows ------------------------------------------------------------------
    function goTo(id){
      const row=rows().find(one=>one.id===id);
      if(row){host.select(id);host.setTime(row.begin/fps());}
    }
    function focusCue(id,all=false){
      draw();
      const area=items.get(id)?.area;
      if(!area)return;
      area.focus();area.closest('li').scrollIntoView({block:'nearest'});
      if(all)area.select();else area.setSelectionRange(area.value.length,area.value.length);
    }
    // `shown` is the time the panel wrote into the field; anything else in it was typed.
    const showTime=(input,text)=>{input.value=input.dataset.shown=text;},typedTime=input=>input.value!==input.dataset.shown;
    function timeInput(id,edge,name){
      const input=ui.input('text','',{className:'caption-time',autocomplete:'off',spellcheck:false}),find=()=>rows().find(row=>row.id===id);
      const restore=()=>{const row=find();showTime(input,row?host.timecode(row[edge]/fps()):'');};
      input.dataset.shown='';input.setAttribute('aria-label',name);
      const save=()=>{
        if(!typedTime(input))return;
        const frame=parseTime(input.value,fps()),row=find();
        if(frame===null)refuse(['시간은 01:02:15(분:초:프레임)나 62.5(초)처럼 적으세요.','Write the time like 01:02:15 (minutes:seconds:frames) or 62.5 (seconds).']);
        else if(row)setTimes(row,edge==='begin'?frame:row.begin,edge==='end'?frame:row.end);
        restore();
      };
      input.addEventListener('focus',()=>{saveTime=save;});
      input.addEventListener('blur',()=>{saveTime=null;leave(save);});
      input.addEventListener('keydown',ev=>{
        if(ev.isComposing||ev.altKey||input.readOnly)return;
        // Undo belongs to the field while something is typed in it, otherwise the panel undoes the last edit.
        if(ev.metaKey||ev.ctrlKey){if(typedTime(input)&&ev.code==='KeyZ')ev.stopPropagation();return;}
        const direction={ArrowUp:1,ArrowDown:-1}[ev.key],frame=direction?parseTime(input.value,fps()):null;
        if(ev.key==='Enter')save();
        else if(ev.key==='Escape'&&typedTime(input))restore();
        else if(frame!==null)input.value=host.timecode(Math.max(0,frame+direction*(ev.shiftKey?10:1))/fps());
        else return;
        ev.preventDefault();ev.stopPropagation();
      });
      return input;
    }
    function makeRow(id){
      const li=ui.node('li','caption-cue'),go=ui.button('',()=>goTo(id)),times=ui.node('div','caption-times'),area=ui.node('textarea');
      const begin=timeInput(id,'begin',t('시작 시간','Start time')),end=timeInput(id,'end',t('끝 시간','End time'));
      const move=(text,frames,ko,en)=>{const button=ui.button(text,()=>{activeId=id;nudge(frames);});button.title=t(ko,en);button.setAttribute('aria-label',button.title);return button;};
      const earlier=move('◀',-1,'1프레임 앞으로 옮기기','Move one frame earlier'),later=move('▶',1,'1프레임 뒤로 옮기기','Move one frame later');
      const meta=ui.node('small'),compare=ui.node('p','caption-compare'),notes=ui.node('ul','caption-warnings');
      go.className='caption-go';area.maxLength=L.MAX_TEXT;area.setAttribute('aria-label',t('자막 문구','Cue text'));
      times.append(begin,ui.node('span',null,'–'),end,earlier,later,meta);li.append(go,times,area,compare,notes);
      li.addEventListener('focusin',()=>{activeId=id;if(host.selected!==id)host.select(id);else markCurrent();});
      area.addEventListener('focus',()=>{
        const row=rows().find(one=>one.id===id);
        if(row&&!host.playing&&(now()<row.begin||now()>=row.end))host.setTime(row.begin/fps());
      });
      area.addEventListener('input',()=>{draft={id,area};});
      area.addEventListener('blur',()=>leave(commit));
      return {li,go,begin,end,earlier,later,area,meta,compare,notes};
    }
    const put=(element,text)=>{if(element.textContent!==text)element.textContent=text;};
    function fillRow(item,row,number,notes,context){
      const {clip}=row,{locked,language,otherLanguage,other}=context,seconds=((row.end-row.begin)/fps()).toFixed(1),speed=speedOf(row,fps(),language).toFixed(1);
      put(item.go,String(number));item.go.setAttribute('aria-label',t('자막 '+number+'번으로 이동','Go to cue '+number));
      for(const edge of ['begin','end'])if(!typedTime(item[edge]))showTime(item[edge],host.timecode(row[edge]/fps()));
      if(draft?.id!==row.id&&item.area.value!==clip.text)item.area.value=clip.text;
      item.area.rows=Math.min(6,Math.max(2,clip.text.split('\n').length));
      item.area.lang=language;item.area.dir=item.compare.dir='auto';item.compare.lang=otherLanguage;
      for(const input of [item.begin,item.end,item.area])input.readOnly=locked;
      item.earlier.disabled=item.later.disabled=locked;
      put(item.meta,t(seconds+'초 · 초당 '+speed+'자',seconds+' s · '+speed+' characters/s'));
      put(item.compare,other.filter(one=>one.begin<row.end&&one.end>row.begin).map(one=>one.clip.text).join('\n'));
      const texts=notes.map(ui.pick);
      if([...item.notes.children].map(one=>one.textContent).join('\n')!==texts.join('\n'))item.notes.replaceChildren(...texts.map(text=>ui.node('li',null,text)));
    }
    function draw(){
      if(panel.hidden)return;
      chooseTrack();
      if(!parts||parts.trackId!==trackId||parts.names!==names()){build();return;}
      if(!trackId)return;
      const p=host.project,list=rows(),language=languageOf(trackId),found=warnings(list,p,{language,limit:speedLimit(language)});
      const context={language,locked:host.trackLocked(trackId),otherLanguage:compareId?languageOf(compareId):'',other:compareId?cueRows(p,compareId):[]};
      const ids=new Set(list.map(row=>row.id)),focused=document.activeElement,focusedRow=[...parts.list.children].findIndex(li=>li.contains(focused));
      for(const [id,item] of items)if(!ids.has(id)){if(draft?.id===id)draft=null;items.delete(id);item.li.remove();}
      list.forEach((row,index)=>{
        const item=items.get(row.id)??makeRow(row.id);
        items.set(row.id,item);
        if(parts.list.children[index]!==item.li)parts.list.insertBefore(item.li,parts.list.children[index]??null);
        fillRow(item,row,index+1,found[row.id],context);
      });
      if(focusedRow>=0&&!focused.isConnected){
        // The cue with the focus is gone, for example after undo: go on with the selected cue or its neighbour.
        const next=list.find(row=>row.id===host.selected)??list[Math.min(focusedRow,list.length-1)];
        if(next)items.get(next.id).area.focus();else panel.focus();
      }else if(focusedRow>=0&&document.activeElement!==focused)focused.focus();
      spans=list.map(({id,begin,end})=>({id,begin,end}));nowKey=null;markNow();
      const troubled=list.filter(row=>found[row.id].length).map(row=>row.id);
      parts.troubled=troubled;parts.check.disabled=!troubled.length;
      put(parts.check,troubled.length?t('확인할 자막 '+troubled.length+'개','Check '+troubled.length+(troubled.length===1?' cue':' cues')):t('확인할 자막 없음','Nothing to check'));
      for(const button of parts.edits)button.disabled=context.locked;
      put(parts.count,t(list.length+'개',list.length+(list.length===1?' cue':' cues'))+(trackOf(trackId).muted?' · '+t('화면에 숨김','Hidden in the preview'):'')+(context.locked?' · '+t('잠김','Locked'):''));
      countMatches();
    }
    function markCurrent(){
      const id=current()?.id;
      for(const [key,{li}] of items)li.classList.toggle('is-selected',key===id);
    }
    // Runs on every frame of playback: only touches the page when another cue comes under the playhead.
    function markNow(){
      const frame=now(),active=spans.filter(span=>span.begin<=frame&&frame<span.end).map(span=>span.id),key=active.join();
      if(key===nowKey)return;
      nowKey=key;
      for(const [id,{li}] of items){
        const on=active.includes(id);
        li.classList.toggle('is-now',on);
        if(on)li.setAttribute('aria-current','true');else li.removeAttribute('aria-current');
      }
      markCurrent();
      if(active.length&&!parts.list.contains(document.activeElement))items.get(active.at(-1))?.li.scrollIntoView({block:'nearest'});
    }

    // -- Find and replace ------------------------------------------------------
    const searched=()=>find.everywhere?L.tracksOf(host.project).flatMap(track=>cueRows(host.project,track.id)):rows();
    function countMatches(){
      if(!find.open)return;
      const count=matches(searched(),find.text,find.matchCase).length;
      put(parts.found,find.text?t(count+'곳',count+' found'):'');
      parts.next.disabled=!count;parts.replace.disabled=!count;
    }
    function findNext(){
      commit();
      const list=searched(),all=matches(list,find.text,find.matchCase);
      if(!all.length)return;
      // After the last match while its cue is still the current one, otherwise from the start of the current cue.
      const order=new Map(list.map((row,index)=>[row.id,index])),place=match=>order.get(match.id)*1000+match.at;
      const from=find.last?.id===activeId?place(find.last)+1:(order.get(activeId)??0)*1000,next=all.find(match=>place(match)>=from)??all[0];
      find.last=next;
      if(clipOf(next.id).trackId!==trackId){trackId=clipOf(next.id).trackId;build();}
      focusCue(next.id);items.get(next.id).area.setSelectionRange(next.at,next.at+next.length);
    }
    function replaceEvery(){
      commit();
      const list=searched(),{texts,count,skipped}=replacements(list,find.text,find.put,find.matchCase),long=skipped.length?t(' 너무 길어지는 자막 '+skipped.length+'개는 그대로 뒀어요.',' '+skipped.length+' would become too long and stayed as they were.'):'';
      if(!unlocked([...new Set(list.filter(row=>texts.has(row.id)).map(row=>row.clip.trackId))]))return;
      if(texts.size)host.mutate(()=>{for(const [id,text] of texts)L.setText(clipOf(id),text,host.project);},['자막 찾아 바꾸기','Replace in captions']);
      say((texts.size?t('자막 '+texts.size+'개에서 '+count+'곳을 바꿨어요.','Replaced '+count+' in '+texts.size+(texts.size===1?' cue.':' cues.')):t('바꿀 곳이 없어요.','There is nothing to replace.'))+long,!texts.size);
    }

    // -- Shift time ------------------------------------------------------------
    let shift={};
    const shiftDialog=ui.dialog({id:'caption-shift',ko:'자막 시간 밀기',en:'Shift caption times',build(body,api){
      const chosen=current()?.id,scopes=[['all',t('모든 자막','All cues')]];
      if(chosen)scopes.push(['after',t('고른 자막부터 끝까지','From the chosen cue to the end')],['before',t('처음부터 고른 자막까지','From the start to the chosen cue')]);
      if(host.rangeOk())scopes.push(['range',t('내보내기 구간','The export range')]);
      scopes.push(['custom',t('시간으로 지정','Between two times')]);
      const first=scopes.some(([key])=>key===shift.scope)?shift.scope:chosen?'after':'all';
      const scope=ui.select(scopes,first),from=ui.input('text',shift.from??'00:00:00'),to=ui.input('text',shift.to??host.timecode(host.duration()));
      const direction=ui.select([['1',t('뒤로 (늦게)','Later')],['-1',t('앞으로 (일찍)','Earlier')]],shift.direction??'1'),amount=ui.input('text',shift.amount??'00:01:00'),every=ui.input('checkbox',shift.every===true);
      const span=ui.node('div','caption-fields');span.append(ui.field(t('여기부터','From'),from),ui.field(t('여기까지','To'),to));
      function plan(){
        shift={scope:scope.value,from:from.value,to:to.value,direction:direction.value,amount:amount.value,every:every.checked};
        span.hidden=scope.value!=='custom';
        const p=host.project,frames=parseTime(amount.value,p.fps),at=rows().find(row=>row.id===chosen)?.begin;
        const bounds={all:()=>[0,Infinity],after:()=>[at,Infinity],before:()=>[0,at+1],range:()=>[host.frameCount(p.exportRange.in),host.frameCount(p.exportRange.out)],
          custom:()=>[parseTime(from.value,p.fps),parseTime(to.value,p.fps)]}[scope.value]();
        if(!frames||bounds.includes(null))return {problem:['시간은 00:01:00(분:초:프레임)나 1.5(초)처럼 적으세요.','Write times like 00:01:00 (minutes:seconds:frames) or 1.5 (seconds).']};
        const tracks=every.checked?L.tracksOf(p).map(track=>track.id):[trackId],move=frames*Number(direction.value);
        if(tracks.some(id=>host.trackLocked(id)))return {problem:['잠긴 자막 트랙이 있어요. 먼저 잠금을 해제하세요.','A caption track is locked. Unlock it first.']};
        return {move,...shiftPlan(p,tracks,{from:bounds[0],to:bounds[1],frames:move,limit:limit()})};
      }
      const apply=ui.button(t('밀기','Shift'),()=>{
        const {ids,move,problem}=plan();
        if(problem){api.say(ui.pick(problem),true);return;}
        host.mutate(()=>{for(const id of ids){const clip=clipOf(id);clip.start=(frameOf(clip.start,fps())+move)/fps();host.normaliseClip(clip);}},['자막 시간 밀기','Shift cues']);
        api.close();say(t('자막 '+ids.length+'개를 옮겼어요.','Moved '+ids.length+(ids.length===1?' cue.':' cues.')));
      },{primary:true});
      const check=()=>{const {ids,problem}=plan();apply.disabled=!!problem;api.say(problem?ui.pick(problem):t('자막 '+ids.length+'개를 옮겨요.',ids.length+(ids.length===1?' cue':' cues')+' will move.'),!!problem);};
      for(const input of [scope,from,to,direction,amount,every])input.addEventListener('input',check);
      body.append(ui.field(t('옮길 자막','Cues to move'),scope),span,ui.field(t('방향','Direction'),direction),ui.field(t('옮길 시간','Amount'),amount));
      if(L.tracksOf(host.project).length>1)body.append(ui.field(t('다른 언어의 같은 구간도 함께 옮기기','Also move the same part of the other languages'),every,{inline:true}));
      body.append(ui.actions(ui.button(t('취소','Cancel'),api.close),apply));
      check();
    }});
    function openShift(){commit();if(rows().length)shiftDialog.open();else refuse(['옮길 자막이 없어요.','There is no cue to move.']);}

    // -- Panel -----------------------------------------------------------------
    const names=()=>L.tracksOf(host.project).map(track=>track.id+label(track)).join('\n');
    // [label, action, key, whether it edits]
    const TOOLS=[
      [['자막 추가','Add cue'],add,'Alt+A',true],[['재생 위치에서 나누기','Split at playhead'],splitHere,'Alt+S',true],[['첫 줄에서 나누기','Split after first line'],splitFirstLine,'Alt+F',true],
      [['다음과 합치기','Merge with next'],mergeNext,'Alt+M',true],[['시작을 재생 위치로','Start at playhead'],()=>edgeToPlayhead('begin'),'Alt+J',true],[['끝을 재생 위치로','End at playhead'],()=>edgeToPlayhead('end'),'Alt+K',true],
      [['시간 밀기','Shift times'],openShift,'Alt+T',true],[['찾아 바꾸기','Find and replace'],toggleFind,'Alt+R',false],[['삭제','Delete'],remove,'Alt+D',true]
    ];
    const KEYS={KeyA:add,KeyS:splitHere,KeyF:splitFirstLine,KeyM:mergeNext,KeyJ:()=>edgeToPlayhead('begin'),KeyK:()=>edgeToPlayhead('end'),KeyT:openShift,KeyR:toggleFind,KeyD:remove,
      KeyG:findNext,KeyP:()=>host.togglePlayback(),ArrowUp:()=>step(-1),ArrowDown:()=>step(1),'Shift+KeyC':()=>hide(),Comma:()=>nudge(-1),Period:()=>nudge(1),'Shift+Comma':()=>nudge(-10),'Shift+Period':()=>nudge(10)};
    const HELP=['Ctrl/⌘+Enter 저장하고 다음 자막 · Alt(⌥)+↑/↓ 이전·다음 자막 · Alt(⌥)+,/. 1프레임 옮기기 (Shift와 함께 10프레임) · Alt(⌥)+P 재생·정지 · Alt(⌥)+G 다음 찾기 · 시간 칸에서 ↑/↓ 1프레임 · Esc 입력 취소, 창 닫기',
      'Ctrl/⌘+Enter saves and goes to the next cue · Alt(⌥)+↑/↓ previous or next cue · Alt(⌥)+,/. moves the cue by 1 frame (10 with Shift) · Alt(⌥)+P play or pause · Alt(⌥)+G find next · ↑/↓ in a time field 1 frame · Esc cancels typing, then closes the panel'];
    function toggleFind(){
      if(!trackId)return;
      find.open=!find.open;
      const inside=parts.search.contains(document.activeElement);
      parts.search.hidden=!find.open;countMatches();
      if(find.open)parts.search.querySelector('input').focus();
      else if(inside)panel.focus();
    }
    function searchBar(){
      const box=ui.node('div'),text=ui.input('text',find.text,{maxLength:L.MAX_TEXT}),replacement=ui.input('text',find.put,{maxLength:L.MAX_TEXT});
      const matchCase=ui.input('checkbox',find.matchCase),everywhere=ui.input('checkbox',find.everywhere);
      text.addEventListener('input',()=>{find.text=text.value;find.last=null;countMatches();});replacement.addEventListener('input',()=>{find.put=replacement.value;});
      matchCase.addEventListener('change',()=>{find.matchCase=matchCase.checked;countMatches();});everywhere.addEventListener('change',()=>{find.everywhere=everywhere.checked;countMatches();});
      text.addEventListener('keydown',ev=>{if(ev.key==='Enter'&&!ev.isComposing&&ev.keyCode!==229&&!ev.metaKey&&!ev.ctrlKey){ev.preventDefault();findNext();}});
      parts.next=ui.button(t('다음 찾기','Find next'),findNext);parts.replace=ui.button(t('모두 바꾸기','Replace all'),replaceEvery);parts.found=ui.node('span');
      parts.next.title=t('다음 찾기','Find next')+' (Alt+G)';parts.found.setAttribute('role','status');box.hidden=!find.open;
      box.append(ui.field(t('찾을 말','Find'),text),ui.field(t('바꿀 말','Replace with'),replacement),ui.field(t('대소문자 구분','Match case'),matchCase,{inline:true}),
        ui.field(t('모든 언어에서','In every language'),everywhere,{inline:true}),parts.next,parts.replace,parts.found);
      return box;
    }
    function build(){
      const inside=panel.contains(document.activeElement);
      commit();chooseTrack();items=new Map();spans=[];nowKey='';
      parts={trackId,names:names(),edits:[],troubled:[],list:ui.node('ul'),status:ui.node('p'),
        side:ui.button('',()=>{prefs.left=!prefs.left;keep();arrange();}),height:ui.button('',()=>{prefs.tall=!prefs.tall;keep();arrange();})};
      const tracks=L.tracksOf(host.project).reverse(),head=ui.node('header'),title=ui.node('h2',null,t('자막 편집창','Caption editor')),close=ui.button('×',hide);
      title.id='caption-editor-title';close.title=t('닫기','Close');close.setAttribute('aria-label',close.title);
      parts.status.setAttribute('role','status');
      head.append(title,parts.side,parts.height,close);panel.replaceChildren(head);arrange();
      if(inside)panel.focus();
      if(!trackId){
        const empty=ui.node('div','caption-empty');
        empty.append(ui.node('p',null,t('자막 트랙이 없어요. 새 언어를 추가하거나 자막 파일을 가져오세요.','There are no caption tracks. Add a language or import a caption file.')),
          ui.button(t('자막 언어와 스타일','Caption languages and styles'),()=>F.run('captions.languages')),ui.button(t('자막 파일 가져오기','Import caption files'),()=>F.run('captions.import')),parts.status);
        panel.append(empty);return;
      }
      const tools=ui.node('div','caption-tools'),choose=ui.node('div'),actions=ui.node('div');
      const track=ui.select(tracks.map(row=>[row.id,label(row)]),trackId),compare=ui.select([['',t('비교 안 함','None')],...tracks.filter(row=>row.id!==trackId).map(row=>[row.id,label(row)])],compareId);
      track.addEventListener('change',()=>{commit();trackId=track.value;activeId=null;build();panel.querySelector('select').focus();});
      compare.addEventListener('change',()=>{compareId=compare.value;draw();});
      parts.count=ui.node('span');
      choose.append(ui.field(t('언어','Language'),track),ui.field(t('비교','Compare'),compare),parts.count);
      for(const [text,run,key,edits] of TOOLS){
        const button=ui.button(ui.pick(text),fresh(run),{danger:run===remove});button.title=ui.pick(text)+' ('+key+')';
        if(edits)parts.edits.push(button);actions.append(button);
      }
      parts.search=searchBar();tools.append(choose,actions,parts.search);
      parts.list.id='caption-cues';parts.list.setAttribute('aria-label',t('자막 목록','Cues'));
      const help=ui.node('details');help.append(ui.node('summary',null,t('키보드로 편집하기','Keyboard')),ui.node('p',null,ui.pick(HELP)));tools.append(help);
      const foot=ui.node('footer'),language=languageOf(trackId),speed=ui.input('number',speedLimit(language),{min:1,max:60,step:1});
      parts.check=ui.button('',nextTrouble);
      speed.addEventListener('change',()=>{
        const value=Number(speed.value);
        prefs.speed={...prefs.speed};
        if(value>=1&&value<=60)prefs.speed[primary(language)]=value;else delete prefs.speed[primary(language)];
        speed.value=speedLimit(language);keep();draw();
      });
      foot.append(parts.status,parts.check,ui.field(t('초당 글자 기준','Characters/s limit'),speed,{inline:true}));
      panel.append(tools,parts.list,foot);draw();
    }
    function nextTrouble(){
      const order=rows().map(row=>row.id),from=order.indexOf(current()?.id),ids=parts.troubled;
      const next=ids.find(id=>order.indexOf(id)>from)??ids[0];
      if(next)focusCue(next);
    }
    // The panel ends above the timeline unless the full height is asked for.
    const timeline=document.querySelector('.timeline-panel');
    function arrange(){
      const top=timeline?.getBoundingClientRect().top??innerHeight;
      panel.classList.toggle('is-left',prefs.left);
      panel.style.bottom=(prefs.tall||top<340?35:Math.max(35,innerHeight-top+6))+'px';
      put(parts.side,prefs.left?t('오른쪽에 놓기','Dock right'):t('왼쪽에 놓기','Dock left'));
      put(parts.height,prefs.tall?t('타임라인 위까지만','Above the timeline'):t('아래까지 길게','Full height'));
    }
    if(timeline)new ResizeObserver(()=>{if(!panel.hidden)arrange();}).observe(timeline);

    function open(id){
      if(id&&trackOf(id)&&id!==trackId){commit();trackId=id;activeId=null;}
      if(panel.hidden){back=document.activeElement;panel.hidden=false;}
      build();
      const row=current();
      if(row)focusCue(row.id);else panel.focus();
    }
    function hide(){
      commit();const inside=panel.contains(document.activeElement);panel.hidden=true;
      if(inside&&back?.isConnected)back.focus();
      back=null;
    }
    panel.addEventListener('keydown',ev=>{
      // While a Korean, Japanese or Chinese input method is composing, every key belongs to it.
      if(ev.isComposing||ev.keyCode===229)return;
      const command=ev.metaKey||ev.ctrlKey,field=ev.target;
      let run=null;
      if(command&&!ev.altKey&&ev.key==='Enter')run=()=>step(ev.shiftKey?-1:1);
      else if(command&&!ev.altKey&&!ev.shiftKey&&ev.code==='KeyS')run=()=>{commit();void host.save();};
      else if(command&&!ev.altKey&&ev.code==='KeyZ'&&parts.list.contains(field)&&draft?.area!==field)run=()=>{if(ev.shiftKey)host.redo();else host.undo();};
      else if(!command&&ev.altKey&&field.tagName!=='SELECT')run=KEYS[(ev.shiftKey?'Shift+':'')+ev.code];
      else if(ev.key==='Escape')run=()=>{
        if(draft){const {id,area}=draft;draft=null;area.value=clipOf(id)?.text??'';say(t('문구를 되돌렸어요.','Text restored.'));}
        else if(field===panel)hide();
        else panel.focus();
      };
      if(!run)return;
      ev.preventDefault();ev.stopPropagation();
      if(!ev.repeat)fresh(run)();
    });
    let queued=false;
    const redraw=()=>{if(queued||panel.hidden)return;queued=true;requestAnimationFrame(()=>{queued=false;draw();});};
    F.on('render',redraw);
    F.on('time',()=>{if(!panel.hidden&&trackId)markNow();});
    F.on('selection',({id,clip})=>{
      if(panel.hidden||!clip||!trackOf(clip.trackId))return;
      activeId=id;
      if(clip.trackId!==trackId){commit();trackId=clip.trackId;redraw();return;}
      markCurrent();
      if(!panel.contains(document.activeElement))items.get(id)?.li.scrollIntoView({block:'nearest'});
    });
    // A press on a clip needs the final text and times, so they are saved before any other handler looks at the clip.
    // The editor's own drag cannot start on the clip that was just drawn again: such a press only selects.
    let redrawn=false;
    F.addFilter('clipPointerDown',handled=>{const before=host.revision;commit();redrawn=host.revision!==before;return handled;},0);
    F.addFilter('clipPointerDown',(handled,{clip})=>{
      if(!redrawn||handled)return handled;
      host.select(clip.id);return true;
    },1000);
    F.on('loaded',()=>{draft=null;saveTime=null;activeId=null;trackId=null;compareId='';redraw();});
    ui.onLanguage(()=>{if(!panel.hidden)build();});
    window.addEventListener('beforeunload',commit,{capture:true});
    window.CutStudioCaptionEditor=Object.freeze({...pure,open,close:hide,commit,get isOpen(){return !panel.hidden;}});

    const cueSelected=()=>{const clip=clipOf(host.selected);return !!clip&&!!trackOf(clip.trackId);};
    const inPanel=run=>()=>{const {trackId:id}=clipOf(host.selected);if(panel.hidden||id!==trackId)open(id);activeId=host.selected;run();};
    F.command({id:'captions.editor',ko:'자막 편집창 열기/닫기',en:'Open or close the caption editor',group:'text',keys:'Alt+Shift+C',
      keywords:'subtitle caption editor cue 자막 편집',run:()=>{if(panel.hidden)open();else hide();}});
    F.command({id:'captions.split-first-line',ko:'자막을 첫 줄에서 나누기',en:'Split caption after its first line',group:'text',keywords:'subtitle split line 자막 분할',enabled:cueSelected,run:inPanel(splitFirstLine)});
    F.command({id:'captions.merge-next',ko:'다음 자막과 합치기',en:'Merge with the next caption',group:'text',keywords:'subtitle merge join 자막 병합',enabled:cueSelected,run:inPanel(mergeNext)});
    F.command({id:'captions.shift',ko:'자막 시간 밀기',en:'Shift caption times',group:'text',keywords:'subtitle offset delay sync 자막 싱크',enabled:()=>L.tracksOf(host.project).length>0,run:()=>{if(panel.hidden)open();openShift();}});
  });
})();
