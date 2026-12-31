/* Stereo sample-peak metering of the local Web Audio preview mix. */
(() => {
  'use strict';
  const PROCESSOR = 'cut-studio-sample-peak-v1';
  if (typeof registerProcessor === 'function') {
    class SamplePeak extends AudioWorkletProcessor {
      constructor() {
        super();
        this.port.onmessage = ({data}) => {
          this.active = data.active;
          this.epoch = data.epoch;
          this.samples = this.left = this.right = 0;
        };
        this.active = false;
        this.samples = this.left = this.right = 0;
        this.interval = Math.round(sampleRate / 25);
      }
      process(inputs, outputs) {
        if (!this.active) return true;
        const l = inputs[0]?.[0], r = inputs[0]?.[1];
        const count = l?.length || outputs[0][0].length;
        for (let i = 0; i < count; i++) {
          const a = Math.abs(l?.[i] || 0), b = Math.abs(r?.[i] || 0);
          if (a > this.left) this.left = a;
          if (b > this.right) this.right = b;
        }
        this.samples += count;
        if (this.samples >= this.interval) {
          this.port.postMessage({epoch:this.epoch, left:this.left, right:this.right});
          this.samples = this.left = this.right = 0;
        }
        // The worklet is only a measurement tap; Chromium zeroes its output buffers.
        return true;
      }
    }
    registerProcessor(PROCESSOR, SamplePeak);
    return;
  }

  const labels = {
    ko:{title:'오디오 레벨', tracks:'트랙 믹서', gain:'게인 (dB)', solo:'솔로', bypass:'음소거됨', left:'왼쪽', right:'오른쪽', clip:'클리핑', reset:'피크 초기화',
        on:'재생 중', stop:'정지', wait:'미터 준비 중', fail:'미터를 사용할 수 없어요',
        desc:'프리뷰 믹스의 좌·우 샘플 피크 (dBFS). 내보낸 파일의 레벨을 측정하지 않아요.',
        help:'솔로는 오디오에만 적용해요. 음소거는 솔로보다 우선해요.'},
    en:{title:'Audio levels', tracks:'Track mixer', gain:'Gain (dB)', solo:'Solo', bypass:'Not in mix', left:'Left', right:'Right', clip:'Clipping', reset:'Reset peaks',
        on:'Playing', stop:'Stopped', wait:'Meter starting', fail:'Meter unavailable',
        desc:'Left/right sample peaks (dBFS) of the preview mix, not of the exported file.',
        help:'Solo affects sound only. Mute takes precedence over solo.'}
  };
  const tr = k => labels[document.documentElement.lang === 'en' ? 'en' : 'ko'][k];
  const css = '.cs-am{background:#171a22;border-top:1px solid #2d3240;padding:5px 9px 4px;display:grid;gap:4px;flex:none;min-width:0}.cs-am-head{display:flex;align-items:center;gap:7px;flex-wrap:wrap}.cs-am-head h2{font-size:11px}.cs-am-state{font-size:10px;color:#b8bfd0}.cs-am-scale-label{font-size:9px;color:#abb4c9}.cs-am-reset{margin-left:auto;min-height:20px;padding:1px 6px;font-size:10px}.cs-am-row{display:grid;grid-template-columns:14px minmax(30px,1fr) 45px 9px;align-items:center;gap:5px;min-width:0;font-size:10px}.cs-am-track-row{display:grid;grid-template-columns:minmax(45px,1fr) minmax(95px,2.7fr);align-items:center;gap:8px;min-width:0;padding:3px 3px;border-top:1px solid #282e3d}.cs-am-track-name{white-space:nowrap;text-overflow:ellipsis;overflow:hidden;font-size:10px}.cs-am-scale{position:relative;background:#101219;border:1px solid #363d4e;height:8px;border-radius:2px;overflow:hidden}.cs-am-fill,.cs-am-hold{position:absolute;inset:0;pointer-events:none}.cs-am-fill{background:linear-gradient(90deg,#62bc99 0 73%,#e8c85e 87%,#ed7d66 99%);clip-path:inset(0 calc((1 - var(--level,0))*100%) 0 0)}.cs-am-hold{inset:0 auto 0 calc(var(--hold,0)*100%);width:1px;background:#fbfbff;opacity:var(--held,0)}.cs-am-number{font-variant-numeric:tabular-nums;text-align:right;color:#dce1f0}.cs-am-clip{width:9px;height:9px;border-radius:50%;background:#303644;border:1px solid #62687a;display:grid;place-items:center;font:700 7px/1 system-ui;color:#461315}.cs-am-clip[data-on=true]{background:#fe7675;border-color:#ffa9a5;box-shadow:0 0 6px #fe767586}.cs-am-details summary{cursor:pointer;font-size:10px;color:#c5cce0;width:max-content}.cs-am-detail-scroll{max-height:96px;overflow:auto}.cs-am[data-state=fail] .cs-am-state{color:#f3b99d}';
  function el(tag, parent, cls, value) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (value != null) n.textContent = value;
    if (parent) parent.append(n);
    return n;
  }
  const scale = peak => peak > 0 ? Math.max(0, Math.min(1, (60 + 20*Math.log10(peak))/60)) : 0;
  const db = peak => peak > .001 ? (20*Math.log10(peak)).toFixed(1) : '−∞';

  const gainDb = value => typeof value==='number'&&Number.isFinite(value)?Math.max(-36,Math.min(12,value)):0;
  function mount(viewer, updateTrackMix) {
    if (!viewer) return null;
    const style = el('style',document.head,null,css+
      '.cs-am-controls{display:grid;grid-template-columns:minmax(27px,1fr) 5.2em auto;align-items:center;gap:4px;min-width:0}.cs-am-controls input{font:inherit;font-size:10px;color:var(--text);background:#11151d;border:1px solid #555e73;border-radius:4px;min-width:0;width:100%;min-height:21px;padding:2px 3px}.cs-am-controls .cs-am-solo{min-height:21px;padding:2px 4px;font-size:10px}.cs-am-solo[aria-pressed=true]{background:#b8a5ff;color:#12101e;border-color:#b8a5ff}.cs-am-row-bypass .cs-am-number{opacity:.58}.cs-am-mix-help{color:#b8bfd0;font-size:10px;padding:2px 0 4px}.cs-am-detail-scroll{max-height:125px}@media(max-width:720px){.cs-am-track-row{grid-template-columns:minmax(0,1fr)}}');
    style.id = 'cs-audio-meter-style';
    const section = el('section',viewer,'cs-am');section.id = 'audio-level-meter';
    const head = el('header',section,'cs-am-head');
    const title = el('h2',head);title.id = 'audio-meter-heading';
    section.setAttribute('aria-labelledby',title.id);
    el('span',head,'cs-am-scale-label','dBFS');
    const mode = el('span',head,'cs-am-state');mode.role = 'status';
    const reset = el('button',head,'cs-am-reset');reset.type = 'button';reset.id = 'audio-meter-reset';
    const program = el('div',section,'cs-am-program');
    const details = el('details',section,'cs-am-details');details.id = 'audio-meter-tracks';
    const summary = el('summary',details);
    const guide = el('p',details,'cs-am-mix-help');
    const list = el('div',details,'cs-am-detail-scroll');
    let context = null, master = null, sink = null, ready = false, failed = false, running = false, epoch = 0;
    const graph = new Map(), rows = new Map();
    let tracks = [], amps=new Map();
    const makeBar = (parent, key) => {
      const row = el('div',parent,'cs-am-row');
      row.dataset.channel = key;
      el('span',row,null,key==='left'?'L':'R').setAttribute('aria-hidden','true');
      const track = el('div',row,'cs-am-scale');track.role = 'meter';
      track.setAttribute('aria-valuemin','-60');track.setAttribute('aria-valuemax','6');
      const bar = el('span',track,'cs-am-fill'), hold = el('span',track,'cs-am-hold');
      const number = el('span',row,'cs-am-number'), light = el('span',row,'cs-am-clip');
      light.setAttribute('aria-hidden','true');
      return {row,track,bar,hold,number,light,key,peak:0, until:0,clipUntil:0};
    };
    const pair = p => [makeBar(p,'left'),makeBar(p,'right')];
    const output = pair(program);
    const allBars = () => [...output,...Array.from(rows.values()).flatMap(row=>row.channels)];
    function draw(b, value, now, clear=false) {
      const val = Number.isFinite(value) ? Math.max(0,value) : 0;
      if (clear) b.peak = b.until = b.clipUntil = 0;
      else {
        if (val >= b.peak || now > b.until) { b.peak=val; b.until=now+850; }
        if (val >= 1) b.clipUntil=now+1100;
      }
      const text = db(val), clipped = b.clipUntil > now;
      b.row.dataset.db = text; b.row.dataset.clip = String(clipped);
      b.bar.style.setProperty('--level',scale(val));
      b.hold.style.setProperty('--hold',Math.min(.998,scale(b.peak)));
      b.hold.style.setProperty('--held',b.peak > .001 ? '1' : '0');
      b.number.textContent = text;
      b.track.setAttribute('aria-valuenow',text==='−∞' ? '-60' : String(Math.min(6,Number(text))));
      b.track.setAttribute('aria-valuetext',text+' dBFS'+(clipped?', '+tr('clip'):''));
      b.light.dataset.on = String(clipped);
      b.light.title = clipped?tr('clip'):'';b.light.textContent=clipped?'!':'';
    }
    const clear = channels => {for(const b of channels)draw(b,0,performance.now(),true);};
    function paintState() {
      const state = !running?'stop':failed?'fail':ready?'on':'wait';
      section.dataset.state = state;
      mode.textContent = tr(state);
    }
    function language() {
      title.textContent=tr('title');summary.textContent=tr('tracks');reset.textContent=tr('reset');guide.textContent=tr('help');
      for(const t of tracks){
        const row=rows.get(t.id);labelTrack(row,t);
        if(row)row.host.title=amps.get(t.id)?'':tr('bypass');
      }
      section.title=tr('desc');
      for (const b of allBars()) b.track.setAttribute('aria-label',tr(b.key));
      paintState();
    }
    function stateTo(node) {
      if (node) node.port.postMessage({active:running, epoch});
    }
    function resetValue() {
      epoch++;clear(allBars());
      for (const item of graph.values()) stateTo(item.tap);
      stateTo(master?.tap);
    }
    function unlink(item) {
      if (!item) return;
      if (item.tap) {item.tap.port.onmessage=null;try{item.tap.disconnect();}catch{}}
      window.CutStudioAudioFX?.release(item);
      try{item.input.disconnect();item.gain.disconnect();}catch{}
    }
    function attach(item, channels) {
      if (!ready || !item || !channels || item.tap) return;
      const tap = new AudioWorkletNode(context,PROCESSOR,{
        numberOfInputs:1, numberOfOutputs:1, outputChannelCount:[1],
        channelCount:2, channelCountMode:'explicit', channelInterpretation:'speakers'
      });
      item.tap = tap;
      item.gain.connect(tap);
      tap.connect(sink);
      tap.port.onmessage = ({data}) => {
        if (!running || data.epoch !== epoch) return;
        const now=performance.now();
        draw(channels[0],data.left,now);
        draw(channels[1],data.right,now);
      };
      stateTo(tap);
    }
    function bus(ctx) {
      const gain=ctx.createGain();
      gain.channelCount=2;gain.channelCountMode='explicit';gain.channelInterpretation='speakers';
      return gain;
    }
    function init(ctx) {
      if (!ctx) {failed=true;return;}
      if (ctx===context) return;
      for (const g of graph.values())unlink(g);
      graph.clear();unlink(master);sink?.disconnect();
      context=ctx;failed=false;ready=false;master=null;sink=null;
      master={input:bus(ctx),gain:bus(ctx)};
      master.input.connect(master.gain);master.gain.connect(ctx.destination);
      if (!ctx.audioWorklet || typeof AudioWorkletNode!=='function') {failed=true;return;}
      sink=ctx.createGain();sink.gain.value=0;sink.connect(ctx.destination);
      ctx.audioWorklet.addModule('/audio-meter.js').then(()=>{
        if(ctx!==context)return;
        ready=true;attach(master,output);
        for(const [id,item] of graph)attach(item,rows.get(id)?.channels);
      }).catch(()=>{
        if(ctx===context){failed=true;ready=false;}
      }).finally(paintState);
    }
    function labelTrack(row,t) {
      if(!row?.gain)return;
      row.gain.title=tr('gain');row.gain.setAttribute('aria-label',t.name+' · '+tr('gain'));
      row.solo.textContent=tr('solo');row.solo.setAttribute('aria-label',t.name+' · '+tr('solo'));
    }
    function syncTracks(next) {
      tracks=next;
      const ids=new Set(next.map(t=>t.id));
      const solo=next.some(t=>t.role!=='caption'&&!t.muted&&t.audioSolo===true);
      const fresh=new Map(next.map(t=>[t.id,t.muted||(solo&&t.audioSolo!==true)?0:10**(gainDb(t.audioGainDb)/20)]));
      const changed=[...fresh].some(([id,gain])=>gain!==(amps.get(id)??1))||[...amps].some(([id])=>!fresh.has(id));
      amps=fresh;
      for(const [id,row] of rows)if(!ids.has(id)){
        unlink(graph.get(id));graph.delete(id);row.host.remove();rows.delete(id);
      }
      for(const t of next){
        if(!rows.has(t.id)){
          const host=el('div',null,'cs-am-track-row');host.dataset.trackId=t.id;
          const controls=el('div',host,'cs-am-controls');
          const name=el('span',controls,'cs-am-track-name');
          const gain=el('input',controls,'cs-am-gain');gain.type='number';gain.min='-36';gain.max='12';gain.step='0.1';
          const soloButton=el('button',controls,'cs-am-solo');soloButton.type='button';
          gain.addEventListener('change',()=>{
            if(gain.value.trim()&&Number.isFinite(gain.valueAsNumber))updateTrackMix?.(t.id,{audioGainDb:gainDb(gain.valueAsNumber)});
            gain.value=String(gainDb(tracks.find(track=>track.id===t.id)?.audioGainDb));
          });
          gain.addEventListener('keydown',ev=>{if(ev.key==='Enter'){ev.preventDefault();gain.blur();}});
          soloButton.addEventListener('click',()=>{
            const current=tracks.find(track=>track.id===t.id);
            if(current)updateTrackMix?.(t.id,{audioSolo:current.audioSolo!==true});
          });
          const channels=pair(el('div',host));
          for(const b of channels)b.track.setAttribute('aria-label',tr(b.key));
          clear(channels);rows.set(t.id,{host,name,gain,solo:soloButton,channels});
        }
        const row=rows.get(t.id), cap=t.role==='caption', amp=amps.get(t.id);
        row.name.textContent=t.name;row.name.title=t.name;
        row.gain.hidden=cap;row.solo.hidden=cap;
        if(document.activeElement!==row.gain)row.gain.value=String(gainDb(t.audioGainDb));
        row.solo.setAttribute('aria-pressed',String(t.audioSolo===true));
        labelTrack(row,t);
        if (!amp) clear(row.channels);
        row.host.classList.toggle('cs-am-row-bypass',!amp);
        row.host.dataset.muted=String(!!t.muted);
        row.host.dataset.inMix=String(amp>0);row.host.title=amp?'':tr('bypass');
        const node=graph.get(t.id);
        if(node && node.target!==amp){node.target=amp;node.gain.gain.setTargetAtTime(amp,context.currentTime,.007);}
      }
      if(changed&&running)resetValue();
      const ordered=tracks.map(t=>rows.get(t.id).host);
      if(ordered.some((host,i)=>list.children[i]!==host))list.append(...ordered);
    }
    function trackInput(ctx,id) {
      init(ctx);
      if (!master || !rows.has(id)) return master?.input || ctx.destination;
      if (!graph.has(id)) {
        const amp=amps.get(id)??1, item={input:bus(ctx),gain:bus(ctx),target:amp};
        item.input.connect(item.gain);item.gain.gain.value=amp;item.gain.connect(master.input);graph.set(id,item);
        if (ready) {
          try{attach(item,rows.get(id).channels);}catch{/* monitor remains audible */}
        }
      }
      return graph.get(id).input;
    }
    reset.addEventListener('click',resetValue);
    window.addEventListener('cutstudio:language',language);
    clear(output);language();
    return Object.freeze({
      input:trackInput,
      trackMultiplier:id=>amps.get(id)??1,
      syncTracks,
      start(ctx) {running=true;init(ctx);resetValue();paintState();},
      stop() {if(running){running=false;resetValue();paintState();}},
      // Insert points in front of the gain of each track and of the mix, for effects on a whole bus.
      buses:()=>new Map([...graph,...(master?[[null,master]]:[])]),
      reset:resetValue
    });
  }
  window.CutStudioAudioMeter = Object.freeze({mount});
})();
