/* Cut Studio display scopes. This is a composite-preview measurement: not an HDR or legal-range meter. */
(function () {
  'use strict';
  const src=document.getElementById('viewer-canvas');
  const stage=document.getElementById('viewer-stage');
  const viewer=stage?.closest('.viewer-panel');
  const header=viewer?.querySelector('.panel-head');
  if(!src||!stage||!header||document.getElementById('cs-scopes-toggle'))return;
  const dictionary={
    ko:{scopes:'컬러 스코프',luma:'휘도 파형',rgb:'RGB 퍼레이드',mode:'표시 모드',note:'합성 미리보기 · 8비트 표시값',
        range:(low,high)=>'휘도 분포: 하위 1% '+low+'%, 상위 1% '+high+'%',
        unavailable:'현재 프레임의 표시값을 읽을 수 없어요.'},
    en:{scopes:'Color scopes',luma:'Luma waveform',rgb:'RGB parade',mode:'Scope mode',note:'Composite preview · 8-bit display values',
        range:(low,high)=>'Luma: 1st percentile '+low+'%, 99th percentile '+high+'%',
        unavailable:'Display values are unavailable for this frame.'}
  };
  const copy=()=>dictionary[document.documentElement.lang==='en'?'en':'ko'];
  const make=(tag, id, parent)=>{
    const n=document.createElement(tag);
    if(id)n.id=id;
    parent?.appendChild(n);
    return n;
  };
  const tools=make('div','cs-scopes-header',header);
  const toggle=make('button','cs-scopes-toggle',tools);
  toggle.type='button'; toggle.setAttribute('aria-controls','cs-scopes'); toggle.setAttribute('aria-expanded','false');
  const panel=make('section','cs-scopes');
  panel.setAttribute('aria-labelledby','cs-scopes-toggle');
  panel.hidden=true;stage.after(panel);
  const bar=make('div','cs-scopes-bar',panel);
  const mode=make('select','cs-scopes-mode',bar);
  const lumaOpt=make('option',null,mode);lumaOpt.value='luma';
  const rgbOpt=make('option',null,mode);rgbOpt.value='rgb';
  const hint=make('span','cs-scopes-hint',bar);
  const plot=make('canvas','cs-scopes-plot',panel);
  // Fixed analysis budget; output is scaled by CSS, and the source canvas is never modified.
  plot.width=512;plot.height=128; plot.setAttribute('role','img');
  const summary=make('div','cs-scopes-summary',panel);
  const samp=make('canvas');
  const SW=180, SH=100, Q=64, WW=180, RW=58, WW3=RW*3;
  samp.width=SW;samp.height=SH;
  const input=samp.getContext('2d',{willReadFrequently:true}), g=plot.getContext('2d');
  if(!input||!g){tools.remove();panel.remove();return;}
  const lumacells=new Uint16Array(WW*Q), rgbcells=new Uint16Array(WW3*Q), histogram=new Uint32Array(256);
  const right=502,left=35,top=11,bottom=111, height=bottom-top, width=right-left;
  const styles=make('style',null,document.head);
  styles.textContent=
    '.viewer-panel>#cs-scopes[hidden]{display:none}'+
    '.viewer-panel>#cs-scopes{flex:0 0 auto;background:#121722;border-top:1px solid #363e52;padding:5px 9px;position:relative}'+
    '#cs-scopes-header{display:inline-flex;justify-content:flex-end;min-width:0;flex:0 0 auto}'+
    '.viewer-panel>.panel-head:has(#cs-scopes-header) .panel-detail{margin-inline-start:auto;padding-inline-end:8px}'+
    '#cs-scopes-toggle{padding:2px 6px;min-height:23px;font-size:11px;white-space:nowrap;color:#d9e5fb}'+
    '#cs-scopes-toggle[aria-expanded=true]{background:#33304f;border-color:#a993f7}'+
    '#cs-scopes-bar{display:flex;gap:8px;align-items:center;justify-content:space-between;font-size:10px;color:#b4c0d3}'+
    '#cs-scopes-mode{width:auto;max-width:50%;padding:2px 4px;background:#202635;color:#e4ebf9;border:1px solid #485268;border-radius:4px;font:inherit}'+
    '#cs-scopes-hint{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}'+
    '.viewer-panel #cs-scopes-plot{display:block;width:100%;height:clamp(66px,13vh,120px);max-height:none;box-shadow:none}'+
    '#cs-scopes-summary{padding-top:2px;font-size:10px;color:#b4c0d3;min-height:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}'+
    '@media(max-width:880px){.viewer-panel>.panel-head:has(#cs-scopes-header) .panel-detail{display:none}}';
  function language(){
    const d=copy();
    toggle.textContent=d.scopes; mode.setAttribute('aria-label',d.mode);
    hint.textContent=d.note; lumaOpt.textContent=d.luma; rgbOpt.textContent=d.rgb;
    plot.setAttribute('aria-label',mode.value==='rgb'?d.rgb:d.luma);
    if(!panel.hidden)draw();
  }
  const bin=v=>Math.round(v*(Q-1)/255);
  function accumulate(data, rgb) {
    histogram.fill(0);
    if(rgb)rgbcells.fill(0); else lumacells.fill(0);
    for(let y=0,i=0;y<SH;y++)for(let x=0;x<SW;x++,i+=4){
      const r=data[i], ng=data[i+1],b=data[i+2];
      // Approximate Rec.709 Y′ of displayed nonlinear RGB; no reinterpretation as sensor or output values.
      const l=Math.round(.2126*r+.7152*ng+.0722*b);
      histogram[l]++;
      if(rgb){
        const col=Math.floor(x*RW/SW);
        rgbcells[bin(r)*WW3+col]++;
        rgbcells[bin(ng)*WW3+RW+col]++;
        rgbcells[bin(b)*WW3+2*RW+col]++;
      }else lumacells[bin(l)*WW+x]++;
    }
  }
  function percentile(f){
    const goal=Math.ceil(f*SW*SH);
    let n=0;
    for(let i=0;i<256;i++){
      n+=histogram[i]; if(n>=goal)return Math.round(i/255*100);
    }
    return 100;
  }
  function draw(){
    const rgb=mode.value==='rgb', cells=rgb?rgbcells:lumacells, cols=rgb?WW3:WW;
    const cw=width/cols, ch=height/(Q-1);
    g.fillStyle='#0b101a';g.fillRect(0,0,plot.width,plot.height);
    g.font='10px system-ui, sans-serif';g.textBaseline='middle';g.textAlign='right';
    for(const fraction of [0,.25,.5,.75,1]){
      const y=bottom-height*fraction;
      g.fillStyle=fraction===0||fraction===1?'#4b5e79':'#273449';g.fillRect(left,y,width,1);
      g.fillStyle='#b7c3d4';g.fillText(String(fraction*100),left-6,y);
    }
    if(rgb){
      for(const m of [1,2]){g.fillStyle='#4b5e79';g.fillRect(left+width*m/3,top,1,height);}
    }
    let frame;
    try{
      input.drawImage(src,0,0,SW,SH);
      frame=input.getImageData(0,0,SW,SH);
    }catch{
      if(summary.textContent!==copy().unavailable)summary.textContent=copy().unavailable;
      return;
    }
    accumulate(frame.data,rgb);
    const colors=rgb?['#ff626f','#59f990','#6dacff']:['#8fe8ff'];
    for(let x=0;x<cols;x++){
      g.fillStyle=colors[rgb?Math.floor(x/RW):0];
      for(let level=0;level<Q;level++){
        const c=cells[level*cols+x];
        if(!c)continue;
        g.globalAlpha=Math.min(.94,.11+.25*Math.log2(1+c)/1.8);
        g.fillRect(left+x*cw,bottom-level*ch-.6,Math.max(1,cw-.2),1.6);
      }
    }
    g.globalAlpha=1;
    if(rgb){
      g.textAlign='center';
      for(let i=0;i<3;i++){g.fillStyle=colors[i];g.fillText('RGB'[i],left+width*(i+.5)/3,121);}
    }
    const info=copy().range(percentile(.01),percentile(.99));
    if(summary.textContent!==info)summary.textContent=info;
  }
  let timer=null;
  function schedule(){
    if(timer!=null){clearInterval(timer);timer=null;}
    if(panel.hidden||document.hidden)return;
    draw();timer=setInterval(draw,120);
  }
  toggle.addEventListener('click',()=>{
    panel.hidden=!panel.hidden;
    toggle.setAttribute('aria-expanded',String(!panel.hidden));
    schedule();
  });
  mode.addEventListener('change',language);
  document.addEventListener('visibilitychange',schedule);
  window.addEventListener('cutstudio:language',language);
  language();
}());
