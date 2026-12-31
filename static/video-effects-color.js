// Colour effects: levels, multi-node curves, colour matrix, selective colour, balance,
// colour space conversion and burned-in scopes. Every formula here has the same twin in
// video_effects_color.py, so the preview and the export agree; the inspector tools for
// these effects are in scopes-panel.js.
(() => {
  'use strict';
  const LUMA=[.2126,.7152,.0722],CHANNELS=['rgb','red','green','blue','luma'],MAX_NODES=16;
  const COLORS=['red','green','blue'],IDENTITY=[[1,0,0,0],[0,1,0,0],[0,0,1,0]];
  const SCOPE_ASPECT={waveform:2,parade:2.5,histogram:2,vectorscope:1},ANALYSIS=[256,144];
  const MATRICES={bt601:[.299,.114],bt709:[.2126,.0722],bt2020:[.2627,.0593]};
  const PRIMARIES={bt709:[[.64,.33],[.3,.6],[.15,.06]],bt601ntsc:[[.63,.34],[.31,.595],[.155,.07]],
    bt601pal:[[.64,.33],[.29,.6],[.15,.06]],p3:[[.68,.32],[.265,.69],[.15,.06]],bt2020:[[.708,.292],[.17,.797],[.131,.046]]};
  const D65=[.3127,.329];
  const code=v=>Math.min(255,Math.max(0,Math.floor(v+.5)));
  const range=n=>Array.from({length:n},(_,i)=>i);
  const capital=s=>s[0].toUpperCase()+s.slice(1);

  // -- Curves and levels
  const validNodes=rows=>Array.isArray(rows)&&rows.length>=2&&rows.length<=MAX_NODES&&rows.every((row,i)=>
    Array.isArray(row)&&row.length===2&&row.every(v=>Number.isInteger(v)&&v>=0&&v<=255)&&(!i||row[0]>rows[i-1][0]));
  // Function of a 0..255 value through every node. It never overshoots between two nodes.
  function curve(nodes,smooth=true){
    const xs=nodes.map(n=>n[0]),ys=nodes.map(n=>n[1]),last=xs.length-1;
    const gaps=range(last).map(i=>xs[i+1]-xs[i]),slopes=range(last).map(i=>(ys[i+1]-ys[i])/gaps[i]);
    const tangents=[slopes[0]];
    for(let i=1;i<last;i++){
      const a=slopes[i-1],b=slopes[i],w1=2*gaps[i]+gaps[i-1],w2=gaps[i]+2*gaps[i-1];
      tangents.push(a*b<=0?0:(w1+w2)/(w1/a+w2/b));
    }
    tangents.push(slopes[last-1]);
    return x=>{
      if(x<=xs[0])return ys[0];
      if(x>=xs[last])return ys[last];
      let i=0;while(x>xs[i+1])i++;
      const h=gaps[i],t=(x-xs[i])/h,u=1-t;
      if(!smooth)return ys[i]+(ys[i+1]-ys[i])*t;
      return (1+2*t)*u*u*ys[i]+t*u*u*h*tangents[i]+t*t*(3-2*t)*ys[i+1]-t*t*u*h*tangents[i+1];
    };
  }
  function curveOf(effect,channel){
    const nodes=effect.nodes?.[channel];
    if(!validNodes(nodes)||nodes[0][0]===0&&nodes.at(-1)[0]===255&&nodes.every(([x,y])=>x===y))return null;
    return curve(nodes,effect.interpolation!=='linear');
  }
  function curveTables(effect){
    const master=curveOf(effect,'rgb'),own=COLORS.map(c=>curveOf(effect,c)),same=x=>x;
    if(!master&&!own.some(Boolean))return null;
    return own.map(fn=>range(256).map(x=>code((master??same)((fn??same)(x)))));
  }
  function lumaTable(effect){const fn=curveOf(effect,'luma');return fn&&range(256).map(fn);}
  function lumaShift(table){
    return (r,g,b)=>{
      const y=Math.min(255,255*(LUMA[0]*r+LUMA[1]*g+LUMA[2]*b)),i=Math.min(254,Math.floor(y));
      const shift=(table[i]+(table[i+1]-table[i])*(y-i)-y)/255;
      return [r+shift,g+shift,b+shift];
    };
  }
  function level(x,black,white,gamma,low,high){
    const v=Math.min(1,Math.max(0,(x-black)/Math.max(1,white-black)));
    return low+(high-low)*(gamma===1?v:v**(1/gamma));
  }
  const LEVEL_NAMES=['InBlack','InWhite','Gamma','OutBlack','OutWhite'];
  function levelTables(effect){
    const master=LEVEL_NAMES.map(n=>effect[n[0].toLowerCase()+n.slice(1)]),own=COLORS.map(c=>LEVEL_NAMES.map(n=>effect[c+n]));
    const neutral=row=>row.join()==='0,255,1,0,255';
    if(neutral(master)&&own.every(neutral))return null;
    return own.map(row=>range(256).map(x=>code(level(level(x,...row),...master))));
  }
  const toLinear=v=>v<=.04045?v/12.92:((v+.055)/1.055)**2.4;
  const toCode=v=>{v=Math.max(0,Math.min(1,v));return v<=.0031308?12.92*v:1.055*v**(1/2.4)-.055;};
  // Gains and exposure in linear light, then the black and white point in display values.
  function balanceTables(effect){
    const gains=COLORS.map(c=>effect[c+'Gain']),black=effect.blackPoint/100,white=effect.whitePoint/100;
    if(gains.every(g=>g===100)&&!effect.exposure&&!black&&white===1)return null;
    return gains.map(gain=>range(256).map(x=>code(255*(toCode(toLinear(x/255)*gain/100*2**effect.exposure)-black)/(white-black))));
  }

  // -- Matrix
  function matrixRows(effect){
    const rows=COLORS.map((target,i)=>{
      if(!effect['use'+capital(target)])return IDENTITY[i];
      let row=COLORS.map(source=>effect[target+'From'+capital(source)]/100);
      const total=row[0]+row[1]+row[2];
      if(effect.keepSum&&Math.abs(total)>=.01)row=row.map(v=>v/total);
      return [...row,effect[target+'Offset']/100];
    });
    if(effect.view==='color')return rows;
    const shown=effect.view==='luma'?range(4).map(k=>LUMA[0]*rows[0][k]+LUMA[1]*rows[1][k]+LUMA[2]*rows[2][k]):rows[COLORS.indexOf(effect.view)];
    return [shown,shown,shown];
  }
  const neutralRows=rows=>rows.every((row,i)=>row.every((v,k)=>Math.abs(v-IDENTITY[i][k])<1e-9));
  // Lowest and highest code each output can reach before it is cut to 0..255.
  const matrixReach=rows=>rows.map(([r,g,b,offset])=>[Math.min(0,r)+Math.min(0,g)+Math.min(0,b)+offset,
    Math.max(0,r)+Math.max(0,g)+Math.max(0,b)+offset].map(v=>Math.round(v*255)));

  // -- Selective colour
  const smooth=t=>t<=0?0:t>=1?1:t*t*(3-2*t);
  const band=(low,high,soft)=>soft?v=>smooth((v-low+soft)/soft)*smooth((high+soft-v)/soft):v=>v>=low&&v<=high?1:0;
  const modulo=(v,n)=>((v%n)+n)%n;
  const hueOf=(r,g,b,top,chroma)=>top===r?60*modulo((g-b)/chroma,6):top===g?60*((b-r)/chroma+2):60*((r-g)/chroma+4);
  // How strongly a colour belongs to the selection, 0..1.
  function weight(effect){
    const {hue:center,hueSoft:soft,invert}=effect,half=effect.hueWidth/2;
    const saturation=band(effect.satMin,effect.satMax,effect.satSoft),luma=band(effect.lumaMin,effect.lumaMax,effect.lumaSoft);
    return (r,g,b)=>{
      const top=Math.max(r,g,b),chroma=top-Math.min(r,g,b);let value=1;
      if(half<180){
        const distance=chroma?Math.abs(modulo(hueOf(r,g,b,top,chroma)-center+540,360)-180)-half:360;
        value=distance<=0?1:soft?smooth(1-distance/soft):0;
      }
      if(value)value*=saturation(chroma*100);
      if(value)value*=luma(100*(LUMA[0]*r+LUMA[1]*g+LUMA[2]*b));
      return invert?1-value:value;
    };
  }
  function fromHsl(h,s,l){
    const chroma=(1-Math.abs(2*l-1))*s,x=modulo(h/60,6),second=chroma*(1-Math.abs(x%2-1)),low=l-chroma/2,high=chroma+low,middle=second+low;
    return [[high,middle,low],[middle,high,low],[low,high,middle],[low,middle,high],[middle,low,high],[high,low,middle]][Math.min(5,Math.floor(x))];
  }
  function selective(effect){
    const belongs=weight(effect),view=effect.maskView;
    return (r,g,b)=>{
      const w=belongs(r,g,b);
      if(view==='matte')return [w,w,w];
      let out=[r,g,b];
      if(w){
        const top=Math.max(r,g,b),bottom=Math.min(r,g,b),chroma=top-bottom,l=(top+bottom)/2;
        const s=chroma?Math.min(1,chroma/(1-Math.abs(2*l-1))):0,hue=chroma?hueOf(r,g,b,top,chroma):0,light=w*effect.lightness/100;
        const gain=1+w*(effect.saturation/100+effect.vibrance/100*(1-s));
        out=fromHsl(modulo(hue+w*effect.hueShift,360),Math.min(1,Math.max(0,s*gain)),l+light*(light>0?1-l:l));
      }
      if(view==='overlay'){
        const gray=.35*(LUMA[0]*r+LUMA[1]*g+LUMA[2]*b);
        out=out.map(v=>gray+(v-gray)*w);
      }
      return out;
    };
  }
  const selectiveActive=e=>e.maskView!=='off'||!!(e.hueShift||e.saturation||e.vibrance||e.lightness);

  // -- Colour space
  const multiply=(a,b)=>range(3).map(i=>range(3).map(j=>a[i][0]*b[0][j]+a[i][1]*b[1][j]+a[i][2]*b[2][j]));
  function inverse([[a,b,c],[d,e,f],[g,h,i]]){
    const det=a*(e*i-f*h)-b*(d*i-f*g)+c*(d*h-e*g);
    return [[(e*i-f*h)/det,(c*h-b*i)/det,(b*f-c*e)/det],[(f*g-d*i)/det,(a*i-c*g)/det,(c*d-a*f)/det],[(d*h-e*g)/det,(b*g-a*h)/det,(a*e-b*d)/det]];
  }
  function toYcc(name){
    const [red,blue]=MATRICES[name],green=1-red-blue;
    return [[red,green,blue],[-red/(2-2*blue),-green/(2-2*blue),.5],[.5,-green/(2-2*red),-blue/(2-2*red)]];
  }
  function toXyz(name){
    const columns=PRIMARIES[name].map(([x,y])=>[x/y,1,(1-x-y)/y]),base=range(3).map(i=>columns.map(c=>c[i]));
    const white=[D65[0]/D65[1],1,(1-D65[0]-D65[1])/D65[1]],scale=inverse(base).map(row=>row[0]*white[0]+row[1]*white[1]+row[2]*white[2]);
    return base.map(row=>row.map((v,j)=>v*scale[j]));
  }
  function convertRows(effect){
    const fix=effect.matrixFrom===effect.matrixTo?IDENTITY.map(row=>row.slice(0,3)):multiply(inverse(toYcc(effect.matrixTo)),toYcc(effect.matrixFrom));
    const [gain,offset]=effect.rangeFrom==='limited'?[255/219,-16/219]:[1,0];
    return fix.map(row=>[...row.map(v=>v*gain),offset*(row[0]+row[1]+row[2])]);
  }
  const rangeOut=(effect,v)=>effect.rangeTo==='limited'?v*219/255+16/255:v;
  const gamutRows=effect=>effect.gamutFrom===effect.gamutTo?null:multiply(inverse(toXyz(effect.gamutTo)),toXyz(effect.gamutFrom));
  const decode709=v=>{v=Math.min(1,Math.max(0,v));return v<.081?v/4.5:((v+.099)/1.099)**(1/.45);};
  const encode709=v=>{v=Math.min(1,Math.max(0,v));return v<.018?4.5*v:1.099*v**.45-.099;};
  function convert(effect){
    const rows=convertRows(effect),gamut=gamutRows(effect);
    return (r,g,b)=>{
      let rgb=rows.map(row=>row[0]*r+row[1]*g+row[2]*b+row[3]);
      if(gamut){const [x,y,z]=rgb.map(decode709);rgb=gamut.map(row=>encode709(row[0]*x+row[1]*y+row[2]*z));}
      return rgb.map(v=>rangeOut(effect,v));
    };
  }
  const convertActive=e=>e.matrixFrom!==e.matrixTo||e.rangeFrom!==e.rangeTo||e.gamutFrom!==e.gamutTo;

  // -- Scopes
  function scopeBox(effect,width,height){
    const aspect=SCOPE_ASPECT[effect.scope];let w=width*effect.size/100,h=w/aspect;
    if(h>height){w=height*aspect;h=height;}
    w=Math.min(width,Math.max(2,Math.floor(w/2)*2));h=Math.min(height,Math.max(2,Math.floor(h/2)*2));
    return [Math.floor((width-w)*effect.posX/100+.5),Math.floor((height-h)*effect.posY/100+.5),w,h];
  }
  // Counts `data` (opaque RGBA, columns × rows) the way FFmpeg's waveform, histogram and
  // vectorscope filters do. Returns {width, height, data} with opaque RGBA pixels.
  function scopePicture(scope,data,columns,rows,gain){
    const step=Math.floor(gain/500*255+.5);
    const make=(width,height)=>{const out=new Uint8ClampedArray(width*height*4);for(let i=3;i<out.length;i+=4)out[i]=255;return {width,height,data:out};};
    if(scope==='histogram'){
      const out=make(256,200);
      for(let c=0;c<3;c++){
        const counts=new Uint32Array(256);for(let i=c;i<data.length;i+=4)counts[data[i]]++;
        const peak=Math.max(1,...counts);
        for(let x=0;x<256;x++)for(let y=200-Math.ceil(counts[x]*200/peak);y<200;y++)out.data[(y*256+x)*4+c]=255;
      }
      return out;
    }
    if(scope==='vectorscope'){
      const counts=new Uint32Array(65536),out=make(256,256);
      for(let i=0;i<data.length;i+=4){
        const y=LUMA[0]*data[i]+LUMA[1]*data[i+1]+LUMA[2]*data[i+2];
        counts[(255-code((data[i]-y)/1.5748+128))*256+code((data[i+2]-y)/1.8556+128)]++;
      }
      counts.forEach((n,i)=>{
        if(!n)return;
        const y=Math.min(255,n*step),cb=i%256-128,cr=127-Math.floor(i/256);
        out.data[i*4]=y+1.5748*cr;out.data[i*4+1]=y-.1873*cb-.4681*cr;out.data[i*4+2]=y+1.8556*cb;
      });
      return out;
    }
    const parade=scope==='parade',out=make(columns*(parade?3:1),256),counts=new Uint32Array(out.width*256);
    for(let i=0,at=0;i<data.length;i+=4,at++){
      const x=at%columns;
      if(parade)for(let c=0;c<3;c++)counts[(255-data[i+c])*out.width+x+c*columns]++;
      else counts[(255-code(LUMA[0]*data[i]+LUMA[1]*data[i+1]+LUMA[2]*data[i+2]))*out.width+x]++;
    }
    counts.forEach((n,i)=>{
      if(!n)return;
      const v=Math.min(255,n*step);
      if(parade)out.data[i*4+Math.floor(i%out.width/columns)]=v;
      else{out.data[i*4]=v*.56;out.data[i*4+1]=v*.91;out.data[i*4+2]=v;}
    });
    return out;
  }

  // -- Preview
  const GL=()=>window.CutStudioEffectGL;
  const TABLE_CODE=`vec3 tabled(vec3 c){ivec3 i=ivec3(floor(c*255.+.5));
    return vec3(texelFetch(table,ivec2(i.r,0),0).r,texelFetch(table,ivec2(i.g,0),0).g,texelFetch(table,ivec2(i.b,0),0).b);}`;
  const TABLE_PASS=TABLE_CODE+'vec4 effect(vec2 p){vec4 c=at(p);return vec4(tabled(c.rgb),c.a);}';
  // The luma curve follows the channel tables in the same strip, as 16 bit numbers in red and green.
  const CURVES_PASS=TABLE_CODE+`float curveAt(int i){vec4 t=texelFetch(table,ivec2(256+i,0),0);return (floor(t.r*255.+.5)*256.+floor(t.g*255.+.5))/65535.;}
    vec4 effect(vec2 p){vec4 c=at(p);c.rgb=tabled(c.rgb);float y=min(255.,255.*luma(c.rgb));int i=min(254,int(y));
    return vec4(c.rgb+mix(curveAt(i),curveAt(i+1),y-float(i))-y/255.,c.a);}`;
  // Exact halves round up in the export as well (ROUND in video_effects_color.py).
  const AFFINE_PASS=`vec4 effect(vec2 p){vec4 c=at(p),v=vec4(c.rgb,1.);
    return vec4(vec3(dot(rowRed,v),dot(rowGreen,v),dot(rowBlue,v))+.002/255.,c.a);}`;
  const GAMUT_PASS=`vec3 decoded(vec3 v){v=clamp(v,0.,1.);return mix(pow((v+.099)/1.099,vec3(1./.45)),v/4.5,lessThan(v,vec3(.081)));}
    vec3 encoded(vec3 v){v=clamp(v,0.,1.);return mix(1.099*pow(v,vec3(.45))-.099,4.5*v,lessThan(v,vec3(.018)));}
    vec4 effect(vec2 p){vec4 c=at(p),v=vec4(c.rgb,1.);
    vec3 x=decoded(vec3(dot(rowRed,v),dot(rowGreen,v),dot(rowBlue,v)));
    x=encoded(vec3(dot(gamutRed,x),dot(gamutGreen,x),dot(gamutBlue,x)));return vec4(x*rangeEnd.x+rangeEnd.y,c.a);}`;
  const SELECTIVE_PASS=`float ease(float t){t=clamp(t,0.,1.);return t*t*(3.-2.*t);}
    float band(float v,vec3 b){if(b.z==0.)return v>=b.x-.0001&&v<=b.y+.0001?1.:0.;return ease((v-b.x+b.z)/b.z)*ease((b.y+b.z-v)/b.z);}
    float hueOf(vec3 c,float top,float chroma){return top==c.r?60.*mod((c.g-c.b)/chroma,6.):top==c.g?60.*((c.b-c.r)/chroma+2.):60.*((c.r-c.g)/chroma+4.);}
    vec3 fromHsl(float h,float s,float l){vec3 k=clamp(abs(mod(h/60.+vec3(0.,4.,2.),6.)-3.)-1.,0.,1.);return l+s*(k-.5)*(1.-abs(2.*l-1.));}
    vec4 effect(vec2 p){vec4 c=at(p);float top=max(c.r,max(c.g,c.b)),bottom=min(c.r,min(c.g,c.b)),chroma=top-bottom,w=1.;
    float h=chroma>0.?hueOf(c.rgb,top,chroma):0.;
    if(hueRange.y<180.){float d=chroma>0.?abs(mod(h-hueRange.x+540.,360.)-180.)-hueRange.y:360.;w=d<=0.?1.:hueRange.z>0.?ease(1.-d/hueRange.z):0.;}
    w*=band(chroma*100.,satRange)*band(luma(c.rgb)*100.,lumaRange);if(inverted)w=1.-w;
    if(view==1.)return vec4(vec3(w),c.a);
    vec3 v=c.rgb;if(w>0.){float l=(top+bottom)*.5,s=chroma>0.?min(1.,chroma/(1.-abs(2.*l-1.))):0.,light=w*change.w;
    v=fromHsl(h+w*change.x+360.,clamp(s*(1.+w*(change.y+change.z*(1.-s))),0.,1.),l+light*(light>0.?1.-l:l));}
    if(view==2.)v=mix(vec3(.35*luma(c.rgb)),v,w);
    return vec4(v,c.a);}`;
  function strip(context,tables,luma=null){
    const canvas=context.scratch('table',luma?512:256,1),draw=canvas.getContext('2d'),image=draw.createImageData(canvas.width,1),{data}=image;
    for(let i=0;i<256;i++){for(let c=0;c<3;c++)data[i*4+c]=tables[c][i];data[i*4+3]=255;}
    luma?.forEach((v,i)=>{const n=Math.round(v*257);data.set([n>>8,n&255,0,255],(256+i)*4);});
    draw.putImageData(image,0,0);return canvas;
  }
  const applyTables=(input,tables,context)=>tables?GL()?.run('color-table',[TABLE_PASS],input,{textures:{table:strip(context,tables)}})??null:input;
  function applyCurves(input,effect,context){
    const tables=curveTables(effect),luma=lumaTable(effect),same=range(256);
    if(!luma)return applyTables(input,tables,context);
    return GL()?.run('color-curves',[CURVES_PASS],input,{textures:{table:strip(context,tables??[same,same,same],luma)}})??null;
  }
  const rowUniforms=rows=>({rowRed:rows[0],rowGreen:rows[1],rowBlue:rows[2]});
  const applyRows=(input,rows)=>GL()?.run('color-affine',[AFFINE_PASS],input,{uniforms:rowUniforms(rows)})??null;
  function applyConvert(input,effect){
    const rows=convertRows(effect),gamut=gamutRows(effect);
    if(!gamut)return applyRows(input,rows.map(row=>[...row.slice(0,3).map(v=>rangeOut(effect,v)-rangeOut(effect,0)),rangeOut(effect,row[3])]));
    return GL()?.run('color-gamut',[GAMUT_PASS],input,{uniforms:{...rowUniforms(rows),gamutRed:gamut[0],gamutGreen:gamut[1],gamutBlue:gamut[2],
      rangeEnd:effect.rangeTo==='limited'?[219/255,16/255]:[1,0]}})??null;
  }
  const applySelective=(input,e)=>GL()?.run('color-selective',[SELECTIVE_PASS],input,{uniforms:{
    hueRange:[e.hue,e.hueWidth/2,e.hueSoft],satRange:[e.satMin,e.satMax,e.satSoft],lumaRange:[e.lumaMin,e.lumaMax,e.lumaSoft],
    change:[e.hueShift,e.saturation/100,e.vibrance/100,e.lightness/100],view:['off','matte','overlay'].indexOf(e.maskView),inverted:e.invert}})??null;
  // The picture on black, reduced to the size that the export analyses.
  function readPicture(input,context,name='read'){
    const small=context.scratch(name,...ANALYSIS),draw=small.getContext('2d',{willReadFrequently:true});
    draw.fillStyle='#000';draw.fillRect(0,0,...ANALYSIS);draw.imageSmoothingQuality='high';draw.drawImage(input,0,0,...ANALYSIS);
    return draw.getImageData(0,0,...ANALYSIS).data;
  }
  function applyScope(input,effect,context){
    const {width,height}=context,[x,y,w,h]=scopeBox(effect,width,height),picture=scopePicture(effect.scope,readPicture(input,context),...ANALYSIS,effect.gain);
    const scope=context.scratch('scope',picture.width,picture.height),out=context.scratch('result'),draw=out.getContext('2d');
    scope.getContext('2d').putImageData(new ImageData(picture.data,picture.width,picture.height),0,0);
    draw.drawImage(input,0,0);draw.globalAlpha=effect.opacity/100;draw.drawImage(scope,x,y,w,h);
    if(effect.grid){
      const vector=effect.scope==='vectorscope',line=1; // One layer pixel, as in the export.
      draw.fillStyle='rgba(255,255,255,.25)';
      for(let i=0;i<(vector?2:4);i++)draw.fillRect(x,y+h*i/(vector?2:4),w,line);
      for(let i=0;i<(vector?2:1);i++)draw.fillRect(x+w*i/2,y,line,h);
    }
    return out;
  }

  // -- Catalogue
  const number=(ko,en,min,max,value,unit,step=1)=>({ko,en,min,max,step,value,...(unit?{unit}:{})});
  const toggle=(ko,en,value)=>({ko,en,kind:'toggle',value});
  const select=(ko,en,value,choices)=>({ko,en,kind:'select',value,choices});
  const COLOR_NAMES={red:['빨강','Red'],green:['초록','Green'],blue:['파랑','Blue']};
  function levelParams(){
    const params={};
    for(const [prefix,ko,en] of [['','전체','RGB'],...COLORS.map(c=>[c,...COLOR_NAMES[c]])])
      for(const [name,koName,enName,...rest] of [['InBlack','입력 검정','input black',0,254,0],['InWhite','입력 흰색','input white',1,255,255],
        ['Gamma','감마','gamma',.1,9.9,1,'',.01],['OutBlack','출력 검정','output black',0,255,0],['OutWhite','출력 흰색','output white',0,255,255]])
        params[prefix?prefix+name:name[0].toLowerCase()+name.slice(1)]=number(ko+' '+koName,en+' '+enName,...rest);
    return params;
  }
  function matrixParams(){
    const params={};
    COLORS.forEach((target,i)=>{
      const [ko,en]=COLOR_NAMES[target];
      COLORS.forEach((source,j)=>{params[target+'From'+capital(source)]=number(ko+' 출력 ← '+COLOR_NAMES[source][0],en+' out ← '+COLOR_NAMES[source][1].toLowerCase(),-200,200,i===j?100:0,'%');});
      params[target+'Offset']=number(ko+' 출력 더하기',en+' out offset',-100,100,0,'%');
    });
    return {...params,keepSum:toggle('흰색·회색 유지 (행 합계를 100%로)','Keep white and gray (each row adds up to 100%)',false),
      useRed:toggle('빨강 채널 처리','Process red',true),useGreen:toggle('초록 채널 처리','Process green',true),useBlue:toggle('파랑 채널 처리','Process blue',true),
      view:select('표시할 채널','Shown channel','color',[['color','전체 색','Full colour'],['red','빨강만','Red only'],['green','초록만','Green only'],['blue','파랑만','Blue only'],['luma','휘도만','Luma only']])};
  }
  const SPACES=[['bt601','BT.601 (SD)','BT.601 (SD)'],['bt709','BT.709 (HD)','BT.709 (HD)'],['bt2020','BT.2020 (UHD)','BT.2020 (UHD)']];
  const RANGES=[['full','전체 범위 0–255','Full range 0–255'],['limited','제한 범위 16–235','Limited range 16–235']];
  const GAMUTS=[['bt709','BT.709 / sRGB','BT.709 / sRGB'],['bt601ntsc','BT.601 NTSC','BT.601 NTSC'],['bt601pal','BT.601 PAL','BT.601 PAL'],['p3','Display P3','Display P3'],['bt2020','BT.2020','BT.2020']];
  const EFFECTS=[
    {type:'toneCurves',ko:'다중 노드 곡선',en:'Multi-node curves',category:'color',aliases:'커브 곡선 휘도 루마 채널 톤 대비 제어점 노드 rgb curves luma tone contrast node bezier',
      hint:['채널 곡선 → 전체(RGB) 곡선 → 휘도 곡선 순서로 적용해요. 휘도 곡선은 색 차이를 유지하고 밝기만 옮겨요.','Applies the channel curves, then the RGB curve, then the luma curve. The luma curve moves brightness and keeps colour differences.'],
      params:{interpolation:select('점 사이 연결','Between points','smooth',[['smooth','부드럽게 (튀어 오르지 않음)','Smooth (no overshoot)'],['linear','직선','Straight lines']])},
      active:e=>CHANNELS.some(c=>curveOf(e,c)),apply:applyCurves},
    {type:'colorLevels',ko:'채널 레벨',en:'Channel levels',category:'color',aliases:'레벨 입력 출력 감마 검정 흰색 포인트 levels input output gamma black white point',
      hint:['채널 레벨을 먼저, 전체 레벨을 나중에 적용해요. 출력 검정이 출력 흰색보다 크면 밝기가 뒤집혀요.','Applies the channel levels first, then the RGB levels. An output black above the output white inverts the picture.'],
      params:levelParams(),active:e=>!!levelTables(e),apply:(input,e,context)=>applyTables(input,levelTables(e),context)},
    {type:'colorMatrix',ko:'컬러 매트릭스',en:'Colour matrix',category:'color',aliases:'채널 믹서 혼합 계수 세피아 흑백 채널 분리 channel mixer matrix sepia plane swap grayscale',
      hint:['출력마다 빨강·초록·파랑 입력을 섞어요. 0–255를 벗어난 값은 마지막에 한 번 잘려요.','Mixes the red, green and blue input into each output. Values outside 0–255 are cut once, at the end.'],
      params:matrixParams(),active:e=>!neutralRows(matrixRows(e)),apply:(input,e)=>applyRows(input,matrixRows(e))},
    {type:'selectiveColor',ko:'선택 색상 보정',en:'Selective colour',category:'color',aliases:'세컨더리 색상 범위 HSL 채도 활기 피부 하늘 마스크 secondary qualifier hue saturation vibrance lightness skin sky matte',
      hint:['색상·채도·휘도 범위에 모두 드는 색만 바꿔요. 선택 영역 보기를 켜 두면 내보낸 영상에도 그대로 나와요.','Changes only colours inside the hue, saturation and luma ranges. A visible selection is also exported.'],
      params:{hue:number('선택할 색상','Hue to select',0,360,0,'°'),hueWidth:number('색상 폭 (360은 모든 색)','Hue width (360 is every hue)',0,360,60,'°'),hueSoft:number('색상 경계 부드러움','Hue edge softness',0,180,20,'°'),
        satMin:number('채도 최소','Saturation from',0,100,10,'%'),satMax:number('채도 최대','Saturation to',0,100,100,'%'),satSoft:number('채도 경계 부드러움','Saturation edge softness',0,100,10,'%'),
        lumaMin:number('휘도 최소','Luma from',0,100,0,'%'),lumaMax:number('휘도 최대','Luma to',0,100,100,'%'),lumaSoft:number('휘도 경계 부드러움','Luma edge softness',0,100,10,'%'),
        invert:toggle('선택 반전','Invert the selection',false),
        hueShift:number('색상 이동','Hue shift',-180,180,0,'°'),saturation:number('채도 변경','Saturation change',-100,100,0,'%'),vibrance:number('활기 (옅은 색 위주)','Vibrance (pale colours first)',-100,100,0,'%'),lightness:number('밝기 변경','Lightness change',-100,100,0,'%'),
        maskView:select('선택 영역 보기','Show the selection','off',[['off','끄기','Off'],['matte','흑백 마스크','Black and white mask'],['overlay','선택 밖을 어두운 회색으로','Gray out the rest']])},
      active:selectiveActive,apply:applySelective},
    {type:'autoBalance',ko:'화이트밸런스·노출 맞춤',en:'White balance and exposure match',category:'color',aliases:'자동 화이트밸런스 자동 노출 검정 흰색 포인트 색온도 auto white balance auto exposure black white point gray neutral',
      hint:['현재 프레임을 분석해 값을 채울 수 있어요. 값은 고정되고, 재생 중에 저절로 바뀌지 않아요.','Analyse the current frame to fill in the values. They stay fixed and never change during playback.'],
      params:{redGain:number('빨강 배율','Red gain',10,400,100,'%',.1),greenGain:number('초록 배율','Green gain',10,400,100,'%',.1),blueGain:number('파랑 배율','Blue gain',10,400,100,'%',.1),
        exposure:number('노출','Exposure',-4,4,0,'EV',.01),blackPoint:number('검정 포인트','Black point',0,60,0,'%',.1),whitePoint:number('흰색 포인트','White point',40,100,100,'%',.1)},
      active:e=>!!balanceTables(e),apply:(input,e,context)=>applyTables(input,balanceTables(e),context)},
    {type:'colorConvert',ko:'색공간·범위 변환',en:'Colour space and range conversion',category:'color',aliases:'BT.601 BT.709 BT.2020 P3 행렬 색역 제한 범위 전체 범위 matrix gamut primaries limited full range',
      hint:['순서: 입력 범위 → YCbCr 행렬 교정 → 색역 변환(BT.709 전달 함수) → 자르기 → 출력 범위. 8비트 RGB로 처리해요.','Order: input range, YCbCr matrix correction, gamut (BT.709 transfer), clipping, output range. Processed in 8-bit RGB.'],
      params:{matrixFrom:select('원본을 풀 때 쓴 행렬','Matrix the source was decoded with','bt709',SPACES),matrixTo:select('원본의 올바른 행렬','Correct matrix of the source','bt709',SPACES),
        rangeFrom:select('입력 범위','Input range','full',RANGES),rangeTo:select('출력 범위','Output range','full',RANGES),
        gamutFrom:select('입력 색역','Input gamut','bt709',GAMUTS),gamutTo:select('출력 색역','Output gamut','bt709',GAMUTS)},
      active:convertActive,apply:applyConvert},
    {type:'scopeOverlay',ko:'색상 분석 오버레이',en:'Burned-in colour scope',category:'color',aliases:'스코프 파형 벡터스코프 히스토그램 퍼레이드 분석 기록 waveform vectorscope histogram parade scope burn in',exact:false,
      hint:['효과 순서에서 이 위치까지 적용된 화면을 분석해 영상에 함께 기록해요. 세로축은 위가 흰색(255)이고 눈금은 25%마다 있어요.','Analyses the picture as it is at this place in the stack and records the scope into the video. White (255) is at the top; the grid marks every 25%.'],
      params:{scope:select('분석 종류','Scope','waveform',[['waveform','휘도 파형','Luma waveform'],['parade','RGB 퍼레이드','RGB parade'],['histogram','RGB 히스토그램','RGB histogram'],['vectorscope','벡터스코프','Vectorscope']]),
        size:number('너비','Width',10,100,35,'%'),posX:number('가로 위치','Horizontal position',0,100,100,'%'),posY:number('세로 위치','Vertical position',0,100,100,'%'),
        opacity:number('불투명도','Opacity',0,100,85,'%'),gain:number('점 밝기 (히스토그램 제외)','Trace brightness (not for the histogram)',1,100,40,'%'),grid:toggle('눈금','Grid',true)},
      active:e=>e.opacity>0,apply:applyScope},
  ];
  const api=Object.freeze({EFFECTS,CHANNELS,COLORS,LUMA,MAX_NODES,ANALYSIS,code,validNodes,curve,curveTables,lumaTable,lumaShift,levelTables,balanceTables,toLinear,toCode,
    matrixRows,neutralRows,matrixReach,weight,selective,convertRows,gamutRows,convert,scopeBox,scopePicture});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  window.CutStudioColorEffects=api;
  for(const def of EFFECTS)window.CutStudioEffectRegistry?.register(def);
})();
