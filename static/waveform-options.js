// How waveforms look on the timeline: channels, contrast, density and labels. These are settings
// of this browser. The project and the source files do not change.
(() => {
  'use strict';
  const MODES=Object.freeze(['auto','mixed','channels','off']);
  const DENSITY=Object.freeze({fine:320,normal:160,coarse:64});
  const DEFAULTS=Object.freeze({mode:'auto',density:'fine',contrast:'normal',labels:true});
  function clean(value){
    const row=value&&typeof value==='object'?value:{};
    return {
      mode:MODES.includes(row.mode)?row.mode:DEFAULTS.mode,
      density:Object.hasOwn(DENSITY,row.density??'')?row.density:DEFAULTS.density,
      contrast:row.contrast==='high'?'high':'normal',labels:row.labels!==false
    };
  }
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze({MODES,DENSITY,DEFAULTS,clean});return;}

  const F=window.CutStudioFeatures,{node,pick}=F.ui,KEY='cutStudioWaveform';
  let options=clean(null);
  try{options=clean(JSON.parse(localStorage.getItem(KEY)));}catch{}
  function apply(){
    window.CutStudioWaveform?.configure({mode:options.mode,bins:DENSITY[options.density],labels:options.labels});
    document.documentElement.dataset.waveContrast=options.contrast;
  }
  // The first timeline is drawn right after the features start, so the settings must be there before.
  apply();

  F.register('waveform-options',host=>{
    // A track header may switch waveforms on and off. Draw again only when that answer changed.
    let rows=new Map();
    const read=()=>new Map([...document.querySelectorAll('#timeline .tl-track')].map(row=>[row.dataset.trackId,!!window.CutStudioWaveform?.trackOff(row)]));
    F.on('timeline',()=>{rows=read();},900);
    new MutationObserver(()=>{
      const now=read(),changed=[...now].some(([id,off])=>rows.has(id)&&rows.get(id)!==off);
      if(changed){rows=now;host.renderTimeline();}
    }).observe(document.getElementById('timeline'),{subtree:true,attributes:true,attributeFilter:['data-show-wave','data-show-waves','data-show-waveform','data-show-waveforms']});

    const names={
      auto:['자동 (짧은 WAV는 좌우, 나머지는 합쳐서)','Automatic (left and right for short WAV, one waveform otherwise)'],
      mixed:['모든 채널을 합쳐서','All channels together'],channels:['채널마다 따로','Each channel on its own'],off:['표시 안 함 (계산도 하지 않아요)','Off (nothing is computed)']
    };
    const densities={fine:['세밀하게','Fine'],normal:['보통','Medium'],coarse:['굵게','Coarse']};
    window.CutStudioClipDisplay?.add(view=>{
      const box=node('fieldset');box.append(node('legend',null,pick(['파형','Waveforms'])));
      const choose=(id,label,table,key)=>{
        const select=F.ui.select(Object.entries(table).map(([value,pair])=>[value,pick(pair)]),options[key]);select.id=id;
        select.addEventListener('change',()=>set({[key]:select.value}));box.append(F.ui.field(label,select));
      };
      const check=(id,label,on,change)=>{
        const input=F.ui.input('checkbox',on);input.id=id;input.addEventListener('change',()=>change(input.checked));box.append(F.ui.field(label,input,{inline:true}));
      };
      function set(next){
        options=clean({...options,...next});
        let saved=true;try{localStorage.setItem(KEY,JSON.stringify(options));}catch{saved=false;}
        apply();host.renderTimeline();
        view.say(saved?pick(['저장했어요. 소리와 프로젝트에는 영향을 주지 않아요.','Saved. Sound and project do not change.']):pick(['이 창에서만 적용돼요.','Applies to this window only.']));
      }
      choose('waveform-mode',pick(['채널','Channels']),names,'mode');
      choose('waveform-density',pick(['표시 밀도','Density']),densities,'density');
      check('waveform-contrast',pick(['파형과 이름을 또렷하게 (높은 대비)','High contrast for waveforms and names']),options.contrast==='high',on=>set({contrast:on?'high':'normal'}));
      check('waveform-labels',pick(['채널 이름 보기 (L, R 등)','Show channel names (L, R and so on)']),options.labels,on=>set({labels:on}));
      return box;
    },20);
  });
})();
