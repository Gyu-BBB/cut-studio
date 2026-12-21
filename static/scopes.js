/* Cut Studio display scopes. This is a composite-preview measurement: not an HDR or legal-range meter. */
(function () {
  'use strict';
  const src=document.getElementById('viewer-canvas');
  const stage=document.getElementById('viewer-stage');
  const viewer=stage?.closest('.viewer-panel');
  const header=viewer?.querySelector('.panel-head');
  if(!src||!stage||!header||document.getElementById('cs-scopes-toggle'))return;
  const dictionary={
    ko:{scopes:'컬러 스코프',luma:'휘도 파형',rgb:'RGB 퍼레이드',hist:'RGB 히스토그램',vector:'벡터스코프',mode:'표시 모드',
        note:'합성 미리보기 · 8비트 표시값',histNote:'RGB 코드값 0–255 · 분포 높이 공통',vectorNote:'Cb/Cr · Rec.709 계수 · 75% RGB 기준점',
        peaks:(r,g,b)=>'빈 최고값: R '+r+' · G '+g+' · B '+b,
        neutral:n=>'중성에 가까운 표본: '+n+'%',
        range:(low,high)=>'휘도 분포: 하위 1% '+low+'%, 상위 1% '+high+'%',
        unavailable:'현재 프레임의 표시값을 읽을 수 없어요.'},
    en:{scopes:'Color scopes',luma:'Luma waveform',rgb:'RGB parade',hist:'RGB histogram',vector:'Vectorscope',mode:'Scope mode',
        note:'Composite preview · 8-bit display values',histNote:'RGB code values 0–255 · shared density scale',vectorNote:'Cb/Cr · Rec.709 coefficients · 75% RGB targets',
        peaks:(r,g,b)=>'Peak bin: R '+r+' · G '+g+' · B '+b,
        neutral:n=>'Near-neutral samples: '+n+'%',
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
  const choices=Object.fromEntries(['luma','rgb','hist','vector'].map(key=>{
    const option=make('option',null,mode);option.value=key;return [key,option];
  }));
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
  const histograms=Array.from({length:3},()=>new Uint32Array(256));
  const VN=161, VS=220, VC=VS/2, VR=91;
  const chromaCells=new Uint16Array(VN*VN);
  const colors=['#ff626f','#59f990','#6dacff'];
  const targets=[['R',.75,0,0,'#ff626f'], ['Y',.75,.75,0,'#eed45f'],
    ['G',0,.75,0,'#59f990'], ['C',0,.75,.75,'#5ce8ea'],
    ['B',0,0,.75,'#6dacff'], ['M',.75,0,.75,'#e582f1']];
  const sat=v=>Math.max(-.5,Math.min(.5,v));
  const vb=v=>Math.round((sat(v)+.5)*(VN-1));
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
    '.viewer-panel #cs-scopes-plot[data-mode=vector]{width:auto;max-width:100%;height:clamp(70px,13vh,120px);aspect-ratio:1;margin:2px auto 0}'+
    '#cs-scopes-summary{padding-top:2px;font-size:10px;color:#b4c0d3;min-height:14px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}'+
    '@media(max-width:880px){.viewer-panel>.panel-head:has(#cs-scopes-header) .panel-detail{display:none}}';
  function language(){
    const d=copy();
    toggle.textContent=d.scopes; mode.setAttribute('aria-label',d.mode);
    for(const [key,option] of Object.entries(choices))option.textContent=d[key];
    const selected=mode.value;
    hint.textContent=selected==='hist'?d.histNote:selected==='vector'?d.vectorNote:d.note;
    plot.dataset.mode=selected;
    plot.setAttribute('aria-label',d[selected]);
    const [w,h]=selected==='vector'?[VS,VS]:[512,128];
    if(plot.width!==w||plot.height!==h){plot.width=w;plot.height=h;}
    if(!panel.hidden&&!document.hidden)draw();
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
  function spatial(data,rgb){
    const cells=rgb?rgbcells:lumacells, cols=rgb?WW3:WW;
    const cw=width/cols, ch=height/(Q-1);
    g.font='10px system-ui, sans-serif';g.textBaseline='middle';g.textAlign='right';
    for(const fraction of [0,.25,.5,.75,1]){
      const y=bottom-height*fraction;
      g.fillStyle=fraction===0||fraction===1?'#4b5e79':'#273449';g.fillRect(left,y,width,1);
      g.fillStyle='#b7c3d4';g.fillText(String(fraction*100),left-6,y);
    }
    if(rgb){
      for(const m of [1,2]){g.fillStyle='#4b5e79';g.fillRect(left+width*m/3,top,1,height);}
    }
    accumulate(data,rgb);
    for(let x=0;x<cols;x++){
      g.fillStyle=rgb?colors[Math.floor(x/RW)]:'#8fe8ff';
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
    return copy().range(percentile(.01),percentile(.99));
  }
  function histogramPlot(data){
    for(const counts of histograms)counts.fill(0);
    for(let i=0;i<data.length;i+=4){
      histograms[0][data[i]]++;histograms[1][data[i+1]]++;histograms[2][data[i+2]]++;
    }
    let peak=1;
    const dominant=histograms.map(counts=>{
      let code=0;
      for(let i=0;i<256;i++)if(counts[i]>counts[code])code=i;
      peak=Math.max(peak,counts[code]);return code;
    });
    const graphTop=14, graphBase=109, h=graphBase-graphTop, bw=width/256;
    g.font='10px system-ui, sans-serif';g.textBaseline='middle';g.textAlign='right';
    for(const fraction of [0,.25,.5,.75,1]){
      const y=graphBase-h*fraction;
      g.fillStyle=fraction===0||fraction===1?'#4b5e79':'#273449';g.fillRect(left,y,width,1);
      g.fillStyle='#b7c3d4';g.fillText((peak*fraction*100/(SW*SH)).toFixed(1)+'%',left-3,y);
    }
    g.textAlign='center';
    for(const v of [0,64,128,192,255]){
      const x=left+(v+.5)*bw;
      g.fillStyle='#273449';g.fillRect(x,graphTop,1,h);
      g.fillStyle='#b7c3d4';g.fillText(String(v),x,120);
    }
    for(let c=0;c<3;c++){
      g.fillStyle=colors[c];g.globalAlpha=.83;
      for(let i=0;i<256;i++){
        const value=histograms[c][i];
        if(!value)continue;
        const bar=Math.max(.8,h*value/peak);
        g.fillRect(left+i*bw,graphBase-bar,Math.max(1,bw-.15),bar);
      }
      g.globalAlpha=1;
      g.fillText('RGB'[c],right-29+c*10,7);
    }
    return copy().peaks(...dominant);
  }
  // Y' uses display-referred nonlinear RGB. These are centered full-range Cb/Cr,
  // not encoded YCbCr byte values or linear-light primary measurements.
  function chroma(r,g,b){
    const y=.2126*r+.7152*g+.0722*b;
    return [(b-y)/1.8556,(r-y)/1.5748];
  }
  function vectors(data){
    chromaCells.fill(0);
    let neutral=0;
    for(let i=0;i<data.length;i+=4){
      const r=data[i], b=data[i+2], y=.2126*r+.7152*data[i+1]+.0722*b;
      const cb=(b-y)/(255*1.8556), cr=(r-y)/(255*1.5748);
      chromaCells[vb(cr)*VN+vb(cb)]++;
      if(Math.abs(cb)<.01&&Math.abs(cr)<.01)neutral++;
    }
    g.lineWidth=1;g.strokeStyle='#334258';g.fillStyle='#a9b8cd';
    g.strokeRect(VC-VR,VC-VR,VR*2,VR*2);
    g.beginPath();g.moveTo(VC-VR,VC);g.lineTo(VC+VR,VC);g.moveTo(VC,VC-VR);g.lineTo(VC,VC+VR);g.stroke();
    for(const radius of [VR/2,VR]){
      g.beginPath();g.arc(VC,VC,radius,0,Math.PI*2);g.stroke();
    }
    g.font='11px system-ui, sans-serif';g.textBaseline='middle';g.textAlign='center';
    g.fillText('Cr+',VC,10);g.fillText('Cb+',VC+VR,VC-9);
    for(const [label,r,green,b,color] of targets){
      const [cb,cr]=chroma(r,green,b);
      const x=VC+cb*(VR*2),y=VC-cr*(VR*2);
      g.strokeStyle=color;g.fillStyle=color;g.strokeRect(x-4,y-4,8,8);
      g.fillText(label,x,y>VC?y+11:y-10);
    }
    g.fillStyle='#d8f5ff';
    for(let cr=0;cr<VN;cr++)for(let cb=0;cb<VN;cb++){
      const count=chromaCells[cr*VN+cb];
      if(!count)continue;
      const x=VC-VR+cb*(VR*2)/(VN-1),y=VC+VR-cr*(VR*2)/(VN-1);
      g.globalAlpha=Math.min(1,.15+.22*Math.log2(1+count));
      g.fillRect(x-1,y-1,2,2);
    }
    g.globalAlpha=1;
    return copy().neutral((neutral*100/(SW*SH)).toFixed(1));
  }
  let timer=null,lastDraw=0;
  function draw(){
    const selected=mode.value;
    g.fillStyle='#0b101a';g.fillRect(0,0,plot.width,plot.height);
    lastDraw=performance.now();
    let frame;
    try{
      input.imageSmoothingEnabled=selected==='luma'||selected==='rgb';
      input.drawImage(src,0,0,SW,SH);
      frame=input.getImageData(0,0,SW,SH);
    }catch{
      if(summary.textContent!==copy().unavailable)summary.textContent=copy().unavailable;
      return;
    }
    const data=frame.data;
    const info=selected==='hist'?histogramPlot(data):selected==='vector'?vectors(data):spatial(data,selected==='rgb');
    if(summary.textContent!==info)summary.textContent=info;
  }
  const play=document.getElementById('playback-toggle');
  function schedule(){
    if(timer!=null){clearInterval(timer);timer=null;}
    if(panel.hidden||document.hidden)return;
    draw();
    timer=setInterval(()=>{
      const playing=play?.getAttribute('aria-pressed')==='true';
      if(playing||performance.now()-lastDraw>=230)draw();
    },120);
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
