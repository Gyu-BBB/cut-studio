(() => {
  const cache=new Map(),maxPixels=2_200_000;
  function image(source,box,d){
    const w=source.naturalWidth||source.width,h=source.naturalHeight||source.height;
    if(!w||!h||w>1920||h>1920||w*h>maxPixels)return null;
    const key=[...box,d.opacity,d.position,d.width,d.angle].join(',');
    const old=cache.get(source);
    if(old?.key===key){cache.delete(source);cache.set(source,old);return old.canvas;}
    const canvas=document.createElement('canvas');canvas.width=w;canvas.height=h;
    const ctx=canvas.getContext('2d',{willReadFrequently:true});ctx.drawImage(source,0,0,w,h);
    const img=ctx.getImageData(0,0,w,h),pixels=img.data;
    const rad=d.angle*Math.PI/180,c=Math.cos(rad),s=Math.sin(rad),span=Math.abs(c)+Math.abs(s);
    const left=d.position/100,half=d.width/200,strength=d.opacity/100,[bx,by,bw,bh]=box;
    for(let y=0;y<h;y++){
      const row=.5+s*((y+.5-by)/bh-.5)/span;
      for(let x=0;x<w;x++){
        const i=(y*w+x)*4;if(!pixels[i+3])continue;
        const distance=Math.abs(row+c*((x+.5-bx)/bw-.5)/span-left);
        if(distance>=half)continue;
        const t=1-distance/half,gloss=t*t*(3-2*t)*strength;
        for(let k=0;k<3;k++)pixels[i+k]=Math.round(pixels[i+k]+(255-pixels[i+k])*gloss);
      }
    }
    ctx.putImageData(img,0,0);
    if(source instanceof HTMLImageElement){
      if(cache.size>=2)cache.delete(cache.keys().next().value);
      cache.set(source,{key,canvas});
    }
    return canvas;
  }
  window.CutStudioLayerGloss={image};
})();
