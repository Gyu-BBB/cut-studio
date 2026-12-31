/* Native ordinary timeline asset references; no media reads or project mutation. */
(function(root){
  'use strict';
  const fpsSet=[24,25,30,50,60],idOk=x=>typeof x==='string'&&/^[a-zA-Z0-9_-]{1,64}$/.test(x);
  const finiteFrame=(t,fps)=>{
    if(typeof t!=='number'||!Number.isFinite(t)||t<0)return null;
    const f=Math.round(t*fps);return Number.isSafeInteger(f)&&Math.abs(t*fps-f)<1e-5?f:null;
  };
  const timecode=(f,fps)=>{
    if(!Number.isSafeInteger(f)||f<0||!fpsSet.includes(fps))return '—';
    const s=Math.floor(f/fps);return [Math.floor(s/60),s%60,f%fps].map(x=>String(x).padStart(2,'0')).join(':');
  };
  const name=x=>typeof x==='string'?Array.from(x).slice(0,80).join(''):'';
  // The same rules as asset_references.py: every feature's data counts as a use, except free
  // text and the fields that only describe the bin.
  const PLAIN=new Set(['name','text','title','note','label','comment','description']);
  const BIN=/^(?:mediaBin|bin(?!Effects)[A-Z][A-Za-z0-9]*)$/;
  const SCALARS=new Set(['id','version','name','width','height','fps']);
  // Map of every asset ID to the set of root fields that name it.
  function references(p){
    const found=new Map(p.assets.map(a=>[a.id,new Set()]));
    const look=(value,field,about)=>{
      if(typeof value==='string')found.get(value)?.add(field);
      else if(Array.isArray(value))for(const item of value)look(item,field,about);
      else if(value&&typeof value==='object')for(const [key,item] of Object.entries(value)){
        if(!about)found.get(key)?.add(field);
        if(!PLAIN.has(key))look(item,field,about);
      }
    };
    for(const [field,value] of Object.entries(p))
      if(!SCALARS.has(field)&&field!=='assets'&&!BIN.test(field))look(value,field,field.startsWith('bin'));
    // A processed copy records the asset it was made from.
    for(let before=-1,now=0;now>before;){
      before=now;
      for(const a of p.assets)if(found.get(a.id).size){const {id,...rest}=a;look(rest,'assets',false);}
      now=[...found.values()].filter(v=>v.size).length;
    }
    return found;
  }
  // Sequences of the project other than the open one, which stays in the root fields.
  // sequences.js keeps the open sequence in the project itself and the others under `data`.
  function otherSequences(p){
    const list=Array.isArray(p?.sequences?.list)?p.sequences.list:[];
    return list.filter(s=>Array.isArray(s?.data?.tracks)&&Array.isArray(s.data.clips)).map(s=>({id:s.id,name:s.name,fps:s.data.fps,tracks:s.data.tracks,clips:s.data.clips}));
  }
  // Opens another sequence for a jump. False when that is not possible now.
  async function openSequence(id){
    const sequences=root.CutStudioSequences,host=root.CutStudioFeatures?.host;
    let done=false;
    if(typeof sequences?.open==='function')done=sequences.open(id)!==false;
    else if(typeof sequences?.activate==='function'&&typeof host?.adopt==='function'&&!host.saving&&!host.dragging&&!sequences.openProblem?.(host.project,id)){
      host.stop();host.adopt(()=>{done=sequences.activate(host.project,id);});
    }
    // The sequence tabs restore their own playhead right after a change, so a jump has to wait for that.
    if(done)await new Promise(ready=>setTimeout(ready));
    return done;
  }
  // Every use of every asset: the open sequence first, then the others with their `sequenceId`
  // and their own frame rate. Null when any reference cannot be trusted.
  function build(p,retime){
    const graph=buildSequence(p,retime);if(!graph)return null;
    for(const s of otherSequences(p)){
      const inner=idOk(s.id)?buildSequence({id:p.id,fps:s.fps??p.fps,assets:p.assets,tracks:s.tracks,clips:s.clips},retime):null;
      if(!inner)return null;
      for(const [id,rows] of inner.rows)graph.rows.get(id).push(...rows.map(r=>({...r,sequenceId:s.id,sequenceName:name(s.name),fps:inner.fps})));
    }
    return graph;
  }
  function buildSequence(p,retime){
    if(!p||!idOk(p.id)||!fpsSet.includes(p.fps)||!Array.isArray(p.assets)||p.assets.length>500||
       !Array.isArray(p.tracks)||p.tracks.length>16||!Array.isArray(p.clips)||p.clips.length>180||typeof retime?.sourceFrames!=='function')return null;
    const fps=p.fps,limit=1800*fps,tracks=new Map(),assets=new Map(),rows=new Map(),seen=new Set();
    for(const [i,t] of p.tracks.entries()){
      if(!t||!idOk(t.id)||tracks.has(t.id)||!['visual','audio'].includes(t.type))return null;
      tracks.set(t.id,{order:i,name:name(t.name),type:t.type});
    }
    for(const a of p.assets){
      if(!a||!idOk(a.id)||assets.has(a.id)||!['image','video','audio'].includes(a.type))return null;
      assets.set(a.id,a);rows.set(a.id,[]);
    }
    for(const c of p.clips){
      if(!c||!idOk(c.id)||seen.has(c.id)||!tracks.has(c.trackId)||!['text','image','video','audio'].includes(c.kind))return null;
      seen.add(c.id);
      const t=tracks.get(c.trackId);
      if((t.type==='audio')!==(c.kind==='audio'))return null;
      if(c.kind==='text'||c.sequenceId)continue;
      const a=assets.get(c.assetId);
      if(!a||(a.type!==c.kind&&!(c.kind==='audio'&&a.type==='video'&&a.hasAudio===true&&c.audioFromVideo===true)))return null;
      const start=finiteFrame(c.start,fps),duration=finiteFrame(c.duration,fps);
      if(start===null||duration===null||duration<1||start+duration>limit)return null;
      let sourceMode='still',sourceStart=null,sourceEnd=null;
      if(c.kind!=='image'){
        const src=finiteFrame(c.sourceIn,fps);
        if(src===null||typeof a.duration!=='number'||!Number.isFinite(a.duration)||a.duration<=0)return null;
        const end=Math.max(1,Math.floor(a.duration*fps+1e-6));if(!Number.isSafeInteger(end)||src>=end)return null;
        sourceStart=src;
        if([c.freezeAt!=null,c.reverseVideo===true,!!c.speedCurve].filter(Boolean).length>1)return null;
        if((c.freezeAt!=null||c.reverseVideo||c.speedCurve)&&(c.ratePercent??100)!==100)return null;
        if(c.freezeAt!=null){sourceMode='freeze';sourceStart=finiteFrame(c.freezeAt,fps);sourceEnd=sourceStart===null?null:sourceStart+1;}
        else if(c.reverseVideo===true){sourceMode='reverse';sourceEnd=src+duration;}
        else if(c.speedCurve){
          if(typeof c.speedCurve!=='string'||!/^linear-(?:150-50|50-150|custom-[1-9][0-9]{1,2})$/.test(c.speedCurve))return null;
          const custom=/^linear-custom-([0-9]+)$/.exec(c.speedCurve);
          if(custom&&(Number(custom[1])<25||Number(custom[1])>175||Number(custom[1])===100))return null;
          sourceMode='curve';sourceEnd=src+duration; // declared source window, not per-frame decode claim
        }else{
          const rate=c.ratePercent??100;if(![50,75,100,125,150,200].includes(rate))return null;
          sourceMode=rate===100?'range':'rate';sourceEnd=src+retime.sourceFrames(duration,rate);
        }
        if(sourceStart===null||!Number.isSafeInteger(sourceEnd)||sourceStart<0||sourceStart>=sourceEnd||sourceEnd>end)return null;
      }
      rows.get(c.assetId).push({assetId:c.assetId,clipId:c.id,trackId:c.trackId,trackName:t.name,trackOrder:t.order,kind:c.kind,
        start,end:start+duration,sourceMode,sourceStart,sourceEnd});
    }
    for(const list of rows.values())list.sort((a,b)=>a.start-b.start||a.trackOrder-b.trackOrder||(a.clipId<b.clipId?-1:a.clipId>b.clipId?1:0));
    return {projectId:p.id,fps,rows};
  }
  // Match the authored In mark (sequence-rate ticks), not a decoded frame.
  // Restrict ordinary forward 1× video/audio occurrences; no retime guessing.
  function matchSourceIn(p,retime,assetId,sourceFrame){
    if(p?.version!==1||Object.hasOwn(p,'nestedTimeline')||Object.hasOwn(p,'clipGroups')||
       !Number.isSafeInteger(sourceFrame)||sourceFrame<0)return null;
    const g=build(p,retime);if(!g)return null;
    const asset=p.assets.find(a=>a.id===assetId);
    if(!asset||!['video','audio'].includes(asset.type)||!Number.isFinite(asset.duration)||
       sourceFrame>=Math.floor(asset.duration*p.fps+1e-6))return null;
    const special=['avLinkId','avPeerId','avOriginId','audioDetached','audioFromVideo','reverseAudio','transition','audioCrossfade','angleGroup','multicamGroup','linkedSource'];
    const byClip=new Map(p.clips.map(c=>[c.id,c]));
    const byTrack=new Map(p.tracks.map(t=>[t.id,t]));
    const rows=g.rows.get(assetId).filter(r=>!r.sequenceId&&r.kind===asset.type&&r.sourceMode==='range'&&
      r.sourceStart<=sourceFrame&&sourceFrame<r.sourceEnd&&
      !special.some(k=>Object.hasOwn(byClip.get(r.clipId),k))&&
      !['role','psdRaster'].some(k=>Object.hasOwn(byTrack.get(r.trackId),k)))
      .map(r=>({...r,timelineFrame:r.start+sourceFrame-r.sourceStart}));
    return {projectId:p.id,fps:p.fps,assetId,sourceFrame,rows};
  }
  function resolveSourceIn(p,retime,old,clipId){
    if(!old||old.projectId!==p?.id)return null;
    const latest=matchSourceIn(p,retime,old.assetId,old.sourceFrame);
    // The whole option list must still match; never silently change an
    // ambiguous selection to another occurrence.
    if(!latest||JSON.stringify(latest)!==JSON.stringify(old))return null;
    return latest.rows.find(r=>r.clipId===clipId)??null;
  }
  function resolve(graph,projectId,assetId,row){
    if(!graph||graph.projectId!==projectId||!row||row.assetId!==assetId)return null;
    const candidate=graph.rows.get(assetId)?.find(x=>x.clipId===row.clipId);
    return candidate&&Object.keys(candidate).every(k=>candidate[k]===row[k])?candidate:null;
  }
  const labels={ko:{uses:'사용 {0}회',invalid:'사용 횟수 확인 불가',title:'소스 사용 위치',close:'닫기',empty:'타임라인에 사용하지 않은 소스예요.',bad:'현재 프로젝트의 사용 위치를 확인할 수 없어요.',stale:'사용 위치가 변경됐어요. 다시 선택하세요.',track:'트랙',clip:'클립 ID',timeline:'타임라인',source:'원본 범위 (시퀀스 프레임 기준)',elsewhere:'타임라인 밖에서도 사용',fields:{clips:'클립의 효과·연결 정보',sequences:'다른 시퀀스',subclips:'서브클립',binEffects:'소스 효과',trackEffects:'트랙 효과',masterEffects:'마스터 효과',assets:'가공한 사본의 원본',other:'기능 데이터'},still:'정지 이미지',freeze:'정지 프레임',reverse:'역재생',curve:'선언된 속도 곡선 범위',rate:'배속',end:'끝 제외',go:'이 위치로 이동',sequence:'시퀀스',noSequence:'이 시퀀스를 열지 못했어요.',visual:'영상',audio:'오디오',image:'이미지'},
    en:{uses:'Used {0} times',invalid:'Usage unavailable',title:'Source usage instances',close:'Close',empty:'This source is not used on the timeline.',bad:'Could not determine source usage in the current project.',stale:'The usage instance changed. Select again.',track:'Track',clip:'Clip ID',timeline:'Timeline',source:'Source range (sequence-frame clock)',elsewhere:'Also used outside the timeline',fields:{clips:'clip effects or links',sequences:'another sequence',subclips:'subclips',binEffects:'source effects',trackEffects:'track effects',masterEffects:'master effects',assets:'source of a processed copy',other:'feature data'},still:'Still image',freeze:'Frozen frame',reverse:'Reverse',curve:'Declared speed-curve range',rate:'Retime',end:'end excluded',go:'Go to instance',sequence:'Sequence',noSequence:'Could not open this sequence.',visual:'Video',audio:'Audio',image:'Image'}};
  function mount({getProject,go,retime,locale}){
    const words=()=>labels[locale()==='en-US'?'en':'ko'];
    const countText=n=>n===null?words().invalid:words().uses.replace('{0}',n);
    const el=(tag,parent,cls,txt)=>{const n=document.createElement(tag);if(cls)n.className=cls;if(txt!==undefined)n.textContent=txt;if(parent)parent.append(n);return n;};
    const dialog=el('dialog',document.body,'asset-usage-dialog');dialog.id='asset-usage-dialog';dialog.setAttribute('aria-labelledby','asset-usage-heading');
    const head=el('header',dialog,'modal-head'),title=el('h2',head);title.id='asset-usage-heading';
    const close=el('button',head,null,'×');close.type='button';
    const body=el('div',dialog,'asset-usage-body'),label=el('p',body,'asset-usage-count');label.setAttribute('aria-live','polite');
    const list=el('ol',body,'asset-usage-list'),elsewhere=el('p',body,'asset-usage-elsewhere'),status=el('p',body,'asset-usage-status');status.setAttribute('role','status');
    let owner=null,assetId=null,signature=null,jumped=false;
    const current=()=>build(getProject(),retime);
    function refresh(graph=current()){
      if(!dialog.open)return;
      const p=getProject(),asset=Array.isArray(p.assets)?p.assets.find(a=>a.id===assetId):null,t=words();
      if(p.id!==owner||!asset){dialog.close();return;}
      title.textContent=t.title+' · '+name(asset.name);close.setAttribute('aria-label',t.close);close.title=t.close;
      const rows=graph?.rows.get(assetId);
      // Listed clips name the asset themselves; anything else is named in words.
      const fields=[...references({...p,clips:p.clips.map(({assetId:_,...rest})=>rest)}).get(assetId)].filter(f=>f!=='clipGroups');
      const named=[...new Set(fields.map(f=>t.fields[f]??t.fields.other))];
      const next=JSON.stringify([locale(),graph?.fps,rows??null,named]);
      label.textContent=countText(rows?.length??null);
      if(signature===next)return;signature=next;
      const focused=document.activeElement?.dataset?.usageClipId;list.replaceChildren();
      elsewhere.textContent=named.length?t.elsewhere+': '+named.join(', '):'';
      if(!rows||!rows.length)status.textContent=rows?t.empty:t.bad;else status.textContent='';
      for(const row of rows||[]){
        const li=el('li',list,'asset-usage-row'),k=row.kind==='video'?t.visual:t[row.kind],fps=row.fps??graph.fps;
        if(row.sequenceId)el('span',li,null,t.sequence+': '+row.sequenceName);
        el('strong',li,null,t.track+' '+(row.trackOrder+1)+' · '+row.trackName+' · '+k);
        el('span',li,'asset-usage-clip-id',t.clip+': '+row.clipId);
        el('span',li,null,t.timeline+': '+timecode(row.start,fps)+' – '+timecode(row.end,fps)+' ('+t.end+') · '+row.start+'f');
        const range=row.sourceMode==='still'?t.still:row.sourceMode==='freeze'?t.freeze+' '+timecode(row.sourceStart,fps):
          timecode(row.sourceStart,fps)+' – '+timecode(row.sourceEnd,fps)+' ('+t.end+')'+(['range','still'].includes(row.sourceMode)?'':' · '+t[row.sourceMode]);
        el('span',li,null,t.source+': '+range);
        const b=el('button',li,null,t.go);b.type='button';b.dataset.usageClipId=row.clipId;
        b.setAttribute('aria-label',t.go+' · '+row.trackName+' · '+timecode(row.start,fps)+' · '+row.clipId);
        b.addEventListener('click',async()=>{
          const latest=current(),resolved=resolve(latest,owner,assetId,row);
          if(!resolved||latest.fps!==graph.fps){signature=null;refresh(latest);status.textContent=words().stale;return;}
          if(resolved.sequenceId){
            // Opening another sequence replaces the open timeline, so the clip is looked up again there.
            const target=owner;
            if(!await openSequence(resolved.sequenceId)||getProject().id!==target||
               !getProject().clips.some(c=>c.id===resolved.clipId&&c.trackId===resolved.trackId)){status.textContent=words().noSequence;return;}
          }
          jumped=true;dialog.close();go(resolved,fps);
        });
        if(focused===row.clipId)b.focus();
      }
      if(focused&&!rows?.some(row=>row.clipId===focused))close.focus();
    }
    function button(asset,graph){
      const n=graph?.rows.get(asset.id)?.length??null,b=el('button',null,'asset-usage-open',countText(n));b.type='button';b.setAttribute('aria-haspopup','dialog');b.dataset.usageAssetId=asset.id;
      b.setAttribute('aria-label',words().title+' · '+name(asset.name)+' · '+countText(n));
      b.addEventListener('click',()=>{
        if(dialog.open)return;const p=getProject();if(!p.assets.some(a=>a.id===asset.id))return;
        owner=p.id;assetId=asset.id;signature=null;jumped=false;title.textContent=words().title+' · '+name(asset.name);close.setAttribute('aria-label',words().close);dialog.showModal();refresh();
      });
      return b;
    }
    close.addEventListener('click',()=>dialog.close());
    dialog.addEventListener('close',()=>{
      if(dialog.open)return;
      if(!jumped&&getProject().id===owner){
        const button=[...document.querySelectorAll('.asset-usage-open')].find(b=>b.dataset.usageAssetId===assetId);
        button?.focus({preventScroll:true});
      }
      owner=assetId=signature=null;jumped=false;list.replaceChildren();status.textContent='';
    });
    window.addEventListener('cutstudio:language',()=>refresh());
    return {build:current,button,refresh};
  }
  const api={build,references,PLAIN,BIN,SCALARS,resolve,timecode,mount,matchSourceIn,resolveSourceIn,openSequence};
  if(typeof module==='object'&&module.exports)module.exports=api;
  if(root)root.CutStudioAssetUsage=api;
})(typeof window==='object'?window:null);
