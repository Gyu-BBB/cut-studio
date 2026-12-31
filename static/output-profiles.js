// Output formats offered in the queue: the built-in presets and the extra profiles that the
// server checked against this computer's FFmpeg, with one settings form for both.
(() => {
  'use strict';
  const GROUPS=Object.freeze({builtin:['기본 형식','Built-in presets'],video:['영상','Video'],alpha:['투명 영상','Video with transparency'],audio:['오디오만','Audio only'],animation:['움직이는 이미지','Animated image'],sequence:['이미지 시퀀스','Image sequence']});
  const FPS=[null,24,25,30,50,60];
  const SIZES=[null,'1280x720','720x1280','720x720','1920x1080','1080x1920','1080x1080','2560x1440','3840x2160','2160x3840'];
  const RATES=[null,96,128,192,256,320];
  const choice=(values,fallback)=>({type:'choice',values,default:fallback});
  const framed={outputFps:choice(FPS,null),outputSize:choice(SIZES,null)};
  const video={type:'int',min:500,max:80000,default:null,optional:true};
  // The same options the export dialog sends for these presets.
  const BUILTIN=Object.freeze([
    {id:'mp4',ko:'MP4 (H.264)',en:'MP4 (H.264)',ext:'.mp4',bits:8,chroma:'4:2:0',controls:{videoBitrateKbps:video,audioBitrateKbps:choice(RATES,null),...framed,loudnessTarget:choice([null,-24,-23,-16,-14],null)}},
    {id:'hevc',ko:'HEVC MP4',en:'HEVC MP4',ext:'.mp4',bits:8,chroma:'4:2:0',controls:{audioBitrateKbps:choice(RATES,null),...framed,encodeAcceleration:choice(['auto','preferHardware','off'],'auto')}},
    {id:'prores422',ko:'ProRes 422 MOV',en:'ProRes 422 MOV',ext:'.mov',bits:10,chroma:'4:2:2',controls:{...framed}},
    {id:'prores4444Alpha',ko:'ProRes 4444 투명 MOV',en:'ProRes 4444 MOV with alpha',ext:'.mov',bits:10,chroma:'4:4:4',alpha:true,controls:{...framed}},
    {id:'wavPcm24',ko:'WAV 24비트',en:'WAV 24-bit',ext:'.wav',controls:{}},
    {id:'flacPcm24',ko:'FLAC 24비트',en:'FLAC 24-bit',ext:'.flac',controls:{}},
    {id:'pngSequence',ko:'PNG 시퀀스 ZIP',en:'PNG sequence ZIP',ext:'.zip',bits:8,alpha:true,controls:{},noteKo:'투명도를 보존해요. 240장까지 만들어요.',noteEn:'Keeps transparency. Up to 240 frames.'},
    {id:'tiffSequence',ko:'TIFF 시퀀스 ZIP',en:'TIFF sequence ZIP',ext:'.zip',bits:8,alpha:true,controls:{},noteKo:'투명도를 보존해요. 240장까지 만들어요.',noteEn:'Keeps transparency. Up to 240 frames.'}
  ].map(row=>Object.freeze({...row,group:'builtin',builtin:true,encoder:null,unavailable:null})));
  const WORDS=Object.freeze({
    mode:['화질 방식','Rate control'],crf:['화질 값 (낮을수록 좋아요)','Quality value (lower is better)'],videoKbps:['영상 비트레이트 (kbps)','Video bitrate (kbps)'],
    videoBitrateKbps:['영상 비트레이트 (kbps, 비우면 자동)','Video bitrate (kbps, empty for automatic)'],audioBitrateKbps:['오디오 비트레이트','Audio bitrate'],
    preset:['인코딩 속도','Encoding speed'],gop:['키프레임 간격 (프레임, 0은 자동)','Keyframe interval (frames, 0 is automatic)'],
    faststart:['웹에서 바로 재생되게 정리 (faststart)','Prepare for web playback (faststart)'],audioCodec:['오디오 코덱','Audio codec'],audioKbps:['오디오 비트레이트','Audio bitrate'],
    sampleRate:['샘플레이트','Sample rate'],channels:['채널','Channels'],outputFps:['프레임 속도','Frame rate'],outputSize:['해상도','Resolution'],
    animFps:['초당 장면 수','Frames per second'],animWidth:['최대 너비','Maximum width'],quality:['화질 (100이 가장 좋아요)','Quality (100 is best)'],
    loudnessTarget:['음량 맞추기','Loudness target'],encodeAcceleration:['하드웨어 가속','Hardware acceleration']
  });
  const VALUES=Object.freeze({
    mode:{crf:['일정한 화질 (CRF)','Constant quality (CRF)'],bitrate:['비트레이트','Bitrate'],twopass:['비트레이트, 두 번 인코딩','Bitrate, two passes']},
    channels:{stereo:['스테레오','Stereo'],mono:['모노 (양쪽 섞기)','Mono (both mixed)'],left:['왼쪽만 모노로','Left only, mono'],right:['오른쪽만 모노로','Right only, mono']},
    audioCodec:{aac:['AAC','AAC'],opus:['Opus','Opus'],mp3:['MP3','MP3'],vorbis:['Vorbis','Vorbis'],alac:['ALAC 무손실','ALAC lossless'],flac:['FLAC 무손실','FLAC lossless'],pcm16:['PCM 16비트','PCM 16-bit'],pcm24:['PCM 24비트','PCM 24-bit'],pcm32f:['PCM 32비트 부동소수점','PCM 32-bit float']},
    encodeAcceleration:{auto:['자동','Automatic'],preferHardware:['하드웨어만','Hardware only'],off:['소프트웨어','Software']}
  });
  const pick=(pair,en)=>pair?.[en?1:0]??'';
  const lossless=new Set(['alac','flac','pcm16','pcm24','pcm32f']);
  // Which settings matter now: a CRF value means nothing in bitrate mode, a bitrate nothing in PCM.
  function active(profile,values){
    return Object.keys(profile.controls).filter(key=>{
      const rule=profile.controls[key];
      if(rule.when&&!rule.when.includes(values.mode))return false;
      return !(key==='audioKbps'&&lossless.has(values.audioCodec));
    });
  }
  function defaults(profile){return Object.fromEntries(Object.entries(profile.controls).map(([key,rule])=>[key,rule.default]));}
  function valid(rule,value){
    if(value===null||value===undefined)return rule.optional===true||rule.type==='choice'&&rule.values.includes(null);
    if(rule.type==='bool')return typeof value==='boolean';
    if(rule.type==='int')return Number.isInteger(value)&&value>=rule.min&&value<=rule.max;
    return rule.values.includes(value);
  }
  // The settings object the server understands, or null when a value is out of range.
  function settings(profile,values){
    const out=profile.builtin?{exportFormat:profile.id}:{profile:profile.id};
    for(const key of active(profile,values)){
      const rule=profile.controls[key],value=values[key]??null;
      if(!valid(rule,value))return null;
      if(value!==null)out[key]=value;
    }
    if(out.loudnessTarget)out.loudnessPeak=-1;
    return out;
  }
  function valueText(key,value,en=false){
    if(value===null)return en?'As in the project':'프로젝트와 같게';
    if(VALUES[key]?.[value])return pick(VALUES[key][value],en);
    if(key==='outputFps'||key==='animFps')return value+' fps';
    if(key==='outputSize')return String(value).replace('x',' × ');
    if(key==='animWidth')return value+' px';
    if(key==='sampleRate')return value/1000+' kHz';
    if(key==='loudnessTarget')return value+' LUFS';
    if(/Kbps$/.test(key))return value+' kbps';
    return String(value);
  }
  let profiles=[...BUILTIN];
  const find=id=>profiles.find(p=>p.id===id)??null;
  // One line for lists: format name and the settings that differ from its defaults.
  function describe(value,en=false){
    const profile=find(value.profile??value.exportFormat);
    if(!profile)return value.profile??value.exportFormat;
    const extra=Object.entries(value).filter(([key,v])=>profile.controls[key]&&v!==profile.controls[key].default&&key!=='mode').map(([key,v])=>key==='crf'?'CRF '+v:key==='gop'?'GOP '+v:key==='quality'?(en?'quality ':'화질 ')+v:key==='preset'?v:key==='faststart'?(en?'no faststart':'faststart 끔'):valueText(key,v,en));
    if(value.mode==='twopass')extra.push(en?'two passes':'두 번 인코딩');
    return [en?profile.en:profile.ko,...extra].join(', ');
  }
  function keeps(profile,en=false){
    return [profile.bits?profile.bits+(en?'-bit':'비트'):'',profile.chroma??'',profile.group==='audio'||['.wav','.flac'].includes(profile.ext)?'':profile.alpha?(en?'transparency kept':'투명도 보존'):(en?'no transparency':'투명도 없음'),
      profile.encoder?profile.encoder+(profile.hardware?(en?' (hardware)':' (하드웨어)'):(en?' (software)':' (소프트웨어)')):''].filter(Boolean).join(' · ');
  }
  function use(list){profiles=[...BUILTIN,...list];return profiles;}
  const api={GROUPS,BUILTIN,active,defaults,valid,settings,describe,keeps,valueText,use,find,all:()=>profiles};
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze(api);return;}

  const F=window.CutStudioFeatures,ui=F.ui,node=ui.node;
  let host=null,loaded=null;
  // Ask once; try again only after a failure.
  api.load=()=>loaded??=host.json('/api/x/output-profiles').then(answer=>use(answer.profiles)).catch(error=>{loaded=null;throw error;});
  function control(key,rule,values,change){
    const en=host.locale()==='en-US',name=pick(WORDS[key],en)||key;
    if(rule.type==='bool'){
      const box=ui.input('checkbox',values[key]);box.addEventListener('change',()=>{values[key]=box.checked;change();});
      return ui.field(name,box,{inline:true});
    }
    if(rule.type==='int'){
      const input=ui.input('number',values[key]??'',{min:rule.min,max:rule.max,step:1});
      input.addEventListener('input',()=>{
        values[key]=input.value===''?null:Number(input.value);
        input.setAttribute('aria-invalid',String(!valid(rule,values[key])));change();
      });
      return ui.field(name+' · '+rule.min+'–'+rule.max,input);
    }
    const select=ui.select(rule.values.map((v,i)=>[String(i),valueText(key,v,en)]),String(rule.values.indexOf(values[key])));
    select.addEventListener('change',()=>{values[key]=rule.values[Number(select.value)];change(key==='mode'||key==='audioCodec');});
    return ui.field(name,select);
  }
  // Draws the settings of one format. `change(structure)` runs after every edit; structure
  // is true when other settings appear or disappear.
  api.form=(profile,values,change)=>{
    const box=node('div','output-settings');
    for(const key of active(profile,values))box.append(control(key,profile.controls[key],values,change));
    return box;
  };
  api.picker=(value,change)=>{
    const en=host.locale()==='en-US',select=node('select');
    for(const [group,names] of Object.entries(GROUPS)){
      const list=profiles.filter(p=>p.group===group);if(!list.length)continue;
      const box=node('optgroup');box.label=pick(names,en);
      for(const p of list){
        const option=node('option',null,(en?p.en:p.ko)+(p.unavailable?(en?' — not available':' — 쓸 수 없음'):''));
        option.value=p.id;option.disabled=Boolean(p.unavailable);option.title=p.unavailable??'';box.append(option);
      }
      select.append(box);
    }
    select.value=value;select.addEventListener('change',()=>change(select.value));
    return select;
  };
  window.CutStudioOutputProfiles=Object.freeze(api);
  F.register('output-profiles',value=>{
    host=value;
    ui.style('output-profiles',`
.output-settings{display:grid;grid-template-columns:repeat(auto-fill,minmax(190px,1fr));gap:9px;align-items:end}
.output-settings [aria-invalid=true]{border-color:#e08a78}`);
    // Names in the job list need the profile table; the list still works with IDs without it.
    void api.load().then(()=>window.CutStudioRenderJobs?.redraw(),()=>{});
  },90);
})();
