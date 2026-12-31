// Automatic keyframes: while recording is on, a changed property becomes a key at the playhead.
// Also adds one row per property to the inspector with previous key, add/delete key and next key.
(() => {
  'use strict';
  const shared=typeof window==='object'?window:globalThis;
  // Clip field -> dope sheet lane and axis.
  const FIELDS=Object.freeze({x:['position','x'],y:['position','y'],scale:['scale','v'],rotation:['rotation','v'],opacity:['opacity','v'],
    brightness:['brightness','v'],saturation:['saturation','v'],maskX:['mask','x'],maskY:['mask','y'],volume:['volume','v']});
  const keyAt=(entry,lane,frame)=>entry.lanes[lane]?.find(key=>Math.abs(key.t*entry.length-frame)<.5)??null;
  // Splits a clip patch: fields that become keys at `frame` (clip frames) and fields that stay.
  // Without recording only a key that already sits at the playhead takes the new value.
  function convert(entry,patch,frame,recording,sheet=shared.CutStudioDopeSheet){
    const wanted=new Map(),rest={...patch};
    for(const [field,value] of Object.entries(patch)){
      const [lane,axis]=Object.hasOwn(FIELDS,field)?FIELDS[field]:[];
      if(!lane||!entry.lanes[lane]||!Number.isFinite(value)||!recording&&!keyAt(entry,lane,frame))continue;
      wanted.set(lane,{...wanted.get(lane),[axis]:value});delete rest[field];
    }
    if(!wanted.size)return {patch,lanes:[]};
    if(frame<0||frame>entry.length)return {error:sheet.ERRORS.target};
    const next=structuredClone(entry.source);
    for(const [lane,value] of wanted){
      const plan=sheet.insert([entry],entry.id,lane,frame,value);
      if(plan.error)return {error:plan.error};
      sheet.write(next,plan.changes.get(entry.id));
    }
    for(const field of ['motionKeys','transformKeys','maskKeys','maskSimilarity','volumeKeys'])
      if(JSON.stringify(next[field])!==JSON.stringify(entry.source[field]))rest[field]=next[field];
    return {patch:rest,lanes:[...wanted.keys()]};
  }
  const api=Object.freeze({FIELDS,convert,keyAt});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}

  const F=window.CutStudioFeatures,sheet=window.CutStudioDopeSheet;
  F.register('auto-keyframe',host=>{
    const {node,style}=F.ui,word=(ko,en)=>host.text(ko,en),t=pair=>host.text(...pair);
    let recording=false,section=null;
    style('auto-keyframe',`
#keyframe-strip .kf-record{display:flex;align-items:center;gap:7px;width:100%;margin-bottom:6px}
#keyframe-strip .kf-record::before{content:'';width:10px;height:10px;border-radius:50%;border:2px solid #ff7a6b}
#keyframe-strip .kf-record[aria-pressed=true]{background:#4a2320;border-color:#ff7a6b}
#keyframe-strip .kf-record[aria-pressed=true]::before{background:#ff7a6b}
#keyframe-strip .kf-row{display:grid;grid-template-columns:minmax(0,1fr) auto auto auto auto;align-items:center;gap:4px;padding:3px 0;font-size:11px}
#keyframe-strip .kf-row output{color:var(--muted);font:10px var(--mono);padding-right:4px}
#keyframe-strip .kf-row button{padding:1px 7px;min-width:26px}
#keyframe-strip .kf-row button[aria-pressed=true]{background:#ffd166;border-color:#ffd166;color:#1b1406}
#keyframe-strip .kf-row button:disabled{opacity:.4;cursor:default}
#keyframe-badge{position:absolute;left:10px;top:10px;z-index:3;margin:0;padding:4px 9px;border-radius:7px;background:#4a2320;border:1px solid #ff7a6b;color:#ffe4df;font-size:11px;pointer-events:none}
#keyframe-badge[hidden]{display:none}
`);
    const badge=node('p');badge.id='keyframe-badge';badge.hidden=true;badge.setAttribute('role','status');
    document.getElementById('viewer-stage')?.append(badge);
    const inspector=document.getElementById('inspector');
    const current=()=>host.project.clips.find(clip=>clip.id===host.selected)??null;
    const entryOf=clip=>sheet.describe(clip,{fps:host.project.fps,asset:host.sourceOf(clip),
      locked:host.trackLocked(clip.trackId)?sheet.ERRORS.locked:host.groupOf(clip)?sheet.ERRORS.group:null});
    const frameIn=entry=>host.frameCount(host.playhead)-entry.start;
    const format=(lane,value)=>sheet.LANES[lane].axes.map(axis=>Number((value[axis]*sheet.LANES[lane].factor).toFixed(1))+sheet.LANES[lane].unit).join(', ');

    F.addFilter('clipPatch',(patch,clip)=>{
      if(!patch)return patch;
      const entry=entryOf(clip),result=convert(entry,patch,frameIn(entry),recording);
      if(result.error){host.notify(t(result.error),true);return null;}
      const idle=Object.keys(result.patch).find(field=>Object.hasOwn(FIELDS,field)&&entry.lanes[FIELDS[field][0]]?.length);
      if(idle)host.notify(word('키가 있는 속성이라 기본값만 바뀌었어요. 움직임을 바꾸려면 자동 키프레임 기록을 켜거나 재생 위치에 키를 추가하세요.','This property has keys, so only its base value changed. Turn on keyframe recording or add a key at the playhead to change the movement.'));
      return result.patch;
    });
    // One plan is one undo step.
    function commit(plan,label){
      if(plan.error){host.notify(t(plan.error),true);return;}
      if(plan.unchanged)return;
      try{host.mutate(()=>{for(const clip of host.project.clips){const change=plan.changes.get(clip.id);if(change)sheet.write(clip,change);}},label);}
      catch{}
    }
    function toggleKey(lane){
      const clip=current();if(!clip)return;
      const entry=entryOf(clip),frame=frameIn(entry),old=keyAt(entry,lane,frame);
      if(old)commit(sheet.remove([entry],new Set([sheet.keyId(entry,lane,old)])),['키프레임 삭제','Delete keyframe']);
      else commit(sheet.insert([entry],entry.id,lane,frame),['키프레임 추가','Add keyframe']);
    }
    function jump(step,lane=null){
      const chosen=new Set(host.selectedIds()),doc=host.project.clips.filter(clip=>chosen.has(clip.id)).map(entryOf);
      const frame=sheet.neighbour(doc,host.frameCount(host.playhead),step,lane);
      if(frame===null){host.notify(step>0?word('뒤에 키가 없어요.','No later key.'):word('앞에 키가 없어요.','No earlier key.'));return;}
      host.stop();host.setTime(frame/host.project.fps);
    }
    function addKeys(){
      const chosen=new Set(host.selectedIds()),doc=host.project.clips.filter(clip=>chosen.has(clip.id)).map(entryOf);
      const plan=sheet.insertAll(doc,host.frameCount(host.playhead));
      if(plan)commit(plan,['키프레임 추가','Add keyframes']);
      else host.notify(word('재생 위치에 새 키를 추가할 움직이는 속성이 없어요. 속성 패널의 ◇ 단추로 첫 키를 만드세요.','There is no animated property to add a key to here. Create the first key with the ◇ button in the inspector.'),true);
    }
    function setRecording(value){
      recording=value;refresh();
      host.notify(recording?word('자동 키프레임 기록을 켰어요. 속성을 바꾸면 재생 위치에 키가 생겨요.','Keyframe recording is on. Changing a property adds a key at the playhead.'):word('자동 키프레임 기록을 껐어요.','Keyframe recording is off.'));
    }

    // -- Inspector --
    function build(clip){
      section?.remove();section=null;
      if(!clip)return;
      const entry=entryOf(clip),lanes=Object.keys(entry.lanes);if(!lanes.length)return;
      section=node('section','ceiSection');section.id='keyframe-strip';section.append(node('h3',null,word('키프레임','Keyframes')));
      const record=node('button','kf-record');record.type='button';record.dataset.record='';record.addEventListener('click',()=>setRecording(!recording));section.append(record);
      for(const lane of lanes){
        const name=t([sheet.LANES[lane].ko,sheet.LANES[lane].en]),row=node('div','kf-row');row.dataset.lane=lane;row.setAttribute('role','group');row.setAttribute('aria-label',name);
        const make=(action,sign,label,run)=>{const b=node('button',null,sign);b.type='button';b.dataset.action=action;b.title=name+': '+label;b.setAttribute('aria-label',b.title);b.addEventListener('click',run);return b;};
        row.append(node('span',null,name),node('output'),make('previous','◀',word('이전 키','Previous key'),()=>jump(-1,lane)),
          make('key','◇','',()=>toggleKey(lane)),make('next','▶',word('다음 키','Next key'),()=>jump(1,lane)));section.append(row);
      }
      const anchor=inspector.querySelector('[data-clip-field="x"]')?.closest('.ceiSection');
      if(anchor)anchor.before(section);else inspector.append(section);
    }
    function refresh(){
      badge.hidden=!recording;badge.textContent=recording?word('● 자동 키프레임 기록 중','● Recording keyframes'):'';
      const clip=current();if(!section||!clip)return;
      const record=section.querySelector('[data-record]');
      record.setAttribute('aria-pressed',String(recording));record.textContent=recording?word('자동 키프레임 기록: 켜짐','Record keyframes: on'):word('자동 키프레임 기록: 꺼짐','Record keyframes: off');
      const entry=entryOf(clip),frame=frameIn(entry),fraction=Math.min(1,Math.max(0,frame/entry.length)),here=frame>=0&&frame<=entry.length;
      for(const row of section.querySelectorAll('[data-lane]')){
        const lane=row.dataset.lane,keys=entry.lanes[lane];if(!keys)continue;
        const value=sheet.valueAt(clip,lane,fraction,keys),old=keyAt(entry,lane,frame),reason=entry.locked??entry.blocked[lane];
        row.querySelector('output').textContent=format(lane,value)+(keys.length?word(' · 키 ',' · keys ')+keys.length:'');
        const button=row.querySelector('[data-action=key]'),label=t([sheet.LANES[lane].ko,sheet.LANES[lane].en])+': '+(old?word('재생 위치의 키 삭제','Delete key at playhead'):word('재생 위치에 키 추가','Add key at playhead'));
        button.textContent=old?'◆':'◇';button.setAttribute('aria-pressed',String(!!old));button.disabled=!here||!!reason;button.title=reason?t(reason):label;button.setAttribute('aria-label',label);
        for(const [action,step] of [['previous',-1],['next',1]])row.querySelector(`[data-action=${action}]`).disabled=sheet.neighbour([entry],host.frameCount(host.playhead),step,lane)===null;
      }
      // An animated field shows its value at the playhead, not the unused base value.
      for(const [field,[lane,axis]] of Object.entries(FIELDS)){
        const input=entry.lanes[lane]?.length?inspector.querySelector(`[data-clip-field="${field}"]`):null;
        if(input&&document.activeElement!==input)input.value=String(Number((sheet.valueAt(clip,lane,fraction,entry.lanes[lane])[axis]*sheet.LANES[lane].factor).toFixed(2)));
      }
    }
    // The inspector skips a value equal to the unused base value, so animated fields are committed here.
    inspector.addEventListener('change',ev=>{
      const field=ev.target.dataset?.clipField,clip=current();
      if(!clip||!Object.hasOwn(FIELDS,field))return;
      const [lane]=FIELDS[field],entry=entryOf(clip);
      if(!entry.lanes[lane]||!recording&&!keyAt(entry,lane,frameIn(entry)))return;
      ev.stopPropagation();
      const {min,max,factor}=sheet.LANES[lane],number=Number(ev.target.value);
      if(ev.target.value.trim()!==''&&Number.isFinite(number))host.updateClip(clip.id,{[field]:Math.min(max,Math.max(min,number/factor))});
      const now=current(),value=now&&sheet.valueAt(now,lane,Math.min(1,Math.max(0,frameIn(entry)/entry.length)));
      if(value)ev.target.value=String(Number((value[FIELDS[field][1]]*factor).toFixed(2)));
    },true);

    F.on('inspector',({clip})=>{
      const focus=section?.contains(document.activeElement)?[document.activeElement.closest('[data-lane]')?.dataset.lane,document.activeElement.dataset.action]:null;
      build(clip);refresh();
      if(focus)(focus[0]?section?.querySelector(`[data-lane="${focus[0]}"] [data-action="${focus[1]}"]`):section?.querySelector('[data-record]'))?.focus();
    });
    let shownFrame=null;
    F.on('time',()=>{const frame=host.frameCount(host.playhead);if(section&&frame!==shownFrame){shownFrame=frame;refresh();}});
    F.on('loaded',()=>{if(recording)setRecording(false);});
    F.ui.onLanguage(refresh);
    F.command({id:'keyframe.record',ko:'자동 키프레임 기록 켜기/끄기',en:'Turn keyframe recording on or off',group:'effects',keys:'Alt+Shift+R',keywords:'auto keyframe 자동 키 기록 record',run:()=>setRecording(!recording)});
    F.command({id:'keyframe.add',ko:'재생 위치에 키 추가',en:'Add keys at the playhead',group:'effects',keys:'Alt+K',keywords:'keyframe 키프레임',enabled:()=>!!host.selected,run:addKeys});
    F.command({id:'keyframe.previous',ko:'이전 키로 이동',en:'Go to the previous key',group:'effects',keys:'Alt+Shift+J',keywords:'keyframe 키프레임',repeat:true,enabled:()=>!!host.selected,run:()=>jump(-1)});
    F.command({id:'keyframe.next',ko:'다음 키로 이동',en:'Go to the next key',group:'effects',keys:'Alt+Shift+L',keywords:'keyframe 키프레임',repeat:true,enabled:()=>!!host.selected,run:()=>jump(1)});
  });
})();
