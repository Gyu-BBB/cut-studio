/* Per-clip source audio processing. Local Web Audio preview, independent of editing transport. */
(() => {
  'use strict';
  const FREQ=[120,1000,5600];
  const T={
    en:{heading:'Audio effects', eq:'3-band parametric EQ', comp:'Clip compressor', lim:'Hard peak limit',
        frequency:'Frequency (Hz)', q:'Q', gain:'Gain (dB)', threshold:'Threshold (dBFS)', ratio:'Ratio',
        attack:'Attack (ms)', release:'Release (ms)', ceiling:'Ceiling (dBFS)', band:'Band',
        note:'Clip effects before volume. Compressor response can differ between preview and export.',
        hard:'Peak limit clips samples above the ceiling; it can add distortion.',
        hum:'50/60 Hz hum removal', ess:'De-esser', depth:'Maximum cut (dB)', mains:'Mains frequency (Hz)',
        noise:'Low-level noise reduction', noiseNote:'Softly lowers quiet background noise before EQ; does not remove noise beneath loud speech. Preview requires AudioWorklet.',
        cleanup:'De-esser preview requires AudioWorklet. Detection and attenuation may vary slightly in export.'},
    ko:{heading:'오디오 효과',eq:'3밴드 파라메트릭 EQ',comp:'클립 컴프레서',lim:'하드 피크 제한',
        frequency:'주파수 (Hz)',q:'Q',gain:'게인 (dB)',threshold:'문턱값 (dBFS)',ratio:'비율',
        attack:'어택 (ms)',release:'릴리스 (ms)',ceiling:'상한 (dBFS)',band:'밴드',
        note:'클립 볼륨 전에 적용합니다. 컴프레서 반응은 미리보기와 출력에서 다를 수 있어요.',
        hard:'상한보다 큰 샘플을 잘라내므로 왜곡이 생길 수 있어요.',
        hum:'50/60Hz 험 제거',ess:'디에서 · 치찰음 감소',depth:'최대 감소량 (dB)',mains:'전원 주파수 (Hz)',
        noise:'저레벨 잡음 감소',noiseNote:'EQ 전에 조용한 구간의 배경 잡음을 부드럽게 줄입니다. 큰 음성에 겹친 잡음은 제거하지 못해요. 미리보기는 AudioWorklet이 필요합니다.',
        cleanup:'디에서 미리보기에는 AudioWorklet이 필요합니다. 출력의 검출·감쇠 반응은 다를 수 있어요.'}
  };
  const obj=v=>v&&typeof v==='object'&&!Array.isArray(v)?v:{};
  const safe=(v,d,a,b)=>{if(typeof v==='boolean'||v==null||v==='')return d;const n=Number(v);return Number.isFinite(n)?Math.min(b,Math.max(a,n)):d;};
  function normalize(value){
    const args=obj(value), e=obj(args.eq), c=obj(args.compressor), l=obj(args.limiter), h=obj(args.dehum), s=obj(args.deesser), n=obj(args.noiseReduction);
    return {eq:{enabled:e.enabled===true,bands:FREQ.map((f,i)=>{
          const b=obj(Array.isArray(e.bands)?e.bands[i]:null);
          return {frequency:safe(b.frequency,f,30,16000),q:safe(b.q,1,.2,10),gain:safe(b.gain,0,-18,18)};
        })},
        compressor:{enabled:c.enabled===true,threshold:safe(c.threshold,-18,-48,0),ratio:safe(c.ratio,3,1,20),
                    attack:safe(c.attack,12,1,100),release:safe(c.release,130,20,1000)},
        limiter:{enabled:l.enabled===true,ceiling:safe(l.ceiling,-1,-18,0)},
        noiseReduction:{enabled:n.enabled===true,threshold:safe(n.threshold,-36,-55,-20),depth:safe(n.depth,12,3,24)},
        dehum:{enabled:h.enabled===true,frequency:h.frequency===60?60:50},
        deesser:{enabled:s.enabled===true,frequency:safe(s.frequency,6500,4500,9500),
                 threshold:safe(s.threshold,-20,-36,-8),depth:safe(s.depth,8,1,15)}};
  }
  const states=new WeakMap(), modules=new WeakMap();
  function prepare(ctx){
    let item=modules.get(ctx);
    if(!item){
      item={ready:false};modules.set(ctx,item);
      item.pending=ctx.audioWorklet&&typeof AudioWorkletNode==='function'?
        ctx.audioWorklet.addModule('/audio-deesser-worklet.js').then(()=>{item.ready=true;},()=>{}):
        Promise.resolve();
    }
    return item;
  }
  function release(m){
    const item=states.get(m);
    if(!item)return;
    for(const n of item.nodes){
      try{
        if(n.port){n.port.postMessage('stop');n.port.close();}
        n.disconnect();
      }catch{}
    }
    states.delete(m);
  }
  function apply(ctx,m,raw,force=false){
    if(!ctx||!m?.input||!m.gain)return;
    const before=states.get(m);
    if(!force&&(before?.raw===raw || (!before&&raw==null)))return;
    const data=normalize(raw), nodes=[];
    const mod=data.deesser.enabled||data.noiseReduction.enabled?prepare(ctx):null;
    const signature=JSON.stringify([data,!!mod?.ready]);
    if(before?.signature===signature){before.raw=raw;return;}
    try{
      if(data.dehum.enabled){
        const n=ctx.createBiquadFilter();n.type='notch';n.frequency.value=data.dehum.frequency;n.Q.value=12;nodes.push(n);
      }
      if(data.deesser.enabled&&mod?.ready){
        nodes.push(new AudioWorkletNode(ctx,'cut-studio-deesser',{
          numberOfInputs:1,numberOfOutputs:1,processorOptions:data.deesser,
        }));
      }
      if(data.noiseReduction.enabled&&mod?.ready){
        nodes.push(new AudioWorkletNode(ctx,'cut-studio-noise-expander',{
          numberOfInputs:1,numberOfOutputs:1,processorOptions:data.noiseReduction,
        }));
      }
      if(data.eq.enabled){
        for(const b of data.eq.bands)if(b.gain){
          const n=ctx.createBiquadFilter();n.type='peaking';
          n.frequency.value=Math.min(ctx.sampleRate*.475,b.frequency);
          n.Q.value=b.q;n.gain.value=b.gain;nodes.push(n);
        }
      }
      const comp=data.compressor;
      if(comp.enabled&&comp.ratio>1){
        const n=ctx.createDynamicsCompressor();
        n.threshold.value=comp.threshold;n.ratio.value=comp.ratio;n.knee.value=9;
        n.attack.value=comp.attack/1000;n.release.value=comp.release/1000;
        // Web Audio applies its own automatic makeup. Counteract approximately so
        // quiet material stays close to bypass; export deliberately has no makeup.
        const makeup=ctx.createGain();
        makeup.gain.value=10**((.5*comp.threshold*(1-1/comp.ratio))/20);
        nodes.push(n,makeup);
      }
      if(data.limiter.enabled){
        const n=ctx.createWaveShaper(), lim=10**(data.limiter.ceiling/20), curve=new Float32Array(8193);
        for(let i=0;i<curve.length;i++)curve[i]=Math.max(-lim,Math.min(lim,2*i/(curve.length-1)-1));
        n.curve=curve;n.oversample='none';nodes.push(n);
      }
      if(before?.nodes.length||nodes.length){
        m.input.disconnect();
        release(m);
        let cursor=m.input;
        for(const n of nodes){cursor.connect(n);cursor=n;}
        cursor.connect(m.gain);
      }
      states.set(m,{raw,signature,nodes});
      if(mod&&!mod.ready)mod.pending.then(()=>{
        const current=states.get(m);
        if(mod.ready&&current?.signature===signature)apply(ctx,m,current.raw,true);
      });
    }catch{
      for(const n of nodes){try{n.disconnect();}catch{}}
      try{m.input.disconnect();release(m);m.input.connect(m.gain);}catch{}
    }
  }
  function mount(root, update){
    if(!root||typeof update!=='function')return null;
    const lang=document.documentElement.lang==='en'?'en':'ko', t=T[lang];
    const cache=[];
    let clip=null, state=normalize(), priorId=null;
    const make=(tag,parent,text,className)=>{
      const n=document.createElement(tag);
      if(text!=null)n.textContent=text;
      if(className)n.className=className;
      parent.append(n);return n;
    };
    if(!document.getElementById('audio-fx-styles')){
      const styles=make('style',document.head);styles.id='audio-fx-styles';
      styles.textContent='.cs-afx{margin-top:12px;padding-top:10px;border-top:1px solid var(--line,#414653)}'+
      '.ceInspector .cs-afx h4{font-size:11px;margin:0 0 4px}.cs-afx details{margin:6px 0;border:1px solid var(--line,#414653);border-radius:6px;padding:5px}'+
      '.cs-afx summary{cursor:pointer;color:var(--text);font-size:11px}.cs-afx-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px;margin:5px 0}'+
      '.cs-afx-grid.cs-afx-band{grid-template-columns:repeat(3,minmax(0,1fr))}.cs-afx label{min-width:0;display:grid;gap:1px;font-size:10px;color:#b8c3d8;}'+
      '.cs-afx label.cs-afx-check{display:flex;gap:4px;align-items:center;margin:4px 0;color:var(--text)}'+
      '.cs-afx label span{overflow-wrap:anywhere}.cs-afx p{font-size:10px;color:#b8c3d8;line-height:1.35;margin:4px 0}'+
      '.cs-afx input[type=number]{padding:3px 4px!important;font-variant-numeric:tabular-nums}';
    }
    const section=make('div',root,null,'cs-afx');
    make('h4',section,t.heading);make('p',section,t.note);
    function entry(parent,parts,label,opts={}){
      const path=parts.join('.');
      const wrap=make('label',parent,null,opts.check?'cs-afx-check':null);
      const span=make('span',wrap,label);span.title=label;
      const input=make(opts.choices?'select':'input',wrap);input.dataset.audioFx=path;input.setAttribute('aria-label',label);
      if(opts.check){input.type='checkbox';wrap.prepend(input);}
      else if(opts.choices)for(const option of opts.choices)input.add(new Option(String(option),String(option)));
      else {input.type='number';[input.min,input.max,input.step]=opts.range.map(String);}
      const find=(start)=>parts.reduce((a,k)=>a[k],start);
      input.addEventListener('change',()=>{
        if(!clip)return;
        const proposed=normalize(state);const end=parts.at(-1);
        const field=parts.slice(0,-1).reduce((a,k)=>a[k],proposed);
        if(opts.check)field[end]=input.checked;
        else if(input.value.trim()!==''&&Number.isFinite(Number(input.value)))field[end]=Number(input.value);
        const normalized=normalize(proposed);
        if(JSON.stringify(normalized)!==JSON.stringify(state)){state=normalized;update(clip.id,{audioFX:normalized});}
        if(!opts.check)input.value=String(find(state));
      });
      input.addEventListener('keydown',ev=>{if(ev.key==='Enter'){ev.preventDefault();input.blur();}});
      cache.push({input,find,check:opts.check});
    }
    function group(text,key){
      const details=make('details',section);
      const summary=make('summary',details,text);
      const flag=make('sup',summary,'','cs-afx-state');flag.style.marginLeft='5px';
      entry(details,[key,'enabled'],lang==='en'?'Enable '+text:text+' 사용',{check:true});
      return {details,flag,key};
    }
    const hum=group(t.hum,'dehum'), hg=make('div',hum.details,null,'cs-afx-grid');
    entry(hg,['dehum','frequency'],t.mains,{choices:[50,60]});
    const ess=group(t.ess,'deesser'), eg=make('div',ess.details,null,'cs-afx-grid');
    [['frequency',[4500,9500,50]],['threshold',[-36,-8,.5]],['depth',[1,15,.5]]].forEach(([k,range])=>entry(eg,['deesser',k],t[k],{range}));
    make('p',ess.details,t.cleanup);
    const noise=group(t.noise,'noiseReduction'), ng=make('div',noise.details,null,'cs-afx-grid');
    entry(ng,['noiseReduction','threshold'],t.threshold,{range:[-55,-20,.5]});
    entry(ng,['noiseReduction','depth'],t.depth,{range:[3,24,.5]});
    make('p',noise.details,t.noiseNote);
    const eq=group(t.eq,'eq');
    for(let i=0;i<FREQ.length;i++){
      const band=make('div',eq.details,null,'cs-afx-grid cs-afx-band');
      band.setAttribute('role','group');band.setAttribute('aria-label',t.band+' '+(i+1));
      [['frequency',[30,16000,1]],['q',[.2,10,.05]],['gain',[-18,18,.25]]].forEach(([k,range])=>entry(band,['eq','bands',i,k],t[k],{range}));
    }
    const comp=group(t.comp,'compressor'), cg=make('div',comp.details,null,'cs-afx-grid');
    [['threshold',[-48,0,.5]],['ratio',[1,20,.1]],['attack',[1,100,1]],['release',[20,1000,1]]].forEach(([k,range])=>entry(cg,['compressor',k],t[k],{range}));
    const limiter=group(t.lim,'limiter'), lg=make('div',limiter.details,null,'cs-afx-grid');
    entry(lg,['limiter','ceiling'],t.ceiling,{range:[-18,0,.1]});
    make('p',limiter.details,t.hard);
    function render(c,hidden=false){
      clip=c;section.hidden=hidden||!c;if(!c)return;
      state=normalize(c.audioFX);
      const replaced=priorId!==c.id;priorId=c.id;
      for(const {input,find,check} of cache){
        if(check){input.checked=find(state);continue;}
        if(replaced||document.activeElement!==input)input.value=String(find(state));
      }
      for(const g of [hum,ess,noise,eq,comp,limiter]){
        const on=state[g.key].enabled;
        g.flag.textContent=on?'●':'';
        if(replaced)g.details.open=on;
      }
    }
    return {render};
  }
  window.CutStudioAudioFX=Object.freeze({mount,apply,release,normalize,warmUp:ctx=>prepare(ctx).pending});
})();
