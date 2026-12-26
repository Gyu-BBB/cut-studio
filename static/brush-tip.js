(() => {
  const SIZE=48, MAX_DABS=8192, LIMIT=80;
  const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
  function pressure(e){
    if(e.pointerType!=='pen'||!Number.isFinite(e.pressure))return 1;
    return Math.round(clamp(e.pressure,.01,1)*1000)/1000;
  }
  // The dispatched pen move may summarize several actual samples. Prefer one
  // complete, bounded coalesced list, never both list and parent or predictions.
  function movePoints(e,pointerId,point,remaining,previous){
    if(e.pointerId!==pointerId)return {points:[],limited:false};
    if(!Number.isInteger(remaining)||remaining<=0)return {points:[],limited:true};
    const valid=p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite)&&p[2]>=.01&&p[2]<=1;
    const fallback=()=>{const p=point(e);return {points:valid(p)?[p]:[],limited:false};};
    // Mouse/touch and browsers without the optional method retain their
    // one-dispatched-event behavior; never request predicted events.
    if(e.pointerType!=='pen'||typeof e.getCoalescedEvents!=='function')return fallback();
    let events;
    try{events=e.getCoalescedEvents();}catch{return fallback();}
    if(!Array.isArray(events)||!events.length||events.length>2000||!Number.isFinite(e.timeStamp))return fallback();
    let stamp=-Infinity;
    for(const sample of events){
      if(!sample||sample.pointerId!==pointerId||sample.pointerType!=='pen'||sample.isPrimary!==e.isPrimary||
        !Number.isFinite(sample.clientX)||!Number.isFinite(sample.clientY)||!Number.isFinite(sample.pressure)||
        sample.pressure<0||sample.pressure>1||!Number.isFinite(sample.timeStamp)||sample.timeStamp<stamp||sample.timeStamp>e.timeStamp)return fallback();
      stamp=sample.timeStamp;
    }
    const points=[];let last=previous;
    for(const sample of events){
      const p=point(sample);if(!valid(p))return fallback();
      // Same location but different pressure is still an actual sample.
      if(last&&p.every((v,i)=>v===last[i]))continue;
      if(points.length>=remaining)return {points,limited:true};
      points.push(p);last=p;
    }
    return {points,limited:false};
  }
  // Three explicitly authored integer radius responses at quarter pressure
  // intervals. Endpoints are fixed; mouse/touch still uses full radius.
  function customCurveValid(points){
    return Array.isArray(points)&&points.length===3&&[0,1,2].every(i=>Number.isInteger(points[i])&&points[i]>=0&&points[i]<=100&&(i===0||points[i]>=points[i-1]));
  }
  function customCurve(points,p){
    if(!customCurveValid(points)||!Number.isFinite(p)||p<0||p>1)throw new RangeError('Invalid custom pressure curve');
    const y=[0,...points,100],j=Math.min(3,Math.floor(p*4)),f=p*4-j;
    return (y[j]+(y[j+1]-y[j])*f)/100;
  }
  // Local saved-curve draft, bound to a single selected stroke and its tip.
  // Selecting Custom is not an edit until the explicit Apply action.
  function mountSavedCurve({select,panel,inputs,apply,getActive,canEdit,onChange,onError}){
    let selected=null,boundTip=null,draft=false,committedCurve=null,committedPoints=null;
    const preset=['soft','linear','firm'];
    const values=()=>inputs.map(input=>input.valueAsNumber);
    const equal=(a,b)=>Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&a.every((v,i)=>v===b[i]);
    function same(){
      return !!selected&&getActive()===selected&&selected.tip===boundTip&&boundTip.curve===committedCurve&&
        (committedCurve!=='custom'||equal(boundTip.curvePoints,committedPoints));
    }
    function refresh(){
      const enabled=same()&&canEdit();
      select.disabled=!enabled;
      panel.hidden=!same()||select.value!=='custom';
      apply.disabled=!enabled||panel.hidden;
      for(const input of inputs)input.disabled=apply.disabled;
    }
    function show(stroke,discard=false){
      if(discard||stroke!==selected||stroke?.tip!==boundTip||stroke&&!same()){
        selected=stroke?.tip?stroke:null;boundTip=selected?.tip??null;draft=false;
        committedCurve=boundTip?.curve??null;
        committedPoints=committedCurve==='custom'?boundTip.curvePoints.slice():null;
        select.value=committedCurve??'linear';
        const seed=committedPoints??[25,50,75];
        inputs.forEach((input,i)=>{input.value=String(seed[i]);});
      }
      refresh();
    }
    select.addEventListener('change',()=>{
      if(!same()||!canEdit()||select.disabled)return;
      if(select.value==='custom'){
        draft=committedCurve!=='custom';
        const seed=committedPoints??[25,50,75];
        inputs.forEach((input,i)=>{input.value=String(seed[i]);});
        refresh();return;
      }
      if(!preset.includes(select.value)){show(selected,true);return;}
      // Existing preset selections still edit immediately, discarding any
      // un-applied custom draft rather than leaking it into the native doc.
      boundTip.curve=select.value;delete boundTip.curvePoints;
      show(selected,true);onError(null);onChange();
    });
    apply.addEventListener('click',()=>{
      if(!same()||!canEdit()||apply.disabled||select.value!=='custom'||!draft&&committedCurve!=='custom')return;
      const points=values();
      if(!customCurveValid(points)){onError('invalid');return;}
      boundTip.curve='custom';boundTip.curvePoints=points.slice();
      show(selected,true);onError(null);onChange();
    });
    function commitIssue(){
      if(!selected)return getActive()?'pending':null;
      if(!same())return 'pending';
      if(draft){
        if(select.value==='custom'&&!customCurveValid(values()))return 'invalid';
        return 'pending';
      }
      if(select.value!==committedCurve)return 'pending';
      if(committedCurve!=='custom')return null;
      const points=values();
      if(!customCurveValid(points))return 'invalid';
      return !equal(points,committedPoints)?'pending':null;
    }
    show(null,true);
    return {show,refresh,commitIssue};
  }
  function radiusFor(s,p){
    const curved=s.tip.curve==='custom'?customCurve(s.tip.curvePoints,p):s.tip.curve==='soft'?Math.sqrt(p):s.tip.curve==='firm'?p*p:p;
    return s.width*.5*(.15+.85*curved);
  }
  function strokeState(s){
    const spacing=Math.max(1.5,s.width*s.tip.spacing);
    const limit=Math.min(MAX_DABS,Math.max(512,Math.floor(24000000/(s.width*s.width))));
    return {spacing,left:spacing,count:0,limit};
  }
  function walk(s,a,b,state,dab){
    const d=Math.hypot(b[0]-a[0],b[1]-a[1]);
    if(d<1e-8)return true;
    if(state.count>=state.limit)return false;
    let i=state.left;
    while(i<=d){
      const f=i/d;
      if(!dab(s,[a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f,a[2]+(b[2]-a[2])*f],state))return false;
      i+=state.spacing;
    }
    state.left=i-d;
    return true;
  }
  function inspect(s){
    const state=strokeState(s);
    let minRadius=Infinity,maxRadius=0,minX=Infinity,minY=Infinity,maxX=-Infinity,maxY=-Infinity,truncated=false;
    function dab(s,p,state){
      if(state.count>=state.limit)return false;
      const r=radiusFor(s,p[2]);minRadius=Math.min(minRadius,r);maxRadius=Math.max(maxRadius,r);
      minX=Math.min(minX,p[0]-r);minY=Math.min(minY,p[1]-r);maxX=Math.max(maxX,p[0]+r);maxY=Math.max(maxY,p[1]+r);
      state.count++;return true;
    }
    dab(s,s.points[0],state);
    s.points.slice(1).forEach((p,i)=>{if(!walk(s,s.points[i],p,state,dab))truncated=true;});
    const rnd=v=>Math.round(v*1000)/1000;
    return {pointCount:s.points.length,dabCount:state.count,spacingPx:rnd(state.spacing),minRadiusPx:rnd(minRadius),maxRadiusPx:rnd(maxRadius),
      boundsPx:[minX,minY,maxX,maxY].map(rnd),minPressure:Math.min(...s.points.map(p=>p[2])),maxPressure:Math.max(...s.points.map(p=>p[2])),
      widthPx:s.width,curve:s.tip.curve,...(s.tip.curve==='custom'?{curvePoints:s.tip.curvePoints.slice()}:{}),hardness:s.tip.hardness,texture:s.tip.texture,spacing:s.tip.spacing,truncated};
  }
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze({inspect,movePoints,pressure,customCurveValid,customCurve,mountSavedCurve});return;}
  function mount(ctx){
    const cache=new Map();
    function mask(s){
      const color=s.erase?'#ffffff':s.color;
      const bitmap=s.tip.bitmap;
      const id=bitmap?color+'/'+bitmap.width+'/'+bitmap.height+'/'+bitmap.alpha:color+'/'+s.tip.hardness+'/'+s.tip.texture;
      if(cache.has(id))return cache.get(id);
      if(cache.size>=LIMIT)cache.delete(cache.keys().next().value);
      const tile=document.createElement('canvas');tile.width=bitmap?.width??SIZE;tile.height=bitmap?.height??SIZE;
      const target=tile.getContext('2d'), data=target.createImageData(tile.width,tile.height), center=SIZE/2;
      const r=parseInt(color.slice(1,3),16),g=parseInt(color.slice(3,5),16),b=parseInt(color.slice(5,7),16);
      if(bitmap){
        const mask=atob(bitmap.alpha);
        for(let i=0;i<mask.length;i++){
          data.data[4*i]=r;data.data[4*i+1]=g;data.data[4*i+2]=b;data.data[4*i+3]=mask.charCodeAt(i);
        }
        target.putImageData(data,0,0);cache.set(id,tile);return tile;
      }
      const inner=s.tip.hardness*.98;
      for(let y=0;y<SIZE;y++)for(let x=0;x<SIZE;x++){
        const index=4*(y*SIZE+x), d=Math.hypot(x+.5-center,y+.5-center)/center;
        // Alpha edge profile and a fixed integer grain pattern: no random replay state.
        const edge=1-clamp((d-inner)/(1-inner),0,1);
        const hard=s.tip.hardness<.98?edge*edge*(3-2*edge):edge;
        const hash=((Math.imul(x+11,73856093)^Math.imul(y+29,19349663))>>>0)%97/96;
        const grain=s.tip.texture==='grain'?.30+.70*hash:1;
        data.data[index]=r;data.data[index+1]=g;data.data[index+2]=b;data.data[index+3]=Math.round(255*hard*grain);
      }
      target.putImageData(data,0,0);cache.set(id,tile);return tile;
    }
    function dab(s,point,state){
      if(state.count>=state.limit)return false;
      const radius=radiusFor(s,point[2]);
      ctx.globalCompositeOperation=s.erase?'destination-out':'source-over';
      const tile=mask(s);
      if(s.tip.bitmap){
        const scale=2*radius/Math.max(tile.width,tile.height),w=tile.width*scale,h=tile.height*scale;
        ctx.save();ctx.imageSmoothingEnabled=false;
        ctx.drawImage(tile,point[0]-w/2,point[1]-h/2,w,h);ctx.restore();
      }else ctx.drawImage(tile,point[0]-radius,point[1]-radius,2*radius,2*radius);
      state.count++;
      return true;
    }
    function start(s,pt){const state=strokeState(s);dab(s,pt,state);return state;}
    function line(s,a,b,state){return walk(s,a,b,state,dab);}
    return {start,line};
  }
  window.CutStudioBrushTip={mount,pressure,movePoints,customCurveValid,mountSavedCurve};
})();
