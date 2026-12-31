// Keying, matte and alpha effects: colour-model key, matte refinement, alpha and channel
// operations, the mask start/apply pair and an external matte from the media bin.
// video_effects_key.py holds the same tables and formulas for the export.
//
// Each effect has a shader for the preview and the same arithmetic in `pixels`, which runs
// when WebGL is missing and lets the tests compare this file with FFmpeg.
(() => {
  'use strict';
  const inNode=typeof module==='object'&&module.exports;
  const registry=inNode?require('./effect-registry.js'):window.CutStudioEffectRegistry;
  const round=x=>Math.floor(x+.5),unit=x=>x<0?0:x>1?1:x;
  const LUMA=[.2126,.7152,.0722];
  const CHROMA_SCALE=.9973,CHROMA_U=[-.11426,-.38439,.49865],CHROMA_V=[.49865,-.45293,-.04572];
  const HUE_U=[.4974,-.2487,-.2487],HUE_V=[0,.43076,-.43076],RGB_DIAGONAL=441.6729559;
  const HUE_FLOOR=.001; // Angles are rounded, so an exact match needs a little room.
  const number=(ko,en,min,max,step,value,unitName='%')=>({ko,en,min,max,step,value,unit:unitName});
  const toggle=(ko,en)=>({ko,en,kind:'toggle',value:false});
  const select=(ko,en,value,choices)=>({ko,en,kind:'select',value,choices});

  // -- Pure helpers ----------------------------------------------------------
  const rgbOf=hex=>[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16));
  const project=(row,r,g,b,offset)=>Math.min(255,Math.max(0,round(r*row[0])+round(g*row[1])+round(b*row[2])+offset));
  // Percent as an 8-bit code. Limits compare in codes, so all sides agree on an exact hit.
  const percent=v=>v*255/100;
  const ramp=(distance,start,soft)=>soft?unit((distance-start)/soft):distance>start?1:0;
  // Matte code of one opaque colour: 255 keeps the pixel, 0 removes it. Inversion comes later.
  function keyCode(f){
    const start=f.keyRange/100,soft=f.keySoft/100,key=rgbOf(f.keyColor),code=x=>Math.floor(255*x);
    if(f.keyModel==='rgb')return (r,g,b)=>code(ramp(Math.hypot(r-key[0],g-key[1],b-key[2])/RGB_DIAGONAL,Math.max(.00001,start),soft));
    if(f.keyModel==='luma'){
      const low=percent(Math.min(f.lumaLow,f.lumaHigh)),high=percent(Math.max(f.lumaLow,f.lumaHigh));
      return (r,g,b)=>{const y=project(LUMA,r,g,b,0);return code(ramp(Math.max(low-y,y-high,0)/255,0,soft));};
    }
    const hue=f.keyModel==='hue',[rowU,rowV]=hue?[HUE_U,HUE_V]:[CHROMA_U,CHROMA_V];
    const ku=project(rowU,...key,128),kv=project(rowV,...key,128);
    if(!hue)return (r,g,b)=>code(ramp(Math.hypot(project(rowU,r,g,b,128)-ku,project(rowV,r,g,b,128)-kv)/(255*CHROMA_SCALE),start,soft));
    if(Math.hypot(ku-128,kv-128)/(255*HUE_U[0])<.02)return ()=>255; // A grey key colour has no hue.
    const angle=Math.atan2(kv-128,ku-128);
    return (r,g,b)=>{
      const x=project(rowU,r,g,b,128)-128,y=project(rowV,r,g,b,128)-128,turn=Math.abs(Math.atan2(y,x)-angle);
      const near=ramp(Math.min(turn,2*Math.PI-turn)/Math.PI,Math.max(HUE_FLOOR,start),soft),vivid=unit((Math.hypot(x,y)/(255*HUE_U[0])-f.keySaturation/100)/.1);
      return code(1-(1-near)*vivid);
    };
  }
  const levelCode=(low,high,gamma=1)=>v=>high<=low?(v>=low?255:0):round(255*Math.pow(unit((v-low)/(high-low)),1/gamma));
  const CHANNEL={luma:[...LUMA,0],red:[1,0,0,0],green:[0,1,0,0],blue:[0,0,1,0],alpha:[0,0,0,1]};
  const channelCode=(row,r,g,b,a)=>row[3]?a:project(row,r,g,b,0);
  const MODES={replace:(t,s)=>s,multiply:(t,s)=>t*s/255,add:(t,s)=>Math.min(255,t+s),subtract:(t,s)=>Math.max(0,t-s),minimum:Math.min,maximum:Math.max};
  // Mask value 0..1 at a pixel centre. Lengths are pixels of the given frame.
  function maskShape(f,width,height){
    const a=Math.max(.001,f.maskWidth/200*width),b=Math.max(.001,f.maskHeight/200*height),angle=f.maskAngle*Math.PI/180;
    const cos=Math.cos(angle),sin=Math.sin(angle),cx=f.maskX/100*width,cy=f.maskY/100*height,feather=f.maskFeather/100*Math.min(width,height);
    return (px,py)=>{
      const x=px+.5-cx,y=py+.5-cy,u=x*cos+y*sin,v=y*cos-x*sin;
      const edge=f.maskSource==='ellipse'?(Math.hypot(u/a,v/b)-1)*Math.min(a,b):Math.max(Math.abs(u)-a,Math.abs(v)-b);
      const inside=feather?unit(.5-edge/feather):edge<=0?1:0;
      return f.maskInvert?1-inside:inside;
    };
  }
  function maskCodes(f,data,width,height){
    const out=new Uint8ClampedArray(width*height),amount=255*f.maskAmount/100;
    if(f.maskSource==='luma'||f.maskSource==='alpha'){
      const row=CHANNEL[f.maskSource],low=percent(f.maskLow),high=percent(f.maskHigh);
      for(let i=0,p=0;p<out.length;p++,i+=4){
        const v=channelCode(row,data[i],data[i+1],data[i+2],data[i+3]),value=high>low?unit((v-low)/(high-low)):v>=low?1:0;
        out[p]=round(amount*(f.maskInvert?1-value:value));
      }
    }else{
      const at=maskShape(f,width,height);
      for(let y=0,p=0;y<height;y++)for(let x=0;x<width;x++,p++)out[p]=round(amount*at(x,y));
    }
    return out;
  }
  // Filters the alpha channel along rows, then columns: largest or smallest value, or weighted sum.
  function alphaPass(data,width,height,taps,combine){
    const reach=(taps.length-1)/2,line=new Float64Array(Math.max(width,height));
    for(const [count,length,step,jump] of [[height,width,4,width*4],[width,height,width*4,4]])
      for(let k=0;k<count;k++){
        const base=k*jump+3;
        for(let i=0;i<length;i++)line[i]=data[base+i*step];
        for(let i=0;i<length;i++){
          let v=combine(null,0,0);
          for(let t=-reach;t<=reach;t++)v=combine(v,line[Math.min(length-1,Math.max(0,i+t))],taps[t+reach]);
          data[base+i*step]=round(v);
        }
      }
  }
  const box=n=>Array(2*n+1).fill(1);
  function gaussian(sigma){
    const reach=Math.min(60,Math.ceil(sigma*3)),taps=Array.from({length:2*reach+1},(_,i)=>Math.exp(-((i-reach)**2)/(2*sigma*sigma))),sum=taps.reduce((a,b)=>a+b,0);
    return taps.map(t=>t/sum);
  }
  const largest=(v,x)=>v===null?0:Math.max(v,x),smallest=(v,x)=>v===null?255:Math.min(v,x),weighted=(v,x,w)=>v===null?0:v+x*w;
  const each=(data,fn)=>{for(let i=0;i<data.length;i+=4)fn(data,i);};
  // Applies one effect to straight RGBA bytes in place. `ratio` scales pixel sizes for a smaller
  // preview; `other` is the second picture: the one kept at the mask start, or the matte.
  function pixels(f,data,width,height,{ratio=1,other=null}={}){
    if(f.type==='modelKey'){
      const code=keyCode(f),strength=f.keyStrength/100;
      each(data,(d,i)=>{const m=code(d[i],d[i+1],d[i+2]);d[i+3]=round(d[i+3]*(1-strength*(1-(f.keyInvert?255-m:m)/255)));});
    }else if(f.type==='matteRefine'){
      if(f.cleanBlack>0||f.cleanWhite<100){const level=levelCode(percent(f.cleanBlack),percent(f.cleanWhite));each(data,(d,i)=>{d[i+3]=level(d[i+3]);});}
      if(f.edgeSoft)alphaPass(data,width,height,gaussian(f.edgeSoft*ratio),weighted);
      if(f.spillAmount){
        const c=['red','green','blue'].indexOf(f.spillColor),[p,q]=[0,1,2].filter(x=>x!==c),amount=f.spillAmount/100;
        each(data,(d,i)=>{d[i+c]=round(d[i+c]-amount*Math.max(0,d[i+c]-Math.max(d[i+p],d[i+q])));});
      }
      if(f.showMatte)each(data,(d,i)=>{d[i]=d[i+1]=d[i+2]=d[i+3];d[i+3]=255;});
    }else if(f.type==='alphaMorph'){
      const op=f.alphaOp,n=Math.max(1,Math.round(f.alphaSize*ratio)),grow=()=>alphaPass(data,width,height,box(n),largest),shrink=()=>alphaPass(data,width,height,box(n),smallest);
      if(op==='grow'||op==='close')grow();
      if(op==='shrink'||op==='open'||op==='close')shrink();
      if(op==='open')grow();
      if(op==='blur')alphaPass(data,width,height,gaussian(f.alphaSize*ratio),weighted);
      if(op==='threshold')each(data,(d,i)=>{d[i+3]=d[i+3]>=f.alphaLevel?255:0;});
      if(op==='invert')each(data,(d,i)=>{d[i+3]=255-d[i+3];});
      if(op==='levels'){const level=levelCode(f.alphaLow,f.alphaHigh,f.alphaGamma);each(data,(d,i)=>{d[i+3]=level(d[i+3]);});}
      if(op==='premultiply')each(data,(d,i)=>{for(let c=0;c<3;c++)d[i+c]=round(d[i+c]*d[i+3]/255);});
      if(op==='unpremultiply')each(data,(d,i)=>{if(d[i+3])for(let c=0;c<3;c++)d[i+c]=Math.min(255,round(d[i+c]*255/d[i+3]));});
    }else if(f.type==='channelOps'){
      const row=CHANNEL[f.channelFrom],mode=MODES[f.channelMode],amount=f.channelAmount/100;
      const targets={rgb:[0,1,2],red:[0],green:[1],blue:[2],alpha:[3]}[f.channelTo];
      each(data,(d,i)=>{const v=channelCode(row,d[i],d[i+1],d[i+2],d[i+3]),s=f.channelInvert?255-v:v;for(const c of targets)d[i+c]=round(d[i+c]+(mode(d[i+c],s)-d[i+c])*amount);});
    }else if(f.type==='maskApply'){
      const mask=maskCodes(f,other,width,height);
      each(data,(d,i)=>{const m=mask[i/4];for(let c=0;c<4;c++)d[i+c]=round((other[i+c]*(255-m)+d[i+c]*m)/255);});
    }else if(f.type==='assetMatte'){
      const row=CHANNEL[f.matteChannel];
      each(data,(d,i)=>{const v=channelCode(row,other[i],other[i+1],other[i+2],other[i+3]);d[i+3]=round(d[i+3]*(f.matteInvert?255-v:v)/255);});
    }
    return data;
  }
  // -- Mask pairs ------------------------------------------------------------
  // Enabled mask starts and applies in stack order: which belong together, which are ignored
  // because the other half is missing, and which start sits inside an open mask.
  function pairing(effects){
    const pairs=[],ignored=[],nested=[];let open=null;
    (effects??[]).forEach((f,i)=>{
      if(f.enabled===false)return;
      if(f.type==='maskStart'){if(open!==null)nested.push(i);else open=i;}
      else if(f.type==='maskApply'){if(open===null)ignored.push(i);else{pairs.push([open,i]);open=null;}}
    });
    if(open!==null)ignored.push(open);
    return {pairs,ignored:ignored.sort((a,b)=>a-b),nested};
  }
  // Matte frame for output frame `n` of a clip, or null where the matte leaves the picture empty.
  function matteFrame(f,clip,duration,fps,n){
    let rate=100,first=f.matteOffset;
    if(f.matteSync==='source'&&clip?.kind==='video'){
      if(clip.freezeAt!=null||clip.reverseVideo||clip.speedCurve)return undefined;
      rate=clip.ratePercent||100;first+=Math.round(clip.sourceIn*fps);
    }
    const total=Math.max(1,Math.floor(duration*fps+1e-6)),at=Math.floor(first+n*rate/100+1e-6);
    if(f.matteEnd==='loop')return (at%total+total)%total;
    if(at>=0&&at<total)return at;
    return f.matteEnd==='none'?null:Math.max(0,Math.min(total-1,at));
  }
  // Assets used as mattes in clip, source, track and master stacks.
  function matteIds(project){
    const ids=new Set(),visit=value=>{
      if(!value||typeof value!=='object')return;
      if(value.type==='assetMatte'){if(value.matteAsset)ids.add(value.matteAsset);}
      else for(const item of Object.values(value))visit(item);
    };
    visit([(project?.clips??[]).map(c=>c.effects),project?.binEffects,project?.trackEffects,project?.masterEffects]);
    return [...ids];
  }
  const usableAsset=a=>a.type==='image'||a.type==='video';
  // Bin pictures plus assigned mattes that are gone, so a missing one stays visible and refused.
  function matteChoices(project){
    const rows=(project?.assets??[]).filter(usableAsset).map(a=>[a.id,a.name,a.name]),known=new Set(rows.map(r=>r[0]));
    for(const id of matteIds(project))if(!known.has(id))rows.push([id,'없는 소스 ('+id.slice(0,8)+')','Missing source ('+id.slice(0,8)+')']);
    return [['','매트 소스를 고르세요','Choose a matte source'],...rows];
  }

  // -- Shaders ---------------------------------------------------------------
  const SHARED=`
float code(float v){return floor(v*255.+.5);}
float project(vec3 c,vec3 row,float offset){vec3 v=floor(floor(c*255.+.5)*row+.5);return clamp(v.x+v.y+v.z+offset,0.,255.);}
const vec3 LUMA=vec3(${LUMA.join()});
`;
  const vec=row=>'vec3('+row.map(v=>v.toFixed(6)).join()+')';
  const KEY=SHARED+`
float ramp(float d,float start){return keySoft>0.?clamp((d-start)/keySoft,0.,1.):d>start?1.:0.;}
vec4 effect(vec2 p){
  vec4 c=at(p);float kept;
  if(model<.5)kept=ramp(distance(floor(c.rgb*255.+.5),keyRgb)/${RGB_DIAGONAL},max(.00001,keyRange));
  else if(model<1.5)kept=ramp(distance(vec2(project(c.rgb,${vec(CHROMA_U)},128.),project(c.rgb,${vec(CHROMA_V)},128.)),keyAxes)/${(255*CHROMA_SCALE).toFixed(6)},keyRange);
  else if(model<2.5){
    vec2 q=vec2(project(c.rgb,${vec(HUE_U)},128.),project(c.rgb,${vec(HUE_V)},128.))-128.,k=keyAxes-128.;
    if(length(k)/${(255*HUE_U[0]).toFixed(6)}<.02)kept=1.;
    else{
      float turn=abs((q==vec2(0.)?0.:atan(q.y,q.x))-atan(k.y,k.x));
      float near=ramp(min(turn,6.28318531-turn)/3.14159265,max(${HUE_FLOOR},keyRange));
      kept=1.-(1.-near)*clamp((length(q)/${(255*HUE_U[0]).toFixed(6)}-saturation)/.1,0.,1.);
    }
  }else{float y=project(c.rgb,LUMA,0.);kept=ramp(max(max(lumaRange.x-y,y-lumaRange.y),0.)/255.,0.);}
  kept=floor(255.*kept)/255.;if(inverted)kept=1.-kept;
  c.a*=1.-strength*(1.-kept);return c;
}`;
  const LEVELS=SHARED+`
float level(float a){float v=code(a);return alphaRange.y<=alphaRange.x?(v>=alphaRange.x?1.:0.):pow(clamp((v-alphaRange.x)/(alphaRange.y-alphaRange.x),0.,1.),power);}
vec4 effect(vec2 p){vec4 c=at(p);c.a=level(c.a);return c;}`;
  // Alpha of a line of pixels: direction (1,0) or (0,1), `reach` in preview pixels.
  const line=direction=>`
vec4 effect(vec2 p){
  vec4 c=at(p);vec2 stride=${direction}*spacing/size;float best=c.a;
  for(int i=1;i<=16;i++){if(float(i)>count)break;float a=at(p+stride*float(i)).a,b=at(p-stride*float(i)).a;best=PICK(best,PICK(a,b));}
  c.a=best;return c;
}`;
  const morph=pick=>['vec2(1.,0.)','vec2(0.,1.)'].map(d=>line(d).replaceAll('PICK',pick));
  const blur=['vec2(1.,0.)','vec2(0.,1.)'].map(d=>`
vec4 effect(vec2 p){
  vec4 c=at(p);vec2 stride=${d}/size;float sum=c.a,total=1.;
  for(int i=1;i<=60;i++){float x=float(i);if(x>ceil(sigma*3.))break;float w=exp(-x*x/(2.*sigma*sigma));sum+=w*(at(p+stride*x).a+at(p-stride*x).a);total+=2.*w;}
  c.a=sum/total;return c;
}`);
  const FINISH=`
vec4 effect(vec2 p){
  vec4 c=at(p);
  if(spill<.5)c.r-=amount*max(0.,c.r-max(c.g,c.b));
  else if(spill<1.5)c.g-=amount*max(0.,c.g-max(c.r,c.b));
  else c.b-=amount*max(0.,c.b-max(c.r,c.g));
  return matteOnly?vec4(vec3(c.a),1.):c;
}`;
  const ALPHA={
    threshold:SHARED+'vec4 effect(vec2 p){vec4 c=at(p);c.a=code(c.a)>=cut?1.:0.;return c;}',
    invert:'vec4 effect(vec2 p){vec4 c=at(p);c.a=1.-c.a;return c;}',
    premultiply:'vec4 effect(vec2 p){vec4 c=at(p);return vec4(c.rgb*c.a,c.a);}',
    unpremultiply:'vec4 effect(vec2 p){vec4 c=at(p);return c.a>0.?vec4(min(c.rgb/c.a,1.),c.a):c;}'
  };
  const PICK_CHANNEL=SHARED+`
float channel(vec4 c,float which){return which<.5?project(c.rgb,LUMA,0.)/255.:which<1.5?c.a:which<2.5?c.r:which<3.5?c.g:c.b;}
`;
  const CHANNELS=PICK_CHANNEL+`
vec4 effect(vec2 p){
  vec4 c=at(p);float v=channel(c,from);vec4 s=vec4(inverted?1.-v:v),m;
  if(mode<.5)m=s;else if(mode<1.5)m=c*s;else if(mode<2.5)m=min(vec4(1.),c+s);
  else if(mode<3.5)m=max(vec4(0.),c-s);else if(mode<4.5)m=min(c,s);else m=max(c,s);
  return mix(c,mix(c,m,amount),target);
}`;
  const MASK=PICK_CHANNEL+`
vec4 effect(vec2 p){
  vec4 before=texture(kept,vec2(p.x,1.-p.y));float m;
  if(shape>1.5){
    float v=code(channel(before,shape>2.5?1.:0.));
    m=limits.y>limits.x?clamp((v-limits.x)/(limits.y-limits.x),0.,1.):v>=limits.x?1.:0.;
  }else{
    vec2 q=p*size-centre,r=vec2(q.x*turn.x+q.y*turn.y,q.y*turn.x-q.x*turn.y);
    float edge=shape<.5?(length(r/radius)-1.)*min(radius.x,radius.y):max(abs(r.x)-radius.x,abs(r.y)-radius.y);
    m=feather>0.?clamp(.5-edge/feather,0.,1.):edge<=0.?1.:0.;
  }
  if(inverted)m=1.-m;
  return mix(before,at(p),floor(255.*amount*m+.5)/255.);
}`;
  const MATTE=PICK_CHANNEL+`
vec4 effect(vec2 p){vec4 c=at(p);float m=channel(texture(kept,vec2(p.x,1.-p.y)),from);c.a*=inverted?1.-m:m;return c;}`;
  const shader=(name,passes,input,ctx,uniforms,textures={})=>
    window.CutStudioEffectGL?.run(name,passes,input,{uniforms,textures,width:ctx.width,height:ctx.height})??null;
  const bytes=(picture,ctx)=>picture.getContext('2d').getImageData(0,0,ctx.width,ctx.height);
  // The same arithmetic without WebGL: slower, but never an unfiltered picture.
  function onPixels(input,f,ctx,other=null){
    const image=bytes(input,ctx),out=ctx.scratch('pixels');
    pixels(f,image.data,ctx.width,ctx.height,{ratio:ratioOf(ctx),other:other&&bytes(other,ctx).data});
    out.getContext('2d').putImageData(image,0,0);return out;
  }
  // Preview pixels per exported pixel, for radii given in pixels of the export.
  const ratioOf=ctx=>ctx.width/Math.max(2,Math.round(ctx.sourceWidth*ctx.scale/2)*2);

  // -- Preview state ---------------------------------------------------------
  let open=null; // The picture kept at the current mask start.
  function startMask(input,f,ctx){
    if(open?.clip&&open.clip===ctx.clip)return null; // A mask start inside another: the export refuses it too.
    const kept=ctx.scratch('kept');kept.getContext('2d').drawImage(input,0,0);
    const own=open={clip:ctx.clip,kept};
    queueMicrotask(()=>{if(open===own)open=null;});
    return input;
  }
  function applyMask(input,f,ctx){
    if(!open||open.clip!==ctx.clip)return input;
    // An effect in between may have changed the preview size, so bring the kept picture along.
    const kept=ctx.scratch('before'),angle=f.maskAngle*Math.PI/180;
    kept.getContext('2d').drawImage(open.kept,0,0,ctx.width,ctx.height);open=null;
    return shader('maskApply',[MASK],input,ctx,{shape:['ellipse','rectangle','luma','alpha'].indexOf(f.maskSource),
      centre:[f.maskX/100*ctx.width,f.maskY/100*ctx.height],turn:[Math.cos(angle),Math.sin(angle)],
      radius:[Math.max(.001,f.maskWidth/200*ctx.width),Math.max(.001,f.maskHeight/200*ctx.height)],
      feather:f.maskFeather/100*Math.min(ctx.width,ctx.height),limits:[percent(f.maskLow),percent(f.maskHigh)],
      inverted:f.maskInvert,amount:f.maskAmount/100},{kept})??onPixels(input,f,ctx,kept);
  }
  const mattes=new Map();
  // The matte's own player. It is separate from the clip players, so a matte that is also on
  // the timeline can stand at another time. At most four stay open.
  function mattePlayer(asset,host){
    let row=mattes.get(asset.id);
    if(row&&row.url!==host.previewSource(asset)){release(row);mattes.delete(asset.id);row=null;}
    if(!row){
      const image=asset.type==='image',el=document.createElement(image?'img':'video');
      if(!image){el.muted=true;el.preload='auto';el.playsInline=true;}
      row={el,url:host.previewSource(asset),failed:false,last:null};
      el.addEventListener('error',()=>{row.failed=true;});
      for(const name of ['load','loadeddata','seeked'])el.addEventListener(name,()=>{if(mattes.get(asset.id)===row&&!host.playing)host.redraw();});
      el.src=row.url;
    }
    mattes.delete(asset.id);mattes.set(asset.id,row);
    while(mattes.size>4){const [id,old]=mattes.entries().next().value;release(old);mattes.delete(id);}
    return row;
  }
  function release(row){
    if(row.el instanceof HTMLVideoElement){row.el.pause();row.el.removeAttribute('src');row.el.load();}else row.el.removeAttribute('src');
  }
  function fitted(el,f,ctx,id){
    const out=ctx.scratch('matte-'+id),g=out.getContext('2d'),w=el.videoWidth||el.naturalWidth,h=el.videoHeight||el.naturalHeight;
    if(!(w>0&&h>0))return null;
    const k=f.matteFit==='cover'?Math.max(ctx.width/w,ctx.height/h):Math.min(ctx.width/w,ctx.height/h);
    const [dw,dh]=f.matteFit==='stretch'?[ctx.width,ctx.height]:[w*k,h*k];
    g.drawImage(el,(ctx.width-dw)/2,(ctx.height-dh)/2,dw,dh);return out;
  }
  function applyMatte(input,f,ctx){
    const host=window.CutStudioFeatures?.host,asset=host?.project.assets.find(a=>a.id===f.matteAsset&&usableAsset(a));
    if(!asset)return null;
    let picture;
    if(asset.type==='image'){
      const {el,failed}=mattePlayer(asset,host);
      picture=!failed&&el.complete&&fitted(el,f,ctx,asset.id);
    }else{
      const at=matteFrame(f,ctx.clip,asset.duration,ctx.fps,ctx.frame);
      if(at===undefined)return null;
      if(at===null)picture=ctx.scratch('matte'); // Outside the matte: nothing of the picture is left.
      else{
        const row=mattePlayer(asset,host),{el}=row,time=Math.min(Math.max(0,asset.duration-.001),(at+.5)/ctx.fps),far=Math.abs(el.currentTime-time);
        if(row.failed||el.readyState<1)return null;
        const running=host.playing&&host.transportRate===1&&f.matteEnd!=='loop'&&(ctx.clip?.ratePercent??100)===100;
        if(running){if(el.paused)el.play()?.catch(()=>{});}else if(!el.paused)el.pause();
        if(far>(running?.12:.45/ctx.fps)&&!el.seeking)el.currentTime=time;
        // While playing, a late matte frame is better than a blinking one; a still waits for its own.
        if(el.seeking||el.readyState<2)picture=host.playing&&row.last;
        else{picture=fitted(el,f,ctx,asset.id);row.last=picture;}
      }
    }
    if(!picture||picture.width!==ctx.width||picture.height!==ctx.height)return null;
    return shader('assetMatte',[MATTE],input,ctx,{from:f.matteChannel==='alpha'?1:0,inverted:f.matteInvert},{kept:picture})??onPixels(input,f,ctx,picture);
  }

  // -- Catalogue -------------------------------------------------------------
  const px='px';
  registry.register({type:'modelKey',ko:'색 모델 키',en:'Colour model key',category:'key',
    aliases:'크로마키 루마키 색상 휘도 배경 제거 그린스크린 블루스크린 chroma luma hue hsl rgb yuv distance green blue screen keyer',
    params:{
      keyModel:select('색 모델','Colour model','chroma',[['rgb','RGB 거리','RGB distance'],['chroma','색차 (YUV)','Chroma (YUV)'],['hue','색상 범위 (HSL)','Hue range (HSL)'],['luma','휘도','Luma']]),
      keyColor:{ko:'지울 색',en:'Key colour',kind:'color',value:'#00ff00'},
      keyRange:number('허용 범위','Range',0,100,.5,20),
      keySoft:number('가장자리 부드럽게','Edge softness',0,100,.5,10),
      keySaturation:number('최소 채도','Minimum saturation',0,100,1,15),
      lumaLow:number('지울 휘도 시작','Luma from',0,100,.5,0),
      lumaHigh:number('지울 휘도 끝','Luma to',0,100,.5,15),
      keyInvert:toggle('반전 (고른 색만 남기기)','Invert (keep only the key colour)'),
      keyStrength:number('적용량','Amount',0,100,1,100)},
    hint:['매트만 보려면 아래에 ‘매트 정제’를 추가하고 ‘매트만 보기’를 켜세요.','To inspect the matte, add Matte refinement below and turn on Show matte only.'],
    active:f=>f.keyStrength>0,
    apply:(input,f,ctx)=>{
      const key=rgbOf(f.keyColor),rows=f.keyModel==='hue'?[HUE_U,HUE_V]:[CHROMA_U,CHROMA_V];
      return shader('modelKey',[KEY],input,ctx,{model:['rgb','chroma','hue','luma'].indexOf(f.keyModel),keyRgb:key,keyAxes:rows.map(r=>project(r,...key,128)),
        keyRange:f.keyRange/100,keySoft:f.keySoft/100,saturation:f.keySaturation/100,
        lumaRange:[percent(Math.min(f.lumaLow,f.lumaHigh)),percent(Math.max(f.lumaLow,f.lumaHigh))],inverted:f.keyInvert,strength:f.keyStrength/100})??onPixels(input,f,ctx);
    }});
  registry.register({type:'matteRefine',exact:false,ko:'매트 정제',en:'Matte refinement',category:'key',
    aliases:'클린 블랙 화이트 스필 제거 가장자리 부드럽게 매트 보기 clean black white despill spill edge soften show matte refine',
    params:{
      cleanBlack:number('검정 정리','Clean black',0,100,.5,0),
      cleanWhite:number('흰색 정리','Clean white',0,100,.5,100),
      edgeSoft:number('가장자리 흐림','Edge soften',0,20,.1,0,px),
      spillColor:select('스필 색','Spill colour','green',[['green','초록','Green'],['blue','파랑','Blue'],['red','빨강','Red']]),
      spillAmount:number('스필 제거','Despill',0,100,1,0),
      showMatte:toggle('매트만 보기','Show matte only')},
    hint:['‘매트만 보기’를 켜 두면 내보낸 영상에도 매트가 나와요. 확인한 뒤 끄세요.','Show matte only also applies to the export. Turn it off after checking.'],
    active:f=>f.cleanBlack>0||f.cleanWhite<100||f.edgeSoft>0||f.spillAmount>0||f.showMatte,
    apply:(input,f,ctx)=>{
      const passes=[LEVELS],sigma=f.edgeSoft*ratioOf(ctx);
      if(sigma>.05)passes.push(...blur);
      passes.push(FINISH);
      return shader('matteRefine'+passes.length,passes,input,ctx,{alphaRange:[percent(f.cleanBlack),percent(f.cleanWhite)],power:1,sigma,
        spill:['red','green','blue'].indexOf(f.spillColor),amount:f.spillAmount/100,matteOnly:f.showMatte})??onPixels(input,f,ctx);
    }});
  registry.register({type:'alphaMorph',exact:false,ko:'알파 연산',en:'Alpha operations',category:'key',
    aliases:'알파 팽창 수축 열기 닫기 반전 임계값 레벨 프리멀티플라이 morphology dilate erode grow shrink choke open close threshold invert premultiply',
    params:{
      alphaOp:select('연산','Operation','shrink',[['grow','팽창','Grow'],['shrink','수축','Shrink'],['open','열기 (작은 점 제거)','Open (remove specks)'],['close','닫기 (작은 구멍 메우기)','Close (fill holes)'],
        ['blur','흐림','Blur'],['threshold','임계값','Threshold'],['invert','반전','Invert'],['levels','레벨','Levels'],['premultiply','색에 알파 곱하기','Premultiply'],['unpremultiply','색에서 알파 나누기','Unpremultiply']]),
      alphaSize:number('크기','Size',0,16,1,1,px),
      alphaLevel:number('임계값','Threshold',0,255,1,128,'0–255'),
      alphaLow:number('어두운 쪽','Low',0,255,1,0,'0–255'),
      alphaHigh:number('밝은 쪽','High',0,255,1,255,'0–255'),
      alphaGamma:number('감마','Gamma',.1,4,.05,1,'')},
    active:f=>['grow','shrink','open','close','blur'].includes(f.alphaOp)?f.alphaSize>0:f.alphaOp!=='levels'||f.alphaLow!==0||f.alphaHigh!==255||f.alphaGamma!==1,
    apply:(input,f,ctx)=>{
      const ratio=ratioOf(ctx),grow=morph('max'),shrink=morph('min');
      const passes={grow,shrink,open:[...shrink,...grow],close:[...grow,...shrink],blur,levels:[LEVELS]}[f.alphaOp]??[ALPHA[f.alphaOp]];
      return shader('alphaMorph'+f.alphaOp,passes,input,ctx,{count:f.alphaSize,spacing:ratio,sigma:Math.max(.05,f.alphaSize*ratio),
        alphaRange:[f.alphaLow,f.alphaHigh],power:1/f.alphaGamma,cut:f.alphaLevel})??onPixels(input,f,ctx);
    }});
  registry.register({type:'channelOps',ko:'채널 연산',en:'Channel operations',category:'key',
    aliases:'알파 채널 휘도 빨강 초록 파랑 복사 루마 매트 channel copy alpha luma red green blue set matte',
    params:{
      channelFrom:select('가져올 채널','From','luma',[['luma','휘도','Luma'],['alpha','알파','Alpha'],['red','빨강','Red'],['green','초록','Green'],['blue','파랑','Blue']]),
      channelTo:select('바꿀 채널','To','alpha',[['alpha','알파','Alpha'],['rgb','색 전체','All colour'],['red','빨강','Red'],['green','초록','Green'],['blue','파랑','Blue']]),
      channelMode:select('방식','Mode','replace',[['replace','바꾸기','Replace'],['multiply','곱하기','Multiply'],['add','더하기','Add'],['subtract','빼기','Subtract'],['minimum','작은 값','Minimum'],['maximum','큰 값','Maximum']]),
      channelInvert:toggle('가져올 채널 반전','Invert the source channel'),
      channelAmount:number('적용량','Amount',0,100,1,100)},
    active:f=>f.channelAmount>0&&!(f.channelFrom===f.channelTo&&['replace','minimum','maximum'].includes(f.channelMode)&&!f.channelInvert),
    apply:(input,f,ctx)=>shader('channelOps',[CHANNELS],input,ctx,{from:['luma','alpha','red','green','blue'].indexOf(f.channelFrom),
      mode:['replace','multiply','add','subtract','minimum','maximum'].indexOf(f.channelMode),inverted:f.channelInvert,amount:f.channelAmount/100,
      target:{alpha:[0,0,0,1],rgb:[1,1,1,0],red:[1,0,0,0],green:[0,1,0,0],blue:[0,0,1,0]}[f.channelTo]})??onPixels(input,f,ctx)});
  registry.register({type:'maskStart',ko:'마스크 시작',en:'Mask start',category:'key',
    aliases:'부분 적용 영역 국소 효과 범위 local region partial mask begin',params:{},
    hint:['이 아래 효과는 ‘마스크 적용’까지 그 영역 안에만 들어가요. 영역은 ‘마스크 적용’에서 정해요.','Effects below apply only inside the region set in Mask apply.'],
    apply:startMask});
  registry.register({type:'maskApply',ko:'마스크 적용',en:'Mask apply',category:'key',
    aliases:'부분 적용 영역 국소 효과 타원 사각형 휘도 local region partial ellipse rectangle luma mask end',
    params:{
      maskSource:select('영역','Region','ellipse',[['ellipse','타원','Ellipse'],['rectangle','사각형','Rectangle'],['luma','마스크 시작의 휘도','Luma at the mask start'],['alpha','마스크 시작의 알파','Alpha at the mask start']]),
      maskX:number('가로 위치','Centre X',0,100,.1,50),maskY:number('세로 위치','Centre Y',0,100,.1,50),
      maskWidth:number('너비','Width',0,200,.1,50),maskHeight:number('높이','Height',0,200,.1,50),
      maskAngle:number('회전','Rotation',-180,180,.1,0,'°'),
      maskFeather:number('페더 (짧은 변 기준)','Feather (of the short side)',0,100,.5,0),
      maskLow:number('어두운 쪽','Low',0,100,.5,0),maskHigh:number('밝은 쪽','High',0,100,.5,100),
      maskInvert:toggle('영역 반전','Invert region'),
      maskAmount:number('적용량','Amount',0,100,1,100)},
    apply:applyMask});
  registry.register({type:'assetMatte',exact:false,ko:'외부 매트',en:'External matte',category:'key',
    aliases:'루마 매트 알파 매트 이미지 마스크 영상 매트 track matte luma alpha image video mask file',
    params:{
      matteAsset:{ko:'매트 소스',en:'Matte source',kind:'select',value:'',get choices(){return matteChoices(inNode?null:window.CutStudioFeatures?.host?.project);}},
      matteChannel:select('사용할 값','Use','luma',[['luma','휘도','Luma'],['alpha','알파','Alpha']]),
      matteInvert:toggle('반전','Invert'),
      matteFit:select('맞춤','Fit','stretch',[['stretch','화면에 늘이기','Stretch'],['contain','전체 보이기','Contain'],['cover','채우기','Cover']]),
      matteSync:select('시간 기준','Timing','source',[['source','원본 시간 (트림해도 유지)','Source time (survives trims)'],['clip','클립 시작','Clip start']]),
      matteOffset:number('시작 이동','Offset',-54000,54000,1,0,'프레임/frames'),
      matteEnd:select('매트가 끝나면','After the end','hold',[['hold','마지막 프레임 유지','Hold the last frame'],['loop','반복','Loop'],['none','투명','Transparent']])},
    hint:['미디어 보관함의 이미지나 영상을 매트로 써요. 소스가 없으면 내보내기를 멈춰요. 재생 중 미리보기는 몇 프레임 늦을 수 있어요.',
      'Uses an image or video from the media bin. A missing source stops the export. During playback the preview may lag by a few frames.'],
    apply:applyMatte});

  const api=Object.freeze({pixels,pairing,matteFrame,matteIds});
  if(inNode){module.exports=api;return;}
  window.CutStudioKeyEffects=api;

  // -- Effect panel ----------------------------------------------------------
  // Which settings matter for the chosen model, operation or region; the others are hidden.
  const SHOWN={
    modelKey:['keyModel',{keyColor:['rgb','chroma','hue'],keyRange:['rgb','chroma','hue'],keySaturation:['hue'],lumaLow:['luma'],lumaHigh:['luma']}],
    alphaMorph:['alphaOp',{alphaSize:['grow','shrink','open','close','blur'],alphaLevel:['threshold'],alphaLow:['levels'],alphaHigh:['levels'],alphaGamma:['levels']}],
    maskApply:['maskSource',{...Object.fromEntries(['maskX','maskY','maskWidth','maskHeight','maskAngle','maskFeather'].map(k=>[k,['ellipse','rectangle']])),maskLow:['luma','alpha'],maskHigh:['luma','alpha']}]
  };
  function mount(host){
    const F=window.CutStudioFeatures;
    // Runs last, on the effects as they will be drawn: drop the half that has no partner.
    F.addFilter('clipEffects',effects=>{
      open=null;
      if(!effects?.some(f=>f.type==='maskStart'||f.type==='maskApply'))return effects;
      const {ignored}=pairing(effects);
      return ignored.length?effects.filter((_,i)=>!ignored.includes(i)):effects;
    },900);
    F.on('inspector',({root,clip})=>{
      const rows=[...root.querySelectorAll('#fx-stack .fx-row')],effects=clip?.effects??[];
      for(const row of rows){
        const rule=SHOWN[row.dataset.fxType],by=rule&&row.querySelector('[data-fx-field="'+rule[0]+'"]')?.value;
        for(const [field,values] of Object.entries(rule?.[1]??{})){
          const label=row.querySelector('[data-fx-field="'+field+'"]')?.closest('label');
          if(label&&!values.includes(by))label.style.display='none';
        }
      }
      const say=(row,text)=>{const p=F.ui.node('p','ceiHint',text);p.setAttribute('role','status');p.dataset.keyWarning='true';p.style.color='#ffbcae';row.querySelector('legend')?.after(p);};
      const masks=rows.filter(r=>['maskStart','maskApply'].includes(r.dataset.fxType));
      const indexes=effects.flatMap((f,i)=>f.type==='maskStart'||f.type==='maskApply'?[i]:[]),{ignored,nested}=pairing(effects);
      masks.forEach((row,k)=>{
        const i=indexes[k];
        if(nested.includes(i))say(row,host.text('⚠ 앞의 마스크 시작이 아직 적용되지 않아 이 상태로는 내보낼 수 없어요. 사이에 ‘마스크 적용’을 넣거나 하나를 지우세요.','⚠ The mask above is still open, so this cannot be exported. Add Mask apply between them or remove one.'));
        else if(ignored.includes(i))say(row,effects[i].type==='maskStart'?
          host.text('⚠ 뒤에 켜진 ‘마스크 적용’이 없어 이 마스크는 무시돼요.','⚠ No enabled Mask apply follows, so this mask is ignored.'):
          host.text('⚠ 앞에 켜진 ‘마스크 시작’이 없어 이 효과는 무시돼요.','⚠ No enabled Mask start comes before, so this effect is ignored.'));
      });
      const mattesIn=effects.filter(f=>f.type==='assetMatte');
      rows.filter(r=>r.dataset.fxType==='assetMatte').forEach((row,k)=>{
        const f=mattesIn[k],asset=f&&host.project.assets.find(a=>a.id===f.matteAsset&&usableAsset(a));
        if(!asset)say(row,f?.matteAsset?host.text('⚠ 매트 소스가 프로젝트에 없어요. 다시 연결하거나 다른 소스를 고르세요.','⚠ The matte source is missing. Relink it or choose another.'):
          host.text('⚠ 매트 소스를 골라야 내보낼 수 있어요.','⚠ Choose a matte source before exporting.'));
        else if(asset.type==='video'&&matteFrame(f,clip,asset.duration,host.project.fps,0)===undefined)
          say(row,host.text('⚠ 역재생·정지 프레임·속도 곡선 클립에서는 시간 기준을 ‘클립 시작’으로 바꾸세요.','⚠ For reversed, frozen or speed-curve clips set the timing to Clip start.'));
      });
    });
    F.on('loading',()=>{for(const row of mattes.values())release(row);mattes.clear();});
  }
  // This file loads before feature-host.js, which owns the registration.
  window.addEventListener('DOMContentLoaded',()=>window.CutStudioFeatures?.register('key-effects',mount));
})();
