
window.CutStudioLut=(()=>{
  let gl=null,canvas,program,source;
  const profiles=new Map(), pending=new Set();
  function init(){
    if(gl)return true;
    canvas=document.createElement('canvas');
    gl=canvas.getContext('webgl2',{alpha:true,premultipliedAlpha:false,preserveDrawingBuffer:true});
    if(!gl)return false;
    const shader=(type,code)=>{const s=gl.createShader(type);gl.shaderSource(s,code);gl.compileShader(s);return s;};
    program=gl.createProgram();
    gl.attachShader(program,shader(gl.VERTEX_SHADER,'#version 300 es\nout vec2 uv;void main(){vec2 p=vec2(float(gl_VertexID&1),float(gl_VertexID>>1));uv=p;gl_Position=vec4(p*2.-1.,0.,1.);}'));
    gl.attachShader(program,shader(gl.FRAGMENT_SHADER,'#version 300 es\nprecision highp float;precision highp sampler3D;in vec2 uv;uniform sampler2D src;uniform sampler3D cube;uniform float dimension;out vec4 rgba;void main(){vec4 p=texture(src,uv);vec3 c=(p.rgb*(dimension-1.)+0.5)/dimension;rgba=vec4(texture(cube,c).rgb,p.a);}'));
    gl.linkProgram(program);
    if(!gl.getProgramParameter(program,gl.LINK_STATUS)){gl=null;return false;}
    gl.useProgram(program);gl.uniform1i(gl.getUniformLocation(program,'src'),0);gl.uniform1i(gl.getUniformLocation(program,'cube'),1);
    source=gl.createTexture();gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,source);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
    gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,true);
    return true;
  }
  async function load(id,ready){
    if(pending.has(id))return;
    pending.add(id);
    try{
      const r=await fetch('/api/lut/'+encodeURIComponent(id));
      if(!r.ok)throw Error();
      const {size,values}=await r.json();
      if(!Array.isArray(values)||values.length!==size**3*3)throw Error();
      const tex=gl.createTexture();
      if(profiles.size>=12){
        const first=profiles.keys().next().value;
        if(profiles.get(first))gl.deleteTexture(profiles.get(first).tex);profiles.delete(first);
      }
      gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_3D,tex);
      gl.pixelStorei(gl.UNPACK_ALIGNMENT,1);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,false);
      gl.texImage3D(gl.TEXTURE_3D,0,gl.RGB8,size,size,size,0,gl.RGB,gl.UNSIGNED_BYTE,Uint8Array.from(values,v=>Math.round(v*255)));
      gl.texParameteri(gl.TEXTURE_3D,gl.TEXTURE_MIN_FILTER,gl.LINEAR);gl.texParameteri(gl.TEXTURE_3D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
      gl.texParameteri(gl.TEXTURE_3D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_3D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);gl.texParameteri(gl.TEXTURE_3D,gl.TEXTURE_WRAP_R,gl.CLAMP_TO_EDGE);
      profiles.set(id,{size,tex});ready?.();
    }catch{profiles.set(id,null);}finally{pending.delete(id);}
  }
  function apply(id,media,w,h,ready){
    try{
      if(!id||!init())return media;
      if(!profiles.has(id)){void load(id,ready);return media;}
      const row=profiles.get(id);if(!row)return media;
      const ratio=Math.min(1,1920/Math.max(w,h)), dw=Math.max(1,Math.round(w*ratio)),dh=Math.max(1,Math.round(h*ratio));
      if(canvas.width!==dw)canvas.width=dw;if(canvas.height!==dh)canvas.height=dh;
      gl.viewport(0,0,dw,dh);gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,source);
      gl.pixelStorei(gl.UNPACK_FLIP_Y_WEBGL,true);
      gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,media);
      gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_3D,row.tex);
      gl.uniform1f(gl.getUniformLocation(program,'dimension'),row.size);gl.drawArrays(gl.TRIANGLE_STRIP,0,4);
      return canvas;
    }catch{return media;}
  }
  return Object.freeze({apply});
})();
