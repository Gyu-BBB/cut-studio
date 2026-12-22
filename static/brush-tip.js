(() => {
  const SIZE=48, MAX_DABS=8192, LIMIT=80;
  const clamp=(v,a,b)=>Math.max(a,Math.min(b,v));
  function pressure(e){
    if(e.pointerType!=='pen'||!Number.isFinite(e.pressure))return 1;
    return Math.round(clamp(e.pressure,.01,1)*1000)/1000;
  }
  function radiusFor(s,p){
    const curved=s.tip.curve==='soft'?Math.sqrt(p):s.tip.curve==='firm'?p*p:p;
    return s.width*.5*(.15+.85*curved);
  }
  function mount(ctx){
    const cache=new Map();
    function mask(s){
      const color=s.erase?'#ffffff':s.color;
      const id=color+'/'+s.tip.hardness+'/'+s.tip.texture;
      if(cache.has(id))return cache.get(id);
      if(cache.size>=LIMIT)cache.delete(cache.keys().next().value);
      const tile=document.createElement('canvas');tile.width=tile.height=SIZE;
      const target=tile.getContext('2d'), data=target.createImageData(SIZE,SIZE), center=SIZE/2;
      const r=parseInt(color.slice(1,3),16),g=parseInt(color.slice(3,5),16),b=parseInt(color.slice(5,7),16);
      const inner=s.tip.hardness*.98;
      for(let y=0;y<SIZE;y++)for(let x=0;x<SIZE;x++){
        const index=4*(y*SIZE+x), d=Math.hypot(x+.5-center,y+.5-center)/center;
        // Alpha edge profile and a fixed integer grain pattern: no random replay state.
        const edge=1-clamp((d-inner)/(1-inner),0,1);
        const hard=s.tip.hardness<.98?edge*edge*(3-2*edge):edge;
        const hash=((Math.imul(x+11,73856093)^Math.imul(y+29,19349663))>>>0)%97/96;
        const grain=s.tip.texture==='grain'?.30+.70*hash:1;
        data.data[index]=r;data.data[index+1]=g;data.data[index+2]=b;data.data[index+3]=Math.round(255*hard*grain);
      }
      target.putImageData(data,0,0);cache.set(id,tile);return tile;
    }
    function dab(s,point,state){
      if(state.count>=state.limit)return false;
      const radius=radiusFor(s,point[2]);
      ctx.globalCompositeOperation=s.erase?'destination-out':'source-over';
      ctx.drawImage(mask(s),point[0]-radius,point[1]-radius,2*radius,2*radius);
      state.count++;
      return true;
    }
    function start(s,pt){
      const spacing=Math.max(1.5,s.width*s.tip.spacing);
      const limit=Math.min(MAX_DABS,Math.max(512,Math.floor(24000000/(s.width*s.width))));
      const state={spacing,left:spacing,count:0,limit};dab(s,pt,state);return state;
    }
    function line(s,a,b,state){
      const d=Math.hypot(b[0]-a[0],b[1]-a[1]);
      if(d<1e-8)return true;
      if(state.count>=state.limit)return false;
      let i=state.left;
      while(i<=d){
        const f=i/d;
        if(!dab(s,[a[0]+(b[0]-a[0])*f,a[1]+(b[1]-a[1])*f,a[2]+(b[2]-a[2])*f],state))return false;
        i+=state.spacing;
      }
      state.left=i-d;
      return true;
    }
    return {start,line};
  }
  window.CutStudioBrushTip={mount,pressure};
})();
