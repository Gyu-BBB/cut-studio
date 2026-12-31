// Inspector tools for the colour effects: the curve editor, matrix presets, a measure of the
// colour selection, the automatic balance analysis, the colour depth table and a command that
// burns the scope shown under the monitor (scopes.js) into the picture.
(() => {
  'use strict';
  const color=typeof module==='object'&&module.exports?require('./video-effects-color.js'):window.CutStudioColorEffects;
  const LINE=[[0,0],[255,255]];
  const clamp=(v,low,high)=>Math.min(high,Math.max(low,Math.round(v)));

  // -- Curve nodes
  const nodesOf=(effect,channel)=>color.validNodes(effect.nodes?.[channel])?effect.nodes[channel]:LINE;
  // A node keeps its place between its neighbours, so the inputs always increase.
  function moveNode(nodes,index,x,y){
    const low=index?nodes[index-1][0]+1:0,high=index<nodes.length-1?nodes[index+1][0]-1:255;
    return nodes.map((node,i)=>i===index?[clamp(x,low,high),clamp(y,0,255)]:node);
  }
  function addNode(nodes,x,y){
    x=clamp(x,0,255);
    if(nodes.length>=color.MAX_NODES||nodes.some(node=>node[0]===x))return null;
    const next=[...nodes,[x,clamp(y,0,255)]].sort((a,b)=>a[0]-b[0]);
    return {nodes:next,index:next.findIndex(node=>node[0]===x)};
  }
  // For the keyboard: a new node in the middle of the widest gap, on the curve.
  function splitGap(nodes,smooth=true){
    let at=0;
    for(let i=1;i<nodes.length-1;i++)if(nodes[i+1][0]-nodes[i][0]>nodes[at+1][0]-nodes[at][0])at=i;
    const x=(nodes[at][0]+nodes[at+1][0])>>1;
    return addNode(nodes,x,color.curve(nodes,smooth)(x));
  }
  const removeNode=(nodes,index)=>nodes.length>2?nodes.filter((_,i)=>i!==index):null;
  const isLine=nodes=>nodes[0][0]===0&&nodes.at(-1)[0]===255&&nodes.every(([x,y])=>x===y);
  // The effect with one channel replaced. A straight channel is not stored.
  function withNodes(effect,channel,nodes){
    const all={...effect.nodes};
    if(isLine(nodes))delete all[channel];else all[channel]=nodes;
    const next={...effect,nodes:all};
    if(!Object.keys(all).length)delete next.nodes;
    return next;
  }
  const CURVE_PRESETS=[['contrast','S자 대비','S-curve contrast',[[0,0],[64,48],[128,128],[192,208],[255,255]]],['soft','부드러운 대비','Soft contrast',[[0,16],[64,72],[128,128],[192,184],[255,240]]],
    ['bright','중간톤 밝게','Brighter midtones',[[0,0],[96,128],[255,255]]],['dark','중간톤 어둡게','Darker midtones',[[0,0],[160,128],[255,255]]],['invert','반전','Invert',[[0,255],[255,0]]]];

  // -- Matrix presets: nine factors by row, then offsets, in percent
  const MATRIX_PRESETS=[['identity','원래 색','Original colour',[100,0,0,0,100,0,0,0,100]],['gray','흑백 (BT.709 휘도)','Black and white (BT.709 luma)',[21,72,7,21,72,7,21,72,7]],
    ['sepia','세피아','Sepia',[39,77,19,35,69,17,27,53,13]],['swapRed','빨강 ↔ 파랑','Swap red and blue',[0,0,100,0,100,0,100,0,0]],['swapGreen','빨강 ↔ 초록','Swap red and green',[0,100,0,100,0,0,0,0,100]],
    ['cross','청록·주황 대비','Teal and orange',[130,-15,-15,0,95,5,-15,15,100]],['invert','색 반전','Invert colours',[-100,0,0,0,-100,0,0,0,-100],[100,100,100]]];
  function matrixPreset(name){
    const [,,,factors,offsets=[0,0,0]]=MATRIX_PRESETS.find(row=>row[0]===name),out={};
    color.COLORS.forEach((target,i)=>{
      ['Red','Green','Blue'].forEach((source,j)=>{out[target+'From'+source]=factors[i*3+j];});
      out[target+'Offset']=offsets[i];
    });
    return out;
  }
  // Share of the opaque picture inside a colour selection, in percent.
  function selectedShare(effect,data){
    const belongs=color.weight(effect);let full=0,edge=0,count=0;
    for(let i=0;i<data.length;i+=4){
      if(data[i+3]<128)continue;
      const w=belongs(data[i]/255,data[i+1]/255,data[i+2]/255);count++;
      if(w>=.999)full++;else if(w>.001)edge++;
    }
    return count?{full:full*100/count,edge:edge*100/count}:null;
  }

  // -- Automatic balance. Reads RGBA pixels and proposes fixed values; it applies nothing.
  const luminance=([r,g,b])=>.2126*r+.7152*g+.0722*b;
  function lab(rgb){
    const [r,g,b]=rgb.map(v=>color.toLinear(v/255)),f=t=>t>216/24389?Math.cbrt(t):(24389/27*t+16)/116;
    const x=f((.4124564*r+.3575761*g+.1804375*b)/.95047),y=f(.2126729*r+.7151522*g+.072175*b),z=f((.0193339*r+.119192*g+.9503041*b)/1.08883);
    return [116*y-16,500*(x-y),200*(y-z)];
  }
  const colorCast=rgb=>Math.hypot(...lab(rgb).slice(1));
  const colorDifference=(a,b)=>{const x=lab(a),y=lab(b);return Math.hypot(...x.map((v,i)=>v-y[i]));};
  const tenth=v=>Math.round(v*10)/10;
  function measure(pixels,neutral){
    const average=rows=>[0,1,2].map(c=>rows.reduce((n,p)=>n+p[c],0)/rows.length);
    return {mean:average(pixels).map(tenth),cast:tenth(colorCast(average(neutral.length?neutral:pixels))),
      dark:tenth(pixels.filter(p=>Math.min(...p)<=0).length*100/pixels.length),bright:tenth(pixels.filter(p=>Math.max(...p)>=255).length*100/pixels.length)};
  }
  const FAILURES={empty:['분석할 불투명한 화면이 없어요.','There is no opaque picture to analyse.'],dark:['화면이 너무 어두워 기준을 찾지 못했어요.','The picture is too dark to analyse.'],
    clipped:['대부분의 화소가 이미 잘려 있어 기준을 찾지 못했어요.','Most pixels are already clipped.'],
    cast:['중성 회색으로 볼 부분을 찾지 못했어요. 한 가지 색이 화면을 채운 것 같아요. 값을 직접 조절하거나 회색이 보이는 프레임에서 다시 분석하세요.','No neutral gray was found; one colour seems to fill the picture. Set the values yourself, or analyse a frame that shows something gray.']};
  function estimate(data,{balance=true,exposure=true,points=true}={},current=null){
    const pixels=[];
    for(let i=0;i<data.length;i+=4)if(data[i+3]>=128)pixels.push([data[i],data[i+1],data[i+2]]);
    const fail=reason=>({ok:false,reason,message:FAILURES[reason]});
    if(pixels.length<64)return fail('empty');
    const linear=pixels.map(p=>p.map(v=>color.toLinear(v/255)));
    if(linear.reduce((n,p)=>n+luminance(p),0)/linear.length<.0008)return fail('dark');
    const usable=linear.filter((p,i)=>Math.max(...pixels[i])<=250&&luminance(p)>.002);
    if(usable.length<pixels.length*.05)return fail('clipped');
    // Average the colour of near-gray pixels, tightening "near" as the gains settle.
    let gains=[1,1,1],share=0;
    const near=(p,limit)=>{const v=p.map((x,c)=>x*gains[c]),mean=(v[0]+v[1]+v[2])/3;return v.every(x=>Math.abs(x-mean)<=mean*limit);};
    if(balance){
      for(const limit of [.9,.9,.6,.4,.25,.15,.15,.15]){
        const sum=[0,0,0];let count=0;
        for(const p of usable)if(near(p,limit)){const total=p[0]+p[1]+p[2];count++;for(let c=0;c<3;c++)sum[c]+=p[c]/total;}
        share=count/usable.length;
        if(!count)break;
        gains=[sum[1]/sum[0],1,sum[1]/sum[2]];
      }
      if(share<.03||Math.max(...gains)/Math.min(...gains)>3.2)return fail('cast');
    }
    const scale=luminance(gains);gains=gains.map(g=>g/scale);
    const values={redGain:100,greenGain:100,blueGain:100,exposure:0,blackPoint:0,whitePoint:100};
    if(balance)color.COLORS.forEach((c,i)=>{values[c+'Gain']=Math.min(400,Math.max(10,tenth(gains[i]*100)));});
    const levels=linear.map(p=>luminance(p.map((v,c)=>v*gains[c]))).sort((a,b)=>a-b),at=f=>levels[Math.min(levels.length-1,Math.floor(levels.length*f))];
    if(exposure){
      // Bring the average brightness to middle gray, but keep the brightest 1% below white.
      const average=Math.exp(levels.reduce((n,v)=>n+Math.log(Math.max(v,.0005)),0)/levels.length);
      const wanted=Math.min(Math.log2(.18/average),Math.max(0,Math.log2(.95/Math.max(at(.99),1e-6))));
      values.exposure=Math.round(Math.min(2,Math.max(-2,wanted))*100)/100;
    }
    if(points){
      const shown=v=>100*color.toCode(v*2**values.exposure),low=shown(at(.005)),high=shown(at(.995));
      // A nearly flat picture has no black and white to stretch to.
      if(high-low>=15){values.blackPoint=tenth(Math.min(25,low));values.whitePoint=tenth(Math.max(60,high));}
    }
    const gray=pixels.map((_,i)=>i).filter(i=>luminance(linear[i])>.002&&near(linear[i],.15));
    const result=settings=>{
      const tables=settings&&color.balanceTables(settings),shown=tables?pixels.map(p=>p.map((v,c)=>tables[c][v])):pixels;
      return measure(shown,gray.map(i=>shown[i]));
    };
    return {ok:true,values,confidence:balance?Math.round(Math.min(1,share/.3)*100):null,before:result(null),current:result(current),after:result(values)};
  }

  const api=Object.freeze({nodesOf,moveNode,addNode,splitGap,removeNode,withNodes,CURVE_PRESETS,MATRIX_PRESETS,matrixPreset,selectedShare,estimate,colorCast,colorDifference});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}

  const F=window.CutStudioFeatures;
  F.register('color-tools',host=>{
    const ui=F.ui,t=host.text,{node}=ui;
    ui.style('color-tools',`
.color-tool{display:grid;gap:7px;min-width:0;padding:8px;border:1px solid #3a3d49;border-radius:8px;background:#181a22}
.color-tool p{margin:0;font-size:11px;line-height:1.45;color:var(--muted)}
.color-tool label{grid-template-columns:auto minmax(110px,1fr)}
.color-tool .color-row{display:flex;flex-wrap:wrap;gap:5px;align-items:center}
.color-tool .color-row label{display:flex;gap:4px;align-items:center;font-size:11px}
.color-tool input[type=number]{width:62px}
.color-tool button{padding:4px 8px;font-size:11px}
.color-tool button[aria-pressed=true]{background:#33304f;border-color:#a993f7}
.color-tool .color-curve-graph{display:block;width:100%;height:auto;max-width:280px;aspect-ratio:1;margin:auto;background:#11131a;border:1px solid #4b5166;border-radius:6px;touch-action:none;cursor:crosshair}
.color-curve-graph g{outline:none;cursor:grab}
.color-curve-graph g circle{fill:#11131a;stroke:currentColor;stroke-width:2.5}
.color-curve-graph g[aria-current=true] circle{fill:currentColor}
.color-curve-graph g:focus-visible .ring{stroke:var(--accent);stroke-width:2.5}
.color-tool table{border-collapse:collapse;font-size:11px}.color-tool :is(td,th){padding:2px 7px;border-bottom:1px solid #343742;text-align:start}
.color-support{width:100%;border-collapse:collapse}.color-support :is(td,th){padding:6px 8px;border-bottom:1px solid #343742;text-align:start;vertical-align:top}
`);
    const NAMES={rgb:['전체','RGB'],red:['빨강','Red'],green:['초록','Green'],blue:['파랑','Blue'],luma:['휘도','Luma']};
    const INK={rgb:'#e8ebf5',red:'#ff7582',green:'#7efaad',blue:'#8bafff',luma:'#ffd97a'};
    const remembered=new Map();   // what each curve editor had open: {channel, index, focus}
    let draft=null;               // {clipId, index, nodes}: curve shown while a node is being moved
    F.addFilter('clipEffects',(effects,clip)=>draft&&clip.id===draft.clipId?effects?.map((f,i)=>i===draft.index&&f.type==='toneCurves'?{...f,nodes:draft.nodes}:f):effects,10);
    F.on('loading',()=>{draft=null;remembered.clear();});

    // The picture that reaches effect `index` of a clip at the playhead, as reduced RGBA pixels.
    function clipPicture(clipId,index){
      const clip=host.project.clips.find(c=>c.id===clipId),time=host.playhead;
      if(!clip||time<clip.start-1e-6||time>=clip.start+clip.duration-1e-6)return {error:t('재생 헤드를 이 클립 위로 옮긴 뒤 다시 누르세요.','Move the playhead onto this clip and try again.')};
      const media=host.sourceMedia(clip),width=media?.naturalWidth||media?.videoWidth,height=media?.naturalHeight||media?.videoHeight;
      if(!width||media.seeking||media instanceof HTMLVideoElement&&media.readyState<2)return {error:t('화면을 아직 읽는 중이에요. 잠시 뒤 다시 누르세요.','The picture is still loading. Try again in a moment.')};
      const {project}=host,fx=window.CutStudioFx,earlier=clip.effects.slice(0,index).filter(f=>fx.effective(f));
      let shown=clip.lutId?window.CutStudioLut?.apply(clip.lutId,media,width,height,()=>{})??media:media;
      if(clip.lutId&&shown===media)return {error:t('LUT를 아직 읽는 중이에요. 잠시 뒤 다시 누르세요.','The LUT is still loading. Try again in a moment.')};
      if(earlier.length){
        const input=shown;
        shown=fx.apply(input,width,height,Math.min(project.width/width,project.height/height)*clip.scale,earlier,undefined,Math.max(0,Math.round((time-clip.start)*project.fps)),{fps:project.fps,clip});
        if(shown===input)return {error:t('앞에 있는 효과를 미리보기로 계산하지 못해 분석할 수 없어요.','An earlier effect cannot be previewed, so this picture cannot be analysed.')};
      }
      const small=document.createElement('canvas');[small.width,small.height]=color.ANALYSIS;
      const draw=small.getContext('2d',{willReadFrequently:true});draw.imageSmoothingQuality='high';draw.drawImage(shown,0,0,small.width,small.height);
      return {data:draw.getImageData(0,0,small.width,small.height).data};
    }

    // The tools sit above the plain fields of the same effect.
    const tool=(row,...children)=>{const box=node('div','color-tool'),field=row.querySelector('[data-fx-field]')?.closest('label');box.append(...children);if(field)field.before(box);else row.append(box);return box;};
    const line=(...children)=>{const box=node('div','color-row');box.append(...children);return box;};
    const choose=(label,rows,run)=>{
      const pick=ui.select([['',t('고르기','Choose')],...rows.map(([value,ko,en])=>[value,t(ko,en)])],'');
      pick.addEventListener('change',()=>{if(pick.value)run(pick.value);});
      return ui.field(label,pick);
    };

    function curveEditor(row,effect,place){
      const {key,save,preview}=place,state=remembered.get(key)??{channel:'rgb',index:0,focus:false};remembered.set(key,state);
      const smooth=effect.interpolation!=='linear',box=tool(row);
      let nodes=nodesOf(effect,state.channel),moving=false;
      state.index=Math.min(state.index,nodes.length-1);
      const SVG='http://www.w3.org/2000/svg',shape=(name,attrs)=>{const n=document.createElementNS(SVG,name);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,v);return n;};
      const tabs=node('div','color-row');tabs.setAttribute('role','group');tabs.setAttribute('aria-label',t('곡선 채널','Curve channel'));
      for(const channel of color.CHANNELS){
        const changed=!isLine(nodesOf(effect,channel)),b=ui.button(t(...NAMES[channel])+(changed?' ●':''),()=>{state.channel=channel;state.index=0;state.focus=false;redraw();tabs.querySelector('[aria-pressed=true]')?.focus();});
        if(changed)b.title=t('이 채널의 곡선이 바뀌어 있어요','This channel has a changed curve');
        b.dataset.channel=channel;tabs.append(b);
      }
      const graph=shape('svg',{viewBox:'-9 -9 273 273',class:'color-curve-graph',role:'group'});
      const path=shape('path',{fill:'none','stroke-width':2.5}),dots=shape('g',{});
      graph.append(shape('path',{d:'M0 0H255V255H0Z M64 0V255 M128 0V255 M191 0V255 M0 64H255 M0 128H255 M0 191H255',stroke:'#333748',fill:'none'}),shape('path',{d:'M0 255L255 0',stroke:'#5a6078','stroke-dasharray':'5 5',fill:'none'}),path,dots);
      const inputX=ui.input('number','',{min:0,max:255,step:1}),inputY=ui.input('number','',{min:0,max:255,step:1}),where=node('p');where.setAttribute('role','status');
      const add=ui.button(t('점 추가','Add node'),()=>commit(splitGap(nodes,smooth))),remove=ui.button(t('점 삭제','Delete node'),()=>drop());
      const reset=ui.button(t('채널 초기화','Reset channel'),()=>commit({nodes:LINE,index:0}));
      const at=ev=>{const p=new DOMPoint(ev.clientX,ev.clientY).matrixTransform(graph.getScreenCTM().inverse());return [p.x,255-p.y];};
      function draw(){
        const fn=color.curve(nodes,smooth);
        path.setAttribute('d',Array.from({length:256},(_,x)=>(x?'L':'M')+x+' '+(255-fn(x)).toFixed(2)).join(''));
        const [x,y]=nodes[state.index];
        [...dots.children].forEach((dot,i)=>{
          const [px,py]=nodes[i];dot.setAttribute('transform','translate('+px+' '+(255-py)+')');
          dot.setAttribute('aria-current',String(i===state.index));dot.setAttribute('aria-valuenow',py);
          dot.setAttribute('aria-valuetext',t('입력 '+px+', 출력 '+py,'input '+px+', output '+py));
        });
        inputX.value=x;inputY.value=y;
        where.textContent=t('점 '+(state.index+1)+'/'+nodes.length+' · 입력 '+x+' → 출력 '+y,'Node '+(state.index+1)+' of '+nodes.length+' · input '+x+' → output '+y);
      }
      function redraw(next=nodesOf(effect,state.channel)){
        nodes=next;state.index=Math.min(state.index,nodes.length-1);
        for(const b of tabs.children)b.setAttribute('aria-pressed',String(b.dataset.channel===state.channel));
        graph.setAttribute('aria-label',t(NAMES[state.channel][0]+' 곡선',NAMES[state.channel][1]+' curve'));path.setAttribute('stroke',INK[state.channel]);graph.style.color=INK[state.channel];
        dots.replaceChildren(...nodes.map((_,i)=>{
          const dot=shape('g',{tabindex:0,role:'slider','aria-valuemin':0,'aria-valuemax':255,'aria-orientation':'vertical','aria-label':t('점 '+(i+1),'Node '+(i+1))});
          dot.append(shape('circle',{r:13,class:'ring',style:'fill:transparent;stroke-width:0'}),shape('circle',{r:5.5}));
          dot.addEventListener('focus',()=>{if(!moving){state.index=i;draw();}});
          dot.addEventListener('keydown',ev=>keys(ev,i));
          dot.addEventListener('keyup',()=>{if(moving==='keys')finish(true);});
          dot.addEventListener('blur',()=>{if(moving==='keys')finish(true);});
          return dot;
        }));
        add.disabled=nodes.length>=color.MAX_NODES;remove.disabled=nodes.length<=2;reset.disabled=isLine(nodes);
        draw();
      }
      function show(next){nodes=next;draw();preview(withNodes(effect,state.channel,nodes).nodes??{});}
      function finish(focus=false){
        const changed=JSON.stringify(nodesOf(effect,state.channel))!==JSON.stringify(nodes);
        moving=false;state.focus=focus;
        if(changed&&save(f=>withNodes(f,state.channel,nodes),['곡선 점 변경','Change curve node']))return;
        state.focus=false;preview(null);redraw();
      }
      function commit(change){
        if(!change)return;
        nodes=change.nodes;state.index=change.index;finish(true);
      }
      function drop(){const next=removeNode(nodes,state.index);if(next)commit({nodes:next,index:Math.max(0,state.index-1)});}
      function keys(ev,i){
        const step=ev.shiftKey?10:1,move={ArrowLeft:[-step,0],ArrowRight:[step,0],ArrowUp:[0,step],ArrowDown:[0,-step]}[ev.key];
        if(ev.metaKey||ev.ctrlKey||ev.altKey||!move&&!['Delete','Backspace','Insert'].includes(ev.key))return;
        ev.preventDefault();ev.stopPropagation();state.index=i;
        if(move){moving='keys';show(moveNode(nodes,i,nodes[i][0]+move[0],nodes[i][1]+move[1]));}
        else if(ev.key==='Insert')commit(splitGap(nodes,smooth));
        else drop();
      }
      graph.addEventListener('pointerdown',ev=>{
        if(ev.button||moving)return;
        ev.preventDefault();
        const [x,y]=at(ev),reach=(ev.pointerType==='touch'?24:13)*273/graph.getBoundingClientRect().width;
        let best=-1,distance=reach;
        nodes.forEach(([nx,ny],i)=>{const d=Math.hypot(nx-x,ny-y);if(d<=distance){best=i;distance=d;}});
        if(best<0){
          const added=addNode(nodes,x,y);
          if(!added)return host.notify(nodes.length>=color.MAX_NODES?t('채널마다 점은 16개까지 쓸 수 있어요.','A channel holds up to 16 nodes.'):t('같은 입력값에 이미 점이 있어요.','That input value already has a node.'),true);
          state.index=added.index;redraw(added.nodes);
        }else state.index=best;
        moving='pointer';graph.setPointerCapture(ev.pointerId);show(nodes);
      });
      graph.addEventListener('pointermove',ev=>{if(moving==='pointer')show(moveNode(nodes,state.index,...at(ev)));});
      graph.addEventListener('pointerup',()=>{if(moving==='pointer')finish(true);});
      graph.addEventListener('pointercancel',()=>{if(moving==='pointer'){moving=false;preview(null);redraw();}});
      for(const input of [inputX,inputY])input.addEventListener('change',()=>{
        if(!Number.isFinite(input.valueAsNumber))return draw();
        nodes=moveNode(nodes,state.index,inputX.valueAsNumber,inputY.valueAsNumber);finish();
      });
      const presets=choose(t('곡선 프리셋','Curve preset'),CURVE_PRESETS,name=>commit({nodes:CURVE_PRESETS.find(p=>p[0]===name)[3],index:0}));
      box.append(tabs,graph,where,line(ui.field(t('입력','Input'),inputX),ui.field(t('출력','Output'),inputY),add,remove,reset),presets,
        node('p',null,t('빈 곳을 누르면 점이 생기고, 끌면 옮겨져요. 점에 초점을 두고 방향키로 1, Shift+방향키로 10씩 옮기고 Delete로 지워요.','Click an empty place to add a node and drag to move it. With a node focused, the arrow keys move it by 1, Shift+arrow by 10, and Delete removes it.')));
      redraw();
      if(state.focus){state.focus=false;dots.children[state.index]?.focus({preventScroll:true});}
    }

    function matrixTool(row,effect,{save}){
      const reach=color.matrixReach(color.matrixRows(effect)),cut=reach.map(([low,high],i)=>low<0||high>255?t(...NAMES[color.COLORS[i]])+' '+low+'…'+high:'').filter(Boolean);
      tool(row,choose(t('매트릭스 프리셋','Matrix preset'),MATRIX_PRESETS,name=>save(f=>({...f,...matrixPreset(name)}),['매트릭스 프리셋 적용','Apply matrix preset'])),
        node('p',null,cut.length?t('이 계수로는 출력이 범위를 벗어날 수 있어요. 0보다 작거나 255보다 큰 값은 잘려요: ','These factors can leave the range; values below 0 or above 255 are cut: ')+cut.join(', ')
          :t('이 계수로는 어떤 색도 0–255를 벗어나지 않아요.','No colour leaves 0–255 with these factors.')));
    }

    const HUES=[['0','빨강','Red'],['60','노랑','Yellow'],['120','초록','Green'],['180','청록','Cyan'],['240','파랑','Blue'],['300','자홍','Magenta'],['skin','피부색','Skin tones'],['all','모든 색','Every colour']];
    function selectiveTool(row,effect,{save,picture}){
      const status=node('p');status.setAttribute('role','status');
      const pick=name=>save(f=>({...f,...(name==='skin'?{hue:22,hueWidth:36,hueSoft:14,satMin:12}:name==='all'?{hueWidth:360,satMin:0}:{hue:Number(name),hueWidth:60,hueSoft:20,satMin:10})}),['선택할 색상 변경','Change the selected colour']);
      const count=ui.button(t('선택 비율 측정','Measure the selection'),()=>{
        const shot=picture(),share=shot.data&&selectedShare(effect,shot.data);
        status.textContent=shot.error??(share?t('현재 프레임의 '+share.full.toFixed(1)+'%가 완전히, '+share.edge.toFixed(1)+'%가 부드러운 경계로 선택돼요.',share.full.toFixed(1)+'% of this frame is fully selected and '+share.edge.toFixed(1)+'% lies on the soft edge.'):t(...FAILURES.empty));
      });
      tool(row,choose(t('색상 빠른 선택','Quick hue'),HUES,pick),line(count),status);
    }

    function balanceTool(row,effect,{save,picture}){
      const box=tool(row),parts=[['balance','화이트밸런스','White balance'],['exposure','노출','Exposure'],['points','검정·흰색 포인트','Black and white point']].map(([key,ko,en])=>[key,ui.input('checkbox',true),t(ko,en)]);
      const result=node('div');result.setAttribute('role','status');
      const analyse=ui.button(t('현재 프레임 분석','Analyse this frame'),()=>{
        result.replaceChildren();
        const wants=Object.fromEntries(parts.map(([key,input])=>[key,input.checked]));
        if(!Object.values(wants).some(Boolean))return result.append(node('p',null,t('분석할 항목을 하나 이상 고르세요.','Choose at least one item to analyse.')));
        if(host.playing)host.stop();
        const shot=picture(),found=shot.data&&estimate(shot.data,wants,effect);
        if(!found?.ok)return result.append(node('p',null,shot.error??t(...found.message)+' '+t('값은 바꾸지 않았어요.','Nothing was changed.')));
        const table=node('table'),head=node('tr');
        for(const text of ['',t('효과 전','Without the effect'),t('지금 설정','Current settings'),t('분석한 값','Analysed values')])head.append(node('th',null,text));
        table.append(head);
        for(const [name,read] of [[t('평균 RGB','Mean RGB'),m=>m.mean.join(' / ')],[t('회색의 색 치우침 (ΔE)','Colour cast of gray (ΔE)'),m=>m.cast],[t('검정에서 잘린 화소','Pixels cut at black'),m=>m.dark+'%'],[t('흰색에서 잘린 화소','Pixels cut at white'),m=>m.bright+'%']]){
          const tr=node('tr');tr.append(node('th',null,name),...[found.before,found.current,found.after].map(m=>node('td',null,String(read(m)))));table.append(tr);
        }
        const chosen={...(wants.balance?{redGain:found.values.redGain,greenGain:found.values.greenGain,blueGain:found.values.blueGain}:{}),
          ...(wants.exposure?{exposure:found.values.exposure}:{}),...(wants.points?{blackPoint:found.values.blackPoint,whitePoint:found.values.whitePoint}:{})};
        const labels=window.CutStudioEffectRegistry.get('autoBalance').params;
        result.append(table,node('p',null,Object.entries(chosen).map(([k,v])=>t(labels[k].ko,labels[k].en)+' '+v+labels[k].unit).join(' · ')));
        if(found.confidence!=null)result.append(node('p',null,t('회색 추정 신뢰도 '+found.confidence+'%'+(found.confidence<50?' · 낮으니 결과를 눈으로 확인하세요.':''),'Confidence of the gray estimate: '+found.confidence+'%'+(found.confidence<50?' · low, so check the result by eye.':''))));
        result.append(ui.button(t('이 값 적용','Use these values'),()=>save(f=>({...f,...chosen}),['자동 분석 값 적용','Apply analysed values']),{primary:true}));
      });
      box.append(line(...parts.map(([,input,text])=>ui.field(text,input,{inline:true}))),line(analyse),result,
        node('p',null,t('분석은 값을 제안만 해요. 적용한 뒤에도 아래 숫자를 직접 고칠 수 있어요.','The analysis only proposes values. You can still edit the numbers below after applying them.')));
    }

    // Pixel formats such as yuv420p10le and p010le name bits per channel; rgb48be and rgba64be name bits per pixel.
    const deep=clip=>{const bits=/(10|12|14|16|48|64)(?:le|be)$/.exec(host.sourceOf(clip)?.sourceColor?.pix_fmt??'')?.[1];return bits>16?16:bits;};
    const TOOLS={toneCurves:curveEditor,colorMatrix:matrixTool,selectiveColor:selectiveTool,autoBalance:balanceTool};
    // Adds the tools to the effect rows inside `root`. `write(index, change, label)` stores
    // change(effect) as one undo step; `picture(index)` returns {data} or {error};
    // `preview(index, nodes | null)` shows unsaved curve nodes; `depth` is the bit depth of a
    // source above 8 bits. Other effect lists may call it too.
    function enhance(root,effects,{id,write,picture,preview,depth=null}){
      const rows=[...root.querySelectorAll('.fx-row')];let next=0,warned=false;
      (effects??[]).forEach((effect,index)=>{
        if(!window.CutStudioFx.create(effect.type))return;
        const row=rows[next++],build=TOOLS[effect.type];
        if(row?.dataset.fxType!==effect.type||row.querySelector('.color-tool'))return;
        if(depth&&!warned&&color.EFFECTS.some(def=>def.type===effect.type)){
          warned=true;
          tool(row,node('p',null,t('이 원본은 '+depth+'비트지만 효과는 8비트 RGB로 처리해요. 기능 메뉴의 "색 깊이·색공간 지원 표"를 확인하세요.','This source has '+depth+' bits, but effects are processed in 8-bit RGB. See "Colour depth and space support" in the feature menu.')));
        }
        if(!build)return;
        build(row,window.CutStudioEffectRegistry.normalize(effect),{key:id+':'+index,save:(change,label)=>write(index,change,label),picture:()=>picture(index),preview:nodes=>preview(index,nodes)});
      });
    }
    window.CutStudioColorTools=Object.freeze({enhance});
    F.on('inspector',({root,clip})=>{
      draft=null;
      if(!clip?.effects?.length||!root)return;
      const clipId=clip.id,types=clip.effects.map(f=>f.type);
      enhance(root,clip.effects,{id:clipId,depth:deep(clip),picture:index=>clipPicture(clipId,index),
        preview(index,nodes){draft=nodes&&{clipId,index,nodes};host.redraw();},
        write(index,change,label){
          const current=host.project.clips.find(c=>c.id===clipId);
          if(!current||host.clipLocked(current)||current.effects?.[index]?.type!==types[index]){host.notify(t('클립이나 효과가 바뀌어 적용하지 않았어요.','The clip or effect changed, so nothing was applied.'),true);return false;}
          host.mutate(()=>{const target=host.project.clips.find(c=>c.id===clipId);target.effects=target.effects.map((f,i)=>i===index?change(f):f);},label);
          return true;
        }});
    });

    const visualClip=()=>{const c=host.project.clips.find(x=>x.id===host.selected);return c&&['video','image'].includes(c.kind)&&!host.clipLocked(c)&&!host.groupOf(c)&&(c.effects?.length??0)<8?c:null;};
    F.command({id:'color.burn-scope',group:'effects',ko:'지금 보는 스코프를 영상에 기록',en:'Burn the shown scope into the picture',keywords:'waveform vectorscope histogram parade 파형 벡터스코프 히스토그램 퍼레이드 오버레이',enabled:()=>!!visualClip(),
      run(){
        const clip=visualClip(),scope={luma:'waveform',rgb:'parade',hist:'histogram',vector:'vectorscope'}[document.getElementById('cs-scopes-mode')?.value]??'waveform';
        host.mutate(()=>{const target=host.project.clips.find(c=>c.id===clip.id);target.effects=[...(target.effects??[]),{...window.CutStudioFx.create('scopeOverlay'),scope}];},['색상 분석 오버레이 추가','Add burned-in scope']);
        host.notify(t('선택한 클립에 색상 분석 오버레이를 추가했어요. 위치와 크기는 효과 스택에서 바꿔요.','Added the burned-in scope to the selected clip. Change its place and size in the effect stack.'));
      }});

    const support=ui.dialog({id:'color-support',ko:'색 깊이·색공간 지원 표',en:'Colour depth and colour space support',wide:true,async build(body,dialog){
      dialog.say(t('지원 정보를 읽고 있어요.','Reading the support information.'));
      let table;
      try{table=await host.json('/api/x/color/support');}catch(error){dialog.say(error.message,true);return;}
      if(!body.isConnected||body.childElementCount)return;
      dialog.say('');
      for(const section of table.sections){
        const grid=node('table','color-support'),head=node('tr');body.append(node('h3',null,t(...section.title)));
        for(const title of section.columns)head.append(node('th',null,t(...title)));
        grid.append(head);
        for(const cells of section.rows){const tr=node('tr');cells.forEach((cell,i)=>tr.append(node(i?'td':'th',null,t(...cell))));grid.append(tr);}
        body.append(grid);
      }
      for(const note of table.notes)body.append(node('p',null,t(...note)));
    }});
    F.command({id:'color.support',group:'effects',ko:'색 깊이·색공간 지원 표',en:'Colour depth and space support',keywords:'10bit 8bit BT.601 BT.709 BT.2020 HDR 비트 깊이 색역',run:support.open});
  });
})();
