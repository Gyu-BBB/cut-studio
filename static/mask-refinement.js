(() => {
  'use strict';
  const max=120, cached=new Map(), matte=document.createElement('canvas');
  const layer=document.createElement('canvas');
  let lastMatteKey=null;
  const matteCtx=matte.getContext('2d'), layerCtx=layer.getContext('2d');
  const clamp=(x,a,b)=>Math.min(b,Math.max(a,x));
  function amount(v){return typeof v!=='boolean'&&Number.isFinite(Number(v))?clamp(Number(v),0,max):0;}
  function path(draw,clip,width,height,cx,cy){
    if(clip.maskShape==='polygon'){
      clip.maskPath.forEach(([x,y],i)=>draw[i?'lineTo':'moveTo']((x-.5)*width,(y-.5)*height));
      draw.closePath();return;
    }
    const mx=(cx-.5)*width,my=(cy-.5)*height,rx=(clip.maskWidth??.7)*width/2,ry=(clip.maskHeight??.7)*height/2;
    if(clip.maskShape==='ellipse'){
      draw.moveTo(mx+rx,my);draw.ellipse(mx,my,rx,ry,0,0,Math.PI*2);draw.closePath();
    }else draw.rect(mx-rx,my-ry,2*rx,2*ry);
  }
  function generate(width,height,clip,w,h,cx,cy,feather){
    const frame=matteCtx.createImageData(width,height), alpha=frame.data;
    const kind=clip.maskShape, inv=clip.maskInvert===true, rx=(clip.maskWidth??.7)*w/2,ry=(clip.maskHeight??.7)*h/2;
    const pts=kind==='polygon'?clip.maskPath.map(([x,y])=>[x*w,y*h]):[];
    const edges=pts.map(([x,y],i)=>{
      const [u,v]=pts[(i+1)%pts.length], ex=u-x,ey=v-y;
      return {x,y,ex,ey,min:Math.min(y,v),max:Math.max(y,v),slope:Math.abs(ey)<1e-8?0:ex/ey,den:Math.max(ex*ex+ey*ey,1e-6)};
    });
    let at=3;
    for(let j=0;j<height;j++){
      const y=(j+.5)*h/height, dy=y-cy*h;
      for(let i=0;i<width;i++,at+=4){
        const x=(i+.5)*w/width,dx=x-cx*w;
        let distance;
        if(kind==='rectangle')distance=Math.min(rx-Math.abs(dx),ry-Math.abs(dy));
        else if(kind==='ellipse'){
          const nx=dx/rx,ny=dy/ry,k=Math.hypot(nx,ny);
          distance=k<1e-6?Math.min(rx,ry):(1-k)*k/Math.max(Math.hypot(nx/rx,ny/ry),1e-6);
        }else{
          let nearest=Infinity, crossings=0;
          for(const e of edges){
            const px=x-e.x,py=y-e.y,t=clamp((px*e.ex+py*e.ey)/e.den,0,1);
            const dx=px-t*e.ex,dy=py-t*e.ey;
            nearest=Math.min(nearest,dx*dx+dy*dy);
            if(y>=e.min&&y<e.max&&x<e.x+py*e.slope)crossings++;
          }
          distance=(crossings%2?1:-1)*Math.sqrt(nearest);
        }
        const z=clamp(.5+distance/feather,0,1), curve=z*z*(3-2*z);
        alpha[at]=Math.round(255*(inv?1-curve:curve));
      }
    }
    return frame;
  }
  function apply(input,clip,cx,cy,planeW,planeH,l,t,sw,sh,aw,ah){
    const feather=amount(clip.maskFeather);
    // Limit matte CPU work; full-sized projects reuse a bounded interpolated matte.
    const resolution=Math.min(1,1280/Math.max(planeW,planeH),Math.sqrt(750000/(planeW*planeH)));
    const width=Math.max(1,Math.round(planeW*resolution)),height=Math.max(1,Math.round(planeH*resolution));
    if(matte.width!==width)matte.width=width;if(matte.height!==height)matte.height=height;
    const key=JSON.stringify([width,height,planeW,planeH,clip.maskShape,clip.maskPath,cx,cy,clip.maskWidth,clip.maskHeight,clip.maskInvert,feather]);
    let frame=cached.get(key);
    if(!frame){
      frame=generate(width,height,clip,planeW,planeH,cx,cy,feather);
      if(cached.size>=3)cached.delete(cached.keys().next().value);
      cached.set(key,frame);
    }
    if(key!==lastMatteKey){matteCtx.putImageData(frame,0,0);lastMatteKey=key;}
    const layerScale=Math.min(1,4096/Math.max(planeW,planeH),Math.sqrt(10000000/(planeW*planeH)));
    const lw=Math.max(1,Math.ceil(planeW*layerScale)),lh=Math.max(1,Math.ceil(planeH*layerScale));
    if(layer.width!==lw)layer.width=lw;if(layer.height!==lh)layer.height=lh;
    const sx=input.width||input.videoWidth||input.naturalWidth,sy=input.height||input.videoHeight||input.naturalHeight;
    layerCtx.setTransform(1,0,0,1,0,0);layerCtx.globalCompositeOperation='source-over';layerCtx.clearRect(0,0,lw,lh);
    layerCtx.drawImage(input,l*sx/aw,t*sy/ah,sw*sx/aw,sh*sy/ah,l*lw/aw,t*lh/ah,sw*lw/aw,sh*lh/ah);
    layerCtx.globalCompositeOperation='destination-in';layerCtx.drawImage(matte,0,0,lw,lh);
    layerCtx.globalCompositeOperation='source-over';
    return layer;
  }
  window.CutStudioMask=Object.freeze({amount,path,apply});
})();
