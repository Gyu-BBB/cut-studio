
window.CutStudioFx=(()=>{
  'use strict';
  const K={title:['효과 스택','Effect stack'],add:['효과 추가','Add effect'],gaussianBlur:['가우시안 블러','Gaussian Blur'],posterize:['포스터화','Posterize'],sharpen:['선명하게 (언샵 마스크)','Sharpen (unsharp mask)'],
    x:['가로 반경','Horizontal radius'],y:['세로 반경','Vertical radius'],levels:['단계','Levels'],amount:['강도 (%)','Amount (%)'],radius:['반경 (픽셀)','Radius (px)'],threshold:['임계값','Threshold'],
    up:['위로','Move up'],down:['아래로','Move down'],remove:['제거','Remove'],enabled:['사용','Enabled']};
  const options={
    gaussianBlur:{x:[0,24,4],y:[0,24,4]},
    posterize:{levels:[2,32,5]},
    sharpen:{amount:[0,200,75],radius:[1,6,1],threshold:[0,64,4]},
  };
  const effective=f=>f.enabled!==false&&(f.type==='gaussianBlur'?Boolean(f.x||f.y):f.type==='sharpen'?f.amount>0:f.type==='posterize');
  const tr=k=>K[k][document.documentElement.lang==='en'?1:0];
  const el=(tag,label)=>{const n=document.createElement(tag);if(label)n.textContent=label;return n;};
  function render(root,c,update){
    if(!root)return;
    root.querySelector('#fx-stack')?.remove();
    if(!c||!['video','image'].includes(c.kind))return;
    const choices=c.effects||[], panel=el('section');panel.className='ceiSection';panel.id='fx-stack';
    panel.append(el('h3',tr('title')));
    const line=el('div');line.className='ceiActions';
    const pick=el('select');pick.id='fx-type';pick.setAttribute('aria-label',tr('add'));
    for(const k of Object.keys(options)){const o=el('option',tr(k));o.value=k;pick.append(o);}
    const push=el('button',tr('add'));push.type='button';push.id='fx-add';push.disabled=choices.length>=8;
    push.addEventListener('click',()=>{
      if(!Object.hasOwn(options,pick.value))return;
      const params=Object.fromEntries(Object.entries(options[pick.value]).map(([key,[,,value]])=>[key,value]));
      update(c.id,{effects:[...choices,{type:pick.value,enabled:true,...params}]});
    });
    line.append(pick,push);panel.append(line);
    for(const [i,f] of choices.entries()){
      if(!Object.hasOwn(options,f.type))continue;
      const row=el('fieldset');row.className='fx-row';row.dataset.fxType=f.type;
      row.append(el('legend',tr(f.type)));
      const change=p=>update(c.id,{effects:choices.map((x,j)=>i===j?{...x,...p}:x)});
      const active=el('input');active.type='checkbox';active.checked=f.enabled!==false;active.className='fx-enabled';active.addEventListener('change',()=>change({enabled:active.checked}));
      const enabled=el('label',tr('enabled'));enabled.prepend(active);row.append(enabled);
      for(const [k,[lo,hi,fallback]] of Object.entries(options[f.type])){
        const field=el('label',tr(k)), input=el('input');input.type='number';input.className='fx-field';input.dataset.fxField=k;
        input.min=lo;input.max=hi;input.step=1;input.value=f[k]??fallback;
        input.addEventListener('change',()=>{if(Number.isFinite(input.valueAsNumber))change({[k]:Math.max(lo,Math.min(hi,Math.round(input.valueAsNumber)))});});
        field.append(input);row.append(field);
      }
      const buttons=el('div');buttons.className='ceiActions';
      for(const [k,delta] of [['up',-1],['down',1],['remove',0]]){
        const b=el('button',tr(k));b.type='button';b.dataset.fxAction=k;b.disabled=delta!==0&&(i+delta<0||i+delta>=choices.length);
        b.addEventListener('click',()=>{
          const next=choices.slice();if(delta)[next[i],next[i+delta]]=[next[i+delta],next[i]];else next.splice(i,1);
          update(c.id,{effects:next});
        });buttons.append(b);
      }
      row.append(buttons);panel.append(row);
    }
    root.append(panel);
  }
  let gl,canvas,w=0,h=0,prog,src,targets,framebuffer,U,failed=false;
  function makeTex(){
    const t=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,t);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    return t;
  }
  function init(){
    canvas=document.createElement('canvas');gl=canvas.getContext('webgl2',{alpha:true,premultipliedAlpha:false,preserveDrawingBuffer:true});
    if(!gl)throw Error('no GL');
    const shader=(kind,code)=>{const s=gl.createShader(kind);gl.shaderSource(s,code);gl.compileShader(s);return s;};
    prog=gl.createProgram();
    gl.attachShader(prog,shader(gl.VERTEX_SHADER,'#version 300 es\nout vec2 uv;void main(){vec2 p=vec2(float(gl_VertexID&1),float(gl_VertexID>>1));uv=p;gl_Position=vec4(p*2.-1.,0.,1.);}'));
    gl.attachShader(prog,shader(gl.FRAGMENT_SHADER,'#version 300 es\nprecision highp float;in vec2 uv;uniform sampler2D tex;uniform int op;uniform vec2 offs;uniform float levels;uniform float threshold;out vec4 c;vec3 tap(vec4 p,vec2 at){if(any(lessThan(at,vec2(0.)))||any(greaterThan(at,vec2(1.))))return p.rgb;vec4 a=texture(tex,at);return mix(p.rgb,a.rgb,a.a);}void main(){vec4 p=texture(tex,uv);if(op==1){vec4 sum=vec4(0.);float n=0.;for(int k=-12;k<=12;k++){float f=float(k);float weight=exp(-0.5*f*f/16.);vec4 a=texture(tex,uv+offs*f);sum+=vec4(a.rgb*a.a,a.a)*weight;n+=weight;}sum/=n;c=vec4(sum.a>0.00001?sum.rgb/sum.a:vec3(0.),sum.a);}else if(op==2){c=vec4(floor(p.rgb*levels+0.5)/levels,p.a);}else if(op==3){vec2 dx=vec2(offs.x,0.),dy=vec2(0.,offs.y);vec3 diff=p.rgb-(tap(p,uv+dx)+tap(p,uv-dx)+tap(p,uv+dy)+tap(p,uv-dy))*0.25;c=vec4(clamp(p.rgb+levels*diff*step(vec3(threshold-0.000001),abs(diff)),0.,1.),p.a);}else{c=p;}}'));
    gl.linkProgram(prog);if(!gl.getProgramParameter(prog,gl.LINK_STATUS))throw Error('failed filter program');
    gl.useProgram(prog);U=Object.fromEntries(['op','offs','levels','threshold'].map(k=>[k,gl.getUniformLocation(prog,k)]));
    src=makeTex();targets=[makeTex(),makeTex()];framebuffer=gl.createFramebuffer();
  }
  function apply(media,aw,ah,scale,effects){
    if(failed||!effects.some(effective))return media;
    try{
      if(!gl)init();
      const ratio=Math.min(1,1280/Math.max(aw,ah)), W=Math.max(1,Math.round(aw*ratio)),H=Math.max(1,Math.round(ah*ratio));
      if(w!==W||h!==H){
        w=canvas.width=W;h=canvas.height=H;gl.viewport(0,0,w,h);
        for(const t of targets){gl.bindTexture(gl.TEXTURE_2D,t);gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,w,h,0,gl.RGBA,gl.UNSIGNED_BYTE,null);}
      }
      gl.bindTexture(gl.TEXTURE_2D,src);gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,true);
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,media);
      let from=src,index=0;
      function pass(op,dx=0,dy=0,lev=1,destination=null,threshold=0){
        gl.bindFramebuffer(gl.FRAMEBUFFER,destination?framebuffer:null);
        if(destination)gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,destination,0);
        gl.bindTexture(gl.TEXTURE_2D,from);gl.uniform1i(U.op,op);gl.uniform2f(U.offs,dx,dy);gl.uniform1f(U.levels,lev);gl.uniform1f(U.threshold,threshold);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);
        if(destination)from=destination;
      }
      for(const f of effects){
        if(!effective(f))continue;
        if(f.type==='gaussianBlur'){
          if(f.x>0)pass(1,f.x/Math.max(1,aw*scale)/4,0,1,targets[index++%2]);
          if(f.y>0)pass(1,0,f.y/Math.max(1,ah*scale)/4,1,targets[index++%2]);
        }else if(f.type==='posterize')pass(2,0,0,Math.max(1,f.levels-1),targets[index++%2]);
        else if(f.type==='sharpen')pass(3,f.radius/Math.max(2,Math.round(aw*scale/2)*2),
          f.radius/Math.max(2,Math.round(ah*scale/2)*2),f.amount/100,targets[index++%2],f.threshold/255);
      }
      pass(0);return canvas;
    }catch{failed=true;return media;}
  }
  return Object.freeze({render,apply,effective});
})();
