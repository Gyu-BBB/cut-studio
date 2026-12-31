// Geometry, generated graphics, looks, time-based looks and 360 degree views as video
// effects, with the draggable points on the program monitor. The table and the formulas mirror
// video_effects_geometry.py, which renders the same effects with FFmpeg.
(() => {
  'use strict';
  const num=(ko,en,min,max,value,unit,step=1)=>({ko,en,min,max,value,step,...(unit?{unit}:{})});
  const tint=(ko,en,value)=>({ko,en,kind:'color',value});
  const flag=(ko,en,value=false)=>({ko,en,kind:'toggle',value});
  const pick=(ko,en,value,...choices)=>({ko,en,kind:'select',value,choices});
  const EDGE={clear:0,color:1,stretch:2,mirror:3,wrap:4};
  const EDGE_NAMES={
    clear:['투명','Transparent'],color:['색으로 채우기','Fill with a color'],stretch:['가장자리 늘이기','Stretch the edge'],
    mirror:['거울 반사','Mirror'],wrap:['반대쪽 이어 붙이기','Wrap around'],zoom:['확대해서 채우기','Zoom to fill']};
  const edges=(value='clear',names=['clear','color','stretch','mirror'])=>({
    edgeMode:pick('빈 가장자리','Empty edges',value,...names.map(n=>[n,...EDGE_NAMES[n]])),edgeColor:tint('가장자리 색','Edge color','#000000')});
  const center=(x=50,y=50)=>({centerX:num('중심 X','Center X',0,100,x,'%',.1),centerY:num('중심 Y','Center Y',0,100,y,'%',.1)});
  const amount=()=>({lookAmount:num('적용 강도','Amount',0,100,100,'%')});
  const seed=()=>({seed:num('패턴 번호 (시드)','Pattern number (seed)',0,9999,7)});
  const CORNERS=[['topLeft','왼쪽 위','Top left',0,0],['topRight','오른쪽 위','Top right',100,0],['bottomRight','오른쪽 아래','Bottom right',100,100],['bottomLeft','왼쪽 아래','Bottom left',0,100]];
  const cornerParams=Object.fromEntries(CORNERS.flatMap(([key,ko,en,x,y])=>[
    [key+'X',num(ko+' X',en+' X',-100,200,x,'%',.01)],[key+'Y',num(ko+' Y',en+' Y',-100,200,y,'%',.01)]]));

  // -- Formulas shared with the renderer ------------------------------------
  const quad=f=>CORNERS.map(([key])=>[f[key+'X']/100,f[key+'Y']/100]);
  function convex(points){
    const turns=points.map(([ax,ay],i)=>{
      const [bx,by]=points[(i+1)%4],[cx,cy]=points[(i+2)%4];
      return (bx-ax)*(cy-by)-(by-ay)*(cx-bx);
    });
    return turns.every(t=>t>1e-6)||turns.every(t=>t<-1e-6);
  }
  // Output position to source position (both 0..1) for the picture pinned to `points`.
  function quadMatrix(points){
    if(!convex(points))return null;
    const [[x0,y0],[x1,y1],[x2,y2],[x3,y3]]=points;
    const ax=x1-x2,ay=y1-y2,bx=x3-x2,by=y3-y2,sx=x0-x1+x2-x3,sy=y0-y1+y2-y3,det=ax*by-bx*ay;
    const g=(sx*by-bx*sy)/det,h=(ax*sy-sx*ay)/det;
    const a=x1-x0+g*x1,b=x3-x0+h*x3,c=x0,p=y1-y0+g*y1,q=y3-y0+h*y3,r=y0;
    const m=[q-r*h,c*h-b,b*r-c*q,r*g-p,a-c*g,c*p-a*r,p*h-q*g,b*g-a*h,a*q-b*p],w=(g+h)/2+1;
    const mid=m[6]*((a+b)/2+c)/w+m[7]*((p+q)/2+r)/w+m[8];
    return m.map(v=>v/mid);
  }
  const rad=v=>v*Math.PI/180;
  function rotatedQuad(f,aspect){
    const [rx,ry,rz]=[rad(f.rotateX),rad(f.rotateY),rad(f.rotateZ)],far=f.distance/100*Math.max(aspect,1);
    return [[-1,-1],[1,-1],[1,1],[-1,1]].map(([sx,sy])=>{
      let x=sx*aspect/2,y=sy/2,z;
      [x,y]=[x*Math.cos(rz)-y*Math.sin(rz),x*Math.sin(rz)+y*Math.cos(rz)];
      [y,z]=[y*Math.cos(rx),y*Math.sin(rx)];
      [x,z]=[x*Math.cos(ry)+z*Math.sin(ry),z*Math.cos(ry)-x*Math.sin(ry)];
      const k=far/(far+z);
      return [.5+x*k/aspect,.5+y*k];
    });
  }
  function shearMatrix(f,aspect){
    const a=Math.tan(rad(f.shearX))/aspect,b=Math.tan(rad(f.shearY))*aspect,m=1+a*b;
    return [m,-a,.5-.5*m+.5*a,-b,1,.5*b,0,0,1];
  }
  // Matrix and the part of the source that may be shown.
  function reframe(f){
    const w=f.frameWidth/100,h=f.frameHeight/100,x=f.frameX/100,y=f.frameY/100;
    let kx=w,ky=h;
    if(f.frameFit!=='stretch')kx=ky=(f.frameFit==='cover'?Math.min:Math.max)(w,h);
    const bounds=f.frameFit==='contain'?[Math.max(0,x-w/2),Math.max(0,y-h/2),Math.min(1,x+w/2),Math.min(1,y+h/2)]:[0,0,1,1];
    if(f.flipX)kx=-kx;
    if(f.flipY)ky=-ky;
    return {matrix:[kx,0,x-kx/2,0,ky,y-ky/2,0,0,1],bounds};
  }
  // Radius where r(1+k1·r²+k2·r⁴) stops growing; the picture would fold behind it.
  function lensTurn(k1,k2){
    const a=5*k2,b=3*k1;
    let roots=[];
    if(a===0)roots=b?[-1/b]:[];
    else if(b*b-4*a>=0){const s=Math.sqrt(b*b-4*a);roots=[(-b-s)/(2*a),(-b+s)/(2*a)];}
    return Math.min(4,...roots.filter(q=>q>0).map(Math.sqrt));
  }
  function lensRadius(r,f,turn){
    const grow=s=>s*(1+f.k1*s*s+f.k2*s**4);
    if(!f.undo)return grow(Math.min(r,turn));
    if(r>=grow(turn))return turn;
    let lo=0,hi=turn;
    for(let i=0;i<20;i++){const mid=(lo+hi)/2;if(grow(mid)<r)lo=mid;else hi=mid;}
    return (lo+hi)/2;
  }
  // Largest scale up to 1 that keeps every output pixel inside the source.
  function lensZoom(f,aspect){
    const turn=lensTurn(f.k1,f.k2),cx=f.centerX/100,cy=f.centerY/100,half=Math.hypot(aspect,1)/2,border=[];
    for(let i=0;i<=32;i++)border.push([i/32,0],[i/32,1],[0,i/32],[1,i/32]);
    const fits=zoom=>border.every(([x,y])=>{
      const r=Math.hypot((x-cx)*aspect/half,(y-cy)/half)*zoom;
      if(r<1e-9)return true;
      const k=lensRadius(r,f,turn)/r*zoom,u=cx+(x-cx)*k,v=cy+(y-cy)*k;
      return u>=-1e-6&&u<=1+1e-6&&v>=-1e-6&&v<=1+1e-6;
    });
    if(fits(1))return 1;
    let lo=.05,hi=1;
    for(let i=0;i<20;i++){const mid=(lo+hi)/2;if(fits(mid))lo=mid;else hi=mid;}
    return lo;
  }
  const area=f=>{
    const left=f.areaLeft/100,top=f.areaTop/100;
    return [left,top,Math.min(1,left+f.areaWidth/100),Math.min(1,top+f.areaHeight/100)];
  };
  // Rows turn a viewing direction (right, down, forward) into the 360 degree picture: roll, pitch, yaw.
  function viewMatrix(f){
    const [[sy,cy],[sp,cp],[sr,cr]]=[f.viewYaw,f.viewPitch,f.viewRoll].map(v=>[Math.sin(rad(v)),Math.cos(rad(v))]);
    return [cy*cr+sy*sp*sr,sy*sp*cr-cy*sr,sy*cp,cp*sr,cp*cr,-sp,cy*sp*sr-sy*cr,sy*sr+cy*sp*cr,cy*cp];
  }
  // Repeatable number in 0..1 for a frame, a seed and a purpose. Integers only.
  function rnd(frame,seedValue,channel){
    const a=(frame*1013+seedValue*7919+channel*10007)%65521;
    return (a*a%65521*4919+a*31+12345)%65521/65521;
  }
  // Scratches (x, bright) and dust spots (x, y, radius) of one frame, in 0..1 of the layer.
  function filmMarks(f,frame){
    const lines=[],spots=[];
    for(let i=0;i<f.filmScratches;i++){const block=Math.floor(frame/(6+i));if(rnd(block,f.seed,10+i)<.6)lines.push([rnd(block,f.seed,20+i),i%3!==2]);}
    for(let i=0;i<f.filmDust;i++)if(rnd(frame,f.seed,100+i)<.5)spots.push([rnd(frame,f.seed,40+i),rnd(frame,f.seed,60+i),.002+.004*rnd(0,f.seed,80+i)]);
    return {lines,spots};
  }
  // Smooth random movement in -1..1 between one random point per `period` frames.
  function shakeAt(frame,seedValue,channel,period){
    const step=Math.floor(frame/period),u=frame%period/period,e=u*u*(3-2*u),from=rnd(step,seedValue,channel);
    return 2*(from+(rnd(step+1,seedValue,channel)-from)*e)-1;
  }
  const SEPIA=[[.393,.769,.189],[.349,.686,.168],[.272,.534,.131]];
  const sepiaMatrix=value=>SEPIA.flatMap((row,i)=>row.map((v,j)=>(1-value/100)*(i===j?1:0)+value/100*v));
  const rayScales=length=>[0,1,2,3,4].map(k=>Math.exp(Math.log(1-.9*length/100)*2**k/32));
  // Flashes per second of an effect that may trigger photosensitive seizures, otherwise 0.
  function flashRisk(f,fps){
    const rate=f.type==='timeStrobe'&&f.strobeOpacity>=10&&f.strobeLength<f.strobeEvery?fps/f.strobeEvery:f.type==='timeFilm'&&f.filmFlicker>20?fps/2:0;
    return rate>3?rate:0;
  }

  // -- Preview shaders -------------------------------------------------------
  const rgb=hex=>[1,3,5].map(i=>parseInt(hex.slice(i,i+2),16)/255);
  // The shader helper binds its work textures over `source` in the run that creates them,
  // so the first run with several passes is repeated once.
  let ready=false;
  function draw(name,passes,input,uniforms){
    const gl=window.CutStudioEffectGL;
    if(!gl)return null;
    if(passes.length>2&&!ready){ready=true;gl.run(name,passes,input,{uniforms});}
    return gl.run(name,passes,input,{uniforms});
  }
  // Bilinear reads weighted by alpha, so hidden colors never bleed into an edge.
  const READ=`
vec4 texel(sampler2D s,ivec2 q){ivec2 n=textureSize(s,0);q=clamp(q,ivec2(0),n-1);vec4 c=texelFetch(s,ivec2(q.x,n.y-1-q.y),0);return vec4(c.rgb*c.a,c.a);}
vec4 soft(sampler2D s,vec2 p){vec2 f=p*vec2(textureSize(s,0))-.5;ivec2 i=ivec2(floor(f));vec2 t=fract(f);
  return mix(mix(texel(s,i),texel(s,i+ivec2(1,0)),t.x),mix(texel(s,i+ivec2(0,1)),texel(s,i+ivec2(1,1)),t.x),t.y);}
vec4 straight(vec4 c){return c.a>0.?vec4(c.rgb/c.a,c.a):vec4(0.);}
`;
  const warp=(body,helpers='')=>READ+helpers+`
bool place(vec2 p,out vec2 q){${body}}
vec4 tap(vec2 p){
  vec2 q;bool ok=place(p,q);vec2 span=bounds.zw-bounds.xy,t=(q-bounds.xy)/span,rim=.5/size;
  if(edge==2.)t=clamp(t,0.,1.);else if(edge==3.)t=1.-abs(mod(t,2.)-1.);else if(edge==4.)t=fract(t);
  else ok=ok&&t.x>=0.&&t.y>=0.&&t.x<1.&&t.y<1.;
  if(!ok)return edge==1.?vec4(edgeColor,1.):vec4(0.);
  return soft(image,clamp(bounds.xy+t*span,bounds.xy+rim,bounds.zw-rim));
}
vec4 effect(vec2 p){vec4 s=vec4(0.);for(int i=0;i<4;i++)s+=tap(p+vec2(i%2==0?-.25:.25,i<2?-.25:.25)/size);return straight(s*.25);}`;
  const edgeUniforms=(f,bounds=[0,0,1,1])=>({edge:EDGE[f.edgeMode]??EDGE.stretch,edgeColor:rgb(f.edgeColor??'#000000'),bounds});
  const MATRIX=warp('float d=m[6]*p.x+m[7]*p.y+m[8];q=vec2(m[0]*p.x+m[1]*p.y+m[2],m[3]*p.x+m[4]*p.y+m[5])/(d>1e-9?d:1.);return d>1e-9;');
  const byMatrix=(input,f,matrix,bounds)=>matrix&&draw('geo-matrix',[MATRIX],input,{m:matrix,...edgeUniforms(f,bounds)});
  const SWIRL=warp(`vec2 k=size/min(size.x,size.y),d=(p-centre)*k;float r=length(d),a=r<radius?twist*pow(1.-r/radius,2.):0.,c=cos(a),s=sin(a);
q=centre+vec2(c*d.x+s*d.y,c*d.y-s*d.x)/k;return true;`);
  const LENS=warp(`float len=length(size)*.5,r,s;vec2 d=(p-centre)*size/len*zoom;r=max(length(d),1e-9);
if(undo){float lo=0.,hi=turn;for(int i=0;i<20;i++){float v=(lo+hi)*.5;if(grow(v)<r)lo=v;else hi=v;}s=(lo+hi)*.5;}else s=grow(min(r,turn));
q=centre+d*(s/r)*len/size;return edge>1.5||r<=reach;`,'float grow(float s){return s*(1.+k.x*s*s+k.y*s*s*s*s);}');
  const MIRROR=warp(`float v=vertical?p.y:p.x;if(far)v=1.-v;float t=mod(v-axis,2.*axis);if(v>axis)v=axis-(t<axis?t:2.*axis-t);
if(far)v=1.-v;q=vertical?vec2(p.x,v):vec2(v,p.y);return true;`);
  // Gaussian blur of the previous (premultiplied) pass: pass 1 across, pass 2 down.
  const BLUR=`vec4 effect(vec2 p){vec4 s=vec4(0.);float n=0.;vec2 way=(pass==1?vec2(1.,0.):vec2(0.,1.))*sigma/size;
for(int i=-12;i<=12;i++){float f=float(i)*.25,w=exp(-.5*f*f);s+=w*at(p+way*f);n+=w;}return s/n;}`;
  const ECHO=[READ+'vec4 effect(vec2 p){return soft(image,middle+(p-.5)*span);}',BLUR,BLUR,
    READ+`vec4 effect(vec2 p){vec4 b=at(p),c=source(p);b.rgb*=dim;vec4 f=p.x>=box.x&&p.y>=box.y&&p.x<box.z&&p.y<box.w?vec4(c.rgb*c.a,c.a):vec4(0.);return straight(f+b*(1.-f.a));}`];
  const SHRINK=READ+`vec4 small(sampler2D s,vec2 p){vec4 c=vec4(0.);for(int i=0;i<4;i++){vec2 q=.5+(p+vec2(i%2==0?-.25:.25,i<2?-.25:.25)/size-.5)*grow;
if(q.x>=0.&&q.y>=0.&&q.x<1.&&q.y<1.)c+=soft(s,q);}return c*.25;}
`;
  const SHADOW=[SHRINK+'vec4 effect(vec2 p){return vec4(vec3(0.),small(image,p).a);}',BLUR,BLUR,
    SHRINK+`vec4 effect(vec2 p){vec4 c=small(original,p);vec2 q=p-shift;float a=q.x<0.||q.y<0.||q.x>1.||q.y>1.?0.:at(q).a*opacity;
return straight(c+vec4(tone*a,a)*(1.-c.a));}`];
  const GRADIENT=`vec4 effect(vec2 p){vec4 c=at(p);float t;
if(radial)t=clamp((length((p-centre)*size)/(.5*length(size))-position+.5)/spread,0.,1.);
else{vec2 v=vec2(cos(angle),sin(angle));t=clamp((.5+dot((p-.5)*size,v)/dot(abs(v),size)-position)/spread+.5,0.,1.);}
vec3 s=mix(first,last,t),b=c.rgb,m=s;
if(blend==1.)m=b*s;else if(blend==2.)m=1.-(1.-b)*(1.-s);else if(blend==3.)m=mix(2.*b*s,1.-2.*(1.-b)*(1.-s),step(.5,b));
return vec4(mix(b,m,mix(opacity.x,opacity.y,t)),c.a);}`;
  const GRID=`float line(float v,float extent,float count,float shift){float f=mod(v*count-shift,1.);return clamp(thick*.5+.5-min(f,1.-f)*extent/count,0.,1.);}
vec4 effect(vec2 p){vec4 c=at(p);return vec4(mix(c.rgb,tone,opacity*max(line(p.x,size.x,cells.x,shift.x),line(p.y,size.y,cells.y,shift.y))),c.a);}`;
  const BOX=`vec4 effect(vec2 p){vec4 c=at(p);vec2 q=abs(p*size-middle)-reach+radius;float d=length(max(q,0.))+min(max(q.x,q.y),0.)-radius;
return vec4(mix(c.rgb,tone,opacity*clamp(.5-d,0.,1.)*(solid?1.:clamp(.5+d+thick,0.,1.))),c.a);}`;
  const VIGNETTE=`vec4 effect(vec2 p){vec4 c=at(p);vec2 d=abs(p-centre)*2.;float r=shape==0.?length(d):shape==1.?length(d*size/min(size.x,size.y)):pow(pow(d.x,8.)+pow(d.y,8.),.125);
float t=clamp((r-inner)/fade,0.,1.);return vec4(mix(c.rgb,tone,opacity*t*t*(3.-2.*t)),c.a);}`;
  const RAY=`vec4 effect(vec2 p){return (at(p)+at(centre+(p-centre)*steps[pass-1]))*.5;}`;
  const RAYS=['vec4 effect(vec2 p){vec4 c=at(p);return vec4(clamp((c.rgb*c.a-cut)/(1.-cut),0.,1.),1.);}',RAY,RAY,RAY,RAY,RAY,
    'vec4 effect(vec2 p){vec4 c=source(p);return vec4(min(c.rgb+at(p).rgb*tone,1.),c.a);}'];
  // Sobel strength of a grey value `grey(p)`; `reach` is one exported pixel in preview pixels.
  const SOBEL=grey=>`float grey(vec2 p){float l=luma(at(p).rgb);return ${grey};}
float sobel(vec2 p){vec2 e=reach/size;float a=grey(p-e),b=grey(p+vec2(0.,-e.y)),c=grey(p+vec2(e.x,-e.y)),d=grey(p+vec2(-e.x,0.)),f=grey(p+vec2(e.x,0.)),g=grey(p+vec2(-e.x,e.y)),h=grey(p+vec2(0.,e.y)),i=grey(p+e);
return length(vec2(c+2.*f+i-a-2.*d-g,g+2.*h+i-a-2.*b-c));}
`;
  const EDGES=SOBEL('l')+`vec4 effect(vec2 p){vec4 c=at(p);float k=clamp((sobel(p)*.25-cut)*gain,0.,1.);
vec3 v=look==0.?mix(paper,tone,k):look==1.?mix(c.rgb,tone,k):c.rgb*k;return vec4(mix(c.rgb,v,mixing),c.a);}`;
  const CONTOUR=SOBEL('floor(l*255.*levels/256.)/(levels-1.)')+`vec4 effect(vec2 p){vec4 c=at(p);return vec4(mix(onPaper?paper:c.rgb,tone,clamp(sobel(p)*levels,0.,1.)*opacity),c.a);}`;
  const BOXBLUR=`vec4 effect(vec2 p){vec4 s=vec4(0.);vec2 way=(pass==0?vec2(1.,0.):vec2(0.,1.))*spread/size;for(int i=-4;i<=4;i++)s+=at(p+way*float(i)/4.);return s/9.;}`;
  const CARTOON=[BOXBLUR,BOXBLUR,SOBEL('l')+`vec4 effect(vec2 p){vec4 c=source(p);vec3 v=floor(at(p).rgb*levels+.5)/levels*(1.-clamp((sobel(p)-15./255.)*ink,0.,1.));return vec4(mix(c.rgb,v,mixing),c.a);}`];
  const TONES='vec3 tones(vec3 c){return clamp(vec3(m[0]*c.r+m[1]*c.g+m[2]*c.b,m[3]*c.r+m[4]*c.g+m[5]*c.b,m[6]*c.r+m[7]*c.g+m[8]*c.b),0.,1.);}\n';
  const DUOTONE='vec4 effect(vec2 p){vec4 c=at(p);return vec4(mix(c.rgb,mix(dark,light,luma(c.rgb)),mixing),c.a);}';
  const SOLARIZE='vec4 effect(vec2 p){vec4 c=at(p);return vec4(mix(c.rgb,mix(c.rgb,1.-c.rgb,vec3(greaterThan(c.rgb,vec3(cut)))),mixing),c.a);}';
  const HALFTONE=`vec4 effect(vec2 p){vec4 c=at(p);vec2 q=p*size;float d=.5+.25*(cos(q.x*turn.x+q.y*turn.y)+cos(q.y*turn.x-q.x*turn.y));
return vec4(mix(c.rgb,mix(ink,paper,clamp((luma(c.rgb)+d-1.)*4.+.5,0.,1.)),mixing),c.a);}`;
  const SHIFT=READ+'vec4 effect(vec2 p){return straight(soft(image,(p*size+room+move)/(size+2.*room)));}';
  const FILM=TONES+`vec4 effect(vec2 p){vec4 c=at(p);vec3 v=tones(c.rgb)*gain;vec2 q=p*size;
for(int i=0;i<8;i++){float x=lines[i*2]*size.x;if(lines[i*2+1]>=0.&&q.x>=x&&q.x<x+thick)v=mix(v,vec3(lines[i*2+1]),.45);}
for(int i=0;i<12;i++){float r=spots[i*3+2];if(r>0.)v=mix(v,vec3(.078,.055,.031),.784*clamp(r+.5-distance(q,vec2(spots[i*3],spots[i*3+1])*size),0.,1.));}
return vec4(v,c.a);}`;
  const STROBE='vec4 effect(vec2 p){vec4 c=at(p);return look==2.?vec4(c.rgb,c.a*(1.-opacity)):vec4(mix(c.rgb,look==1.?1.-c.rgb:tone,opacity),c.a);}';

  const VIEW=warp(`vec3 d;vec2 c=2.*p-1.;
if(look==2.){vec2 a=c*vec2(3.14159265,1.57079633);d=vec3(cos(a.y)*sin(a.x),sin(a.y),cos(a.y)*cos(a.x));}
else{vec2 s=c*vec2(reach,reach*size.y/size.x);d=look==0.?vec3(s,1.):vec3(2.*s,1.-dot(s,s));}
d=vec3(dot(vec3(m[0],m[1],m[2]),d),dot(vec3(m[3],m[4],m[5]),d),dot(vec3(m[6],m[7],m[8]),d));
q=.5+vec2(atan(d.x,d.z)/turns,atan(d.y,length(d.xz))/3.14159265);return true;`);
  const STEREO=READ+`vec4 eye(vec2 p,float n){if(swap)n=1.-n;return soft(image,side?vec2((n+p.x)*.5,p.y):vec2(p.x,(n+p.y)*.5));}
vec4 effect(vec2 p){
  if(look==4.){vec4 a=eye(p,0.),b=eye(p,1.);return straight(vec4(a.r,b.g,b.b,(a.a+b.a)*.5));}
  if(look==2.)return straight(eye(vec2(fract(2.*p.x),p.y),step(.5,p.x)));
  if(look==3.)return straight(eye(vec2(p.x,fract(2.*p.y)),step(.5,p.y)));
  return straight(eye(p,look));
}`;

  // -- Preview functions -----------------------------------------------------
  // One exported pixel measured in preview pixels.
  const ratio=c=>c.width/Math.max(2,Math.round(c.sourceWidth*c.scale/2)*2);
  const short=c=>Math.min(c.width,c.height);
  const at=f=>[f.centerX/100,f.centerY/100];
  function shifted(input,c,roomX,roomY,x,y){
    if(!roomX&&!roomY)return input;
    const k=ratio(c);
    return draw('time-shift',[SHIFT],input,{room:[roomX*k,roomY*k],move:[Math.floor(roomX*x+.5)*k,Math.floor(roomY*y+.5)*k]});
  }
  // Recent preview frames of one clip, for effects that need earlier pictures.
  // An edit makes them outdated, so they are dropped with the project revision.
  const memory=new Map();
  let memoryRevision=null;
  function remember(input,f,c,limit){
    const key=(c.clip?.id??'program')+' '+f.type,revision=window.CutStudioFeatures?.host?.revision;
    if(revision!==memoryRevision){memory.clear();memoryRevision=revision;}
    let row=memory.get(key);
    if(!row||c.frame<row.last||c.frame>row.last+8)row={frames:[],last:c.frame};
    memory.delete(key);memory.set(key,row);
    if(memory.size>4)memory.delete(memory.keys().next().value);
    if(row.frames.at(-1)?.frame!==c.frame){
      const old=row.frames.length>=limit?row.frames.shift().picture:document.createElement('canvas');
      const k=Math.min(1,640/Math.max(c.width,c.height));
      old.width=Math.max(1,Math.round(c.width*k));old.height=Math.max(1,Math.round(c.height*k));
      old.getContext('2d').drawImage(input,0,0,old.width,old.height);row.frames.push({frame:c.frame,picture:old});
    }
    row.last=c.frame;
    return row.frames;
  }
  const nearest=(frames,frame)=>frames.findLast(row=>row.frame<=frame&&row.frame>frame-4)??null;
  function trails(input,f,c){
    const light=f.trailMode==='light',keep=f.trailDecay/100,gap=light?1:f.trailGap;
    const count=light?Math.min(24,Math.ceil(Math.log(.05)/Math.log(keep))):f.trailCount,frames=remember(input,f,c,count*gap+1),pictures=[];
    for(let k=count;k>0;k--){
      const row=nearest(frames,Math.max(0,c.frame-k*gap));
      if(!row)return null;
      pictures.push(row.picture);
    }
    pictures.push(input);
    const out=c.scratch('trails'),ctx=out.getContext('2d'),sum=pictures.reduce((n,_,i)=>n+keep**i,0);
    pictures.forEach((picture,i)=>{
      if(light){
        // Older light fades, then the brighter of the two wins.
        ctx.globalCompositeOperation='source-atop';ctx.globalAlpha=1-keep;ctx.fillStyle='#000';ctx.fillRect(0,0,c.width,c.height);
        ctx.globalCompositeOperation='lighten';ctx.globalAlpha=1;
      }else{ctx.globalCompositeOperation='lighter';ctx.globalAlpha=keep**(count-i)/sum;}
      ctx.drawImage(picture,0,0,c.width,c.height);
    });
    return out;
  }
  function held(input,f,c){
    const first=c.frame-c.frame%f.holdFrames,frames=remember(input,f,c,f.holdFrames);
    if(c.frame===first)return input;
    const row=frames.find(r=>r.frame===first);
    if(!row)return null;
    const out=c.scratch('held');out.getContext('2d').drawImage(row.picture,0,0,c.width,c.height);
    return out;
  }
  function film(input,f,c){
    const outHeight=c.height/ratio(c),reach=Math.floor(.01*outHeight*f.filmWeave/100+.5),frame=c.frame;
    const moved=shifted(input,c,Math.floor(reach/2+.5),reach,2*rnd(frame,f.seed,2)-1,2*rnd(frame,f.seed,3)-1);
    if(!moved)return null;
    const marks=filmMarks(f,frame),lines=Array(16).fill(-1),spots=Array(36).fill(0);
    marks.lines.forEach(([x,bright],i)=>{lines[i*2]=x;lines[i*2+1]=bright?1:0;});
    marks.spots.forEach(([x,y,r],i)=>{spots[i*3]=x;spots[i*3+1]=y;spots[i*3+2]=Math.max(ratio(c),r*short(c));});
    const step=Math.floor(5*rnd(frame,f.seed,1));
    return draw('time-film',[FILM],moved,{m:sepiaMatrix(f.filmFade),gain:1-f.filmFlicker/100*.5*step/4,lines,spots,
      thick:Math.max(2,Math.round(.0015*outHeight))*ratio(c)});
  }
  const looks=(name,code,values)=>(input,f)=>draw(name,[code],input,{...values(f),mixing:f.lookAmount/100});
  const preview={
    geoCornerPin:(input,f)=>byMatrix(input,f,quadMatrix(quad(f))),
    geoRotate3d:(input,f,c)=>byMatrix(input,f,quadMatrix(rotatedQuad(f,c.width/c.height))),
    geoShear:(input,f,c)=>byMatrix(input,f,shearMatrix(f,c.width/c.height)),
    geoReframe(input,f){const {matrix,bounds}=reframe(f);return byMatrix(input,f,matrix,bounds);},
    geoSwirl:(input,f)=>draw('geo-swirl',[SWIRL],input,{centre:at(f),radius:f.radius/100,twist:rad(f.twist),...edgeUniforms(f)}),
    geoLens(input,f,c){
      const turn=lensTurn(f.k1,f.k2),reach=f.undo?turn*(1+f.k1*turn**2+f.k2*turn**4):turn;
      return draw('geo-lens',[LENS],input,{centre:at(f),k:[f.k1,f.k2],turn,reach,undo:f.undo,
        zoom:f.edgeMode==='zoom'?lensZoom(f,c.width/c.height):1,...edgeUniforms(f)});
    },
    geoFillBorders:(input,f)=>draw('geo-borders',[warp('q=p;return true;')],input,
      edgeUniforms(f,[f.borderLeft/100,f.borderTop/100,1-f.borderRight/100,1-f.borderBottom/100])),
    geoPartialMirror(input,f){
      const far=f.keepSide==='right'||f.keepSide==='bottom',axis=f.mirrorAxis/100;
      return draw('geo-mirror',[MIRROR],input,{far,vertical:f.keepSide==='top'||f.keepSide==='bottom',axis:far?1-axis:axis,...edgeUniforms({edgeMode:'stretch'})});
    },
    geoPillarEcho(input,f,c){
      const box=area(f),w=box[2]-box[0],h=box[3]-box[1],cover=Math.max(1/w,1/h);
      return draw('geo-echo',ECHO,input,{box,middle:[(box[0]+box[2])/2,(box[1]+box[3])/2],span:[1/cover,1/cover],
        sigma:Math.max(.01,f.echoBlur/100*short(c)),dim:1-f.echoDim/100});
    },
    genGradient:(input,f)=>draw('gen-gradient',[GRADIENT],input,{radial:f.gradientShape==='radial',centre:at(f),angle:rad(f.gradientAngle),
      position:f.gradientPosition/100,spread:f.gradientSpread/100,first:rgb(f.startColor),last:rgb(f.endColor),
      opacity:[f.startOpacity/100,f.endOpacity/100],blend:['normal','multiply','screen','overlay'].indexOf(f.gradientBlend)}),
    genGrid:(input,f,c)=>draw('gen-grid',[GRID],input,{cells:[f.gridColumns,f.gridRows],shift:[f.gridShiftX/100,f.gridShiftY/100],
      thick:Math.max(ratio(c),f.gridWidth/100*short(c)),tone:rgb(f.gridColor),opacity:f.gridOpacity/100}),
    genBox(input,f,c){
      const reach=[f.boxWidth/200*c.width,f.boxHeight/200*c.height];
      return draw('gen-box',[BOX],input,{reach,middle:[f.boxLeft/100*c.width+reach[0],f.boxTop/100*c.height+reach[1]],
        radius:Math.min(f.boxRadius/100*short(c),...reach),thick:Math.max(ratio(c),f.boxLine/100*short(c)),solid:f.boxFill,tone:rgb(f.boxColor),opacity:f.boxOpacity/100});
    },
    genVignette:(input,f)=>draw('gen-vignette',[VIGNETTE],input,{centre:at(f),inner:f.vignetteSize/100,fade:f.vignetteSoftness/100,
      shape:['ellipse','circle','rectangle'].indexOf(f.vignetteShape),tone:rgb(f.vignetteColor),opacity:f.vignetteAmount/100}),
    genShadow:(input,f,c)=>draw('gen-shadow',SHADOW,input,{grow:1/(1-f.shadowShrink/100),sigma:Math.max(.01,f.shadowBlur/100*short(c)),
      shift:[f.shadowShiftX/100*short(c)/c.width,f.shadowShiftY/100*short(c)/c.height],tone:rgb(f.shadowColor),opacity:f.shadowOpacity/100}),
    lookRays:(input,f)=>draw('look-rays',RAYS,input,{centre:at(f),steps:rayScales(f.rayLength),cut:f.rayThreshold/100,tone:rgb(f.rayColor).map(v=>v*f.rayStrength/100)}),
    lookEdges:(input,f,c)=>draw('look-edges',[EDGES],input,{look:['lines','ink','neon'].indexOf(f.edgeStyle),gain:f.edgeGain/100,cut:f.edgeCut/100,
      tone:rgb(f.lineColor),paper:rgb(f.paperColor),reach:ratio(c),mixing:f.lookAmount/100}),
    lookContour:(input,f,c)=>draw('look-contour',[CONTOUR],input,{levels:f.contourLevels,tone:rgb(f.lineColor),opacity:f.lineOpacity/100,
      onPaper:f.contourPaper,paper:rgb(f.paperColor),reach:ratio(c)}),
    lookCartoon:(input,f,c)=>draw('look-cartoon',CARTOON,input,{levels:f.cartoonLevels-1,spread:f.cartoonSmooth*ratio(c),ink:f.cartoonInk/100,reach:ratio(c),mixing:f.lookAmount/100}),
    lookSepia:(input,f)=>draw('look-sepia',[TONES+'vec4 effect(vec2 p){vec4 c=at(p);return vec4(tones(c.rgb),c.a);}'],input,{m:sepiaMatrix(f.lookAmount)}),
    lookDuotone:looks('look-duotone',DUOTONE,f=>({dark:rgb(f.darkColor),light:rgb(f.lightColor)})),
    lookSolarize:looks('look-solarize',SOLARIZE,f=>({cut:f.solarCut/100})),
    lookHalftone(input,f,c){
      const k=2*Math.PI/Math.max(2,f.dotSize/100*short(c));
      return draw('look-halftone',[HALFTONE],input,{turn:[Math.cos(rad(f.dotAngle))*k,Math.sin(rad(f.dotAngle))*k],ink:rgb(f.inkColor),paper:rgb(f.paperColor),mixing:f.lookAmount/100});
    },
    timeTrails:trails,timeFilm:film,timeHold:held,
    timeStrobe:(input,f,c)=>c.frame%f.strobeEvery<f.strobeLength?draw('time-strobe',[STROBE],input,{look:['color','invert','clear'].indexOf(f.strobeStyle),
      tone:rgb(f.strobeColor),opacity:f.strobeOpacity/100}):input,
    timeShake(input,f,c){
      const room=key=>Math.floor(f[key]/100*short(c)/ratio(c)+.5);
      return shifted(input,c,room('shakeX'),room('shakeY'),shakeAt(c.frame,f.seed,1,f.shakePeriod),shakeAt(c.frame,f.seed,2,f.shakePeriod));
    },
    vrReframe:(input,f)=>draw('vr-view',[VIEW],input,{look:['flat','planet','sphere'].indexOf(f.vrOutput),m:viewMatrix(f),turns:(f.vrInput==='full'?2:1)*Math.PI,
      reach:f.vrOutput==='flat'?Math.tan(rad(Math.min(f.viewFov,160))/2):Math.tan(rad(f.viewFov)/4),...edgeUniforms({edgeMode:f.vrInput==='full'?'stretch':'clear'})}),
    vrStereo:(input,f)=>draw('vr-stereo',[STEREO],input,{look:['left','right','sbs','tb','anaglyph'].indexOf(f.stereoOutput),side:f.stereoInput==='sbs',swap:f.swapEyes})
  };

  // -- Points that can be dragged on the monitor -----------------------------
  const point=(ko,en,x,y)=>({ko,en,get:f=>[f[x]/100,f[y]/100],set:(f,u,v)=>({[x]:u*100,[y]:v*100})});
  const centerPoint=[point('중심점','Center point','centerX','centerY')];
  // Two opposite corners of a rectangle stored as left, top, width and height.
  const rectangle=(ko,en,[x,y,w,h])=>[
    {ko:ko+' 왼쪽 위',en:en+' top left',get:f=>[f[x]/100,f[y]/100],
      set:(f,u,v)=>({[x]:u*100,[y]:v*100,[w]:f[x]+f[w]-u*100,[h]:f[y]+f[h]-v*100})},
    {ko:ko+' 오른쪽 아래',en:en+' bottom right',get:f=>[(f[x]+f[w])/100,(f[y]+f[h])/100],set:(f,u,v)=>({[w]:u*100-f[x],[h]:v*100-f[y]})}];
  const handles={
    geoCornerPin:()=>CORNERS.map(([key,ko,en])=>point(ko+' 꼭짓점',en+' corner',key+'X',key+'Y')),
    geoSwirl:()=>centerPoint,geoLens:()=>centerPoint,genVignette:()=>centerPoint,lookRays:()=>centerPoint,
    genGradient:f=>f.gradientShape==='radial'?centerPoint:[],
    geoPillarEcho:()=>rectangle('선명한 영역','Clear area',['areaLeft','areaTop','areaWidth','areaHeight']),
    genBox:()=>rectangle('상자','Box',['boxLeft','boxTop','boxWidth','boxHeight'])
  };
  const usable=(type,f)=>type!=='geoCornerPin'||convex(quad(f));

  // -- Table -----------------------------------------------------------------
  const lookOn=f=>f.lookAmount>0;
  const row=(type,ko,en,category,aliases,params,active,more={})=>({type,ko,en,category,aliases,params,...(active?{active}:{}),...more});
  const drag=['모니터의 점을 끌거나 숫자로 맞춰요. 점을 고른 뒤 화살표 키로 0.1%씩, Shift와 함께 1%씩 움직여요. 결과는 이 레이어의 사각형 안에서만 보여요.',
    'Drag the points on the monitor or type numbers. With a point focused, arrow keys move it by 0.1%, Shift+arrow by 1%. The result stays inside this layer’s rectangle.'];
  const EFFECTS=[
    row('geoCornerPin','자유 4점 원근','Four-corner perspective','distort','코너핀 퍼스펙티브 사다리꼴 화면 합성 원근 보정 corner pin quad keystone distort',{...cornerParams,...edges()},
      f=>quad(f).some(([x,y],i)=>x!==CORNERS[i][3]/100||y!==CORNERS[i][4]/100),{hint:drag}),
    row('geoRotate3d','3D 축 회전','3D axis rotation','distort','입체 회전 기울임 축 회전 rotate x y z tilt perspective',{
      rotateX:num('X축 회전','Rotate X',-85,85,0,'°',.1),rotateY:num('Y축 회전','Rotate Y',-85,85,30,'°',.1),rotateZ:num('Z축 회전','Rotate Z',-180,180,0,'°',.1),
      distance:num('시점 거리 (작을수록 원근이 강해요)','Viewing distance (smaller is stronger)',100,1000,300,'%'),...edges()},f=>Boolean(f.rotateX||f.rotateY||f.rotateZ)),
    row('geoShear','기울이기 (시어)','Shear','distort','전단 비스듬히 이탤릭 skew slant',{
      shearX:num('가로 기울기','Horizontal shear',-60,60,15,'°',.1),shearY:num('세로 기울기','Vertical shear',-60,60,0,'°',.1),...edges()},f=>Boolean(f.shearX||f.shearY)),
    row('geoSwirl','소용돌이 회전','Swirl','distort','비선형 회전 비틀기 트월 twirl twist vortex',{
      twist:num('비틀기','Twist',-1080,1080,180,'°'),radius:num('반경 (짧은 변 기준)','Radius (of the short side)',1,200,50,'%'),...center(),...edges('stretch')},f=>f.twist!==0),
    row('geoLens','렌즈 보정 (k1·k2)','Lens correction (k1, k2)','distort','렌즈 왜곡 어안 배럴 핀쿠션 lens distortion barrel pincushion fisheye',{
      k1:num('계수 k1','Coefficient k1',-1,1,-.1,'',.001),k2:num('계수 k2','Coefficient k2',-1,1,0,'',.001),...center(),
      undo:flag('반대로 적용 (같은 계수로 되돌리기)','Apply the inverse (undo the same coefficients)'),
      ...edges('clear',['clear','color','stretch','mirror','zoom'])},f=>Boolean(f.k1||f.k2),
      {hint:['반지름은 레이어 대각선의 절반을 1로 두고 r(1+k1·r²+k2·r⁴)로 계산해요. 계수를 아는 렌즈 값을 넣거나 격자를 찍어 맞추세요.','Radius 1 is half the layer diagonal: r(1+k1·r²+k2·r⁴). Enter known coefficients or match a filmed grid.']}),
    row('geoFillBorders','경계 채움','Fill borders','distort','테두리 복원 검은 줄 제거 border extend smear padding',{
      borderLeft:num('왼쪽','Left',0,45,5,'%',.1),borderRight:num('오른쪽','Right',0,45,5,'%',.1),borderTop:num('위','Top',0,45,0,'%',.1),borderBottom:num('아래','Bottom',0,45,0,'%',.1),
      ...edges('stretch',['stretch','mirror','wrap','color','clear'])},f=>Boolean(f.borderLeft||f.borderRight||f.borderTop||f.borderBottom)),
    row('geoPillarEcho','필러박스 에코 (흐린 배경)','Pillarbox echo (blurred fill)','distort','세로 영상 배경 채우기 레터박스 pillar echo blur background vertical letterbox',{
      areaLeft:num('선명한 영역 왼쪽','Clear area left',0,95,25,'%',.1),areaTop:num('선명한 영역 위','Clear area top',0,95,0,'%',.1),
      areaWidth:num('선명한 영역 너비','Clear area width',5,100,50,'%',.1),areaHeight:num('선명한 영역 높이','Clear area height',5,100,100,'%',.1),
      echoBlur:num('배경 흐림 (짧은 변 기준)','Background blur (of the short side)',0,20,3,'%',.1),echoDim:num('배경 어둡게','Darken the background',0,100,20,'%')},
      f=>area(f).some((v,i)=>v!==(i<2?0:1)),{exact:false,hint:['영상에 박힌 검은 줄을 가려요. 세로 클립 옆의 빈 화면을 채우려면 이 효과를 트랙이나 전체 출력에 적용하고 영역을 맞추세요.',
        'Covers bars inside the picture. To fill the empty screen beside a vertical clip, apply it to the track or the whole program and set the area.']}),
    row('geoPartialMirror','부분 거울','Partial mirror','distort','반쪽 반사 대칭 mirror half symmetry reflection',{
      keepSide:pick('남길 쪽','Side to keep','left',['left','왼쪽','Left'],['right','오른쪽','Right'],['top','위','Top'],['bottom','아래','Bottom']),
      mirrorAxis:num('거울 위치','Mirror position',5,95,50,'%',.1)}),
    row('geoReframe','리프레임 (자르기·여백·반전)','Reframe (crop, pad, flip)','distort','크롭 확대 팬 줌 화면비 crop pan zoom aspect flip pad',{
      frameX:num('영역 중심 X','Area center X',0,100,50,'%',.1),frameY:num('영역 중심 Y','Area center Y',0,100,50,'%',.1),
      frameWidth:num('영역 너비','Area width',5,200,70,'%',.1),frameHeight:num('영역 높이','Area height',5,200,70,'%',.1),
      frameFit:pick('맞춤','Fit','cover',['cover','꽉 채우기 (자르기)','Fill (crop)'],['contain','전부 보이기 (여백)','Show all (pad)'],['stretch','늘여서 맞추기','Stretch']),
      flipX:flag('좌우 반전','Flip horizontally'),flipY:flag('상하 반전','Flip vertically'),...edges()},
      f=>f.frameX!==50||f.frameY!==50||f.frameWidth!==100||f.frameHeight!==100||f.flipX||f.flipY,
      {hint:['영역 값에 키프레임을 주면 화면이 움직이는 영역을 따라가요. 클립의 시작과 끝, 화면 크기는 바뀌지 않아요.','Animate the area values to follow a moving region. Clip in and out points and the frame size stay the same.']}),
    row('genGradient','그라디언트 덧입히기','Gradient overlay','generate','그라데이션 색 겹치기 gradient ramp overlay',{
      gradientShape:pick('모양','Shape','linear',['linear','직선','Linear'],['radial','원형','Radial']),gradientAngle:num('각도 (90° = 위에서 아래)','Angle (90° = top to bottom)',0,360,90,'°'),
      startColor:tint('시작 색','Start color','#000000'),startOpacity:num('시작 불투명도','Start opacity',0,100,0,'%'),
      endColor:tint('끝 색','End color','#000000'),endOpacity:num('끝 불투명도','End opacity',0,100,80,'%'),
      gradientPosition:num('가운데 위치','Middle position',0,100,50,'%'),gradientSpread:num('번지는 폭','Spread',1,200,100,'%'),...center(),
      gradientBlend:pick('섞는 방식','Blend','normal',['normal','보통','Normal'],['multiply','곱하기','Multiply'],['screen','스크린','Screen'],['overlay','오버레이','Overlay'])},
      f=>Boolean(f.startOpacity||f.endOpacity)),
    row('genGrid','격자','Grid','generate','그리드 눈금 줄 바둑판 lines graph',{
      gridColumns:num('가로 칸','Columns',1,64,8),gridRows:num('세로 칸','Rows',1,64,6),gridWidth:num('선 굵기 (짧은 변 기준)','Line width (of the short side)',.05,10,.4,'%',.05),
      gridColor:tint('선 색','Line color','#ffffff'),gridOpacity:num('불투명도','Opacity',0,100,60,'%'),
      gridShiftX:num('가로로 밀기 (칸 기준)','Shift X (of a cell)',-100,100,0,'%'),gridShiftY:num('세로로 밀기 (칸 기준)','Shift Y (of a cell)',-100,100,0,'%')},f=>f.gridOpacity>0),
    row('genBox','상자·테두리','Box and border','generate','사각형 프레임 강조 rectangle frame border highlight',{
      boxLeft:num('왼쪽','Left',-50,150,10,'%',.1),boxTop:num('위','Top',-50,150,10,'%',.1),boxWidth:num('너비','Width',0,200,80,'%',.1),boxHeight:num('높이','Height',0,200,80,'%',.1),
      boxLine:num('선 굵기 (짧은 변 기준)','Line width (of the short side)',.05,50,1,'%',.05),boxRadius:num('모서리 둥글게 (짧은 변 기준)','Corner radius (of the short side)',0,50,0,'%',.1),
      boxColor:tint('색','Color','#ffffff'),boxOpacity:num('불투명도','Opacity',0,100,100,'%'),boxFill:flag('안쪽 채우기','Fill the inside')},f=>f.boxOpacity>0&&f.boxWidth>0&&f.boxHeight>0),
    row('genVignette','비네트 (중심·모양·부드러움)','Vignette (center, shape, softness)','generate','비네팅 가장자리 어둡게 스포트라이트 vignette spotlight dark edges',{
      vignetteAmount:num('강도','Amount',0,100,60,'%'),...center(),vignetteSize:num('밝은 영역 크기','Clear size',0,200,60,'%'),vignetteSoftness:num('부드러움','Softness',1,200,80,'%'),
      vignetteShape:pick('모양','Shape','ellipse',['ellipse','타원 (화면비)','Ellipse (frame aspect)'],['circle','원','Circle'],['rectangle','둥근 사각형','Rounded rectangle']),
      vignetteColor:tint('색','Color','#000000')},f=>f.vignetteAmount>0),
    row('genShadow','그림자 (영상)','Drop shadow (video)','generate','드롭 섀도 입체 테두리 shadow depth',{
      shadowShiftX:num('가로 거리 (짧은 변 기준)','Offset X (of the short side)',-30,30,2,'%',.1),shadowShiftY:num('세로 거리 (짧은 변 기준)','Offset Y (of the short side)',-30,30,2,'%',.1),
      shadowBlur:num('번짐 (짧은 변 기준)','Blur (of the short side)',0,20,2,'%',.1),shadowOpacity:num('불투명도','Opacity',0,100,60,'%'),shadowColor:tint('색','Color','#000000'),
      shadowShrink:num('영상 줄이기 (그림자 자리)','Shrink the picture (room for the shadow)',0,50,10,'%',.1)},f=>Boolean(f.shadowOpacity||f.shadowShrink),
      {exact:false,hint:['그림자는 레이어 사각형 안에만 그려져요. 화면을 꽉 채운 영상은 줄이기 값을 주고, 투명 배경 영상은 0으로 두어도 돼요.','The shadow is drawn inside the layer’s rectangle. Shrink a full-frame picture to make room; a picture with transparency can stay at 0.']}),
    row('lookRays','광선','Light rays','stylize','빛줄기 갓레이 빛 번짐 god rays beams volumetric',{
      ...center(50,30),rayLength:num('광선 길이','Ray length',0,100,50,'%'),rayStrength:num('광선 강도','Ray strength',0,200,100,'%'),
      rayThreshold:num('빛으로 볼 밝기','Brightness that shines',0,99,60,'%'),rayColor:tint('광선 색','Ray color','#ffffff')},f=>f.rayStrength>0),
    row('lookEdges','에지 검출','Edge detection','stylize','윤곽선 외곽선 네온 스케치 sobel outline neon sketch',{
      edgeStyle:pick('표현','Style','lines',['lines','선만','Lines only'],['ink','영상 위에 선','Lines over the picture'],['neon','네온 (영상 색)','Neon (picture color)']),
      edgeGain:num('선 강도','Line strength',0,400,150,'%'),edgeCut:num('약한 선 버리기','Drop weak lines',0,100,5,'%'),
      lineColor:tint('선 색','Line color','#ffffff'),paperColor:tint('바탕색 (선만)','Background (lines only)','#000000'),...amount()},lookOn,{exact:false}),
    row('lookContour','등고 외곽선','Contour lines','stylize','등고선 윤곽 단계 topographic isoline outline',{
      contourLevels:num('밝기 단계','Brightness levels',2,32,8),lineColor:tint('선 색','Line color','#101010'),lineOpacity:num('선 불투명도','Line opacity',0,100,80,'%'),
      contourPaper:flag('영상 대신 바탕색 쓰기','Use a background color instead of the picture'),paperColor:tint('바탕색','Background color','#ffffff')},f=>f.contourPaper||f.lineOpacity>0,{exact:false}),
    row('lookCartoon','만화','Cartoon','stylize','카툰 셀 애니 toon cel comic',{
      cartoonLevels:num('색 단계','Color levels',2,16,6),cartoonSmooth:num('부드럽게 (출력 px)','Smoothing (output px)',0,8,2),cartoonInk:num('먹선 강도','Ink strength',0,200,100,'%'),...amount()},lookOn,{exact:false}),
    row('lookSepia','세피아','Sepia','stylize','갈색 옛날 사진 brown antique vintage',amount(),lookOn),
    row('lookDuotone','듀오톤','Duotone','stylize','두 색 이색 그라디언트 맵 two color gradient map',{
      darkColor:tint('어두운 부분 색','Dark color','#1b1f6b'),lightColor:tint('밝은 부분 색','Light color','#ffd166'),...amount()},lookOn),
    row('lookSolarize','솔라리제이션','Solarize','stylize','노광 반전 solarise sabattier',{solarCut:num('반전 시작 밝기','Invert above',0,100,50,'%'),...amount()},lookOn),
    row('lookHalftone','망점','Halftone','stylize','하프톤 인쇄 신문 점 print newspaper dots',{
      dotSize:num('점 간격 (짧은 변 기준)','Dot spacing (of the short side)',.5,10,1.2,'%',.1),dotAngle:num('각도','Angle',0,90,45,'°'),
      inkColor:tint('잉크 색','Ink color','#101010'),paperColor:tint('종이 색','Paper color','#ffffff'),...amount()},lookOn),
    row('timeTrails','잔상·에코','Trails and echo','time','고스트 모션 트레일 빛 궤적 ghost lag echo trail light painting',{
      trailMode:pick('방식','Mode','echo',['echo','겹친 잔상','Repeated echoes'],['light','빛 궤적 (밝은 부분만 남김)','Light trail (keeps bright parts)']),
      trailCount:num('잔상 수','Echoes',1,8,4),trailGap:num('잔상 간격','Frames between echoes',1,6,2,'fr'),trailDecay:num('남는 정도','Persistence',5,98,60,'%')},null,
      {exact:false,hint:['이전 프레임이 필요해요. 재생하면 근사 잔상이 보이고, 멈춘 화면은 정확한 미리보기나 내보내기로 확인하세요. 클립 경계에서 잔상이 새로 시작돼요.',
        'Needs earlier frames. Playback shows an approximation; check a paused frame with the exact preview or an export. Trails restart at every cut.']}),
    row('timeFilm','오래된 필름','Old film','time','스크래치 먼지 깜박임 빈티지 영사기 scratches dust flicker vintage projector',{
      filmFlicker:num('밝기 깜박임','Brightness flicker',0,100,15,'%'),filmScratches:num('긁힌 줄 수','Scratches',0,8,3),filmDust:num('먼지 수','Dust spots',0,12,5),
      filmWeave:num('화면 떨림','Gate weave',0,100,20,'%'),filmFade:num('색 바램','Faded color',0,100,60,'%'),...seed()},
      f=>Boolean(f.filmFlicker||f.filmScratches||f.filmDust||f.filmWeave||f.filmFade),{hint:['같은 패턴 번호와 프레임에서는 항상 같은 흠집이 나와요.','The same pattern number and frame always give the same marks.']}),
    row('timeStrobe','스트로브','Strobe','time','플래시 번쩍임 깜박임 flash blink',{
      strobeEvery:num('반복 간격','Repeat every',2,120,15,'fr'),strobeLength:num('번쩍이는 길이','Flash length',1,60,2,'fr'),
      strobeStyle:pick('방식','Style','color',['color','색으로 덮기','Cover with a color'],['invert','색 반전','Invert colors'],['clear','투명하게','Make transparent']),
      strobeColor:tint('덮는 색','Cover color','#ffffff'),strobeOpacity:num('강도','Strength',0,100,60,'%')},f=>f.strobeOpacity>0,
      {hint:['번쩍임이 1초에 3번을 넘으면 광과민성 발작을 일으킬 수 있어요.','More than three flashes per second can trigger photosensitive seizures.']}),
    row('timeHold','프레임 유지','Frame hold','time','스톱모션 끊김 저프레임 stop motion stutter posterize time low frame rate',{holdFrames:num('한 장면을 유지할 프레임','Frames per picture',1,60,4,'fr')},f=>f.holdFrames>1,{exact:false}),
    row('timeShake','카메라 흔들림','Camera shake','time','핸드헬드 지진 진동 handheld earthquake jitter',{
      shakeX:num('가로 흔들림 (짧은 변 기준)','Horizontal shake (of the short side)',0,20,1.5,'%',.1),shakeY:num('세로 흔들림 (짧은 변 기준)','Vertical shake (of the short side)',0,20,1.5,'%',.1),
      shakePeriod:num('한 번 움직이는 시간','Frames per movement',1,60,4,'fr'),...seed()},f=>Boolean(f.shakeX||f.shakeY),
      {hint:['빈 가장자리가 보이지 않도록 흔들리는 만큼 영상을 조금 키워요.','The picture is enlarged by the largest movement, so no empty edge shows.']}),
    row('vrReframe','360° 영상 시점','360° view','view360','VR 파노라마 구면 리틀 플래닛 equirectangular vr360 panorama little planet yaw pitch roll',{
      vrInput:pick('원본 형식','Source','full',['full','360° 등장방형 (2:1)','360° equirectangular (2:1)'],['half','180° 등장방형','180° equirectangular']),
      vrOutput:pick('보기','View','flat',['flat','일반 화면','Normal view'],['planet','리틀 플래닛','Little planet'],['sphere','360° 그대로 방향만 바꾸기','Keep 360°, turn only']),
      viewYaw:num('좌우 방향 (요)','Yaw',-180,180,0,'°',.1),viewPitch:num('위아래 방향 (피치)','Pitch',-90,90,0,'°',.1),viewRoll:num('기울기 (롤)','Roll',-180,180,0,'°',.1),
      viewFov:num('시야각 (일반 화면은 160°까지)','Field of view (up to 160° for the normal view)',20,340,90,'°')},
      f=>f.vrOutput!=='sphere'||f.vrInput!=='full'||Boolean(f.viewYaw||f.viewPitch||f.viewRoll),
      {hint:['등장방형 원본만 지원해요. 어안 두 개·큐브맵 원본, VR 흔들림 보정, 파일에 넣는 360° 표시 정보는 지원하지 않아요.','Equirectangular sources only. Dual fisheye and cubemap sources, VR stabilization and 360° file metadata are not covered.']}),
    row('vrStereo','스테레오 3D 배치','Stereo 3D layout','view360','입체 좌우 상하 적청 안경 side by side top bottom anaglyph red cyan',{
      stereoInput:pick('원본 배치','Source layout','sbs',['sbs','좌우 나란히','Side by side'],['tb','위아래','Top and bottom']),
      stereoOutput:pick('결과','Result','left',['left','왼쪽 눈만','Left eye only'],['right','오른쪽 눈만','Right eye only'],['sbs','좌우 나란히','Side by side'],['tb','위아래','Top and bottom'],['anaglyph','적청 안경용','Red-cyan anaglyph']),
      swapEyes:flag('왼쪽·오른쪽 눈 바꾸기','Swap the eyes')},f=>f.stereoInput!==f.stereoOutput||f.swapEyes,
      {hint:['두 눈의 그림을 같은 화면 크기에 맞춰 늘이거나 줄여요. 줄 단위 교차 방식과 파일의 입체 표시 정보는 지원하지 않아요.','Each eye is scaled to the same frame size. Interleaved layouts and stereo file metadata are not covered.']})
  ];

  const api=Object.freeze({EFFECTS,quad,convex,quadMatrix,rotatedQuad,shearMatrix,reframe,lensTurn,lensRadius,lensZoom,viewMatrix,area,rnd,filmMarks,shakeAt,sepiaMatrix,rayScales,flashRisk,handles,usable});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  const registry=window.CutStudioEffectRegistry,F=window.CutStudioFeatures;
  for(const def of EFFECTS)registry.register({...def,handles:handles[def.type],apply:preview[def.type]});

  // -- Monitor points --------------------------------------------------------
  F?.register('effect-points',host=>{
    const stage=document.getElementById('viewer-stage'),inspector=document.getElementById('inspector');
    if(!stage||!inspector)return;
    F.ui.style('effect-points',`
#effect-points{position:absolute;inset:0;pointer-events:none;z-index:2}
#effect-points[hidden]{display:none}
#effect-points svg{position:absolute;inset:0;width:100%;height:100%;overflow:visible}
#effect-points path{fill:none;stroke:#fff;stroke-width:1.5;filter:drop-shadow(0 0 1px #000)}
#effect-points path[data-state=error]{stroke:#ff9d8a;stroke-dasharray:5 4}
#effect-points button{position:absolute;width:22px;height:22px;min-height:0;margin:-11px 0 0 -11px;padding:0;border:2px solid #fff;border-radius:50%;background:#7a5af0b0;box-shadow:0 0 0 1px #000;pointer-events:auto;touch-action:none;cursor:move}
#effect-points button:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.fx-flash-warning{color:#ffbcae}
.fx-row label:has(>select){grid-template-columns:1fr minmax(96px,1fr)}`);
    const root=F.ui.node('div'),SVG='http://www.w3.org/2000/svg',svg=document.createElementNS(SVG,'svg'),outline=document.createElementNS(SVG,'path');
    root.id='effect-points';root.hidden=true;root.setAttribute('role','group');svg.setAttribute('aria-hidden','true');
    svg.append(outline);root.append(svg);stage.append(root);
    let chosen=null,drag=null,buttons=[];

    // The effect whose fields were used last, otherwise the last one in the stack with points.
    function target(){
      const clip=host.project?.clips.find(c=>c.id===host.selected),time=host.playhead;
      if(!clip?.effects||host.playing||host.clipLocked(clip)||time<clip.start-1e-6||time>=clip.start+clip.duration-1e-6)return null;
      const fraction=host.limit((time-clip.start)/clip.duration,0,1);
      const values=F.filter('clipEffects',clip.effects,clip,{snap:null,time,fraction})??clip.effects;
      const found=i=>{
        const stored=clip.effects[i],value=values[i]?.type===stored?.type?values[i]:stored,def=registry.get(stored?.type);
        if(!def?.handles||stored.enabled===false)return null;
        const effect=registry.normalize(value),points=def.handles(effect);
        return points.length?{clip,index:i,effect,points,fraction}:null;
      };
      if(chosen?.clip===clip.id){const row=found(chosen.index);if(row)return row;}
      for(let i=clip.effects.length-1;i>=0;i--){const row=found(i);if(row)return row;}
      return null;
    }
    // Position, rotation and size of the layer in canvas pixels, as the compositor draws it.
    function layerBox({clip,fraction}){
      const canvas=host.canvas,media=host.sourceMedia(clip),asset=host.sourceOf(clip);
      const width=media?.naturalWidth||media?.videoWidth||asset?.width,height=media?.naturalHeight||media?.videoHeight||asset?.height;
      if(!(width>0&&height>0))return null;
      const keys=window.CutStudioTransformKeys?.sample(clip.transformKeys,fraction)??{},motion=window.CutStudioMotion?.sample(clip.motionKeys,fraction);
      const size=Math.min(canvas.width/width,canvas.height/height)*(keys.scale??clip.scale);
      return {x:(motion?.x??clip.x+((clip.endX??clip.x)-clip.x)*fraction)*canvas.width,y:(motion?.y??clip.y+((clip.endY??clip.y)-clip.y)*fraction)*canvas.height,
        angle:rad(keys.rotation??clip.rotation),width:width*size,height:height*size};
    }
    function screen(){
      const a=stage.getBoundingClientRect(),b=host.canvas.getBoundingClientRect();
      return {left:b.left-a.left-stage.clientLeft,top:b.top-a.top-stage.clientTop,scale:b.width/host.canvas.width,clientX:b.left,clientY:b.top};
    }
    const toScreen=(box,view,[u,v])=>{
      const x=(u-.5)*box.width,y=(v-.5)*box.height,c=Math.cos(box.angle),s=Math.sin(box.angle);
      return [view.left+(box.x+x*c-y*s)*view.scale,view.top+(box.y+x*s+y*c)*view.scale];
    };
    function toLayer(box,view,ev){
      const x=(ev.clientX-view.clientX)/view.scale-box.x,y=(ev.clientY-view.clientY)/view.scale-box.y,c=Math.cos(box.angle),s=Math.sin(box.angle);
      return [(x*c+y*s)/box.width+.5,(y*c-x*s)/box.height+.5];
    }
    // Only the values a point owns, rounded and limited like typed numbers.
    function moved(row,i,u,v){
      const patch=row.points[i].set(row.effect,u,v),next=registry.normalize({...row.effect,...patch});
      return Object.fromEntries(Object.keys(patch).map(key=>[key,next[key]]));
    }
    function commit(row,patch){
      if(Object.entries(patch).every(([key,value])=>row.effect[key]===value))return;
      if(!usable(row.effect.type,{...row.effect,...patch})){
        host.notify(host.text('꼭짓점이 엇갈리거나 한 줄로 놓여 옮기지 않았어요. 네 점이 볼록한 사각형이 되게 놓으세요.','The corners cross or line up, so nothing was moved. Keep the four points a convex shape.'),true);return;
      }
      const clip=host.project.clips.find(c=>c.id===row.clip.id);
      if(clip?.effects?.[row.index]?.type!==row.effect.type)return;
      host.updateClip(clip.id,{effects:clip.effects.map((f,i)=>i===row.index?{...f,...patch}:f)});
    }
    function show(){
      const row=drag?{...drag.row,effect:{...drag.row.effect,...drag.patch}}:target(),box=row&&layerBox(row);
      root.hidden=!box;
      if(!box)return;
      const view=screen(),places=row.points.map(p=>toScreen(box,view,p.get(row.effect)));
      root.setAttribute('aria-label',host.text('효과 조절점','Effect points'));
      while(buttons.length<places.length){const b=F.ui.node('button');b.type='button';bind(b,buttons.length);buttons.push(b);root.append(b);}
      buttons.forEach((b,i)=>{
        b.hidden=i>=places.length;b.style.display=b.hidden?'none':'';
        if(b.hidden)return;
        b.style.left=places[i][0]+'px';b.style.top=places[i][1]+'px';
        const p=row.points[i],[u,v]=p.get(row.effect);
        b.title=host.text(p.ko,p.en);b.setAttribute('aria-label',b.title+' · X '+(u*100).toFixed(1)+'% · Y '+(v*100).toFixed(1)+'%');
      });
      const corners=places.length===2?[places[0],toScreen(box,view,[row.points[1].get(row.effect)[0],row.points[0].get(row.effect)[1]]),places[1],toScreen(box,view,[row.points[0].get(row.effect)[0],row.points[1].get(row.effect)[1]])]:places;
      outline.setAttribute('d',corners.length===4?'M'+corners.map(p=>p.map(v=>v.toFixed(1)).join(' ')).join('L')+'Z':'');
      outline.dataset.state=usable(row.effect.type,row.effect)?'':'error';
    }
    function bind(button,i){
      button.addEventListener('pointerdown',ev=>{
        const row=target(),box=row&&layerBox(row);
        if(ev.button!==0||!box||host.busy)return;
        ev.preventDefault();button.focus();button.setPointerCapture(ev.pointerId);
        drag={row,patch:{},box};
      });
      button.addEventListener('pointermove',ev=>{
        if(!drag||!button.hasPointerCapture(ev.pointerId))return;
        drag.patch=moved(drag.row,i,...toLayer(drag.box,screen(),ev));
        drag.wait??=requestAnimationFrame(()=>{if(drag){drag.wait=null;host.redraw();show();}});
      });
      const finish=keep=>{
        if(!drag)return;
        const {row,patch}=drag;drag=null;
        if(keep)commit(row,patch);
        host.redraw();show();
      };
      button.addEventListener('pointerup',()=>finish(true));
      button.addEventListener('pointercancel',()=>finish(false));
      button.addEventListener('lostpointercapture',()=>finish(false));
      button.addEventListener('keydown',ev=>{
        if(ev.key==='Escape'&&drag){ev.preventDefault();ev.stopPropagation();finish(false);return;}
        const way={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[ev.key],row=way&&!drag&&!host.busy&&target();
        if(!row||ev.metaKey||ev.ctrlKey||ev.altKey)return;
        ev.preventDefault();ev.stopPropagation();
        const [u,v]=row.points[i].get(row.effect),step=ev.shiftKey?.01:.001;
        commit(row,moved(row,i,u+way[0]*step,v+way[1]*step));
      });
    }
    // While a point is dragged the monitor uses the new values; the project changes once, on release.
    F.addFilter('clipEffects',(effects,clip,context)=>{
      if(!drag||context?.snap||clip.id!==drag.row.clip.id||effects?.[drag.row.index]?.type!==drag.row.effect.type)return undefined;
      return effects.map((f,i)=>i===drag.row.index?{...f,...drag.patch}:f);
    },300);
    inspector.addEventListener('focusin',ev=>{
      const field=ev.target.closest('#fx-stack .fx-row');
      if(field)chosen={clip:host.selected,index:[...inspector.querySelectorAll('#fx-stack .fx-row')].indexOf(field)};
    });
    F.on('inspector',({clip})=>{
      [...inspector.querySelectorAll('.fx-row')].forEach((field,i)=>{
        const effect=registry.normalize(clip?.effects?.[i]),rate=effect&&effect.type===field.dataset.fxType&&registry.effective(effect)?flashRisk(effect,host.project.fps):0;
        if(!rate)return;
        const warning=F.ui.node('p','ceiHint fx-flash-warning',host.text('경고: 화면이 1초에 최대 ','Warning: the picture may flash up to ')+rate.toFixed(1)+
          host.text('번 번쩍일 수 있어요. 광과민성 발작을 막으려면 간격을 늘리거나 강도를 낮추세요.',' times per second. Repeat less often or lower the strength to avoid photosensitive seizures.'));
        warning.setAttribute('role','alert');field.append(warning);
      });
      show();
    });
    F.on('frame',()=>{if(!drag)show();});
    F.on('selection',()=>{if(!drag)show();});
    new ResizeObserver(()=>show()).observe(stage);
  });
})();
