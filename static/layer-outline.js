(() => {
  const limit=2_200_000, cache=new Map();
  const area=(width,height,r)=>[Math.max(1,Math.ceil(width))+2*r,Math.max(1,Math.ceil(height))+2*r];
  const supported=(width,height,r)=>{
    const [w,h]=area(width,height,r);
    return w<=1952&&h<=1952&&w*h<=limit;
  };
  // Sliding maxima with a monotone queue per row/column. Both work and memory are bounded by image size.
  function sweep(src,dst,w,h,r,vertical){
    const lines=vertical?w:h, len=vertical?h:w, stride=vertical?w:1, step=vertical?1:w;
    const queue=new Int32Array(len);
    for(let line=0;line<lines;line++){
      let head=0,tail=0,next=0,base=line*step;
      for(let i=0;i<len;i++){
        while(head<tail&&queue[head]<i-r)head++;
        const end=Math.min(len-1,i+r);
        for(;next<=end;next++){
          const value=src[base+next*stride];
          while(head<tail&&src[base+queue[tail-1]*stride]<=value)tail--;
          queue[tail++]=next;
        }
        dst[base+i*stride]=src[base+queue[head]*stride];
      }
    }
  }
  function image(source,box,dw,dh,d){
    if(!supported(dw,dh,d.width))return null;
    const r=d.width,[w,h]=area(dw,dh,r),key=[...box,w,h,r,d.color,d.opacity].join(',');
    const old=cache.get(source);
    if(old?.key===key){cache.delete(source);cache.set(source,old);return old.canvas;}
    const canvas=document.createElement('canvas');
    canvas.width=w;canvas.height=h;
    const ctx=canvas.getContext('2d',{willReadFrequently:true});
    ctx.drawImage(source,...box,r,r,w-2*r,h-2*r);
    const pixels=ctx.getImageData(0,0,w,h),original=new Uint8Array(w*h), rowMax=new Uint8Array(w*h), outer=new Uint8Array(w*h);
    for(let i=0;i<original.length;i++)original[i]=pixels.data[i*4+3];
    sweep(original,rowMax,w,h,r,false);sweep(rowMax,outer,w,h,r,true);
    const color=d.color.slice(1).match(/../g).map(v=>Number.parseInt(v,16));
    for(let i=0;i<original.length;i++){
      const j=i*4;
      pixels.data[j]=color[0];pixels.data[j+1]=color[1];pixels.data[j+2]=color[2];
      pixels.data[j+3]=original[i]===0?Math.round(outer[i]*d.opacity/100):0;
    }
    ctx.putImageData(pixels,0,0);
    if(source instanceof HTMLImageElement){
      if(cache.size>=2)cache.delete(cache.keys().next().value);
      cache.set(source,{key,canvas});
    }
    return canvas;
  }
  window.CutStudioLayerOutline={image};
})();
