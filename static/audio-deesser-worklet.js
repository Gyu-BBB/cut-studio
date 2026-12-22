/* Clip-local dynamic sibilance attenuation. Dry plus attenuated target band. */
class CutStudioDeesser extends AudioWorkletProcessor {
  constructor({processorOptions:p}){
    super();
    const w=2*Math.PI*Math.min(sampleRate*.45,p.frequency)/sampleRate;
    const alpha=Math.sin(w)/3,a0=1+alpha;
    this.b=alpha/a0;
    this.a1=-2*Math.cos(w)/a0;
    this.a2=(1-alpha)/a0;
    this.attack=Math.exp(-1/(.004*sampleRate));
    this.release=Math.exp(-1/(.070*sampleRate));
    this.threshold=10**(p.threshold/20);
    this.floor=10**(-p.depth/20);
    this.channels=[];
    this.stopped=false;
    this.port.onmessage=e=>{if(e.data==='stop')this.stopped=true;};
  }
  process([input],[output]){
    if(this.stopped)return false;
    if(!output?.length)return true;
    for(let ch=0;ch<output.length;ch++){
      const src=input?.[ch],dst=output[ch];
      if(!src){dst.fill(0);this.channels[ch]=null;continue;}
      let s=this.channels[ch]??={x1:0,x2:0,y1:0,y2:0,env:0};
      let {x1,x2,y1,y2,env}=s;
      for(let i=0;i<dst.length;i++){
        const x=src[i], band=this.b*(x-x2)-this.a1*y1-this.a2*y2;
        const abs=Math.abs(band),k=abs>env?this.attack:this.release;
        env=abs+(env-abs)*k;
        const gain=env>this.threshold?Math.max(this.floor,(this.threshold/env)**.75):1;
        dst[i]=x+(gain-1)*band;
        x2=x1;x1=x;y2=y1;y1=band;
      }
      Object.assign(s,{x1,x2,y1,y2,env});
    }
    return true;
  }
}
registerProcessor('cut-studio-deesser',CutStudioDeesser);


/* Stereo-linked downward expansion with smoothed RMS and bounded attenuation. */
class CutStudioNoiseExpander extends AudioWorkletProcessor {
  constructor({processorOptions:p}){
    super();
    this.attack=Math.exp(-1/(.008*sampleRate));
    this.release=Math.exp(-1/(.100*sampleRate));
    this.gainSmooth=Math.exp(-1/(.003*sampleRate));
    this.threshold=10**(p.threshold/20);
    this.floor=10**(-p.depth/20);
    this.power=0;this.gain=1;this.stopped=false;
    this.port.onmessage=e=>{if(e.data==='stop')this.stopped=true;};
  }
  process([input],[output]){
    if(this.stopped)return false;
    if(!output?.length)return true;
    let power=this.power,gain=this.gain;
    for(let i=0;i<output[0].length;i++){
      let peak=0;
      for(const src of input??[])peak=Math.max(peak,src[i]*src[i]);
      const k=peak>power?this.attack:this.release;
      power=peak+(power-peak)*k;
      const rms=Math.sqrt(Math.max(0,power));
      const ratio=rms/this.threshold;
      const target=Math.max(this.floor,Math.min(1,ratio));
      gain=target+(gain-target)*this.gainSmooth;
      for(let ch=0;ch<output.length;ch++)output[ch][i]=(input?.[ch]?.[i]??0)*gain;
    }
    this.power=power;this.gain=gain;
    return true;
  }
}
registerProcessor('cut-studio-noise-expander',CutStudioNoiseExpander);
