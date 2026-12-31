// Monitor viewports: fit, percentage zoom, pan and full screen for the program and the
// source monitor, guides that layers snap to, and on-canvas handles for the selected layer.
// Everything here is CSS or SVG above the picture, so it never reaches a render.
(() => {
  'use strict';
  const PAD=13,ZOOMS=Object.freeze([.1,.25,.5,1,2,4,8]),SNAP_PX=8;
  const clamp=(n,a,b)=>Math.min(b,Math.max(a,n));
  const positive=(...values)=>values.every(v=>Number.isFinite(v)&&v>0);
  // CSS pixels per picture pixel. 100 % puts one picture pixel on one physical screen pixel.
  function scaleFor(mode,stage,content,dpr=1){
    if(!positive(stage.width,stage.height,content.width,content.height,dpr))return 1;
    return mode==='fit'?Math.min(stage.width/content.width,stage.height/content.height):mode/dpr;
  }
  // The pan moves the picture centre away from the stage centre, never past the picture edge.
  function clampPan(pan,stage,shown){
    const x=Math.max(0,(shown.width-stage.width)/2),y=Math.max(0,(shown.height-stage.height)/2);
    return {x:clamp(pan.x,-x,x)||0,y:clamp(pan.y,-y,y)||0};
  }
  // `point` is relative to the stage centre; the picture pixel below it stays in place.
  function zoomAt(state,mode,point,stage,content,dpr=1){
    const ratio=scaleFor(mode,stage,content,dpr)/scaleFor(state.mode,stage,content,dpr),scale=scaleFor(mode,stage,content,dpr);
    const pan={x:point.x-(point.x-state.pan.x)*ratio,y:point.y-(point.y-state.pan.y)*ratio};
    return {mode,pan:clampPan(pan,stage,{width:content.width*scale,height:content.height*scale})};
  }
  function pictureAt(state,point,stage,content,dpr=1){
    const scale=scaleFor(state.mode,stage,content,dpr);
    return {x:content.width/2+(point.x-state.pan.x)/scale,y:content.height/2+(point.y-state.pan.y)/scale};
  }
  // A layer in project pixels: its cropped box before rotation, and the pivot (cx, cy).
  function layerBox(clip,media,project){
    const fit=Math.min(project.width/media.width,project.height/media.height)*clip.scale;
    const width=media.width*fit,height=media.height*fit,cx=clip.x*project.width,cy=clip.y*project.height;
    return {cx,cy,width,height,rotation:clip.rotation||0,left:cx-width/2+width*(clip.cropLeft||0),right:cx+width/2-width*(clip.cropRight||0),
      top:cy-height/2+height*(clip.cropTop||0),bottom:cy+height/2-height*(clip.cropBottom||0)};
  }
  function rotated(box,x,y,sign=1){
    const a=sign*box.rotation*Math.PI/180,dx=x-box.cx,dy=y-box.cy;
    return {x:box.cx+dx*Math.cos(a)-dy*Math.sin(a),y:box.cy+dx*Math.sin(a)+dy*Math.cos(a)};
  }
  function outline(box){
    const points=[[box.left,box.top],[box.right,box.top],[box.right,box.bottom],[box.left,box.bottom]].map(([x,y])=>rotated(box,x,y));
    const xs=points.map(p=>p.x),ys=points.map(p=>p.y);
    return {left:Math.min(...xs),right:Math.max(...xs),top:Math.min(...ys),bottom:Math.max(...ys)};
  }
  // Lines a layer can snap to, in project pixels. Shown guides count; the frame always does.
  function snapLines(project,guides){
    const parts={x:[0,.5,1],y:[0,.5,1]};
    if(guides.safe)for(const axis of ['x','y'])parts[axis].push(.05,.1,.9,.95);
    if(guides.thirds)for(const axis of ['x','y'])parts[axis].push(1/3,2/3);
    if(guides.grid>1)for(let i=1;i<guides.grid;i++)for(const axis of ['x','y'])parts[axis].push(i/guides.grid);
    for(const line of guides.lines??[])parts[line.axis].push(line.at);
    return {x:parts.x.map(v=>v*project.width),y:parts.y.map(v=>v*project.height)};
  }
  function snapMove(box,dx,dy,lines,distance){
    const edge=outline(box),out={dx,dy,x:null,y:null};
    for(const [axis,points,delta] of [['x',[edge.left,box.cx,edge.right],dx],['y',[edge.top,box.cy,edge.bottom],dy]]){
      let best=distance;
      for(const at of lines[axis])for(const point of points){
        const gap=at-point-delta;
        if(Math.abs(gap)<best){best=Math.abs(gap);out[axis]=at;out['d'+axis]=delta+gap;}
      }
    }
    return out;
  }
  const round=(n,d=4)=>Number(n.toFixed(d));
  // The four edits a handle can make, within the limits of the project validator.
  function movePatch(clip,project,dx,dy){
    return {x:round(clamp(clip.x+dx/project.width,0,1),5),y:round(clamp(clip.y+dy/project.height,0,1),5)};
  }
  function scalePatch(clip,ratio,snap=true){
    const value=clamp(clip.scale*ratio,.05,4);
    return {scale:round(snap&&Math.abs(value-1)<.02?1:value)};
  }
  function rotatePatch(clip,degrees,snap=true){
    let value=((clip.rotation||0)+degrees+540)%360-180;
    const near=Math.round(value/45)*45;
    if(snap&&Math.abs(value-near)<3)value=near;
    if(value===-180)value=180;
    return {rotation:round(value,2)};
  }
  const EDGES=Object.freeze({left:'cropLeft',right:'cropRight',top:'cropTop',bottom:'cropBottom'});
  const cropPatch=(clip,edge,amount)=>({[EDGES[edge]]:round(clamp((clip[EDGES[edge]]||0)+amount,0,.45))});
  // Distance of a pointer from the pivot along the layer's own axes, as a crop change.
  function cropAmount(box,edge,from,to){
    const a=rotated(box,from.x,from.y,-1),b=rotated(box,to.x,to.y,-1);
    return edge==='left'?(b.x-a.x)/box.width:edge==='right'?(a.x-b.x)/box.width:edge==='top'?(b.y-a.y)/box.height:(a.y-b.y)/box.height;
  }
  function guideState(value){
    const grid=Number.isInteger(value?.grid)&&value.grid>=2&&value.grid<=24?value.grid:0;
    const lines=(Array.isArray(value?.lines)?value.lines:[]).filter(l=>['x','y'].includes(l?.axis)&&Number.isFinite(l.at)&&l.at>=0&&l.at<=1).slice(0,20).map(l=>({axis:l.axis,at:round(l.at)}));
    return {grid,lines};
  }

  // Wires zoom and pan to a stage. `size()` returns the picture size in its own pixels.
  function createViewport({stage,node,size,changed=()=>{}}){
    let mode='fit',pan={x:0,y:0},hand=false,drawn='';
    const dpr=()=>window.devicePixelRatio||1,centre={x:0,y:0},idle=stage.getAttribute('tabindex');
    const box=()=>({width:Math.max(1,stage.clientWidth-PAD*2),height:Math.max(1,stage.clientHeight-PAD*2)});
    function layout(){
      const content=size();if(!content||!stage.isConnected)return;
      const scale=scaleFor(mode,box(),content,dpr()),shown={width:content.width*scale,height:content.height*scale};
      pan=clampPan(pan,box(),shown);
      const key=[shown.width,shown.height,pan.x,pan.y,hand,mode].join();
      if(key===drawn)return;
      drawn=key;
      Object.assign(node.style,{width:shown.width+'px',height:shown.height+'px',maxWidth:'none',maxHeight:'none',flex:'none',
        transform:pan.x||pan.y?`translate(${pan.x}px,${pan.y}px)`:'',imageRendering:mode!=='fit'&&mode>=2?'pixelated':''});
      stage.style.cursor=hand?'grab':'';
      changed();
    }
    const percent=()=>{const content=size();return content?scaleFor(mode,box(),content,dpr())*dpr():1;};
    function zoom(next,point=centre){
      const content=size();if(!content)return;
      ({mode,pan}=zoomAt({mode,pan},next,point,box(),content,dpr()));layout();
    }
    function step(direction){
      const now=percent(),next=direction>0?ZOOMS.find(z=>z>now*1.001):ZOOMS.findLast(z=>z<now*.999);
      if(next)zoom(next);
    }
    function move(dx,dy){pan={x:pan.x+dx,y:pan.y+dy};layout();}
    const pointOf=ev=>{const r=stage.getBoundingClientRect();return {x:ev.clientX-r.left-r.width/2,y:ev.clientY-r.top-r.height/2};};
    stage.addEventListener('wheel',ev=>{
      if(ev.ctrlKey||ev.metaKey){ev.preventDefault();zoom(clamp(percent()*Math.exp(-ev.deltaY*.004),.05,16),pointOf(ev));}
      else if(mode!=='fit'){ev.preventDefault();move(-ev.deltaX,-ev.deltaY);}
    },{passive:false});
    stage.addEventListener('pointerdown',ev=>{
      if(ev.button!==1&&!(hand&&ev.button===0))return;
      ev.preventDefault();ev.stopPropagation();
      let x=ev.clientX,y=ev.clientY;stage.setPointerCapture(ev.pointerId);
      const drag=e=>{move(e.clientX-x,e.clientY-y);x=e.clientX;y=e.clientY;};
      const end=()=>{stage.removeEventListener('pointermove',drag);stage.removeEventListener('pointerup',end);stage.removeEventListener('pointercancel',end);};
      stage.addEventListener('pointermove',drag);stage.addEventListener('pointerup',end);stage.addEventListener('pointercancel',end);
    },true);
    stage.addEventListener('keydown',ev=>{
      const by={ArrowLeft:[40,0],ArrowRight:[-40,0],ArrowUp:[0,40],ArrowDown:[0,-40]}[ev.key];
      if(!hand||!by||ev.target!==stage||ev.metaKey||ev.ctrlKey||ev.altKey)return;
      ev.preventDefault();ev.stopPropagation();move(...by);
    });
    if(typeof ResizeObserver==='function')new ResizeObserver(layout).observe(stage);
    window.addEventListener('resize',layout);
    return Object.freeze({
      layout,zoom,step,move,percent,
      get mode(){return mode;},get pan(){return {...pan};},
      restore(state){mode=state?.mode==='fit'||positive(state?.mode)?state.mode:'fit';pan=state?.pan??{x:0,y:0};drawn='';layout();},
      get hand(){return hand;},
      setHand(on){
        hand=on;drawn='';
        if(on){stage.tabIndex=0;stage.focus({preventScroll:true});}
        else if(idle===null)stage.removeAttribute('tabindex');else stage.setAttribute('tabindex',idle);
        layout();
      }
    });
  }
  // Zoom, pan and full screen buttons for one monitor. Returns the nodes and a relabel function.
  function createControls({viewport,panel,ui,text,notify,ko,en,save=()=>{}}){
    const pick=ui.select([],null),smaller=ui.button('−',()=>{viewport.step(-1);sync();}),larger=ui.button('+',()=>{viewport.step(1);sync();});
    const hand=ui.button('',()=>{viewport.setHand(!viewport.hand);hand.setAttribute('aria-pressed',String(viewport.hand));});
    const full=ui.button('⛶',()=>void toggleFull());
    pick.classList.add('monitor-zoom');hand.setAttribute('aria-pressed','false');
    async function toggleFull(){
      try{
        if(document.fullscreenElement===panel)await document.exitFullscreen();
        else if(panel.requestFullscreen)await panel.requestFullscreen();
        else throw Error();
      }catch{notify(text('이 브라우저에서 전체 화면을 열지 못했어요.','This browser could not open full screen.'),true);}
    }
    function sync(){
      const now=viewport.mode==='fit'?'fit':String(viewport.mode),known=viewport.mode==='fit'||ZOOMS.includes(viewport.mode);
      pick.querySelector('[data-custom]')?.remove();
      if(!known){const o=ui.node('option',null,Math.round(viewport.mode*100)+'%');o.value=now;o.dataset.custom='1';pick.append(o);}
      if(pick.value!==now)pick.value=now;
      save({mode:viewport.mode});
    }
    pick.addEventListener('change',()=>{viewport.zoom(pick.value==='fit'?'fit':Number(pick.value));sync();});
    document.addEventListener('fullscreenchange',()=>{full.setAttribute('aria-pressed',String(document.fullscreenElement===panel));viewport.layout();});
    function relabel(){
      const names=[[pick,'배율','zoom'],[smaller,'축소','zoom out'],[larger,'확대','zoom in'],[hand,'손 도구로 화면 옮기기','hand tool'],[full,'전체 화면 (Esc로 복귀)','full screen (Esc to return)']];
      for(const [n,k,e] of names){n.title=text(`${ko} ${k}`,`${en} ${e}`);n.setAttribute('aria-label',n.title);}
      hand.textContent=text('손','Hand');
      pick.replaceChildren(...['fit',...ZOOMS].map(z=>{const o=ui.node('option',null,z==='fit'?text('화면에 맞춤','Fit'):z*100+'%');o.value=String(z);return o;}));
      sync();
    }
    relabel();
    return {nodes:[pick,smaller,larger,hand,full],relabel,sync,toggleFull};
  }

  const api=Object.freeze({PAD,ZOOMS,scaleFor,clampPan,zoomAt,pictureAt,layerBox,outline,snapLines,snapMove,movePatch,scalePatch,rotatePatch,cropPatch,cropAmount,guideState,createViewport,createControls});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  const F=window.CutStudioFeatures,STORE='cutStudioMonitorView';
  window.CutStudioMonitorView=api;
  const stored=()=>{try{return JSON.parse(localStorage.getItem(STORE))??{};}catch{return {};}};
  const keep=patch=>{try{localStorage.setItem(STORE,JSON.stringify({...stored(),...patch}));}catch{}};

  // Mounted first: the quality, capture and source modules add their controls to this bar.
  F.register('monitor-view',host=>{
    const {node,button,style}=F.ui,text=host.text;
    const stage=document.getElementById('viewer-stage'),panel=stage.closest('.viewer-panel'),canvas=host.canvas;
    style('monitor-view',`
.monitor-bar{flex:none;display:flex;flex-wrap:wrap;align-items:center;gap:5px;padding:4px 8px;background:#181a21;border-top:1px solid #2c2f37;min-width:0}
.monitor-bar button{min-height:24px;padding:2px 7px;font-size:11px}
.monitor-bar select{height:24px;font-size:11px;color:var(--text);background:#242731;border:1px solid #363a44;border-radius:4px;max-width:120px}
.monitor-bar button[aria-pressed=true],.monitor-bar button[aria-expanded=true]{border-color:var(--accent);background:#352e4d}
.monitor-bar :is(button,select):focus-visible{outline:2px solid var(--accent);outline-offset:1px}
.monitor-field{display:flex;align-items:center;gap:4px;font-size:10px;color:var(--muted)}
.viewer-panel:fullscreen{width:100%;height:100%}
#viewer-stage:focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
#monitor-custom-guides path{stroke:#7dffb2;stroke-width:1}
#monitor-grid-guides path{stroke:#ffffff70;stroke-width:1}
.layer-handles{position:absolute;left:0;top:0;z-index:2;box-sizing:border-box;outline:1px solid #cdbaff;cursor:move;touch-action:none}
.layer-handles:focus-visible{outline:2px solid #fff}
.layer-handles button{position:absolute;width:13px;height:13px;min-height:0;padding:0;border:2px solid #17131f;background:#cdbaff;border-radius:2px;touch-action:none}
.layer-handles button:hover{background:#fff}
.layer-handles button:focus-visible{outline:2px solid #fff;outline-offset:2px}
.layer-handles .is-crop{background:#ffd47f;border-radius:0}
.layer-handles .is-rotate{border-radius:50%}
.layer-snap{position:absolute;z-index:2;background:#ff7ad9;pointer-events:none}
.layer-snap[data-axis=x]{width:1px;box-shadow:0 0 0 .5px #ff7ad9}
.layer-snap[data-axis=y]{height:1px;box-shadow:0 0 0 .5px #ff7ad9}
.layer-readout{position:absolute;left:8px;bottom:8px;z-index:3;padding:3px 7px;border-radius:5px;background:#101119e6;border:1px solid #5a4b7d;font:11px var(--mono);color:#fff;pointer-events:none}
`);
    const bar=node('div','monitor-bar');bar.id='monitor-bar';bar.setAttribute('role','group');stage.after(bar);
    const viewport=createViewport({stage,node:canvas,size:()=>({width:host.project.width,height:host.project.height}),
      changed:()=>{window.CutStudioMonitorGuides?.refresh();place();}});
    const saved=stored();
    const controls=createControls({viewport,panel,ui:F.ui,text,notify:host.notify,ko:'프로그램 모니터',en:'Program monitor',save:state=>keep({program:state})});
    const guideButton=button('',()=>dialog.open()),handleButton=button('',()=>{handles=!handles;keep({handles});relabel();place();});
    guideButton.setAttribute('aria-haspopup','dialog');
    bar.append(...controls.nodes,guideButton,handleButton);

    // --- Guides -------------------------------------------------------------
    let custom=guideState(saved.guides),handles=saved.handles!==false;
    const SVG='http://www.w3.org/2000/svg',svg=document.getElementById('monitor-guides');
    const layer=(id,d)=>{
      let g=document.getElementById(id);
      if(!g){g=document.createElementNS(SVG,'g');g.id=id;g.append(document.createElementNS(SVG,'path'));g.firstChild.setAttribute('vector-effect','non-scaling-stroke');svg.append(g);}
      g.firstChild.setAttribute('d',d);
    };
    function drawGuides(){
      let grid='';
      for(let i=1;i<custom.grid;i++){const at=round(i/custom.grid*100);grid+=`M${at} 0V100M0 ${at}H100`;}
      layer('monitor-grid-guides',grid);
      layer('monitor-custom-guides',custom.lines.map(l=>l.axis==='x'?`M${l.at*100} 0V100`:`M0 ${l.at*100}H100`).join(''));
      window.CutStudioMonitorGuides?.setExtra(custom.grid>0||custom.lines.length>0);
    }
    function setGuides(next){custom=guideState(next);keep({guides:custom});drawGuides();}
    const dialog=F.ui.dialog({id:'monitor-guides-dialog',ko:'격자와 안내선',en:'Grid and guides',build(body,view){
      const grid=F.ui.input('number',custom.grid||'',{min:2,max:24,step:1,placeholder:text('없음','none')});
      grid.addEventListener('change',()=>{setGuides({...custom,grid:grid.value===''?0:grid.valueAsNumber});view.refresh();});
      const axis=F.ui.select([['x',text('세로선','Vertical line')],['y',text('가로선','Horizontal line')]],'x'),at=F.ui.input('number',50,{min:0,max:100,step:.1});
      const list=node('ul');
      custom.lines.forEach((line,index)=>{
        const row=node('li'),name=text(line.axis==='x'?'세로선':'가로선',line.axis==='x'?'Vertical line':'Horizontal line')+` ${round(line.at*100,2)}%`;
        const remove=button(text('지우기','Remove'),()=>{setGuides({...custom,lines:custom.lines.filter((_,i)=>i!==index)});view.refresh();});
        remove.setAttribute('aria-label',name+' '+remove.textContent);row.append(node('span','grow',name),remove);list.append(row);
      });
      const add=button(text('안내선 추가','Add guide'),()=>{
        const value=at.valueAsNumber/100;
        if(!(value>=0&&value<=1)){view.say(text('위치는 0에서 100 사이로 입력하세요.','Enter a position from 0 to 100.'),true);return;}
        if(custom.lines.length>=20){view.say(text('안내선은 20개까지 추가할 수 있어요.','You can add up to 20 guides.'),true);return;}
        setGuides({...custom,lines:[...custom.lines,{axis:axis.value,at:value}]});view.refresh();
      },{primary:true});
      body.append(node('p',null,text('격자와 안내선은 모니터 위에만 보이고 내보내기에는 들어가지 않아요. 보이는 선에는 레이어가 달라붙어요.','The grid and guides appear only over the monitor, never in an export. Layers snap to visible lines.')),
        F.ui.field(text('격자 칸 수 (2–24, 비우면 없음)','Grid divisions (2–24, empty for none)'),grid),
        F.ui.field(text('안내선 방향','Guide direction'),axis),F.ui.field(text('위치 (%)','Position (%)'),at),F.ui.actions(add),list);
    }});

    // --- Handles for the selected layer ---------------------------------------
    const frame=node('div','layer-handles'),readout=node('div','layer-readout'),snaps={x:node('div','layer-snap'),y:node('div','layer-snap')};
    frame.tabIndex=0;frame.setAttribute('role','group');frame.hidden=readout.hidden=true;readout.setAttribute('aria-hidden','true');
    const grips={};
    for(const name of ['scale-nw','scale-ne','scale-se','scale-sw','rotate','crop-left','crop-right','crop-top','crop-bottom']){
      const b=node('button',name.startsWith('crop')?'is-crop':name==='rotate'?'is-rotate':'');b.type='button';b.dataset.grip=name;
      if(/^scale-(nw|ne|sw)$/.test(name)){b.tabIndex=-1;b.setAttribute('aria-hidden','true');}
      grips[name]=b;frame.append(b);
    }
    for(const [axis,n] of Object.entries(snaps)){n.dataset.axis=axis;n.hidden=true;stage.append(n);}
    stage.append(frame,readout);
    let action=null,measure=null;
    function textSize(clip){
      measure??=document.createElement('canvas').getContext('2d');
      const px=Math.max(9,Math.round(clip.fontSize)),lines=clip.text.replaceAll('\t','    ').split('\n',16);
      measure.font=`${px}px ${clip.fontFamily?`"${clip.fontFamily}"`:'sans-serif'}`;
      return {width:Math.max(px,...lines.map(l=>measure.measureText(l).width)),height:lines.length*(px+(clip.lineSpacing??8))};
    }
    // The selected layer when it is visible now, with its box in project pixels.
    function target(){
      const {project,playhead,selected}=host,clip=project.clips.find(c=>c.id===selected);
      if(!clip||!['image','video','text'].includes(clip.kind)||playhead<clip.start-1e-5||playhead>=clip.start+clip.duration-1e-5)return null;
      const track=project.tracks.find(t=>t.id===clip.trackId);
      if(!track||track.muted||track.locked||host.groupOf(clip))return null;
      if(clip.kind==='text'){
        const size=textSize(clip),fit=Math.min(project.width/size.width,project.height/size.height);
        const box=layerBox({...clip,scale:clip.scale/fit},size,project),shift=clip.textAlign==='left'?box.width/2:clip.textAlign==='right'?-box.width/2:0;
        return {clip,media:size,box:{...box,left:box.left+shift,right:box.right+shift}};
      }
      const asset=host.sourceOf(clip);
      if(!asset||!positive(asset.width,asset.height))return null;
      const media={width:asset.width,height:asset.height};
      return {clip,media,box:layerBox(clip,media,project)};
    }
    const keyed=(clip,kind)=>kind==='move'?!!(clip.motionKeys?.length||clip.endX!=null||clip.endY!=null):kind==='scale'?!!clip.transformKeys?.scale?.length:kind==='rotate'?!!clip.transformKeys?.rotation?.length:false;
    function ratio(){
      const c=canvas.getBoundingClientRect(),s=stage.getBoundingClientRect();
      return {k:c.width/host.project.width,x:c.left-s.left-stage.clientLeft,y:c.top-s.top-stage.clientTop};
    }
    function place(){
      if(!frame.isConnected)return;
      const t=handles&&!host.playing?target():null;
      frame.hidden=!t;
      if(!t)return;
      const {k,x,y}=ratio(),b=t.box,w=Math.max(6,(b.right-b.left)*k),h=Math.max(6,(b.bottom-b.top)*k);
      Object.assign(frame.style,{width:w+'px',height:h+'px',left:x+b.left*k+'px',top:y+b.top*k+'px',transformOrigin:`${(b.cx-b.left)*k}px ${(b.cy-b.top)*k}px`,transform:`rotate(${b.rotation}deg)`});
      const at={'scale-nw':[0,0],'scale-ne':[w,0],'scale-se':[w,h],'scale-sw':[0,h],rotate:[w/2,-22],'crop-left':[0,h/2],'crop-right':[w,h/2],'crop-top':[w/2,0],'crop-bottom':[w/2,h]};
      for(const [name,[px,py]] of Object.entries(at)){grips[name].style.left=px-6.5+'px';grips[name].style.top=py-6.5+'px';grips[name].hidden=name.startsWith('crop')&&t.clip.kind==='text';}
    }
    function showSnap(hit){
      const {k,x,y}=ratio(),p=host.project;
      for(const axis of ['x','y']){
        const at=hit?.[axis],n=snaps[axis];n.hidden=at===null||at===undefined;
        if(n.hidden)continue;
        Object.assign(n.style,axis==='x'?{left:x+at*k+'px',top:y+'px',height:p.height*k+'px'}:{top:y+at*k+'px',left:x+'px',width:p.width*k+'px'});
      }
    }
    const values=clip=>text(`위치 ${round(clip.x*100,1)}, ${round(clip.y*100,1)}% · 크기 ${round(clip.scale*100,1)}% · 회전 ${round(clip.rotation||0,1)}°`,`Position ${round(clip.x*100,1)}, ${round(clip.y*100,1)}% · scale ${round(clip.scale*100,1)}% · rotation ${round(clip.rotation||0,1)}°`);
    // Shows a change live without touching the history; `finish` commits it once.
    function begin(kind){
      const t=target();
      if(!t||action||host.busy)return false;
      if(keyed(t.clip,kind)){host.notify(text('키프레임이 있는 값은 속성 패널의 키프레임에서 바꾸세요.','Change a keyframed value from its keyframes in the properties panel.'),true);return false;}
      const {id}=t.clip,base={};
      for(const key of ['x','y','scale','rotation','cropLeft','cropRight','cropTop','cropBottom'])base[key]=[Object.hasOwn(t.clip,key),t.clip[key]];
      action={id,kind,base,start:{...t.clip},box:t.box,patch:null,revision:host.revision,generation:host.generation};
      return true;
    }
    const live=()=>action&&action.revision===host.revision&&action.generation===host.generation?host.project.clips.find(c=>c.id===action.id):null;
    function reset(clip){for(const [key,[had,value]] of Object.entries(action.base))if(had)clip[key]=value;else delete clip[key];}
    function preview(patch,hit=null){
      const clip=live();if(!clip){cancel();return;}
      reset(clip);action.patch=patch;Object.assign(clip,patch);
      host.redraw();place();showSnap(hit);readout.hidden=false;readout.textContent=values(clip);
    }
    function close(){action=null;showSnap(null);readout.hidden=true;place();}
    function cancel(){const clip=live();if(clip){reset(clip);host.redraw();}close();}
    function finish(){
      if(!action)return;
      const clip=live(),{patch,id,start}=action;
      if(clip)reset(clip);
      close();
      if(!clip||!patch||Object.entries(patch).every(([k,v])=>(start[k]??0)===v)){host.redraw();return;}
      if(host.updateClip(id,patch)!==true)host.redraw();
    }
    const pointer=ev=>{const c=canvas.getBoundingClientRect(),k=c.width/host.project.width;return {x:(ev.clientX-c.left)/k,y:(ev.clientY-c.top)/k,k};};
    function change(kind,grip,from,to,free){
      const {start,box}=action,p=host.project;
      if(kind==='move'){
        const hit=free?{dx:to.x-from.x,dy:to.y-from.y,x:null,y:null}:snapMove(box,to.x-from.x,to.y-from.y,snapLines(p,{...window.CutStudioMonitorGuides?.active(),...custom}),SNAP_PX/to.k);
        preview(movePatch(start,p,hit.dx,hit.dy),hit);
      }else if(kind==='scale'){
        const far=q=>Math.hypot(q.x-box.cx,q.y-box.cy);
        preview(scalePatch(start,far(to)/Math.max(1,far(from)),!free));
      }else if(kind==='rotate'){
        const angle=q=>Math.atan2(q.y-box.cy,q.x-box.cx)*180/Math.PI;
        preview(rotatePatch(start,angle(to)-angle(from),!free));
      }else preview(cropPatch(start,grip.slice(5),cropAmount(box,grip.slice(5),from,to)));
    }
    const kindOf=grip=>!grip?'move':grip.startsWith('crop')?'crop':grip.startsWith('scale')?'scale':'rotate';
    frame.addEventListener('pointerdown',ev=>{
      if(ev.button!==0)return;
      const grip=ev.target.closest('[data-grip]')?.dataset.grip??null,kind=kindOf(grip),from=pointer(ev);
      ev.preventDefault();ev.stopPropagation();(grip?grips[grip]:frame).focus({preventScroll:true});
      if(!begin(kind))return;
      frame.setPointerCapture(ev.pointerId);
      const move=e=>{if(action)change(kind,grip,from,pointer(e),e.shiftKey);};
      const done=e=>{
        for(const [name,fn] of [['pointermove',move],['pointerup',done],['pointercancel',done]])frame.removeEventListener(name,fn);
        window.removeEventListener('keydown',escape,true);
        if(e?.type==='pointerup')finish();else if(action)cancel();
      };
      const escape=e=>{if(e.key==='Escape'){e.preventDefault();e.stopImmediatePropagation();done();}};
      frame.addEventListener('pointermove',move);frame.addEventListener('pointerup',done);frame.addEventListener('pointercancel',done);window.addEventListener('keydown',escape,true);
    });
    // Holding a key is one edit: it is committed when the key is released.
    let held=null;
    frame.addEventListener('keydown',ev=>{
      const by={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[ev.key];
      if(ev.key==='Escape'&&action){ev.preventDefault();ev.stopPropagation();held=null;cancel();return;}
      if(!by||ev.metaKey||ev.ctrlKey||ev.altKey)return;
      ev.preventDefault();ev.stopPropagation();
      const grip=ev.target.closest('[data-grip]')?.dataset.grip??null,kind=kindOf(grip);
      if(!held){if(!begin(kind))return;held={x:0,y:0};}
      const n=ev.shiftKey?10:1;held.x+=by[0]*n;held.y+=by[1]*n;
      const {start}=action,forward=held.x-held.y;
      if(kind==='move')preview(movePatch(start,host.project,held.x,held.y));
      else if(kind==='scale')preview(scalePatch({scale:start.scale+forward/100},1,false));
      else if(kind==='rotate')preview(rotatePatch(start,forward,false));
      else preview(cropPatch(start,grip.slice(5),(['crop-left','crop-top'].includes(grip)?held.x+held.y:-held.x-held.y)/100));
    });
    const release=()=>{if(held){held=null;finish();}};
    frame.addEventListener('keyup',ev=>{if(ev.key.startsWith('Arrow'))release();});frame.addEventListener('focusout',release);

    function relabel(){
      bar.setAttribute('aria-label',text('프로그램 모니터 보기','Program monitor view'));controls.relabel();
      guideButton.textContent=text('격자·안내선','Grid and guides');
      handleButton.textContent=text('조절점','Handles');handleButton.setAttribute('aria-pressed',String(handles));
      handleButton.title=text('선택한 레이어를 모니터에서 옮기고 크기·회전·자르기를 바꿔요. Shift를 누르면 달라붙지 않아요.','Move, scale, rotate and crop the selected layer in the monitor. Hold Shift to skip snapping.');
      frame.setAttribute('aria-label',text('선택한 레이어 위치. 화살표로 1픽셀, Shift와 함께 10픽셀 이동','Selected layer position. Arrows move 1 pixel, with Shift 10 pixels'));
      const names={'scale-se':['크기. 화살표로 1%','Scale. Arrows change 1%'],rotate:['회전. 화살표로 1도','Rotation. Arrows change 1 degree'],'crop-left':['왼쪽 자르기','Crop left'],'crop-right':['오른쪽 자르기','Crop right'],'crop-top':['위쪽 자르기','Crop top'],'crop-bottom':['아래쪽 자르기','Crop bottom']};
      for(const [name,copy] of Object.entries(names)){grips[name].title=text(...copy);grips[name].setAttribute('aria-label',grips[name].title);}
    }
    F.ui.onLanguage(relabel);
    F.on('render',()=>{viewport.layout();place();});
    for(const name of ['selection','transport','loaded'])F.on(name,place);
    F.on('time',({playing})=>{if(!playing&&!action)place();});
    drawGuides();relabel();viewport.restore({mode:saved.program?.mode??'fit'});controls.sync();
    for(const [id,ko,en,run] of [['fit','프로그램 모니터: 화면에 맞춤','Program monitor: fit',()=>viewport.zoom('fit')],['actual','프로그램 모니터: 100%','Program monitor: 100%',()=>viewport.zoom(1)],
      ['in','프로그램 모니터: 확대','Program monitor: zoom in',()=>viewport.step(1)],['out','프로그램 모니터: 축소','Program monitor: zoom out',()=>viewport.step(-1)],
      ['fullscreen','프로그램 모니터: 전체 화면','Program monitor: full screen',()=>controls.toggleFull()]])
      F.command({id:'monitor-view.'+id,ko,en,group:'view',keywords:'zoom 배율 확대 축소',run:()=>{void run();controls.sync();}});
    F.command({id:'monitor-view.guides',ko:'격자와 안내선…',en:'Grid and guides…',group:'view',keywords:'guide 가이드 safe area 안전 영역',run:()=>dialog.open()});
  },50);
})();
