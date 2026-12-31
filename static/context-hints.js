// Status bar hints: what is selected, which tool is active and which keys work right now.
// The keys come from the shortcut settings and from the enabled feature commands.
(() => {
  'use strict';
  const LIMIT=5;
  // The situation decides which commands are worth a hint. Text entry and open dialogs come
  // first because the editing shortcuts are switched off there.
  function situation({dialogOpen=false,textEntry=false,trimming=false,keyframes=false,selected=0}){
    if(dialogOpen)return 'dialog';
    if(textEntry)return 'typing';
    if(trimming)return 'trim';
    if(keyframes)return 'keyframe';
    return selected?'clip':'none';
  }
  const BASIC=Object.freeze({clip:['split','remove','play'],none:['play','previous','next'],trim:[],keyframe:['previous','next','play']});
  const GROUPS=Object.freeze({clip:['edit','timeline'],none:['timeline','view'],trim:[],keyframe:['effects']});
  // rows of {keys,ko,en}: first the basic shortcuts, then enabled feature commands of the groups.
  function hintsFor(where,{basic,commands,timeEntry=false}){
    if(where==='dialog')return [{keys:'Tab',ko:'다음 항목',en:'next item'},{keys:'Esc',ko:'닫기',en:'close'}];
    if(where==='typing')return timeEntry?[{keys:'Enter',ko:'적용',en:'apply'},{keys:'Esc',ko:'취소',en:'cancel'},{keys:'↑ ↓',ko:'1프레임',en:'1 frame'}]:[{keys:'Tab',ko:'다음 항목',en:'next item'}];
    const rows=BASIC[where].map(id=>basic[id]).filter(Boolean);
    if(where==='trim')rows.push({keys:'Shift',ko:'스냅 건너뛰기',en:'skip snapping'});
    const fits=c=>c.keys.length&&!c.hidden&&(where==='keyframe'?/keyframe|키프레임/i.test([c.ko,c.en,c.keywords].join(' ')):GROUPS[where].includes(c.group));
    const more=commands.filter(fits).sort((a,b)=>(GROUPS[where].indexOf(a.group)+99)%99-(GROUPS[where].indexOf(b.group)+99)%99);
    for(const c of more)rows.push({keys:c.keys[0],ko:c.ko,en:c.en,command:c.id});
    return rows.slice(0,LIMIT);
  }
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze({LIMIT,situation,hintsFor});return;}

  const F=window.CutStudioFeatures;
  F.register('context-hints',host=>{
    const {node}=F.ui,t=host.text,bar=document.querySelector('.footbar .keyboard-tip');
    if(!bar)return;
    F.ui.style('context-hints',`
.footbar .context-hints{display:flex;align-items:center;gap:7px;min-width:0;overflow:hidden;white-space:nowrap}
.context-hints strong{font-weight:650;color:var(--text);overflow:hidden;text-overflow:ellipsis;max-width:34ch}
.context-hints .hint{display:inline-flex;gap:3px;align-items:center;flex:none}`);
    bar.classList.add('context-hints');
    const words={
      play:['재생 / 정지','play / stop'],split:['분할','split'],remove:['삭제','delete'],previous:['이전 프레임','previous frame'],next:['다음 프레임','next frame']
    };
    let timer=0,trimming=false,drawn='';
    const state=()=>{
      const target=document.activeElement;
      return {dialogOpen:!!document.querySelector('dialog[open]'),
        // The same fields in which the editor itself switches its shortcuts off.
        textEntry:!!(target?.isContentEditable||target?.closest?.('input,textarea,select,[role="textbox"],[role="combobox"]')),
        timeEntry:target?.id==='timecode-entry',pressed:!!target?.closest?.('button,a[href],summary,[role="slider"],[role="separator"]'),
        trimming,keyframes:!!target?.closest?.('[id*="keyframe"],[data-keyframe]'),selected:host.selectedIds().length};
    };
    function subject(where,count,keyframes){
      if(where==='dialog')return t('대화상자: 편집 단축키 꺼짐','Dialog: editing shortcuts are off');
      if(where==='typing')return (keyframes?t('키프레임 · ','Keyframes · '):'')+t('입력 칸: 편집 단축키 꺼짐','Entry field: editing shortcuts are off');
      if(where==='trim')return document.getElementById('ripple-trim')?.checked?t('리플 트림','Ripple trim'):t('트림','Trim');
      const tool=window.CutStudioTimelineTools?.current?.(),toolName=Array.isArray(tool)?t(...tool):typeof tool==='string'?tool:'';
      const clip=host.project.clips.find(c=>c.id===host.selected),label=f=>window.CutStudioRuler?.label(f)??host.timecode(f/host.project.fps);
      const what=count>1?t('클립 '+count+'개 선택',count+' clips selected')
        :clip?host.label(clip)+' · '+label(host.frameCount(clip.duration))+(host.clipLocked(clip)?t(' · 잠김',' · locked'):'')
        :t('선택 없음','Nothing selected');
      return [toolName,where==='keyframe'?t('키프레임','Keyframes'):'',what].filter(Boolean).join(' · ');
    }
    function draw(){
      timer=0;
      const now=state(),where=situation(now),keys=window.CutStudioShortcuts?.current?.()??{},readable=window.CutStudioShortcuts?.readable??(k=>k);
      const named=k=>({space:'Space',arrowleft:'←',arrowright:'→',delete:'Delete'})[k]??k.toUpperCase();
      // On a focused button the space bar presses that button.
      const basic=Object.fromEntries(Object.entries(words).filter(([id])=>keys[id]&&!(now.pressed&&keys[id]==='space')).map(([id,[ko,en]])=>[id,{keys:named(keys[id]),ko,en}]));
      const rows=hintsFor(where,{basic,timeEntry:now.timeEntry,commands:F.commands().filter(c=>c.keys.length&&F.isEnabled(c))});
      const title=subject(where,now.selected,now.keyframes),key=JSON.stringify([title,rows,document.documentElement.lang]);
      if(key===drawn)return;
      drawn=key;
      bar.replaceChildren(node('strong',null,title),...rows.map(r=>{const h=node('span','hint');h.append(node('kbd',null,r.command?readable(r.keys):r.keys),document.createTextNode(t(r.ko,r.en)));return h;}));
      bar.title=title;
    }
    const later=()=>{timer||=setTimeout(draw,120);};
    for(const name of ['selection','history','loaded','transport'])F.on(name,later);
    for(const name of ['focusin','focusout','change'])document.addEventListener(name,later);
    new MutationObserver(later).observe(document.body,{subtree:true,attributes:true,attributeFilter:['open']});
    const edge=ev=>{const next=!!ev.target.closest?.('.tl-edge');if(next!==trimming&&!host.dragging){trimming=next;later();}};
    host.$('timeline-scroll')?.addEventListener('pointerover',edge);
    host.$('timeline-scroll')?.addEventListener('pointerleave',()=>{if(trimming){trimming=false;later();}});
    F.ui.onLanguage(later);later();
  },960);
})();
