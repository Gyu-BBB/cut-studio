// Effect stacks of a source, a track and the whole programme: editing, preview and inspector panel.
// Data: project.binEffects {assetId: stack}, track.trackEffects, project.masterEffects.
// A stack is {enabled?, effects?, audioFX?}. Order: source, clip, track, master.
(() => {
  'use strict';
  const MAX=8,SCOPES=['clip','source','track','master'];
  const NAMES={clip:['클립','Clip'],source:['소스','Source'],track:['트랙','Track'],master:['마스터','Master']};
  const overlaps=(a,b)=>a.start<b.start+b.duration-1e-6&&b.start<a.start+a.duration-1e-6;

  /** Same layers as track_layers.group: clips with a blend mode meet the lower tracks after the track stack. */
  function layerGroups(clips){
    const layers=[];
    for(const clip of clips){
      const mode=clip.blendMode||'normal';let home=null;
      for(let i=layers.length-1;i>=0;i--){
        const busy=layers[i].clips.some(other=>overlaps(clip,other));
        if(layers[i].mode===mode&&(mode==='normal'||!busy))home=layers[i];
        if(busy)break;
      }
      if(!home){home={mode,clips:[]};layers.push(home);}
      home.clips.push(clip);
    }
    return layers;
  }
  function stackOf(project,scope,id){
    if(scope==='master')return project.masterEffects??null;
    if(scope==='source')return project.binEffects?.[id]??null;
    if(scope==='track')return project.tracks.find(t=>t.id===id)?.trackEffects??null;
    const clip=project.clips.find(c=>c.id===id);
    return clip?{effects:clip.effects,audioFX:clip.audioFX}:null;
  }
  /** Drops empty members. An empty stack becomes null, so an unused scope leaves no data. */
  function cleaned(stack){
    const next={...stack};
    if(!next.effects?.length)delete next.effects;
    if(next.audioFX==null)delete next.audioFX;
    if(next.enabled!==false)delete next.enabled;
    return Object.keys(next).some(k=>k!=='enabled')?next:null;
  }
  function store(project,scope,id,stack){
    if(scope==='master'){if(stack)project.masterEffects=stack;else delete project.masterEffects;return;}
    if(scope==='track'){const track=project.tracks.find(t=>t.id===id);if(stack)track.trackEffects=stack;else delete track.trackEffects;return;}
    const all={...project.binEffects};
    if(stack)all[id]=stack;else delete all[id];
    if(Object.keys(all).length)project.binEffects=all;else delete project.binEffects;
  }
  /** Hands everything that is stored about a source to its replacement, or drops it when `to` is null. */
  function moveSource(project,from,to){
    const stack=project.binEffects?.[from];
    if(stack){
      store(project,'source',from,null);
      if(to&&!project.binEffects?.[to])store(project,'source',to,stack);
    }
    for(const table of [project.binMetadata?.items,project.sourceMarkers])if(table&&Object.hasOwn(table,from)){
      if(to)table[to]??=table[from];
      delete table[from];
    }
    for(const key of ['binSubclips','trackPaths'])if(project[key])
      project[key]=project[key].flatMap(row=>row.assetId!==from?[row]:to?[{...row,assetId:to}]:[]);
    for(const key of ['binSubclips','trackPaths','sourceMarkers'])if(project[key]&&!Object.keys(project[key]).length)delete project[key];
  }
  const members=(project,scope,id)=>{
    if(scope==='track'){const t=project.tracks.find(x=>x.id===id);return {picture:t?.type==='visual',sound:!!t};}
    if(scope==='source'){const a=project.assets.find(x=>x.id===id);return {picture:!!a&&a.type!=='audio',sound:!!a&&a.type!=='image'};}
    if(scope==='clip'){const c=project.clips.find(x=>x.id===id);return {picture:!!c&&['image','video'].includes(c.kind),sound:!!c&&['audio','video'].includes(c.kind)};}
    return {picture:true,sound:true};
  };
  /** Why a stack cannot be placed on this target: [Korean, English] or null. */
  function refusal(project,scope,id,stack){
    const track=scope==='track'?project.tracks.find(t=>t.id===id):null;
    if(scope==='track'&&!track||scope==='source'&&!project.assets.some(a=>a.id===id)||scope==='clip'&&!project.clips.some(c=>c.id===id))
      return ['효과를 넣을 대상을 먼저 고르세요.','Choose a target for the effect first.'];
    if(track?.role)return ['자막 트랙에는 트랙 효과를 넣을 수 없어요.','A caption track cannot carry track effects.'];
    const can=members(project,scope,id),effects=stack?.effects??[];
    if(effects.length&&!can.picture)return ['소리만 있는 대상에는 화면 효과를 넣을 수 없어요.','This target has sound only.'];
    if(stack?.audioFX&&!can.sound)return ['소리가 없는 대상에는 소리 효과를 넣을 수 없어요.','This target has no sound.'];
    if(effects.length>MAX)return [`효과는 ${MAX}개까지 넣을 수 있어요.`,`Up to ${MAX} effects are possible.`];
    if(scope==='source'&&effects.some(f=>f.type==='centeredVignette'||f.type==='noiseGrain'&&f.grainAnimate===true))
      return ['비네팅과 움직이는 그레인은 소스 효과로 쓸 수 없어요.','Vignette and animated grain cannot be source effects.'];
    return null;
  }
  /** Reasons why a stack is not seen or heard now, as [Korean, English] pairs. */
  function warnings(project,scope,id){
    const stack=stackOf(project,scope,id),rows=[],sound=!!stack?.audioFX,solo=project.tracks.some(t=>t.audioSolo===true);
    if(!stack||!stack.effects?.length&&!sound)return rows;
    const silent=t=>!t||t.muted||solo&&t.audioSolo!==true;
    if(stack.enabled===false)rows.push(['이 단계가 꺼져 있어서 효과가 적용되지 않아요.','This stage is off, so its effects are not applied.']);
    const off=(stack.effects??[]).filter(f=>f.enabled===false).length;
    if(off)rows.push([`꺼진 효과가 ${off}개 있어요.`,`${off} effects are off.`]);
    const track=scope==='track'?project.tracks.find(t=>t.id===id):null;
    if(track?.muted)rows.push(['트랙이 꺼져 있어서 효과가 보이거나 들리지 않아요.','The track is muted, so its effects are not seen or heard.']);
    else if(track&&sound&&silent(track))rows.push(['다른 트랙이 솔로라서 이 트랙의 소리 효과가 들리지 않아요.','Another track is soloed, so this sound effect is not heard.']);
    if(track&&project.clips.some(c=>c.trackMatte?.track===id))rows.push(['매트로만 쓰는 트랙이라 화면 효과가 보이지 않아요.','This track is only a matte, so its picture effects are not seen.']);
    if(scope==='source'){
      const used=project.clips.filter(c=>c.assetId===id).map(c=>project.tracks.find(t=>t.id===c.trackId));
      if(!used.some(t=>t&&!t.muted))rows.push(['이 소스를 쓰는 켜진 클립이 타임라인에 없어요.','No active clip on the timeline uses this source.']);
      else if(sound&&used.every(silent))rows.push(['이 소스를 쓰는 트랙이 모두 들리지 않아요.','Every track that uses this source is silent.']);
    }
    if(scope==='master'&&sound&&project.tracks.every(silent))rows.push(['들리는 트랙이 없어서 마스터 소리 효과가 들리지 않아요.','No track is audible, so the master sound effects are not heard.']);
    return rows;
  }
  /** A project value with at most five decimals, as the project format expects. */
  const rounded=value=>Array.isArray(value)?value.map(rounded):value&&typeof value==='object'?Object.fromEntries(Object.entries(value).map(([k,v])=>[k,rounded(v)])):
    typeof value==='number'?Math.round(value*1e5)/1e5:value;
  const pure={MAX,SCOPES,NAMES,layerGroups,stackOf,cleaned,store,moveSource,members,refusal,warnings,rounded};
  if(typeof module==='object'&&module.exports){module.exports=pure;return;}

  const F=window.CutStudioFeatures;
  F.declareRootField('binEffects');F.declareRootField('masterEffects');
  F.register('effect-scopes',host=>{
    const Fx=window.CutStudioFx,Bypass=window.CutStudioPreviewBypass;
    let scope='clip',warned=false;

    // -- Editing ----------------------------------------------------------------
    /** Replaces members of one stack in one undo step. Returns false, with a message, when nothing changed. */
    function edit(target,patch,label=['효과 변경','Change effects']){
      const {project}=host;
      if(target.scope==='clip'){
        const before=project.clips.find(c=>c.id===target.id),reason=refusal(project,'clip',target.id,patch);
        if(reason||host.clipLocked(before)){host.notify(reason?host.text(...reason):host.text('잠긴 트랙의 클립은 바꿀 수 없어요.','Clips on a locked track cannot be changed.'),true);return false;}
        const revision=host.revision;host.updateClip(target.id,rounded(patch));return host.revision!==revision;
      }
      const next=cleaned(rounded({...stackOf(project,target.scope,target.id),...patch}));
      const reason=refusal(project,target.scope,target.id,next);
      if(reason){host.notify(host.text(...reason),true);return false;}
      if(target.scope==='track'&&host.trackLocked(target.id)){host.notify(host.text('잠긴 트랙이에요. 잠금을 풀고 다시 시도하세요.','The track is locked. Unlock it first.'),true);return false;}
      host.mutate(()=>store(host.project,target.scope,target.id,next),label);
      return true;
    }
    /** Adds video effects and turns on audio units. The same call serves buttons, keys, drops and copies. */
    function add(target,{effects=[],audioFX=null},label=['효과 추가','Add effect']){
      const stack=stackOf(host.project,target.scope,target.id)??{},patch={};
      if(effects.length)patch.effects=[...(stack.effects??[]),...host.clone(effects)];
      if(audioFX)patch.audioFX=window.CutStudioAudioFX.normalize({...stack.audioFX,...host.clone(audioFX)});
      return edit(target,patch,label);
    }
    window.CutStudioEffectScopes=Object.freeze({...pure,edit,add,targetOf,show(next){scope=next;host.renderInspector();}});

    /** The object a scope means now: the selected clip, its source, its track or the active track. */
    function targetOf(name){
      const clip=host.project.clips.find(c=>c.id===host.selected);
      if(name==='clip')return {scope:name,id:clip?.id??null};
      if(name==='source')return {scope:name,id:clip?.assetId??host.sourceSession?.asset?.id??null};
      if(name==='track')return {scope:name,id:clip?.trackId??host.activeTrack??null};
      return {scope:'master',id:null};
    }

    // -- Picture ----------------------------------------------------------------
    let draft=null;               // {scope, id, index, nodes}: curve shown while a node is being moved
    const about=(note,name,id)=>note?.scope===name&&(note.id??null)===(id??null);
    const shown=(name,id,stack,snap)=>{
      if(!stack||stack.enabled===false||!stack.effects?.length)return [];
      let {effects}=stack;
      if(!snap&&about(draft,name,id))effects=effects.map((f,i)=>i===draft.index&&f.type==='toneCurves'?{...f,nodes:draft.nodes}:f);
      if(about(snap?.upTo,name,id))effects=effects.slice(0,snap.upTo.index);
      effects=Bypass.keep(name,id,effects,snap).filter(f=>Fx.effective(f));
      // Half of a mask pair is ignored, as in a clip. Otherwise it would meet the other half in the next stack.
      const {ignored}=window.CutStudioKeyEffects?.pairing(effects)??{ignored:[]};
      return ignored.length?effects.filter((_,i)=>!ignored.includes(i)):effects;
    };
    const surface=()=>{const c=document.createElement('canvas');return {canvas:c,ctx:c.getContext('2d')};};
    const layer=surface(),scratch=surface();
    function sized(target,width,height){
      if(target.canvas.width!==width||target.canvas.height!==height){target.canvas.width=width;target.canvas.height=height;}
      else{target.ctx.setTransform(1,0,0,1,0,0);target.ctx.clearRect(0,0,width,height);}
      return target;
    }
    /** The filtered picture, or null when this browser cannot draw it. */
    function filtered(media,width,height,scale,effects,time,snap){
      const limit=snap?Math.max(width,height):Math.min(1920,Math.max(width,height));
      const out=Fx.apply(media,width,height,scale,effects,scale,Math.round(time*host.project.fps),{fps:host.project.fps,limit,full:true});
      if(out!==media)return out;
      if(snap)snap.incomplete=true;
      else if(!warned){warned=true;host.notify(host.text('미리보기에서 소스, 트랙 또는 마스터 효과를 그리지 못했어요. 내보낸 결과에는 들어가요.','The preview could not draw a source, track or master effect. The export contains it.'),true);}
      return null;
    }
    const hides=effects=>effects.some(f=>f.type==='privacyMosaic');

    F.addFilter('sourcePicture',(media,clip,{snap,time,width,height,scale})=>{
      const effects=shown('source',clip.assetId,host.project.binEffects?.[clip.assetId],snap);
      if(!effects.length)return media;
      const out=filtered(media,width,height,scale,effects,time-clip.start,snap);
      if(!out)return hides(effects)?null:media;
      // The filter canvas is reused by the effects of the clip, so keep a copy.
      const copy=sized(scratch,out.width,out.height);copy.ctx.drawImage(out,0,0);return copy.canvas;
    });

    F.addFilter('trackLayers',(value,{draw,canvas,time,snap,view,scale=1})=>{
      const rules=new Map();
      for(const track of host.project.tracks){
        const effects=shown('track',track.id,track.trackEffects,snap);
        if(effects.length)rules.set(track.id,{effects,groups:layerGroups(host.project.clips.filter(c=>c.trackId===track.id&&c.kind!=='audio'))});
      }
      if(!view.some(c=>rules.has(c.trackId)))return value;
      const {width,height}=canvas;let current=null;
      function finish(){
        if(!current)return;
        const {effects,group}=current;current=null;
        const out=filtered(layer.canvas,width,height,host.project.width/width,effects,time,snap);
        if(!out&&hides(effects))return;
        // The layer has the pixels of the monitor canvas, which may be smaller than the project.
        draw.save();draw.setTransform(1,0,0,1,0,0);if(group.mode!=='normal')draw.globalCompositeOperation=group.mode;
        draw.drawImage(out??layer.canvas,0,0,width,height);draw.restore();
      }
      return {finish,target(clip){
        const rule=rules.get(clip.trackId),group=rule?.groups.find(g=>g.clips.includes(clip));
        if(current&&current.group===group)return layer.ctx;
        finish();
        if(!group)return null;
        current={effects:rule.effects,group};
        const {ctx}=sized(layer,width,height);
        // Clips are drawn in project pixels, also on a reduced monitor canvas.
        if(scale!==1)ctx.setTransform(scale,0,0,height/host.project.height,0,0);
        return ctx;
      }};
    });

    F.on('composited',({draw,canvas,time,snap})=>{
      if(snap?.trackId)return;
      const effects=shown('master',null,host.project.masterEffects,snap);
      if(!effects.length)return;
      const {width,height}=canvas,out=filtered(canvas,width,height,host.project.width/width,effects,time,snap);
      if(!out&&!hides(effects))return;
      const copy=out?sized(scratch,out.width,out.height):null;copy?.ctx.drawImage(out,0,0);
      draw.save();draw.setTransform(1,0,0,1,0,0);draw.globalAlpha=1;draw.globalCompositeOperation='source-over';
      if(snap?.transparent)draw.clearRect(0,0,width,height);else{draw.fillStyle='#000';draw.fillRect(0,0,width,height);}
      if(copy)draw.drawImage(copy.canvas,0,0,width,height);
      draw.restore();
    },500);

    // -- Sound ------------------------------------------------------------------
    const heard=(name,id,stack)=>Bypass.sound(name,id,stack?.enabled===false?null:stack?.audioFX);
    F.addFilter('sourceAudio',(value,clip)=>heard('source',clip.assetId,host.project.binEffects?.[clip.assetId])??value);
    F.on('frame',()=>{
      if(!host.audioContext)return;
      for(const [id,bus] of host.audioBuses()){
        const track=host.project.tracks.find(t=>t.id===id);
        window.CutStudioAudioFX?.apply(host.audioContext,bus,id==null?heard('master',null,host.project.masterEffects):heard('track',id,track?.trackEffects));
      }
    });

    // -- Colour tools: curve, matrix, selection and balance editors, as in the effect list of a clip ----
    /** The picture that reaches effect `index` of a stack at the playhead, as reduced RGBA pixels. */
    function pictureOf(target,index){
      const {project,playhead:time}=host,small=surface(),wait=host.text('화면을 아직 읽는 중이에요. 잠시 뒤 다시 누르세요.','The picture is still loading. Try again in a moment.');
      const players={get(id){const c=project.clips.find(x=>x.id===id);return c&&c.kind!=='text'?host.sourceMedia(c):null;}};
      small.canvas.width=256;small.canvas.height=Math.max(2,Math.round(256*project.height/project.width));
      if(target.scope!=='source'){
        if(!host.composite(small.ctx,time,players,{upTo:{...target,index},...(target.scope==='track'?{trackId:target.id}:{})}))return {error:wait};
      }else{
        const clip=project.clips.find(c=>c.assetId===target.id&&c.kind!=='audio'&&time>=c.start-1e-6&&time<c.start+c.duration-1e-6);
        if(!clip)return {error:host.text('재생 헤드를 이 소스를 쓰는 클립 위로 옮긴 뒤 다시 누르세요.','Move the playhead onto a clip of this source and try again.')};
        const media=players.get(clip.id),width=media?.naturalWidth||media?.videoWidth,height=media?.naturalHeight||media?.videoHeight;
        if(!width||media.seeking||media instanceof HTMLVideoElement&&media.readyState<2)return {error:wait};
        const earlier=stackOf(project,'source',target.id).effects.slice(0,index).filter(f=>Fx.effective(f));
        const out=earlier.length?filtered(media,width,height,Math.min(project.width/width,project.height/height)*clip.scale,earlier,time-clip.start,{}):media;
        if(!out)return {error:wait};
        small.ctx.drawImage(out,0,0,small.canvas.width,small.canvas.height);
      }
      return {data:small.ctx.getImageData(0,0,small.canvas.width,small.canvas.height).data};
    }
    function colorTools(root,target,effects){
      window.CutStudioColorTools?.enhance(root,effects,{id:target.scope+':'+(target.id??''),picture:index=>pictureOf(target,index),
        preview(index,nodes){draft=nodes&&{...target,index,nodes};host.redraw();},
        write(index,change,label){
          const now=stackOf(host.project,target.scope,target.id)?.effects;
          return now?.[index]?.type===effects[index].type&&edit(target,{effects:now.map((f,i)=>i===index?change(f):f)},label);
        }});
    }

    // -- Panel ------------------------------------------------------------------
    const {node,button,field,input,actions}=F.ui;
    F.ui.style('effect-scopes-style','.fx-scopes{margin-top:12px;padding-top:10px;border-top:1px solid var(--line)}.fx-scope-tabs{display:flex;gap:4px;flex-wrap:wrap}.fx-scope-tabs [aria-pressed=true]{outline:2px solid var(--accent)}.fx-scopes .fx-warning{color:#f3c56b;font-size:11px}.fx-scopes .is-inline{display:flex;gap:5px;align-items:center}');
    const title=target=>{
      const {project}=host;
      if(target.scope==='master')return host.text('전체 결과','Whole programme');
      if(!target.id)return host.text('선택한 대상이 없어요','Nothing selected');
      if(target.scope==='source')return project.assets.find(a=>a.id===target.id)?.name??'';
      if(target.scope==='track')return project.tracks.find(t=>t.id===target.id)?.name??'';
      return host.label(project.clips.find(c=>c.id===target.id));
    };
    function bypassRow(target,stack){
      const row=actions();
      const make=(text,type,nth)=>{
        const b=button(text,()=>{Bypass.toggle(target.scope,target.id,type,nth);b.setAttribute('aria-pressed',String(Bypass.isOff(target.scope,target.id,type,nth)));});
        b.setAttribute('aria-pressed',String(Bypass.isOff(target.scope,target.id,type,nth)));row.append(b);
      };
      make(host.text('미리보기에서 이 단계 우회','Bypass this stage in the preview'));
      const seen={},names=new Map(Fx.catalog().map(x=>[x.type,x.labels]));
      for(const fx of stack?.effects??[]){
        const nth=seen[fx.type]??0;seen[fx.type]=nth+1;
        make(host.text('우회: ','Bypass: ')+host.text(...names.get(fx.type)??[fx.type,fx.type]),fx.type,nth);
      }
      return row;
    }
    // The list of the previous turn goes first: other modules look for the effect rows of the clip.
    F.on('inspector',({root})=>{root.querySelector('#fx-scopes')?.remove();draft=null;},1);
    F.on('inspector',({root})=>{
      const target=targetOf(scope),stack=stackOf(host.project,scope,target.id),panel=node('section','fx-scopes');panel.id='fx-scopes';
      const heading=node('h3',null,host.text('효과 적용 위치','Effect scope')),tabs=node('div','fx-scope-tabs');
      tabs.setAttribute('role','group');tabs.setAttribute('aria-label',heading.textContent);
      for(const name of SCOPES){
        const b=button(host.text(...NAMES[name]),()=>{scope=name;host.renderInspector();host.$('inspector')?.querySelector(`[data-fx-scope="${name}"]`)?.focus();});
        b.dataset.fxScope=name;b.setAttribute('aria-pressed',String(name===scope));tabs.append(b);
      }
      panel.append(heading,tabs,node('p','ceiHint',host.text('처리 순서: 소스 → 클립 → 트랙 → 마스터. 지금 대상: ','Order: source, clip, track, master. Target: ')+title(target)));
      if(scope==='clip'){
        panel.append(node('p','ceiHint',host.text('클립 효과는 위의 효과 목록에서 바꿔요.','Edit clip effects in the effect list above.')));
        if(target.id)panel.append(bypassRow(target,stack));
      }else if(target.id||scope==='master'){
        const enabled=input('checkbox',stack?.enabled!==false);enabled.disabled=!stack;
        enabled.addEventListener('change',()=>{if(!edit(target,{enabled:enabled.checked},['효과 단계 켜기/끄기','Toggle effect stage']))host.renderInspector();});
        panel.append(field(host.text('이 단계 사용','Use this stage'),enabled,{inline:true}));
        for(const row of warnings(host.project,scope,target.id)){const p=node('p','fx-warning','⚠ '+host.text(...row));p.setAttribute('role','note');panel.append(p);}
        const can=members(host.project,scope,target.id),update=(id,patch)=>{if(!edit(target,patch))host.renderInspector();};
        // The vignette of a clip has narrow limits because it is copied from other editors. A finished layer has none.
        const asset={type:'image',name:'layer.png',sourceColor:{}},view={id:target.id??'master',kind:'image',effects:stack?.effects??[],audioFX:stack?.audioFX};
        if(can.picture)Fx.render(panel,view,update,host.project.fps,scope==='source'?null:asset,null,'scope-fx');
        if(can.picture&&stack?.effects?.length)colorTools(panel,target,stack.effects);
        if(can.sound)window.CutStudioAudioFX?.mount(panel,update)?.render(view,false);
        panel.append(bypassRow(target,stack));
      }
      root.append(panel);
    },900);
    F.on('loaded',()=>{warned=false;});
    for(const name of SCOPES)F.command({id:'effect-scope-'+name,ko:`효과 위치: ${NAMES[name][0]}`,en:`Effect scope: ${NAMES[name][1]}`,group:'effects',keywords:'효과 범위 스택 effect scope stack',run:()=>{scope=name;host.renderInspector();}});
  });
})();
