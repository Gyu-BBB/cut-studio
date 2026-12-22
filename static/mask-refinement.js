(() => {
  'use strict';
  const max=120, cached=new Map(), matte=document.createElement('canvas');
  const layer=document.createElement('canvas');
  let lastMatteKey=null;
  const matteCtx=matte.getContext('2d'), layerCtx=layer.getContext('2d');
  const clamp=(x,a,b)=>Math.min(b,Math.max(a,x));
  function amount(v){return typeof v!=='boolean'&&Number.isFinite(Number(v))?clamp(Number(v),0,max):0;}
  function pose(keys,t){
    if(!keys?.length)return {angle:0,scale:1};
    const i=keys.findIndex(k=>k.t>t),b=keys[i],a=i===-1?keys.at(-1):keys[Math.max(0,i-1)];
    const u=i>0?clamp((t-a.t)/(b.t-a.t),0,1):0;
    return {angle:(a.angle+u*((b?.angle??a.angle)-a.angle))*Math.PI/180,scale:a.scale+u*((b?.scale??a.scale)-a.scale)};
  }
  function path(draw,clip,width,height,cx,cy,{angle,scale,dx=0,dy=0}=pose()){
    if(clip.maskShape==='polygon'){
      clip.maskPath.forEach(([x,y],i)=>draw[i?'lineTo':'moveTo']((x+dx-.5)*width,(y+dy-.5)*height));
      draw.closePath();return;
    }
    const mx=(cx-.5)*width,my=(cy-.5)*height,rx=(clip.maskWidth??.7)*width/2*scale,ry=(clip.maskHeight??.7)*height/2*scale;
    draw.save();draw.translate(mx,my);draw.rotate(angle);
    if(clip.maskShape==='ellipse'){
      draw.moveTo(rx,0);draw.ellipse(0,0,rx,ry,0,0,Math.PI*2);draw.closePath();
    }else draw.rect(-rx,-ry,2*rx,2*ry);
    draw.restore();
  }
  function generate(width,height,clip,w,h,cx,cy,feather,{angle,scale,dx=0,dy=0}){
    const frame=matteCtx.createImageData(width,height), alpha=frame.data;
    const kind=clip.maskShape, inv=clip.maskInvert===true, rx=(clip.maskWidth??.7)*w/2*scale,ry=(clip.maskHeight??.7)*h/2*scale;
    const co=Math.cos(angle),si=Math.sin(angle);
    const pts=kind==='polygon'?clip.maskPath.map(([x,y])=>[(x+dx)*w,(y+dy)*h]):[];
    const edges=pts.map(([x,y],i)=>{
      const [u,v]=pts[(i+1)%pts.length], ex=u-x,ey=v-y;
      return {x,y,ex,ey,min:Math.min(y,v),max:Math.max(y,v),slope:Math.abs(ey)<1e-8?0:ex/ey,den:Math.max(ex*ex+ey*ey,1e-6)};
    });
    let at=3;
    for(let j=0;j<height;j++){
      const y=(j+.5)*h/height, dy=y-cy*h;
      for(let i=0;i<width;i++,at+=4){
        const x=(i+.5)*w/width,dx=x-cx*w,u=dx*co+dy*si,v=-dx*si+dy*co;
        let distance;
        if(kind==='rectangle')distance=Math.min(rx-Math.abs(u),ry-Math.abs(v));
        else if(kind==='ellipse'){
          const nx=u/rx,ny=v/ry,k=Math.hypot(nx,ny);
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
  function apply(input,clip,cx,cy,planeW,planeH,l,t,sw,sh,aw,ah,transform=pose()){
    const feather=amount(clip.maskFeather);
    // Limit matte CPU work; full-sized projects reuse a bounded interpolated matte.
    const resolution=Math.min(1,1280/Math.max(planeW,planeH),Math.sqrt(750000/(planeW*planeH)));
    const width=Math.max(1,Math.round(planeW*resolution)),height=Math.max(1,Math.round(planeH*resolution));
    if(matte.width!==width)matte.width=width;if(matte.height!==height)matte.height=height;
    const key=JSON.stringify([width,height,planeW,planeH,clip.maskShape,clip.maskPath,cx,cy,clip.maskWidth,clip.maskHeight,clip.maskInvert,feather,transform]);
    let frame=cached.get(key);
    if(!frame){
      frame=generate(width,height,clip,planeW,planeH,cx,cy,feather,transform);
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
  window.CutStudioMask=Object.freeze({amount,path,apply,pose});
})();
