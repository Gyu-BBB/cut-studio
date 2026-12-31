// Copies chosen effects, audio units and keyframes from the selected clip to several clips or another scope.
(() => {
  'use strict';
  const MAX=8,EPS=1e-9;
  /** Keys of a clip run from 0 to 1. "time" keeps the seconds, "ratio" the relative place. */
  function rescale(keys,from,to,policy){
    if(!keys?.length||policy==='ratio'||Math.abs(from-to)<EPS)return keys?.map(k=>({...k}))??null;
    if(policy==='same')return null;
    const next=keys.map(k=>({...k,t:Math.round(k.t*from/to*1e6)/1e6}));
    return next.some(k=>k.t>1+EPS)?null:next.map(k=>({...k,t:Math.min(1,k.t)}));
  }
  /** Patches for every target, or the first reason why nothing may be copied. */
  function plan(source,targets,{effects=[],units=[],transform=[],motion=false,mode='append',policy='ratio'}){
    if(!targets.length)return {reason:['붙여 넣을 클립을 고르세요.','Choose clips to paste to.']};
    if(!effects.length&&!units.length&&!transform.length&&!motion)return {reason:['복사할 항목을 고르세요.','Choose what to copy.']};
    const chosen=effects.map(i=>source.effects?.[i]).filter(Boolean),patches=[];
    for(const {clip,name,locked,sound} of targets){
      const no=(ko,en)=>({reason:[`'${name}': ${ko}`,`'${name}': ${en}`]}),patch={};
      if(locked)return no('잠겨 있거나 그룹에 묶인 클립이에요.','the clip is locked or grouped.');
      if(chosen.length){
        if(!['image','video'].includes(clip.kind))return no('화면 효과를 넣을 수 없는 클립이에요.','the clip cannot carry picture effects.');
        patch.effects=[...(mode==='replace'?[]:clip.effects??[]),...structuredClone(chosen)];
        if(patch.effects.length>MAX)return no('효과가 8개를 넘어요.','there would be more than 8 effects.');
      }
      if(units.length){
        if(!sound)return no('소리가 없는 클립이에요.','the clip has no sound.');
        patch.audioFX={...clip.audioFX,...Object.fromEntries(units.map(u=>[u,structuredClone(source.audioFX[u])]))};
      }
      if((transform.length||motion)&&clip.kind==='audio')return no('화면 키프레임을 넣을 수 없는 클립이에요.','the clip cannot carry picture keyframes.');
      const length=()=>no('클립 길이가 달라서 키프레임을 그대로 옮길 수 없어요.','the length differs, so the keyframes do not fit.');
      if(transform.length){
        patch.transformKeys={...clip.transformKeys};
        for(const prop of transform){const keys=rescale(source.transformKeys?.[prop],source.duration,clip.duration,policy);if(!keys)return length();patch.transformKeys[prop]=keys;}
      }
      if(motion){const keys=rescale(source.motionKeys,source.duration,clip.duration,policy);if(!keys)return length();patch.motionKeys=keys;}
      patches.push({id:clip.id,patch});
    }
    return {patches};
  }
  const pure={rescale,plan};
  if(typeof module==='object'&&module.exports){module.exports=pure;return;}

  const F=window.CutStudioFeatures;
  const UNITS={dehum:['험 제거','Hum removal'],deesser:['디에서','De-esser'],noiseReduction:['노이즈 감소','Noise reduction'],eq:['EQ','EQ'],compressor:['컴프레서','Compressor'],limiter:['리미터','Limiter']};
  const PROPS={scale:['크기','Scale'],rotation:['회전','Rotation'],opacity:['불투명도','Opacity'],brightness:['밝기','Brightness'],saturation:['채도','Saturation'],softFocus:['소프트 포커스','Soft focus']};
  F.register('effect-copy',host=>{
    const {node,button,field,input,select,actions}=F.ui,Scopes=window.CutStudioEffectScopes;
    let sourceId=null,chosen=null,targets=null,scope='clip',mode='append',policy='ratio';
    const current=()=>host.project.clips.find(c=>c.id===sourceId);
    const checks=(title,rows,set)=>{
      const box=node('fieldset');box.append(node('legend',null,title));
      for(const [value,text] of rows){const i=input('checkbox',set.has(value));i.addEventListener('change',()=>{if(i.checked)set.add(value);else set.delete(value);});box.append(field(text,i,{inline:true}));}
      if(!rows.length)box.append(node('p','ceiHint',host.text('없어요.','None.')));
      return box;
    };
    const box=F.ui.dialog({id:'effect-copy',ko:'효과 골라 복사',en:'Copy selected effects',wide:true,build(body){
      const source=current();
      if(!source){body.replaceChildren(node('p',null,host.text('효과가 있는 클립 하나를 먼저 선택하세요.','Select one clip with effects first.')));return;}
      const labels=new Map(window.CutStudioFx.catalog().map(x=>[x.type,x.labels]));
      const where=select(Scopes.SCOPES.map(s=>[s,s==='clip'?host.text('여러 클립','Clips'):host.text(...Scopes.NAMES[s])]),scope),how=select([['append',host.text('뒤에 추가','Append')],['replace',host.text('기존 효과 바꾸기','Replace')]],mode);
      const length=select([['ratio',host.text('길이에 맞춰 비율 유지','Keep relative places')],['time',host.text('시간 그대로 (안 맞으면 거부)','Keep seconds, refuse if too long')],['same',host.text('길이가 같을 때만','Only for equal lengths')]],policy);
      where.addEventListener('change',()=>{scope=where.value;box.refresh?.();});how.addEventListener('change',()=>{mode=how.value;});length.addEventListener('change',()=>{policy=length.value;});
      const others=host.project.clips.filter(c=>c.id!==source.id);
      const keys=Object.keys(source.transformKeys??{}).filter(k=>source.transformKeys[k]?.length&&PROPS[k]);
      body.replaceChildren(node('p',null,host.text('원본: ','Source: ')+host.label(source)),
        checks(host.text('화면 효과','Video effects'),(source.effects??[]).map((f,i)=>[i,`${i+1}. ${host.text(...labels.get(f.type)??[f.type,f.type])}`]),chosen.effects),
        checks(host.text('소리 효과','Audio effects'),Object.keys(UNITS).filter(u=>source.audioFX?.[u]?.enabled).map(u=>[u,host.text(...UNITS[u])]),chosen.units),
        checks(host.text('키프레임','Keyframes'),[...keys.map(k=>[k,host.text(...PROPS[k])]),...(source.motionKeys?.length?[['motion',host.text('위치','Position')]]:[])],chosen.keys),
        field(host.text('붙여 넣을 위치','Paste to'),where),field(host.text('방법','Mode'),how),field(host.text('길이가 다를 때 키프레임','Keyframes when lengths differ'),length),
        ...(scope==='clip'?[checks(host.text('대상 클립','Target clips'),others.map(c=>[c.id,host.label(c)]),targets)]:[node('p','ceiHint',host.text('클립이 아닌 위치에는 키프레임을 복사할 수 없어요.','Keyframes can only be copied to clips.'))]),
        actions(button(host.text('복사','Copy'),()=>{if(copy(source.id))box.close();},{primary:true})));
    }});
    function copy(id){
      const source=host.project.clips.find(c=>c.id===id);
      if(!source)return false;
      const effects=[...chosen.effects].sort((a,b)=>a-b),units=[...chosen.units],motion=chosen.keys.has('motion'),transform=[...chosen.keys].filter(k=>k!=='motion');
      if(scope!=='clip'){
        if(transform.length||motion){host.notify(host.text('소스, 트랙, 마스터에는 키프레임을 넣을 수 없어요. 키프레임 선택을 해제하세요.','Sources, tracks and the master cannot carry keyframes. Clear the keyframe boxes.'),true);return false;}
        const target=Scopes.targetOf(scope),old=mode==='replace'?[]:Scopes.stackOf(host.project,scope,target.id)?.effects??[];
        if(!effects.length&&!units.length){host.notify(host.text('복사할 항목을 고르세요.','Choose what to copy.'),true);return false;}
        const patch={};
        if(effects.length)patch.effects=[...old,...effects.map(i=>host.clone(source.effects[i]))];
        if(units.length)patch.audioFX=window.CutStudioAudioFX.normalize({...Scopes.stackOf(host.project,scope,target.id)?.audioFX,...Object.fromEntries(units.map(u=>[u,host.clone(source.audioFX[u])]))});
        return Scopes.edit(target,patch,['효과 복사','Copy effects']);
      }
      const rows=host.project.clips.filter(c=>targets.has(c.id)&&c.id!==id).map(clip=>({clip,name:host.label(clip),locked:host.clipLocked(clip)||!!host.groupOf(clip),sound:clip.kind!=='image'&&clip.kind!=='text'&&host.sourceOf(clip)?.hasAudio!==false}));
      const result=plan(source,rows,{effects,units,transform,motion,mode,policy});
      const special=!result.reason&&rows.find(({clip})=>clip.frei0rStillInvert||clip.frei0rVideoInvert||clip.speedCurve||clip.frameInterpolation||clip.maskSourceSpan||clip.stabilization);
      const reason=result.reason??(special?[`'${special.name}': 특수 처리 클립에는 한꺼번에 복사할 수 없어요. 그 클립을 빼고 다시 시도하세요.`,`'${special.name}': this clip has special processing. Leave it out and try again.`]:null);
      if(reason){host.notify(host.text(...reason),true);return false;}
      host.mutate(()=>{for(const {id:to,patch} of result.patches)Object.assign(host.project.clips.find(c=>c.id===to),patch);},['효과 복사','Copy effects']);
      host.notify(host.text(`클립 ${result.patches.length}개에 복사했어요.`,`Copied to ${result.patches.length} clips.`));return true;
    }
    F.command({id:'effect-copy',ko:'효과 골라 복사',en:'Copy selected effects',group:'effects',keywords:'효과 복사 붙여넣기 키프레임 paste attributes copy',enabled:()=>!!host.selected,run(){
      const clip=host.project.clips.find(c=>c.id===host.selected);if(!clip)return;
      sourceId=clip.id;chosen={effects:new Set((clip.effects??[]).keys()),units:new Set(),keys:new Set()};
      targets=new Set([...host.selectedIds()].filter(id=>id!==clip.id));box.open();
    }});
  });
})();
