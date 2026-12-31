// Docked source monitor beside the program monitor: its own player, timecode, In/Out, zoom
// and keyboard focus, so a source can be marked while the timeline stays editable.
// Insert and overwrite use the same planner as the source dialog (range-edit.js).
(() => {
  'use strict';
  const clamp=(n,a,b)=>Math.min(b,Math.max(a,n));
  // Positions run from 0 to `total`; Out is exclusive, exactly like the source dialog.
  const totalFrames=(asset,fps)=>asset.type==='image'?0:Math.max(0,Math.floor(asset.duration*fps+1e-6));
  function mark(marks,part,frame,total){
    const next={in:marks.in,out:marks.out,[part]:clamp(Math.round(frame),0,total)};
    if(next.out>next.in)return next;
    return part==='in'?{in:Math.min(next.in,Math.max(0,total-1)),out:total}:{in:0,out:Math.max(1,next.out)};
  }
  // What a key does while the source monitor owns the keyboard. `routed` is the action of the
  // user's own shortcut table. null lets the key through; 'blocked' stops timeline edits.
  const ROUTED=Object.freeze({play:'toggle',previous:'back',next:'forward',reverse:'reverse',forward:'faster',stop:'pause',split:'blocked',remove:'blocked'});
  const PLAIN=Object.freeze({KeyI:'markIn',KeyO:'markOut',Home:'start',End:'end',Comma:'insert',Period:'overwrite'});
  const SHIFTED=Object.freeze({ArrowLeft:'back10',ArrowRight:'forward10',KeyI:'goIn',KeyO:'goOut'});
  function keyAction(ev,routed=null){
    if(ev.metaKey||ev.ctrlKey||ev.altKey||ev.isComposing)return null;
    if(ev.shiftKey)return SHIFTED[ev.code]??null;
    return ROUTED[routed]??PLAIN[ev.code]??null;
  }
  // In and Out for the program monitor, unless the user or another feature owns the key.
  function programAction(ev,routed=null,taken=[]){
    if(ev.metaKey||ev.ctrlKey||ev.altKey||ev.shiftKey||ev.isComposing||ev.repeat||routed)return null;
    const key={KeyI:'I',KeyO:'O'}[ev.code];
    return key&&!taken.includes(key)?key==='I'?'range-in':'range-out':null;
  }
  // The clip a source range becomes, in whole sequence frames.
  function sourceRange(asset,marks,fps){
    const total=totalFrames(asset,fps);
    if(asset.type==='image')return {source:0,length:Math.round(4*fps)};
    if(!Number.isInteger(marks.in)||!Number.isInteger(marks.out)||marks.in<0||marks.out>total||marks.out<=marks.in)return null;
    return {source:marks.in,length:marks.out-marks.in};
  }
  const api=Object.freeze({totalFrames,mark,keyAction,programAction,sourceRange});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  const F=window.CutStudioFeatures,STORE='cutStudioSourceDock';
  F.register('source-monitor',host=>{
    const {node,button,select,input,style}=F.ui,text=host.text,view=window.CutStudioMonitorView;
    const panel=document.querySelector('.viewer-panel'),timeline=document.querySelector('.timeline-panel');
    let saved={};try{saved=JSON.parse(localStorage.getItem(STORE))??{};}catch{}
    const keep=patch=>{saved={...saved,...patch};try{localStorage.setItem(STORE,JSON.stringify(saved));}catch{}};
    const memory=new Map(),chosen={};
    let current=null,last=null,owner='program',gang=null,following=false,frameRequest=0,shuttle=0,clock=0,listed='',targeted='',statusCopy=null,byPointer=false;

    style('source-monitor',`
.viewer-panel{position:relative}
.viewer-panel[data-source-dock]{padding-left:var(--source-dock-width,50%)}
.viewer-panel:fullscreen{padding-left:0}
.viewer-panel:fullscreen>.source-dock{display:none}
.source-dock{position:absolute;left:0;top:0;bottom:0;width:var(--source-dock-width,50%);display:flex;flex-direction:column;min-width:0;min-height:0;background:#111216;border-right:1px solid #30323a;overflow:hidden}
.source-dock[hidden]{display:none!important}
.source-dock:fullscreen{width:100%;height:100%}
.source-dock>.panel-head{background:#1a1c22;gap:6px;min-width:0}
.source-dock>.panel-head select{flex:1;min-width:0;max-width:none;height:25px;font-size:11px;color:var(--text);background:#242731;border:1px solid #363a44;border-radius:4px}
.source-dock>.panel-head button{min-height:24px;padding:2px 7px;font-size:11px}
.monitor-owner{flex:none;font-size:10px;padding:2px 6px;border-radius:4px;border:1px solid #4b4f5e;color:var(--muted)}
.monitor-owner[data-on=true]{background:#c4b4ff;color:#151024;border-color:#efe6ff;font-weight:700}
.source-dock-stage{flex:1;min-height:0;min-width:0;position:relative;display:flex;align-items:center;justify-content:center;padding:13px;overflow:hidden;background:radial-gradient(ellipse at 50% 52%,#22232b,#101116 66%)}
.source-dock-stage:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
.source-dock-picture{flex:none;box-shadow:0 8px 32px #0007}
.source-dock-picture :is(video,img){display:block;width:100%;height:100%;object-fit:contain}
.source-dock-empty{color:var(--muted);text-align:center;line-height:1.5;max-width:30em}
.source-dock-ruler{flex:none;position:relative;height:24px;margin:0 10px}
.source-dock-ruler input{position:absolute;inset:0;width:100%;height:100%;margin:0;accent-color:var(--accent);background:transparent}
.source-dock-band{position:absolute;top:3px;height:4px;background:#ffd47f;border-radius:2px;pointer-events:none}
.source-dock .transport{display:flex;justify-content:center;flex-wrap:wrap;height:auto;min-height:36px;gap:5px;padding:3px 8px}
.source-dock .transport output{color:#ffd9a0}
.source-dock .transport output:first-child{font-weight:700}
.source-dock .transport button{min-height:25px;padding:2px 8px;font-size:11px}
.source-dock-edit{display:flex;flex-wrap:wrap;align-items:center;gap:5px;padding:5px 8px;border-top:1px solid #2c2f37;background:#181a21}
.source-dock-edit button{min-height:25px;padding:2px 8px;font-size:11px}
.source-dock-edit select{height:25px;max-width:130px;font-size:11px;color:var(--text);background:#242731;border:1px solid #363a44;border-radius:4px}
.source-dock-edit label{display:flex;align-items:center;gap:4px;font-size:10px;color:var(--muted)}
.source-dock-status{margin:0;padding:0 8px 5px;min-height:18px;font-size:10px;line-height:1.35;color:#cfc6ff;background:#181a21}
.source-dock-status[data-state=error]{color:#ffbcae}
.source-dock :is(button,select,input,[role=separator]):focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.source-dock-grip{position:absolute;top:0;bottom:0;left:calc(var(--source-dock-width,50%) - 4px);width:8px;z-index:4;cursor:col-resize;touch-action:none}
.source-dock-grip:hover,.source-dock-grip:focus-visible{background:#c5afff80}
`);
    const dock=node('section','source-dock');dock.id='source-dock';dock.hidden=true;
    const head=node('header','panel-head'),title=node('h2'),sources=select([],null),badge=node('span','monitor-owner');
    title.id='source-dock-title';dock.setAttribute('aria-labelledby',title.id);
    const details=button('',()=>openDetails()),shut=button('×',()=>show(false));
    head.append(title,sources,badge,details,shut);
    const stage=node('div','source-dock-stage'),picture=node('div','source-dock-picture'),empty=node('p','source-dock-empty');
    stage.tabIndex=-1;stage.append(empty,picture);
    const ruler=node('div','source-dock-ruler'),scrub=input('range',0,{min:0,max:1,step:1}),band=node('div','source-dock-band');
    band.setAttribute('aria-hidden','true');ruler.append(band,scrub);
    const time=node('output'),length=node('output'),controls=node('div','transport');
    const transport={start:button('⏮',()=>act('start')),back:button('◀|',()=>act('back')),toggle:button('▶',()=>act('toggle')),forward:button('|▶',()=>act('forward')),end:button('⏭',()=>act('end'))};
    controls.append(time,...Object.values(transport),length);
    const edit=node('div','source-dock-edit'),target=select([],null),targetLabel=node('label'),targetName=node('span');
    const marks={markIn:button('I',()=>act('markIn')),markOut:button('O',()=>act('markOut')),clear:button('',()=>act('clear'))};
    const insert=button('',()=>act('insert'),{primary:true}),overwrite=button('',()=>act('overwrite'));
    const gangBox=input('checkbox',false),gangLabel=F.ui.field('',gangBox,{inline:true});
    targetLabel.append(targetName,target);
    const status=node('p','source-dock-status');status.setAttribute('role','status');
    const viewBar=node('div','monitor-bar');viewBar.setAttribute('role','group');
    edit.append(...Object.values(marks),targetLabel,insert,overwrite,gangLabel);
    dock.append(head,stage,ruler,controls,viewBar,edit,status);
    const grip=node('div','source-dock-grip');grip.tabIndex=0;grip.setAttribute('role','separator');grip.setAttribute('aria-orientation','vertical');grip.hidden=true;
    panel.append(dock,grip);
    const programBadge=node('span','monitor-owner'),openButton=button('',()=>show(dock.hidden));
    openButton.id='source-dock-open';openButton.setAttribute('aria-controls','source-dock');
    panel.querySelector('.panel-head').append(openButton,programBadge);

    const viewport=view.createViewport({stage,node:picture,size:()=>current?.asset.width?{width:current.asset.width,height:current.asset.height}:null});
    const zoom=view.createControls({viewport,panel:dock,ui:F.ui,text,notify:host.notify,ko:'소스 모니터',en:'Source monitor'});
    const path=node('span','preview-state');
    viewBar.append(...zoom.nodes,path);
    const media=()=>current?.el instanceof HTMLMediaElement?current.el:null;
    const fps=()=>host.project.fps;
    function say(ko,en,error=false){statusCopy=ko?[ko,en]:null;status.textContent=ko?text(ko,en):'';status.dataset.state=error?'error':'normal';}

    function setOwner(next){
      if(dock.hidden)next='program';
      const changed=owner!==next;owner=next;
      for(const [n,on] of [[badge,next==='source'],[programBadge,next==='program']]){n.dataset.on=String(on);n.textContent=on?text('키보드 사용 중','Has keyboard'):text('키보드 꺼짐','No keyboard');}
      programBadge.hidden=dock.hidden;
      if(changed)F.emit('monitorFocus',{monitor:next});
    }
    function drawPosition(){
      const total=current?.total??0,at=current?.frame??0,m=current?.marks??{in:0,out:0};
      if(Number(scrub.max)!==Math.max(1,total))scrub.max=Math.max(1,total);
      if(scrub.valueAsNumber!==at)scrub.value=at;
      time.textContent=host.timecode(at/fps());
      scrub.setAttribute('aria-valuetext',time.textContent);
      band.style.left=total?m.in/total*100+'%':'0';band.style.width=total?(m.out-m.in)/total*100+'%':'0';
      length.textContent=total?`[${host.timecode(m.in/fps())} – ${host.timecode(m.out/fps())}) ${m.out-m.in}f`:'';
      const playing=shuttle!==0;
      transport.toggle.textContent=playing?'❚❚':'▶';transport.toggle.setAttribute('aria-pressed',String(playing));
    }
    // Only the newest seek counts: positions asked for while the player is busy replace each other.
    function seek(){
      const el=media();if(!el||!Number.isFinite(el.duration))return;
      if(el.seeking){current.pending=true;return;}
      current.pending=false;
      el.currentTime=clamp((current.frame+.5)/fps(),0,Math.max(0,el.duration-.001));
    }
    function goTo(frame,{lead=true}={}){
      if(!current)return;
      current.frame=clamp(Math.round(frame),0,current.total);
      seek();drawPosition();
      if(lead&&gang!==null&&!following){following=true;try{host.setTime(Math.max(0,(current.frame-gang)/fps()));}finally{following=false;}}
    }
    // The optional scrub sound (audio-scrub.js). With gang on, the program position sounds instead.
    const audition=()=>{if(gang===null)window.CutStudioAudioScrub?.source(current.asset,current.frame/fps());};
    function pause(options){
      if(frameRequest)cancelAnimationFrame(frameRequest);
      frameRequest=0;
      const el=media(),was=shuttle;shuttle=0;
      if(el){el.pause();el.playbackRate=1;}
      if(was)goTo(current.frame,options);else drawPosition();
    }
    function run(now){
      frameRequest=0;const el=media();if(!el||!shuttle)return;
      // Until a seek lands the player still reports the old position.
      if(shuttle>0&&(el.seeking||current.pending)){frameRequest=requestAnimationFrame(run);return;}
      if(shuttle>0){
        current.frame=clamp(Math.floor(el.currentTime*fps()+1e-6),0,current.total);
        if(el.ended||current.frame>=current.total){current.frame=current.total;pause();return;}
      }else{
        // Browsers cannot play backwards, so reverse is a series of seeks.
        current.exact=clamp(current.exact+(now-clock)/1000*shuttle*fps(),0,current.total);clock=now;
        current.frame=Math.floor(current.exact);if(!el.seeking)seek();
        if(current.frame<=0){pause();return;}
      }
      drawPosition();
      if(gang!==null&&now-(current.led??0)>90){current.led=now;following=true;try{host.setTime(Math.max(0,(current.frame-gang)/fps()));}finally{following=false;}}
      frameRequest=requestAnimationFrame(run);
    }
    function play(rate){
      const el=media();if(!el||!current.total)return;
      if(host.playing)host.stop();
      if(rate>0&&current.frame>=current.total)goTo(current.marks.in);
      window.CutStudioAudioScrub?.source(null);
      shuttle=rate;clock=performance.now();current.exact=current.frame;
      if(rate>0){
        el.playbackRate=rate;
        el.play()?.catch(()=>{if(shuttle){pause();say('이 소스를 재생하지 못했어요.','This source could not be played.',true);}});
      }else el.pause();
      if(!frameRequest)frameRequest=requestAnimationFrame(run);
      drawPosition();
    }
    const faster=direction=>play(direction*(Math.sign(shuttle)===direction?Math.min(8,Math.abs(shuttle)*2):1));

    function unload(){
      if(!current)return;
      pause();remember();
      const el=media();if(el){el.removeAttribute('src');el.load();}
      picture.replaceChildren();current=null;
    }
    const remember=()=>{if(current)memory.set(current.asset.id,{fps:current.fps,marks:current.marks,frame:current.frame,view:{mode:viewport.mode,pan:viewport.pan}});};
    function load(id,range=null){
      const asset=host.project.assets.find(a=>a.id===id);if(!asset)return;
      if(dock.hidden)show(true,false);
      unload();
      // Marks are kept in frames of the sequence, so a changed frame rate rescales them.
      const total=totalFrames(asset,fps()),old=memory.get(id),k=old?fps()/old.fps:1,at=n=>clamp(Math.round(n),0,total);
      const m=range??(old?{in:old.marks.in*k,out:old.marks.out*k}:{in:0,out:total});
      const el=document.createElement(asset.type==='image'?'img':asset.type);
      last=id;
      current={asset:{...asset},el,total,fps:fps(),src:host.previewSource(asset),frame:at(range?.in??(old?old.frame*k:0)),marks:{in:at(m.in),out:at(m.out)},pending:false};
      const mine=current;
      if(el instanceof HTMLMediaElement){
        el.preload='auto';el.playsInline=true;
        el.addEventListener('loadedmetadata',()=>{if(current===mine)seek();});
        el.addEventListener('seeked',()=>{if(current===mine&&mine.pending)seek();});
      }else el.alt=asset.name;
      el.addEventListener('error',()=>{
        if(current!==mine)return;
        if(el.getAttribute('src')!==asset.url){el.src=asset.url;drawPath();return;}
        say('이 소스는 브라우저에서 미리 볼 수 없어요.','This source cannot be previewed in the browser.',true);
      });
      el.addEventListener('loadeddata',drawPath);
      el.src=current.src;picture.replaceChildren(el);
      viewBar.hidden=asset.type==='audio';
      viewport.restore(old?.view);zoom.sync();
      say('');drawSources();drawTargets(true);drawEmpty();drawPosition();drawPath();setOwner('source');
      if(gang!==null)setGang(true);
    }
    function drawEmpty(){
      picture.hidden=!current||current.asset.type==='audio';
      empty.hidden=!picture.hidden;
      empty.textContent=!current?text('미디어 목록에서 소스를 누르거나 이곳에 끌어 놓으세요. 소스를 고르는 동안에도 타임라인을 편집할 수 있어요.','Click a source in the media list or drop it here. The timeline stays editable while you work on a source.'):'♫ '+current.asset.name;
      const timed=!!current?.total;
      for(const b of [...Object.values(transport),...Object.values(marks),scrub,gangBox])b.disabled=!timed;
      details.disabled=!current;
    }
    function drawPath(){
      path.textContent='';
      if(!current)return;
      const el=current.el,kind=window.CutStudioPreviewQuality?.sourceKind(current.asset,el.currentSrc||el.src,location.href);
      const names={original:['원본','original'],proxy:['프록시','proxy'],preview:['브라우저용 사본','browser copy'],derived:['변환본','converted copy']};
      const w=el.videoWidth||el.naturalWidth,h=el.videoHeight||el.naturalHeight;
      path.textContent=(names[kind]?text(...names[kind]):'')+(w?` ${w}×${h}`:'');
    }
    function drawSources(){
      const signature=host.project.assets.map(a=>a.id+a.name).join('|')+host.locale();
      if(signature!==listed){
        listed=signature;
        const first=node('option',null,text('소스 선택','Choose a source'));first.value='';
        sources.replaceChildren(first,...host.project.assets.map(a=>{const o=node('option',null,a.name);o.value=a.id;return o;}));
      }
      sources.value=current?.asset.id??'';
    }
    const lane=()=>current?.asset.type==='audio'?'audio':'visual';
    function drawTargets(force=false){
      const rows=current?window.CutStudioRangeEdit.sourceTargets(host.project,lane()==='audio'?'audio':'video'):[];
      const signature=JSON.stringify([rows,current?.asset.id,host.activeTrack,host.locale()]);
      if(signature===targeted&&!force)return;
      targeted=signature;
      const none=node('option',null,text('대상 없음','No target'));none.value='';
      target.replaceChildren(...(rows.length?rows.map(t=>{const o=node('option',null,t.name);o.value=t.id;return o;}):[none]));
      const wanted=[chosen[lane()],host.activeTrack].find(id=>rows.some(t=>t.id===id));
      target.value=wanted??rows[0]?.id??'';
      insert.disabled=overwrite.disabled=!target.value;
    }

    // The programme position does not move: only the clips and the selection change.
    function place(mode){
      if(!current)return;
      const project=host.project,asset=project.assets.find(a=>a.id===current.asset.id),trackId=target.value,fail=message=>{say(message,message,true);return false;};
      if(host.busy)return fail(text('진행 중인 작업이 끝난 뒤 다시 시도하세요.','Try again when the current operation has finished.'));
      const track=project.tracks.find(t=>t.id===trackId),range=asset&&sourceRange(asset,current.marks,fps());
      if(!asset||!track||!window.CutStudioRangeEdit.sourceTargets(project,lane()==='audio'?'audio':'video').some(t=>t.id===trackId))
        return fail(host.tr('삽입·덮어쓰기를 하려면 먼저 호환되는 대상 트랙을 선택하세요.'));
      if(!range)return fail(host.tr('시작점과 끝점 사이에 한 프레임 이상의 구간을 선택하세요.'));
      if(host.playing)host.stop();
      const at=host.frameCount(host.playhead),limit=host.UPPER_TIME*fps();
      const plan=window.CutStudioRangeEdit.plan({clips:project.clips,targetId:trackId,mode,start:at,length:range.length,fps:fps(),maxFrame:limit,newId:host.uid});
      if(plan.error){
        const messages={outside:'편집 결과가 프로젝트 시간 범위를 벗어나요.',effects:'이 경계에 키프레임, 페이드 또는 오디오 효과가 있어 그대로 잘라낼 수 없어요. 편집하지 않았어요.',
          transition:'이 편집은 전환이나 크로스페이드 연결을 끊을 수 있어 적용하지 않았어요.',limit:'편집 결과가 프로젝트 클립 한도를 넘어요.'};
        if(plan.error==='retimed')return fail(window.CutStudioRetime.words().restricted);
        if(plan.error==='linked')return fail(text('연결된 영상·오디오가 있는 구간이라 한쪽만 옮길 수 없어요. 연결을 먼저 해제하세요.','This range has linked video and audio. Unlink them first.'));
        return fail(host.tr(messages[plan.error]??'요청을 마치지 못했어요.'));
      }
      const cut=host.normaliseClip({...host.baseClip(),id:host.uid(),trackId,assetId:asset.id,kind:asset.type,start:at/fps(),sourceIn:range.source/fps(),duration:range.length/fps()});
      if(host.frameCount(cut.duration)!==range.length||host.frameCount(cut.sourceIn)!==range.source||host.frameCount(cut.start)!==at)return fail(host.tr('편집 결과가 프로젝트 시간 범위를 벗어나요.'));
      if(project.clipGroups?.length&&!host.groups.preserved(project,{...project,clips:plan.clips}))return fail(host.groupNotice());
      const before=new Map(project.clips.map(c=>[c.id,c.sourceIn])),moved=plan.clips.some(c=>before.has(c.id)&&before.get(c.id)!==c.sourceIn);
      try{
        host.mutate(()=>{host.project.clips=[...plan.clips,cut];if(moved)host.releaseAll();},mode==='insert'?['소스 모니터에서 삽입','Insert from source monitor']:['소스 모니터에서 덮어쓰기','Overwrite from source monitor']);
      }catch(error){host.alertError(error);return false;}
      host.select(cut.id);
      say(mode==='insert'?`${track.name}에 ${range.length}프레임을 삽입했어요. 프로그램 재생 위치는 그대로예요.`:`${track.name}에 ${range.length}프레임을 덮어썼어요. 프로그램 재생 위치는 그대로예요.`,
        mode==='insert'?`Inserted ${range.length} frames on ${track.name}. The program position did not move.`:`Overwrote ${range.length} frames on ${track.name}. The program position did not move.`);
      return true;
    }
    function setGang(on){
      gang=on&&current?current.frame-host.frameCount(host.playhead):null;
      gangBox.checked=gang!==null;
    }
    function act(name){
      if(name==='blocked'){say('소스 모니터가 키보드를 쓰는 중이라 타임라인을 바꾸지 않았어요. 타임라인을 누른 뒤 다시 하세요.','The source monitor has the keyboard, so the timeline was not changed. Click the timeline first.');return;}
      if(name==='insert'||name==='overwrite'){place(name);return;}
      if(!current?.total)return;
      const {frame,total}=current,m=current.marks;
      const jumps={back:frame-1,forward:frame+1,back10:frame-10,forward10:frame+10,start:0,end:total,goIn:m.in,goOut:m.out};
      if(Object.hasOwn(jumps,name)){pause();goTo(jumps[name]);audition();}
      else if(name==='toggle')shuttle?pause():play(1);
      else if(name==='pause')pause();
      else if(name==='faster')faster(1);
      else if(name==='reverse')faster(-1);
      else{
        current.marks=name==='clear'?{in:0,out:total}:mark(m,name==='markIn'?'in':'out',frame,total);
        remember();drawPosition();
        if(name!=='clear')say(`구간 ${current.marks.out-current.marks.in}프레임. 끝점 프레임은 넣지 않아요.`,`${current.marks.out-current.marks.in} frames selected. The Out frame is not included.`);else say('');
      }
    }

    // The dialog keeps the precise tools (three-point edit, metadata, subclips).
    function openDetails(){
      if(!current)return;
      pause();const {asset,marks:m}=current;host.openSource(asset.id);
      if(!host.sourceSession||asset.type==='image')return;
      for(const part of ['in','out']){const field=document.getElementById(`source-${part}-frame`);field.value=m[part];field.dispatchEvent(new Event('input',{bubbles:true}));}
    }
    const send=button('',()=>{
      const session=host.sourceSession;if(!session)return;
      const [a,b]=['in','out'].map(part=>document.getElementById(`source-${part}-frame`).valueAsNumber),id=session.asset.id;
      document.getElementById('source-overlay').close();
      load(id,Number.isInteger(a)&&Number.isInteger(b)&&b>a?{in:a,out:b}:null);
    });
    send.id='source-to-dock';document.getElementById('source-close').before(send);

    function show(on,reopen=true){
      dock.hidden=grip.hidden=!on;panel.toggleAttribute('data-source-dock',on);
      openButton.setAttribute('aria-expanded',String(on));keep({open:on});
      if(!on){setGang(false);unload();setOwner('program');drawEmpty();drawPosition();}
      else{
        drawSources();drawTargets(true);drawEmpty();drawPosition();viewport.layout();setOwner('source');
        if(reopen&&last&&host.project.assets.some(a=>a.id===last))load(last);
      }
    }
    function setWidth(percent){
      const value=clamp(Math.round(percent),30,70);
      panel.style.setProperty('--source-dock-width',value+'%');keep({width:value});
      grip.setAttribute('aria-valuemin','30');grip.setAttribute('aria-valuemax','70');grip.setAttribute('aria-valuenow',String(value));
    }

    sources.addEventListener('change',()=>{if(sources.value)load(sources.value);else unload();drawEmpty();drawPosition();if(byPointer)stage.focus({preventScroll:true});});
    target.addEventListener('change',()=>{chosen[lane()]=target.value;insert.disabled=overwrite.disabled=!target.value;});
    gangBox.addEventListener('change',()=>setGang(gangBox.checked));
    scrub.addEventListener('input',()=>{const at=scrub.valueAsNumber;if(shuttle)pause();goTo(at);audition();});
    dock.addEventListener('pointerdown',()=>setOwner('source'),true);
    dock.addEventListener('focusin',()=>setOwner('source'));
    // After a mouse click the stage takes the focus, so Space plays instead of pressing the button again.
    dock.addEventListener('click',ev=>{if(ev.detail>0&&ev.target.closest('button')&&!dock.hidden)stage.focus({preventScroll:true});});
    // The source has the keyboard only while the user works in it.
    for(const type of ['pointerdown','focusin'])document.addEventListener(type,ev=>{
      if(ev.target instanceof Element&&!ev.target.closest('dialog,#source-dock,.source-dock-grip,#source-dock-open'))setOwner('program');
    },true);
    document.addEventListener('fullscreenchange',()=>{if(document.fullscreenElement===panel)setOwner('program');});
    for(const [type,on] of [['pointerdown',true],['keydown',false]])dock.addEventListener(type,()=>{byPointer=on;},true);
    stage.addEventListener('dragover',ev=>{if([...ev.dataTransfer.types].includes('application/x-cut-asset')){ev.preventDefault();ev.dataTransfer.dropEffect='copy';}});
    stage.addEventListener('drop',ev=>{const id=ev.dataTransfer.getData('application/x-cut-asset');if(id){ev.preventDefault();ev.stopPropagation();load(id);}});
    grip.addEventListener('pointerdown',ev=>{
      if(ev.button!==0)return;
      ev.preventDefault();grip.setPointerCapture(ev.pointerId);
      const move=e=>{const r=panel.getBoundingClientRect();setWidth((e.clientX-r.left)/r.width*100);};
      const end=()=>{grip.removeEventListener('pointermove',move);grip.removeEventListener('pointerup',end);grip.removeEventListener('pointercancel',end);};
      grip.addEventListener('pointermove',move);grip.addEventListener('pointerup',end);grip.addEventListener('pointercancel',end);
    });
    grip.addEventListener('keydown',ev=>{
      const by={ArrowLeft:-2,ArrowRight:2}[ev.key];if(!by)return;
      ev.preventDefault();ev.stopPropagation();setWidth(Number(grip.getAttribute('aria-valuenow'))+by);
    });
    // Runs before the editor's own shortcuts, so one key press reaches exactly one monitor.
    window.addEventListener('keydown',ev=>{
      const at=ev.target instanceof Element?ev.target:null;
      if(ev.defaultPrevented||document.querySelector('dialog[open]')||at?.closest('textarea,select,[contenteditable],[role="textbox"],[role="combobox"],[role="separator"],[role="menu"],input:not([type=range]):not([type=checkbox])'))return;
      const routed=window.CutStudioShortcuts?.route(ev,{selected:true,nativeSpace:!!at?.closest('button,summary,a[href],input[type=checkbox]')}).action??null;
      if(owner==='source'&&!dock.hidden){
        if(viewport.hand&&at===stage&&ev.key.startsWith('Arrow'))return;
        const action=keyAction(ev,routed);
        if(!action)return;
        ev.preventDefault();ev.stopImmediatePropagation();
        if(!ev.repeat||/^(back|forward)/.test(action))act(action);
        return;
      }
      const action=programAction(ev,routed,F.commands().flatMap(c=>c.keys));
      if(!action||host.busy)return;
      ev.preventDefault();ev.stopImmediatePropagation();document.getElementById(action).click();
      const where=host.timecode(host.playhead);
      host.notify(action==='range-in'?text(`시퀀스 시작점을 ${where}에 지정했어요.`,`Set the sequence In point at ${where}.`):text(`시퀀스 끝점을 ${where}에 지정했어요.`,`Set the sequence Out point at ${where}.`));
    },true);

    F.on('assetCard',({card,asset,info})=>{
      const intercept=ev=>{if(dock.hidden||ev.type==='dblclick'&&ev.target.closest('button,input'))return;ev.preventDefault();ev.stopImmediatePropagation();load(asset.id);stage.focus({preventScroll:true});};
      info?.addEventListener('click',intercept,true);card.addEventListener('dblclick',intercept,true);
    });
    F.on('time',({time:at,playing})=>{
      if(gang===null||following||!current||playing&&current.el.seeking)return;
      if(shuttle)pause({lead:false});
      goTo(host.frameCount(at)+gang,{lead:false});
    });
    F.on('transport',({playing})=>{if(playing&&shuttle)pause();});
    F.on('render',()=>{
      if(dock.hidden)return;
      const asset=current&&host.project.assets.find(a=>a.id===current.asset.id);
      if(current&&!asset){unload();say('이 소스가 프로젝트에서 빠졌어요.','This source is no longer in the project.',true);drawEmpty();drawPosition();}
      else if(current&&(current.fps!==fps()||host.previewSource(asset)!==current.src)){
        // A new frame rate or a new proxy: reopen at the same moment with the same marks.
        const before=owner;load(asset.id);setOwner(before);
      }
      drawSources();drawTargets();
    });
    F.on('selection',()=>{if(!dock.hidden)drawTargets();});
    F.on('loading',()=>{setGang(false);if(current){pause();const el=media();if(el){el.removeAttribute('src');el.load();}picture.replaceChildren();current=null;}last=null;memory.clear();say('');drawEmpty();drawPosition();setOwner('program');});
    function relabel(){
      title.textContent=text('소스 모니터','Source monitor');sources.setAttribute('aria-label',text('소스 선택','Choose a source'));
      openButton.textContent=text('소스 나란히 보기','Source side by side');openButton.title=text('소스 모니터를 프로그램 모니터 옆에 엽니다.','Open the source monitor beside the program monitor.');
      details.textContent=text('세부 편집…','Details…');details.title=text('세 점 편집, 원본 정보, 서브클립이 있는 창을 열어요.','Open the window with three-point editing, metadata and subclips.');
      shut.title=text('소스 모니터 닫기','Close source monitor');shut.setAttribute('aria-label',shut.title);
      send.textContent=text('프로그램 모니터 옆으로','Move beside program monitor');
      for(const [b,ko,en] of [[transport.start,'처음으로 (Home)','To start (Home)'],[transport.back,'이전 프레임 (←, Shift+←는 10프레임)','Previous frame (←, Shift+← for 10)'],[transport.toggle,'소스 재생 / 정지 (Space)','Play / pause source (Space)'],
        [transport.forward,'다음 프레임 (→, Shift+→는 10프레임)','Next frame (→, Shift+→ for 10)'],[transport.end,'끝으로 (End)','To end (End)'],[marks.markIn,'시작점 지정 (I)','Mark In (I)'],[marks.markOut,'끝점 지정 (O), 끝 프레임은 미포함','Mark Out (O), exclusive']]){b.title=text(ko,en);b.setAttribute('aria-label',b.title);}
      marks.clear.textContent=text('구간 해제','Clear marks');insert.textContent=text('삽입 (,)','Insert (,)');overwrite.textContent=text('덮어쓰기 (.)','Overwrite (.)');
      targetName.textContent=text('대상','Target');target.setAttribute('aria-label',text('삽입·덮어쓰기 대상 트랙','Target track for insert and overwrite'));
      gangLabel.querySelector('span').textContent=text('함께 이동','Gang');gangLabel.title=text('소스와 프로그램의 재생 위치를 같은 간격으로 함께 움직여요.','Move the source and program positions together, keeping their distance.');
      scrub.setAttribute('aria-label',text('소스 위치','Source position'));time.setAttribute('aria-label',text('소스 시간','Source time'));length.setAttribute('aria-label',text('소스 구간','Source range'));
      viewBar.setAttribute('aria-label',text('소스 모니터 보기','Source monitor view'));grip.setAttribute('aria-label',text('소스와 프로그램 모니터 너비','Source and program monitor width'));
      zoom.relabel();if(statusCopy)status.textContent=text(...statusCopy);
      setOwner(owner);drawEmpty();drawPosition();drawSources();drawTargets(true);
    }
    // For features that open a source at a range, such as match frame.
    window.CutStudioSourceMonitor=Object.freeze({open:load,get visible(){return !dock.hidden;},get hasKeyboard(){return owner==='source';}});
    F.ui.onLanguage(relabel);
    setWidth(Number.isFinite(saved.width)?saved.width:50);relabel();show(saved.open===true);setOwner('program');
    F.command({id:'source-monitor.dock',ko:'소스 모니터 나란히 보기 / 닫기',en:'Show or hide the docked source monitor',group:'view',keywords:'source 소스 동시 dual',run:()=>show(dock.hidden)});
    F.command({id:'source-monitor.owner',ko:'키보드 대상 전환 (소스 ↔ 프로그램)',en:'Switch keyboard between source and program',group:'view',keywords:'focus 포커스',enabled:()=>!dock.hidden,
      run:()=>{if(owner==='source'){setOwner('program');timeline?.querySelector('.tl-clip.is-selected')?.focus();}else{stage.focus();setOwner('source');}}});
    F.command({id:'source-monitor.fullscreen',ko:'소스 모니터: 전체 화면',en:'Source monitor: full screen',group:'view',enabled:()=>!dock.hidden,run:()=>zoom.toggleFull()});
  },60);
})();
