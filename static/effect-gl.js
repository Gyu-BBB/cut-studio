// Shader helper for registered effects. One WebGL2 context, programs cached by name.
// Loaded after effect-registry.js and before the video-effects-*.js modules.
//
// run(name, passes, input, {uniforms, textures, width, height}) -> canvas | null
//   passes    GLSL function bodies, run in order. Each defines `vec4 effect(vec2 p)`.
//   input     canvas with straight alpha; `textures` {name: canvas} adds more samplers.
//   uniforms  {name: number | boolean | number[]}: float, bool, vec2..vec4, or an array of
//             5 to 64 floats, declared for you.
//
// Inside a pass: `p` is the position from the top left (0..1), `size` the pixel size,
// `at(p)` reads the previous pass, `source(p)` the original input, `pass` the pass number and
// `luma(rgb)` Rec.709 luma. Colours are straight (not premultiplied) and in 0..1.
// Returns null when WebGL is missing or was lost, so the preview says it is incomplete.
(typeof window==='object'?window:globalThis).CutStudioEffectGL=(()=>{
  'use strict';
  const VERTEX='#version 300 es\nout vec2 uv;void main(){vec2 q=vec2(float(gl_VertexID&1),float(gl_VertexID>>1));uv=q;gl_Position=vec4(q*2.-1.,0.,1.);}';
  const NAME=/^[a-z][A-Za-z0-9]{0,40}$/;
  // Names used by this helper, then words that GLSL ES 3.00 keeps for itself.
  const RESERVED=new Set(('uv color image original size pass at source luma effect main active asm cast class common default discard '+
    'double enum extern external filter fixed flat goto half highp inline input int interface invariant layout long lowp mediump '+
    'namespace noinline out output partition patch precision public resource restrict sample short sizeof smooth static struct '+
    'subroutine superp switch template this typedef uniform union unsigned using varying volatile').split(' '));
  function declaration(name,value){
    if(!NAME.test(name)||RESERVED.has(name))throw Error('Invalid shader uniform: '+name);
    if(typeof value==='boolean')return 'uniform bool '+name+';';
    if(typeof value==='number')return 'uniform float '+name+';';
    if(!Array.isArray(value)||value.length<2||value.length>64)throw Error('Invalid shader value: '+name);
    return value.length<=4?'uniform vec'+value.length+' '+name+';':'uniform float '+name+'['+value.length+'];';
  }
  function fragment(body,uniforms,textures){
    return '#version 300 es\nprecision highp float;precision highp int;in vec2 uv;out vec4 color;\n'+
      'uniform sampler2D image;uniform sampler2D original;uniform vec2 size;uniform int pass;\n'+
      Object.keys(textures).map(n=>{if(!NAME.test(n)||RESERVED.has(n))throw Error('Invalid shader texture: '+n);return 'uniform sampler2D '+n+';\n';}).join('')+
      Object.entries(uniforms).map(([n,v])=>declaration(n,v)+'\n').join('')+
      'vec4 at(vec2 p){return texture(image,vec2(p.x,1.-p.y));}\nvec4 source(vec2 p){return texture(original,vec2(p.x,1.-p.y));}\n'+
      'float luma(vec3 c){return dot(c,vec3(.2126,.7152,.0722));}\n'+body+
      '\nvoid main(){color=clamp(effect(vec2(uv.x,1.-uv.y)),0.,1.);}';
  }
  let gl=null,canvas=null,broken=false;
  const programs=new Map(),targets=[],inputs=new Map();
  function context(){
    if(gl||broken)return gl;
    canvas=document.createElement('canvas');
    gl=canvas.getContext('webgl2',{alpha:true,premultipliedAlpha:false,preserveDrawingBuffer:true});
    if(!gl)broken=true;
    canvas.addEventListener('webglcontextlost',ev=>{ev.preventDefault();gl=null;canvas=null;programs.clear();targets.length=0;inputs.clear();});
    return gl;
  }
  function compile(kind,code){
    const s=gl.createShader(kind);gl.shaderSource(s,code);gl.compileShader(s);
    if(!gl.getShaderParameter(s,gl.COMPILE_STATUS)&&!gl.isContextLost())throw Error('Shader: '+gl.getShaderInfoLog(s));
    return s;
  }
  function program(key,code){
    let p=programs.get(key);
    if(p)return p;
    p=gl.createProgram();gl.attachShader(p,compile(gl.VERTEX_SHADER,VERTEX));gl.attachShader(p,compile(gl.FRAGMENT_SHADER,code));gl.linkProgram(p);
    if(!gl.getProgramParameter(p,gl.LINK_STATUS)&&!gl.isContextLost())throw Error('Shader: '+gl.getProgramInfoLog(p));
    programs.set(key,p);return p;
  }
  function texture(){
    // A new texture is set up on unit 0, so it never replaces a picture that upload() has just bound to another unit.
    const t=gl.createTexture();gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,t);
    for(const [k,v] of [[gl.TEXTURE_MIN_FILTER,gl.LINEAR],[gl.TEXTURE_MAG_FILTER,gl.LINEAR],[gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE],[gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE]])gl.texParameteri(gl.TEXTURE_2D,k,v);
    return t;
  }
  function upload(slot,picture,unit){
    if(!inputs.has(slot))inputs.set(slot,texture());
    gl.activeTexture(gl.TEXTURE0+unit);gl.bindTexture(gl.TEXTURE_2D,inputs.get(slot));
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,true);gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,false);
    gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,picture);
    return inputs.get(slot);
  }
  function target(i,width,height){
    let t=targets[i];
    if(!t){t=targets[i]={texture:texture(),frame:gl.createFramebuffer(),width:0,height:0};}
    if(t.width!==width||t.height!==height){
      gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,t.texture);
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA8,width,height,0,gl.RGBA,gl.UNSIGNED_BYTE,null);
      gl.bindFramebuffer(gl.FRAMEBUFFER,t.frame);gl.framebufferTexture2D(gl.FRAMEBUFFER,gl.COLOR_ATTACHMENT0,gl.TEXTURE_2D,t.texture,0);
      t.width=width;t.height=height;
    }
    return t;
  }
  function set(p,name,value){
    const at=gl.getUniformLocation(p,name);
    if(at===null)return;
    if(typeof value==='number')gl.uniform1f(at,value);
    else if(typeof value==='boolean')gl.uniform1i(at,value?1:0);
    else if(value.length>4)gl.uniform1fv(at,value);
    else gl['uniform'+value.length+'fv'](at,value);
  }
  function run(name,passes,input,{uniforms={},textures={},width=input.width,height=input.height}={}){
    if(!context()||gl.isContextLost())return null;
    if(canvas.width!==width)canvas.width=width;
    if(canvas.height!==height)canvas.height=height;
    gl.disable(gl.BLEND);gl.viewport(0,0,width,height);
    const original=upload('input',input,1),extra=Object.entries(textures);
    extra.forEach(([slot,picture],i)=>upload('extra'+i,picture,2+i));
    let previous=original;
    const known=programs.size;
    passes.forEach((body,i)=>{
      const shape=Object.entries(uniforms).map(([n,v])=>n+(Array.isArray(v)?v.length:typeof v)).join();
      const p=program([name,i,shape,Object.keys(textures).join()].join('|'),fragment(body,uniforms,textures));
      const out=i===passes.length-1?null:target(i%2,width,height);
      gl.useProgram(p);gl.bindFramebuffer(gl.FRAMEBUFFER,out?out.frame:null);
      gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,previous);
      gl.uniform1i(gl.getUniformLocation(p,'image'),0);gl.uniform1i(gl.getUniformLocation(p,'original'),1);
      gl.uniform2f(gl.getUniformLocation(p,'size'),width,height);gl.uniform1i(gl.getUniformLocation(p,'pass'),i);
      extra.forEach(([slot],j)=>gl.uniform1i(gl.getUniformLocation(p,slot),2+j));
      for(const [n,v] of Object.entries(uniforms))set(p,n,v);
      gl.drawArrays(gl.TRIANGLE_STRIP,0,4);
      if(out)previous=out.texture;
    });
    // getError waits for the GPU, so ask only after a new program was built.
    if(programs.size!==known&&gl.getError()!==gl.NO_ERROR)return null;
    return gl.isContextLost()?null:canvas;
  }
  const api=Object.freeze({run,fragment,declaration});
  if(typeof module==='object'&&module.exports)module.exports=api;
  return api;
})();
