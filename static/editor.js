(() => {
  'use strict';
  const {tr, error: translateError, locale} = window.CutStudioLocale;
  // Feature modules plug in through this registry; the fallback keeps the editor usable without them.
  const features=window.CutStudioFeatures??{emit(){},filter:(name,value)=>value,key:()=>false,commands:()=>[],isEnabled:()=>false,run:()=>false,start(){},rootFields:new Set()};
  const $ = id => document.getElementById(id);
  const el = (tag, className, text) => { const n = document.createElement(tag); if (className) n.className = className; if (text != null) n.textContent = text; return n; };
  const uid = () => crypto.randomUUID();
  const limit = (n, a, b) => Math.min(b, Math.max(a, n));
  const clone = obj => JSON.parse(JSON.stringify(obj));
  const HEADER = 176; const UPPER_TIME = 1800;
  const defaultTracks = () => [{id:'a1',name:tr('오디오')+' 1',type:'audio',muted:false},{id:'v1',name:tr('영상')+' 1',type:'visual',muted:false},{id:'v2',name:tr('그래픽')+' 1',type:'visual',muted:false}];
  const createProject = (name=tr('새 프로젝트'), width=1920, height=1080, fps=30) => ({version:1,id:uid(),name,width,height,fps,assets:[],tracks:defaultTracks(),clips:[]});
  const baseClip = () => ({x:.5,y:.5,endX:null,endY:null,scale:1,rotation:0,opacity:1,brightness:0,volume:1,start:0,duration:5,sourceIn:0});
  let project = createProject(), playhead = 0, zoom = 64, selected = null, activeTrack = null;
  const dirtyGuard=window.CutStudioDirtyGuard;
  let past = [], future = [], dirty = dirtyGuard.initial, playing = false, clockStart = 0, clockOffset = 0, lastRender = 0, exporting = false, importing = false;
  let transportRate=1, transportFrame=0;
  const REVERSE_PREVIEW_FPS=24;
  let drag = null, marker = null, suppressClick = false, timelineScrubbing = false;
  let snapEnabled=true;
  try{snapEnabled=localStorage.getItem('cutStudioTimelineSnap')!=='0';}catch{}
  const recoveryWriter=uid().replaceAll('-','');
  let draftTimer=null, draftQueue=Promise.resolve(), revision=0, capturedRevision=-1, saving=false;
  let groupSaveRevision=null, subclipSaveRevision=null, projectGeneration=0;
  function changed(event='edit') {
    dirty=dirtyGuard.transition(dirty,event).dirty;revision++;
    const delay=draftDelay();
    if(draftTimer===null&&delay!==null)draftTimer=setTimeout(flushDraft,delay);
  }
  // The autosave policy may change the delay, or return null to keep no recovery copies.
  function draftDelay(){return features.filter('draftDelay',1800);}
  function flushDraft(){
    if(draftTimer!==null){clearTimeout(draftTimer);draftTimer=null;}
    if(!dirty||capturedRevision===revision||draftDelay()===null)return;
    // During a drag the project holds an edit that is not finished.
    if(drag){draftTimer=setTimeout(flushDraft,400);return;}
    const rev=revision, p=clone(project);
    capturedRevision=rev;features.emit('draft',{state:'saving',id:p.id});
    draftQueue=draftQueue.then(()=>json('/api/recovery',{writer:recoveryWriter,project:p})).then(()=>features.emit('draft',{state:'saved',id:p.id})).catch(e=>{
      if(project.id===p.id&&dirty&&capturedRevision===rev){
        capturedRevision=-1;
        notify('자동 저장 사본을 남기지 못했어요. {0}',true,translateError(e.message));
      }
      features.emit('draft',{state:'failed',id:p.id,message:e.message});
    });
  }
  function discardOwnDraft(id,rev){
    draftQueue=draftQueue.then(()=>{
      if(project.id!==id||revision!==rev||dirty)return;
      return json('/api/recovery/discard',{id:recoveryWriter+'-'+id});
    }).catch(()=>{});
  }
  let preview = $('viewer-canvas'), context = preview.getContext('2d',{alpha:false});
  let mediaByClip = new Map(), failed = new Set(), audioContext = null;
  let curveAudition=null,curveAuditionRequest=null,curveAuditionNode=null;
  const audioMeter=window.CutStudioAudioMeter?.mount(document.querySelector('.viewer-panel'),updateTrackMix);
  const titleFonts=['Apple SD Gothic Neo','AppleGothic','AppleMyungjo','Arial','Georgia','Times New Roman'];
  let availableTitleFonts=[titleFonts[0]];
  const mountInspector = () => window.CutStudioInspector?.mount($('inspector'),{updateClip,removeClip,duplicateClip,rippleDelete,dissolveOverlap,openPolygon,trackMask,importLut,openLutLibrary,titleFonts:availableTitleFonts});
  let inspector = mountInspector();
  let statusMessage = ['로컬 프로젝트', false, []], exportMessage = ['', []];
  function notify(message, error=false, ...args) {
    statusMessage = [message,error,args];
    refreshMessages();
  }
  function setExportStatus(message,...args) {
    exportMessage = [message,args];
    refreshMessages();
  }
  function refreshMessages(){
    const [key, isError, args] = statusMessage;
    const n = $('project-status'), ex = $('export-status');
    if (n) {
      n.textContent = args.length ? tr(key,...args.map(arg => typeof arg === 'function' ? arg() : arg)) : translateError(key);
      n.dataset.state = isError ? 'error' : 'normal';
    }
    if (ex) ex.textContent = exportMessage[1].length ? tr(exportMessage[0],...exportMessage[1]) : translateError(exportMessage[0]);
  }
  function button(id, fn) { $(id)?.addEventListener('click',fn); }
  function alertError(e){ notify(e?.message || String(e),true); }
  async function api(path, body, headers) {
    const p = body===undefined ? {} : {method:'POST',headers:{'X-Cut-Studio':'local',...headers},body};
    const r = await fetch(path,p);
    const data = await r.json().catch(()=>({}));
    if(!r.ok){
      const error=new Error(data.error || '요청을 마치지 못했어요.');
      if(path==='/api/mask-track')error.trackingFailure=data.trackingFailure;
      if(path==='/api/assets/fixed-vst3-parameter-gain-extended'){error.code=data.code;error.retention=data.retention;}
      throw error;
    }
    return data;
  }
  const json = (path, obj) => api(path, JSON.stringify(obj), {'Content-Type':'application/json'});
  const anim = () => {
    const refs=window.CutStudioTrackMatte.sourceRefs(project);
    return Math.max(0,...project.clips.filter(c=>!refs.has(c.trackId)).map(c=>c.start+c.duration));
  };
  const timecode = t => { const f = Math.max(0,Math.round(t*project.fps)); const s = Math.floor(f/project.fps); return [Math.floor(s/60),s%60,f%project.fps].map(x=>String(x).padStart(2,'0')).join(':'); };
  const shortTime = t => {const s = Math.floor(t);return String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0');};
  const frameCount = n => Math.floor(Number(n)*project.fps+.5+1e-8);
  const frame = n => frameCount(n)/project.fps;
  const availableFrames = a => Math.max(1,Math.floor(a.duration*project.fps+1e-6));
  const sourceOf = c => project.assets.find(a=>a.id===c.assetId);
  const matchTrack = (t,k) => t && (t.type==='audio')===(k==='audio');
  function defaultFor(k){
    const fits=t=>!t.locked&&matchTrack(t,k)&&(k==='text'||t.role!=='caption');
    const automatic=project.tracks.find(t=>t.id===activeTrack&&fits(t))??project.tracks.find(fits);
    return features.filter('insertTarget',automatic,k);
  }
  const insertProblem=k=>features.filter('insertProblem','영상·이미지와 오디오는 각각 맞는 트랙에 놓으세요.',k);
  const trackLocked=id=>project.tracks.some(t=>t.id===id&&t.locked);
  const groups=window.CutStudioClipGroups;
  // A member opened for single editing counts as an ordinary clip until the selection changes.
  const openedMember=()=>features.filter('openedMember',null);
  const groupOf=c=>c&&openedMember()!==c.id&&groups?.groupOf(project,c.id);
  const groupNotice=()=>locale()==='en-US'?'Grouped clips cannot be changed on their own. Double-click one to edit only that clip, or ungroup them.':'그룹으로 묶인 클립은 따로 바꿀 수 없어요. 두 번 클릭해 하나만 편집하거나 그룹을 해제하세요.';

  function clipLocked(c){
    if(groupOf(c)){notify(groupNotice(),true);return true;}
    if(!c||!trackLocked(c.trackId))return false;
    notify('잠긴 트랙의 클립은 편집할 수 없어요.',true);return true;
  }
  // Match the native exact PSD name contract (printable Unicode,
  // ordinary internal spaces only, already trimmed, <=80 UTF-16 units).
  const nestedPsdNameOK=value=>typeof value==='string'&&value.length>0&&value.length<=80&&value.trim()===value&&
    [...value].every(ch=>ch===' '||!/[\p{C}\p{Z}]/u.test(ch));
  const nestedPsdTrack=t=>Array.isArray(t?.psdRaster?.folderPath);
  function positionedPsdBase(t){
    const origins=project.tracks.filter(x=>[0,255].includes(x?.psdRaster?.positionedMaskDefault));
    if(origins.length!==1)return false;
    const origin=origins[0].id;
    const refs=project.clips.filter(c=>c.trackMatte?.track===origin),masks=project.clips.filter(c=>c.trackId===origin);
    if(refs.length!==1||masks.length!==1)return false;
    const [base]=refs,[mask]=masks;
    return t.id===base.trackId&&t.id!==origin&&base.kind==='image'&&mask.kind==='image'&&
      base.trackMatte.mode==='alpha'&&!mask.trackMatte&&base.assetId!==mask.assetId&&
      project.clips.filter(c=>c.trackId===t.id).length===1;
  }
  const exactPsdTrackName=t=>nestedPsdTrack(t)||t?.psdRaster?.ordinaryExact===true||positionedPsdBase(t);
  function nestedTrackSwapOK(tracks,i,j){
    if(i<0||j<0||i>=tracks.length||j>=tracks.length||i===j)return false;
    if(!tracks.some(nestedPsdTrack))return true;
    const candidate=[...tracks];[candidate[i],candidate[j]]=[candidate[j],candidate[i]];
    return nestedTrackLayoutOK(candidate);
  }
  function nestedTrackLayoutOK(candidate){
    // Same hierarchy rule as psd_folder_spec.validate_nested_tracks:
    // exact node identity/parent/name/state and no disjoint reopening.
    const nodes=new Map(),closed=new Set();let current=[];
    for(const track of candidate){
      const origin=track.psdRaster;
      if(origin&&!nestedPsdTrack(track))return false;
      const path=origin?.folderPath??[];
      if(path.length>2)return false;
      const ids=path.map(n=>n.id);
      if(new Set(ids).size!==ids.length)return false;
      let common=0;
      while(common<Math.min(current.length,ids.length)&&current[common]===ids[common])common++;
      for(const id of current.slice(common))closed.add(id);
      for(let k=0;k<path.length;k++){
        const node=path[k],value=JSON.stringify([ids.slice(0,k),node.name,node.closed]);
        if(closed.has(node.id)||(nodes.has(node.id)&&nodes.get(node.id)!==value))return false;
        nodes.set(node.id,value);
      }
      current=ids;
    }
    return nodes.size<=4;
  }
  // A folder move permutes whole sibling blocks in the exact nested PSD
  // raster profile. It never moves the mandatory loose base or modifies
  // folderPath, source clips, asset references, or unrelated tracks.
  function nestedFolderMovePlan(project,folderId,direction){
    if(!project||typeof project!=='object'||project.stillWorkingColor||project.trackAdjustment||project.trackColorAdjustment||
      !Number.isInteger(project.width)||!Number.isInteger(project.height)||project.width<1||project.height<1)return null;
    const allTracks=project.tracks,clips=project.clips;
    if(!Array.isArray(allTracks)||!Array.isArray(clips)||![-1,1].includes(direction)||
      allTracks.some(t=>!t||typeof t.id!=='string'||!t.id)||new Set(allTracks.map(t=>t.id)).size!==allTracks.length)return null;
    // The actual PSD importer appends layers to a project's empty tracks.
    // Leave those tracks in their exact slots; only the contiguous PSD block
    // can move. Reject other active/incompatible tracks, even outside it.
    const blockStart=allTracks.findIndex(nestedPsdTrack);
    if(blockStart<0)return null;
    let blockEnd=blockStart;while(blockEnd<allTracks.length&&nestedPsdTrack(allTracks[blockEnd]))blockEnd++;
    const tracks=allTracks.slice(blockStart,blockEnd);
    if(allTracks.some((t,i)=>(i<blockStart||i>=blockEnd)&&(t.psdRaster||clips.some(c=>c?.trackId===t.id))))return null;
    if(
      tracks.length<3||tracks.length>5||clips.length!==tracks.length||
      tracks.some(t=>!t||typeof t.id!=='string'||!t.id)||
      clips.some(c=>!c||typeof c.id!=='string'||!c.id)||
      new Set(tracks.map(t=>t.id)).size!==tracks.length||new Set(clips.map(c=>c.id)).size!==clips.length)return null;
    if(!tracks.every(t=>t.type==='visual'&&!t.role&&!t.muted&&nestedPsdTrack(t)&&nestedPsdNameOK(t.name)&&
      Object.keys(t.psdRaster).sort().join(',')==='bounds,folderPath'&&
      Array.isArray(t.psdRaster.bounds)&&t.psdRaster.bounds.length===4&&
      t.psdRaster.bounds.every(Number.isInteger)&&t.psdRaster.bounds[0]>=0&&t.psdRaster.bounds[1]>=0&&
      t.psdRaster.bounds[2]>0&&t.psdRaster.bounds[3]>0&&
      t.psdRaster.bounds[0]+t.psdRaster.bounds[2]<=project.width&&
      t.psdRaster.bounds[1]+t.psdRaster.bounds[3]<=project.height&&
      t.psdRaster.folderPath.every(n=>n&&Object.keys(n).sort().join(',')==='closed,id,name'&&
        typeof n.id==='string'&&/^[A-Za-z0-9_-]{1,64}$/.test(n.id)&&nestedPsdNameOK(n.name)&&typeof n.closed==='boolean')))return null;
    const paths=tracks.map(t=>t.psdRaster.folderPath.map(n=>n.id));
    if(paths[0].length||Math.max(...paths.map(p=>p.length))!==2||
      tracks[0].psdRaster.bounds.join(',')!==[0,0,project.width,project.height].join(',')||
      !nestedTrackLayoutOK(tracks))return null;
    // Mirror native.plan's neutral still metadata. This remains a topology
    // edit, not a source-pixel or selected-frame export validator.
    const neutral={scale:1,rotation:0,brightness:0,contrast:1,saturation:1,cropLeft:0,cropRight:0,cropTop:0,cropBottom:0,
      maskShape:'none',fadeIn:0,fadeOut:0,maskFeather:0,maskInvert:false,endX:null,endY:null};
    const unsupported=['effects','transition','motionKeys','transformKeys','maskCompound','maskKeys','maskSimilarity',
      'maskFrameEdits','frei0rStillInvert','frei0rVideoInvert','trackMatte','stabilization','layerShadow','layerOutline','layerGloss',
      'stampDocument','linkedSource','fillDocument','brushDocument','vectorDocument','regionDocument',
      'lutId','ratePercent','reverseVideo','speedCurve','frameInterpolation','maskPath','sourceIn'];
    const present=v=>Array.isArray(v)?v.length>0:v&&typeof v==='object'?Object.keys(v).length>0:!!v;
    const byTrack=new Map();
    for(const c of clips){
      if(c.kind!=='image'||!tracks.some(t=>t.id===c.trackId)||byTrack.has(c.trackId)||
         typeof c.assetId!=='string'||!c.assetId||!Number.isFinite(c.opacity)||c.opacity<=0||c.opacity>1||
         Math.abs(Math.round(c.opacity*255)/255-c.opacity)>1e-10||c.x!==.5||c.y!==.5||
         Object.entries(neutral).some(([k,v])=>Object.hasOwn(c,k)&&c[k]!==v)||
         unsupported.some(k=>present(c[k]))||(c.blendMode!=null&&c.blendMode!=='normal')||c.freezeAt!=null)return null;
      byTrack.set(c.trackId,c);
    }
    if(new Set(clips.map(c=>c.assetId)).size!==clips.length||byTrack.get(tracks[0].id)?.opacity!==1)return null;
    const first=paths.findIndex(p=>p.includes(folderId));
    if(first<1)return null;
    const depth=paths[first].indexOf(folderId),parent=paths[first].slice(0,depth);
    const sameParent=p=>p.length>=depth&&parent.every((id,i)=>p[i]===id);
    const sameFolder=p=>sameParent(p)&&p[depth]===folderId;
    let end=first+1;while(end<tracks.length&&sameFolder(paths[end]))end++;
    const adjacent=direction===1?end:first-1;
    if(adjacent<1||adjacent>=tracks.length||!sameParent(paths[adjacent]))return null;
    const sibling=paths[adjacent][depth];
    let left=adjacent,right=adjacent+1;
    if(sibling!==undefined){
      while(left>1&&sameParent(paths[left-1])&&paths[left-1][depth]===sibling)left--;
      while(right<tracks.length&&sameParent(paths[right])&&paths[right][depth]===sibling)right++;
    }
    if(direction===1&&left!==end||direction===-1&&right!==first)return null;
    const start=Math.min(first,left),stop=Math.max(end,right);
    // Do not put previously visible source detail behind an unknown opaque
    // raster; native exact PSD serialization rejects concealed source detail.
    if(tracks.slice(start,stop).some(t=>t.locked||byTrack.get(t.id).opacity<=0||byTrack.get(t.id).opacity>=1))return null;
    const reordered=direction===1?
      [...tracks.slice(0,first),...tracks.slice(left,right),...tracks.slice(first,end),...tracks.slice(right)]:
      [...tracks.slice(0,left),...tracks.slice(first,end),...tracks.slice(left,right),...tracks.slice(end)];
    return reordered.length===tracks.length&&reordered[0]===tracks[0]&&nestedTrackLayoutOK(reordered)?
      [...allTracks.slice(0,blockStart),...reordered,...allTracks.slice(blockEnd)]:null;
  }
  const layerDialog=$('layers-overlay');
  const layerSelection=new Set();
  const layerTracks=()=>project.tracks.filter(t=>t.type==='visual'&&t.role!=='caption');
  const layerSelected=()=>layerTracks().filter(t=>layerSelection.has(t.id));
  function layerStatus(message,...args){$('layers-status').textContent=message?tr(message,...args):'';}
  function renderLayerGroups(){
    if(!layerDialog.open)return;
    const list=$('layer-groups');
    const opened=new Set([...list.querySelectorAll('.layer-group')].filter(row=>row.querySelector('details')?.open).map(row=>row.dataset.layerGroup));
    list.replaceChildren();
    const shownFolders=new Set();
    for(const t of [...layerTracks()].reverse()){
      const row=el('li','layer-group');row.dataset.layerGroup=t.id;
      const entry=el('div','layer-entry');
      const check=el('input','layer-select');check.type='checkbox';check.checked=layerSelection.has(t.id);
      check.setAttribute('aria-label',tr('레이어 그룹 선택: {0}',t.name));
      check.addEventListener('change',()=>{if(check.checked)layerSelection.add(t.id);else layerSelection.delete(t.id);layerActions();});
      const name=el('input','layer-name');name.type='text';name.maxLength=80;name.value=t.name;name.disabled=!!t.locked;
      name.setAttribute('aria-label',tr('레이어 그룹 이름: {0}',t.name));
      name.addEventListener('change',()=>{
        const value=exactPsdTrackName(t)?name.value:name.value.trim();
        if(!value||value===t.name||(exactPsdTrackName(t)&&!nestedPsdNameOK(value))){name.value=t.name;return;}
        if(t.locked)return;
        mutate(()=>{t.name=value;},['레이어 그룹 이름 변경','Rename layer group']);layerStatus('레이어 그룹 이름을 바꿨어요.');
      });
      name.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();name.blur();}});
      const state=el('span','layer-state',[t.locked?tr('잠김'):tr('잠금 해제'),t.muted?tr('숨김'):tr('표시')].join(' · '));
      entry.append(check,name,state);
      if(t.psdRaster?.positionedMaskDefault!==undefined)entry.append(el('span','layer-state',
        (locale()==='en-US'?'PSD mask: ':'PSD 마스크: ')+t.psdRaster.bounds.join(' × ')+' · '+t.psdRaster.positionedMaskDefault));
      if(t.psdRaster?.ordinaryExact===true)entry.append(el('span','layer-state',t.psdRaster.bounds.join(' × ')));
      const path=t.psdRaster?.folderPath;
      if(Array.isArray(path)){
        entry.append(el('span','layer-state',path.map(f=>f.name).join(' / ')));
        for(const folder of path){
          if(shownFolders.has(folder.id))continue;
          shownFolders.add(folder.id);
          const input=el('input','layer-name');input.type='text';input.dataset.psdFolderName=folder.id;
          input.maxLength=80;input.value=folder.name;input.setAttribute('aria-label',tr('PSD 폴더 이름: {0}',folder.name));
          const members=layerTracks().filter(x=>x.psdRaster?.folderPath?.some(f=>f.id===folder.id));
          input.disabled=members.some(x=>x.locked);
          input.addEventListener('change',()=>{
            const value=input.value;
            if(value===folder.name||!nestedPsdNameOK(value)){input.value=folder.name;return;}
            if(members.some(x=>x.locked))return;
            mutate(()=>{for(const track of members)for(const f of track.psdRaster.folderPath)if(f.id===folder.id)f.name=value;},['PSD 폴더 이름 변경','Rename PSD folder']);
            layerStatus('PSD 폴더 이름을 바꿨어요.');
          });
          input.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();input.blur();}});
          entry.append(input);
          const actions=el('div','psd-folder-shifts');
          for(const [direction,message] of [[1,'PSD 폴더 위로: {0}'],[-1,'PSD 폴더 아래로: {0}']]){
            const button=el('button','psd-folder-shift',tr(direction===1?'위로':'아래로'));
            button.type='button';button.dataset.psdFolderMove=folder.id;button.dataset.direction=String(direction);
            const caption=tr(message,folder.name);button.setAttribute('aria-label',caption);button.title=caption;
            const snapshot=project,rev=revision,order=project.tracks.slice(),snapshotPlan=nestedFolderMovePlan(project,folder.id,direction);
            button.disabled=!snapshotPlan;
            button.addEventListener('click',()=>{
              if(button.disabled||!layerDialog.open||project!==snapshot||revision!==rev||
                project.tracks.length!==order.length||order.some((track,i)=>track!==project.tracks[i]))return;
              const next=nestedFolderMovePlan(project,folder.id,direction);
              if(!next||next.some((track,i)=>track!==snapshotPlan[i]))return;
              mutate(()=>{project.tracks=next;},['레이어 순서 변경','Reorder layers']);
              layerStatus('PSD 폴더 순서를 바꿨어요.');
            });
            actions.append(button);
          }
          entry.append(actions);
        }
      }
      const folder=t.psdRaster?.folder;
      if(folder){
        if(shownFolders.has(folder.id)){
          entry.append(el('span','layer-state',tr('PSD 폴더: {0}',folder.name)));
        }else{
          shownFolders.add(folder.id);
          const input=el('input','layer-name');input.type='text';input.dataset.psdFolderName=folder.id;
          input.maxLength=80;input.value=folder.name;input.setAttribute('aria-label',tr('PSD 폴더 이름: {0}',folder.name));
          const members=layerTracks().filter(x=>x.psdRaster?.folder?.id===folder.id);
          input.disabled=members.some(x=>x.locked);
          input.addEventListener('change',()=>{
            const value=input.value.trim();
            if(!value||value===folder.name||/\p{C}/u.test(value)){input.value=folder.name;return;}
            mutate(()=>{for(const track of members)track.psdRaster.folder.name=value;},['PSD 폴더 이름 변경','Rename PSD folder']);
            layerStatus('PSD 폴더 이름을 바꿨어요.');
          });
          input.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();input.blur();}});
          entry.append(input);
        }
      }
      const details=el('details','layer-children'), children=el('ul');
      const items=project.clips.filter(c=>c.trackId===t.id).sort((a,b)=>a.start-b.start);
      details.append(el('summary',null,tr('클립 {0}개',items.length)));
      details.open=opened.has(t.id);
      for(const c of items){
        const d=c.stampDocument;
        const source=d?.version===4?project.assets.find(a=>a.id===d.originalId):null;
        const item=el('li',null,(source?.name??label(c))+' · '+timecode(c.start));
        if(d?.version===4){
          const list=el('ul','retouch-layer-children'),line=el('li','retouch-layer-entry');
          line.dataset.retouchLayer=d.layer.id;line.dataset.retouchClip=c.id;
          const type=el('span',null,tr('리터칭 레이어'));
          const name=el('input','layer-name');name.type='text';name.maxLength=80;name.value=d.layer.name;name.disabled=!!t.locked;
          name.setAttribute('aria-label',tr('리터칭 레이어 이름'));
          name.addEventListener('change',()=>{
            const current=project.clips.find(x=>x.id===c.id&&x.stampDocument?.layer?.id===d.layer.id);
            const value=name.value.trim();
            if(!current||clipLocked(current))return;
            const doc=current.stampDocument;
            if(!value||value===doc.layer.name||/[\u0000-\u001f\u007f]/.test(value)){name.value=doc.layer.name;return;}
            mutate(()=>{current.stampDocument={...doc,layer:{...doc.layer,name:value}};},['리터칭 레이어 이름 변경','Rename retouch layer']);
          });
          name.addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();name.blur();}});
          const toggle=el('input');toggle.type='checkbox';toggle.className='retouch-layer-visible';toggle.checked=d.layer.visible;toggle.disabled=!!t.locked;
          toggle.setAttribute('aria-label',tr('리터칭 레이어 표시'));
          toggle.addEventListener('change',()=>setStampVisible(c.id,toggle.checked,d.layer.id));
          const edit=el('button',null,tr('리터칭 레이어 편집'));edit.type='button';edit.disabled=!!t.locked;
          edit.addEventListener('click',()=>{layerDialog.close();stampEditor?.open(c.id);});
          line.append(type,name,toggle,edit);list.append(line);item.append(list);
        }
        children.append(item);
      }
      details.append(children);row.append(entry,details);list.append(row);
    }
    layerActions();
  }
  function layerActions(){
    const tracks=layerSelected(), none=!tracks.length;
    $('layers-duplicate').disabled=none||tracks.some(t=>Array.isArray(t.psdRaster?.folderPath)||t.psdRaster?.ordinaryExact===true||t.psdRaster?.positionedMaskDefault!==undefined);$('layers-lock').disabled=none;$('layers-visibility').disabled=none;
    $('layers-lock').textContent=tr(!none&&tracks.every(t=>t.locked)?'선택 그룹 잠금 해제':'선택 그룹 잠금');
    $('layers-visibility').textContent=tr(!none&&tracks.every(t=>t.muted)?'선택 그룹 표시':'선택 그룹 숨기기');
  }
  button('open-layers',()=>{
    if(layerDialog.open)return;
    stop();layerSelection.clear();layerStatus('');layerDialog.showModal();renderLayerGroups();
  });
  button('layers-close',()=>layerDialog.close());
  button('layers-lock',()=>{
    const tracks=layerSelected();if(!tracks.length)return;
    const lock=!tracks.every(t=>t.locked);
    mutate(()=>{
      for(const t of tracks)t.locked=lock;
      if(lock&&tracks.some(t=>t.id===project.clips.find(c=>c.id===selected)?.trackId))selected=null;
    },['레이어 잠금 변경','Change layer lock']);
    layerStatus(lock?'선택 그룹을 잠갔어요.':'선택 그룹의 잠금을 풀었어요.');
  });
  button('layers-visibility',()=>{
    const tracks=layerSelected();if(!tracks.length)return;
    const hidden=!tracks.every(t=>t.muted);
    mutate(()=>{for(const t of tracks)t.muted=hidden;},['레이어 표시 변경','Change layer visibility']);
    layerStatus(hidden?'선택 그룹을 숨겼어요.':'선택 그룹을 표시했어요.');
  });
  button('layers-duplicate',()=>{
    const tracks=layerSelected();
    if(!tracks.length)return;
    if(tracks.some(t=>Array.isArray(t.psdRaster?.folderPath)||t.psdRaster?.ordinaryExact===true||t.psdRaster?.positionedMaskDefault!==undefined))return;
    if(tracks.some(t=>t.locked)){layerStatus('잠긴 레이어 그룹은 복제할 수 없어요.');return;}
    const trackIds=new Set(tracks.map(t=>t.id));
    const originals=project.clips.filter(c=>trackIds.has(c.trackId));
    const clipIds=new Set(originals.map(c=>c.id));
    if(project.tracks.length+tracks.length>16||project.clips.length+originals.length>180){
      layerStatus('트랙 또는 클립 개수 제한 때문에 복제하지 않았어요.');return;
    }
    if(originals.some(c=>c.avPeerId||c.audioDetached||c.transition&&!clipIds.has(c.transition.fromId))
       ||project.clips.some(c=>c.avOriginId&&clipIds.has(c.avOriginId))){
      layerStatus('분리 오디오 또는 연결된 편집이 있는 그룹은 복제할 수 없어요.');return;
    }
    const copies=new Map(tracks.map(t=>[t.id,{...t,id:uid(),name:t.name.slice(0,58)+' '+tr('(복제)')}]));
    const mapped=new Map(originals.map(c=>[c.id,uid()]));
    const clips=originals.map(c=>{
      const copy=clone(c);copy.id=mapped.get(c.id);copy.trackId=copies.get(c.trackId).id;
      if(copy.transition)copy.transition.fromId=mapped.get(copy.transition.fromId);
      return copy;
    });
    mutate(()=>{
      project.tracks=project.tracks.flatMap(t=>copies.has(t.id)?[t,copies.get(t.id)]:[t]);
      project.clips.push(...clips);
      layerSelection.clear();for(const t of copies.values())layerSelection.add(t.id);
    },['레이어 복제','Duplicate layers']);
    layerStatus('레이어 그룹 {0}개를 복제했어요.',copies.size);
  });
  function trackSettings(){
    stop();
    const d=$('tracks-overlay');
    renderTrackSettings();renderTrackLoudness();
    if(!d.open)d.showModal();
  }
  function renderTrackSettings(){
    const list=$('tracks-list');list.replaceChildren();
    const ordered=[...project.tracks].reverse();
    for(const track of ordered){
      const row=el('div','track-settings-row');row.dataset.trackSettings=track.id;
      const type=el('span',null,tr(track.type==='visual'?'영상':'오디오'));
      const name=el('input','track-rename');name.type='text';name.maxLength=80;name.value=track.name;name.setAttribute('aria-label',tr('트랙 이름')+' '+track.name);
      name.addEventListener('change',()=>{
        const n=exactPsdTrackName(track)?name.value:name.value.trim();
        if(!n||(exactPsdTrackName(track)&&!nestedPsdNameOK(n))){name.value=track.name;return;}
        if(n!==track.name)mutate(()=>{track.name=n;},['트랙 이름 변경','Rename track']);
      });
      name.addEventListener('keydown',e=>{if(e.key==='Enter')name.blur();});
      const lock=el('button','track-lock-setting',tr(track.locked?'트랙 잠금 해제':'트랙 잠금'));lock.type='button';lock.setAttribute('aria-pressed',String(!!track.locked));
      lock.addEventListener('click',()=>{
        mutate(()=>{track.locked=!track.locked;if(track.locked&&project.clips.find(c=>c.id===selected)?.trackId===track.id)selected=null;},['트랙 잠금 변경','Change track lock']);
        renderTrackSettings();list.querySelector('[data-track-settings="'+track.id+'"] .track-lock-setting')?.focus();
      });
      const peers=ordered.filter(t=>t.type===track.type), where=peers.indexOf(track);
      const shifts=el('div','track-shifts');
      for(const [delta,key,arrow] of [[-1,'트랙 위로','↑'],[1,'트랙 아래로','↓']]){
        const b=el('button',delta<0?'track-up':'track-down',arrow);b.type='button';b.title=tr(key);b.setAttribute('aria-label',tr(key)+' '+track.name);
        const candidate=peers[where+delta];
        b.disabled=track.locked||!candidate||!!candidate?.locked||
          !nestedTrackSwapOK(project.tracks,project.tracks.indexOf(track),project.tracks.indexOf(candidate));
        b.addEventListener('click',()=>{
          const other=peers[where+delta], i=project.tracks.indexOf(track), j=project.tracks.indexOf(other);
          if(!other||i<0||j<0||track.locked||other.locked||!nestedTrackSwapOK(project.tracks,i,j))return;
          mutate(()=>{[project.tracks[i],project.tracks[j]]=[project.tracks[j],project.tracks[i]];},['트랙 순서 변경','Reorder tracks']);
          renderTrackSettings();
        });
        shifts.append(b);
      }
      const sync=el('label','track-sync',tr('동기 이동')), toggle=el('input');
      toggle.type='checkbox';toggle.checked=!!track.syncRipple;toggle.className='track-sync-toggle';
      toggle.setAttribute('aria-label',tr('동기 이동')+' '+track.name);sync.prepend(toggle);
      toggle.addEventListener('change',()=>mutate(()=>{track.syncRipple=toggle.checked;},['트랙 동기 이동 변경','Change track sync']));
      row.append(type,name,lock,shifts,sync);list.append(row);
    }
  }
  function trackLoudnessButtons(){
    const available=$('measure-track-source').value&&!exporting;
    $('measure-track-full').disabled=!available;
    $('measure-track-range').disabled=!available||!rangeOk();
  }
  function renderTrackLoudness(){
    const select=$('measure-track-source'),sourceIds=new Set(project.assets.filter(a=>a.hasAudio).map(a=>a.id));
    const tracks=new Set(project.clips.filter(c=>['video','audio'].includes(c.kind)&&sourceIds.has(c.assetId)).map(c=>c.trackId));
    const keep=select.value;
    select.replaceChildren(new Option(tr('트랙 선택'),''),...project.tracks.filter(t=>tracks.has(t.id)).map(t=>new Option(t.name,t.id)));
    if(tracks.has(keep))select.value=keep;
    $('measure-track-label').textContent=tr('측정할 오디오 트랙');
    $('measure-track-full').textContent=tr('이 트랙 전체 음량 측정');
    $('measure-track-range').textContent=tr('이 트랙 구간 음량 측정');
    $('measure-track-note').textContent=tr('트랙 게인과 솔로·음소거가 반영된 마스터 리미터 전 스템이에요. 파일을 저장하지 않아요. 전체 30초까지 지원해요.');
    trackLoudnessButtons();
  }
  $('measure-track-source').addEventListener('change',trackLoudnessButtons);
  for(const [id,range] of [['measure-track-full',false],['measure-track-range',true]])button(id,()=>{
    const track=$('measure-track-source').value;
    if(!track||(range&&!rangeOk()))return;
    $('tracks-overlay').close();void exportProject(range,'wavTrackStems',false,track);
  });
  window.addEventListener('cutstudio:language',()=>{if($('tracks-overlay').open)renderTrackLoudness();});
  button('manage-tracks',trackSettings);button('tracks-close',()=>$('tracks-overlay').close());
  function label(c) {return c.kind==='text' ? c.text || tr('텍스트') : sourceOf(c)?.name || c.kind;}
  const retimed=c=>window.CutStudioRetime?.active(c);
  const retimeBlocked=()=>notify(window.CutStudioRetime.words().restricted,true);
  function normaliseClip(c) {
    const a = sourceOf(c), fps=project.fps, maxFrame=UPPER_TIME*fps;
    const start=limit(frameCount(Number(c.start)||0),0,maxFrame-1);
    const timed=a&&(c.kind==='audio'||c.kind==='video');
    const source=timed?limit(frameCount(Number(c.sourceIn)||0),0,availableFrames(a)-1):0;
    const maxLength=Math.min(maxFrame-start,timed?Math.floor((availableFrames(a)-source)*100/(c.ratePercent??100)):maxFrame-start);
    const length=limit(frameCount(Number(c.duration)||1/fps),1,maxLength);
    c.start=start/fps;c.sourceIn=source/fps;c.duration=length/fps;
    for(const k of ['fadeIn','fadeOut','audioFadeIn','audioFadeOut'])if(c[k]!=null)c[k]=Math.min(c[k],c.duration/2);
    return c;
  }
  function undoControls() {
    if($('undo')) $('undo').disabled=!past.length;
    if($('redo')) $('redo').disabled=!future.length;
    const available=project.clips.find(c=>c.id===selected&&!trackLocked(c.trackId)&&!groupOf(c));
    if($('split-clip')) $('split-clip').disabled=!available;
    if($('delete-clip')) $('delete-clip').disabled=!available;
    features.emit('history',{past,future});
  }
  function snapshot() { return clone({project,selected,activeTrack}); }
  // `label` is [Korean, English] and names the edit in the history panel.
  function remember(before=snapshot(),label=null) {
    past.push(Object.assign(before,{label,at:Date.now()})); if(past.length>60) past.shift();
    future=[]; changed(); updateTitle(); undoControls();
  }
  function updateTitle() {
    const n=$('project-name'); if(n && n.value!==project.name) n.value=project.name;
    document.title=(dirty?'● ':'')+project.name+' | '+tr('컷 스튜디오');
  }
  // An edit from elsewhere must not build on a drag that is still open.
  function endDrag(){if(drag)window.CutStudioDragUx.active?.cancel();}
  function mutateGrouped(step,allowGroupChange=false,label=null) {
    endDrag();const before=snapshot(),opened=allowGroupChange?null:openedMember();
    try{
      step();
      if(opened)groups.refresh(project);
      if(!groups?.valid(project)||!allowGroupChange&&!groups.preserved(before.project,project)&&!groups.onlyChanged(before.project,project,opened))
        throw new Error(groupNotice());
    }catch(e){
      ({project,selected,activeTrack}=before);
      releaseAll();renderAll();notify(e.message||groupNotice(),true);
      throw e;
    }
    remember(before,label);cleanupMedia();renderAll();return true;
  }
  function mutate(step,label=null) {
    endDrag();
    if(project.version===groups?.VERSION)return mutateGrouped(step,false,label);
    if(project.version===3){
      const before=snapshot();
      try{step();if(!subclipStateValid(project))throw Error(subclipText('참조 서브클립을 먼저 제거하세요.','Remove the referencing subclip first.'));}
      catch(e){({project,selected,activeTrack}=before);releaseAll();renderAll();notify(e.message,true);throw e;}
      remember(before,label);cleanupMedia();renderAll();return true;
    }
    remember(snapshot(),label); step(); cleanupMedia(); renderAll();
  }
  // For edits that may move, trim, copy or remove grouped clips: their group records follow in the
  // same undo step. Returns false when the project refused the edit and nothing was changed.
  function editClips(step,label=null) {
    if(project.version===1){mutate(step,label);return true;}
    try{return project.version===groups?.VERSION?mutateGrouped(()=>{step();groups.refresh(project);},true,label):mutate(step,label);}
    catch{return false;}
  }
  // A change that is not an edit, such as opening another sequence: no undo step and no unsaved mark.
  function adopt(step,{clip=selected,track=activeTrack}={}) {
    releaseAll();step();revision++;
    selected=project.clips.some(c=>c.id===clip)?clip:null;
    activeTrack=project.tracks.some(t=>t.id===track)?track:project.tracks.find(t=>t.type==='visual')?.id;
    renderAll();
  }
  function restore(state,event) {
    releaseAll();({project,selected,activeTrack}=clone(state));
    if(groupSaveRevision&&project.version===1&&!project.sequences){project.version=groups.VERSION;project.clipGroups=[];}
    if(subclipSaveRevision&&project.version===1){project.version=3;project.subclips=[];}
    changed(event);setTime(Math.min(playhead,anim()));renderAll();
  }
  const historyEntry=edit=>Object.assign(snapshot(),{label:edit.label??null,at:edit.at??null});
  function undo(){ endDrag();if(!past.length)return; stop();future.push(historyEntry(past.at(-1)));restore(past.pop(),'undo_applied');notify('실행 취소했어요.'); }
  function redo(){ endDrag();if(!future.length)return;stop();past.push(historyEntry(future.at(-1)));restore(future.pop(),'redo_applied');notify('다시 실행했어요.'); }
  // Moves to any kept point in one step. `index` is the number of kept edits that stay applied.
  function jumpHistory(index){
    if(!Number.isInteger(index)||index<0||index>past.length+future.length||index===past.length)return false;
    stop();
    const back=index<past.length,from=back?past:future,to=back?future:past;
    let state=snapshot();
    while(past.length!==index){
      const edit=from.pop();
      to.push({...state,label:edit.label??null,at:edit.at??null});state=edit;
    }
    restore(state,back?'undo_applied':'redo_applied');return true;
  }
  // Every clip that counts as selected: the clip itself, its group, or what a feature adds.
  const selectedIds=(id=selected)=>features.filter('selectedIds',groups?.selectedIds(project,id)??(id?[id]:[]),id);
  // A plain call selects just this clip. `keep` only moves the primary clip inside a multi-selection.
  function select(id, refresh=true, keep=false) {
    const begun=performance.now();
    if(!keep)features.emit('reselect',{id});
    selected=id; const c=project.clips.find(x=>x.id===id); if(c) activeTrack=c.trackId;
    for(const node of document.querySelectorAll('.tl-track')) node.classList.toggle('is-active',node.dataset.trackId===activeTrack);
    const selectedGroup=new Set(selectedIds(id));
    // Long timelines draw only the clips near the view, but a selected clip always has a node.
    if([...selectedGroup].some(chosen=>!clipNodes.has(chosen)))refreshClipWindow();
    for(const node of document.querySelectorAll('.tl-clip')){
      node.classList.toggle('is-selected',selectedGroup.has(node.dataset.clipId));
      node.setAttribute('aria-pressed',String(selectedGroup.has(node.dataset.clipId)));
      node.classList.toggle('is-av-partner',!!c?.avPeerId&&node.dataset.clipId===c.avPeerId);
    }
    for(const node of document.querySelectorAll('.tl-overview-clip'))node.classList.toggle('is-selected',selectedGroup.has(node.dataset.overviewClipId));
    if(refresh) renderInspector(); undoControls(); refreshZoomControls();
    features.emit('selection',{id:selected,clip:c??null});
    window.CutStudioTimelinePerformance?.painted('selection',begun);
  }
  function updateTrackMix(id,patch){
    const track=project.tracks.find(t=>t.id===id);if(!track||track.role==='caption')return;
    const db=patch.audioGainDb, solo=patch.audioSolo;
    if(typeof db==='number'&&Number.isFinite(db)){
      const gain=Number(limit(db,-36,12).toFixed(1));
      if(gain===(track.audioGainDb??0))return;
      mutate(()=>{if(gain)track.audioGainDb=gain;else delete track.audioGainDb;},['트랙 음량 변경','Change track volume']);
    }else if(typeof solo==='boolean'&&solo!==(track.audioSolo===true)){
      mutate(()=>{if(solo)track.audioSolo=true;else delete track.audioSolo;},['트랙 솔로 변경','Change track solo']);
    }
  }
  const avError={
    linked:'다른 편집을 하려면 먼저 영상·오디오 링크를 해제하세요.',
    locked:'영상·오디오 링크 중 잠긴 트랙이 있어요.',
    overlap:'옮기면 같은 트랙의 다른 클립과 겹쳐요.',
    window:'같은 원본·소스 In/Out의 영상과 오디오를 선택하세요.',
    outside:'영상·오디오 이동 범위가 시퀀스를 벗어나요.',
    track:'링크된 클립은 원래 트랙에서만 함께 이동할 수 있어요.'
  };
  const peerOf=c=>window.CutStudioAVLink?.pair(c,project.clips);
  const linkedError=(c,mate,at)=>window.CutStudioAVLink?.movement(c,mate,at,project.clips,project.tracks,project.fps,UPPER_TIME*project.fps);
  function detachAudio(id){
    const video=project.clips.find(x=>x.id===id), asset=video&&sourceOf(video);
    if(video?.kind!=='video'||video.audioDetached||!asset?.hasAudio||clipLocked(video))return;
    if(retimed(video)){retimeBlocked();return;}
    if(project.tracks.length>=16){notify('트랙은 16개까지 추가할 수 있어요.',true);return;}
    if(project.clips.length>=180){notify('클립은 최대 180개까지 사용할 수 있어요.',true);return;}
    const srcTrack=project.tracks.find(t=>t.id===video.trackId);
    if(!srcTrack)return;
    const track={id:uid(),name:tr('분리 오디오'),type:'audio',muted:!!srcTrack.muted};
    if(srcTrack.audioGainDb)track.audioGainDb=srcTrack.audioGainDb;
    if(srcTrack.audioSolo)track.audioSolo=true;
    const audio=normaliseClip({...baseClip(),id:uid(),assetId:video.assetId,kind:'audio',trackId:track.id,
      start:video.start,sourceIn:video.sourceIn,duration:video.duration,volume:video.volume,
      audioFadeIn:video.audioFadeIn??0,audioFadeOut:video.audioFadeOut??0,
      ...(video.audioFX?{audioFX:clone(video.audioFX)}:{}),audioFromVideo:true,avOriginId:video.id,avPeerId:video.id});
    stop();
    mutate(()=>{
      const firstVisual=project.tracks.findIndex(t=>t.type==='visual');
      project.tracks.splice(firstVisual<0?project.tracks.length:firstVisual,0,track);
      video.audioDetached=true;video.avPeerId=audio.id;
      project.clips.push(audio);selected=video.id;activeTrack=video.trackId;
    },['오디오 분리','Detach audio']);
    notify('같은 소스의 오디오를 새 트랙에 분리하고 영상을 링크했어요.');
  }
  function unlinkAV(clip){
    const mate=peerOf(clip);
    if(!mate)return;
    if(trackLocked(clip.trackId)||trackLocked(mate.trackId)){notify(avError.locked,true);return;}
    mutate(()=>{delete clip.avPeerId;delete mate.avPeerId;},['영상·오디오 링크 해제','Unlink video and audio']);
    notify('링크를 해제했어요. 두 클립을 따로 이동할 수 있어요.');
  }
  function relinkAV(video,audio){
    const api=window.CutStudioAVLink;
    const error=api?.prelink(video,audio,project.clips,project.tracks,project.fps,UPPER_TIME*project.fps);
    if(!api||error){notify(avError[error]||avError.window,true);return;}
    stop();
    mutate(()=>{
      audio.start=video.start;video.avPeerId=audio.id;audio.avPeerId=video.id;
      selected=video.id;activeTrack=video.trackId;
    },['영상·오디오 링크','Link video and audio']);
    notify('영상과 오디오를 다시 링크했어요.');
  }
  let audioExtracting=false;
  async function extractSourceAudio(c){
    const a=sourceOf(c), fps=project.fps, startFrame=Math.round(c.sourceIn*fps), frameCount=Math.round(c.duration*fps);
    if(audioExtracting||project.assets.length>=500||!a||c.kind!=='video'||c.speedCurve||c.reverseVideo||c.freezeAt!=null||
        (c.ratePercent??100)!==100||!['mov'].includes(a.sourceTechnical?.container)||
        Math.abs(c.sourceIn*fps-startFrame)>1e-6||Math.abs(c.duration*fps-frameCount)>1e-6)return;
    const target=project, generation=projectGeneration, rev=revision, clipId=c.id, folder=mediaBin?.currentFolder();
    const stillCurrent=()=>target===project&&generation===projectGeneration&&revision===rev&&selected===clipId&&project.assets.length<500&&mediaBin?.currentFolder()===folder;
    const request={assetId:a.id,fps,startFrame,frameCount};
    audioExtracting=true;let confirmedId=null;
    try{
      const plan=await json('/api/assets/extract-audio-plan',request);
      if(!stillCurrent()||plan.assetId!==a.id||plan.startSample!==startFrame*48000/fps||plan.sampleCount!==frameCount*48000/fps||!(/^[0-9a-f]{32}$/).test(plan.operationId))return;
      if(!window.confirm(approvedText('선택한 클립의 원본 오디오 구간을 PCM WAV로 디코딩해 별도로 등록할까요? 타임라인 효과는 적용되지 않으며 작업 중 프로젝트를 바꿔도 WAV 등록은 유지돼요. 복구 기능은 서버를 다시 실행하기 전까지만 사용할 수 있어요.',
                                     'Decode this selected clip source audio range to PCM WAV and register it independently? Timeline effects are not applied; registration remains even if the project changes. Recovery is available only until the server restarts.')))return;
      if(!stillCurrent())return;
      confirmedId=plan.operationId;
      const {asset}=await json('/api/assets/extract-audio',{...request,approve:true,digest:plan.digest,operationId:confirmedId});
      if(!stillCurrent()||asset?.id!==confirmedId||asset?.type!=='audio'||asset.nativeWavSamples!==plan.sampleCount||project.assets.some(a=>a.id===asset.id)){
        notify(approvedText('WAV를 목록에 추가하지 않았어요. 현재 실행에서만 등록 미디어 연결 > 추출한 WAV 복구를 사용하세요. 등록 ID: ','WAV not added to bin. Use Attach registered media > Recover extracted WAV before restarting the server. Registration ID: ')+confirmedId,true);return;
      }
      mutate(()=>{project.assets.push(asset);if(folder)mediaBin?.assignImported(project,folder,[asset]);},['클립 오디오 추출 추가','Add extracted audio']);
      notify(approvedText('원본 오디오 구간을 WAV로 미디어 목록에 추가했어요.','Source audio range added to media bin as WAV.'));
    }catch(e){if(confirmedId)notify(approvedText('같은 요청을 재시도하지 마세요. 현재 실행에서만 등록 미디어 연결 > 추출한 WAV 복구로 완료 여부를 확인하세요. 등록 ID: ','Do not retry. Check Attach registered media > Recover extracted WAV before restarting the server. Registration ID: ')+confirmedId,true);else alertError(e);}finally{audioExtracting=false;}
  }
  function renderAVLink(clip){
    const root=$('inspector');
    root.querySelector('#av-link-controls')?.remove();
    if(!clip||!(clip.kind==='video'&&sourceOf(clip)?.hasAudio)&&!clip.audioFromVideo)return;
    const box=el('section','ceiSection');box.id='av-link-controls';
    box.append(el('h3',null,tr('영상·오디오 링크')));
    const hint=(text)=>box.append(el('p','ceiHint',text));
    const action=(id,text,fn)=>{
      const b=el('button',null,tr(text));b.type='button';b.id=id;b.addEventListener('click',fn);box.append(b);return b;
    };
    if(clip.kind==='video'&&sourceOf(clip)?.sourceTechnical?.container==='mov') action('av-extract-wav',approvedText('원본 오디오 구간을 WAV로 등록','Extract source range to WAV'),()=>extractSourceAudio(clip));
    const mate=peerOf(clip);
    if(mate){
      hint(tr('함께 이동하는 클립: {0}',project.tracks.find(t=>t.id===mate.trackId)?.name||label(mate)));
      const b=action('av-unlink','링크 해제',()=>unlinkAV(clip));b.disabled=trackLocked(mate.trackId);
    }else if(clip.kind==='video'&&!clip.audioDetached){
      action('av-detach','오디오 분리 · 새 트랙',()=>detachAudio(clip.id));
    }else if(clip.kind==='video'){
      hint(tr('영상의 내장 오디오는 꺼져 있어요.'));
      const choose=el('select');choose.id='av-audio-choice';choose.setAttribute('aria-label',tr('같은 소스의 분리 오디오 선택'));
      const opt=el('option',null,tr('같은 소스의 분리 오디오 선택'));opt.value='';choose.append(opt);
      for(const audio of project.clips.filter(c=>!c.avPeerId&&window.CutStudioAVLink?.compatible(clip,c,project.fps))){
        const name=project.tracks.find(t=>t.id===audio.trackId)?.name||label(audio);
        const item=el('option',null,name+' · '+timecode(audio.start));item.value=audio.id;item.disabled=trackLocked(audio.trackId);choose.append(item);
      }
      box.append(choose);
      const b=action('av-relink','다시 링크하고 동기화',()=>relinkAV(clip,project.clips.find(c=>c.id===choose.value)));
      b.disabled=true;choose.addEventListener('change',()=>{b.disabled=!choose.value;});
    }else{
      hint(tr('오디오를 분리한 영상에 다시 링크해요.'));
      const video=project.clips.find(c=>c.id===clip.avOriginId);
      const b=action('av-relink','다시 링크하고 동기화',()=>relinkAV(video,clip));
      b.disabled=!video||!!video.avPeerId||trackLocked(video.trackId)||!window.CutStudioAVLink?.compatible(video,clip,project.fps);
    }
    const audio=$('inspector').querySelector('[data-clip-field=volume]')?.closest('.ceiSection');
    if(audio&&!audio.hidden)audio.before(box);else root.append(box);
  }
  const blockFrameMask=c=>c?.maskFrameEdits?.length||c?.maskSimilarity?.length||(c?.maskShape==='polygon'&&c.maskKeys?.length);
  const warnFrameMask=()=>notify('구간이나 마스크 모양을 변경하려면 프레임별 마스크 보정이나 마스크 추적을 먼저 지우세요.',true);
  const frei0rStrictRecord=c=>c?.frei0rVideoInvert&&typeof c.frei0rVideoInvert==='object'
    ?c.frei0rVideoInvert:c?.frei0rSeatbeltSourceSha256
    ?{enabled:c.frei0rVideoInvert===true,requiredSourceSha256:c.frei0rSeatbeltSourceSha256}:null;
  const frei0rVideoActive=c=>c?.frei0rVideoInvert===true||frei0rStrictRecord(c)?.enabled===true;
  function updateClip(id, patch) {
    const c=project.clips.find(x=>x.id===id); if(!c||clipLocked(c))return;
    // A feature may turn the change into keyframes, or refuse it with null.
    patch=features.filter('clipPatch',patch,c);if(!patch)return;
    const updated={...c,...patch};
    if((updated.frei0rStillInvert||frei0rVideoActive(updated))&&!plainFreiStill(updated,sourceOf(updated))){
      notify(locale()==='en-US'?'Turn off Frei0r before using another effect or a complex layer.':'다른 효과나 레이어 설정을 적용하기 전에 Frei0r 반전을 끄세요.',true);return;
    }
    if(c.frameInterpolation&&window.CutStudioRetime.interpolationConflict(updated)){
      notify(window.CutStudioRetime.words().halfMotionLimit,true);return;
    }
    const clearStepMask=c.maskSourceSpan&&Object.hasOwn(patch,'maskKeys')&&patch.maskKeys===null&&
      Object.keys(patch).every(k=>['maskKeys','maskSimilarity'].includes(k));
    if(c.maskSourceSpan&&!clearStepMask){
      const retime=window.CutStudioRetime,next={...c,...patch};
      if(Object.keys(patch).some(k=>k.startsWith('mask')||k==='assetId')||retime.curveConflict(next)||
         !retime.curveMaskFits(next,sourceOf(c),project.width,project.height,frameCount(c.duration))){
        notify(retime.words().trackedStepLocked,true);return;
      }
    }
    if(c.speedCurve){
      const retime=window.CutStudioRetime, next={...c,...patch};
      if(retime.curveConflict(next)||c.curveHold&&next.maskKeys?.length||c.maskKeys?.length&&Object.keys(patch).some(k=>k.startsWith('mask'))){
        notify(retime.words().curveConflict,true);return;
      }
      if(c.maskKeys?.length&&!retime.curveMaskFits(next,sourceOf(c),project.width,project.height,frameCount(c.duration))){
        notify(retime.words().curveLimit,true);return;
      }
    }
    const nextBlend=patch.blendMode??c.blendMode, nextTransition=Object.hasOwn(patch,'transition')?patch.transition:c.transition;
    if(nextBlend&&nextBlend!=='normal'&&nextTransition){notify('혼합 모드가 지정된 이미지와 전환을 함께 내보낼 수 없어요. 혼합을 보통으로 바꾸거나 전환을 제거하세요.',true);return;}
    if(blockFrameMask(c)&&['sourceIn','duration','maskShape'].some(k=>Object.hasOwn(patch,k))){warnFrameMask();return;}
    if(c.stabilization&&['sourceIn','duration','assetId','ratePercent','freezeAt'].some(k=>Object.hasOwn(patch,k))){preserveStabilization();return;}
    if(retimed(c)&&['duration','sourceIn'].some(k=>Object.hasOwn(patch,k))){retimeBlocked();return;}
    if(c.avPeerId&&['start','duration','sourceIn','trackId'].some(k=>Object.hasOwn(patch,k))){
      if(Object.keys(patch).length!==1||!Object.hasOwn(patch,'start')){notify(avError.linked,true);return;}
      const mate=peerOf(c), at=frameCount(patch.start), error=linkedError(c,mate,at);
      if(error||!mate){notify(avError[error]||avError.window,true);return;}
      if(at===frameCount(c.start))return;
      mutate(()=>{c.start=mate.start=at/project.fps;},['영상·오디오 함께 이동','Move linked clips']);
      notify('영상·오디오를 함께 이동했어요.');return;
    }
    mutate(()=>{if(clearStepMask)delete c.maskSourceSpan;
      if(['maskShape','maskX','maskY','maskWidth','maskHeight','sourceIn','duration'].some(k=>k in patch)){c.maskKeys=null;c.maskSimilarity=null;}Object.assign(c,patch);normaliseClip(c);});
    return true;
  }
  const batchEdits=window.CutStudioClipBatchMove;
  const singleEdit=()=>new Set(openedMember()?[openedMember()]:[]);
  // With an ID only that clip is removed; without one, every selected clip and transition.
  function removeClip(id=null) {
    const ids=id?[id]:selectedIds(),transitions=id?[]:features.filter('selectedTransitions',[]);
    const plan=batchEdits.planDelete(project,{ids,transitions,edited:singleEdit()});
    if(plan.error){window.CutStudioSelection.refuse(plan);return;}
    const n=plan.removed.length;
    return editClips(()=>{batchEdits.apply(project,plan);if(plan.removed.includes(selected))selected=null;},
      n>1?['클립 '+n+'개 삭제','Delete '+n+' clips']:n?['클립 삭제','Delete clip']:['전환 삭제','Delete transition']);
  }
  async function importLut(id,file){
    if(file.size>1500000){notify('LUT 파일은 1.5 MB 이하여야 해요.',true);return;}
    const pid=project.id;
    try{
      const r=await json('/api/lut',{cube:await file.text(),name:file.name});
      if(project.id!==pid||!project.clips.some(c=>c.id===id))return;
      updateClip(id,{lutId:r.id,lutName:r.name});notify('LUT를 적용했어요.');
    }catch(e){alertError(e);}
  }
  const trackingMasks=new Set();
  let maskFailure=null;
  function renderMaskFailure(clip){
    $('mask-failure-frame')?.remove();
    const f=maskFailure;
    if(!f||!clip||f.pid!==project.id||f.clipId!==clip.id||f.revision!==revision)return;
    const en=locale()==='en-US',fps=project.fps;
    const say=(ko,eng)=>en?eng:ko;
    const panel=el('section','ceiSection');panel.id='mask-failure-frame';
    if(f.phase==='preflight'){
      const hints={
        seedResolution:['현재 원본에서 마스크 안의 실제 픽셀이 너무 적어요. 대상을 포함하도록 마스크를 넓히거나 더 높은 해상도의 원본을 사용하세요.','This mask contains too few actual source pixels. Enlarge the mask around the target or use a higher-resolution original.'],
        seedBoundary:['시작 마스크가 원본 화면 가장자리에 너무 가까워요. 마스크 시작 위치를 영상 안쪽으로 옮겨 보세요.','The starting mask is too close to the source edge. Move its starting position inward.'],
      };
      const status=el('p','ceiHint',say(...hints[f.reason]));
      status.setAttribute('role','status');panel.append(status);
    }else{
      const begin=Math.round(clip.start*fps),length=Math.max(1,Math.round(clip.duration*fps));
      const t=(begin+Math.min(length-1,Math.round(f.sample*fps/f.sampleRate)))/fps;
      const reason=f.reason==='weakSeed'?say('시작 영역의 특징이 부족해요.','The starting area does not have enough detail.') :
        f.reason==='ambiguous'?say('비슷한 영역이 여러 곳이었어요.','Multiple regions looked similar.') :
        f.reason==='cycleInconsistent'?say('앞뒤 프레임을 왕복했을 때 위치가 일치하지 않았어요.','Forward/backward tracking did not return to the same position.') :
        say('선택 영역을 확실하게 찾지 못했어요.','The selected area could not be located reliably.');
      const status=el('p','ceiHint',reason+' '+say('타임라인의 대략적인 위치: ','Approximate timeline position: ')+timecode(t));
      status.setAttribute('role','status');panel.append(status);
      const jump=el('button',null,say('추적이 끊긴 지점으로 이동','Go to the failed tracking sample'));
      jump.type='button';jump.id='mask-seek-failed';
      jump.addEventListener('click',()=>{
        if(maskFailure!==f||project.id!==f.pid||selected!==f.clipId||revision!==f.revision)return;
        stop();setTime(t);
      });
      panel.append(jump);
    }
    const anchor=$('inspector').querySelector('[data-mask-translation=track]')?.closest('.ceiSection');
    if(anchor)anchor.after(panel);else $('inspector').append(panel);
  }
  async function trackMask(id,mode){
    const c=project.clips.find(x=>x.id===id);if(!c||c.kind!=='video'||trackingMasks.has(id))return;
    if(retimed(c)){retimeBlocked();return;}
    const snapshot=JSON.stringify(c),pid=project.id,rev=revision;
    maskFailure=null;renderMaskFailure(c);
    trackingMasks.add(id);notify('마스크 추적 중…');
    try{
      const {keys,similarity}=await json('/api/mask-track',{assetId:c.assetId,sourceIn:c.sourceIn,duration:c.duration,ratePercent:c.ratePercent,freezeAt:c.freezeAt,reverseVideo:c.reverseVideo,maskShape:c.maskShape,maskX:c.maskX,maskY:c.maskY,maskWidth:c.maskWidth,maskHeight:c.maskHeight,maskPath:c.maskPath,mode});
      if(project.id!==pid||JSON.stringify(project.clips.find(x=>x.id===id))!==snapshot){
        notify('영상 구간이 바뀌어 추적을 적용하지 않았어요.',true);return;
      }
      updateClip(id,{maskKeys:keys,maskSimilarity:similarity??null});notify('마스크 추적을 적용했어요.');
    }catch(e){
      const f=e.trackingFailure;
      if(project.id!==pid||revision!==rev||selected!==id)return;
      alertError(e);
      const preflight=f?.phase==='preflight'&&f.sample===null&&['seedResolution','seedBoundary'].includes(f.reason);
      const sample=Number.isInteger(f?.sample)&&f.sample>=0&&f.sampleRate===6&&f.sample/f.sampleRate<c.duration&&
         ['weakSeed','weakMatch','ambiguous','cycleInconsistent'].includes(f.reason);
      if(preflight||sample){
        maskFailure={...f,pid,clipId:id,revision:rev};
        renderMaskFailure(c);
      }
    }
    finally{trackingMasks.delete(id);}
  }
  const analyzingStabilization=new Set();
  async function stabilizeClip(id){
    const c=project.clips.find(x=>x.id===id);if(!c||c.kind!=='video'||clipLocked(c)||analyzingStabilization.has(id))return;
    const pid=project.id, fps=project.fps, signature=JSON.stringify(c);
    analyzingStabilization.add(id);notify('흔들림 분석 중…');
    try{
      const {stabilization}=await json('/api/stabilize',{assetId:c.assetId,sourceIn:c.sourceIn,duration:c.duration,ratePercent:c.ratePercent,freezeAt:c.freezeAt,reverseVideo:c.reverseVideo,fps});
      if(project.id!==pid||project.fps!==fps||JSON.stringify(project.clips.find(x=>x.id===id))!==signature)return;
      updateClip(id,{stabilization});notify('흔들림 안정화를 적용했어요.');
    }catch(err){alertError(err);}
    finally{analyzingStabilization.delete(id);}
  }
  const preserveStabilization=()=>notify('구간이나 배속을 바꾸기 전에 안정화를 해제하세요.',true);
  let polygon=null;
  function paintPolygon(){
    const canvas=$('poly-canvas'),p=polygon;if(!p)return;
    const ctx=canvas.getContext('2d'),w=canvas.width,h=canvas.height;
    ctx.fillStyle='#17191f';ctx.fillRect(0,0,w,h);
    if ((p.media instanceof HTMLImageElement && p.media.complete && p.media.naturalWidth) ||
      (p.media instanceof HTMLVideoElement && p.media.readyState>=2))ctx.drawImage(p.media,0,0,w,h);
    if(p.points.length){
      ctx.beginPath();p.points.forEach(([x,y],i)=>ctx[i?'lineTo':'moveTo'](x*w,y*h));
      if(p.points.length>=3)ctx.closePath();
      ctx.strokeStyle='#8fffe6';ctx.lineWidth=2;ctx.stroke();
      ctx.fillStyle='#8fffe6';
      for(const [x,y] of p.points){ctx.beginPath();ctx.arc(x*w,y*h,4,0,Math.PI*2);ctx.fill();}
    }
    $('poly-apply').disabled=p.points.length<3;
    $('poly-undo').disabled=!p.points.length;
  }
  function openPolygon(id){
    const c=project.clips.find(x=>x.id===id),a=c&&sourceOf(c);
    if(!a||!['video','image'].includes(c.kind)||$('poly-dialog').open)return;
    stop();
    const el=document.createElement(c.kind==='video'?'video':'img'), canv=$('poly-canvas');
    const size=Math.min(1,680/Math.max(a.width,a.height));
    canv.width=Math.max(2,Math.round(a.width*size));canv.height=Math.max(2,Math.round(a.height*size));
    polygon={id,media:el,points:clone(c.maskPath||[])};
    if(c.kind==='video'){
      el.preload='auto';el.muted=true;
      el.addEventListener('loadedmetadata',()=>{el.currentTime=mediaTime(a,c,c.start);});
      el.addEventListener('loadeddata',paintPolygon);el.addEventListener('seeked',paintPolygon);
    }else el.addEventListener('load',paintPolygon);
    el.src=previewSource(a);
    $('poly-dialog').showModal();paintPolygon();
  }
  $('poly-canvas').addEventListener('click',ev=>{
    if(!polygon||polygon.points.length>=12)return;
    const r=ev.currentTarget.getBoundingClientRect();
    polygon.points.push([limit((ev.clientX-r.left)/r.width,0,1),limit((ev.clientY-r.top)/r.height,0,1)]);paintPolygon();
  });
  button('poly-close',()=>$('poly-dialog').close());
  button('poly-undo',()=>{polygon?.points.pop();paintPolygon();});
  button('poly-reset',()=>{if(polygon)polygon.points=[];paintPolygon();});
  button('poly-apply',()=>{
    if(!polygon||polygon.points.length<3)return;
    updateClip(polygon.id,{maskShape:'polygon',maskPath:polygon.points});$('poly-dialog').close();
  });
  $('poly-dialog').addEventListener('close',()=>{
    const old=polygon;polygon=null;
    if(old?.media instanceof HTMLVideoElement){old.media.removeAttribute('src');old.media.load();}
  });
  function dissolveOverlap(id){
    const c=project.clips.find(x=>x.id===id);
    if(!c||c.kind==='audio'||clipLocked(c))return;
    const under=project.clips.filter(x=>x.trackId===c.trackId&&x.id!==id&&x.start<c.start&&x.start+x.duration>c.start)
      .sort((a,b)=>b.start-a.start)[0];
    if(!under){notify('같은 영상 트랙 위에서 앞 클립과 겹친 뒤 적용하세요.',true);return;}
    const overlap=frame(under.start+under.duration-c.start);
    if(overlap>c.duration/2+.00001){notify('겹치는 길이를 뒤 클립의 절반 이하로 줄여주세요.',true);return;}
    mutate(()=>{
      c.fadeIn=overlap;delete c.transition;
      const i=project.clips.indexOf(c);project.clips.splice(i,1);
      project.clips.splice(project.clips.indexOf(under)+1,0,c);
    },['겹침 디졸브 적용','Apply overlap dissolve']);
    notify('겹친 부분에 디졸브를 적용했어요.');
  }
  function ripplePlan(original,newLength){
    const pivot=frameCount(original.start)+frameCount(original.duration), delta=newLength-frameCount(original.duration), left=frameCount(original.start);
    const tracks=new Map(project.tracks.map(t=>[t.id,t]));
    if(!delta)return {changes:[]};
    if(original.avPeerId)return {error:avError.linked};
    const changes=[];
    for(const clip of project.clips){
      const same=clip.trackId===original.trackId, track=tracks.get(clip.trackId);
      if(clip.id===original.id||(!same&&!track?.syncRipple))continue;
      const start=frameCount(clip.start), end=start+frameCount(clip.duration), guard=same?left:Math.min(pivot,pivot+delta);
      if(start<pivot&&end>guard&&(same||delta<0||end>pivot))
        return {error:'리플 범위에 겹치는 클립이 있어 편집하지 않았어요.'};
      if(start<pivot)continue;
      if(groupOf(clip))return {error:groupNotice()};
      if(clip.avPeerId)return {error:avError.linked};
      if(track?.locked)return {error:'동기 이동할 트랙이 잠겨 있어 편집하지 않았어요.'};
      if(start+delta<0||end+delta>UPPER_TIME*project.fps)return {error:'리플 이동이 프로젝트 시간 범위를 벗어나요.'};
      changes.push([clip,(start+delta)/project.fps]);
    }
    return {changes};
  }
  function rippleDelete(id=selected){
    const c=project.clips.find(clip=>clip.id===id);if(!c||clipLocked(c))return;
    const result=ripplePlan(c,0);
    if(result.error){notify(result.error,true);return;}
    mutate(()=>{
      project.clips=project.clips.filter(clip=>clip.id!==id);
      for(const [clip,start] of result.changes)clip.start=start;
      selected=null;features.emit('ripple',{at:frameCount(c.start)+frameCount(c.duration),delta:-frameCount(c.duration)});
    },['리플 삭제','Ripple delete']);
    setTime(Math.min(c.start,anim()));
    notify(result.changes.some(([clip])=>clip.trackId!==c.trackId)?'동기 트랙의 뒤 클립도 함께 이동했어요.':'누른 트랙의 빈 구간을 닫았어요.');
  }
  // With an ID only that clip is copied; without one, the whole selection. The copies go right behind
  // the originals or to time `at`; one clip may land on another, a batch must fit completely.
  function duplicateClip(id=null,at=null) {
    const ids=id?[id]:selectedIds(),lead=id??selected;
    const plan=batchEdits.planDuplicate(project,{ids,newId:uid,at:at===null?null:frameCount(at),maxFrame:UPPER_TIME*project.fps,free:ids.length===1});
    if(plan.error){window.CutStudioSelection.refuse(plan);return;}
    const n=plan.added.length,copy=new Map(plan.pairs).get(lead);
    const done=editClips(()=>{
      batchEdits.apply(project,plan);groups?.copyGroups(project,plan.pairs,uid);
      features.emit('duplicate',{pairs:plan.pairs});selected=copy;
    },n>1?['클립 '+n+'개 복제','Duplicate '+n+' clips']:['클립 복제','Duplicate clip']);
    if(done){features.emit('reselect',{id:copy,ids:plan.added.map(c=>c.id)});select(copy,true,true);}
    return done;
  }
  // The razor passes a clip and a frame. The button and the shortcut cut the selected clip at the playhead.
  function splitClip(id=null,at=null) {
    const c=project.clips.find(x=>x.id===(id??selected)); if(clipLocked(c))return;
    if(c?.avPeerId){notify(avError.linked,true);return;}
    if(retimed(c)){retimeBlocked();return;}
    if(c.stabilization){preserveStabilization();return;}
    if(blockFrameMask(c)){warnFrameMask();return;}
    if(project.clips.length>=180){notify('클립은 최대 180개까지 사용할 수 있어요.',true);return;}
    const fps=project.fps, edit=window.CutStudioRangeEdit?.splitGeometry(c,at??frameCount(playhead),fps);
    if(!edit){notify(id===null?'클립을 고르고 재생 위치를 클립 안에 놓으세요.':locale()==='en-US'?'Press inside a clip to split it. Both parts need at least one frame.':'클립 안쪽을 눌러 나누세요. 양쪽에 한 프레임 이상 남아야 해요.',true);return;}
    mutate(()=>{
      const before=edit.leftFrames/fps, ratio=edit.fraction;
      const other={...c,id:uid(),start:edit.atFrame/fps,duration:edit.rightFrames/fps,sourceIn:edit.rightSourceInFrame/fps};
      if(c.endX!=null || c.endY!=null){
        other.x=c.x+((c.endX??c.x)-c.x)*ratio; other.y=c.y+((c.endY??c.y)-c.y)*ratio;
        c.endX=other.x; c.endY=other.y;
      }
      const positions=window.CutStudioMotion?.split(c.motionKeys,ratio);
      if(positions)[c.motionKeys,other.motionKeys]=positions;
      const transformSplit=window.CutStudioTransformKeys?.split(c.transformKeys,ratio);
      if(transformSplit)[c.transformKeys,other.transformKeys]=transformSplit;
      const maskPositions=window.CutStudioMotion?.split(c.maskKeys,ratio);
      if(maskPositions)[c.maskKeys,other.maskKeys]=maskPositions;
      features.emit('split',{clip:c,other,ratio,leftFrames:edit.leftFrames,rightFrames:edit.rightFrames});
      c.duration=before; project.clips.splice(project.clips.indexOf(c)+1,0,normaliseClip(other));selected=other.id;
    },['클립 나누기','Split clip']);
    notify(id===null?'재생 위치에서 클립을 나눴어요.':locale()==='en-US'?'Split the clip at '+timecode(edit.atFrame/fps)+'.':timecode(edit.atFrame/fps)+'에서 클립을 나눴어요.');
  }
  function addTrack(type) {
    if(project.tracks.length>=16){notify('트랙은 16개까지 추가할 수 있어요.',true);return;}
    mutate(()=>{
      const count=project.tracks.filter(t=>t.type===type).length+1;
      const t={id:uid(),type,muted:false,name:tr(type==='audio'?'오디오':'영상')+' '+count};
      if(type==='audio') project.tracks.splice(Math.max(0,project.tracks.findIndex(q=>q.type==='visual')),0,t);else project.tracks.push(t);
      activeTrack=t.id; selected=null;
    },['트랙 추가','Add track']);
  }
  function addText(){
    let t=defaultFor('text'); if(!t){notify('텍스트는 영상 트랙에 추가할 수 있어요. 영상 트랙을 먼저 만드세요.',true);return;}
    if(project.clips.length>=180){notify('클립은 최대 180개까지 사용할 수 있어요.',true);return;}
    mutate(()=>{const c=normaliseClip({...baseClip(),id:uid(),trackId:t.id,kind:'text',start:playhead,duration:3,text:tr('새 제목'),fontSize:94,color:'#ffffff'});project.clips.push(c);selected=c.id;activeTrack=t.id;},['제목 추가','Add title']);
    notify('오른쪽 속성에서 제목을 편집할 수 있어요.');
  }
  function addAsset(id, time=playhead, t=null, range=null) {
    const a=project.assets.find(x=>x.id===id);if(!a)return;
    t=t??defaultFor(a.type);
    if(!t){notify(insertProblem(a.type),true);return;}
    if(t.locked){notify('잠긴 트랙의 클립은 편집할 수 없어요.',true);return;}
    if(!matchTrack(t,a.type)){notify('영상·이미지와 오디오는 각각 맞는 트랙에 놓으세요.',true);return;}
    if(t.role==='caption'){notify(window.CutStudioDragUx.word(window.CutStudioDragUx.LANE_ERRORS.media),true);return;}
    if(project.clips.length>=180){notify('클립은 최대 180개까지 사용할 수 있어요.',true);return;}
    mutate(()=>{
      const c=normaliseClip({...baseClip(),id:uid(),trackId:t.id,assetId:id,kind:a.type,start:time,sourceIn:range?.start??0,duration:range?.duration??(a.type==='image'?4:a.duration)});
      project.clips.push(c);selected=c.id;activeTrack=t.id;
    },['클립 추가','Add clip']);
    setTime(time);
  }
  const mediaBin=window.CutStudioMediaBin?.mount({
    getProject:()=>project, refresh:()=>renderAssets(),
    getUsageGraph:p=>window.CutStudioAssetUsage.build(p,window.CutStudioRetime),
    commit:bin=>mutate(()=>{if(bin.folders.length)project.mediaBin=bin;else delete project.mediaBin;},['미디어 폴더 변경','Change media bins'])
  });
  window.CutStudioUnusedBinAssets.mount({
    getProject:()=>project,getRevision:()=>revision,locale,
    busy:()=>saving||exporting||importing||playing||!!drag||!!sourceSession||proxies.size>0||hardwareProxyPending.size>0||hardwareProxySelections.size>0||proxyPicks.size>0||batchStarting||batchCancelling||proxyBatch?.state==='running',
    commit:result=>mutate(()=>{
      const kept=new Set(result.fields.assets.map(x=>x.id));
      Object.assign(project,result.fields);
      for(const id of Object.keys(project.binEffects??{}))if(!kept.has(id))window.CutStudioEffectScopes?.moveSource(project,id,null);
      if(project.binEffects&&!Object.keys(project.binEffects).length)delete project.binEffects;
    },['미사용 미디어 등록 제거','Remove unused media'])
  });
  const assetUsage=window.CutStudioAssetUsage.mount({
    getProject:()=>project,locale,retime:window.CutStudioRetime,
    go:(row,fps)=>{
      stop();select(row.clipId);setTime(row.start/fps);
      revealClip(row.clipId);
    }
  });
  const approvedAttach=$('attach-approved-video');
  const approvedText=(kr,en)=>locale()==='en-US'?en:kr;
  const approvedDialog=$('attach-approved-dialog');
  const approvedLabel=()=>{
    approvedAttach.textContent=$('attach-approved-heading').textContent=approvedText('등록 미디어 연결','Attach registered media');
    $('attach-approved-label').textContent=approvedText('승인된 미디어 ID','Approved media ID');
    $('attach-approved-kind-label').textContent=approvedText('미디어 유형','Media type');
    for(const option of $('attach-approved-kind').options){
      if(option.value==='video')option.textContent=approvedText('영상','Video');
      if(option.value==='image')option.textContent=approvedText('이미지','Image');
      if(option.value==='audio')option.textContent=approvedText('오디오','Audio');
      if(option.value==='extracted-audio')option.textContent=approvedText('추출한 WAV 복구','Recover extracted WAV');
    }
    $('attach-approved-submit').textContent=approvedText('연결','Attach');
    $('attach-approved-cancel').textContent=approvedText('취소','Cancel');
  };
  approvedLabel();window.addEventListener('cutstudio:language',approvedLabel);
  approvedAttach.addEventListener('click',()=>{
    if(importing||approvedAttach.disabled||approvedDialog.open)return;
    $('attach-approved-id').value='';approvedDialog.showModal();
  });
  $('attach-approved-cancel').addEventListener('click',()=>approvedDialog.close());
  $('attach-approved-form').addEventListener('submit',async ev=>{
    ev.preventDefault();
    if(importing||approvedAttach.disabled)return;
    const id=$('attach-approved-id').value.trim(), kind=$('attach-approved-kind').value;
    const route=kind==='video'?'/api/assets/attach-approved-video':kind==='image'?'/api/assets/attach-approved-image':kind==='audio'?'/api/assets/attach-approved-audio':kind==='extracted-audio'?'/api/assets/attach-extracted-audio':null;
    if(!route)return;
    approvedDialog.close();
    if(!/^[0-9a-f]{32}$/.test(id)){
      notify(approvedText('승인된 미디어 ID 형식이 맞지 않아요.','Invalid approved media ID.'),true);return;
    }
    if(project.assets.some(a=>a.id===id)||project.assets.length>=500)return;
    const recovering=kind==='extracted-audio';
    const generation=projectGeneration, rev=revision;
    const target=project, folder=mediaBin?.currentFolder();
    if(recovering&&!window.confirm(approvedText('현재 실행에서 완료된 WAV 등록 ID를 확인하고 이 미디어 목록에 연결할까요? 원본은 다시 읽지 않아요.','Recover this completed WAV ID into the current bin? The source is not read again.')))return;
    approvedAttach.disabled=true;
    try{
      const {asset}=await json(route,recovering?{assetId:id,approve:true}:{assetId:id});
      if(target!==project || asset?.id!==id || asset.type!==(recovering?'audio':kind) || project.assets.some(a=>a.id===id)||project.assets.length>=500||recovering&&(generation!==projectGeneration||rev!==revision||folder!==mediaBin?.currentFolder()))return;
      mutate(()=>{project.assets.push(asset);if(folder)mediaBin?.assignImported(project,folder,[asset]);},['등록 미디어 연결','Attach registered media']);
      notify(approvedText('등록 미디어를 프로젝트에 연결했어요.','Registered media attached.'));
    }catch{
      notify(approvedText('승인된 등록 미디어를 찾지 못했어요.','Approved registered media not found.'),true);
    }finally{approvedAttach.disabled=false;}
  });
  // Generated-only source via the existing PNG upload/registration entry.
  function generatedStillContext(ownImport=false){
    if(project.version!==1||project.assets.length>=500||playing||drag||timelineScrubbing||saving||exporting||sourceSession||
       (importing&&!ownImport)||project.clipGroups||project.nestedTimeline||project.subclips)return null;
    return {project,generation:projectGeneration,revision,folder:mediaBin?.currentFolder()??null};
  }
  function generatedStillCurrent(before,ownImport=false){
    const now=generatedStillContext(ownImport);
    return !!now&&now.project===before.project&&now.generation===before.generation&&now.revision===before.revision&&now.folder===before.folder;
  }
  async function registerGeneratedStill(context,generated){
    if(!generatedStillCurrent(context))return 'refused';
    const claimed=window.CutStudioGeneratedStill?.claim(generated);if(!claimed)return 'refused';
    const {plan,bytes}=claimed;
    importing=true;
    try{
      const data=await api('/api/assets',new Blob([bytes],{type:'image/png'}),{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(plan.name)});
      const asset=data?.asset,id=asset?.id;
      if(typeof id!=='string'||! /^[0-9a-f]{32}$/.test(id)||asset.name!==plan.name||asset.type!=='image'||asset.width!==plan.width||
         asset.height!==plan.height||asset.duration!==5||asset.hasAudio!==false||asset.url!=='/media/'+id)return 'uncertain';
      if(!generatedStillCurrent(context,true)||project.assets.some(a=>a.id===id))return 'stale';
      mutate(()=>{project.assets.push(asset);if(context.folder)mediaBin?.assignImported(project,context.folder,[asset]);},['생성 이미지 추가','Add generated still']);
      return 'attached';
    }catch{return 'uncertain';}finally{importing=false;}
  }
  window.CutStudioGeneratedStill?.mount({getContext:()=>generatedStillContext(),create:registerGeneratedStill});
  // Original deterministic generated WAV via existing upload; no new route or timeline edit.
  async function registerGeneratedAudio(context,generated){
    if(!context||!generatedStillCurrent(context))return 'refused';
    const claimed=window.CutStudioGeneratedAudio?.claim(generated);if(!claimed)return 'refused';
    const {plan,bytes}=claimed;
    importing=true;
    try{
      const data=await api('/api/assets',new Blob([bytes],{type:'audio/wav'}),{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(plan.name)});
      const asset=data?.asset,id=asset?.id;
      if(typeof id!=='string'||! /^[0-9a-f]{32}$/.test(id)||asset.name!==plan.name||asset.type!=='audio'||asset.width!==0||asset.height!==0||
         asset.duration!==plan.seconds||asset.hasAudio!==true||asset.nativeWavSamples!==plan.sampleCount||asset.url!=='/media/'+id)return 'uncertain';
      if(!generatedStillCurrent(context,true)||project.assets.some(a=>a.id===id))return 'stale';
      mutate(()=>{project.assets.push(asset);if(context.folder)mediaBin?.assignImported(project,context.folder,[asset]);},['생성 오디오 추가','Add generated audio']);
      return 'attached';
    }catch{return 'uncertain';}finally{importing=false;}
  }
  window.CutStudioGeneratedAudio?.mount({getContext:()=>generatedStillContext(),create:registerGeneratedAudio});
  async function upload(files, colorConversion=null) {
    if(!files.length || importing)return;
    importing=true;notify('미디어 가져오는 중…');
    const importProject=project.id, folder=mediaBin?.currentFolder();
    const profileGraph=project, profileRevision=revision;
    const firstProfile=files.length===1&&!colorConversion&&!project.assets.length&&!project.clips.length;
    const imported=[], rejected=[];
    for(const f of files){
      try { const r=await api('/api/assets',f,{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(f.name),...(colorConversion?{'X-Color-Conversion':colorConversion}:{})});imported.push(r.asset); }
      catch(e){rejected.push([f.name,e.message]);}
    }
    if(project.id!==importProject){
      importing=false;notify('미디어를 가져오는 동안 프로젝트가 바뀌었어요. 다른 프로젝트의 목록에는 추가하지 않았어요.',true);return;
    }
    if(imported.length)mutate(()=>{
      project.assets.push(...imported);
      if(folder)mediaBin?.assignImported(project,folder,imported);
    },['미디어 가져오기','Import media']);
    if (rejected.length) {
      const [file, reason] = rejected[0];
      notify('{0}개 가져왔어요. 실패 {1}개: {2}',true,imported.length,rejected.length,() => file+': '+translateError(reason));
    } else notify('{0}개 가져왔어요.',false,imported.length);
    if(firstProfile&&imported.length===1&&project===profileGraph&&revision===profileRevision+1){
      try{await suggestFirstSourceProfile(imported[0]);}catch{/* no proposal for unsupported source */}
    }
    importing=false;
  }
  async function suggestFirstSourceProfile(asset){
    const planner=window.CutStudioSourceProfileSuggestion;
    const graph=project, rev=revision, aid=asset?.id;
    const current=()=>project===graph&&revision===rev&&playhead===0&&!playing&&!drag&&!saving&&planner?.eligible(project,aid);
    if(!current()||!['1920x1080','720x1280'].includes(asset.width+'x'+asset.height))return;
    const response=await json('/api/assets/source-profile-suggestion',{assetId:aid});
    if(!current())return;
    const choice=planner.plan(project,aid,response);
    if(!choice)return;
    const en=locale()==='en-US', from=project.width+' × '+project.height+' / '+project.fps+' fps',
      to=choice.width+' × '+choice.height+' / '+choice.fps+' fps';
    const accepted=window.confirm(en
      ?'Match the empty project to the verified source profile?\n'+from+' → '+to+'\nCancel keeps the current settings. The original asset is not changed.'
      :'빈 프로젝트를 검증된 원본 프로필로 맞출까요?\n'+from+' → '+to+'\n취소하면 기존 설정을 유지합니다. 원본 미디어는 변경하지 않습니다.');
    if(!accepted||!current()||!planner.plan(project,aid,response))return;
    stop();mutate(()=>Object.assign(project,choice),['원본 프로필 적용','Apply source profile']);
    notify(en?'Verified source profile applied.':'검증된 원본 프로필을 적용했어요.');
  }
  async function uploadSequence(files) {
    if(!files.length || importing)return;
    const pending=project.id, folder=mediaBin?.currentFolder(), fps=project.fps;
    const limit=96*1024**2, largest=16*1024**2;
    if(files.length<2||files.length>240||files.some(f=>f.size<1||f.size>largest)||files.reduce((sum,f)=>sum+f.size,0)>limit){
      notify('이미지 시퀀스는 2~240장, 총 96MiB까지 가져올 수 있어요.',true);return;
    }
    const metadata=new TextEncoder().encode(JSON.stringify({fps,frames:files.map(f=>({name:f.name,bytes:f.size}))}));
    if(metadata.length>64*1024){notify('번호가 붙은 같은 이름의 PNG 또는 JPEG 파일을 선택하세요.',true);return;}
    const length=new Uint8Array(4);new DataView(length.buffer).setUint32(0,metadata.length);
    importing=true;$('image-sequence-open').disabled=true;
    notify('이미지 시퀀스를 만드는 중…');
    try{
      const {asset,frames,fps:rate}=await api('/api/image-sequence',new Blob([length,metadata,...files]),{'Content-Type':'application/octet-stream'});
      if(project.id!==pending){
        notify('미디어를 가져오는 동안 프로젝트가 바뀌었어요. 다른 프로젝트의 목록에는 추가하지 않았어요.',true);return;
      }
      mutate(()=>{
        project.assets.push(asset);
        if(folder)mediaBin?.assignImported(project,folder,[asset]);
      },['이미지 시퀀스 가져오기','Import image sequence']);
      notify('이미지 시퀀스 {0}장 · {1}fps를 가져왔어요.',false,frames,rate);
    }catch(e){alertError(e);}
    finally{importing=false;$('image-sequence-open').disabled=false;}
  }
  let proxyMode=false;
  try{proxyMode=localStorage.getItem('cutStudioProxy')==='1';}catch{}
  const proxies=new Set(),hardwareProxySelections=new Map(),hardwareProxyPending=new Set();
  const proxyBox=$('proxy-mode');proxyBox.checked=proxyMode;
  proxyBox.addEventListener('change',()=>{
    proxyMode=proxyBox.checked;
    try{localStorage.setItem('cutStudioProxy',proxyMode?'1':'0');}catch{}
    stop();releaseAll();syncAndDraw(true);
  });
  const previewSource=a=>hardwareProxySelections.get(a.id)||(proxyMode?a.proxyUrl:null)||a.previewUrl||a.url;
  async function toggleHardwareProxy(id){
    if(hardwareProxyPending.has(id))return;
    if(hardwareProxySelections.delete(id)){
      stop();releaseAll();syncAndDraw(true);renderAssets();return;
    }
    hardwareProxyPending.add(id);renderAssets();notify('H.264 하드웨어 프록시 생성 중…');
    try{
      const result=await json('/api/hardware-proxy',{assetId:id,mode:'h264Hardware'});
      if(result.state!=='complete'||!result.hardwareOnly||result.encoder!=='h264_videotoolbox'||!result.hardwareProxyUrl)
        throw Error('하드웨어 프록시를 검증하지 못했어요.');
      if(project.assets.some(a=>a.id===id)){
        hardwareProxySelections.set(id,result.hardwareProxyUrl);
        stop();releaseAll();syncAndDraw(true);
      }
      notify('H.264 하드웨어 프록시 준비됨');
    }catch(e){alertError(e);}
    finally{hardwareProxyPending.delete(id);renderAssets();}
  }
  async function makeProxy(id){
    if(proxies.has(id))return;
    proxies.add(id);renderAssets();notify('프록시 생성 중…');
    try{
      let job=await json('/api/proxy',{assetId:id});
      while(job.state==='running'){
        await new Promise(ok=>setTimeout(ok,800));
        job=await api('/api/proxy/'+encodeURIComponent(id));
      }
      if(job.state!=='complete')throw Error(job.error||'프록시 생성에 실패했어요.');
      const a=project.assets.find(x=>x.id===id);
      if(a)a.proxyUrl=job.proxyUrl;
      if(a&&proxyMode&&!playing){releaseAll();syncAndDraw(true);}
      notify('프록시 준비됨');
    }catch(e){alertError(e);}
    finally{proxies.delete(id);renderAssets();}
  }
  const batchStart=$('proxy-batch-start'),batchCancel=$('proxy-batch-cancel'),batchStatus=$('proxy-batch-status'),
        batchQueued=$('proxy-batch-queued');
  const proxyPicks=new Set();
  let proxyPickOwner=project.id,queueSignature='';
  const batchKey='cutStudioActiveProxyBatchV1',MAX_BATCH=6;
  let proxyBatch=null,batchStarting=false,batchCancelling=false,batchPoll=false,batchRevision=0;
  const visibleAssets=()=>features.filter('assets',mediaBin?.visible(project)??project.assets);
  function pendingProxyIds(){
    if(proxyPickOwner!==project.id){proxyPicks.clear();proxyPickOwner=project.id;}
    // View sorting must not change the existing batch operation order.
    const visible=new Set(visibleAssets().map(a=>a.id));
    return project.assets.filter(a=>visible.has(a.id)&&a.type==='video'&&!a.proxyUrl&&!proxies.has(a.id)&&proxyPicks.has(a.id)).map(a=>a.id);
  }
  function refreshProxyBatch(){
    const items=proxyBatch?.items||[], counts={queued:0,running:0,complete:0,cancelled:0,failed:0};
    for(const item of items)if(Object.hasOwn(counts,item.state))counts[item.state]++;
    batchStart.disabled=batchStarting||proxyBatch?.state==='running'||!pendingProxyIds().length;
    batchCancel.hidden=!counts.queued;
    batchCancel.disabled=batchCancelling;
    batchStatus.dataset.state=proxyBatch?.state||'idle';
    batchStatus.dataset.queued=String(counts.queued);batchStatus.dataset.running=String(counts.running);
    batchStatus.dataset.complete=String(counts.complete);batchStatus.dataset.cancelled=String(counts.cancelled);
    batchStatus.textContent=items.length?tr('프록시: 대기 {0} · 진행 {1} · 완료 {2} · 취소 {3} · 실패 {4}',
      counts.queued,counts.running,counts.complete,counts.cancelled,counts.failed):'';
    const waiting=items.filter(item=>item.state==='queued');
    const signature=JSON.stringify([locale(),project.id,batchCancelling,waiting.map(item=>item.assetId)]);
    if(queueSignature===signature)return;
    queueSignature=signature;
    const nodes=waiting.map(item=>{
      const row=el('li'), name=project.assets.find(a=>a.id===item.assetId)?.name||item.assetId;
      const title=el('span',null,name), action=el('button','proxy-queued-cancel',tr('취소'));
      action.type='button';action.dataset.assetId=item.assetId;action.disabled=batchCancelling;
      action.setAttribute('aria-label',tr('{0} 대기 취소',name));
      action.addEventListener('click',()=>void cancelWaitingProxy(item.assetId));
      row.append(title,action);return row;
    });
    batchQueued.replaceChildren(...nodes);
  }
  function acceptProxyBatch(report){
    if(proxyBatch?.id===report.id&&JSON.stringify(proxyBatch.items)===JSON.stringify(report.items))return;
    proxyBatch=report;batchRevision++;
    let changed=false;
    for(const item of report.items){
      if(item.state!=='complete'||!item.proxyUrl)continue;
      const asset=project.assets.find(a=>a.id===item.assetId);
      if(asset&&asset.proxyUrl!==item.proxyUrl){asset.proxyUrl=item.proxyUrl;changed=true;}
    }
    if(changed&&proxyMode&&!playing){releaseAll();syncAndDraw(true);}
    try{
      if(report.state==='running')sessionStorage.setItem(batchKey,report.id);
      else sessionStorage.removeItem(batchKey);
    }catch{}
    renderAssets();
  }
  async function followProxyBatch(id){
    if(batchPoll)return;
    batchPoll=true;
    let failures=0;
    try{
      while(proxyBatch?.id===id&&proxyBatch.state==='running'){
        await new Promise(ok=>setTimeout(ok,430));
        try{
          const epoch=batchRevision,report=await api('/api/proxy-batch/'+encodeURIComponent(id));
          if(epoch===batchRevision&&!batchCancelling)acceptProxyBatch(report);
          failures=0;
        }catch(e){
          if(++failures>=3)throw e;
        }
      }
    }catch(e){alertError(e);proxyBatch=null;try{sessionStorage.removeItem(batchKey);}catch{}renderAssets();}
    finally{
      batchPoll=false;
      if(proxyBatch?.state==='running'&&proxyBatch.id!==id)void followProxyBatch(proxyBatch.id);
    }
  }
  const batchPending=id=>proxyBatch?.items.some(c=>c.assetId===id&&(c.state==='queued'||c.state==='running'));
  batchStart.addEventListener('click',async()=>{
    if(batchStarting||proxyBatch?.state==='running')return;
    const ids=pendingProxyIds();
    if(!ids.length)return;
    if(ids.length>MAX_BATCH){notify('한 번에 영상 6개까지 선택할 수 있어요.',true);return;}
    batchStarting=true;refreshProxyBatch();
    try{
      const report=await json('/api/proxy-batch',{assetIds:ids});
      ids.forEach(id=>proxyPicks.delete(id));
      acceptProxyBatch(report);if(report.state==='running')void followProxyBatch(report.id);
    }catch(e){alertError(e);}finally{batchStarting=false;refreshProxyBatch();}
  });
  async function cancelWaitingProxy(assetId=null){
    if(batchCancelling||proxyBatch?.state!=='running')return;
    batchCancelling=true;refreshProxyBatch();
    const id=proxyBatch.id;
    try{
      // Do not let an earlier polling response restore a stale queued state.
      const report=await json('/api/proxy-batch-cancel',assetId===null?{id}:{id,assetId});
      if(proxyBatch?.id===id)acceptProxyBatch(report);
    }catch(e){alertError(e);}finally{batchCancelling=false;refreshProxyBatch();}
  }
  batchCancel.addEventListener('click',()=>void cancelWaitingProxy());
  window.addEventListener('cutstudio:language',refreshProxyBatch);
  async function recoverProxyBatch(){
    let id;
    try{id=sessionStorage.getItem(batchKey);}catch{}
    if(!id)return;
    try{
      const report=await api('/api/proxy-batch/'+encodeURIComponent(id));
      acceptProxyBatch(report);if(report.state==='running')void followProxyBatch(report.id);
    }catch{try{sessionStorage.removeItem(batchKey);}catch{}}
  }
  void recoverProxyBatch();
  function renderAssets(){
    const root=$('asset-list');if(!root)return;
    const list=window.CutStudioBinList?.main(root);if(!list)root.replaceChildren();
    renderSubclips();
    const shown=visibleAssets(),usage=assetUsage.build();assetUsage.refresh(usage);refreshProxyBatch();
    if(!shown.length){
      list?.show([]);root.append(el('p','asset-empty',project.assets.length?mediaBin.notFound():tr('아직 미디어가 없어요. 파일을 가져오거나 이곳에 드롭하세요.')));return;
    }
    const assetCard=a=>{
      const card=el('div','asset-card');card.dataset.assetId=a.id;card.draggable=true;
      card.addEventListener('dragstart',ev=>{ev.dataTransfer.setData('application/x-cut-asset',a.id);ev.dataTransfer.effectAllowed='copy';});
      card.addEventListener('dblclick',ev=>{if(!ev.target.closest('button,input')) openSource(a.id);});
      const thumb=el('span','asset-thumb');
      if(a.type==='image'){const img=el('img');img.src=a.previewUrl||a.url;img.alt='';img.loading='lazy';thumb.append(img);}
      else {thumb.textContent= a.type==='audio'?'♫':'▶';thumb.setAttribute('aria-hidden','true');}
      const info=el('button','asset-info');info.type='button';info.setAttribute('aria-label',tr('소스 열기: {0}',a.name));info.addEventListener('click',()=>openSource(a.id));info.append(el('span','asset-name',a.name),el('span','asset-meta',(a.type==='image'?tr('이미지')+' · '+a.width+'×'+a.height:tr(a.type==='audio'?'오디오':'영상')+' · '+tr('{0}초',a.duration.toFixed(1)))));
      const add=el('button','asset-add','+');add.type='button';add.setAttribute('aria-label',tr('{0} 타임라인에 추가',a.name));add.title=tr('재생 위치에 추가');
      add.addEventListener('click',()=>addAsset(a.id));card.append(thumb,info,add);
      if(a.type==='video'){
        const b=el('button','proxy-asset',a.proxyUrl?'✓':(proxies.has(a.id)||batchPending(a.id))?'…':'P');b.type='button';
        b.title=tr(a.proxyUrl?'프록시 준비됨':(proxies.has(a.id)||batchPending(a.id))?'프록시 생성 중…':'프록시 만들기');
        b.setAttribute('aria-label',a.proxyUrl||proxies.has(a.id)||batchPending(a.id)?b.title:tr('프록시 만들기: {0}',a.name));
        b.disabled=!!a.proxyUrl||proxies.has(a.id)||batchPending(a.id);
        b.addEventListener('click',()=>makeProxy(a.id));card.append(b);
        if([1280,1920].includes(a.width)&&a.height===a.width*9/16&&a.duration<=3.01&&!a.previewUrl){
          const active=hardwareProxySelections.has(a.id),pending=hardwareProxyPending.has(a.id);
          const hw=el('button','hardware-proxy-asset',pending?'…':active?'H✓':'H');hw.type='button';
          hw.disabled=pending;hw.title=tr(active?'H.264 하드웨어 프록시 사용 해제':'H.264 하드웨어 프록시 만들기 및 사용');
          hw.setAttribute('aria-label',hw.title);hw.setAttribute('aria-pressed',String(active));
          hw.addEventListener('click',()=>toggleHardwareProxy(a.id));card.append(hw);
        }
        if(!a.proxyUrl&&!proxies.has(a.id)&&!batchPending(a.id)){
          const pick=el('input','proxy-batch-pick');pick.type='checkbox';pick.checked=proxyPicks.has(a.id);
          pick.setAttribute('aria-label',tr('일괄 프록시에 {0} 선택',a.name));pick.title=tr('일괄 프록시에 {0} 선택',a.name);
          pick.addEventListener('change',()=>{
            if(pick.checked)proxyPicks.add(a.id);else proxyPicks.delete(a.id);
            refreshProxyBatch();
          });
          card.append(pick);
        }
      }
      card.append(assetUsage.button(a,usage));
      features.emit('assetCard',{card,asset:a,thumb,info});
      return card;
    };
    if(list)list.show(shown,assetCard);else root.append(...shown.map(assetCard));
    features.emit('assets',{root,shown});
  }
  let sourceSession=null;
  const subclipText=(kr,en)=>locale()==='en-US'?en:kr;
  const subclipKeys=new Set(['version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange','mediaBin','subclips']);
  const subclipTrackSpecial=['role','psdRaster'];
  const subclipClipSpecial=['angleGroup','multicamGroup','trackMatte','adjustmentLayer','transition','audioCrossfade',
    'linkedSource','stampDocument','fillDocument','regionDocument','brushDocument','vectorDocument'];
  const subclipOrdinary=p=>Object.keys(p).every(k=>subclipKeys.has(k)||features.rootFields.has(k))&&
    p.tracks.every(t=>!subclipTrackSpecial.some(k=>Object.hasOwn(t,k)))&&p.clips.every(c=>!subclipClipSpecial.some(k=>Object.hasOwn(c,k)));
  function subclipStateValid(p){
    return p.version===3&&subclipOrdinary(p)&&Array.isArray(p.subclips)&&p.subclips.length<=64&&
      p.subclips.every(r=>r.fps===p.fps&&p.assets.some(a=>a.id===r.assetId&&a.type==='video'));
  }
  const subclipSupported=a=>a?.type==='video'&&a.hasAudio===false&&a.sourceTechnical?.container==='mp4'&&a.sourceTechnical?.videoCodec==='h264';
  const proofMatches=(r,b)=>['assetId','fps','sourceFrames','sourceSha256','metadataSha256'].every(k=>r[k]===b[k]);
  function renderSubclips(){
    const root=$('subclip-list');if(!root)return;
    const rows=project.subclips??[];
    $('subclip-bin').hidden=project.version!==3;
    $('subclip-ordinary-copy').hidden=project.version!==3||!!rows.length;
    $('subclip-ordinary-copy').textContent=subclipText('일반 프로젝트 사본 저장','Save ordinary project copy');
    $('subclip-heading').textContent=subclipText('서브클립','Subclips');
    $('subclip-query').placeholder=subclipText('서브클립 이름 검색','Search subclips');
    const q=$('subclip-query').value.normalize('NFC').toLocaleLowerCase();
    root.replaceChildren();
    for(const r of rows.filter(row=>row.name.toLocaleLowerCase().includes(q))){
      const card=el('div','asset-card'), title=el('button','asset-info',r.name+' · '+r.inFrame+'–'+r.outFrame);
      title.type='button';title.addEventListener('click',()=>openReferenceSubclip(r.id));
      const remove=el('button',null,subclipText('삭제','Delete'));remove.type='button';
      remove.setAttribute('aria-label',subclipText('서브클립 삭제: ','Delete subclip: ')+r.name);
      remove.addEventListener('click',()=>{if(project.subclips?.some(x=>x.id===r.id))mutate(()=>{project.subclips=project.subclips.filter(x=>x.id!==r.id);},['서브클립 삭제','Delete subclip']);});
      card.append(title,remove);root.append(card);
    }
  }
  $('subclip-query').addEventListener('input',renderSubclips);
  window.addEventListener('cutstudio:language',renderSubclips);
  $('subclip-ordinary-copy').addEventListener('click',async()=>{
    if(subclipPending||project.version!==3||project.subclips?.length!==0)return;
    if(!window.confirm(subclipText('빈 서브클립 목록을 제외한 일반 프로젝트 사본을 저장할까요? 현재 프로젝트는 유지돼요.','Save a separate ordinary project copy excluding the empty subclip list? Current project stays unchanged.')))return;
    subclipPending=true;
    try{
      const {project:copy}=await json('/api/subclips/ordinary-copy',{project:clone(project),acknowledged:true});
      if(copy?.version!==1||copy.id===project.id)throw Error(subclipText('사본을 확인하지 못했어요.','Could not verify the copy.'));
      notify(subclipText('일반 프로젝트 사본을 저장했어요. 프로젝트 열기에서 확인하세요.','Saved ordinary project copy. Find it in Open project.'));
    }catch(e){alertError(e);}finally{subclipPending=false;}
  });

  let subclipPending=false;
  async function saveReferenceSubclip(){
    const session=sourceSession,a=session?.asset,fps=project.fps, start=$('source-in-frame').valueAsNumber,end=$('source-out-frame').valueAsNumber;
    if(subclipPending||!session||!subclipSupported(a)||![1,3].includes(project.version)||!subclipOrdinary(project)||
       project.subclips?.length>=64||project.subclips?.some(r=>r.assetId!==a.id)||!Number.isInteger(start)||!Number.isInteger(end)||start<0||end<=start)return;
    const gen=projectGeneration,rev=revision,target=project;
    const name=window.prompt(subclipText('서브클립 이름 (최대 48자)','Subclip name (up to 48 characters)'),a.name.slice(0,48));
    if(name===null)return;
    const clean=name.trim().normalize('NFC');
    if(!clean||[...clean].length>48||new TextEncoder().encode(clean).length>192||/[\p{C}]/u.test(clean)||project.subclips?.some(r=>r.name.toLocaleLowerCase()===clean.toLocaleLowerCase()))return;
    const promote=project.version===1;
    if(promote&&!window.confirm(subclipText('현재 타임라인과 미디어를 새 서브클립 프로젝트 사본으로 열까요? 기존 저장본은 바꾸지 않아요. 새 사본은 따로 저장하세요.',
                                          'Open current timeline and media as a new subclip project copy? Existing saved project remains unchanged. Save the new copy separately.')))return;
    subclipPending=true;
    try{
      const b=await json('/api/subclips/source-proof',{assetId:a.id,fps});
      if(target!==project||gen!==projectGeneration||rev!==revision||session!==sourceSession||start!==$('source-in-frame').valueAsNumber||end!==$('source-out-frame').valueAsNumber||
         b.assetId!==a.id||b.fps!==fps||end>b.sourceFrames||end>unitFrames(a))return;
      const row={...b,id:uid(),name:clean,inFrame:start,outFrame:end};
      $('source-overlay').close();
      if(promote){
        const copy={...clone(project),id:uid(),version:3,subclips:[row]};
        if(!subclipStateValid(copy))throw Error(subclipText('지원하지 않는 프로젝트','Unsupported project'));
        loadProject(copy);changed('new_project_created');updateTitle();
      }else mutate(()=>{project.subclips=[...project.subclips,row];},['서브클립 추가','Add subclip']);
      notify(subclipText('원본 참조 서브클립을 저장했어요.','Saved source reference subclip.'));
    }catch(e){alertError(e);}finally{subclipPending=false;}
  }
  $('source-save-subclip').addEventListener('click',saveReferenceSubclip);
  async function openReferenceSubclip(id){
    const row=project.subclips?.find(r=>r.id===id);
    if(subclipPending||!row||$('source-overlay').open)return;
    const target=project,gen=projectGeneration,rev=revision;
    subclipPending=true;
    try{
      const b=await json('/api/subclips/source-proof',{assetId:row.assetId,fps:row.fps});
      if(target!==project||gen!==projectGeneration||rev!==revision||!proofMatches(row,b)||project.subclips?.find(r=>r.id===id)!==row||row.outFrame>unitFrames(project.assets.find(a=>a.id===row.assetId)))throw Error(subclipText('원본 또는 구간이 바뀌었어요.','Source or range has changed.'));
      openSource(row.assetId);
      if(!sourceSession||sourceSession.asset.id!==row.assetId)return;
      sourceSession.refSubclip=row;
      setSourceFrame('in',row.inFrame);setSourceFrame('out',row.outFrame);
      $('source-name').textContent=row.name+' · '+sourceSession.asset.name;
      $('source-add').hidden=$('source-overwrite').hidden=$('three-point-edit').hidden=$('source-save-subclip').hidden=true;
    }catch(e){alertError(e);}finally{subclipPending=false;}
  }

  let sourceMatchPlan=null, sourceMatchSession=null;
  function refreshSourceMatches(){
    const session=sourceSession,row=$('source-match-row'),choices=$('source-match-choice');
    const mark=$('source-in-frame').valueAsNumber, api=window.CutStudioAssetUsage;
    const plan=session&&session.projectRef===project&&session.revision===revision&&!session.refSubclip&&
      api.matchSourceIn(project,window.CutStudioRetime,session.asset.id,mark);
    const old=sourceMatchPlan, prior=sourceMatchSession===session&&JSON.stringify(old)===JSON.stringify(plan)?choices.value:'';
    sourceMatchSession=session;sourceMatchPlan=plan||null;
    row.hidden=!session||!sourceIsTimed(session.asset)||!!session.refSubclip;
    $('source-match-label').textContent=subclipText('시작 프레임 위치 (시퀀스 기준)','Source In position (sequence clock)');
    $('source-match-go').textContent=subclipText('선택 위치로 이동','Go to selected position');
    choices.replaceChildren();
    const placeholder=el('option',null,subclipText('위치 선택','Choose occurrence'));placeholder.value='';choices.append(placeholder);
    for(const r of plan?.rows??[]){
      const option=el('option',null,r.trackName+' · '+api.timecode(r.timelineFrame,plan.fps)+' · '+r.clipId);option.value=r.clipId;choices.append(option);
    }
    choices.value=plan?.rows.some(r=>r.clipId===prior)?prior:plan?.rows.length===1?plan.rows[0].clipId:'';
    $('source-match-go').disabled=!choices.value;
    $('source-match-status').textContent=!plan?subclipText('일반 프로젝트의 유효한 시작점만 지원해요.','Available only for a valid In mark in an ordinary project.'):
      !plan.rows.length?subclipText('일치하는 일반 1배속 클립이 없어요.','No matching ordinary 1× clip.'):
      subclipText('일치하는 위치 ','Matching positions: ')+plan.rows.length;
  }
  $('source-match-choice').addEventListener('change',()=>{$('source-match-go').disabled=!$('source-match-choice').value;});
  $('source-match-go').addEventListener('click',()=>{
    const s=sourceSession,plan=sourceMatchPlan;
    const hit=s&&s===sourceMatchSession&&s.projectRef===project&&s.revision===revision&&!s.refSubclip&&
      plan?.sourceFrame===$('source-in-frame').valueAsNumber&&
      window.CutStudioAssetUsage.resolveSourceIn(project,window.CutStudioRetime,plan,$('source-match-choice').value);
    if(!hit){refreshSourceMatches();return;}
    $('source-overlay').close();
    stop();select(hit.clipId);setTime(hit.timelineFrame/plan.fps);
    revealClip(hit.clipId);
  });
  window.addEventListener('cutstudio:language',()=>{if(sourceSession)refreshSourceMatches();});
  const unitFrames=a=>Math.max(0,Math.floor(a.duration*project.fps+1e-6));
  const sourceIsTimed=a=>a?.type==='video'||a?.type==='audio';
  function rangeStatus(){
    const a=$('source-in-frame').valueAsNumber,b=$('source-out-frame').valueAsNumber;
    $('source-frame-count').textContent=Number.isInteger(a)&&Number.isInteger(b)&&b>a?tr('선택 {0}프레임 · 시퀀스 {1}fps',b-a,project.fps):'';
    refreshSourceMatches();
  }
  function setSourceFrame(part,value){
    const valid=Number.isInteger(value)&&value>=0&&value<=unitFrames(sourceSession.asset);
    $('source-'+part+'-frame').value=valid?value:'';
    $('source-'+part).value=valid?String((value/project.fps).toFixed(6)):'';
    rangeStatus();
  }
  for(const part of ['in','out']){
    $('source-'+part).addEventListener('input',()=>{
      if(!sourceIsTimed(sourceSession?.asset))return;
      const raw=$('source-'+part).valueAsNumber,n=frameCount(raw);
      $('source-'+part+'-frame').value=Number.isInteger(n)&&n>=0&&n<=unitFrames(sourceSession.asset)&&raw>=0?n:'';
      rangeStatus();
    });
    $('source-'+part+'-frame').addEventListener('input',ev=>{
      if(!sourceIsTimed(sourceSession?.asset))return;
      const value=ev.target.valueAsNumber;
      const valid=Number.isInteger(value)&&value>=0&&value<=unitFrames(sourceSession.asset);
      $('source-'+part).value=valid?String((value/project.fps).toFixed(6)):'';
      rangeStatus();
    });
  }

  const threeKeys=['srcIn','srcOut','seqIn','seqOut'];
  const threeErrors={
    threeMissing:'세 점을 지정하세요. 나머지 한 점은 자동으로 계산해요.',
    threeAmbiguous:'네 점을 동시에 지정할 수 없어요.',
    threeWhole:'세 점을 모두 정수 프레임으로 지정하세요.',
    threeOrder:'Out은 In보다 한 프레임 이상 뒤여야 해요.',
    threeOutside:'한 점이 소스 또는 시퀀스 허용 범위를 벗어나요.'
  };
  function readThreePoints(){
    const omit=$('three-mode').value;
    const marks=Object.fromEntries(threeKeys.map(k=>{
      const input=$('three-'+k);
      return [k,k===omit||(!input.validity.badInput&&input.value.trim()==='')?null:input.valueAsNumber];
    }));
    return window.CutStudioRangeEdit?.threePoint(marks,unitFrames(sourceSession.asset),UPPER_TIME*project.fps)
      ?? {error:'threeMissing'};
  }
  function renderThreePoints(){
    if(!sourceIsTimed(sourceSession?.asset)||!sourceSession.threeInitialized)return;
    const omit=$('three-mode').value, panel=$('three-point-edit');
    if(panel.dataset.missing&&panel.dataset.missing!==omit)$('three-'+panel.dataset.missing).value='';
    panel.dataset.missing=omit;
    for(const k of threeKeys){
      const input=$('three-'+k);
      input.readOnly=k===omit;input.title=k===omit?tr('자동 계산값'):'';
      input.max=k.startsWith('src')?unitFrames(sourceSession.asset):UPPER_TIME*project.fps;
    }
    const values=readThreePoints();
    $('three-'+omit).value=values.error?'':String(values[omit]);
    $('three-point-result').textContent=values.error?tr(threeErrors[values.error]):
      tr('소스 [{0}, {1}) → 시퀀스 [{2}, {3}) · {4}프레임 ({5}fps)',values.srcIn,values.srcOut,values.seqIn,values.seqOut,values.length,project.fps);
    $('three-point-error').textContent='';
  }
  function initialiseThreePoints(){
    const session=sourceSession,panel=$('three-point-edit');
    if(!sourceIsTimed(session?.asset)||session.threeInitialized)return;
    session.threeInitialized=true;panel.dataset.missing='';
    $('three-mode').value='seqOut';
    $('three-srcIn').value=$('source-in-frame').value;
    $('three-srcOut').value=$('source-out-frame').value;
    $('three-seqIn').value=String(session.at);
    $('three-seqOut').value='';
    const target=$('three-target'), empty=el('option',null,tr('호환되는 대상 트랙을 선택하세요.'));
    empty.value='';target.replaceChildren(empty);
    for(const t of project.tracks){
      const incompatible=!matchTrack(t,session.asset.type)||t.role==='caption';
      const note=t.locked?'잠긴 대상':incompatible?'호환되지 않는 대상':null;
      const option=el('option',null,t.name+(note?' · '+tr(note):''));
      option.value=t.id;option.disabled=!!note;target.append(option);
    }
    target.value='';
    renderThreePoints();
  }
  $('three-point-edit').querySelector('summary').addEventListener('click',initialiseThreePoints);
  $('three-point-edit').addEventListener('toggle',()=>{if($('three-point-edit').open)initialiseThreePoints();});
  $('three-mode').addEventListener('change',renderThreePoints);
  $('three-target').addEventListener('change',()=>{$('three-point-error').textContent='';});
  for(const key of threeKeys)$('three-'+key).addEventListener('input',renderThreePoints);

  function renderSourceMetadata(asset){
    const values=$('source-metadata-values');
    const metadata=asset?.sourceMetadata ?? {};
    const add=(label,value)=>values.append(el('dt',null,tr(label)),el('dd',null,value || tr('기록 없음')));
    values.replaceChildren();
    $('source-clock-audit-run').textContent=locale()==='en-US'?'Check long source clock':'긴 원본 시간축 검사';
    $('source-clock-audit').hidden=!(asset?.type==='video'&&!asset.colorConversion&&
      asset.duration>=300&&asset.hasAudio&&/\.(mov|mp4|m4v)$/i.test(asset.name));
    $('source-clock-audit-result').replaceChildren();
    if(asset?.type==='video'){
      const info=asset.sourceTechnical;
      if(info){
        const technical=(key,kr,en,value)=>{
          values.append(el('dt',null,locale()==='en-US'?en:kr));
          const field=el('dd',null,value);field.dataset.sourceTechnical=key;values.append(field);
        };
        technical('container','등록 원본 컨테이너','Registered source container',info.container);
        technical('videoCodec','등록 영상 코덱','Registered video codec',info.videoCodec+' · '+info.videoProfile);
        technical('dimensions','등록 원본 크기','Registered source size',asset.width+' × '+asset.height);
        technical('audio','등록 오디오 트랙','Registered audio tracks',String(info.audioTrackCount)+' · '+(info.audioCodecs.join(', ')||'—'));
        technical('clock','등록 시간 기준 (프레임 간 검증 아님)','Registered clock (cadence not verified)',
          (info.declaredRate||'—')+' · '+info.clockStatus);
      }
      add('원본 시작 타임코드',metadata.timecode);
      add('릴 이름',metadata.reel);
      if(metadata.materialPackage)add('MXF 소재 패키지',metadata.materialPackage);
      add('카메라 제조사',metadata.cameraMake);
      add('카메라 모델',metadata.cameraModel);
    }
    if(asset?.type==='image'){
      add('카메라 제조사',metadata.cameraMake);
      add('카메라 모델',metadata.cameraModel);
    }
    function colorText(c){return ['color_primaries','color_transfer','color_space','color_range','pix_fmt'].map(k=>c[k] || '—').join(' · ');}
    if(asset?.sourceColor)add('파일 색상 (원색 · 전달 함수 · 행렬 · 범위 · 픽셀)',colorText(asset.sourceColor));
    if(asset?.colorConversion?.input){
      add('변환 전 원본 색상',colorText(asset.colorConversion.input));
      const hlg=asset.colorConversion.input.color_transfer==='arib-std-b67';
      const reference=asset.colorConversion.referencePeakNits===4000?4000:1000;
      add('톤매핑',hlg?tr('Möbius · HLG 기준 화면 1000니트 → Rec.709 SDR 100니트')
        :tr('Möbius · PQ {0}니트 기준 → Rec.709 SDR 100니트',reference));
      if(asset.colorConversion.mastering){
        const {primaries,peakNits,maxContentNits,maxAverageNits}=asset.colorConversion.mastering;
        add('원본 HDR10 표시 정보',tr('{0} · 최대 {1}니트 · MaxCLL {2} · MaxFALL {3}',primaries,peakNits,maxContentNits,maxAverageNits));
      }
      const trimStarts=asset.nativeHdr10?.trimStartFrames;
      if(Array.isArray(trimStarts)&&trimStarts.length){
        add('HDR10 시작 가능 프레임 (0부터)',trimStarts.join(', '));
      }
      if(['arib-std-b67','smpte2084'].includes(asset.colorConversion.input.color_transfer)){
        const link=el('a',asset.colorConversion.input.color_transfer==='arib-std-b67'?'source-download-hlg-sdr':'source-download-pq-sdr',tr('변환한 Rec.709 MP4 다운로드'));
        link.href='/media/'+encodeURIComponent(asset.id);link.download=asset.name;
        const value=el('dd');value.append(link);values.append(el('dt',null,tr('SDR 사본')),value);
      }
    }
    const list=Array.isArray(metadata.audio)?metadata.audio:[];
    if(!list.length){
      add('원본 오디오 채널',asset?.hasAudio ? tr('기록 없음') : tr('오디오 없음'));
    }
    for(const [order,stream] of list.entries()){
      if(!stream || typeof stream.channels!=='number')continue;
      const details=[tr('{0}채널',stream.channels),stream.layout,stream.codec].filter(Boolean).join(' · ');
      values.append(el('dt',null,tr('원본 오디오 트랙 {0}',order+1)),el('dd',null,details));
    }
  }

  let auditingSourceClock=false;
  button('source-clock-audit-run',async()=>{
    if(auditingSourceClock||!sourceSession?.asset)return;
    const session=sourceSession, run=$('source-clock-audit-run'), result=$('source-clock-audit-result');
    const language=(ko,en)=>locale()==='en-US'?en:ko;
    auditingSourceClock=true;run.disabled=true;
    result.textContent=language('원본 패킷을 검사하고 있어요…','Checking source packets…');
    try{
      const audit=await json('/api/source-clock-audit',{assetId:session.asset.id});
      if(sourceSession!==session)return;
      const summary=language(
        `${audit.variable?'가변':'고정'} 표시 간격 · 영상 ${audit.videoFrames}프레임 / ${audit.videoDuration}초 · 오디오 ${audit.audioSamples}샘플 / ${audit.audioDuration}초 (${audit.audioRate}Hz)`,
        `${audit.variable?'Variable':'Constant'} display intervals · Video ${audit.videoFrames} frames / ${audit.videoDuration}s · Audio ${audit.audioSamples} samples / ${audit.audioDuration}s (${audit.audioRate}Hz)`);
      const details=audit.points.map(p=>language(
        `${p.requested}초: 영상 프레임 ${p.videoFrame} (${p.videoPts}–${p.videoNext}초), 오디오 샘플 ${p.audioSample}`,
        `${p.requested}s: video frame ${p.videoFrame} (${p.videoPts}–${p.videoNext}s), audio sample ${p.audioSample}`)).join(' · ');
      result.textContent=summary+' · '+details+' · '+language(
        '패킷 기준이에요. 실제 장면과 소리의 동기나 출력 동작은 검증하지 않아요.',
        'Packet-clock check only; actual visual/audio synchronization and exports were not tested.');
    }catch(e){
      if(sourceSession===session)result.textContent=language(e.message,
        'The native packet clock could not be verified within supported limits.');
    }finally{auditingSourceClock=false;run.disabled=false;}
  });

  function nativeSourceFrame(session){
    if(!session.clock||session.presentedTime==null)return null;
    const {nominal,frameCount}=session.clock,time=session.presentedTime;
    const count=Math.round(time*nominal*1000/1001);
    // Chromium presents video timestamps in integer microseconds.
    return Number.isFinite(count)&&count>=0&&count<frameCount&&
      Math.abs(time-count*1001/(nominal*1000))<=.000002 ? count:null;
  }
  function syncSourceStep(session){
    if(session.dfStep&&nativeSourceFrame(session)===session.dfStep.frame&&!session.node.seeking){
      clearTimeout(session.dfStep.timer);session.dfStep=null;
    }
    drawSourceDf(session);
  }
  function drawSourceDf(session){
    const result=$('source-df-result'),frame=nativeSourceFrame(session);
    $('source-df-step').hidden=!session.clock;
    const boundary=shownNativeBoundary(session,frame);
    for(const part of ['in','out'])$('source-df-mark-'+part).disabled=boundary==null;
    $('source-df-prev').disabled=!!session.dfStep||session.node.seeking||frame==null||frame===0;
    $('source-df-next').disabled=!!session.dfStep||session.node.seeking||frame==null||frame>=session.clock.frameCount-1;
    if(!session.clock){result.textContent=session.dfStatus ? tr(session.dfStatus):'';return;}
    if(session.dfStep){result.textContent=tr('원본 프레임을 찾는 중…');return;}
    if(session.dfStepError){result.textContent=tr('요청한 원본 프레임이 표시되지 않았어요. 다시 탐색해 주세요.');return;}
    if(frame==null){result.textContent=tr('표시된 원본 프레임을 기다리는 중…');return;}
    const {nominal,start,mode,drop}=session.clock;
    const tc=window.CutStudioTimecode;
    const frames24h=(nominal*600-drop*9)*144;
    const label=tc.toLabel((tc.toIndex(start,mode)+frame)%frames24h,mode);
    const displayRate=({24:'23.976 NDF',30:'29.97 DF',60:'59.94 DF'})[nominal];
    const value=tr('{0} · 원본 프레임 {1}',label+' · '+displayRate,frame);
    if(result.textContent!==value)result.textContent=value;
  }
  function stepNativeSource(delta){
    const session=sourceSession,frame=session&&nativeSourceFrame(session);
    if(!session?.clock||session.dfStep||session.node.seeking||frame==null)return;
    const target=frame+delta,node=session.node;
    if(target<0||target>=session.clock.frameCount)return;
    node.pause();
    session.dfStepError=false;
    const step={frame:target,timer:setTimeout(()=>{
      if(sourceSession!==session||session.dfStep!==step)return;
      session.dfStep=null;session.presentedTime=null;session.dfStepError=true;drawSourceDf(session);
    },2500)};
    session.dfStep=step;session.presentedTime=null;
    // Seek inside the actual original frame, and report only the frame
    // subsequently presented by Chromium, never a predicted seek result.
    node.currentTime=(target+.15)*1001/(session.clock.nominal*1000);
    drawSourceDf(session);
  }
  function shownNativeBoundary(session,frame) {
    if(!session.clock||session.node.seeking||session.dfStep||session.dfStepError||
       session.node.getAttribute('src')!==session.asset.url||session.projectId!==project.id)return null;
    const tick=window.CutStudioTimecode.nativeProjectBoundary(frame,session.clock.mode,project.fps);
    return tick!=null&&tick<=unitFrames(session.asset)?tick:null;
  }
  for(const part of ['in','out'])button('source-df-mark-'+part,()=>{
    const session=sourceSession;
    if(!session)return;
    const tick=shownNativeBoundary(session,nativeSourceFrame(session));
    if(tick==null)return;
    setSourceFrame(part,tick);
    $('source-error').textContent='';
  });
  button('source-df-prev',()=>stepNativeSource(-1));
  button('source-df-next',()=>stepNativeSource(1));
  function watchSourceDf(session){
    const {asset,node}=session;
    const enabled=asset.type==='video'&&node.getAttribute('src')===asset.url&&
      typeof node.requestVideoFrameCallback==='function';
    $('source-df-section').hidden=!enabled;
    $('source-df-step').hidden=true;
    $('source-df-result').textContent='';
    $('source-df-enable').disabled=false;
    if(!enabled)return;
    node.addEventListener('seeking',()=>{
      if(!session.dfStep)session.presentedTime=null;
      session.dfStepError=false;if(sourceSession===session)drawSourceDf(session);
    });
    node.addEventListener('seeked',()=>{if(sourceSession===session)syncSourceStep(session);});
    function onFrame(_now,metadata){
      if(sourceSession!==session)return;
      session.presentedTime=metadata.mediaTime;
      if(session.clock&&!node.seeking)syncSourceStep(session);
      session.dfCallback=node.requestVideoFrameCallback(onFrame);
    }
    session.dfCallback=node.requestVideoFrameCallback(onFrame);
  }
  button('source-df-enable',async()=>{
    const session=sourceSession;
    if(!session||$('source-df-section').hidden)return;
    $('source-df-enable').disabled=true;
    session.dfStatus='원본의 프레임 타이밍을 확인하는 중…';drawSourceDf(session);
    try{
      const response=await json('/api/source-df',{assetId:session.asset.id});
      if(sourceSession!==session||session.node.getAttribute('src')!==session.asset.url)return;
      session.clock=response.clock;
    }catch(error){
      if(sourceSession!==session)return;
      session.dfStatus=error.message;
    }
    drawSourceDf(session);
  });
  window.addEventListener('cutstudio:language',()=>{if(sourceSession)drawSourceDf(sourceSession);});

  function refreshSourceTarget(rebuild=false){
    const session=sourceSession;
    if(!sourceIsTimed(session?.asset))return;
    const select=$('source-target'),targets=window.CutStudioRangeEdit.sourceTargets(project,session.asset.type);
    if(rebuild){
      const empty=el('option',null,tr('호환되는 대상 트랙을 선택하세요.'));empty.value='';
      select.replaceChildren(empty);
      for(const t of targets){const option=el('option',null,t.name);option.value=t.id;select.append(option);}
      select.value=targets.some(t=>t.id===session.targetId)?session.targetId:'';
    }
    const target=targets.find(t=>t.id===select.value);
    session.targetId=target?.id??'';
    $('source-edit-target').textContent=target?tr('대상: {0} · 시퀀스 재생 위치 {1}',target.name,timecode(session.at/project.fps)):
      tr('삽입·덮어쓰기를 하려면 먼저 호환되는 대상 트랙을 선택하세요.');
    $('source-insert').disabled=$('source-overwrite').disabled=!target;
  }
  $('source-target').addEventListener('change',()=>{refreshSourceTarget();$('source-error').textContent='';});
  window.addEventListener('cutstudio:language',()=>{if(sourceSession)refreshSourceTarget(true);});
  function openSource(id){
    const asset=project.assets.find(a=>a.id===id), dialog=$('source-overlay');
    if(!asset||!dialog||dialog.open)return;
    stop();
    const node=document.createElement(asset.type==='image'?'img':asset.type);
    if(node instanceof HTMLMediaElement){node.controls=true;node.preload='metadata';node.playsInline=true;}
    else node.alt=asset.name;
    const a=$('source-in'), b=$('source-out'), err=$('source-error');
    a.step=b.step='any';
    a.max=b.max=String(asset.duration||0);
    $('source-range').hidden=asset.type==='image';
    $('source-name').textContent=asset.name;err.textContent='';
    $('source-metadata').open=false;renderSourceMetadata(asset);window.CutStudioColorProof?.setSource(asset);
    const useNativeClockPreview=asset.originalClockPreview&&!proxyMode&&asset.previewUrl;
    node.addEventListener('error',()=>{
      const session=sourceSession;
      if(session?.node!==node)return;
      if(useNativeClockPreview&&node.getAttribute('src')===asset.url){
        if(session.dfCallback!=null)node.cancelVideoFrameCallback?.(session.dfCallback);
        if(session.dfStep)clearTimeout(session.dfStep.timer);
        session.dfStep=null;session.clock=null;session.presentedTime=null;session.dfCallback=null;
        $('source-df-section').hidden=true;$('source-df-step').hidden=true;$('source-df-result').textContent='';
        node.src=asset.previewUrl;
      }else err.textContent=tr('이 소스는 브라우저에서 미리 볼 수 없어요.');
    });
    const target=features.filter('insertTarget',project.tracks.find(t=>t.id===activeTrack),asset.type,'source'), timed=sourceIsTimed(asset);
    sourceSession={asset,node,projectId:project.id,projectRef:project,revision,targetId:target?.id,at:frameCount(playhead)};
    $('source-exact').hidden=$('source-target-label').hidden=$('source-edit-target').hidden=$('source-insert').hidden=$('source-overwrite').hidden=$('three-point-edit').hidden=!timed;
    $('three-point-edit').open=false;
    // Ordinary projects save ranges with bin-subclips.js; only the verified format 3 keeps its own list.
    $('source-save-subclip').hidden=!subclipSupported(asset)||project.version!==3||!subclipOrdinary(project);
    $('source-save-subclip').textContent=subclipText('서브클립 저장','Save subclip');
    $('source-add').hidden=false;
    $('three-target').replaceChildren();
    if(timed){
      const n=unitFrames(asset);
      $('source-in-frame').max=$('source-out-frame').max=n;
      setSourceFrame('in',0);setSourceFrame('out',n);
      refreshSourceTarget(true);
    }
    refreshSourceMatches();
    node.src=useNativeClockPreview?asset.url:previewSource(asset);
    watchSourceDf(sourceSession);
    $('source-screen').replaceChildren(node);
    dialog.showModal();
    features.emit('source',{session:sourceSession});
  }
  button('source-close',()=>$('source-overlay')?.close());
  $('source-overlay')?.addEventListener('close',()=>{
    const session=sourceSession,node=session?.node;sourceSession=null;sourceMatchPlan=null;sourceMatchSession=null;
    if(session?.dfCallback!=null)node.cancelVideoFrameCallback?.(session.dfCallback);
    if(session?.dfStep)clearTimeout(session.dfStep.timer);
    if(node instanceof HTMLMediaElement){node.pause();node.removeAttribute('src');node.load();}
    $('source-screen').replaceChildren();
  });
  for(const part of ['in','out'])button('source-mark-'+part,()=>{
    if(sourceSession?.node instanceof HTMLMediaElement)setSourceFrame(part,Math.min(unitFrames(sourceSession.asset),frameCount(sourceSession.node.currentTime)));
  });
  button('source-add',()=>{
    if(!sourceSession||sourceSession.refSubclip)return;
    const {asset}=sourceSession;
    let range=null;
    if(asset.type!=='image'){
      const a=$('source-in'),b=$('source-out');
      const max=Math.floor((asset.duration+.00001)*project.fps)/project.fps;
      const start=limit(frame(a.valueAsNumber),0,max), end=limit(frame(b.valueAsNumber),0,max);
      if(!Number.isFinite(start)||!Number.isFinite(end)||end-start<.99/project.fps){
        $('source-error').textContent=tr('시작점과 끝점 사이에 한 프레임 이상의 구간을 선택하세요.');return;
      }
      range={start,duration:end-start};
    }
    if(!defaultFor(asset.type)){
      $('source-error').textContent=tr(insertProblem(asset.type));return;
    }
    const time=playhead; $('source-overlay').close(); addAsset(asset.id,time,null,range);
  });
  const rangeErrors={
    outside:'편집 결과가 프로젝트 시간 범위를 벗어나요.',
    effects:'이 경계에 키프레임, 페이드 또는 오디오 효과가 있어 그대로 잘라낼 수 없어요. 편집하지 않았어요.',
    transition:'이 편집은 전환이나 크로스페이드 연결을 끊을 수 있어 적용하지 않았어요.',
    limit:'편집 결과가 프로젝트 클립 한도를 넘어요.', linked:avError.linked
  };
  async function verifyReferenceInsertion(session,mode,three){
    const row=session.refSubclip,target=project,gen=projectGeneration,rev=revision,tid=session.targetId,at=session.at;
    const fail=()=>{$('source-error').textContent=subclipText('원본 또는 저장된 서브클립 구간이 바뀌었어요.','Source or saved subclip range has changed.');};
    const current=()=>sourceSession===session&&target===project&&gen===projectGeneration&&rev===revision&&
      session.targetId===tid&&session.at===at&&row===project.subclips?.find(r=>r.id===row.id)&&row.outFrame<=unitFrames(session.asset)&&
      $('source-in-frame').valueAsNumber===row.inFrame&&$('source-out-frame').valueAsNumber===row.outFrame;
    if(subclipPending||three||mode!=='insert'||!current())return fail();
    subclipPending=true;
    try{
      const b=await json('/api/subclips/source-proof',{assetId:row.assetId,fps:row.fps});
      if(!current()||!proofMatches(row,b))return fail();
      editSourceRange(mode,three,row);
    }catch(e){fail();}finally{subclipPending=false;}
  }
  function editSourceRange(mode,three=false,verifiedReference=null){
    const session=sourceSession;
    if(!session||!sourceIsTimed(session.asset))return;
    const fail=key=>{$(three?'three-point-error':'source-error').textContent=tr(key);};
    const {asset}=session;
    if(session.refSubclip){
      if(verifiedReference!==session.refSubclip){void verifyReferenceInsertion(session,mode,three);return;}
      if(three||mode!=='insert'||$('source-in-frame').valueAsNumber!==verifiedReference.inFrame||$('source-out-frame').valueAsNumber!==verifiedReference.outFrame)
        return fail('저장된 서브클립 구간을 다시 여세요.');
    }
    let {at,targetId}=session;
    if(three){
      if(!$('three-point-edit').open||!session.threeInitialized)return;
      targetId=$('three-target').value;
      if(!targetId)return fail('호환되는 대상 트랙을 선택하세요.');
    }
    if(project.id!==session.projectId)return fail('닫았다가 소스 모니터를 다시 여세요.');
    if(!three){
      if(project!==session.projectRef||revision!==session.revision||sourceSession.asset!==project.assets.find(a=>a.id===asset.id))
        return fail('닫았다가 소스 모니터를 다시 여세요.');
      if(targetId!==$('source-target').value||!window.CutStudioRangeEdit.sourceTargets(project,asset.type).some(t=>t.id===targetId))
        return fail('호환되는 대상 트랙을 선택하세요.');
    }
    const target=project.tracks.find(t=>t.id===targetId);
    if(target?.locked)return fail('대상 트랙이 잠겨 있어 편집하지 않았어요.');
    if(!matchTrack(target,asset.type)||target.role==='caption')return fail('삽입·덮어쓰기를 하려면 먼저 호환되는 대상 트랙을 선택하세요.');
    let src,out;
    if(three){
      const resolved=readThreePoints();
      if(resolved.error)return fail(threeErrors[resolved.error]);
      src=resolved.srcIn;out=resolved.srcOut;at=resolved.seqIn;
    }else{
      const srcRaw=$('source-in').valueAsNumber,outRaw=$('source-out').valueAsNumber;
      src=session.refSubclip?.inFrame??frameCount(srcRaw);out=session.refSubclip?.outFrame??frameCount(outRaw);
      if(!Number.isInteger(src)||!Number.isInteger(out)||srcRaw<0||outRaw<0||out>unitFrames(asset)||out<=src)
        return fail('시작점과 끝점 사이에 한 프레임 이상의 구간을 선택하세요.');
    }
    const length=out-src;
    const claimed=features.filter('sourceEdit',null,{mode,targetId,asset,at,src,length});
    if(claimed?.error)return fail(claimed.error);
    if(claimed){$('source-overlay').close();claimed.run();return;}
    const plan=window.CutStudioRangeEdit?.plan({
      clips:project.clips,targetId,mode,start:at,length,fps:project.fps,maxFrame:UPPER_TIME*project.fps,newId:uid
    });
    if(!plan)return fail('요청을 마치지 못했어요.');
    if(plan.error==='retimed')return fail(window.CutStudioRetime.words().restricted);
    if(plan.error)return fail(rangeErrors[plan.error]);
    const fps=project.fps;
    const cut=normaliseClip({...baseClip(),id:uid(),trackId:targetId,assetId:asset.id,kind:asset.type,start:at/fps,
       sourceIn:src/fps,duration:length/fps});
    if(frameCount(cut.duration)!==length||frameCount(cut.sourceIn)!==src||frameCount(cut.start)!==at)return fail(rangeErrors.outside);
    if(project.clipGroups?.length&&!groups.preserved(project,{...project,clips:plan.clips}))return fail(groupNotice());
    $('source-overlay').close();
    // Retained IDs can point at a different source position; let the next preview acquire fresh media.
    const prior=new Map(project.clips.filter(c=>c.trackId===targetId).map(c=>[c.id,c]));
    for(const c of plan.clips){
      const old=prior.get(c.id), media=mediaByClip.get(c.id);
      if(old&&media&&old.sourceIn!==c.sourceIn){releaseItem(media);mediaByClip.delete(c.id);failed.delete(c.id);}
    }
    mutate(()=>{project.clips=[...plan.clips,cut];selected=cut.id;activeTrack=targetId;if(mode==='insert')features.emit('ripple',{at,delta:length});},mode==='insert'?['소스 구간 삽입','Insert source range']:['소스 구간 덮어쓰기','Overwrite with source range']);
    setTime(at/fps);
    notify(mode==='insert'?'{0}프레임을 삽입했어요. 대상 트랙의 뒤 클립만 이동했어요.':'{0}프레임을 덮어썼어요. 다른 구간은 그대로예요.',false,length);
  }
  button('source-insert',()=>editSourceRange('insert'));
  button('source-overwrite',()=>editSourceRange('overwrite'));
  button('three-insert',()=>editSourceRange('insert',true));
  button('three-overwrite',()=>editSourceRange('overwrite',true));
  function setTime(t) {
    playhead=limit(t,0,Math.min(UPPER_TIME,desiredExtent())); if(playing){stopCurveAudition();clockStart=performance.now();clockOffset=playhead;syncCurveAudition(clockStart);}
    moveMarker();syncAndDraw(true);
  }
  function moveMarker() {
    if(marker)marker.style.left=(HEADER+playhead*zoom)+'px';
    if($('playhead-time')) $('playhead-time').textContent=timecode(playhead);
    if($('duration-time')) $('duration-time').textContent=timecode(anim());
    features.emit('time',{time:playhead,playing});
  }
  const timelineZoom=window.CutStudioTimelineViewZoom;let zoomExtentAnchor=0;
  const trackHeightView=window.CutStudioTimelineTrackHeight?.create(),dragUx=window.CutStudioDragUx;
  // The drawn clips and the lane of every track, by id. A large project draws only what is near the view.
  const clipNodes=new Map(),laneLines=new Map(),DRAW_ALL=60;
  let rulerLine=null,windowFrame=0,exactScroll=null,plannedScroll=null;
  function desiredExtent() {
    const end=timelineZoom.projectEnd(project)??Math.min(UPPER_TIME,Math.max(0,anim()));
    return timelineZoom.extent(Math.min(UPPER_TIME,Math.max(end,playhead,zoomExtentAnchor,window.CutStudioProjectNotes.extent(project))),zoom,$('timeline-scroll')?.clientWidth||700,HEADER);
  }
  function cutAt(event,line) {return frame(limit((event.clientX-line.getBoundingClientRect().left)/zoom,0,UPPER_TIME));}
  // The frame an edge lands on. With a `length` in frames, the end of the moved clip may snap as well.
  function snapPlan(target,{exclude=[],bypass=false,length=0}={}){
    const geometry=window.CutStudioTimelineSnap;
    const rows=snapEnabled&&!bypass?geometry.targets({clips:project.clips,tracks:project.tracks,markers:project.markers,
      range:project.exportRange,playhead,exclude,kinds:dragUx.snapKinds()}):[];
    return length?geometry.planMove(target,length,project.fps,zoom,snapEnabled,bypass,rows):
      {...geometry.plan(target,project.fps,zoom,snapEnabled,bypass,rows),edge:'start'};
  }
  function snapTo(target,exclude=null,bypass=false,companion=null){
    return snapPlan(target,{exclude:[exclude,companion],bypass}).frame/project.fps;
  }
  // Where media from the bin lands when it is dropped at `time`.
  function assetSnap(asset,time,bypass=false){
    return snapPlan(time,{bypass,length:!asset?0:asset.type==='image'?frameCount(4):availableFrames(asset)});
  }
  function refreshSnapToggle(){
    const toggle=$('timeline-snap');
    if(!toggle)return;
    toggle.setAttribute('aria-pressed',String(snapEnabled));
    toggle.title=tr(snapEnabled?'가까운 클립 경계와 재생 위치에 붙입니다. Shift를 누르면 잠시 건너뜁니다.':'경계에 붙이지 않고 가장 가까운 프레임에 놓습니다.');
    $('timeline-snap-state').textContent=tr(snapEnabled?'켜짐':'꺼짐');
  }
  button('timeline-snap',()=>{
    snapEnabled=!snapEnabled;
    try{localStorage.setItem('cutStudioTimelineSnap',snapEnabled?'1':'0');}catch{}
    refreshSnapToggle();
  });
  window.addEventListener('cutstudio:language',refreshSnapToggle);
  refreshSnapToggle();
  // Ids of the clips that need a node now, or null for all of them.
  function drawnClips(){
    if(project.clips.length<=DRAW_ALL)return null;
    const view=zoomViewport(),focused=document.activeElement?.closest?.('.tl-clip')?.dataset.clipId;
    return timelineZoom.visibleClips(project.clips,timelineZoom.span({...view,scroll:plannedScroll??view.scroll},zoom),
      [...selectedIds(),...drag?.ids??[],focused]);
  }
  // Add and remove clip nodes after scrolling. The nodes that stay keep their focus and state.
  function refreshClipWindow(){
    cancelAnimationFrame(windowFrame);windowFrame=0;
    const ids=drawnClips();if(!ids)return;
    const tracks=new Map(project.tracks.map(t=>[t.id,t])),chosen=new Set(selectedIds()),next=new Map(),added=[];
    let removed=0;
    for(const [id,node] of clipNodes)if(!ids.has(id)){node.remove();clipNodes.delete(id);removed++;}
    for(let i=project.clips.length-1;i>=0;i--){
      const c=project.clips[i],line=laneLines.get(c.trackId);if(!line)continue;
      let node=clipNodes.get(c.id);
      if(!node&&ids.has(c.id)){
        node=createClipNode(c,chosen);added.push([node,c]);
        // Clips keep the project order, and whatever a feature added to the lane stays behind them.
        const last=[...line.children].filter(child=>child.matches('.tl-clip,.tl-overview-clip')).at(-1);
        line.insertBefore(node,next.get(c.trackId)??last?.nextSibling??line.firstChild);
      }
      if(node)next.set(c.trackId,node);
    }
    for(const [node,c] of added)announceClipNode(node,c,tracks.get(c.trackId));
    if(removed||added.length)features.emit('timelineWindow',{ids});
  }
  function scheduleClipWindow(){if(!windowFrame)windowFrame=requestAnimationFrame(refreshClipWindow);}
  $('timeline-scroll')?.addEventListener('scroll',scheduleClipWindow,{passive:true});
  if(window.ResizeObserver&&$('timeline-scroll'))new ResizeObserver(scheduleClipWindow).observe($('timeline-scroll'));
  // The focused timeline control, as a function that finds it again after a redraw.
  function keptFocus(root){
    const at=document.activeElement,clipId=at?.closest?.('.tl-clip')?.dataset.clipId;
    if(!at||at===root||!root.contains(at))return null;
    if(clipId)return ()=>clipNodes.get(clipId);
    const trackId=at.closest('.tl-track')?.dataset.trackId,box=()=>trackId?laneLines.get(trackId)?.parentNode:root.firstElementChild;
    const alike=node=>node.tagName===at.tagName&&node.id===at.id&&node.classList[0]===at.classList[0]&&node.dataset.markerId===at.dataset.markerId;
    const find=()=>[...box()?.querySelectorAll('*')??[]].filter(alike),index=find().indexOf(at);
    return ()=>find()[index];
  }
  // Scroll a clip into view and focus it. Clips in the overview cannot take the focus, so the zoom gets it.
  function revealClip(id){
    const c=project.clips.find(x=>x.id===id),row=laneLines.get(c?.trackId)?.parentNode,scroll=$('timeline-scroll');
    if(!row)return;
    const from=c.start*zoom,to=from+c.duration*zoom,space=scroll.clientWidth-HEADER;
    if(from<scroll.scrollLeft||to>scroll.scrollLeft+space)scroll.scrollLeft=from<scroll.scrollLeft||to-from>space-24?from-24:to-space+24;
    scroll.scrollTop=limit(scroll.scrollTop,row.offsetTop+row.offsetHeight-scroll.clientHeight,row.offsetTop);
    refreshClipWindow();
    const node=clipNodes.get(id);
    (node?.matches('.tl-clip')?node:$('timeline-zoom'))?.focus({preventScroll:true});
  }
  function createRuler({extent,every,grid,overview}){
    const ruler=el('div','tl-ruler'),line=el('div','tl-line');ruler.append(el('div','tl-label',tr('시간')),line);
    line.style.setProperty('--second',grid+'px');
    for(let t=0;t<=extent;t+=every){const tick=el('span','tl-tick',shortTime(t));tick.style.left=t*zoom+'px';line.append(tick);}
    line.addEventListener('pointerdown',ev=>{
      if(ev.button!==0||timelineScrubbing)return; timelineScrubbing=true;stop();setTime(cutAt(ev,line));
      const move=e=>setTime(cutAt(e,rulerLine));
      const end=()=>{timelineScrubbing=false;document.removeEventListener('pointermove',move);document.removeEventListener('pointerup',end);document.removeEventListener('pointercancel',end);window.removeEventListener('blur',end);};
      document.addEventListener('pointermove',move);document.addEventListener('pointerup',end);document.addEventListener('pointercancel',end);window.addEventListener('blur',end,{once:true});
    });
    const over=project.exportRange||{};
    if(Number.isFinite(over.in)&&Number.isFinite(over.out)&&over.out>over.in){
      const band=el('span','tl-range');band.style.left=(over.in*zoom)+'px';band.style.width=((over.out-over.in)*zoom)+'px';line.append(band);
    }
    for(const m of project.markers||[]){
      if(overview){
        const mark=el('span','tl-overview-marker');mark.style.left=(m.time*zoom)+'px';mark.setAttribute('aria-hidden','true');line.append(mark);continue;
      }
      const pin=el('button','tl-marker-pin');pin.type='button';pin.style.left=(m.time*zoom)+'px';pin.dataset.markerId=m.id;pin.title=m.name+' · '+timecode(m.time);pin.setAttribute('aria-label',pin.title);
      pin.addEventListener('pointerdown',ev=>ev.stopPropagation());pin.addEventListener('click',()=>{stop();setTime(m.time);});
      line.append(pin);
    }
    return {ruler,line};
  }
  function createTrackRow(t,{grid,overview,heightBinding}){
    const heightProject=project.id,root=$('timeline');
    const row=el('div','tl-track');row.dataset.trackId=t.id;row.dataset.trackType=t.type;row.classList.toggle('is-active',activeTrack===t.id);row.classList.toggle('is-locked',!!t.locked);
    const head=el('div','tl-label');
    const name=el('button','tl-track-name',t.name);name.type='button';name.title=t.psdRaster?.folderPath?.length?tr('PSD 폴더: {0}',t.psdRaster.folderPath.map(f=>f.name).join(' / ')):t.psdRaster?.folder?tr('PSD 폴더: {0}',t.psdRaster.folder.name):tr(t.locked?'트랙 잠금':'활성 트랙 선택');name.addEventListener('click',()=>{activeTrack=t.id;select(null);});
    const mute=el('button','tl-track-mute',t.type==='audio'?(t.muted?'◌':'♫'):(t.muted?'◌':'◉'));mute.type='button';mute.title=t.muted?tr('켜기'):tr('끄기');mute.setAttribute('aria-label',t.name+' '+mute.title);mute.setAttribute('aria-pressed',String(t.muted));
    // Saving replaces the project objects, so the handlers look the track up again.
    const live=()=>project.tracks.find(x=>x.id===t.id);
    mute.addEventListener('click',()=>{if(live())mutate(()=>{const track=live();track.muted=!track.muted;},t.muted?['트랙 켜기','Turn track on']:['트랙 끄기','Turn track off']);});
    head.append(name,mute);
    window.CutStudioTimelineTrackHeight?.mount(head,row,heightBinding,t.id,t.name,locale()==='en-US'?'en':'ko',
      ()=>!drag&&!timelineScrubbing&&!root.querySelector('.tl-line.is-drop')&&project.id===heightProject&&project.tracks.some(track=>track.id===t.id));
    const line=el('div','tl-line');
    line.style.setProperty('--second',grid+'px');
    line.addEventListener('click',ev=>{if(suppressClick||ev.target.closest('.tl-clip')||features.filter('laneClick',false,{event:ev,track:live()??t,time:cutAt(ev,line)}))return;stop();if(!overview){activeTrack=t.id;select(null);}setTime(cutAt(ev,line));});
    line.addEventListener('dragover',ev=>{
      if(!ev.dataTransfer.types.includes('application/x-cut-asset'))return;
      ev.preventDefault();const accepted=dragUx.assetOver(ev,live()??t,line,overview);
      if(overview){ev.dataTransfer.dropEffect='none';return;}
      ev.dataTransfer.dropEffect=accepted?'copy':'none';
    });
    line.addEventListener('drop',ev=>{
      ev.preventDefault();const id=ev.dataTransfer.getData('application/x-cut-asset');if(!id)return;
      if(timelineZoom.overview(zoom,project.fps)){notify('확대 후 타임라인에서 직접 편집하세요.',true);return;}
      addAsset(id,assetSnap(project.assets.find(a=>a.id===id),cutAt(ev,line),ev.shiftKey).frame/project.fps,live());
    });
    row.append(head,line);return {row,head,line};
  }
  function clipSuffix(c){
    const en=locale()==='en-US';
    return c.frameInterpolation?' · '+(c.ratePercent/100)+'× '+(en?'Motion (export only)':'모션 보간 (내보내기 전용)'):c.curveHold?' · '+(en?'Speed curve + hold (silent)':'속도 곡선 + 정지 (무음)'):c.curveAudio?' · '+(en?'Speed curve + audio':'속도 곡선 + 소리'):c.speedCurve?' · '+(en?'Speed curve (silent)':'속도 곡선 (무음)'):c.reverseAudio?' · '+(en?'Reverse + audio (export only)':'영상 역재생 + 소리 (내보내기 전용)'):c.reverseVideo?' · '+(en?'Reverse':'역재생'):c.freezeAt!=null?' · '+(en?'Freeze':'정지'):c.ratePercent?' · '+c.ratePercent/100+'×':'';
  }
  function createClipNode(c,chosen){
    const hit=timelineZoom.interaction(zoom,project.fps,c.duration);
    if(!hit.keyboard){
      // Accurate-width visual only: no minimum width, focus, handlers,
      // trim handles or clip hitboxes in the low-resolution overview.
      const bar=el('span','tl-overview-clip kind-'+c.kind);bar.dataset.overviewClipId=c.id;bar.style.left=(c.start*zoom)+'px';bar.style.width=hit.width+'px';
      bar.classList.toggle('is-selected',chosen.has(c.id));bar.setAttribute('aria-hidden','true');clipNodes.set(c.id,bar);return bar;
    }
    const clip=el('div','tl-clip kind-'+c.kind+' clip-'+c.kind);
    if(!hit.pointer)clip.classList.add('tl-keyboard-only');
    clip.dataset.clipId=c.id;clip.dataset.kind=c.kind;clip.tabIndex=0;
    clip.setAttribute('role','button');clip.setAttribute('aria-label',label(c)+' '+timecode(c.start)+(hit.pointer?'':' · '+tr('짧은 클립: 키보드로 선택하세요.')));clip.title=label(c)+' · '+timecode(c.start);
    clip.style.left=(c.start*zoom)+'px';clip.style.width=hit.width+'px';
    clip.classList.toggle('is-selected',chosen.has(c.id));
    if(groupOf(c))clip.dataset.clipGroup=groupOf(c).id;
    clip.classList.toggle('is-av-partner',!!c.avPeerId&&selected===c.avPeerId);
    if(c.avPeerId)clip.dataset.avLinked='true';
    const title=el('span','tl-clip-label',label(c)+clipSuffix(c));
    if(hit.pointer)clip.append(el('i','tl-edge start'),title,el('i','tl-edge end'));
    else clip.append(title);
    const goToStart=()=>{const live=project.clips.find(x=>x.id===c.id);if(live)setTime(live.start);};
    clip.addEventListener('keydown',ev=>{if(ev.key==='Enter'){ev.preventDefault();select(c.id);goToStart();}});
    if(hit.pointer){
      clip.addEventListener('dblclick',goToStart);
      clip.addEventListener('pointerdown',ev=>pressClip(ev,c.id));
    }
    clipNodes.set(c.id,clip);return clip;
  }
  // The node is in the document from here on, so features can measure it.
  function announceClipNode(node,c,track){
    if(!node.matches('.tl-clip'))return;
    const pointer=!node.classList.contains('tl-keyboard-only');
    if(pointer&&!retimed(c))window.CutStudioWaveform?.mount(node,c,sourceOf(c));
    features.emit('clipNode',{node,clip:c,track,pointer});
  }
  function renderTimeline() {
    const root=$('timeline');if(!root)return;
    // Measure while the old rows are still there: an empty timeline would lose the scroll position.
    const extent=desiredExtent(),overview=timelineZoom.overview(zoom,project.fps),focus=keptFocus(root),drawn=drawnClips();
    const every=timelineZoom.tickSpacing(zoom),grid=(zoom<16?every:1)*zoom,chosen=new Set(selectedIds());
    clipNodes.clear();laneLines.clear();
    const {ruler,line}=createRuler({extent,every,grid,overview});rulerLine=line;
    const heightProject=project.id,heightBinding=trackHeightView?.bind(heightProject,project.tracks.map(t=>t.id));
    const rows=[...project.tracks].reverse().map(t=>{
      const parts=createTrackRow(t,{grid,overview,heightBinding}),clips=project.clips.filter(c=>c.trackId===t.id&&(!drawn||drawn.has(c.id)));
      laneLines.set(t.id,parts.line);
      return {...parts,track:t,nodes:clips.map(c=>{const node=createClipNode(c,chosen);parts.line.append(node);return [node,c];})};
    });
    marker=el('div','tl-playhead');marker.append(el('i','tl-playhead-handle'));
    root.style.width=(HEADER+extent*zoom)+'px';root.classList.toggle('timeline-overview',overview);
    root.replaceChildren(ruler,...rows.map(parts=>parts.row),marker);
    features.emit('ruler',{line,zoom,extent,overview,every});
    for(const {row,head,line:lane,track,nodes} of rows){
      for(const [node,c] of nodes)announceClipNode(node,c,track);
      features.emit('trackRow',{row,head,line:lane,track,overview});
    }
    moveMarker();refreshZoomControls();
    features.emit('timeline',{root,zoom,overview,extent});
    focus?.()?.focus({preventScroll:true});
  }
  // More room on the right while a drag scrolls there.
  function growTimeline(){
    const end=desiredExtent();if(end>=UPPER_TIME)return;
    zoomExtentAnchor=Math.min(UPPER_TIME,end+$('timeline-scroll').clientWidth/2/zoom);renderTimeline();
  }
  // The track at a height in the window. Sideways the pointer may be anywhere, because the view scrolls along.
  function laneAt(y){
    const inside=box=>{const r=box.getBoundingClientRect();return y>=r.top&&y<r.bottom;};
    if(!inside($('timeline-scroll'))||rulerLine&&inside(rulerLine))return null;
    for(const [id,line] of laneLines)if(inside(line))return id;
    return null;
  }
  // Put the drawn clips where the project has them now, without a redraw.
  function placeClips(){
    for(const c of project.clips){
      const node=clipNodes.get(c.id),line=laneLines.get(c.trackId);if(!node||!line)continue;
      if(node.parentNode!==line){const focused=node===document.activeElement;line.append(node);if(focused)node.focus({preventScroll:true});}
      const left=c.start*zoom+'px',width=c.duration*zoom+'px';
      if(node.style.left!==left)node.style.left=left;
      if(node.style.width!==width)node.style.width=width;
    }
    refreshClipWindow();
  }
  // What the monitor shows at the playhead. A drag repaints it only when this changes.
  const shownClips=()=>project.clips.filter(c=>c.start<=playhead&&playhead<c.start+c.duration)
    .map(c=>[c.id,c.trackId,c.start,c.duration,c.sourceIn].join()).join('|');
  const clipSpan=c=>({start:frameCount(c.start),length:frameCount(c.duration),source:frameCount(c.sourceIn)});
  // Guides shared by every edit on the timeline. `rows` holds {id,before,after} spans in frames,
  // `mode` is one of move, start, end, roll, slip and slide.
  function showEdit(point,{mode,rows,delta=0,hit=null,at=null,lane=null,error=null,notes=[]}){
    const fps=project.fps,clipOf=id=>project.clips.find(c=>c.id===id),text=(ko,en)=>locale()==='en-US'?en:ko;
    const joined=(a,b)=>[[a,b],[b,a]].some(([x,y])=>x.transition?.fromId===y.id||x.audioCrossfade?.fromId===y.id);
    const ids=new Set(rows.map(row=>row.id)),boxes=[],lines=[];
    const rowsShown=rows.map(row=>{const c=clipOf(row.id);return {...row,timed:c.kind==='video'||c.kind==='audio',clip:c};});
    const box=(trackId,span,kind,name)=>{const place=laneLines.get(trackId)&&dragUx.placeOf(laneLines.get(trackId));
      if(place)boxes.push({left:place.left+span.start*zoom,top:place.top+4,width:span.length*zoom,height:place.height-8,kind,text:name});};
    for(const row of rowsShown){
      if(row.ghost!==false&&JSON.stringify(row.before)+row.trackId!==JSON.stringify(row.after)+row.clip.trackId)
        box(row.trackId??row.clip.trackId,row.before,'origin',text('원래 위치','Original position'));
      if(error)continue;
      const near=project.clips.filter(c=>c.trackId===row.clip.trackId&&!ids.has(c.id)&&!joined(c,row.clip)).map(c=>({...clipSpan(c),id:c.id}));
      for(const other of dragUx.overlaps(row.after,near))lines.push({note:true,text:text('‘'+label(clipOf(other.id)).slice(0,24)+'’ 클립과 '+other.frames+'프레임 겹쳐요','Overlaps “'+label(clipOf(other.id)).slice(0,24)+'” by '+other.frames+' frames')});
    }
    if(error&&lane&&hit)box(lane,{start:hit.frame,length:rows[0].before.length},'refused',text('놓을 수 없음','Cannot drop'));
    dragUx.ghosts(boxes);
    dragUx.lanes(lane&&(error||lane!==rows[0].trackId)&&laneLines.has(lane)?[{line:laneLines.get(lane),ok:!error,text:error?text('여기에는 놓을 수 없어요','Cannot drop here'):text('여기로 이동','Move here')}]:[]);
    const match=!error&&hit?.match,target=match?dragUx.snapLabel(match):'';
    dragUx.guide(match?HEADER+match.position*zoom:at!==null&&!error?HEADER+at*zoom:null,target,match?'snap':'cut');
    if(error)dragUx.tip(point.clientX,point.clientY,[text('적용할 수 없어요: ','Cannot apply: ')+dragUx.word(error)],'refused');
    else dragUx.tip(point.clientX,point.clientY,[...dragUx.editLines({mode,rows:rowsShown,delta,time:n=>timecode(n/fps),text}),
      ...(target?[text('붙음: ','Snapped to: ')+target]:[]),...notes.map(note=>({note:true,text:note})),...lines]);
    if(error)dragUx.monitor.hide();
    else dragUx.monitor.show(dragUx.editFrames({mode,rows:rowsShown}).map(row=>({...row,asset:clipOf(row.id).kind==='video'?sourceOf(clipOf(row.id)):null})),fps);
  }
  function pressClip(ev,id){
    // Moving the focus first commits a value that is still being typed, and that may redraw the timeline.
    clipNodes.get(id)?.focus({preventScroll:true});
    const clip=project.clips.find(c=>c.id===id),node=clipNodes.get(id);
    // A feature may take over the press, for example for another edit mode.
    if(!clip||!node||features.filter('clipPointerDown',false,{event:ev,clip,node}))return;
    // Control with a click opens the context menu on a Mac.
    if(!(ev.ctrlKey&&/^Mac/.test(navigator.platform)))beginClipDrag(ev,id);
  }
  // `mode` and `ripple` come from an edit tool. Otherwise the pressed edge and the ripple switch decide.
  function beginClipDrag(ev,id,{mode:asked=null,ripple:rippling=null}={}) {
    const c=project.clips.find(x=>x.id===id);
    if(!c||ev.button!==0||drag||!timelineZoom.interaction(zoom,project.fps,c.duration).pointer)return;
    ev.preventDefault();ev.stopPropagation();stop();select(id);
    if(clipLocked(c))return;
    const side=ev.target.closest?.('.tl-edge'),mode=asked??(side?side.classList.contains('start')?'start':'end':'move');
    if(mode!=='move'&&c.stabilization){preserveStabilization();return;}
    if(mode!=='move'&&blockFrameMask(c)){warnFrameMask();return;}
    if(mode!=='move'&&retimed(c)){retimeBlocked();return;}
    const mate=peerOf(c);
    if(c.avPeerId){
      if(mode!=='move'){notify(avError.linked,true);return;}
      if(!mate||trackLocked(mate.trackId)){notify(mate?avError.locked:avError.window,true);return;}
    }
    const fps=project.fps,max=UPPER_TIME*fps,ripple=mode!=='move'&&(rippling??!!$('ripple-trim')?.checked);
    const available=c.kind==='image'||c.kind==='text'?null:availableFrames(sourceOf(c));
    const before=clone(c),was=clipSpan(c),mateWas=mate&&clipSpan(mate),others=project.clips.filter(x=>x!==c).map(x=>[x,x.start]);
    const home=project.tracks.find(t=>t.id===before.trackId);
    const bound=mode==='move'&&project.clips.some(x=>[x.transition,x.audioCrossfade].some(rule=>rule&&(x.id===id||rule.fromId===id)));
    const restoreClips=()=>{Object.assign(c,before);for(const [x,start] of others)x.start=start;};
    let undoState=null,error=null,shown='';
    function update(point){
      restoreClips();error=null;
      const exclude=[id,mate?.id],notes=[];let hit,lane=null,fits=true;
      if(mode==='move'){
        lane=laneAt(point.clientY);hit=snapPlan(before.start+point.dx/zoom,{exclude,bypass:point.shift,length:was.length});
        const start=limit(hit.frame,0,max-was.length),target=project.tracks.find(t=>t.id===lane);
        const problem=mate?lane!==c.trackId?'track':linkedError(c,mate,start):dragUx.laneError({track:target,kind:c.kind,from:home,bound});
        error=problem?(mate?avError:dragUx.LANE_ERRORS)[problem]:null;fits=start===hit.frame;
        if(!error){c.start=start/fps;if(mate)mate.start=c.start;else c.trackId=lane;}
      }else{
        const edge=mode==='start'?was.start:was.start+was.length,aim=edge/fps+point.dx/zoom;
        // A ripple trim keeps the start in place, so its edge may be pulled past the sequence start.
        hit=ripple&&aim<0?{frame:frameCount(aim),match:null}:snapPlan(aim,{exclude,bypass:point.shift});
        const after=dragUx.trimSpan({side:mode,before:was,wanted:hit.frame,max,available,ripple});
        const actual=mode==='end'?after.start+after.length:was.start+was.length-after.length;
        fits=actual===hit.frame;
        const stopped=dragUx.stopReason({side:mode,wanted:hit.frame,actual,after,available});
        if(stopped)notes.push(dragUx.word(dragUx.STOPS[stopped]));
        Object.assign(c,{start:after.start/fps,duration:after.length/fps,sourceIn:after.source/fps});
        if(ripple){
          const plan=ripplePlan(before,after.length);error=plan.error??null;
          if(error)Object.assign(c,before);else for(const [peer,start] of plan.changes)peer.start=start;
          if(plan.changes?.length)notes.push(locale()==='en-US'?plan.changes.length+' later clips move along':'뒤 클립 '+plan.changes.length+'개가 함께 이동해요');
        }
      }
      normaliseClip(c);placeClips();
      clipNodes.get(id)?.classList.add(mode==='move'?'is-dragging':'is-trimming');
      if(mode==='start')clipNodes.get(id)?.style.setProperty('--trim-shift',(was.source-frameCount(c.sourceIn))/fps*zoom+'px');
      const rows=[{id,trackId:before.trackId,before:was,after:clipSpan(c)}];
      if(mate)rows.push({id:mate.id,trackId:mate.trackId,before:mateWas,after:clipSpan(mate)});
      showEdit(point,{mode,rows,hit:fits||error?hit:null,lane,error,notes});
      const now=shownClips();if(now!==shown&&!dragUx.monitor.visible){shown=now;syncAndDraw(true);}
    }
    dragUx.session({event:ev,ids:[id,mate?.id],cursor:mode==='move'?'grabbing':'ew-resize',grow:growTimeline,update,
      passed:(dx,dy)=>Math.abs(dx)>=(mode==='move'?3:Math.min(3,zoom/fps/2))||Math.abs(dy)>=5,
      start(){undoState=snapshot();shown=shownClips();},
      finish(ok,{moved,reason}){
        if(ok&&!error&&project.clipGroups?.length&&!groups.valid(project))error=groupNotice();
        const edited=ok&&!error&&(c.start!==before.start||c.duration!==before.duration||c.trackId!==before.trackId||c.sourceIn!==before.sourceIn);
        if(edited){
          // Before the step is stored, so that markers which follow ripple edits belong to it.
          const grown=frameCount(c.duration)-was.length,head=mode==='start'?was.start+Math.max(0,-grown):was.start+was.length;
          if(ripple&&grown&&others.some(([x,start])=>x.start!==start))features.emit('ripple',{at:head,delta:grown});
          remember(undoState,mate?['영상·오디오 함께 이동','Move linked clips']:ripple?['리플 트림','Ripple trim']:mode==='move'?['클립 이동','Move clip']:['클립 길이 조절','Trim clip']);
          activeTrack=c.trackId;notify(mate?'영상·오디오를 함께 이동했어요.':ripple?'리플 트리밍으로 뒤 클립을 함께 이동했어요.':mode==='move'?'클립을 이동했어요.':'클립 길이를 바꿨어요.');
        }else restoreClips();
        if(!moved)return;
        if(ok&&error)notify(dragUx.word(error),true);
        else if(!ok)notify(dragUx.word(dragUx.CANCELLED[reason]??dragUx.CANCELLED.escape));
        suppressClick=true;setTimeout(()=>{suppressClick=false;},150);renderTimeline();renderInspector();syncAndDraw(true);
      }});
  }
  let editBrushLayer=()=>{}, vectorEditor=null, regionEditor=null, fillEditor=null, stampEditor=null;
  const stampVisible=d=>d.version===4?d.layer.visible:d.enabled;
  function setStampVisible(clipId,visible,layerId=null){
    const c=project.clips.find(x=>x.id===clipId),d=c?.stampDocument;
    if(!d||layerId&&d.layer?.id!==layerId||clipLocked(c)||stampVisible(d)===visible)return;
    mutate(()=>{
      c.stampDocument=d.version===4?{...d,layer:{...d.layer,visible}}:{...d,enabled:visible};
      c.assetId=visible?d.rasterId:d.originalId;
    },['리터칭 표시 변경','Change retouch visibility']);
  }
  function createRetouchLayer(clipId){
    const c=project.clips.find(x=>x.id===clipId),d=c?.stampDocument;
    if(!d||d.version===4||clipLocked(c))return;
    const operations=d.version===3?clone(d.operations):[{mode:d.version===2?'healing':'clone',enabled:true,
      source:[...d.source],target:[...d.target],radius:d.radius}];
    mutate(()=>{c.stampDocument={version:4,originalId:d.originalId,rasterId:d.rasterId,operations,
      layer:{id:uid(),name:tr('리터칭 레이어'),visible:stampVisible(d)}};},['리터칭 레이어로 전환','Convert to retouch layer']);
  }
  const storedImageRef=(c,id)=>c.linkedSource?.originalId===id||(c.stampDocument&&[c.stampDocument.originalId,c.stampDocument.rasterId].includes(id));
  const stampClip=c=>c?.kind==='image'&&!c.vectorDocument&&!c.brushDocument&&!c.fillDocument&&!c.regionDocument;
  function renderLinkedSource(clip){
    $('linked-source')?.remove();
    if(!stampClip(clip)||clip.stampDocument)return;
    const original=clip.linkedSource?project.assets.find(a=>a.id===clip.linkedSource.originalId):sourceOf(clip);
    if(!original||Math.min(original.width,original.height)<1||Math.max(original.width,original.height)>1920)return;
    const panel=el('fieldset','source-link-panel');panel.id='linked-source';
    panel.append(el('legend',null,tr('연결 이미지 소스')));
    if(!clip.linkedSource){
      const button=el('button','edit-brush-layer',tr('편집 가능한 소스 연결'));button.type='button';button.id='source-link-enable';
      button.addEventListener('click',()=>{
        const current=project.clips.find(c=>c.id===clip.id);
        if(!stampClip(current)||current.stampDocument||current.linkedSource||current.assetId!==original.id||clipLocked(current))return;
        mutate(()=>{current.linkedSource={version:1,originalId:original.id};},['소스 연결','Link source']);
      });
      panel.append(button);
    }else{
      panel.append(el('p',null,tr('원본: {0}',original.name)));
      const picker=el('select');picker.id='source-link-picker';picker.setAttribute('aria-label',tr('현재 소스'));
      const matches=project.assets.filter(a=>a.type==='image'&&a.width===original.width&&a.height===original.height);
      for(const a of matches)picker.append(new Option(a.name,a.id));picker.value=clip.assetId;
      const setSource=id=>{
        const current=project.clips.find(c=>c.id===clip.id);
        if(!current?.linkedSource||current.linkedSource.originalId!==original.id||clipLocked(current)||!matches.some(a=>a.id===id)||current.assetId===id)return;
        stop();mutate(()=>{current.assetId=id;},['연결 소스 변경','Change linked source']);
      };
      picker.addEventListener('change',()=>setSource(picker.value));panel.append(picker);
      const reset=el('button','edit-brush-layer',tr('원래 이미지로 복귀'));reset.type='button';reset.id='source-link-reset';
      reset.disabled=clip.assetId===original.id;reset.addEventListener('click',()=>setSource(original.id));panel.append(reset);
      panel.append(el('p',null,tr('같은 크기의 프로젝트 이미지만 선택할 수 있어요. 효과와 위치는 그대로 유지돼요.')));
    }
    $('inspector').append(panel);
  }
  function renderMulticamAngle(clip){
    $('multicam-angle-panel')?.remove();
    const group=clip?.multicamGroup;if(!group||clip.kind!=='video')return;
    const panel=el('fieldset');panel.id='multicam-angle-panel';panel.append(el('legend',null,tr('멀티캠 앵글 다시 선택')));
    const choice=el('select');choice.id='multicam-angle-choice';choice.setAttribute('aria-label',tr('멀티캠 앵글 다시 선택'));
    const inspect=c=>{
      const anchor=c.multicamGroup.angles.find(a=>a.assetId===c.assetId);
      if(!anchor||c.multicamGroup.fps!==project.fps||retimed(c)||c.freezeAt!=null||c.avPeerId||c.audioDetached||c.maskKeys||c.maskFrameEdits||c.maskSimilarity||c.stabilization)return null;
      const offset=Math.round(c.sourceIn*project.fps)-anchor.offsetFrame;
      return {offset,length:Math.round(c.duration*project.fps)};
    };
    const range=inspect(clip);
    const candidate=(row,r)=>{
      const media=project.assets.find(a=>a.id===row.assetId&&a.type==='video');
      if(!r||!media)return null;
      const start=row.offsetFrame+r.offset;
      return start>=0&&start+r.length<=Math.floor(media.duration*project.fps+1e-7)?start:null;
    };
    for(const [i,row] of group.angles.entries()){
      const asset=project.assets.find(a=>a.id===row.assetId);
      const option=new Option((i+1)+'. '+(asset?.name||row.assetId),row.assetId);
      option.disabled=row.assetId!==clip.assetId&&candidate(row,range)===null;
      choice.append(option);
    }
    choice.value=clip.assetId;choice.disabled=!range;
    choice.addEventListener('change',()=>{
      const current=project.clips.find(c=>c.id===clip.id&&c.multicamGroup?.groupId===group.groupId);
      const row=current?.multicamGroup.angles.find(a=>a.assetId===choice.value);
      if(!row||current.assetId===row.assetId||clipLocked(current))return;
      const start=candidate(row,inspect(current));if(start===null)return;
      stop();mutate(()=>{current.assetId=row.assetId;current.sourceIn=start/project.fps;},['멀티캠 앵글 변경','Switch multicam angle']);
      // Source-dependent preview and audio nodes belong to the former angle.
      notify('컷 위치와 길이를 유지한 채 앵글을 바꿨어요.');
    });
    panel.append(choice);
    panel.append(el('p',null,tr(range?'현재 컷 전체를 덮는 앵글만 선택할 수 있어요.':'배속·정지 프레임·분리 오디오·추적 마스크가 있는 컷은 앵글을 바꿀 수 없어요.')));
    $('inspector').append(panel);
  }
  function renderLayerStyle(clip,style='shadow'){
    const outline=style==='outline',gloss=style==='gloss';
    const prefix='layer-'+style, keyName=gloss?'layerGloss':outline?'layerOutline':'layerShadow';
    $(prefix+'-panel')?.remove();
    if(clip?.kind!=='image')return;
    const defaults=gloss?{version:1,enabled:false,opacity:40,position:45,width:45,angle:20}:outline?{version:1,enabled:false,color:'#ffffff',opacity:100,width:4}:{version:1,enabled:false,color:'#000000',opacity:55,x:24,y:18};
    const panel=el('fieldset');panel.id=prefix+'-panel';
    panel.append(el('legend',null,tr(gloss?'레이어 스타일 · 광택':outline?'레이어 스타일 · 외곽선':'레이어 스타일 · 그림자')));
    const d=clip[keyName]??defaults;
    const fields=gloss?[
      ['enabled','광택 켜기','checkbox'],['opacity','광택 강도 (%)','number',0,100],
      ['position','광택 위치 (%)','number',0,100],['width','광택 너비 (%)','number',5,100],
      ['angle','광택 방향 (°)','number',-90,90]
    ]:outline?[
      ['enabled','외곽선 켜기','checkbox'],['color','외곽선 색','color'],
      ['opacity','외곽선 불투명도 (%)','number',0,100],['width','외곽선 두께 (px)','number',1,16]
    ]:[
      ['enabled','그림자 켜기','checkbox'],['color','그림자 색','color'],
      ['opacity','그림자 불투명도 (%)','number',0,100],
      ['x','그림자 X (프레임 px)','number',-256,256],['y','그림자 Y (프레임 px)','number',-256,256]
    ];
    for(const [key,label,type,min,max] of fields){
      const node=el('input');node.type=type;node.id=prefix+'-'+key;
      if(type==='checkbox')node.checked=d[key];
      else {
        node.value=d[key];
        if(type==='number'){node.min=min;node.max=max;node.step=1;}
      }
      node.addEventListener('change',()=>{
        const current=project.clips.find(c=>c.id===clip.id&&c.kind==='image');
        if(!current||clipLocked(current))return;
        const saved=current[keyName]??defaults;
        const value=type==='checkbox'?node.checked:type==='color'?node.value:Math.min(max,Math.max(min,Math.round(node.valueAsNumber)));
        if(type==='number'&&!Number.isFinite(value)){node.value=saved[key];return;}
        if(value===saved[key]){if(type==='number')node.value=value;return;}
        updateClip(current.id,{[keyName]:{...saved,[key]:value}});
      });
      const name=el('label',null,tr(label)+' ');name.append(node);panel.append(name);
    }
    panel.append(el('p',null,tr('미리보기와 정지 프레임에서 지원합니다. 영상과 PNG 시퀀스는 추가 효과 없이 배치한 일반 PNG 클립에서만 지원합니다.')));
    $('inspector').append(panel);
  }
  const frei0rPreviewUrl=(a,c)=>frei0rStrictRecord(c)&&a.type==='video'
    ?'/api/frei0r-video-strict/'+project.fps+'/'+encodeURIComponent(a.id)+'/'+encodeURIComponent(frei0rStrictRecord(c).requiredSourceSha256)
    :(a.type==='video'?'/api/frei0r-video/'+project.fps+'/':'/api/frei0r-still/')+encodeURIComponent(a.id);
  function frei0rPreview(c,a){return frei0rVideoActive(c)||c.frei0rStillInvert?frei0rPreviewUrl(a,c):null;}
  const plainFreiStill=(c,a)=>['image','video'].includes(c?.kind)&&!!a&&(c.kind!=='video'||(!a.proxyUrl&&
      (c.ratePercent??100)===100&&c.freezeAt==null&&(!c.maskShape||c.maskShape==='none')&&
      !['reverseVideo','reverseAudio','speedCurve','frameInterpolation','angleGroup','multicamGroup','fadeIn','fadeOut','audioDetached'].some(k=>c[k])))&&(!c.blendMode||c.blendMode==='normal')&&
      !['linkedSource','stampDocument','regionDocument','vectorDocument','brushDocument','fillDocument','trackMatte',
        'layerShadow','layerOutline','layerGloss','transition','stabilization','lutId','maskCompound','maskKeys',
        'motionKeys','transformKeys'].some(k=>c[k]&&(typeof c[k]!=='object'||Object.keys(c[k]).length))&&
      !(c.effects?.length)&&[a.width,a.height].every(v=>Number.isInteger(v)&&v>=8&&v<=512&&v%8===0);
  function renderFrei0rStill(c){
    $('frei0r-still-panel')?.remove();
    if(!['image','video'].includes(c?.kind))return;
    const a=sourceOf(c),video=c.kind==='video', key=video?'frei0rVideoInvert':'frei0rStillInvert';
    const enabled=video?frei0rVideoActive(c):c[key]===true;
    const invertPatch=on=>({[key]:video&&frei0rStrictRecord(c)?{...frei0rStrictRecord(c),enabled:on}:on});
    if(!a||!enabled&&!(video?/\.(mp4|m4v)$/i:/\.png$/i).test(a.name??''))return;
    const simple=plainFreiStill(c,a);
    const panel=el('section','ceiSection');panel.id='frei0r-still-panel';
    const text=(ko,en)=>locale()==='en-US'?en:ko;
    panel.append(el('h3',null,text('Frei0r 색 반전','Frei0r RGB inversion')));
    const field=el('label',null,text('클립에 반전 적용','Invert this clip')),toggle=el('input');
    toggle.type='checkbox';toggle.id='frei0r-still-toggle';toggle.checked=enabled;
    toggle.disabled=!simple&&!toggle.checked;field.prepend(toggle);
    const status=el('p');status.id='frei0r-still-status';status.setAttribute('role','status');
    status.textContent=text('등록된 Invert0r만 사용하며 원본은 그대로예요.','Uses only registered Invert0r; the source remains unchanged.');
    if(!simple&&video)status.textContent=text('다른 효과가 없는 짧은 SDR MP4/M4V만 지원해요.','Only short eligible SDR MP4/M4V without other effects is supported.');
    else if(!simple)status.textContent=text('다른 효과가 없는 8픽셀 격자의 작은 PNG에서만 사용할 수 있어요.','Use an eligible small PNG still without other effects.');
    toggle.addEventListener('change',async()=>{
      if(!toggle.checked){updateClip(c.id,invertPatch(false));return;}
      const pid=project.id, rev=revision;
      toggle.checked=false;toggle.disabled=true;
      status.textContent=text('등록된 효과로 미리보기를 만드는 중…','Preparing native effect preview…');
      let url=null;
      try{
        const response=await fetch(frei0rPreviewUrl(a,c),{cache:'no-store'});
        if(!response.ok)throw Error('native preview unavailable');
        url=URL.createObjectURL(await response.blob());
        if(video){
          const media=document.createElement('video');media.preload='auto';
          await new Promise((resolve,reject)=>{
            const timer=setTimeout(()=>reject(Error('preview timeout')),5000);
            media.onloadeddata=()=>{clearTimeout(timer);resolve();};
            media.onerror=()=>{clearTimeout(timer);reject(Error('preview decode'));};
            media.src=url;
          });
          if(media.videoWidth!==a.width||media.videoHeight!==a.height)throw Error('size');
          if(project.id!==pid||selected!==c.id||revision!==rev)return;
          updateClip(c.id,invertPatch(true));return;
        }
        const image=new Image();image.src=url;await image.decode();
        if(image.naturalWidth!==a.width||image.naturalHeight!==a.height)throw Error('size');
        if(project.id!==pid||selected!==c.id||revision!==rev)return;
        updateClip(c.id,{frei0rStillInvert:true});
      }catch{
        status.textContent=text('등록된 작업기를 확인하지 못해 적용하지 않았어요.','The registered worker could not apply the effect. No change was made.');
      }finally{if(url)URL.revokeObjectURL(url);toggle.disabled=false;}
    });
    panel.append(field,status);$('inspector').append(panel);
  }
  function curveAuditionRecipe(c){
    if(!c?.curveAudio||!c.speedCurve||c.curveHold)return null;
    const fps=project.fps;
    return {assetId:c.assetId,fps,inFrame:Math.round(c.sourceIn*fps),
      frames:Math.round(c.duration*fps),speedCurve:c.speedCurve};
  }
  const curveAuditionKey=(c,recipe=curveAuditionRecipe(c))=>recipe?JSON.stringify([project.id,c.id,recipe]):null;
  function stopCurveAudition(){
    const current=curveAuditionNode;if(!current)return;
    curveAuditionNode=null;
    try{current.source.stop();}catch{}
    current.source.disconnect();current.gain.disconnect();
  }
  function clearCurveAudition(){
    stopCurveAudition();curveAudition=null;
    curveAuditionRequest?.abort();curveAuditionRequest=null;
  }
  function renderCurveAudition(clip){
    $('curve-audition-panel')?.remove();
    const recipe=curveAuditionRecipe(clip);if(!recipe)return;
    const section=el('section','ceiSection'),btn=el('button');
    section.id='curve-audition-panel';btn.id='prepare-curve-audio';btn.type='button';
    const en=locale()==='en-US', key=curveAuditionKey(clip,recipe);
    const info=el('p');info.setAttribute('role','status');
    info.textContent=en?'Only this clip, until changed or reopened. Preview uses normal forward playback.':
      '이 클립만 준비해요. 편집 내용을 바꾸거나 다시 열면 해제되며, 정방향 1배속으로 들을 수 있어요.';
    btn.textContent=curveAudition?.key===key?(en?'Curve audio ready':'곡선 소리 준비됨'):
      curveAuditionRequest?(en?'Preparing curve audio…':'곡선 소리 준비 중…'):
      (en?'Prepare curve audio preview':'곡선 소리 미리듣기 준비');
    btn.disabled=!!curveAuditionRequest||curveAudition?.key===key;
    btn.addEventListener('click',async()=>{
      if(curveAuditionRequest||curveAudition?.key===key)return;
      stop();clearCurveAudition();
      const request=new AbortController();curveAuditionRequest=request;renderInspector();
      try{
        const response=await fetch('/api/retime-audition',{method:'POST',signal:request.signal,
          headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(recipe)});
        if(!response.ok)throw Error((await response.json()).error);
        if(response.headers.get('Content-Type')!=='application/octet-stream')throw Error();
        const raw=await response.arrayBuffer();
        if(curveAuditionRequest!==request||curveAuditionKey(project.clips.find(c=>c.id===clip.id))!==key)return;
        const samples=recipe.frames*48000/recipe.fps;
        if(raw.byteLength!==samples*8||samples>144000)throw Error();
        const view=new DataView(raw), left=new Float32Array(samples),right=new Float32Array(samples);
        for(let n=0;n<samples;n++){
          left[n]=view.getFloat32(n*8,true);right[n]=view.getFloat32(n*8+4,true);
        }
        curveAudition={clip:clip.id,key,left,right,buffer:null};
      }catch(e){
        if(e.name!=='AbortError')notify(e.message||(en?'Curve audio preview failed.':'곡선 소리를 준비하지 못했어요.'),true);
      }finally{
        if(curveAuditionRequest===request){curveAuditionRequest=null;renderInspector();}
      }
    });
    section.append(btn,info);$('inspector').append(section);
  }
  function renderInspector(){
    for(const id of ['region-edit','stamp-edit','stamp-toggle','stamp-layer-promote'])$(id)?.remove();
    $('clip-group-inspector')?.remove();
    const chosen=project.clips.find(c=>c.id===selected),group=groupOf(chosen);
    const clip=chosen&&!trackLocked(chosen.trackId)&&!group?chosen:null;
    inspector?.render(project,clip?.id);
    renderMaskFailure(clip);
    renderLinkedSource(clip);
    renderMulticamAngle(clip);
    renderLayerStyle(clip);
    renderLayerStyle(clip,'outline');
    renderLayerStyle(clip,'gloss');
    window.CutStudioMotion?.render($('inspector'),clip,()=>playhead,updateClip);
    window.CutStudioMaskFrames?.render($('inspector'),clip,project.fps,()=>playhead,updateClip);
    window.CutStudioCompoundMask?.render($('inspector'),clip,updateClip);
    window.CutStudioStabilization.render($('inspector'),clip,project.fps,stabilizeClip,updateClip);
    window.CutStudioTrackMatte.render($('inspector'),project,clip,updateClip);
    window.CutStudioTransformKeys?.render($('inspector'),clip,()=>playhead,updateClip);
    window.CutStudioFx?.render($('inspector'),clip,updateClip,project.fps,project.assets.find(a=>a.id===clip?.assetId),project.stillWorkingColor);
    renderFrei0rStill(clip);
    window.CutStudioPhotoGallery?.render($('inspector'),clip,()=>{const a=clip&&sourceOf(clip);return a?previewSource(a):null;},updateClip);
    window.CutStudioPresets?.render($('inspector'),clip,updateClip);
    window.CutStudioEffectPackages?.render($('inspector'),clip,updateClip);
    window.CutStudioTransitions?.render($('inspector'),clip,project.clips,updateClip,project.tracks,project.fps,project);
    window.CutStudioAudioCrossfade?.render($('inspector'),clip,project.clips,updateClip);
    renderAVLink(clip);
    renderCurveAudition(clip);
    if(clip?.kind==='image'&&!clip.vectorDocument&&!clip.brushDocument&&!clip.fillDocument&&!clip.stampDocument&&!clip.linkedSource&&regionEditor){
      const button=el('button','edit-brush-layer',regionEditor.label());
      button.id='region-edit';button.type='button';button.addEventListener('click',()=>regionEditor.open(clip.id));
      $('inspector').append(button);
    }
    if(stampClip(clip)&&!clip.linkedSource&&stampEditor){
      const b=el('button','edit-brush-layer',stampEditor.label());
      b.id='stamp-edit';b.type='button';b.addEventListener('click',()=>stampEditor.open(clip.id));$('inspector').append(b);
      if(clip.stampDocument){
        const toggle=el('button','edit-brush-layer',stampEditor.toggle(clip.stampDocument));
        toggle.id='stamp-toggle';toggle.type='button';toggle.addEventListener('click',()=>{
          const current=project.clips.find(x=>x.id===clip.id);
          if(current?.stampDocument)setStampVisible(current.id,!stampVisible(current.stampDocument));
        });$('inspector').append(toggle);
        if(clip.stampDocument.version!==4){
          const promote=el('button','edit-brush-layer',tr('리터칭을 레이어 목록에 추가'));promote.id='stamp-layer-promote';promote.type='button';
          promote.addEventListener('click',()=>createRetouchLayer(clip.id));$('inspector').append(promote);
        }
      }
    }
    if(clip?.kind==='image'&&clip.fillDocument&&fillEditor){
      const button=el('button','edit-brush-layer',fillEditor.label());
      button.id='fill-layer-edit';button.type='button';button.addEventListener('click',()=>fillEditor.open(clip.id));
      $('inspector').append(button);
    }
    if(clip?.kind==='image'&&clip.vectorDocument&&vectorEditor){
      const button=el('button','edit-brush-layer',vectorEditor.editLabel());
      button.id='vector-edit';button.type='button';button.addEventListener('click',()=>vectorEditor.open(clip.id));
      $('inspector').append(button);
    }
    if(clip?.kind==='image'&&clip.brushDocument){
      const button=el('button','edit-brush-layer',tr('브러시 획 편집'));
      button.id='paint-edit';button.type='button';button.addEventListener('click',()=>editBrushLayer(clip.id));
      $('inspector').append(button);
    }
    if(group){
      const panel=el('section','ceiSection');panel.id='clip-group-inspector';
      panel.append(el('h3',null,locale()==='en-US'?'Clip group':'클립 그룹'));
      panel.append(el('p','ceiHint',group.members.map(m=>label(project.clips.find(c=>c.id===m.clipId))).join(' · ')),el('p','ceiHint',groupNotice()));
      for(const [text,id] of [[locale()==='en-US'?'Move group':'그룹 이동','clip-batch-move'],[locale()==='en-US'?'Manage groups':'그룹 관리','clip-groups-open']]){
        const b=el('button',null,text);b.type='button';b.addEventListener('click',()=>$(id)?.click());panel.append(b);
      }
      $('inspector').append(panel);
    }
    features.emit('inspector',{root:$('inspector'),clip,group,chosen:chosen??null});
  }
  function renderAll(){
    if(curveAudition&&curveAuditionKey(project.clips.find(c=>c.id===curveAudition.clip))!==curveAudition.key)clearCurveAudition();
    audioMeter?.syncTracks(project.tracks);
    // A feature may draw the live monitor on a smaller canvas; exports never read this size.
    const view=features.filter('previewSize',{width:project.width,height:project.height},project);
    if(preview.width!==view.width)preview.width=view.width;
    if(preview.height!==view.height)preview.height=view.height;
    $('viewer-stage')?.style.setProperty('--video-aspect',project.width+' / '+project.height);
    updateTitle();renderAssets();renderTimeline();renderInspector();renderLayerGroups();undoControls();syncAndDraw(true);
    features.emit('render',{project});
  }
  const IDLE_NATIVE_PLAYERS=8;
  let mediaUse=0;
  function release(el) {
    if(!(el instanceof HTMLImageElement)){el.pause();el.removeAttribute('src');el.load();}
    else el.removeAttribute('src');
  }
  function releaseItem(m){window.CutStudioAudioFX?.release(m);if(m.sourceStage)window.CutStudioAudioFX?.release(m.sourceStage);m.source?.disconnect();m.input?.disconnect();m.gain?.disconnect();release(m.el);}
  function releaseAll(){for(const m of mediaByClip.values())releaseItem(m);mediaByClip.clear();failed.clear();}
  function cleanupMedia(){
    const ids=new Set(project.clips.map(c=>c.id));
    for(const [id,m] of mediaByClip)if(!ids.has(id)){releaseItem(m);mediaByClip.delete(id);failed.delete(id);}
  }
  function sourceMedia(c){
    const a=sourceOf(c);if(!a)return null;
    let m=mediaByClip.get(c.id);
    const rgbOriginal=window.CutStudioAdjustment?.videoRoute(project,c,a)==='original';
    const inverted=c.frei0rStillInvert===true||frei0rVideoActive(c);
    if(m&&m.asset===a.id&&!!m.rgbOriginal===rgbOriginal&&!!m.inverted===inverted){m.used=++mediaUse;return m.el;}
    if(m){releaseItem(m);failed.delete(c.id);}
    const n=document.createElement(c.kind==='image'?'img':c.kind==='audio'?'audio':'video');
    if(c.kind!=='image'){n.preload='auto';n.playsInline=true;}
    n.addEventListener('error',()=>{
      if(mediaByClip.get(c.id)?.el!==n)return;failed.add(c.id);
      notify(inverted?(locale()==='en-US'?'The registered Frei0r preview could not be loaded. The original was not shown.':
        '등록된 Frei0r 미리보기를 읽지 못해 원본을 대신 표시하지 않았어요.'):'이 형식은 브라우저 미리보기에서 읽지 못했어요: {0}',true,a.name);
    });
    for(const event of ['load','loadeddata','seeked'])n.addEventListener(event,()=>{
      if(mediaByClip.get(c.id)?.el!==n)return;
      if(!playing)syncAndDraw(false);
      else if(c.reverseVideo||c.speedCurve||transportRate<0)syncAndDraw(false,null,true);
    });
    n.src=frei0rPreview(c,a)??((c.reverseVideo||c.speedCurve||rgbOriginal)?a.url:previewSource(a));mediaByClip.set(c.id,{el:n,asset:a.id,rgbOriginal,inverted,used:++mediaUse});return n;
  }
  const fadeLevel=(c,t,head,tail)=>{
    const elapsed=t-c.start, left=c.duration-elapsed;
    const fi=Math.min(c[head]||0,c.duration/2), fo=Math.min(c[tail]||0,c.duration/2);
    return Math.min(fi?limit(elapsed/fi,0,1):1,fo?limit(left/fo,0,1):1);
  };
  function mediaTime(asset,clip,t){
    const stabilized=clip.stabilization, time=window.CutStudioRetime.time(clip,t,project.fps,!playing&&asset.reverseSource?.fps===project.fps);
    if(frei0rVideoActive(clip)&&!playing){
      // Chrome may round a rational frame boundary to the preceding microsecond.
      const frame=Math.round((clip.sourceIn+t-clip.start)*project.fps);
      return Math.max(0,Math.min((asset.duration||0)-.001,(frame+.5)/project.fps));
    }
    if(stabilized){
      const n=Math.min(stabilized.offsets.length-1,Math.max(0,Math.floor((time-clip.sourceIn)*stabilized.fps+1e-5)));
      return Math.max(0,Math.min((asset.duration||0)-.001,clip.sourceIn+(n+.5)/stabilized.fps));
    }
    return Math.max(0,Math.min((asset.duration||0)-(retimed(clip) ? .001 : .016),time));
  }
  const rgbVideoWarned=new Set();
  const mosaicWarned=new Set(),outlineWarned=new Set(),glossWarned=new Set(),styledBlendWarned=new Set();
  let styleBlendCanvas;
  function syncAndDraw(force=false,snap=null,decoded=false){
    const draw=snap?.ctx||context, viewCanvas=snap?.ctx.canvas||preview;
    if(!draw)return;
    const t=snap?.time??playhead, active=new Set();
    let diagnostics=0;
    const tracks=Object.fromEntries(project.tracks.map((tr,i)=>[tr.id,{...tr,order:i}]));
    const matteApi=window.CutStudioTrackMatte, matteTracks=matteApi.sourceRefs(project);
    const trScene=project.clips.filter(c=>!matteTracks.has(c.trackId)&&!tracks[c.trackId]?.muted&&(!snap?.trackId||c.trackId===snap.trackId));
    const view=project.clips.filter(c=>!matteTracks.has(c.trackId)&&t>=c.start-.00001&&t<c.start+c.duration-.00001&&!tracks[c.trackId]?.muted&&(!snap?.trackId||c.trackId===snap.trackId))
       .sort((a,b)=>tracks[a.trackId].order-tracks[b.trackId].order);
    // A feature may draw the whole live frame itself, for example from a rendered cache.
    // It then owns the sound too, so the source players stay paused underneath.
    if(!snap&&features.filter('previewOverride',false,{draw,canvas:viewCanvas,time:t,playing,rate:transportRate,force})){
      for(const m of mediaByClip.values())if(m.el instanceof HTMLMediaElement&&!m.el.paused)m.el.pause();
      const empty=$('viewer-empty');if(empty)empty.hidden=project.clips.length>0;
      features.emit('frame',{canvas:viewCanvas,time:t,playing,cached:true});
      return;
    }
    const reverse=!snap&&playing&&transportRate<0;
    if(reverse||!snap&&view.some(c=>c.reverseVideo||c.speedCurve)){
      // Seeking invalidates the current video frame. Keep the preceding canvas
      // until every active clip has decoded a usable frame, then repaint without
      // queuing a new seek in the same callback.
      let waiting=false;
      for(const c of view){
        if(c.kind!=='video'||failed.has(c.id)||!reverse&&!c.reverseVideo&&!c.speedCurve)continue;
        const media=sourceMedia(c), asset=sourceOf(c);
        if(!media||!asset)continue;
        if(media.seeking||media.readyState===0){waiting=true;continue;}
        if(!decoded&&Math.abs(media.currentTime-mediaTime(asset,c,t))>.5/project.fps){
          try{media.currentTime=mediaTime(asset,c,t);waiting=true;}catch{}
        }else if(media.readyState<2)waiting=true;
      }
      if(waiting)return;
    }
    draw.save();
    if(snap?.trackId||snap?.transparent)draw.clearRect(0,0,viewCanvas.width,viewCanvas.height);
    else{draw.fillStyle='#000';draw.fillRect(0,0,viewCanvas.width,viewCanvas.height);}
    // Clip geometry always uses project pixels; the live monitor and small captures use a reduced canvas.
    const sceneW=project.width,sceneH=project.height,reduction=viewCanvas.width/sceneW;
    const effectLimit=reduction<1?Math.min(1280,Math.max(viewCanvas.width,viewCanvas.height)):1280;
    draw.save();if(reduction!==1)draw.scale(reduction,viewCanvas.height/sceneH);
    const crossfades=snap?null:window.CutStudioAudioCrossfade?.intervals(trScene);
    // A track with its own effects is drawn on a transparent layer first.
    const stage=draw,layers=features.filter('trackLayers',null,{draw,canvas:viewCanvas,time:t,snap,view,scale:reduction});
    for(const c of view){
      const draw=layers?.target(c)??stage;
      const a=sourceOf(c), w=sceneW,h=sceneH;
      const fraction=limit((t-c.start)/c.duration,0,1);
      const viz=window.CutStudioTransformKeys?.sample(c.transformKeys,fraction)||{};
      const motion=window.CutStudioMotion?.sample(c.motionKeys,fraction);
      const x=(motion?.x??(c.x+((c.endX??c.x)-c.x)*fraction))*w, y=(motion?.y??(c.y+((c.endY??c.y)-c.y)*fraction))*h;
      const media=c.kind==='text'?null:(snap?snap.media.get(c.id):sourceMedia(c));
      if(!snap && media && media instanceof HTMLMediaElement){
        active.add(c.id);
        const desired=mediaTime(a,c,t);
        const volume=features.filter('clipVolume',c.volume,c,t);
        const audible=playing&&transportRate===1&&!c.reverseVideo&&!c.speedCurve&&c.freezeAt==null&&a.hasAudio&&!c.audioDetached&&volume>0;
        // Browsers do not reliably support negative playbackRate. Reverse uses paused
        // video seeks; silence audio-only assets when shuttling above ordinary speed.
        let native=playing&&!c.reverseVideo&&!c.speedCurve&&c.freezeAt==null&&transportRate>0&&(c.kind!=='audio'||transportRate===1);
        const nativeRate=native?transportRate*window.CutStudioRetime.rate(c):1;
        if(media.playbackRate!==nativeRate){
          try{media.playbackRate=nativeRate;}catch{native=false;}
        }
        if(!native&&!media.paused)media.pause();
        const threshold=native&&!force?Math.max(.12,.11*nativeRate):((retimed(c)||c.stabilization||frei0rVideoActive(c)) ? .003 : .5/project.fps);
        if(!reverse&&media.readyState>0&&!media.seeking&&Math.abs(media.currentTime-desired)>threshold){
          try{media.currentTime=desired;}catch{}
        }
        const overlap=window.CutStudioAudioCrossfade?.envelope(crossfades?.get(c.id),t)??1;
        volumePreview(c,media,audible?fadeLevel(c,t,'audioFadeIn','audioFadeOut')*overlap:0,volume);
        media.muted=!audible;
        if(native&&media.paused&&!failed.has(c.id))media.play()?.catch(()=>{});
      }
      if(c.kind==='audio')continue;
      const transitionState=window.CutStudioTransitions?.begin(draw,c,trScene,t,w,h,tracks,draw!==stage);
      if(transitionState?.match){
        const previous=trScene.find(x=>x.id===c.transition.fromId);
        const api=window.CutStudioMotionMatch;
        const order=tracks[c.trackId].order;
        const lower=trScene.some(x=>x.kind!=='audio'&&tracks[x.trackId]?.order<order&&(x.opacity>0||x.transformKeys?.opacity?.length)&&
          x.start<c.start+c.transition.duration-1e-4&&x.start+x.duration>c.start+1e-4);
        if(!lower&&api.supported(c,previous,project)){
          if(!api.render(draw,media,transitionState,w,h)&&snap)snap.incomplete=true;
          continue;
        }
        if(snap){snap.incomplete=true;continue;}
        if(!mosaicWarned.has(c.id+'-match')){mosaicWarned.add(c.id+'-match');notify(api.warning(),true);}
      }
      if(transitionState?.skip){window.CutStudioTransitions?.end(draw,transitionState,w,h);continue;}
      draw.save();draw.translate(x+(transitionState?.offsetX??0),y+(transitionState?.offsetY??0));draw.rotate((viz.rotation??c.rotation)*Math.PI/180);draw.globalAlpha=snap?.rawOpacityClip===c.id?1:(viz.opacity??c.opacity)*fadeLevel(c,t,'fadeIn','fadeOut')*(transitionState?.opacityFactor??1);
      if(c.kind==='image'&&['multiply','screen','overlay'].includes(c.blendMode))draw.globalCompositeOperation=c.blendMode;
      if(c.kind==='text'){
        const px=Math.max(9,Math.round(c.fontSize*(viz.scale??c.scale)));
        const font=availableTitleFonts.includes(c.fontFamily)?c.fontFamily:availableTitleFonts[0];
        draw.font=font?px+'px "'+font+'"':px+'px sans-serif';draw.textAlign=['left','center','right'].includes(c.textAlign)?c.textAlign:'center';draw.textBaseline='alphabetic';draw.fillStyle=c.color;
        const lines=c.text.replaceAll('\t','    ').split('\n',16),spacing=c.lineSpacing??8;
        lines.forEach((line,i)=>draw.fillText(line,0,px*.32+(i-(lines.length-1)/2)*(px+spacing)));
      }else if((!snap||snap.nativeVector)&&window.CutStudioVector?.drawPlain(draw,c,project,w,h,transitionState)){
        // Native shape traced directly at viewer/still output resolution.
      }else if(media && ((media instanceof HTMLImageElement && media.complete && media.naturalWidth)||
                           (media instanceof HTMLVideoElement && media.readyState>=2 && media.videoWidth))){
        const aw=media.naturalWidth||media.videoWidth,ah=media.naturalHeight||media.videoHeight, size=Math.min(w/aw,h/ah)*(viz.scale??c.scale);
        const l=aw*(c.cropLeft||0),r=aw*(c.cropRight||0),top=ah*(c.cropTop||0), bottom=ah*(c.cropBottom||0);
        const sw=aw-l-r,sh=ah-top-bottom;
        const mask=window.CutStudioMask;
        const maskTime=c.maskSourceSpan?window.CutStudioRetime.stepMaskFraction(c,t,project.fps):
          c.speedCurve&&c.maskKeys?.length?window.CutStudioRetime.curveMaskFraction(c,t,project.fps):fraction;
        const tracked=window.CutStudioMotion?.sample(c.maskKeys,maskTime);
        const combined=c.maskCompound&&window.CutStudioCompoundMask;
        const hasMask=!combined&&((c.maskShape==='polygon'&&c.maskPath?.length>=3)||['ellipse','rectangle'].includes(c.maskShape));
        const corrected=window.CutStudioMaskFrames?.at(c,t,project.fps);
        const mx=corrected?.x??tracked?.x??c.maskX??.5,my=corrected?.y??tracked?.y??c.maskY??.5;
        const soft=hasMask&&mask?.amount(c.maskFeather)>0;
        const origin=c.maskShape==='polygon'&&tracked&&c.maskKeys[0];
        const maskPose={...mask.pose(c.maskSimilarity,fraction),dx:origin?tracked.x-origin.x:0,dy:origin?tracked.y-origin.y:0};
        if(hasMask&&!soft){
          draw.beginPath();
          if(c.maskInvert)draw.rect(-aw*size/2,-ah*size/2,aw*size,ah*size);
          mask.path(draw,c,aw*size,ah*size,mx,my,maskPose);
          draw.clip('evenodd');
        }
        const brightness=viz.brightness??c.brightness;
        const saturation=viz.saturation??c.saturation??1;
        if(brightness||(c.contrast??1)!==1||saturation!==1)
          draw.filter='brightness('+(1+brightness)+') saturate('+saturation+') contrast('+(c.contrast??1)+')';
        let adjusted;
        try{
          const stable=c.stabilization?window.CutStudioStabilization.apply(media,c.stabilization,t-c.start,aw,ah):media;
          const rgb=window.CutStudioAdjustment;
          if(rgb?.videoRoute(project,c,a)==='unsupported'){
            if(snap)snap.incomplete=true;
            if(!snap&&!rgbVideoWarned.has(c.id)){rgbVideoWarned.add(c.id);notify(rgb.videoMessage(),true);}
          }
          adjusted=rgb?.apply(project,c,stable,aw,ah,a)??stable;
          adjusted=features.filter('sourcePicture',adjusted,c,{snap,time:t,width:aw,height:ah,scale:size});
          if(!adjusted)throw Error('The source effects could not be drawn.');
        }
        catch{if(snap)snap.incomplete=true;draw.restore();window.CutStudioTransitions?.end(draw,transitionState,w,h);continue;}
        const graded=c.lutId?window.CutStudioLut?.apply(c.lutId,adjusted,aw,ah,()=>syncAndDraw(true))??adjusted:adjusted;
        const ownEffects=features.filter('clipEffects',c.effects,c,{snap,time:t,fraction});
        const filters=viz.softFocus>0?[...(ownEffects??[]),{type:'keyedSoftFocus',enabled:true,mix:viz.softFocus}]:ownEffects;
        let colored=filters?.length?(window.CutStudioFx?.apply(graded,aw,ah,size,filters,Math.min(w/aw,h/ah)*(c.transformKeys?.scale?1:c.scale),Math.max(0,Math.round((t-c.start)*project.fps)),{fps:project.fps,clip:c,limit:effectLimit})??graded):graded;
        if(snap&&(c.lutId&&graded===adjusted||filters?.some(f=>window.CutStudioFx?.effective(f)??f.enabled!==false)&&colored===graded))snap.incomplete=true;
        if(colored===graded&&ownEffects?.some(f=>f.type==='privacyMosaic'&&f.enabled!==false)){
          // Never draw the unfiltered source if this privacy effect fell back.
          if(!snap&&!mosaicWarned.has(c.id)){
            mosaicWarned.add(c.id);notify('미리보기에서 모자이크를 적용하지 못해 해당 클립을 가렸어요. 정확한 결과는 합성 내보내기로 확인하세요.',true);
          }
          draw.restore();window.CutStudioTransitions?.end(draw,transitionState,w,h);continue;
        }
        if(c.trackMatte){
          const source=matteApi.png(project,c.trackMatte.track,c);
          const m=source&&(snap?snap.media.get(source.id):sourceMedia(source));
          if(m?.complete&&m.naturalWidth){
            try{
              const iw=colored.videoWidth||colored.naturalWidth||colored.width, ih=colored.videoHeight||colored.naturalHeight||colored.height;
              colored=matteApi.apply(colored,m,c.trackMatte.mode,iw,ih,aw*size,ah*size);
            }catch{colored=null;}
          }else colored=null;
          if(!colored){if(snap)snap.incomplete=true;draw.restore();window.CutStudioTransitions?.end(draw,transitionState,w,h);continue;}
        }
        const fx=colored===media?1:colored.width/aw,fy=colored===media?1:colored.height/ah;
        const shadow=c.kind==='image'&&c.layerShadow;
        if(shadow?.enabled&&shadow.opacity>0){
          const rgb=shadow.color.slice(1).match(/../g).map(v=>Number.parseInt(v,16));
          draw.shadowColor='rgba('+rgb.join(',')+','+(shadow.opacity/100)+')';
          draw.shadowBlur=0;draw.shadowOffsetX=shadow.x*reduction;draw.shadowOffsetY=shadow.y*reduction;
        }
        const outline=c.kind==='image'&&c.layerOutline;
        const gloss=c.kind==='image'&&c.layerGloss;
        const activeStyle=d=>d?.enabled&&d.opacity>0;
        const groupStyle=['multiply','screen','overlay'].includes(c.blendMode)&&[shadow,outline,gloss].some(activeStyle);
        const drawStyled=(input,box,x,y,dw,dh)=>{
          let target=draw;
          if(groupStyle){
            if(w>1920||h>1920||w*h>2_200_000){
              if(snap)throw Error(tr('혼합 모드와 레이어 스타일의 합성 크기 한도를 넘었어요.'));
              if(!styledBlendWarned.has(c.id)){styledBlendWarned.add(c.id);notify('혼합 모드와 레이어 스타일의 합성 크기 한도를 넘었어요.',true);}
              return;
            }
            styleBlendCanvas??=document.createElement('canvas');
            if(styleBlendCanvas.width!==w)styleBlendCanvas.width=w;
            if(styleBlendCanvas.height!==h)styleBlendCanvas.height=h;
            target=styleBlendCanvas.getContext('2d');
            if(typeof target.reset==='function')target.reset();
            else{styleBlendCanvas.width=w;target=styleBlendCanvas.getContext('2d');}
            target.setTransform(draw.getTransform());
            target.globalAlpha=draw.globalAlpha;
            target.filter=draw.filter;
            target.shadowColor=draw.shadowColor;
            target.shadowBlur=draw.shadowBlur;
            target.shadowOffsetX=draw.shadowOffsetX;target.shadowOffsetY=draw.shadowOffsetY;
          }
          const shine=activeStyle(gloss);
          const surface=shine?window.CutStudioLayerGloss?.image(input,box,gloss):null;
          if(shine&&!surface){
            if(snap)throw Error(tr('광택 이미지 처리 한도를 넘었어요.'));
            if(!glossWarned.has(c.id)){glossWarned.add(c.id);notify('광택 이미지 처리 한도를 넘었어요.',true);}
          }
          if(surface)target.drawImage(surface,...box,x,y,dw,dh);
          else target.drawImage(input,...box,x,y,dw,dh);
          if(activeStyle(outline)){
            const raster=window.CutStudioLayerOutline?.image(input,box,dw,dh,outline);
            if(!raster){
              if(snap)throw Error(tr('외곽선 이미지 처리 한도를 넘었어요.'));
              if(!outlineWarned.has(c.id)){
                outlineWarned.add(c.id);notify('외곽선 이미지 처리 한도를 넘었어요.',true);
              }
            }else{
              target.save();
              try{
                target.shadowColor='rgba(0,0,0,0)';target.filter='none';
                target.drawImage(raster,x-outline.width,y-outline.width,dw+2*outline.width,dh+2*outline.width);
              }finally{target.restore();}
            }
          }
          if(groupStyle){
            draw.save();
            try{
              draw.resetTransform();draw.globalAlpha=1;draw.filter='none';draw.shadowColor='rgba(0,0,0,0)';
              draw.drawImage(styleBlendCanvas,0,0);
            }finally{draw.restore();}
          }
        };
        try{
          if(combined){
            const masked=combined.apply(colored,c.maskCompound,aw*size,ah*size,l,top,sw,sh,aw,ah);
            drawStyled(masked,[0,0,masked.width,masked.height],-aw*size/2,-ah*size/2,aw*size,ah*size);
          }else if(soft){
            const fit=Math.min(w/aw,h/ah)*(c.transformKeys?.scale?1:c.scale);
            const masked=mask.apply(colored,c,mx,my,aw*fit,ah*fit,l,top,sw,sh,aw,ah,maskPose);
            drawStyled(masked,[0,0,masked.width,masked.height],-aw*size/2,-ah*size/2,aw*size,ah*size);
          }else drawStyled(colored,[l*fx,top*fy,sw*fx,sh*fy],(l-aw/2)*size,(top-ah/2)*size,sw*size,sh*size);
          if(!snap){
            if(c.lutId)diagnostics|=graded!==adjusted?1:4;
            if(colored!==graded)diagnostics|=2;
            else if(filters?.some(f=>window.CutStudioFx?.effective(f)??f.enabled!==false))diagnostics|=8;
          }
        }catch{if(snap)snap.incomplete=true;}
      }
      draw.restore();
      window.CutStudioTransitions?.end(draw,transitionState,w,h);
    }
    layers?.finish();
    draw.restore();
    features.emit('composited',{draw,canvas:viewCanvas,time:t,snap,scale:reduction});
    if(snap){draw.restore();return;}
    window.CutStudioHardwareDiagnostics?.observe(diagnostics);
    // A paused element can still retain its decoder, buffers and audio graph.
    // Keep the current scene and the most recently used idle video/audio
    // players only. Never evict a compositor input during a draw.
    const idle=[];
    for(const [id,m] of mediaByClip){
      if(!active.has(id)&&m.el instanceof HTMLMediaElement){
        if(!m.el.paused)m.el.pause();
        idle.push([id,m]);
      }
    }
    if(idle.length>IDLE_NATIVE_PLAYERS){
      idle.sort((a,b)=>b[1].used-a[1].used);
      for(const [id,m] of idle.slice(IDLE_NATIVE_PLAYERS)){
        mediaByClip.delete(id);failed.delete(id);releaseItem(m);
      }
    }
    draw.restore();
    const empty=$('viewer-empty');if(empty)empty.hidden=project.clips.length>0;
    const available=$('preview-frame');if(available)available.textContent=project.width+' × '+project.height+' · '+project.fps+' fps';
    features.emit('frame',{canvas:viewCanvas,time:t,playing});
  }
  async function getFrameLayers({png=false,stillCanvas=false,visibleCompositeOnly=false}={}){
    const single=png||stillCanvas;
    if(!single&&project.version===groups?.VERSION)throw Error(locale()==='en-US'?'Save an ordinary project copy before editable PSD export.':'편집 가능한 PSD 내보내기는 일반 프로젝트 사본을 저장한 뒤 사용하세요.');
    stop();
    const message=(ko,en)=>single&&locale()==='en-US'?en:tr(ko);
    const unreadable=()=>stillCanvas?message('프레임을 읽지 못해 저장하지 않았어요.','Could not read the frame; it was not saved.'):png?message('프레임을 읽지 못해 PNG를 저장하지 않았어요.','Could not read the frame. PNG was not saved.'):tr('프레임을 읽지 못해 PSD를 저장하지 않았어요.');
    const outdated=()=>stillCanvas?message('프로젝트가 바뀌어 프레임을 저장하지 않았어요.','The project changed; the frame was not saved.'):png?message('프로젝트가 바뀌어 PNG를 저장하지 않았어요.','The project changed. PNG was not saved.'):tr('프로젝트가 바뀌어 PSD를 저장하지 않았어요.');
    const pid=project.id, rev=revision, fps=project.fps, width=project.width,height=project.height;
    const end=frameCount(anim()), time=Math.min(frameCount(playhead),end-1)/fps;
    if(end<1)throw Error(message('내보낼 타임라인이 비어 있어요.','There is nothing on the timeline to export.'));
    const live=project.clips.filter(c=>project.tracks.some(t=>t.id===c.trackId&&!t.muted));
    if(window.CutStudioTransitions?.spatialAt(live,time))
      throw Error(stillCanvas?message('푸시·슬라이드·모션 연결 전환 중에는 합성 프레임을 저장할 수 없어요.','Still frames cannot be saved during push, slide, or motion match transitions.'):tr('푸시·슬라이드·모션 연결 전환 중에는 투명 PNG 또는 레이어 PSD를 내보낼 수 없어요.'));
    const matteApi=window.CutStudioTrackMatte, matteTracks=matteApi.sourceRefs(project);
    const active=project.clips.filter(c=>!matteTracks.has(c.trackId)&&c.kind!=='audio'&&c.start<=time+.00001&&c.start+c.duration>time+.00001&&project.tracks.some(t=>t.id===c.trackId&&!t.muted));
    if(active.some(c=>c.kind==='text'&&!availableTitleFonts.includes(c.fontFamily??titleFonts[0])))throw Error(tr('내보내기 전에 누락 글꼴을 선택해 교체하세요.'));
    const tracks=project.tracks.filter(t=>active.some(c=>c.trackId===t.id));
    let psdBlend;
    if(!single&&active.some(c=>c.blendMode&&c.blendMode!=='normal')){
      const lower=active.find(c=>c.trackId===tracks[0]?.id), upper=active.find(c=>c.trackId===tracks[1]?.id);
      if(width*height>4e6||active.length!==2||tracks.length!==2||!lower||!upper||
         active.some(c=>c.kind!=='image'||c.transition||c.trackMatte)||
         (lower.blendMode&&lower.blendMode!=='normal')||!['multiply','screen','overlay'].includes(upper.blendMode)){
        throw Error(locale()==='en-US'?'Layered PSD supports a simple two-image Multiply/Screen or exact opaque Overlay stack. Use composite PNG for other blends.':
          '레이어 PSD에는 이미지 두 장의 곱하기·스크린 또는 정확한 불투명 오버레이 혼합만 보존할 수 있어요. 다른 혼합은 합성 PNG로 저장하세요.');
      }
      if(upper.blendMode==='overlay'&&(width*height>1e6||active.some(c=>{
        const a=sourceOf(c);
        // Exact Overlay preserves unmodified raster sources. In particular
        // the alternate frei0r preview, compound mask and tracked/motion
        // state must not be silently baked into a supposedly plain pair.
        // Null/false/empty collections are the inactive native defaults.
        const authored=k=>c[k]&&(typeof c[k]!=='object'||Object.keys(c[k]).length);
        const sourceEdits=['effects','motionKeys','transformKeys','maskCompound','maskKeys','maskSimilarity',
          'maskFrameEdits','maskSourceSpan','stabilization','speedCurve','reverseVideo','frameInterpolation',
          'frei0rStillInvert','frei0rVideoInvert','frei0rSeatbeltSourceSha256',
          'lutId','layerShadow','layerOutline','layerGloss','linkedSource','stampDocument',
          'fillDocument','brushDocument','vectorDocument','regionDocument'];
        return a?.width!==width||a?.height!==height||c.x!==.5||c.y!==.5||c.scale!==1||c.opacity!==1||c.rotation!==0||
          (c.brightness??0)!==0||(c.contrast??1)!==1||(c.saturation??1)!==1||c.endX!=null||c.endY!=null||
          ['cropLeft','cropTop','cropRight','cropBottom','fadeIn','fadeOut','maskFeather','maskInvert'].some(k=>c[k])||
          (c.maskShape&&c.maskShape!=='none')||sourceEdits.some(authored);
      })||project.trackAdjustment||project.trackColorAdjustment||project.stillWorkingColor)){
        throw Error(locale()==='en-US'?'Exact Overlay PSD requires two unmodified opaque full-canvas source images.':'정확한 오버레이 PSD는 변형 없는 불투명 전체 캔버스 이미지 두 장이 필요해요.');
      }
      psdBlend=upper.blendMode;
    }
    if(!tracks.length)throw Error(message('현재 위치에 보이는 레이어가 없어요.','No visible layers at this frame.'));
    if(active.filter(c=>c.kind!=='text').length>24||(single?1:tracks.length+1)*width*height*4>96*1024**2)
      throw Error(stillCanvas?message('이 프레임은 정지 이미지 내보내기 한도를 넘어요.','This frame exceeds still image export limits.'):png?message('이 프레임은 PNG 내보내기 한도를 넘어요.','This frame exceeds PNG export limits.'):
        tr('이 프레임은 PSD 레이어 내보내기 한도를 넘어요.'));
    const loadable=new Map(active.map(c=>[c.id,c]));
    for(const c of active)if(c.trackMatte){
      const m=matteApi.png(project,c.trackMatte.track,c);
      if(!m)throw Error(unreadable());
      loadable.set(m.id,m);
    }
    const media=new Map(), cleanup=[];
    function wait(el,ready,events){
      return new Promise((resolve,reject)=>{
        if(ready()){resolve();return;}
        const timer=setTimeout(()=>done(false),4200);
        const listener=()=>{if(ready())done(true);}, error=()=>done(false);
        function done(ok){clearTimeout(timer);for(const k of events)el.removeEventListener(k,listener);el.removeEventListener('error',error);ok?resolve():reject(Error(unreadable()));}
        for(const k of events)el.addEventListener(k,listener);el.addEventListener('error',error,{once:true});
      });
    }
    try{
      await document.fonts.ready;
      for(const c of loadable.values()){
        if(c.kind==='text')continue;
        const a=sourceOf(c);if(!a)throw Error(unreadable());
        const m=document.createElement(c.kind==='video'?'video':'img');
        cleanup.push(m);m.src=frei0rPreview(c,a)??((c.reverseVideo||c.speedCurve||window.CutStudioAdjustment?.videoRoute(project,c,a)==='original')?a.url:a.previewUrl||a.url);
        if(c.kind==='video'){
          m.muted=true;
          await wait(m,()=>m.readyState>0,['loadedmetadata']);
          const at=c.stabilization||frei0rVideoActive(c)?mediaTime(a,c,time):limit(window.CutStudioRetime.time(c,time,project.fps,a.reverseSource?.fps===project.fps),0,Math.max(0,m.duration-.001));
          m.currentTime=at;
          await wait(m,()=>m.readyState>=2&&!m.seeking&&Math.abs(m.currentTime-at)<.075,['loadeddata','seeked','canplay']);
        }else await wait(m,()=>m.complete&&m.naturalWidth>0,['load']);
        media.set(c.id,m);
      }
      if(pid!==project.id||rev!==revision)throw Error(outdated());
      const canvas=document.createElement('canvas');canvas.width=width;canvas.height=height;
      const ctx=canvas.getContext('2d',{willReadFrequently:true});
      async function capture(trackId,rawOpacityClip){
        const snap={ctx,media,time,trackId,rawOpacityClip,transparent:single,nativeVector:png,incomplete:false};
        for(let i=0;i<24;i++){
          snap.incomplete=false;syncAndDraw(true,snap);
          if(!snap.incomplete)return single?null:ctx.getImageData(0,0,width,height).data;
          await new Promise(ok=>setTimeout(ok,60));
        }
        throw Error(unreadable());
      }
      const composite=await capture(null), layers=[];
      // Capture the same visible-only opaque Canvas frame as ordinary PSD.
      if(visibleCompositeOnly){
        const isCurrent=()=>pid===project.id&&rev===revision&&Math.round(time*fps)===Math.min(frameCount(playhead),frameCount(anim())-1);
        if(!isCurrent())throw Error(outdated());
        return {width,height,composite,frame:Math.round(time*fps),isCurrent};
      }

      if(stillCanvas){
        const isCurrent=()=>pid===project.id&&rev===revision;
        if(!isCurrent())throw Error(outdated());
        return {canvas,frame:Math.round(time*fps),isCurrent};
      }
      if(png){
        const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
        if(pid!==project.id||rev!==revision)throw Error(outdated());
        if(!blob)throw Error(unreadable());
        return {blob,frame:Math.round(time*fps)};
      }
      const neutral={scale:1,x:.5,y:.5,rotation:0,brightness:0,contrast:1,saturation:1,cropLeft:0,cropRight:0,cropTop:0,cropBottom:0,
        endX:null,endY:null,maskFeather:0,maskInvert:false,maskShape:'none',fadeIn:0,fadeOut:0};
      const other=['trackMatte','transition','lutId','maskCompound','maskKeys','motionKeys','transformKeys','layerShadow',
        'layerOutline','layerGloss','fillDocument','vectorDocument','brushDocument','regionDocument','stampDocument',
        'linkedSource','stabilization','speedCurve','reverseVideo'];
      // Test layer reconstruction in premultiplied space against the legacy
      // raster capture. A canvas may quantize straight RGB at low alpha.
      const compatible=(raw,baked,opacity)=>{
        for(let i=0;i<raw.length;i+=4){
          const expectedAlpha=raw[i+3]*opacity/255;
          if(Math.abs(expectedAlpha-baked[i+3])>1)return false;
          for(let c=0;c<3;c++)if(Math.abs(raw[i+c]*expectedAlpha-baked[i+c]*baked[i+3])>510)return false;
        }
        return true;
      };
      for(const [i,t] of tracks.entries()){
        const row={name:t.name,canvas:await capture(t.id),...(psdBlend&&i===1?{blendMode:psdBlend}:{})};
        const candidates=active.filter(c=>c.trackId===t.id);
        const c=candidates[0], a=c&&sourceOf(c), img=c&&media.get(c.id);
        const adjustment=project.trackAdjustment||project.trackColorAdjustment;
        if(!psdBlend&&width*height<=4e6&&tracks.length<=4&&candidates.length===1&&c.kind==='image'&&c.opacity<1&&
           (c.blendMode==null||c.blendMode==='normal')&&a?.name?.toLowerCase().endsWith('.png')&&
           img?.naturalWidth===width&&img?.naturalHeight===height&&!adjustment&&
           !(c.effects?.length)&&other.every(k=>!c[k])&&Object.entries(neutral).every(([k,v])=>(c[k]??v)===v)){
          const opacity=Math.round(c.opacity*255),raw=await capture(t.id,c.id);
          if(compatible(raw,row.canvas,opacity)){row.canvas=raw;row.opacity=opacity;}
        }
        layers.push(row);
      }
      if(pid!==project.id||rev!==revision)throw Error(outdated());
      return {width,height,composite,layers};
    }finally{for(const m of cleanup){m.removeAttribute('src');if(m instanceof HTMLVideoElement)m.load();}}
  }
  const positionAt=now=>clockOffset+(now-clockStart)/1000*transportRate;
  function syncCurveAudition(now){
    if(!curveAudition||!playing||transportRate!==1||audioContext?.state!=='running')return stopCurveAudition();
    const clip=project.clips.find(c=>c.id===curveAudition.clip);
    if(curveAuditionKey(clip)!==curveAudition.key){clearCurveAudition();return;}
    const timeline=positionAt(now), offset=timeline-clip.start;
    const track=project.tracks.find(t=>t.id===clip.trackId);
    if(offset>=clip.duration||offset<-.25||track?.muted||!(clip.volume>0)||
       project.tracks.some(t=>t.audioSolo&&!t.muted)&&!track?.audioSolo)return stopCurveAudition();
    if(curveAuditionNode?.track===clip.trackId&&curveAuditionNode.start===clip.start){
      const state=curveAuditionNode;
      state.gain.gain.value=clip.volume*(state.mixed?1:audioMeter?.trackMultiplier(clip.trackId)??1);
      return;
    }
    stopCurveAudition();
    if(!curveAudition.buffer){
      const buf=audioContext.createBuffer(2,curveAudition.left.length,48000);
      buf.copyToChannel(curveAudition.left,0);buf.copyToChannel(curveAudition.right,1);
      curveAudition.buffer=buf;
    }
    const source=audioContext.createBufferSource(), gain=audioContext.createGain();
    source.buffer=curveAudition.buffer;source.connect(gain);
    const destination=audioMeter?.input(audioContext,clip.trackId)||audioContext.destination;
    const mixed=destination!==audioContext.destination;
    gain.gain.value=clip.volume*(mixed?1:audioMeter?.trackMultiplier(clip.trackId)??1);
    gain.connect(destination);
    curveAuditionNode={source,gain,track:clip.trackId,start:clip.start,mixed};
    // Audio is already retimed. Advance normally from the matching clip
    // sample, or schedule a short look-ahead to hit the exact clip boundary.
    try{source.start(audioContext.currentTime+Math.max(-offset,0),Math.max(offset,0));}
    catch{stopCurveAudition();}
  }
  function refreshTransport(){
    const b=$('playback-toggle'), badge=$('playback-rate');
    const label=playing?tr('일시 정지'):tr('재생');
    if(b){
      b.textContent=playing?'❚❚':'▶';
      b.setAttribute('aria-label',label);
      if(playing)b.setAttribute('aria-pressed','true');else b.removeAttribute('aria-pressed');
    }
    if(badge){
      const speed=playing?Math.abs(transportRate):0, direction=playing?(transportRate<0?'reverse':'forward'):'stopped';
      const name=playing?tr(transportRate<0?'역재생':'정방향 재생'):tr('정지');
      badge.textContent=(direction==='reverse'?'◀':direction==='forward'?'▶':'■')+' '+speed+'×';
      badge.dataset.direction=direction;badge.dataset.speed=String(speed);
      badge.setAttribute('aria-label',name+' '+speed+'×');
      badge.title=tr('J 역재생 · K 정지 · L 정방향 재생');
    }
    features.emit('transport',{playing,rate:transportRate});
  }
  function tick(now) {
    transportFrame=0;
    if(!playing)return;
    const end=anim(), next=positionAt(now);
    // A feature may return {position,playing,restart:true} to continue from another position, for example a loop start.
    const projected=features.filter('advance',window.CutStudioTimelineShuttle.advance(next,end,transportRate),{next,end,rate:transportRate});
    playhead=projected.position;
    if(!projected.playing){stop();return;}
    if(projected.restart){clockStart=now;clockOffset=playhead;stopCurveAudition();syncAndDraw(true);}
    syncCurveAudition(now);
    const cadence=transportRate<0?Math.min(REVERSE_PREVIEW_FPS,project.fps):project.fps;
    if(now-lastRender>=1000/cadence-2){syncAndDraw(false);moveMarker();lastRender=now;}
    transportFrame=requestAnimationFrame(tick);
  }
  function stop() {
    if(playing)playhead=frame(playhead);
    playing=false;transportRate=1;stopCurveAudition();
    if(transportFrame){cancelAnimationFrame(transportFrame);transportFrame=0;}
    audioMeter?.stop();for(const m of mediaByClip.values()) if(m.el instanceof HTMLMediaElement)m.el.pause();
    refreshTransport();moveMarker();syncAndDraw(true);
  }
  function volumePreview(c,media,fade=1,volume=c.volume){
    const m=mediaByClip.get(c.id);
    if(audioContext && m && !m.gain){
      try{m.source=audioContext.createMediaElementSource(media);m.input=audioContext.createGain();m.gain=audioContext.createGain();m.source.connect(m.input);m.input.connect(m.gain);m.sourceStage={input:m.source,gain:m.input};}catch{}
    }
    if(m?.gain&&m.outputTrack!==c.trackId){
      try{
        const destination=audioMeter?.input(audioContext,c.trackId)||audioContext.destination;
        m.gain.disconnect();
        m.gain.connect(destination);
        m.mixed=destination!==audioContext.destination;
        m.outputTrack=c.trackId;
      }catch{
        try{m.gain.disconnect();m.gain.connect(audioContext.destination);m.mixed=false;m.outputTrack=c.trackId;}catch{}
      }
    }
    const localVolume=(c.audioDetached?0:volume)*fade*(m?.mixed?1:audioMeter?.trackMultiplier(c.trackId)??1);
    if (m?.gain){window.CutStudioAudioFX?.apply(audioContext,m.sourceStage,features.filter('sourceAudio',null,c));window.CutStudioAudioFX?.apply(audioContext,m,features.filter('clipAudio',c.audioFX,c));media.volume=1;m.gain.gain.value=localVolume;}
    else media.volume=limit(localVolume,0,1);
  }
  function startTransport(rate, replayFromEnd=false){
    const end=anim();
    if(!end){if(playing)stop();notify('타임라인에 클립을 먼저 추가하세요.',true);return;}
    const now=performance.now(), at=playing?positionAt(now):playhead;
    const started=window.CutStudioTimelineShuttle.start(at,end,rate,project.fps,replayFromEnd);
    playhead=started.position;
    if(!started.playing){stop();return;}
    if(rate===1){
      try{audioContext??=new AudioContext();void audioContext.resume();}catch{}
      audioMeter?.start(audioContext);
    }else audioMeter?.stop();
    if(rate<0)for(const m of mediaByClip.values())if(m.el instanceof HTMLMediaElement){m.el.pause();m.el.muted=true;}
    stopCurveAudition();transportRate=rate;playing=true;clockOffset=playhead;clockStart=now;lastRender=now;
    syncCurveAudition(now);
    refreshTransport();moveMarker();syncAndDraw(true);
    if(!transportFrame)transportFrame=requestAnimationFrame(tick);
  }
  function shuttle(direction){
    startTransport(window.CutStudioTimelineShuttle.nextRate(playing,transportRate,direction));
  }
  function togglePlayback(){
    if(playing){stop();return;}
    startTransport(1,true);
  }
  async function save() {
    if(saving||drag)return false;
    saving=true;features.emit('saveState',{state:'saving'});
    const generation=projectGeneration;
    const button=$('project-save');button.disabled=true;
    try {
      const title=$('project-name');
      if(title?.value.trim()&&title.value!==project.name){project.name=title.value;changed();}
      const id=project.id, rev=revision, payload=clone(project);
      const result=groupSaveRevision||subclipSaveRevision?await api('/api/save',JSON.stringify(payload),{'Content-Type':'application/json',...(groupSaveRevision?{'X-Cut-Group-Revision':groupSaveRevision}:{}),...(subclipSaveRevision?{'X-Cut-Subclip-Revision':subclipSaveRevision}:{})}):await json('/api/save',payload);
      // The saved copy replaces the project, so let a drag that began meanwhile finish first.
      while(drag)await new Promise(done=>setTimeout(done,50));
      if(projectGeneration!==generation||project.id!==id)return true;
      if(result.project?.version===groups?.VERSION){
        if(typeof result.groupRevision!=='string'||!(/^[0-9a-f]{64}$/).test(result.groupRevision))throw Error(groupNotice());
        groupSaveRevision=result.groupRevision;
        if(project.version===1){project.version=groups.VERSION;project.clipGroups=[];}
      }else if(project.sequences)groupSaveRevision=null;
      if(result.project?.version===3){
        if(typeof result.subclipRevision!=='string'||!(/^[0-9a-f]{64}$/).test(result.subclipRevision))throw Error(subclipText('저장본 확인 실패','Saved revision missing'));
        subclipSaveRevision=result.subclipRevision;
        if(project.version===1){project.version=3;project.subclips=[];}
      }
      if(result.versionError)features.emit('saveState',{state:'unversioned',message:result.versionError});
      if(revision!==rev){dirty=dirtyGuard.transition(dirty,'save_stale').dirty;features.emit('saveState',{state:'stale'});return true;}
      project=result.project;dirty=dirtyGuard.transition(dirty,'save_current_success').dirty;localStorage.setItem('cutStudioLast',project.id);
      discardOwnDraft(id,rev);renderAll();notify('편집 가능한 프로젝트를 이 맥에 저장했어요.');
      features.emit('saved',{project,result});
      return true;
    }catch(e){if(projectGeneration===generation){dirty=dirtyGuard.transition(dirty,'save_failed').dirty;alertError(e);features.emit('saveState',{state:'failed',message:e.message});}return false;}
    finally{saving=false;button.disabled=false;}
  }
  function loadProject(p,groupToken=null,subclipToken=null) {
    endDrag();projectGeneration++;groupSaveRevision=groupToken;subclipSaveRevision=subclipToken;
    cancelWheelZoom();zoomExtentAnchor=0;
    stop();clearCurveAudition();releaseAll();project=p;past=[];future=[];dirty=dirtyGuard.transition(dirty,'open_success').dirty;revision++;capturedRevision=-1;selected=null;playhead=0;activeTrack=project.tracks.find(t=>t.type==='visual')?.id;features.emit('loading',{project});renderAll();
    localStorage.setItem('cutStudioLast',p.id);features.emit('loaded',{project});
  }
  function commitFocusedInlineEdit(){
    // Native reload/close can check beforeunload without dispatching the focused
    // input's change. Use the same blur/commit path as normal keyboard editing.
    const field=document.activeElement;
    if(field?.matches('#project-name, #inspector [data-clip-field]'))field.blur();
  }
  function safeToChange(){
    commitFocusedInlineEdit();
    if(!dirtyGuard.warningRequired(dirty))return true;
    const accepted=window.confirm(tr('저장하지 않은 변경이 있어요. 이 프로젝트를 닫을까요?'));
    if(!dirtyGuard.transition(dirty,accepted?'change_confirmed':'change_cancelled').mayProceed)return false;
    flushDraft();return true;
  }
  // Opens a recovery copy as a new, unsaved project. The saved original is never touched.
  async function recoverDraft(id){
    if(!safeToChange())return false;
    try{
      const {project:p}=await api('/api/recovery/'+encodeURIComponent(id));
      loadProject({...p,id:uid(),name:p.name.slice(0,68)+' ('+tr('복구본')+')'});
      changed();updateTitle();$('open-overlay').close();notify('복구 사본을 새 프로젝트로 열었어요. 저장하면 별도로 남습니다.');
      return true;
    }catch(e){alertError(e);return false;}
  }
  async function renderRecovery(){
    const panel=$('recovery-panel'), list=$('recovery-list');
    if(!panel||!list)return;
    const {drafts}=await api('/api/recovery');
    panel.hidden=false;list.replaceChildren();
    if(!drafts.length)list.append(el('p','recovery-empty',tr('최근 사본이 아직 없어요.')));
    for(const meta of drafts){
      const row=el('div','recovery-row');
      const details=el('div','recovery-detail');
      details.append(el('strong',null,meta.name),el('span',null,new Date(meta.updated*1000).toLocaleString(locale())));
      const restore=el('button','recover-copy',tr('복구')),discard=el('button','discard-copy',tr('사본 삭제'));
      restore.type=discard.type='button';
      restore.addEventListener('click',()=>void recoverDraft(meta.id));
      discard.addEventListener('click',async()=>{
        if(!window.confirm(tr('자동 저장 사본만 삭제할까요? 정식 저장본은 그대로예요.')))return;
        try{await json('/api/recovery/discard',{id:meta.id});await renderRecovery();}
        catch(e){alertError(e);}
      });
      row.append(details,restore,discard);list.append(row);
    }
  }
  let relinkSession=null;
  function launchRelink(id,missing,allowOmissions=false){
    if(features.filter('relink',false,{id,missing,allowOmissions}))return;
    const overlay=$('relink-overlay'), list=$('relink-list'), hint=$('relink-status'), apply=$('relink-apply');
    const session={id,missing,allowOmissions,map:Object.create(null),busy:false,uploads:0};
    relinkSession=session;list.replaceChildren();hint.textContent='';apply.disabled=true;
    for(const a of missing){
      const row=el('div','relink-row');
      const title=el('strong',null,a.name), current=el('span','relink-current',tr('원본 선택')), picker=el('input');
      picker.type='file';picker.accept='video/*,audio/*,image/*,.mkv,.mxf';picker.setAttribute('aria-label',tr('원본 선택')+' '+a.name);
      picker.dataset.assetId=a.id;
      picker.addEventListener('change',async()=>{
        const file=picker.files?.[0];if(!file||relinkSession!==session)return;
        picker.disabled=true;session.uploads++;delete session.map[a.id];apply.disabled=true;hint.textContent=tr('선택한 원본 확인 중…');
        try{
          const {asset}=await api('/api/assets',file,{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(file.name)});
          if(relinkSession!==session)return;
          session.map[a.id]=asset.id;current.textContent=tr('선택한 파일: {0}',file.name);hint.textContent='';
        }catch(e){if(relinkSession===session)hint.textContent=translateError(e.message);}
        finally{
          picker.disabled=false;session.uploads--;picker.value='';
          if(relinkSession===session)apply.disabled=session.uploads>0||session.busy||Object.keys(session.map).length!==missing.length;
        }
      });
      row.append(title,current,picker);list.append(row);
    }
    $('open-overlay').close();
    if(!overlay.open)overlay.showModal();
  }
  button('relink-close',()=>{if(!relinkSession?.busy)$('relink-overlay').close();});
  $('relink-overlay').addEventListener('cancel',ev=>{if(relinkSession?.busy)ev.preventDefault();});
  $('relink-overlay').addEventListener('close',()=>{relinkSession=null;});
  button('relink-apply',async()=>{
    const a=relinkSession;if(!a||a.busy||a.uploads)return;
    a.busy=true;$('relink-apply').disabled=true;
    try{
      const {project:p}=await json('/api/relink',{id:a.id,mapping:a.map,allowOmissions:a.allowOmissions});
      if(a!==relinkSession)return;
      loadProject({...p,name:p.name.slice(0,68)+' ('+tr('연결본')+')'});
      changed();updateTitle();$('relink-overlay').close();
      notify('미디어를 다시 연결한 새 사본을 열었어요. 기존 프로젝트는 바뀌지 않았습니다.');
    }catch(e){$('relink-status').textContent=translateError(e.message);}
    finally{a.busy=false;$('relink-apply').disabled=false;}
  });
  const issueNames={'media-damaged':'읽을 수 없는 미디어: {0}',font:'누락 글꼴: {0}',lut:'누락 LUT: {0}',effect:'지원하지 않는 효과: {0}',format:'지원하지 않는 프로젝트 포맷: {0}'};
  let preflightChoice=null;
  function showPreflight(id,missing,issues){
    const overlay=$('preflight-overlay'), list=$('preflight-items'), go=$('preflight-continue');
    preflightChoice={id,missing,issues};list.replaceChildren();$('preflight-error').textContent='';
    for(const item of missing)list.append(el('li',null,tr('누락 미디어: {0}',item.name)));
    for(const item of issues)list.append(el('li',item.block?'blocking':'',tr(issueNames[item.kind]||issueNames.effect,item.name)+(item.clipId?' ('+item.clipId+')':'')));
    go.disabled=false;go.hidden=issues.some(i=>i.block);
    go.textContent=tr(missing.length?'검수 후 미디어 다시 연결':issues.every(i=>i.kind==='font')?'글꼴을 교체할 사본 열기':'빠진 항목을 제외한 사본 열기');
    if($('open-overlay').open)$('open-overlay').close();
    if(!overlay.open)overlay.showModal();
  }
  button('preflight-close',()=>$('preflight-overlay').close());
  button('preflight-continue',async()=>{
    const p=preflightChoice, b=$('preflight-continue');
    if(!p||p.issues.some(x=>x.block)||b.disabled)return;
    if(p.missing.length){$('preflight-overlay').close();launchRelink(p.id,p.missing,true);return;}
    b.disabled=true;
    try{
      const {project:result}=await api('/api/project/'+encodeURIComponent(p.id)+'?recover_copy=1');
      if(!$('preflight-overlay').open||preflightChoice!==p)return;
      if(result.id===p.id)throw Error('열기 전 검수에서 빠진 항목을 확인하세요.');
      loadProject({...result,name:result.name.slice(0,65)+' ('+tr('검수 사본')+')'});
      changed();updateTitle();$('preflight-overlay').close();
      if(p.issues.every(i=>i.kind==='font')){
        const clip=project.clips.find(c=>c.id===p.issues[0]?.clipId);
        if(clip){selected=clip.id;activeTrack=clip.trackId;playhead=clip.start;renderAll();}
        notify('누락 글꼴은 그대로예요. 속성에서 대체 글꼴을 직접 선택하세요.');
      }else notify('빠진 항목을 제외한 사본을 열었어요. 정식 저장본은 그대로입니다.');
    }catch(e){$('preflight-error').textContent=translateError(e.message);}
    finally{b.disabled=false;}
  });
  async function openSaved(id){
    const path=encodeURIComponent(id), {missing,issues}=await api('/api/relink/'+path);
    if(issues?.length){showPreflight(id,missing,issues);return false;}
    if(missing.length){launchRelink(id,missing);return false;}
    const result=await api('/api/project/'+path);
    if(result.project?.version===groups?.VERSION&&!(typeof result.groupRevision==='string'&&/^[0-9a-f]{64}$/.test(result.groupRevision)))throw Error(groupNotice());
    if(result.project?.version===3&&!(typeof result.subclipRevision==='string'&&/^[0-9a-f]{64}$/.test(result.subclipRevision)))throw Error(subclipText('저장본 확인 실패','Saved revision missing'));
    loadProject(result.project,result.groupRevision??null,result.subclipRevision??null);return true;
  }
  let packageBusy=false;
  function packageStatus(message){$('project-package-status').textContent=tr(message);}
  function packageBlocked(value){
    packageBusy=value;
    for(const id of ['project-package-export','project-package-export-used','project-package-export-rgb16','project-package-export-hdr10','project-package-open','project-migration-open','close-project-open'])$(id).disabled=value;
    for(const node of $('open-overlay').querySelectorAll('#project-list button, #recovery-list button'))node.disabled=value;
  }
  $('open-overlay').addEventListener('cancel',e=>{if(packageBusy)e.preventDefault();});
  button('project-package-open',()=>{if(!packageBusy)$('project-package-input').click();});
  $('project-package-input').addEventListener('change',async e=>{
    const f=e.target.files?.[0];e.target.value='';
    if(!f||packageBusy||!safeToChange())return;
    if(f.size>514*1024**2+65536){packageStatus('패키지는 미디어 32개와 원본 합계 512 MiB까지 지원해요.');return;}
    packageBlocked(true);packageStatus('프로젝트 패키지 확인 중…');
    try{
      const {project:p,omitted}=await api('/api/package/import',f,{'Content-Type':'application/zip'});
      loadProject(p);$('open-overlay').close();notify('원본 미디어와 함께 새 프로젝트 사본을 열었어요.');
      if(omitted)features.emit('packageOmitted',{omitted});
    }catch(err){packageStatus(err.message);}finally{packageBlocked(false);}
  });
  async function exportPackage(extras){
    if(packageBusy)return;
    if(project.version===2||Object.hasOwn(project,'clipGroups')){packageStatus(locale()==='en-US'?'Save an ordinary project copy before exporting a package.':'패키지는 일반 프로젝트 사본을 저장한 뒤 내보내세요.');return;}
    commitFocusedInlineEdit();packageBlocked(true);packageStatus('프로젝트 패키지 만드는 중…');
    try{
      const r=await fetch(extras==='rgb16'?'/api/package/export-rgb16':extras==='hdr10'?'/api/package/export-hdr10':'/api/package/export',{method:'POST',headers:{'Content-Type':'application/json','X-Cut-Studio':'local'},body:JSON.stringify(clone(project))});
      if(!r.ok)throw Error((await r.json()).error);
      const url=URL.createObjectURL(await r.blob()), a=document.createElement('a');
      a.href=url;a.download=extras==='rgb16'?'Cut Studio RGB16 원본.zip':extras==='hdr10'?'Cut Studio HDR10 원본.zip':'Cut Studio 프로젝트.zip';a.click();setTimeout(()=>URL.revokeObjectURL(url),15000);
      packageStatus('원본 미디어를 포함한 패키지를 저장했어요.');
    }catch(err){packageStatus(err.message);}finally{packageBlocked(false);}
  }
  button('project-package-export-used',async()=>{
    if(packageBusy||features.filter('packageContents',false))return;
    if(project.version===2||Object.hasOwn(project,'clipGroups')){packageStatus(locale()==='en-US'?'Save an ordinary project copy before exporting used media.':'사용 미디어 패키지는 일반 프로젝트 사본을 저장한 뒤 내보내세요.');return;}
    commitFocusedInlineEdit();const graph=project,rev=revision,snapshot=clone(project);
    const current=()=>project===graph&&revision===rev;
    const en=locale()==='en-US';
    packageBlocked(true);packageStatus('프로젝트 패키지 확인 중…');
    try{
      const info=await json('/api/package/used-preview',snapshot);
      if(!current())return;
      if(!info||Object.keys(info).length!==4||!['included','omitted','includedBytes'].every(k=>Number.isSafeInteger(info[k])&&info[k]>0)
        ||info.included+info.omitted!==snapshot.assets.length||info.includedBytes>64*1024**2
        ||typeof info.revision!=='string'||!/^[0-9a-f]{64}$/.test(info.revision))throw Error('사용 미디어만 포함하는 패키지는 검증된 일반 타임라인에서만 지원해요.');
      const message=en
        ?'Include '+info.included+' used assets ('+info.includedBytes+' bytes). Omit '+info.omitted+' unused assets from this ZIP. The original project and media remain unchanged. Omitted assets will not be restored from this ZIP. Continue?'
        :'사용 자산 '+info.included+'개 ('+info.includedBytes+'바이트)를 포함하고 미사용 자산 '+info.omitted+'개를 ZIP에서 제외합니다. 원본 프로젝트와 미디어는 변경하지 않습니다. 제외한 자산은 이 ZIP에서 복원할 수 없습니다. 계속할까요?';
      if(!window.confirm(message)||!current()){packageStatus('');return;}
      const r=await fetch('/api/package/export-used',{method:'POST',headers:{'Content-Type':'application/json','X-Cut-Studio':'local'},body:JSON.stringify({project:snapshot,revision:info.revision,approved:true})});
      if(!r.ok)throw Error((await r.json()).error);
      const blob=await r.blob();if(!current())return;
      const url=URL.createObjectURL(blob),a=document.createElement('a');
      a.href=url;a.download=en?'Cut Studio used media.zip':'Cut Studio 사용 미디어.zip';a.click();setTimeout(()=>URL.revokeObjectURL(url),15000);
      packageStatus('원본 미디어를 포함한 패키지를 저장했어요.');
    }catch(err){packageStatus(err.message);}finally{packageBlocked(false);}
  });
  button('project-package-export',()=>exportPackage(false));
  button('project-package-export-rgb16',()=>exportPackage('rgb16'));
  button('project-package-export-hdr10',()=>exportPackage('hdr10'));
  let migration=null;
  function migrationCopyReply(report,reply,validGroups){
    if(!reply||typeof reply!=='object'||Array.isArray(reply)||!reply.project)return null;
    const p=reply.project;
    if(report?.sourceVersion===2&&report.targetVersion===2){
      if(p.version!==2||typeof p.id!=='string'||!/^[0-9a-f]{32}$/.test(p.id)||!Array.isArray(p.clipGroups)||typeof reply.groupRevision!=='string'||!/^[0-9a-f]{64}$/.test(reply.groupRevision)||
        !validGroups(p)||Object.hasOwn(reply,'subclipRevision'))return null;
      return {project:p,groupToken:reply.groupRevision};
    }
    if(report?.sourceVersion!==1||report.targetVersion!==1||p.version!==1||Object.hasOwn(reply,'groupRevision')||Object.hasOwn(reply,'subclipRevision'))return null;
    return {project:p,groupToken:null};
  }
  const migrationDialog=$('project-migration-overlay');
  const migrationCopy=$('project-migration-copy');
  const migrationClose=$('project-migration-close');
  const migrationDownload=$('project-migration-download');
  function showMigrationError(err){$('project-migration-status').textContent=tr(err.message);}
  migrationDialog.addEventListener('close',()=>{if(!migrationDialog.open){migration=null;migrationDownload.disabled=true;}});
  migrationDialog.addEventListener('cancel',e=>{if(migration?.busy)e.preventDefault();});
  button('project-migration-close',()=>{if(!migration?.busy)migrationDialog.close();});
  button('project-migration-open',()=>{if(!packageBusy)$('project-migration-input').click();});
  $('project-migration-input').addEventListener('change',async e=>{
    const file=e.target.files?.[0];e.target.value='';
    if(!file||packageBusy)return;
    if(file.size>2097152){packageStatus('지원하는 컷 스튜디오 프로젝트 JSON을 선택하세요.');return;}
    const state={file,busy:true,copyAttempted:false};migration=state;
    const summary=$('project-migration-summary'), list=$('project-migration-report');
    summary.textContent='';list.replaceChildren();$('project-migration-status').textContent=tr('프로젝트 파일 확인 중…');
    migrationCopy.textContent=tr('새 사본 만들기');migrationCopy.disabled=true;migrationDownload.disabled=true;migrationClose.disabled=true;migrationDialog.showModal();
    try{
      const report=await api('/api/project-migration/check',file,{'Content-Type':'application/json','X-Cut-Group-Migration':'preserve-v2'});
      if(migration!==state)return;
      state.report=report;
      if(report.sourceVersion===2&&report.targetVersion===2)migrationCopy.textContent=locale()==='en-US'?'Create v2 copy (preserve groups)':'그룹을 보존한 v2 사본 만들기';
      summary.textContent=tr('원본 포맷 {0} → 현재 포맷 {1}',report.sourceVersion??'?',report.targetVersion);
      for(const item of report.missing)list.append(el('li',null,tr('누락 미디어: {0}',item.name||item.id)));
      const labels={asset:'다른 미디어가 연결되어 있어요: {0}',field:'보존할 수 없는 편집 값: {0}',format:'지원하지 않는 프로젝트 포맷이에요.',invalid:'올바른 프로젝트 구조가 아니에요.'};
      for(const item of report.issues){
        const reason=item.kind==='field'?{omitted:'이 버전에서 빠지는 편집 항목: {0}',changed:'이 버전에서 값이 바뀌는 편집 항목: {0}'}[item.reason]:null;
        list.append(el('li','blocking',tr(reason||labels[item.kind]||issueNames[item.kind]||labels.invalid,item.name||'')));
      }
      if(report.comparison==='limited')list.append(el('li','blocking',tr('검수 세부 내역은 처음 100건만 표시해요.')));
      else if(report.missing.length)list.append(el('li','blocking',tr('원본 미디어를 다시 연결해야 편집 값을 비교할 수 있어요.')));
      for(const key of report.addedDefaults||[]){
        const label={markers:'마커',exportRange:'내보내기 구간'}[key];
        if(label)list.append(el('li',null,tr('비어 있는 기본 항목 추가: {0}',tr(label))));
      }
      $('project-migration-status').textContent=tr(report.canCopy?'원본을 보존하고 별도의 프로젝트 사본을 만들 수 있어요.':'누락 또는 비호환 항목 때문에 사본을 만들지 않았어요.');
      const groupReady=report.sourceVersion===2&&report.targetVersion===2;
      const permitOK=!groupReady||typeof report.groupMigrationPermit==='string'&&/^[0-9a-f]{32}$/.test(report.groupMigrationPermit);
      if(groupReady&&!permitOK&&report.canCopy)$('project-migration-status').textContent=locale()==='en-US'?'Group copy approval is missing. Preview again.':'그룹 사본 승인이 없어요. 다시 검수하세요.';
      migrationCopy.disabled=!report.canCopy||!permitOK;migrationDownload.disabled=false;
    }catch(err){showMigrationError(err);}
    finally{state.busy=false;migrationClose.disabled=false;}
  });
  button('project-migration-download',()=>{
    const state=migration,report=state?.report;
    if(!migrationDialog.open||!report||state.busy)return;
    // Intentionally use fixed keys and counts. Do not include names, paths,
    // IDs, field names/values, filename or the original revision fingerprint.
    const receipt={kind:'cut-studio-native-migration-summary',version:1,
      sourceFormat:Number.isSafeInteger(report.sourceVersion)?report.sourceVersion:null,
      targetFormat:report.targetVersion===2?2:1,canCopy:report.canCopy===true,
      authoredComparison:['not-run','complete','limited'].includes(report.comparison)?report.comparison:'not-run',
      counts:{missingSources:report.missing.length,reportedBlockingIssues:report.issues.length,
        omittedFields:report.issues.filter(i=>i.kind==='field'&&i.reason==='omitted').length,
        changedFields:report.issues.filter(i=>i.kind==='field'&&i.reason==='changed').length,
        otherIssues:report.issues.filter(i=>i.kind!=='field').length},
      addedDefaults:['markers','exportRange'].filter(k=>report.addedDefaults.includes(k))};
    const url=URL.createObjectURL(new Blob([JSON.stringify(receipt,null,2)+'\n'],{type:'application/json'}));
    const a=document.createElement('a');a.href=url;a.download='cut-studio-migration-summary.json';
    a.click();setTimeout(()=>URL.revokeObjectURL(url),15000);
  });
  button('project-migration-copy',async()=>{
    const state=migration;
    if(!state?.report?.canCopy||state.busy||state.copyAttempted||!safeToChange())return;
    const grouped=state.report.sourceVersion===2&&state.report.targetVersion===2;
    const generation=projectGeneration,sourceRevision=revision;
    if(grouped){
      if(typeof state.report.groupMigrationPermit!=='string'||!/^[0-9a-f]{32}$/.test(state.report.groupMigrationPermit))return;
      state.copyAttempted=true;
    }
    state.busy=true;migrationCopy.disabled=true;migrationDownload.disabled=true;migrationClose.disabled=true;
    try{
      const reply=await api('/api/project-migration/copy',state.file,{'Content-Type':'application/json','X-Cut-Revision':state.report.revision,...(grouped?{'X-Cut-Group-Migration':'preserve-v2','X-Cut-Group-Permit':state.report.groupMigrationPermit}:{})});
      const accepted=migrationCopyReply(state.report,reply,p=>groups?.valid(p)===true);
      if(!accepted||grouped&&(migration!==state||!migrationDialog.open||projectGeneration!==generation||revision!==sourceRevision))throw Error('migration copy reply refused');
      migrationDialog.close();$('open-overlay').close();loadProject(accepted.project,accepted.groupToken);
      notify('원본을 보존하고 새 프로젝트 사본을 열었어요.');
    }catch(err){
      if(grouped){
        const message=locale()==='en-US'?'Copy result uncertain. Check the project list; no automatic retry was made.':'그룹 사본 결과를 확인할 수 없어요. 프로젝트 목록을 확인하세요. 자동 재시도하지 않았어요.';
        if(migration===state&&migrationDialog.open)$('project-migration-status').textContent=message;
        else notify(message,true);
      }else showMigrationError(err);
    }
    finally{
      state.busy=false;
      if(!grouped||migration===state){
        migrationClose.disabled=false;migrationCopy.disabled=grouped||!migrationDialog.open;migrationDownload.disabled=!migrationDialog.open;
      }
    }
  });
  async function listProtectedProjects(){
    const list=$('protected-project-list');
    if(!list)return;
    list.replaceChildren();
    try{
      const {projects=[],truncated}=await api('/api/nested-native/catalog');
      list.replaceChildren();
      for(const meta of projects){
        const row=el('a','protected-project-open');row.dataset.projectId=meta.id;
        row.href='/nested-native-view.html?id='+encodeURIComponent(meta.id);
        row.target='_blank';row.rel='noopener';
        row.setAttribute('aria-label',tr('보호 편집기에서 열기 · {0}',meta.name));
        const stamp=el('time',null,new Date(meta.updated*1000).toLocaleString(locale()));
        stamp.dateTime=new Date(meta.updated*1000).toISOString();
        row.append(el('strong',null,meta.name),stamp);list.append(row);
      }
      if(!projects.length)list.append(el('p',null,tr('보호된 중첩 프로젝트가 없어요.')));
      if(truncated)list.append(el('p',null,tr('최근 저장한 보호 프로젝트 최대 32개를 보여줘요.')));
    }catch(e){list.replaceChildren(el('p',null,tr('보호 프로젝트 목록을 불러오지 못했어요.')));}
  }
  async function openProjects() {
    try{
      const p=(await api('/api/projects')).projects??[];
      const list=$('project-list'), dialog=$('open-overlay');
      if(!list||!dialog)throw new Error('프로젝트 선택 화면을 찾지 못했어요.');
      list.replaceChildren();
      for(const meta of p){
        const row=el('button','project-open-item');row.type='button';
        row.append(el('strong',null,meta.name),el('span',null,new Date(meta.updated*1000).toLocaleString(locale())));
        row.addEventListener('click',async()=>{if(!safeToChange())return;try{if(await openSaved(meta.id)){dialog.close();notify('저장된 프로젝트를 다시 열었어요.');}}catch(e){alertError(e);}});
        list.append(row);
      }
      if(!p.length)list.append(el('p',null,tr('저장된 프로젝트가 없어요.')));
      if(!dialog.open)dialog.showModal();
      packageStatus('');
      await Promise.all([renderRecovery(),listProtectedProjects()]);
    }catch(e){alertError(e);}
  }
  function newProject(){
    if(!safeToChange())return;
    const pane=$('new-overlay'); if(pane){if(!pane.open)pane.showModal();return;}
    const title=prompt(tr('새 프로젝트 이름'),tr('새 프로젝트'));
    if(title!==null){loadProject(createProject(title.trim()||tr('새 프로젝트')));changed('new_project_created');updateTitle();notify('새 프로젝트를 만들었어요.');}
  }
  function rangeOk(){
    const q=project.exportRange||{};
    return Number.isFinite(q.in)&&Number.isFinite(q.out)&&frameCount(q.in)<frameCount(q.out)&&frameCount(q.out)<=frameCount(anim());
  }
  let markerRange=null;
  function refreshMarkers(){
    const list=$('marks-list'), bounds=project.exportRange||{};
    list.replaceChildren();$('marks-current').textContent=timecode(playhead);
    for(const k of ['in','out'])$('range-'+k+'-value').textContent=Number.isFinite(bounds[k])?timecode(bounds[k]):tr('지정하지 않음');
    $('range-export').disabled=$('range-export-stems').disabled=$('range-export-wav').disabled=$('range-export-flac').disabled=$('range-measure-loudness').disabled=$('range-png-sequence').disabled=$('range-tiff-sequence').disabled=!rangeOk()||exporting;
    for(const m of [...(project.markers||[])].sort((a,b)=>a.time-b.time)){
      const row=el('div','mark-row'), name=el('input'), jump=el('button',null,timecode(m.time)), change=el('button',null,tr('마커 위치 바꾸기')), del=el('button',null,tr('마커 삭제'));
      row.dataset.markerId=m.id;name.value=m.name;name.maxLength=80;name.setAttribute('aria-label',tr('마커 이름'));
      name.addEventListener('change',()=>{const s=name.value.trim();if(s)mutate(()=>{m.name=s;},['마커 이름 변경','Rename marker']);else name.value=m.name;});
      for(const b of [jump,change,del])b.type='button';
      jump.title=tr('마커로 이동');jump.addEventListener('click',()=>{stop();setTime(m.time);$('marks-current').textContent=timecode(playhead);});
      change.addEventListener('click',()=>{
        const at=frameCount(playhead),from=frameCount(m.time);
        const error=window.CutStudioMarkerPlacement.checkMove((project.markers||[]).length,project.fps,from,at);
        if(error==='MARKER_MOVE_NO_CHANGE')return;
        if(error){notify('요청을 마치지 못했어요.',true);return;}
        mutate(()=>{
          m.time=at/project.fps;if(m.end===undefined)return;
          const end=Math.min(UPPER_TIME*project.fps,at+frameCount(m.end)-from);if(end>at)m.end=end/project.fps;else delete m.end;
        },['마커 이동','Move marker']);refreshMarkers();
      });
      del.addEventListener('click',()=>{mutate(()=>{project.markers=project.markers.filter(a=>a.id!==m.id);},['마커 삭제','Delete marker']);refreshMarkers();});
      row.append(name,jump,change,del);list.append(row);
    }
    markerRange?.refresh();
  }
  const projectNotesUi=window.CutStudioProjectNotes.mount({
    getProject:()=>project,getRevision:()=>revision,currentFrame:()=>frameCount(playhead),
    stop,jump:at=>{stop();setTime(at/project.fps);},
    plan:request=>json('/api/project-notes/plan',request),
    commit:result=>mutate(()=>{
      if(result.notes.length)project.projectNotes=result.notes;else delete project.projectNotes;
      if(result.marker)(project.markers??=[]).push(result.marker);
    },result.marker?['노트로 마커 추가','Add marker from note']:['프로젝트 노트 편집','Edit project notes'])
  });
  markerRange=window.CutStudioMarkerRange.mount({getProject:()=>project,getRevision:()=>revision,getEndFrame:()=>frameCount(anim()),
    busy:()=>saving||exporting||importing||!!drag,timecode,plan:request=>json('/api/marker-range/plan',request),
    commit:bounds=>{mutate(()=>{project.exportRange=bounds;});refreshMarkers();}});
  window.CutStudioGuideExchange.mount({getProject:()=>project,getRevision:()=>revision,busy:()=>saving||exporting||importing,locale,
    commit:markers=>{mutate(()=>{project.markers=markers;},['마커 파일 가져오기','Import marker file']);refreshMarkers();}});
  const regionLift=window.CutStudioRegionLift.mount({getProject:()=>project,getRevision:()=>revision,getActive:()=>activeTrack,
    busy:()=>saving||exporting||importing||!!drag,label,makeId:uid,locale,commit:result=>{
      mutate(()=>{project.clips=result.clips;activeTrack=result.trackId;if(!project.clips.some(c=>c.id===selected))selected=null;releaseAll();},['구간 들어내기','Lift range']);refreshMarkers();regionExtract.refresh();
    }});
  const regionExtract=window.CutStudioRegionExtract.mount({getProject:()=>project,getRevision:()=>revision,getActive:()=>activeTrack,
    busy:()=>saving||exporting||importing||!!drag,label,makeId:uid,locale,commit:result=>{
      mutate(()=>{project.clips=result.clips;if(!project.clips.some(c=>c.id===selected))selected=null;releaseAll();
        features.emit('ripple',result.mode==='insert-gap'?{at:result.start,delta:result.length}:{at:result.end,delta:-result.length});},
        {'insert-gap':['빈 구간 삽입','Insert gap'],'remove-gap':['빈 구간 삭제','Remove gap']}[result.mode]??['구간 추출','Extract range']);refreshMarkers();regionLift.refresh();
    }});
  button('sequence-marks',()=>{stop();refreshMarkers();regionLift.refresh();regionExtract.refresh();$('marks-dialog').showModal();});
  button('marks-close',()=>$('marks-dialog').close());
  $('mark-new').addEventListener('submit',ev=>{
    ev.preventDefault();const name=$('mark-name');if(!name.value.trim())return;
    const at=frameCount(playhead), error=window.CutStudioMarkerPlacement.check((project.markers||[]).length,project.fps,at,'plain');
    if(error){notify(error==='MARKER_LIMIT'?'마커는 100개까지 추가할 수 있어요.':'요청을 마치지 못했어요.',true);return;}
    mutate(()=>{(project.markers??=[]).push({id:uid(),name:name.value.trim(),time:at/project.fps});},['마커 추가','Add marker']);
    name.value='';refreshMarkers();
  });
  for(const k of ['in','out'])button('range-'+k,()=>{
    mutate(()=>{(project.exportRange??={})[k]=frame(playhead);},['내보내기 구간 지정','Set export range']);refreshMarkers();
  });
  button('range-clear',()=>{mutate(()=>{project.exportRange={};},['내보내기 구간 지우기','Clear export range']);refreshMarkers();});
  button('range-export',()=>{if(rangeOk()){$('marks-dialog').close();void exportProject(true);}});
  button('range-png-sequence',()=>{if(rangeOk()){$('marks-dialog').close();void exportProject(true,'pngSequence');}});
  button('range-export-stems',()=>{if(rangeOk()){$('marks-dialog').close();void exportProject(true,'wavTrackStems');}});
  button('range-measure-loudness',()=>{if(rangeOk()){$('marks-dialog').close();void exportProject(true,'wavPcm24',true);}});
  button('range-export-flac',()=>{if(rangeOk()){$('marks-dialog').close();void exportProject(true,'flacPcm24');}});
  button('range-export-wav',()=>{if(rangeOk()){$('marks-dialog').close();void exportProject(true,'wavPcm24');}});
  button('range-tiff-sequence',()=>{if(rangeOk()){$('marks-dialog').close();void exportProject(true,'tiffSequence');}});
  const sequenceFormat={start:'이 맥에서 PNG 시퀀스 렌더링을 시작했어요.',finished:'PNG 시퀀스 ZIP을 만들었어요.',
                        saved:'PNG 시퀀스를 저장했어요: {0}',download:'PNG 시퀀스 ZIP 열기'};
  const tiffSequenceFormat={start:'이 맥에서 TIFF 시퀀스 렌더링을 시작했어요.',finished:'TIFF 시퀀스 ZIP을 만들었어요.',
                            saved:'TIFF 시퀀스를 저장했어요: {0}',download:'TIFF 시퀀스 ZIP 열기'};
  const renderFormats={
    mp4:{full:'MP4 내보내기',range:'구간 MP4 내보내기',start:'이 맥에서 MP4 렌더링을 시작했어요.',finished:'MP4 내보내기를 완료했어요.',saved:'MP4를 저장했어요: {0}',download:'MP4 열기'},
    hevc:{full:'HEVC 내보내기',range:'구간 HEVC 내보내기',start:'이 맥에서 HEVC 렌더링을 시작했어요.',finished:'HEVC 내보내기를 완료했어요.',saved:'HEVC MP4를 저장했어요: {0}',download:'HEVC 파일 열기'},
    prores422:{full:'MOV 내보내기',range:'구간 MOV 내보내기',start:'이 맥에서 ProRes 렌더링을 시작했어요.',finished:'MOV 내보내기를 완료했어요.',saved:'MOV를 저장했어요: {0}',download:'MOV 열기'},
    prores4444Alpha:{full:'투명 MOV 내보내기',range:'구간 투명 MOV 내보내기',start:'이 맥에서 투명 MOV 렌더링을 시작했어요.',finished:'투명 MOV 내보내기를 완료했어요.',saved:'투명 MOV를 저장했어요: {0}',download:'투명 MOV 열기'}
  };
  const stemsFormat={start:'트랙 스템 내보내기를 시작했어요.',finished:'트랙 스템 ZIP을 만들었어요.',
                     saved:'트랙 스템을 저장했어요: {0}',download:'트랙 스템 ZIP 받기'};
  const flacFormat={start:'FLAC 내보내기를 시작했어요.',finished:'FLAC 내보내기를 완료했어요.',saved:'FLAC를 저장했어요: {0}',download:'FLAC 받기'};
  const wavFormat={start:'WAV 내보내기를 시작했어요.',finished:'WAV 내보내기를 완료했어요.',
                   saved:'WAV를 저장했어요: {0}',download:'WAV 받기'};
  const hdr10CropFormat={start:'HDR10 10비트 자르기를 검증하는 중…',finished:'HDR10 10비트 자르기 출력을 저장했어요.',saved:'HDR10 자르기 MP4를 저장했어요: {0}',download:'HDR10 자르기 MP4 받기'};
  const hdr10Format={start:'HDR10 원본을 검증하는 중…',finished:'HDR10 원본 MP4 저장을 완료했어요.',saved:'HDR10 MP4를 저장했어요: {0}',download:'HDR10 MP4 열기'};
  const rec709Format={start:'Rec.709 사본을 확인하는 중…',finished:'Rec.709 MP4 원본 보존을 완료했어요.',saved:'Rec.709 MP4를 저장했어요: {0}',download:'Rec.709 MP4 열기'};
  const rec709TrimFormat={start:'Rec.709 자르기 출력을 준비하는 중…',finished:'Rec.709 자르기 출력을 저장했어요.',saved:'Rec.709 자르기 MP4를 저장했어요: {0}',download:'Rec.709 자르기 MP4 받기'};
  const rec709CutsFormat={start:'Rec.709 컷을 확인하는 중…',finished:'Rec.709 컷 보존 MOV를 저장했어요.',saved:'Rec.709 컷 MOV를 저장했어요: {0}',download:'Rec.709 컷 보존 MOV 받기'};
  let exportFormat='mp4', completedFormat=null;
  try{
    const storedFormat=localStorage.getItem('cut-studio-export-format');
    if(Object.hasOwn(renderFormats,storedFormat))exportFormat=storedFormat;
  }catch{}
  function showExportFormat(){
    const b=$('project-export'), fmt=renderFormats[exportFormat];
    const full=tr(fmt.full);
    b.querySelector('span').textContent=full;b.title=full;b.setAttribute('aria-label',full);
    $('range-export').textContent=tr(fmt.range);
    const en=document.documentElement.lang==='en';
    $('range-export-stems').textContent=en?'Export range stems ZIP':'구간 트랙 스템 ZIP';
    $('export-stems').textContent=en?'Export full stems ZIP':'전체 트랙 스템 ZIP';
    $('export-stems-note').textContent=en?'48 kHz Float32 stereo · Up to 30 seconds and six audio tracks · Pre-master · Includes track labels':
       '48 kHz 스테레오 Float32 · 전체 30초, 오디오 6트랙까지 · 마스터 처리 전 · 목록에 트랙 이름 포함';
    $('range-stems-master-label').textContent=$('export-stems-master-label').textContent=en?
      'Include final mix reference WAV in stems ZIP':'스템 ZIP에 최종 믹스 참조 WAV도 포함';
    $('range-stems-master-label').title=$('export-stems-master-label').title=en?
      '48 kHz PCM24 stereo · Program mix with master limiter · Track stems stay Float32 pre-master':
      '48 kHz 스테레오 PCM24 · 마스터 리미터 적용 최종 믹스 · 트랙 스템은 기존 Float32 유지';
    $('range-export-stems').title=$('export-stems-note').textContent;
    $('range-measure-loudness').textContent=en?'Measure range program loudness':'구간 프로그램 음량 측정';
    $('measure-program-loudness').textContent=en?'Measure full program loudness':'전체 프로그램 음량 측정';
    $('measure-program-note').textContent=en?
      'Measures EBU R128 program loudness and true peak from the final WAV mix. Does not change or save audio. Up to 120 seconds overall.':
      '최종 WAV 믹스의 EBU R128 음량과 트루 피크를 측정해요. 음량을 변경하거나 파일을 저장하지 않아요. 전체 120초까지 지원해요.';
    $('range-measure-loudness').title=$('measure-program-note').textContent;
    $('range-export-flac').textContent=en?'Export range FLAC':'구간 FLAC 내보내기';
    $('export-flac').textContent=en?'Export full FLAC':'전체 FLAC 내보내기';
    $('export-flac-note').textContent=en?'48 kHz · 24-bit stereo FLAC · Lossless compression of the edit mix.':'48 kHz · 24비트 스테레오 FLAC · 편집 믹스 무손실 압축.';
    $('range-export-wav').textContent=en?'Export range WAV':'구간 WAV 내보내기';
    $('export-wav').textContent=en?'Export full WAV':'전체 WAV 내보내기';
    $('export-wav-note').textContent=en?'48 kHz · 24-bit stereo PCM · Edit mix without video or additional loudness normalization.':
       '48 kHz · 24비트 스테레오 PCM · 영상과 별도 음량 정상화 없이 편집 믹스를 저장합니다.';
    if(completedFormat)$('export-link').textContent=tr((completedFormat==='wavTrackStems'?stemsFormat:completedFormat==='wavPcm24'?wavFormat:completedFormat==='flacPcm24'?flacFormat:completedFormat==='pngSequence'?sequenceFormat:completedFormat==='tiffSequence'?tiffSequenceFormat:completedFormat==='rec709TrimCrop'?rec709TrimFormat:completedFormat==='rec709Copy'?rec709Format:completedFormat==='rec709HardCuts'?rec709CutsFormat:completedFormat==='hdr10NativeCrop'?hdr10CropFormat:['hdr10SourceCopy','hdr10SourceTrim','hdr10HardCuts'].includes(completedFormat)?hdr10Format:renderFormats[completedFormat]).download);
  }
  const formatDialog=$('export-format-dialog'), formatForm=$('export-format-form');
  const loudnessChoices=new Set(['','-24','-23','-16','-14']);
  const loudnessPeaks=new Set(['-1','-2','-3']);
  const outputFpsChoices=new Set(['','24','25','30','50','60','24000/1001','30000/1001','60000/1001']);
  let outputFps='', outputSize='';
  const sizeChoice=v=>[...formatForm.elements.outputSize.options].some(o=>o.value===v);
  try{
    const saved=localStorage.getItem('cutStudioOutputFpsV1');
    if(outputFpsChoices.has(saved))outputFps=saved;
    const size=localStorage.getItem('cutStudioOutputSizeV1');
    if(sizeChoice(size))outputSize=size;
  }catch{}
  let loudnessTarget='',loudnessPeak='-1',videoBitrate='',audioBitrate='';
  const allowedAudioRates=new Set(['','96','128','192','256','320']);
  const validVideoRate=v=>typeof v==='string'&&/^\d{3,5}$/.test(v)&&Number(v)>=500&&Number(v)<=80000;
  try{
    const saved=JSON.parse(localStorage.getItem('cutStudioExportBitrateV1')||'{}');
    if(validVideoRate(saved.video))videoBitrate=saved.video;
    if(allowedAudioRates.has(saved.audio))audioBitrate=saved.audio;
  }catch{}
  const showRates=()=>{
    const format=formatForm.elements.format.value;
    formatForm.elements.videoBitrateKbps.disabled=format!=='mp4';
    formatForm.elements.audioBitrateKbps.disabled=!['mp4','hevc'].includes(format);
  };
  formatForm.addEventListener('change',showRates);
  const showPeak=()=>{formatForm.elements.truePeak.disabled=!formatForm.elements.loudness.value;};
  formatForm.elements.loudness.addEventListener('change',showPeak);
  const portraitPlan=$('portrait-output-plan');
  let portraitTicket=0;
  async function refreshPortraitPlan(){
    const ticket=++portraitTicket;
    portraitPlan.hidden=true;portraitPlan.textContent='';
    delete portraitPlan.dataset.plan;
    const size=formatForm.elements.outputSize.value,fps=formatForm.elements.outputFps.value;
    if(!formatDialog.open||size!=='2160x3840'||!['30','60'].includes(fps))return;
    const en=locale()==='en-US';
    portraitPlan.hidden=false;
    const input={width:project.width,height:project.height,projectFps:project.fps,ticks:Math.round(anim()*project.fps),
      format:formatForm.elements.format.value,outputFps:Number(fps)};
    try{
      const plan=await json('/api/export/portrait-profile-plan',input);
      if(ticket!==portraitTicket||!formatDialog.open)return;
      portraitPlan.dataset.plan=JSON.stringify(plan);
      portraitPlan.textContent=plan.status==='geometry_cadence_compatible'?
        (en?'Whole project: ':'전체 프로젝트: ')+plan.outputWidth+' × '+plan.outputHeight+' · '+plan.outputFrames+
        (en?' frames · fit ':' 프레임 · 맞춤 ')+plan.scaledWidth+' × '+plan.scaledHeight+
        (en?' · geometry/cadence only; render not tested.':' · 크기/프레임 검사만, 실제 출력 미검증.'):
        (en?'The whole-project duration is not exact at this cadence.':'전체 프로젝트 길이가 선택한 FPS에서 정확히 맞지 않아요.');
    }catch{
      if(ticket===portraitTicket&&formatDialog.open)portraitPlan.textContent=en?'Whole-project profile cannot be checked.':'전체 프로젝트 프로필을 확인할 수 없어요.';
    }
  }
  formatForm.addEventListener('change',refreshPortraitPlan);
  formatDialog.addEventListener('close',()=>{if(!formatDialog.open)portraitTicket++;});
  const encoderPolicy=window.CutStudioEncodePolicy?.mount(formatForm,formatDialog);
  const exportPresets=window.CutStudioExportPresets?.mount(formatForm,formatDialog);
  window.CutStudioHardwareDiagnostics?.mount(()=>Boolean(context));
  button('export-format-open',()=>{
    if(exporting||formatDialog.open)return;
    formatForm.elements.format.value=exportFormat;
    formatForm.elements.loudness.value=loudnessTarget;
    formatForm.elements.truePeak.value=loudnessPeak;showPeak();
    formatForm.elements.outputFps.value=outputFps;
    formatForm.elements.outputSize.value=outputSize;
    formatForm.elements.videoBitrateKbps.value=videoBitrate;
    formatForm.elements.audioBitrateKbps.value=audioBitrate;showRates();
    formatDialog.showModal();
    encoderPolicy?.open();exportPresets?.open();void refreshPortraitPlan();
  });
  button('export-format-close',()=>formatDialog.close());
  button('export-stems',()=>{formatDialog.close();void exportProject(false,'wavTrackStems');});
  button('measure-program-loudness',()=>{formatDialog.close();void exportProject(false,'wavPcm24',true);});
  button('export-flac',()=>{formatDialog.close();void exportProject(false,'flacPcm24');});
  button('export-wav',()=>{formatDialog.close();void exportProject(false,'wavPcm24');});
  button('export-hdr10-cuts',()=>{formatDialog.close();void exportProject(false,'hdr10HardCuts');});
  button('export-hdr10-native-crop',()=>{formatDialog.close();void exportProject(false,'hdr10NativeCrop');});
  button('export-hdr10-trim',()=>{formatDialog.close();void exportProject(false,'hdr10SourceTrim');});
  button('export-hdr10-source',()=>{formatDialog.close();void exportProject(false,'hdr10SourceCopy');});
  button('export-rec709-trim-crop',()=>{formatDialog.close();void exportProject(false,'rec709TrimCrop');});
  button('export-rec709-copy',()=>{formatDialog.close();void exportProject(false,'rec709Copy');});
  button('export-rec709-cuts',()=>{formatDialog.close();void exportProject(false,'rec709HardCuts');});
  formatForm.addEventListener('submit',ev=>{
    ev.preventDefault();
    const choice=new FormData(formatForm).get('format');
    if(!Object.hasOwn(renderFormats,choice)||encoderPolicy?.commit()===false)return;
    loudnessTarget=loudnessChoices.has(formatForm.elements.loudness.value)?formatForm.elements.loudness.value:'';
    loudnessPeak=loudnessPeaks.has(formatForm.elements.truePeak.value)?formatForm.elements.truePeak.value:'-1';
    const videoRate=formatForm.elements.videoBitrateKbps,audioRate=formatForm.elements.audioBitrateKbps;
    videoBitrate=videoRate.disabled||!videoRate.value||!videoRate.validity.valid?'':String(videoRate.valueAsNumber);
    audioBitrate=audioRate.disabled||!allowedAudioRates.has(audioRate.value)?'':audioRate.value;
    outputFps=outputFpsChoices.has(formatForm.elements.outputFps.value)?formatForm.elements.outputFps.value:'';
    outputSize=sizeChoice(formatForm.elements.outputSize.value)?formatForm.elements.outputSize.value:'';
    exportFormat=choice;
    try{
      localStorage.setItem('cut-studio-export-format',choice);
      localStorage.setItem('cutStudioOutputFpsV1',outputFps);
      localStorage.setItem('cutStudioOutputSizeV1',outputSize);
      localStorage.setItem('cutStudioExportBitrateV1',JSON.stringify({video:videoBitrate,audio:audioBitrate}));
    }catch{}
    showExportFormat();formatDialog.close();
  });
  window.addEventListener('cutstudio:language',showExportFormat);
  showExportFormat();
  // This list is intentionally page-session only. The existing backend owns
  // each accepted snapshot and offers one worker + one queued job globally.
  async function renderRequest(path,body){
    const controller=new AbortController();
    const timer=setTimeout(()=>controller.abort(),body===undefined||path==='/api/render-cancel'?10000:90000);
    try{
      const r=await fetch(path,{signal:controller.signal,...(body===undefined?{}:{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body})});
      const data=await r.json().catch(()=>({}));
      if(!r.ok){const error=new Error(data.error||tr('요청을 마치지 못했어요.'));error.httpStatus=r.status;throw error;}
      return data;
    }finally{clearTimeout(timer);}
  }
  const renderQueue=window.CutStudioRenderQueue.create({
    post:renderRequest,get:renderRequest,wait:ms=>new Promise(resolve=>setTimeout(resolve,ms)),change:renderQueueChanged
  });
  const renderRows=new Map();
  function queueVisible(open){
    $('render-queue-panel').hidden=!open;$('render-queue-open').setAttribute('aria-expanded',String(open));
    if(!open&&document.activeElement.closest?.('#render-queue-panel'))$('render-queue-open').focus();
  }
  button('render-queue-open',()=>queueVisible($('render-queue-panel').hidden));
  button('render-queue-close',()=>queueVisible(false));
  function footerJob(){return [...renderQueue.jobs].reverse().find(j=>j.id&&window.CutStudioRenderQueue.active(j));}
  button('export-cancel',()=>{const job=footerJob();if(job&&renderQueue.canCancel(job))void renderQueue.cancel(job);});
  function queueStatus(job){
    if(job.state==='submitting')return tr('내보내기를 시작하는 중…');
    if(job.state==='uncertain')return tr('시작 응답을 확인하지 못했어요. 작업이 실행 중일 수 있어요.');
    if(job.state==='rejected')return translateError(job.error||'요청을 마치지 못했어요.');
    if(job.state==='cancelled')return tr('내보내기를 취소했어요.');
    if(job.state==='failed')return translateError(job.error||'내보내기를 완료하지 못했어요.');
    if(job.state==='complete')return job.measuring?programLoudnessText(job.report,job.range):tr(job.fmt.finished);
    if(job.cancelling)return tr('취소 요청 확인 중…');
    if(job.paused)return tr('작업 상태를 확인하지 못했어요. 다시 상태 확인을 눌러 주세요.');
    if(job.state==='queued')return tr('렌더 대기 중');
    return tr(({packaging:'PNG 묶는 중 {0}%',audioPackaging:'스템 ZIP 묶는 중 {0}%',programLoudness:'프로그램 음량 측정 중…',loudnessMeasure:'내보낸 음량 측정 중…',loudnessApply:'내보낸 음량 조정 중…',loudnessVerify:'최종 음량 확인 중…'})[job.phase]??'렌더링 {0}%',job.percent);
  }
  function renderQueueRows(){
    const list=$('render-queue-list'), count=features.filter('renderJobCount',renderQueue.jobs.filter(window.CutStudioRenderQueue.active).length);
    $('render-queue-open').textContent=tr('렌더 작업')+' ('+count+')';
    $('render-queue-heading').textContent=tr('렌더 작업');
    $('render-queue-note').textContent=tr('현재 페이지에서 시작한 작업만 보여요. 최대 두 작업, 새로고침 또는 앱 종료 시 목록이 사라져요.');
    const retained=new Set(renderQueue.jobs);
    for(const [job,row] of renderRows)if(!retained.has(job)){row.li.remove();renderRows.delete(job);}
    for(const job of renderQueue.jobs){
      let row=renderRows.get(job);
      if(!row){
        const li=el('li'),title=el('strong'),status=el('span'),bar=el('progress'),actions=el('div','render-job-actions');
        bar.max=100;
        const cancel=el('button'),resume=el('button'),forget=el('button'),download=el('a');
        for(const b of [cancel,resume,forget])b.type='button';
        cancel.addEventListener('click',()=>void renderQueue.cancel(job));resume.addEventListener('click',()=>renderQueue.resume(job));
        forget.addEventListener('click',()=>{if(confirm(tr('작업이 완료됐는지 알 수 없어요. 다시 내보내지 않고 이 불확실한 행만 지울까요?')))renderQueue.forgetUncertain(job);});
        actions.append(cancel,resume,forget,download);li.append(title,status,bar,actions);list.append(li);
        row={li,title,status,bar,cancel,resume,forget,download};renderRows.set(job,row);
      }
      row.title.textContent='#'+job.serial+' · '+job.name+' · '+tr('편집 시점 {0}',job.revision)+' · '+tr(job.measuring?'음량 측정':job.fmt.full??job.fmt.download)+' · '+tr(job.range?'선택 구간':'전체 타임라인')+(job.range?' '+job.rangeLabel:'');
      row.li.dataset.job=job.id??'';row.li.hidden=features.filter('renderRowHidden',false,job);
      row.status.textContent=queueStatus(job);row.bar.value=job.percent;row.bar.setAttribute('aria-label',tr('렌더 작업')+' #'+job.serial);
      row.cancel.textContent=tr('내보내기 취소');row.cancel.hidden=!job.id||!window.CutStudioRenderQueue.active(job);row.cancel.disabled=!renderQueue.canCancel(job);
      row.resume.textContent=tr('상태 다시 확인');row.resume.hidden=!job.paused||!job.id||!window.CutStudioRenderQueue.active(job);row.resume.disabled=job.polling||job.cancelling;
      row.forget.textContent=tr('불확실한 행만 지우기');row.forget.hidden=job.state!=='uncertain';
      row.download.hidden=!job.output;
      if(job.output){row.download.href=job.output.url+'?download=1';row.download.download=job.output.filename;row.download.textContent=tr(job.fmt.download);}
      features.emit('renderJob',{job,node:row.li});
    }
  }
  function renderQueueChanged(job,previous){
    exporting=!renderQueue.canSubmit();
    for(const id of ['project-export','export-format-open'])$(id).disabled=exporting;
    for(const id of ['range-export','range-export-stems','range-export-wav','range-export-flac','range-measure-loudness','range-png-sequence','range-tiff-sequence'])$(id).disabled=exporting||!rangeOk();
    trackLoudnessButtons();
    const cancel=$('export-cancel'), selectedJob=footerJob();
    cancel.hidden=!selectedJob;cancel.disabled=!selectedJob||!renderQueue.canCancel(selectedJob);
    if(selectedJob){cancel.textContent=tr('내보내기 취소')+' #'+selectedJob.serial;cancel.setAttribute('aria-label',cancel.textContent+' '+selectedJob.name);}
    renderQueueRows();
    if(!job)return;
    const label=window.CutStudioEncodePolicy?.routeLabel(job.encodingRoute)||'';
    if(job===renderQueue.jobs.at(-1)||job.state!==previous){
      setExportStatus(queueStatus(job)+(label?' · '+label:''));
    }
    if(job.state===previous)return;
    if(job.state==='complete'){
      if(job.output){
        completedFormat=job.selectedFormat;const link=$('export-link');
        link.href=job.output.url+'?download=1';link.download=job.output.filename;link.textContent=tr(job.fmt.download);link.hidden=false;
        notify(job.fmt.saved,false,job.output.filename);
      }else notify(queueStatus(job));
    }else if(job.state==='cancelled')notify('내보내기를 취소했어요.');
    else if(['failed','rejected','uncertain'].includes(job.state))notify(queueStatus(job),true);
  }
  window.addEventListener('cutstudio:language',()=>{renderQueueRows();const j=footerJob();if(j){const c=$('export-cancel');c.textContent=tr('내보내기 취소')+' #'+j.serial;c.setAttribute('aria-label',c.textContent+' '+j.name);}});
  function programLoudnessText(report,range){
    const n=x=>Number.isFinite(x)?x.toFixed(1):'—';
    const prefix=report.scope==='preMasterFloat32'?
      (report.trackName+' · '+tr(range?'구간 트랙 음량 (마스터 전)':'전체 트랙 음량 (마스터 전)')):
      tr(range?'구간 음량':'전체 음량');
    const summary=prefix+' · '+n(report.integratedLufs)+' LUFS · '+n(report.truePeakDbtp)+' dBTP · LRA '+n(report.loudnessRangeLu)+' LU';
    const note={short:'0.4초 미만 구간에서는 트루 피크만 표시해요.',silence:'무음',belowGate:'음량 측정 기준 미만'}[report.status];
    const routing={muted:'트랙 음소거 적용',excludedBySolo:'솔로 설정으로 제외'}[report.routing];
    return summary+(routing?' · '+tr(routing):'')+(note?' · '+tr(note):'');
  }
  async function exportProject(range=false,override=null,measureProgram=false,measureTrack=null) {
    if(exporting&&!features.filter('queueExport',false))return;
    const measuring=measureProgram||measureTrack!==null;
    if(project.version===2&&(!groups||!groups.renderSupported(override??exportFormat,measuring))){notify(locale()==='en-US'?'Save an ordinary project copy for this export format or measurement.':'이 출력 형식 또는 측정은 일반 프로젝트 사본을 저장한 뒤 사용하세요.',true);return;}
    if(range===true&&!rangeOk()){notify('시작과 끝은 타임라인 안에 있고 시작이 끝보다 빨라야 해요.',true);return;}
    if(!anim()){notify('내보낼 타임라인이 비어 있어요.',true);return;}
    const link=$('export-link'), selectedFormat=override??exportFormat,
          fmt=selectedFormat==='wavTrackStems'?stemsFormat:selectedFormat==='wavPcm24'?wavFormat:selectedFormat==='flacPcm24'?flacFormat:selectedFormat==='pngSequence'?sequenceFormat:selectedFormat==='tiffSequence'?tiffSequenceFormat:selectedFormat==='rec709TrimCrop'?rec709TrimFormat:selectedFormat==='rec709Copy'?rec709Format:selectedFormat==='rec709HardCuts'?rec709CutsFormat:selectedFormat==='hdr10NativeCrop'?hdr10CropFormat:['hdr10SourceCopy','hdr10SourceTrim','hdr10HardCuts'].includes(selectedFormat)?hdr10Format:renderFormats[selectedFormat];
    const payload=['rec709TrimCrop','rec709Copy','rec709HardCuts','hdr10SourceCopy','hdr10SourceTrim','hdr10HardCuts','hdr10NativeCrop','wavPcm24','flacPcm24','wavTrackStems'].includes(selectedFormat)?{...project,exportFormat:selectedFormat,
        ...(measureProgram?{measureProgramLoudness:true}:{}),
        ...(measureTrack!==null?{measureTrackLoudness:measureTrack}:{}),
        ...(selectedFormat==='wavTrackStems'?{stemsMasterReference:measureTrack===null&&$(range===true?'range-stems-master':'export-stems-master').checked}:{})}:{
        ...project,exportFormat:selectedFormat,encodeAcceleration:encoderPolicy?.active()??'auto',
        outputSize:!['pngSequence','tiffSequence'].includes(selectedFormat)&&outputSize?outputSize:null,
        outputFps:!['pngSequence','tiffSequence'].includes(selectedFormat)&&outputFps?(outputFps.includes('/')?outputFps:Number(outputFps)):null,
        videoBitrateKbps:selectedFormat==='mp4'&&videoBitrate?Number(videoBitrate):null,
        audioBitrateKbps:['mp4','hevc'].includes(selectedFormat)&&audioBitrate?Number(audioBitrate):null,
        loudnessTarget:!['pngSequence','tiffSequence'].includes(selectedFormat)&&loudnessTarget?Number(loudnessTarget):null,
        loudnessPeak:!['pngSequence','tiffSequence'].includes(selectedFormat)&&loudnessTarget?Number(loudnessPeak):null
      };
    const request=features.filter('exportPayload',payload,{range:range===true,format:selectedFormat,measuring});
    if(features.filter('queueExport',false,request,{range:range===true,format:selectedFormat,measuring}))return;
    const entry=renderQueue.start(range===true?'/api/render-range':'/api/render',request,{
      name:String(project.name??'').slice(0,80),revision,range:range===true,measuring,selectedFormat,fmt,
      rangeLabel:range===true?timecode(project.exportRange.in)+'–'+timecode(project.exportRange.out):''
    });
    if(entry){link.hidden=true;notify(measuring?'프로그램 음량 측정 중…':fmt.start);}
  }
  $('import-hdr10-source')?.addEventListener('click',()=>$('media-hdr10-input')?.click());
  $('media-hdr10-input')?.addEventListener('change',ev=>{const files=[...ev.target.files];ev.target.value='';void upload(files,'pq-hdr10-retain-with-sdr-v1');});
  $('import-pq-sdr')?.addEventListener('click',()=>$('media-pq-input')?.click());
  $('media-pq-input')?.addEventListener('change',ev=>{const files=[...ev.target.files];ev.target.value='';void upload(files,'pq-bt2020-to-sdr-bt709-mobius-v1');});
  $('import-hlg-sdr')?.addEventListener('click',()=>$('media-hlg-input')?.click());
  $('media-hlg-input')?.addEventListener('change',ev=>{
    const files=[...ev.target.files];ev.target.value='';void upload(files,'hlg-bt2020-reference-to-sdr-bt709-mobius-v1');
  });
  $('media-input')?.addEventListener('change',ev=>{const files=[...ev.target.files];ev.target.value='';void upload(files);});
  button('image-sequence-open',()=>$('image-sequence-input').click());
  $('image-sequence-input').addEventListener('change',ev=>{const files=[...ev.target.files];ev.target.value='';void uploadSequence(files);});
  for(const id of ['media-import','import-media'])button(id,()=>$('media-input')?.click());
  $('asset-list')?.addEventListener('dragover',ev=>{if(ev.dataTransfer.types.includes('Files'))ev.preventDefault();});
  $('asset-list')?.addEventListener('drop',ev=>{if(ev.dataTransfer.files.length){ev.preventDefault();void upload([...ev.dataTransfer.files]);}});
  $('project-name')?.addEventListener('change',ev=>{const v=ev.target.value.trim();if(v&&v!==project.name)mutate(()=>{project.name=v;},['프로젝트 이름 변경','Rename project']);else updateTitle();});
  function zoomViewport(){
    const scroll=$('timeline-scroll');if(!scroll)return null;
    // scrollLeft is rounded to device pixels. Until someone scrolls, the exact place is known.
    const left=scroll.scrollLeft===exactScroll?.dom?exactScroll.left:Math.max(0,scroll.scrollLeft);
    return {scroll:left,width:scroll.clientWidth,header:HEADER};
  }
  function zoomAllowed(){return !drag&&!timelineScrubbing&&!document.querySelector('dialog[open]');}
  function refreshZoomControls(){
    const slider=$('timeline-zoom');if(!slider)return;
    slider.value=String(zoom);slider.setAttribute('aria-valuetext',tr('{0}픽셀/초',zoom));
    slider.title=tr('재생 헤드를 기준으로 확대합니다. 타임라인 위에서 Alt+휠로 포인터 중심 확대를 할 수 있어요.');
    for(const [id,key] of [['timeline-zoom-out','타임라인 축소'],['timeline-zoom-in','타임라인 확대']]){
      const b=$(id);if(b){b.title=tr(key);b.setAttribute('aria-label',tr(key));}
    }
    $('timeline-zoom-out').disabled=zoom<=timelineZoom.MIN;
    $('timeline-zoom-in').disabled=zoom>=timelineZoom.MAX;
    const chosen=new Set(selectedIds());
    $('timeline-fit-selection').disabled=!project.clips.some(c=>chosen.has(c.id));
    $('timeline-fit-all').textContent=tr('전체 맞춤');
    $('timeline-fit-selection').textContent=tr('선택 맞춤');
    const overview=timelineZoom.overview(zoom,project.fps),narrow=!overview&&project.clips.some(c=>!timelineZoom.interaction(zoom,project.fps,c.duration).pointer);
    const mode=$('timeline-zoom-mode'),message=overview?tr('전체 보기: 포인터 편집 잠금'):narrow?tr('짧은 클립: 키보드로 선택'):tr('정밀 보기');
    if(mode.textContent!==message)mode.textContent=message;
    mode.title=tr(overview?'확대 후 타임라인에서 직접 편집하세요.':narrow?'짧은 클립: 키보드로 선택하세요.':'정밀 보기');
  }
  let wheelZoom=null,wheelFrame=0,pointerAnchor=null;
  function cancelWheelZoom(){if(wheelFrame)cancelAnimationFrame(wheelFrame);wheelFrame=0;wheelZoom=null;}
  function applyViewZoom(plan){
    if(!plan||!zoomAllowed()){refreshZoomControls();return;}
    const begun=performance.now();
    cancelWheelZoom();plannedScroll=plan.scroll;
    zoom=plan.zoom;zoomExtentAnchor=plan.visibleRight??0;renderTimeline();
    plannedScroll=null;
    const s=$('timeline-scroll'),left=timelineZoom.clampScroll(plan.scroll,s.scrollWidth,s.clientWidth);
    s.scrollLeft=left;exactScroll={left,dom:s.scrollLeft};refreshClipWindow();
    window.CutStudioTimelinePerformance?.painted('zoom',begun);
  }
  function zoomAround(next,pointer=null){
    if(!zoomAllowed()){refreshZoomControls();return;}
    const scroll=$('timeline-scroll'),view=zoomViewport(),last=pointerAnchor;
    // A pointer that rests keeps its time over many steps, also after an end of the timeline stopped the view.
    const held=pointer!==null&&last&&last.project===project.id&&last.zoom===zoom&&last.dom===scroll.scrollLeft&&Math.abs(last.x-pointer)<=1?last.time:null;
    const plan=timelineZoom.anchor(view,zoom,next,pointer===null?{playhead}:{pointer,held});
    applyViewZoom(plan);
    pointerAnchor=plan&&pointer!==null?{project:project.id,zoom,dom:scroll.scrollLeft,x:pointer,time:plan.time}:null;
  }
  function fitTimeline(selection){
    if(!zoomAllowed())return;
    const chosen=new Set(selection?selectedIds():[]),clips=project.clips.filter(c=>chosen.has(c.id));
    if(selection&&!clips.length)return;
    const projectEnd=timelineZoom.projectEnd(project);
    if(!selection&&projectEnd===null)return;
    const start=selection?Math.min(...clips.map(c=>c.start)):0;
    const end=selection?Math.min(UPPER_TIME,Math.max(...clips.map(c=>c.start+c.duration))):Math.max(projectEnd,window.CutStudioProjectNotes.extent(project));
    const plan=timelineZoom.fit(zoomViewport(),start,selection?end:end||20);
    if(!plan)return;applyViewZoom(plan);
    if(!plan.fits)notify('현재 창에서는 전체 범위를 한 번에 표시할 수 없어요.',true);
  }
  $('timeline-zoom')?.addEventListener('input',ev=>zoomAround(Number(ev.target.value)));
  $('timeline-zoom')?.addEventListener('keydown',ev=>{
    if(ev.isComposing||ev.altKey||ev.ctrlKey||ev.metaKey||ev.shiftKey||!zoomAllowed())return;
    if(['ArrowLeft','ArrowDown','ArrowRight','ArrowUp'].includes(ev.key)){
      ev.preventDefault();ev.stopPropagation();zoomAround(zoom*(['ArrowLeft','ArrowDown'].includes(ev.key)?1/1.25:1.25));
    }
  });
  button('timeline-zoom-out',()=>zoomAround(zoom/1.25));
  button('timeline-zoom-in',()=>zoomAround(zoom*1.25));
  button('timeline-fit-all',()=>fitTimeline(false));button('timeline-fit-selection',()=>fitTimeline(true));
  // The steps of one frame are combined. `power` is the natural logarithm of the zoom factor.
  function queueZoom(x,power){
    wheelZoom={pid:project.id,x,power:limit((wheelZoom?.pid===project.id?wheelZoom.power:0)+power,-1.2,1.2)};
    if(!wheelFrame)wheelFrame=requestAnimationFrame(()=>{
      wheelFrame=0;const pending=wheelZoom;wheelZoom=null;
      if(pending?.pid===project.id&&zoomAllowed())zoomAround(zoom*Math.exp(pending.power),pending.x);
    });
  }
  // The pointer's place in the visible timeline, or null outside the lanes.
  function zoomPointer(ev){
    const scroll=$('timeline-scroll'),v=zoomViewport(),x=ev.clientX-scroll.getBoundingClientRect().left-scroll.clientLeft;
    return !v||x<HEADER||x>v.width?null:x;
  }
  const wheelPixels=ev=>limit(ev.deltaY*(ev.deltaMode===1?16:ev.deltaMode===2?$('timeline-scroll').clientWidth:1),-240,240);
  $('timeline-scroll')?.addEventListener('wheel',ev=>{
    if(!ev.altKey||ev.ctrlKey||ev.metaKey||ev.shiftKey||ev.isComposing||!zoomAllowed()||!ev.target.closest?.('.tl-line'))return;
    if(document.activeElement?.matches?.('textarea,input:not([type=range]):not([type=checkbox]),[contenteditable]:not([contenteditable=false])'))return;
    const x=zoomPointer(ev);if(x===null||!Number.isFinite(ev.deltaY)||ev.deltaY===0)return;
    ev.preventDefault();queueZoom(x,-wheelPixels(ev)*.0025);
  },{passive:false});
  // A trackpad pinch arrives as a wheel event with Control, and in Safari as gesture events.
  $('timeline-scroll')?.addEventListener('wheel',ev=>{
    if(!ev.ctrlKey||ev.altKey||ev.metaKey||ev.shiftKey)return;
    ev.preventDefault();
    const x=zoomPointer(ev),step=wheelPixels(ev);
    if(x!==null&&step&&zoomAllowed())queueZoom(x,-step*(Math.abs(step)<40?.01:.0025));
  },{passive:false});
  let gestureScale=1;
  $('timeline-scroll')?.addEventListener('gesturestart',ev=>{ev.preventDefault();gestureScale=1;});
  $('timeline-scroll')?.addEventListener('gesturechange',ev=>{
    ev.preventDefault();const x=zoomPointer(ev);
    if(!(ev.scale>0))return;
    if(x!==null&&zoomAllowed())queueZoom(x,Math.log(ev.scale/gestureScale));
    gestureScale=ev.scale;
  });
  window.addEventListener('cutstudio:language',refreshZoomControls);
  $('new-project-form')?.addEventListener('submit',ev=>{
    ev.preventDefault();const frm=new FormData(ev.target);const size=String(frm.get('profile')||'1920x1080').split('x').map(Number);
    loadProject(createProject(String(frm.get('name')||'').trim()||tr('새 프로젝트'),size[0]||1920,size[1]||1080,Number(frm.get('fps'))||30));
    changed('new_project_created');updateTitle();$('new-overlay')?.close();notify('새 프로젝트를 만들었어요.');
  });
  window.CutStudioProjectAuthoredMetadata.mount({get:()=>({id:project.id,revision,metadata:project.projectMetadata??{}}),
    apply:metadata=>mutate(()=>{if(Object.keys(metadata).length)project.projectMetadata=metadata;else delete project.projectMetadata;},['프로젝트 메타데이터 변경','Change project metadata']),notify});
  button('project-new',newProject);button('project-save',save);button('project-open',openProjects);button('project-export',exportProject);
  button('undo',undo);button('redo',redo);button('add-text',addText);button('add-track',()=>addTrack('visual'));button('add-audio-track',()=>addTrack('audio'));
  button('split-clip',()=>splitClip());button('delete-clip',()=>removeClip());button('playback-toggle',togglePlayback);
  groups?.mount({getProject:()=>project,getSelection:()=>selected,getSelected:()=>selectedIds(),getRevision:()=>revision,busy:()=>!!drag,
    stop,makeId:uid,label,notify,language:locale,
    ordinaryCopy:async()=>{const copy=await json('/api/clip-groups/ordinary-copy',{project:clone(project),acknowledged:true});
      return copy?.project?.version===1&&typeof copy.project.id==='string'&&copy.project.id!==project.id;},
    choose:groupId=>select(project.clipGroups?.find(g=>g.id===groupId)?.members[0].clipId??null),
    apply:(kind,change)=>{
      if(drag)return false;
      return mutateGrouped(()=>{groups.applyMetadata(project,change);selected=change.memberIds[0]??null;activeTrack=project.clips.find(c=>c.id===selected)?.trackId??activeTrack;},true,
        kind==='create'?['클립 그룹 만들기','Group clips']:['클립 그룹 해제','Ungroup clips']);
    }
  });
  window.CutStudioClipBatchMove?.mount({getProject:()=>project,getSelection:()=>selected,getSelected:()=>selectedIds(),getRevision:()=>revision,
    label,stop,busy:()=>!!drag,maxTime:UPPER_TIME,language:locale,notify,
    planSelection:(p,ids,delta,maxFrame)=>groups.move(p,ids,delta,maxFrame,window.CutStudioClipBatchMove.planKeeping),
    apply:changes=>{
      if(drag||!changes.length)return false;
      const patches=new Map(changes.map(change=>[change.id,change]));
      if(patches.size!==changes.length||changes.some(change=>{
        const c=project.clips.find(c=>c.id===change.id);
        return !c||c.trackId!==change.trackId||trackLocked(c.trackId)||frameCount(c.start)!==change.beforeFrame;
      }))return false;
      const step=()=>{for(const c of project.clips)if(patches.has(c.id))c.start=patches.get(c.id).start;releaseAll();};
      const name=['클립 '+changes.length+'개 이동','Move '+changes.length+' clips'];
      if(project.version===groups?.VERSION)return mutateGrouped(step,true,name);
      mutate(step,name);return true;
    }
  });
  window.CutStudioPrecisionEdit?.mount({getProject:()=>project,getSelection:()=>selected,label,stop,maxTime:UPPER_TIME,
    apply:changes=>{
      const patches=new Map(changes.map(change=>[change.id,change.patch]));
      mutate(()=>{
        for(const c of project.clips)if(patches.has(c.id))Object.assign(c,patches.get(c.id));
        releaseAll();
      },['정밀 편집','Precision edit']);
    },
    notify:key=>notify(key==='precisionDone'?'프레임 편집을 적용했어요. 실행 취소로 되돌릴 수 있습니다.':'먼저 타임라인에서 편집할 클립을 선택하세요.',key!=='precisionDone')
  });
  window.CutStudioRetime?.mount({
    get:()=>{const clip=project.clips.find(c=>c.id===selected);return {
      clip,neighbors:clip?project.clips.filter(c=>c.id!==clip.id&&c.trackId===clip.trackId):[],asset:clip&&sourceOf(clip),locked:clip&&clipLocked(clip),playhead,fps:project.fps,profile:{width:project.width,height:project.height},projectId:project.id,label:clip&&label(clip)
    };},
    stop,notify,apply:(id,setting)=>mutate(()=>{
      const c=project.clips.find(c=>c.id===id);if(!c)return;
      if(setting.twoStep){
        const fps=project.fps;
        const makePart=({startFrame,sourceFrame,length,rate})=>({
          start:startFrame/fps,sourceIn:sourceFrame/fps,duration:length/fps,ratePercent:rate,
          ...(setting.maskSourceSpan?{maskSourceSpan:{...setting.maskSourceSpan}}:{})
        });
        const [first,second]=setting.twoStep;
        const right={...c,...makePart(second),id:uid()};
        Object.assign(c,makePart(first));
        project.clips.splice(project.clips.indexOf(c)+1,0,right);
        selected=right.id;
        releaseAll();return;
      }
      delete c.ratePercent;delete c.freezeAt;delete c.reverseVideo;delete c.reverseAudio;delete c.speedCurve;delete c.curveHold;delete c.curveAudio;delete c.frameInterpolation;
      if(setting.speedCurve)c.speedCurve=setting.speedCurve;
      else if(setting.reverseVideo)c.reverseVideo=true;
      else if(setting.freezeAt!=null)c.freezeAt=setting.freezeAt;
      else if(setting.percent!==100)c.ratePercent=setting.percent;
      if(setting.reverseAudio)c.reverseAudio=true;
      if(setting.curveHold)c.curveHold=setting.curveHold;
      if(setting.curveAudio)c.curveAudio=true;
      if(setting.frameInterpolation)c.frameInterpolation=setting.frameInterpolation;
      releaseAll();
    },['재생 속도 변경','Change speed'])
  });
  button('seek-start',()=>{stop();setTime(0);});button('seek-end',()=>{stop();setTime(anim());});
  for(const [id,dialog] of [['close-project-open','open-overlay'],['close-project-new','new-overlay'],['close-project-export','export-overlay']])button(id,() => $(dialog)?.close());
  const shortcuts=window.CutStudioShortcuts;
  shortcuts?.mount();
  const effectTarget=()=>project.clips.find(c=>c.id===selected&&!trackLocked(c.trackId)&&!groupOf(c)
    &&['image','video'].includes(c.kind)&&(c.effects?.length??0)<8);
  window.CutStudioCommands?.mount({
    getAssets:()=>project.assets,openAsset:openSource,addAsset,
    getFeatures:()=>features.commands().filter(c=>features.isEnabled(c)),runFeature:id=>features.run(id),
    getEffects:()=>{const c=effectTarget(),fx=window.CutStudioFx;return c?(fx?.catalog()??[]).filter(f=>f.type!=='centeredVignette'||fx.canVignette(c,project.assets.find(a=>a.id===c.assetId),project.fps,project.stillWorkingColor)):[];},
    addEffect:type=>{
      const clip=effectTarget(),effect=window.CutStudioFx?.create(type);
      if(clip&&effect&&(type!=='centeredVignette'||window.CutStudioFx.canVignette(clip,project.assets.find(a=>a.id===clip.assetId),project.fps,project.stillWorkingColor)))updateClip(clip.id,{effects:[...(clip.effects??[]),effect]});
    }
  });

  window.addEventListener('keydown',ev=>{
    const target=ev.target instanceof Element?ev.target:null;
    const context={
      textEntry:!!(target?.isContentEditable||target?.closest('input,textarea,select,[role="textbox"],[role="combobox"]')),
      dialogOpen:!!document.querySelector('dialog[open]'),
      nativeSpace:!!target?.closest('button,a[href],summary,[role="checkbox"],[role="switch"],[role="menuitem"],[role="slider"],[role="separator"],[role="button"]:not(.tl-clip)'),
      nativeArrows:!!target?.closest('[role="slider"],[role="separator"],[role="menu"],[role="listbox"],[role="tablist"]'),
      selected:!!selected||features.filter('selectedTransitions',[]).length>0
    };
    const routing=shortcuts.route(ev,context);
    if(!routing.preventDefault){features.key(ev,context);return;}
    ev.preventDefault();
    if(!routing.invoke)return;
    const actions={save,undo,redo,play:togglePlayback,reverse:()=>shuttle(-1),stop,forward:()=>shuttle(1),
      previous:()=>{stop();setTime(frame(playhead-1/project.fps));},
      next:()=>{stop();setTime(frame(playhead+1/project.fps));},
      split:()=>splitClip(),remove:()=>removeClip()};
    void actions[routing.action]();
  });
  window.CutStudioAdjustment?.mount({
    get:()=>project,stop,notify,
    commit:(recipe,key)=>{
      const o=project.tracks.findIndex(t=>t.id===recipe.ownerId&&t.type==='visual'&&t.role!=='caption');
      const targets=recipe.version===1?[recipe.targetId]:recipe.targetIds;
      if(!targets.length||targets.some(id=>{
        const t=project.tracks.findIndex(t=>t.id===id&&t.type==='visual'&&t.role!=='caption');
        return t<0||o<=t;
      }))return false;
      mutate(()=>{project[key]=recipe;},['조정 레이어 적용','Apply adjustment layer']);return true;
    },
    clear:key=>{if(project[key])mutate(()=>{delete project[key];},['조정 레이어 해제','Remove adjustment layer']);}
  });
  window.CutStudioTitleMotion?.mount({
    fonts:()=>availableTitleFonts,stop,
    add:patch=>{
      const track=project.tracks.find(t=>t.id===activeTrack&&t.type==='visual'&&t.role!=='caption'&&!t.locked&&!t.muted)
        ?? [...project.tracks].reverse().find(t=>t.type==='visual'&&t.role!=='caption'&&!t.locked&&!t.muted);
      const at=frame(playhead);
      if(!track||project.clips.length>=180||at+patch.duration>UPPER_TIME+1e-8||!availableTitleFonts.includes(patch.fontFamily))return false;
      mutate(()=>{
        const c=normaliseClip({...baseClip(),...patch,id:uid(),trackId:track.id,kind:'text',start:at});
        project.clips.push(c);selected=c.id;activeTrack=track.id;
      },['제목 애니메이션 추가','Add animated title']);
      notify('편집 가능한 모션 제목을 추가했어요.');
      return true;
    }
  });
  // Both the single-title and sequence entry points use the same checked
  // destination, capture token and one editing/undo transaction.
  function applyMogrtTitlePlan(plan,multiple){
    if(!plan)return false;
    const existing=plan.trackId===null?null:project.tracks.find(t=>t.id===plan.trackId);
    if(plan.trackId!==null&&!existing)return false;
    const track=existing??{id:uid(),type:'visual',name:locale()==='en-US'?
      (multiple?'Imported titles':'Imported title'):(multiple?'가져온 제목들':'가져온 제목'),muted:false};
    const clips=plan.rows.map(row=>normaliseClip({...baseClip(),id:uid(),trackId:track.id,kind:'text',
      ...row}));
    if(clips.some((c,i)=>c.start!==plan.rows[i].start||c.duration!==plan.rows[i].duration||c.text!==plan.rows[i].text||
       c.fontSize!==plan.rows[i].fontSize||c.fontFamily!==plan.rows[i].fontFamily||c.color!==plan.rows[i].color))return false;
    stop();
    mutate(()=>{
      if(!existing)project.tracks.push(track);
      project.clips.push(...clips);selected=clips[0].id;activeTrack=track.id;
    },['템플릿 제목 추가','Add template titles']);
    notify(locale()==='en-US'?(multiple?'Added editable title sequence.':'Added the source text as a plain title.'):
      (multiple?'편집 가능한 제목 시퀀스를 추가했어요.':'소스 텍스트를 일반 제목으로 추가했어요.'));
    return true;
  }
  window.CutStudioMogrtText?.mount({
    context:()=>({id:project.id,at:frame(playhead),revision,fps:project.fps}),
    add:(ctx,value,color='#ffffff')=>{
      const plan=window.CutStudioMogrtSequencePlan?.singlePlan({context:ctx,project,revision,at:frame(playhead),
        value,color,maxTime:UPPER_TIME,font:availableTitleFonts[0]});
      return applyMogrtTitlePlan(plan,false);
    },
    sequence:(ctx,controls,indices,colorIndex)=>{
      const plan=window.CutStudioMogrtSequencePlan?.sequencePlan({context:ctx,project,revision,at:frame(playhead),
        controls,indices,colorIndex,maxTime:UPPER_TIME,font:availableTitleFonts[0]});
      return applyMogrtTitlePlan(plan,true);
    },
    draft:(ctx,controls,drafts,confirmed)=>{
      const plan=window.CutStudioMogrtSequencePlan?.draftPlan({context:ctx,project,revision,at:frame(playhead),
        controls,drafts,confirmed,maxTime:UPPER_TIME,font:availableTitleFonts[0]});
      return applyMogrtTitlePlan(plan,true);
    }
  });
  window.CutStudioPremierePreset?.mount();
  window.CutStudioPremiereOpacityHandoff?.mount();
  window.CutStudioPremiereOpacityDraft?.mount();
  window.CutStudioPremiereOpacityKeysDraft?.mount();
  function atnDestination(){
    const clip=project.clips.find(c=>c.id===selected);
    if(clip?.kind!=='image'||trackLocked(clip.trackId)||clip.vectorDocument||clip.brushDocument||
      clip.fillDocument||clip.stampDocument||clip.linkedSource)return null;
    const asset=sourceOf(clip);
    if(asset?.type!=='image')return null;
    return {projectId:project.id,revision,clipId:clip.id,assetId:asset.id,count:(clip.effects||[]).length};
  }
  function currentATNTarget(token){
    const target=atnDestination();
    if(!target||Object.keys(target).some(k=>target[k]!==token[k]))return null;
    return project.clips.find(c=>c.id===target.clipId);
  }
  window.CutStudioATN?.mount({
    get:atnDestination,
    preview:async(token,effects)=>{
      const clip=currentATNTarget(token),asset=clip&&sourceOf(clip);
      if(!asset||asset.width*asset.height>4_194_304)return null;
      const image=new Image();image.src=previewSource(asset);
      await image.decode();
      if(!currentATNTarget(token)||image.naturalWidth*image.naturalHeight>4_194_304)return null;
      const w=image.naturalWidth,h=image.naturalHeight,ratio=Math.min(1,260/Math.max(w,h));
      const api=window.CutStudioFx,base=clip.effects||[];
      return [base,[...base,...effects]].map((filters,index)=>{
        const raster=api.apply(image,w,h,1,filters);
        if(index&&raster===image&&filters.some(api.effective))throw Error('ATN_PREVIEW_UNAVAILABLE');
        const canvas=document.createElement('canvas');
        canvas.width=Math.max(1,Math.round(w*ratio));canvas.height=Math.max(1,Math.round(h*ratio));
        canvas.className=index?'atn-after':'atn-before';
        canvas.style.cssText='max-width:48%;height:auto;margin-inline-end:2px';
        canvas.getContext('2d').drawImage(raster,0,0,canvas.width,canvas.height);
        return canvas;
      });
    },
    apply:(token,effects)=>{
      const clip=currentATNTarget(token);
      if(!clip||(clip.effects||[]).length+effects.length>8)return false;
      if(!updateClip(clip.id,{effects:[...(clip.effects||[]),...effects]}))return false;
      notify(locale()==='en-US'?'Appended native image effects.':'내장 이미지 효과를 추가했어요.');
      return true;
    }
  });
  window.CutStudioPatternImport?.mount({
    notify,
    get:()=>{
      const track=project.tracks.find(t=>t.id===activeTrack&&t.type==='visual'&&t.role!=='caption'&&!t.locked&&!t.muted)
        ??[...project.tracks].reverse().find(t=>t.type==='visual'&&t.role!=='caption'&&!t.locked&&!t.muted);
      if(!track){notify('같은 종류의 편집 가능한 트랙을 먼저 만드세요.',true);return null;}
      stop();
      return {projectId:project.id,trackId:track.id,time:frame(playhead)};
    },
    commit:async (ctx,blob)=>{
      const ok=()=>project.id===ctx.projectId&&project.tracks.some(t=>t.id===ctx.trackId&&t.type==='visual'&&t.role!=='caption'&&!t.locked&&!t.muted)
        &&project.assets.length<500&&project.clips.length<180&&ctx.time+1/project.fps<=UPPER_TIME;
      if(!ok())throw Error(tr('패턴 레이어를 추가할 트랙과 프로젝트 한도를 확인하세요.'));
      const {asset}=await api('/api/assets',blob,{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent('PAT pattern.png')});
      if(!ok())throw Error(tr('패턴 레이어를 추가할 트랙과 프로젝트 한도를 확인하세요.'));
      mutate(()=>{
        project.assets.push(asset);
        const c=normaliseClip({...baseClip(),id:uid(),trackId:ctx.trackId,assetId:asset.id,kind:'image',start:ctx.time,duration:4});
        project.clips.push(c);selected=c.id;activeTrack=ctx.trackId;
      },['패턴 레이어 추가','Add pattern layer']);
    }
  });
  fillEditor=window.CutStudioFillLayer?.mount({
    notify,
    collection:id=>project.id===id?project.clips.filter(c=>c.fillDocument?.mode==='grd')
      .map(c=>c.fillDocument.grd):[],

    get:id=>{
      const clip=id&&project.clips.find(x=>x.id===id&&x.fillDocument);
      if(id&&(!clip||clipLocked(clip)))return null;
      const track=clip?project.tracks.find(t=>t.id===clip.trackId&&!t.locked):
        [...project.tracks].reverse().find(t=>t.type==='visual'&&t.role!=='caption'&&!t.muted&&!t.locked)
        ??[...project.tracks].reverse().find(t=>t.type==='visual'&&t.role!=='caption'&&!t.locked);
      if(!track){notify('같은 종류의 편집 가능한 트랙을 먼저 만드세요.',true);return null;}
      stop();
      return {projectId:project.id,trackId:track.id,clipId:clip?.id,width:project.width,height:project.height,doc:clip?.fillDocument,time:playhead};
    },
    commit:async (ctx,doc,blob)=>{
      const track=project.tracks.find(t=>t.id===ctx.trackId&&!t.locked);
      const c=ctx.clipId&&project.clips.find(x=>x.id===ctx.clipId&&x.trackId===ctx.trackId&&x.fillDocument);
      const unchanged=()=>project.id===ctx.projectId&&track&&!track.locked&&project.tracks.includes(track)&&(!ctx.clipId||c&&project.clips.includes(c));
      if(!unchanged())throw Error(tr('같은 종류의 편집 가능한 트랙을 먼저 만드세요.'));
      const old=c?.assetId, replace=old&&!project.clips.some(x=>x.id!==c.id&&(x.assetId===old||x.regionDocument?.originalId===old||storedImageRef(x,old)));
      if(!replace&&project.assets.length>=500||!c&&project.clips.length>=180)throw Error(tr('프로젝트의 미디어 또는 클립 개수 한도에 도달했어요.'));
      const {asset}=await api('/api/assets',blob,{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(tr('채우기 레이어')+'.png')});
      if(!unchanged())throw Error(tr('같은 종류의 편집 가능한 트랙을 먼저 만드세요.'));
      mutate(()=>{
        project.assets.push(asset);
        if(c){
          c.fillDocument=doc;c.assetId=asset.id;selected=c.id;
          if(replace){
            project.assets=project.assets.filter(x=>x.id!==old);
            const folder=project.mediaBin?.assignments;
            if(folder?.[old]!=null){folder[asset.id]=folder[old];delete folder[old];}
            window.CutStudioEffectScopes?.moveSource(project,old,asset.id);
          }
        }else{
          const clip=normaliseClip({...baseClip(),id:uid(),trackId:ctx.trackId,assetId:asset.id,kind:'image',start:ctx.time,duration:4,fillDocument:doc});
          project.clips.push(clip);selected=clip.id;
        }
        activeTrack=ctx.trackId;
      },['채우기 레이어 저장','Save fill layer']);
    }
  });
  stampEditor=window.CutStudioStamp?.mount({
    notify,
    get:id=>{
      const clip=project.clips.find(c=>c.id===id&&stampClip(c)&&!c.linkedSource);
      if(!clip||clipLocked(clip))return null;
      const doc=clip.stampDocument;
      const source=doc?project.assets.find(a=>a.id===doc.originalId):sourceOf(clip);
      if(!source||source.type!=='image'||Math.min(source.width,source.height)<3||Math.max(source.width,source.height)>1920){
        notify('복제 스탬프는 가로·세로 3~1920px 이미지를 지원해요.',true);return null;
      }
      stop();return {projectId:project.id,clipId:id,assetId:clip.assetId,source,doc};
    },
    commit:async(ctx,doc,blob)=>{
      const clip=project.clips.find(c=>c.id===ctx.clipId&&stampClip(c));
      const same=()=>project.id===ctx.projectId&&clip&&project.clips.includes(clip)&&clip.assetId===ctx.assetId&&clip.stampDocument===ctx.doc&&!trackLocked(clip.trackId);
      if(!same())throw Error(tr('편집하는 동안 클립이 변경됐어요.'));
      const old=ctx.doc?.rasterId;
      const replace=old&&!project.clips.some(c=>c!==clip&&(c.assetId===old||c.regionDocument?.originalId===old||storedImageRef(c,old)));
      if(!replace&&project.assets.length>=500)throw Error(tr('프로젝트의 미디어 또는 클립 개수 한도에 도달했어요.'));
      const {asset}=await api('/api/assets',blob,{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(doc.version===4?'Retouch layer.png':doc.version===3?'Retouch stack.png':doc.version===2?'Healing.png':'Clone stamp.png')});
      if(!same())throw Error(tr('편집하는 동안 클립이 변경됐어요.'));
      mutate(()=>{
        project.assets.push(asset);clip.stampDocument={...doc,rasterId:asset.id};clip.assetId=stampVisible(doc)?asset.id:doc.originalId;
        if(replace){
          project.assets=project.assets.filter(a=>a.id!==old);
          const folder=project.mediaBin?.assignments;
          if(folder?.[old]!=null){folder[asset.id]=folder[old];delete folder[old];}
            window.CutStudioEffectScopes?.moveSource(project,old,asset.id);
        }
      },['리터칭 저장','Save retouch']);
    }
  });
  regionEditor=window.CutStudioRegion?.mount({
    notify,
    get:id=>{
      const clip=project.clips.find(c=>c.id===id&&c.kind==='image'&&!c.brushDocument&&!c.vectorDocument&&!c.fillDocument&&!c.stampDocument&&!c.linkedSource);
      if(!clip||clipLocked(clip))return null;
      const doc=clip.regionDocument;
      const source=doc?project.assets.find(a=>a.id===doc.originalId):sourceOf(clip);
      if(!source||source.type!=='image'||source.width<1||source.height<1||Math.max(source.width,source.height)>1920){
        notify('선택 영역 채우기는 가로·세로 1920px까지의 이미지를 지원해요.',true);return null;
      }
      stop();
      return {projectId:project.id,clipId:id,assetId:clip.assetId,source,doc};
    },
    commit:async (ctx,doc,blob)=>{
      const clip=project.clips.find(c=>c.id===ctx.clipId&&c.assetId===ctx.assetId&&c.kind==='image');
      if(project.id!==ctx.projectId||!clip||trackLocked(clip.trackId))throw Error(tr('잠긴 트랙의 클립은 편집할 수 없어요.'));
      const old=clip.assetId;
      const replace=old!==doc.originalId&&!project.clips.some(c=>c.id!==clip.id&&(c.assetId===old||c.regionDocument?.originalId===old||storedImageRef(c,old)));
      if(!replace&&project.assets.length>=500)throw Error(tr('프로젝트의 미디어 또는 클립 개수 한도에 도달했어요.'));
      const {asset}=await api('/api/assets',blob,{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(tr('선택 영역 채우기')+'.png')});
      if(project.id!==ctx.projectId||!project.clips.includes(clip)||clip.assetId!==old||trackLocked(clip.trackId))throw Error(tr('잠긴 트랙의 클립은 편집할 수 없어요.'));
      mutate(()=>{
        project.assets.push(asset);
        clip.regionDocument=doc;clip.assetId=asset.id;
        if(replace){
          project.assets=project.assets.filter(a=>a.id!==old);
          const folder=project.mediaBin?.assignments;
          if(folder?.[old]!=null){folder[asset.id]=folder[old];delete folder[old];}
            window.CutStudioEffectScopes?.moveSource(project,old,asset.id);
        }
      },['선택 영역 채우기','Fill selected region']);
    }
  });
  vectorEditor=window.CutStudioVector?.mount({
    notify,
    get:id=>{
      const clip=id&&project.clips.find(c=>c.id===id);
      if(id&&(!clip?.vectorDocument||clipLocked(clip)))return null;
      const track=clip?project.tracks.find(t=>t.id===clip.trackId&&!t.locked):
        [...project.tracks].reverse().find(t=>t.type==='visual'&&t.role!=='caption'&&!t.muted&&!t.locked)
        ??[...project.tracks].reverse().find(t=>t.type==='visual'&&t.role!=='caption'&&!t.locked);
      if(!track){notify('같은 종류의 편집 가능한 트랙을 먼저 만드세요.',true);return null;}
      stop();
      return {projectId:project.id,trackId:track.id,clipId:clip?.id,width:project.width,height:project.height,doc:clip?.vectorDocument,time:playhead};
    },
    commit:async (selection,doc,blob)=>{
      const {trackId,clipId,projectId,time}=selection;
      const track=project.tracks.find(t=>t.id===trackId&&!t.locked);
      const item=clipId&&project.clips.find(c=>c.id===clipId&&c.trackId===trackId);
      if(project.id!==projectId||!track||clipId&&!item)throw Error(tr('같은 종류의 편집 가능한 트랙을 먼저 만드세요.'));
      const old=item?.assetId, replace=old&&!project.clips.some(c=>c.id!==clipId&&(c.assetId===old||storedImageRef(c,old)));
      if(!replace&&project.assets.length>=500||!item&&project.clips.length>=180)throw Error(tr('프로젝트의 미디어 또는 클립 개수 한도에 도달했어요.'));
      const {asset}=await api('/api/assets',blob,{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(tr('벡터 도형')+'.png')});
      if(project.id!==projectId||track.locked||!project.tracks.includes(track)||item&&!project.clips.includes(item))throw Error(tr('같은 종류의 편집 가능한 트랙을 먼저 만드세요.'));
      mutate(()=>{
        project.assets.push(asset);
        if(item){
          item.vectorDocument=doc;item.assetId=asset.id;selected=item.id;
          if(replace){
            project.assets=project.assets.filter(a=>a.id!==old);
            const folders=project.mediaBin?.assignments;
            if(folders?.[old]!=null){folders[asset.id]=folders[old];delete folders[old];}
            window.CutStudioEffectScopes?.moveSource(project,old,asset.id);
          }
        }else{
          const clip=normaliseClip({...baseClip(),id:uid(),trackId,assetId:asset.id,kind:'image',start:time,duration:4,vectorDocument:doc});
          project.clips.push(clip);selected=clip.id;
        }
        activeTrack=trackId;
      },['벡터 레이어 저장','Save vector layer']);
    }
  });
  (() => {
    const dialog=$('paint-dialog'), ink=$('paint-ink'), bg=$('paint-backdrop');
    const brush=ink.getContext('2d'), under=bg.getContext('2d');
    const tipped=window.CutStudioBrushTip.mount(brush);
    const size=$('paint-size'), eraser=$('paint-eraser'), color=$('paint-color');
    window.CutStudioASE?.bind(color);
    window.CutStudioASE?.mount();
    const add=$('paint-add'), undoStroke=$('paint-undo'), status=$('paint-status'), list=$('paint-strokes');
    const MAX_STROKES=100, MAX_POINTS=10000, MAX_STROKE_POINTS=2000;
    const abr=window.CutStudioABR, abrFile=$('paint-abr-file'), abrChoice=$('paint-abr-choice');
    const abrApply=$('paint-abr-apply'), abrClear=$('paint-abr-clear'), abrStatus=$('paint-abr-status');
    let bitmapTip=null, abrChoices=[], abrGeneration=0;
    const message=(k,e)=>document.documentElement.lang.startsWith('en')?e:k;
    const abrError=()=>message('지원되는 ABR 6.2 비트맵 브러시가 없어요. 회전·텍스처·다이내믹스 설정은 가져오지 않아요.',
      'No supported ABR 6.2 bitmap brushes were found. Rotation, texture and dynamics are not imported.');
    let strokes=[], current=null, tipState=null, pointer=null, pointCount=0, pending=false, openedTime=0, openedProject=null, editId=null;
    const newCurve=$('paint-pressure'),newCurvePanel=$('paint-new-curve-points');
    const newCurveInputs=[25,50,75].map(p=>$('paint-new-curve-'+p));
    const savedCurvePanel=$('paint-saved-curve-points'),savedCurveApply=$('paint-saved-curve-apply');
    const savedCurveInputs=[25,50,75].map(p=>$('paint-saved-curve-'+p));
    const curveValues=inputs=>inputs.map(input=>input.valueAsNumber);
    const curveError=()=>tr('필압 반응은 0~100 정수 세 개를 낮은 값부터 순서대로 입력하세요.');
    const curveValid=points=>window.CutStudioBrushTip.customCurveValid(points);
    function showNewCurve(){
      newCurvePanel.hidden=newCurve.value!=='custom';
      for(const input of newCurveInputs)input.disabled=pending||!!current||newCurvePanel.hidden;
    }
    newCurve.addEventListener('change',()=>{if(!pending&&!current)showNewCurve();});
    let editedTip=null;
    const savedPanel=$('paint-saved-tip'), savedFields={
      curve:$('paint-saved-curve'),hardness:$('paint-saved-hardness'),
      texture:$('paint-saved-texture'),spacing:$('paint-saved-spacing')
    };
    const curveIssue=issue=>issue==='invalid'?curveError():issue==='pending'?tr('먼저 획에 곡선을 적용하세요.'):'';
    const savedCurve=window.CutStudioBrushTip.mountSavedCurve({
      select:savedFields.curve,panel:savedCurvePanel,inputs:savedCurveInputs,apply:savedCurveApply,
      getActive:()=>editedTip&&strokes.includes(editedTip)?editedTip:null,canEdit:()=>!pending&&!current,
      onChange:()=>redraw(),onError:issue=>{status.textContent=curveIssue(issue);}
    });
    function showSavedTip(){
      const index=strokes.indexOf(editedTip);
      if(index<0||!editedTip?.tip){editedTip=null;savedPanel.hidden=true;savedCurve.show(null);return;}
      const tip=editedTip.tip;
      savedPanel.hidden=false;
      $('paint-saved-tip-heading').textContent=tr('저장된 획 {0} 설정',index+1);
      $('paint-saved-tip-note').hidden=!tip.bitmap;
      savedCurve.show(editedTip);
      for(const [key,input] of Object.entries(savedFields)){
        if(key==='curve')continue;
        input.value=String(key==='hardness'||key==='spacing'?Math.round(tip[key]*10000)/100:tip[key]);
      }
    }
    for(const [key,input] of Object.entries(savedFields)){
      if(key==='curve')continue;
      input.addEventListener('change',()=>{
        if(!editedTip||!strokes.includes(editedTip)||pending||current||input.disabled)return;
        const tip=editedTip.tip;
        if(key==='texture'){
          if(!['smooth','grain'].includes(input.value)){showSavedTip();return;}
          tip[key]=input.value;
        }else{
          if(!Number.isFinite(input.valueAsNumber)){showSavedTip();return;}
          tip[key]=Math.round(limit(input.valueAsNumber,key==='spacing'?5:0,100))/100;
          input.value=String(Math.round(tip[key]*100));
        }
        redraw();
      });
    }
    const update=()=>{
      newCurve.disabled=pending||!!current;showNewCurve();
      savedCurve.refresh();
      undoStroke.disabled=pending||!!current||!strokes.length;
      add.disabled=pending||!!current||(!editId&&!strokes.some(s=>!s.erase));
      $('paint-close').disabled=pending;
      abrFile.disabled=pending||!!current;
      abrChoice.disabled=pending||!!current||!abrChoices.length;
      abrApply.disabled=abrChoice.disabled;abrClear.disabled=pending||!!current||!bitmapTip;
      for(const button of list.querySelectorAll('button'))button.disabled=pending||!!current;
      for(const [key,input] of Object.entries(savedFields)){
        if(key==='curve')continue;
        input.disabled=pending||!!current||!editedTip||!!editedTip.tip.bitmap&&(key==='hardness'||key==='texture');
      }
      for(const row of list.querySelectorAll('.paint-edit-stroke-tip')){
        row.setAttribute('aria-pressed',String(strokes[Number(row.dataset.index)]===editedTip));
      }
    };
    const brushStroke=(s,a,b)=>{
      brush.globalCompositeOperation=s.erase?'destination-out':'source-over';
      brush.strokeStyle=brush.fillStyle=s.color;
      brush.lineWidth=s.width;brush.lineCap='round';brush.lineJoin='round';
      brush.beginPath();
      if(!a){brush.arc(b[0],b[1],s.width/2,0,Math.PI*2);brush.fill();}
      else{brush.moveTo(a[0],a[1]);brush.lineTo(b[0],b[1]);brush.stroke();}
    };
    function strokeList(){
      list.replaceChildren();
      for(const [index,s] of strokes.entries()){
        const row=el('li'), label=el('span',null,tr(s.erase?'지우개 획 {0}':'브러시 획 {0}',index+1)+' · '+s.color);
        const remove=el('button','paint-remove-stroke',tr('삭제'));remove.type='button';
        remove.setAttribute('aria-label',tr('획 {0} 삭제',index+1));
        remove.addEventListener('click',()=>{
          if(pending||current)return;
          strokes.splice(index,1);savedCurve.show(null,true);redraw();strokeList();
          list.querySelectorAll('button')[Math.min(index,strokes.length-1)]?.focus();
        });
        row.append(label,remove);
        if(s.tip){
          const edit=el('button','paint-edit-stroke-tip',tr('획 설정'));
          edit.type='button';edit.dataset.index=String(index);
          edit.setAttribute('aria-controls',savedPanel.id);
          edit.setAttribute('aria-label',tr('획 {0} 설정',index+1));
          edit.addEventListener('click',()=>{
            if(pending||current)return;
            editedTip=editedTip===s?null:s;showSavedTip();update();
            if(editedTip)savedFields.curve.focus();
          });
          row.append(edit);
        }
        list.append(row);
      }
      showSavedTip();update();
    }
    function redraw(){
      brush.clearRect(0,0,ink.width,ink.height);
      pointCount=0;
      for(const s of strokes){
        pointCount+=s.points.length;
        if(s.tip){
          const state=tipped.start(s,s.points[0]);
          s.points.slice(1).forEach((pt,i)=>tipped.line(s,s.points[i],pt,state));
        }else s.points.forEach((pt,i)=>brushStroke(s,s.points[i-1],pt));
      }
      update();
    }
    const point=e=>{
      const r=ink.getBoundingClientRect();
      return [limit((e.clientX-r.left)*ink.width/r.width,0,ink.width),limit((e.clientY-r.top)*ink.height/r.height,0,ink.height)]
        .map(v=>Number(v.toFixed(3))).concat(window.CutStudioBrushTip.pressure(e));
    };
    function showTipMode(){
      $('paint-hardness').disabled=$('paint-texture').disabled=Boolean(bitmapTip);
      abrStatus.textContent=bitmapTip?message('현재 팁: ','Active tip: ')+bitmapTip.name:'';
      update();
    }
    abrFile.addEventListener('change',async()=>{
      const file=abrFile.files[0], check=++abrGeneration;
      abrChoices=[];abrChoice.replaceChildren();update();
      if(!file)return;
      try{
        if(!/\.abr$/i.test(file.name)||file.size>abr.MAX_FILE)throw Error();
        const pack=abr.parse(new Uint8Array(await file.arrayBuffer()));
        if(check!==abrGeneration||!dialog.open||pending||current)return;
        if(!pack.list.length)throw Error();
        abrChoices=pack.list;
        for(const [i,item] of abrChoices.entries()){
          const option=el('option',null,item.name+' · '+item.diameter+' px · '+item.spacing+'%');
          option.value=String(i);abrChoice.append(option);
        }
        abrStatus.textContent=message('지원 '+pack.list.length+'개, 제외 '+pack.skipped+'개. 목록에서 팁을 선택하세요.',
            pack.list.length+' supported, '+pack.skipped+' skipped. Select a tip from the list.');
        update();
      }catch{
        if(check===abrGeneration&&dialog.open)abrStatus.textContent=abrError();
      }
    });
    abrApply.addEventListener('click',()=>{
      if(pending||current||!abrChoices[Number(abrChoice.value)])return;
      try{
        const next=abr.select(abrChoices[Number(abrChoice.value)]);
        bitmapTip=next;size.value=next.diameter;$('paint-spacing').value=next.spacing;
        showTipMode();
      }catch{abrStatus.textContent=abrError();}
    });
    abrClear.addEventListener('click',()=>{if(!pending&&!current){bitmapTip=null;showTipMode();}});
    function openBrush(id=null){
      if(dialog.open)return;
      const clip=id&&project.clips.find(c=>c.id===id);
      if(id&&(!clip?.brushDocument||clipLocked(clip)))return;
      if(!id&&!project.tracks.some(t=>t.type==='visual'&&t.role!=='caption'&&!t.locked)){notify('같은 종류의 편집 가능한 트랙을 먼저 만드세요.',true);return;}
      stop();openedProject=project.id;openedTime=playhead;editId=id;
      const max=1920, factor=Math.min(1,max/Math.max(project.width,project.height));
      const doc=clip?.brushDocument;
      ink.width=bg.width=doc?.width??Math.round(project.width*factor);ink.height=bg.height=doc?.height??Math.round(project.height*factor);
      if(!doc)under.drawImage(preview,0,0,bg.width,bg.height);
      $('paint-sheet').classList.toggle('is-stroke-edit',!!doc);
      $('paint-sheet').style.setProperty('--paint-aspect',ink.width+'/'+ink.height);
      $('paint-sheet').style.setProperty('--paint-ratio',ink.width/ink.height);
      $('paint-stroke-sheet').open=!!doc;
      strokes=doc?clone(doc.strokes):[];editedTip=null;pointer=null;current=null;pending=false;savedCurve.show(null,true);status.textContent='';
      abrGeneration++;abrFile.value='';abrChoices=[];abrChoice.replaceChildren();
      const prior=strokes.findLast(s=>s.tip?.bitmap);
      bitmapTip=prior?{name:message('저장된 비트맵 팁','Saved bitmap tip'),bitmap:prior.tip.bitmap}:null;
      if(prior){size.value=Math.round(prior.width);$('paint-spacing').value=Math.round(prior.tip.spacing*100);}
      showTipMode();
      add.textContent=tr(doc?'획 변경 적용':'그래픽 레이어 추가');
      redraw();strokeList();dialog.showModal();
    }
    editBrushLayer=openBrush;
    button('paint-layer',()=>openBrush());
    button('paint-close',()=>{if(!pending)dialog.close();});
    dialog.addEventListener('cancel',ev=>{if(pending)ev.preventDefault();});
    dialog.addEventListener('close',()=>{abrGeneration++;savedCurve.show(null,true);});
    ink.addEventListener('pointerdown',e=>{
      if(pending||current||e.button!==0)return;
      if(strokes.length>=MAX_STROKES||pointCount>=MAX_POINTS){status.textContent=tr('저장할 수 있는 브러시 획 한도에 도달했어요.');return;}
      const coord=point(e);
      const numeric=(id,fallback,min,max)=>Number(limit(Number.isFinite($(id).valueAsNumber)?$(id).valueAsNumber:fallback,min,max).toFixed(0))/100;
      const tip={curve:$('paint-pressure').value,hardness:numeric('paint-hardness',100,0,100),texture:$('paint-texture').value,spacing:numeric('paint-spacing',15,5,100)};
      if(tip.curve==='custom'){
        const points=curveValues(newCurveInputs);
        if(!curveValid(points)){status.textContent=curveError();return;}
        tip.curvePoints=points.slice();status.textContent='';
      }
      if(bitmapTip){
        const bytes=strokes.reduce((sum,s)=>sum+(s.tip?.bitmap?.alpha.length??0),bitmapTip.bitmap.alpha.length);
        if(bytes>abr.MAX_NATIVE_TIP_BYTES){status.textContent=message('이 레이어의 비트맵 브러시 저장 한도에 도달했어요.','This layer reached its bitmap brush storage limit.');return;}
        tip.bitmap=bitmapTip.bitmap;
      }
      current={erase:eraser.checked,width:Number(limit(Number(size.value)*(bitmapTip?1:ink.width/project.width),.5,180).toFixed(3)),color:color.value,points:[coord],tip};
      pointer=e.pointerId;pointCount++;strokes.push(current);ink.setPointerCapture(pointer);tipState=tipped.start(current,coord);strokeList();
    });
    ink.addEventListener('pointermove',e=>{
      if(!current||pointer!==e.pointerId)return;
      if(current.points.length>=MAX_STROKE_POINTS||pointCount>=MAX_POINTS){status.textContent=tr('저장할 수 있는 브러시 획 한도에 도달했어요.');return;}
      const remaining=Math.min(MAX_STROKE_POINTS-current.points.length,MAX_POINTS-pointCount);
      const batch=window.CutStudioBrushTip.movePoints(e,pointer,point,remaining,current.points.at(-1));
      for(const p of batch.points){
        if(!tipped.line(current,current.points.at(-1),p,tipState))status.textContent=tr('기록할 수 있는 브러시 이동 한도에 도달했어요.');
        current.points.push(p);pointCount++;
      }
      if(batch.limited)status.textContent=tr('저장할 수 있는 브러시 획 한도에 도달했어요.');
    });
    for(const key of ['pointerup','lostpointercapture','pointercancel'])
      ink.addEventListener(key,e=>{if(pointer===e.pointerId){pointer=null;current=null;tipState=null;update();}});
    undoStroke.addEventListener('click',()=>{if(!pending&&!current){strokes.pop();savedCurve.show(null,true);redraw();strokeList();}});
    add.addEventListener('click',async()=>{
      if(add.disabled||pending||current||project.id!==openedProject)return;
      const issue=savedCurve.commitIssue();
      if(issue){status.textContent=curveIssue(issue);return;}
      const editing=editId&&project.clips.find(c=>c.id===editId);
      const track=editing?project.tracks.find(t=>t.id===editing.trackId&&!t.locked):
          [...project.tracks].reverse().find(t=>t.type==='visual'&&t.role!=='caption'&&!t.muted&&!t.locked)
          ??[...project.tracks].reverse().find(t=>t.type==='visual'&&t.role!=='caption'&&!t.locked);
      const old=editing?.assetId;
      const match=old&&!project.clips.some(c=>c.id!==editId&&(c.assetId===old||storedImageRef(c,old)));
      if(!track||editId&&!editing){status.textContent=tr('같은 종류의 편집 가능한 트랙을 먼저 만드세요.');return;}
      if((!match&&project.assets.length>=500)||(!editing&&project.clips.length>=180)){status.textContent=tr('프로젝트의 미디어 또는 클립 개수 한도에 도달했어요.');return;}
      pending=true;update();
      try{
        redraw();
        const documentData={version:1,width:ink.width,height:ink.height,strokes:clone(strokes)};
        const blob=await new Promise(resolve=>ink.toBlob(resolve,'image/png'));
        if(!blob)throw Error(tr('요청을 마치지 못했어요.'));
        const {asset}=await api('/api/assets',blob,{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(tr('브러시 레이어')+'.png')});
        if(project.id!==openedProject||!dialog.open||track.locked||editing&&!project.clips.includes(editing))return;
        mutate(()=>{
          project.assets.push(asset);
          if(editing){
            editing.assetId=asset.id;editing.brushDocument=documentData;
            if(match){
              project.assets=project.assets.filter(a=>a.id!==old);
              const folders=project.mediaBin?.assignments;
              if(folders?.[old]!=null){folders[asset.id]=folders[old];delete folders[old];}
            window.CutStudioEffectScopes?.moveSource(project,old,asset.id);
            }
            selected=editing.id;activeTrack=editing.trackId;
          }else{
            const item=normaliseClip({...baseClip(),id:uid(),trackId:track.id,assetId:asset.id,kind:'image',start:openedTime,duration:4,brushDocument:documentData});
            project.clips.push(item);selected=item.id;activeTrack=track.id;
          }
        },['브러시 레이어 저장','Save brush layer']);
        notify(editing?'브러시 획을 수정했어요.':'브러시 레이어를 추가했어요.');dialog.close();
      }catch(e){status.textContent=translateError(e.message);}
      finally{pending=false;update();}
    });
  })();
  document.addEventListener('visibilitychange',()=>{if(document.hidden)flushDraft();});
  window.addEventListener('beforeunload',ev=>{commitFocusedInlineEdit();const unsaved=dirtyGuard.warningRequired(dirty);if(!unsaved&&!projectNotesUi?.warningRequired()&&!renderQueue.jobs.some(window.CutStudioRenderQueue.active))return;if(unsaved)flushDraft();ev.preventDefault();ev.returnValue='';});
  window.addEventListener('resize',()=>{renderTimeline();syncAndDraw(true);});
  window.addEventListener('cutstudio:language',()=>{
    inspector = mountInspector();
    renderAll();
    refreshTransport();
    refreshMessages();
    if(sourceSession)renderSourceMetadata(sourceSession.asset);
  });
  function openLutLibrary(id){lutLibrary?.open(id);}
  const lutLibrary=window.CutStudioLutLibrary?.mount({api,json,notify,
    getTarget:(id=selected)=>{
      const c=project.clips.find(x=>x.id===id);
      if(!c||!['image','video'].includes(c.kind))return null;
      return {projectId:project.id,clipId:c.id,name:label(c),locked:trackLocked(c.trackId),lutId:c.lutId,lutName:c.lutName};
    },
    applyToTarget:(ctx,item)=>{
      if(project.id!==ctx.projectId||selected!==ctx.clipId)return false;
      const clip=project.clips.find(c=>c.id===ctx.clipId);
      if(!clip||!['image','video'].includes(clip.kind)||trackLocked(clip.trackId))return false;
      updateClip(clip.id,{lutId:item.id,lutName:item.name});
      return true;
    }
  });
  window.CutStudioAAFExport?.mount(()=>project);
  window.CutStudioAAFRelink?.mount({getProject:()=>project,safeToChange,loadProject,notify,json});
  window.CutStudioExchange?.mount({api,json,notify,getProject:()=>project,loadProject,safeToChange,
    openUnsavedProject:p=>{loadProject(p);changed('new_project_created');updateTitle();}});
  window.CutStudioFixedVst3?.mount({api,json,notify,getProject:()=>project,
    addAsset:(asset,id)=>{
      if(project.id!==id||project.assets.length>=500||asset?.type!=='audio')return false;
      mutate(()=>project.assets.push(asset),['VST3 처리 오디오 추가','Add VST3 audio']);return true;
    }
  });
  window.CutStudioFixedVst3Parameter?.mount({api,json,notify,getProject:()=>project,
    addAsset:(asset,id)=>{
      if(project.id!==id||project.assets.length>=500||asset?.type!=='audio')return false;
      mutate(()=>project.assets.push(asset),['VST3 처리 오디오 추가','Add VST3 audio']);return true;
    }
  });
  window.CutStudioAppleEQ?.mount({api,json,notify,getProject:()=>project,
    addAsset:(asset,id)=>{
      if(project.id!==id||project.assets.length>=500||asset?.type!=='audio')return false;
      mutate(()=>project.assets.push(asset),['Apple EQ 오디오 추가','Add Apple EQ audio']);
      return true;
    }
  });
  const psdLayerContext=()=>({id:project.id,projectRef:project,projectVersion:project.version,hasClipGroups:Object.hasOwn(project,'clipGroups'),projectRevision:revision,projectGeneration,width:project.width,height:project.height,fps:project.fps,tracks:project.tracks.length,clips:project.clips.length,assets:project.assets.length,hasAdjustment:!!(project.trackAdjustment||project.trackColorAdjustment),stillWorkingColor:project.stillWorkingColor,hasPsdRaster:project.tracks.some(t=>t.psdRaster),hasNestedPsd:project.tracks.some(t=>Array.isArray(t.psdRaster?.folderPath)),hasOrdinaryExactPsd:project.tracks.some(t=>t.psdRaster?.ordinaryExact===true),hasPositionedMask:project.tracks.some(t=>t.psdRaster?.positionedMaskDefault!==undefined)});
  window.CutStudioPSD?.mount({api,notify,getCanvas:()=>features.filter('fullCanvas',preview),getContext:psdLayerContext,addAssets:assets=>{
    if(project.assets.length+assets.length>500||assets.some(a=>!a||a.type!=='image'||project.assets.some(b=>b.id===a.id)))return false;
    mutate(()=>project.assets.push(...assets));return true;
  }});
  window.CutStudioColorProof?.mountCMYK({
    getContext:()=>project.assets.length<500&&!importing?{id:project.id,folder:mediaBin?.currentFolder()}:null,
    addAsset:(asset,context)=>{
      if(project.id!==context.id||project.assets.length>=500||asset?.type!=='image')return false;
      mutate(()=>{
        project.assets.push(asset);
        if(context.folder)mediaBin?.assignImported(project,context.folder,[asset]);
      },['CMYK 변환 이미지 추가','Add CMYK conversion']);
      return true;
    }
  });
  window.CutStudioColorProof?.mountNative((asset,context)=>{
    if(project.id!==context.id||project.assets.length>=500||!['image','video'].includes(asset?.type))return false;
    mutate(()=>{
      project.assets.push(asset);
      if(context.folder)mediaBin?.assignImported(project,context.folder,[asset]);
    },['색상 변환 사본 추가','Add color-converted copy']);
    return true;
  });
  window.CutStudioPSDBottomFirstStack?.mount({notify,getContext:()=>({id:project.id,assets:project.assets}),
    addAssets:(assets,pid,previousIds)=>{
      if(project.id!==pid||!Array.isArray(assets)||assets.length<2||assets.length>8||project.assets.length+assets.length>500||
          JSON.stringify(project.assets.map(a=>a.id))!==JSON.stringify(previousIds)||
          assets.some(a=>!a||a.type!=='image'||project.assets.some(prior=>prior.id===a.id))||new Set(assets.map(a=>a.id)).size!==assets.length)return false;
      mutate(()=>project.assets.push(...assets));return true;
    }
  });
  window.CutStudioPSDBottomFirstPair?.mount({notify,
    getContext:()=>({id:project.id,assets:project.assets}),
    addAssets:(assets,pid,previousIds)=>{
      if(project.id!==pid||project.assets.length>498||!Array.isArray(assets)||assets.length!==2||
          JSON.stringify(project.assets.map(a=>a.id))!==JSON.stringify(previousIds)||
          assets.some(a=>!a||a.type!=='image'||project.assets.some(prior=>prior.id===a.id))||assets[0].id===assets[1].id)return false;
      mutate(()=>project.assets.push(...assets));return true;
    }
  });
  window.CutStudioPSDLayers?.mount({api,notify,
    getSelectedClip:()=>selected,
    getContext:psdLayerContext,
    getProject:()=>project,
    addComposite:(asset,pid)=>{
      if(project.id!==pid||project.assets.length>=500||asset?.type!=='image')return false;
      mutate(()=>project.assets.push(asset),['PSD 합성 이미지 추가','Add PSD composite']);return true;
    },
    addLayers:(layers,pid,mode,includeHidden=false)=>{
      if(mode==='visible-title-copy'&&(project.clips.length||project.trackAdjustment||project.trackColorAdjustment||
          project.tracks.length>14||layers.length!==1||layers[0]?.visible!==true||layers[0]?.opacity!==1||
          layers[0]?.matteAsset||layers[0]?.asset?.width!==1280||layers[0]?.asset?.height!==720||
          project.width!==1280||project.height!==720||! /^[CUT]{1,4}$/.test(layers[0]?.nativeTitleCopy)))return false;
      if(mode==="styled-title-copy"){
        const l=layers[0],title=l?.nativeStyledTitle;
        if(project.clips.length||project.trackAdjustment||project.trackColorAdjustment||project.stillWorkingColor||
          project.tracks.length>14||layers.length!==1||l?.visible!==true||l?.opacity!==1||l?.matteAsset||
          l?.asset?.width!==1280||l?.asset?.height!==720||project.width!==1280||project.height!==720||
          !window.CutStudioPSDReport?.validStyledTitle(title)||!availableTitleFonts.includes(title.fontFamily))return false;
      }
      if(mode==='vector-rectangle'){
        const l=layers[layers.length-1], m=l?.nativeMask;
        if(project.clips.length||project.trackAdjustment||project.trackColorAdjustment||![1,2].includes(layers.length)||
            !layers.every(row=>row?.visible===true&&row?.opacity===1&&!row?.matteAsset&&
              row?.asset?.width===project.width&&row?.asset?.height===project.height)||
            (layers.length===2&&layers[0]?.nativeMask!==undefined)||
            project.width!==1280||project.height!==720||!m||m.maskShape!=='rectangle'||m.maskFeather!==0||m.maskInvert!==false||
            ![m.maskX,m.maskY,m.maskWidth,m.maskHeight].every(v=>typeof v==='number'&&Number.isFinite(v)&&v>=0&&v<=1)||
            m.maskWidth<.25||m.maskHeight<.25||m.maskX-m.maskWidth/2<0||m.maskX+m.maskWidth/2>1||
            m.maskY-m.maskHeight/2<0||m.maskY+m.maskHeight/2>1)return false;
      }
      if(['smart-raster','smart-exact'].includes(mode)&&(project.clips.length||layers.length!==1||layers[0]?.visible!==true||layers[0]?.opacity!==1||
          !Number.isSafeInteger(layers[0]?.asset?.width)||!Number.isSafeInteger(layers[0]?.asset?.height)||
          Math.max(layers[0].asset.width,layers[0].asset.height)>512||layers[0]?.matteAsset))return false;
      if(mode==='invert-adjustment'&&(project.clips.length||project.trackAdjustment||project.trackColorAdjustment||project.tracks.length>14||
          layers.length!==1||layers[0]?.visible!==true||layers[0]?.opacity!==1||layers[0]?.matteAsset||
          typeof layers[0]?.adjustmentName!=='string'||typeof layers[0]?.adjustmentEnabled!=='boolean'||
          !(layers[0]?.adjustmentLevels===null||Number.isInteger(layers[0]?.adjustmentLevels)&&layers[0].adjustmentLevels>=2&&layers[0].adjustmentLevels<=255)||
          layers[0]?.asset?.width!==project.width||layers[0]?.asset?.height!==project.height))return false;
      if(mode==='rgb16-copy'&&(project.clips.length||layers.length>3||!layers.every(l=>!l?.matteAsset&&
          l?.asset?.width===project.width&&l?.asset?.height===project.height)))return false;
      const sparse=mode==='psb-layers'&&layers.some(l=>l?.nativeRect!==undefined);
      function validSparse(layer,index){
        const r=layer.nativeRect;
        if(!Array.isArray(r)||r.length!==4||r.some(n=>!Number.isSafeInteger(n)||n<0||n%2))return false;
        const [l,t,w,h]=r, pw=project.width, ph=project.height;
        return (pw===1280&&ph===720||pw===1920&&ph===1080||pw===2560&&ph===1440)
          &&w>0&&h>0&&l+w<=pw&&t+h<=ph&&layer.asset?.width===w&&layer.asset?.height===h
          &&(index!==0||(l===0&&t===0&&w===pw&&h===ph))
          && Math.max(w/pw,h/ph)>=.05;
      }
      if(mode==='psb-layers'&&(project.clips.length||layers.length>(sparse&&project.width!==1280?8:3)||!layers.every((l,i)=>l?.visible===true&&!l.matteAsset&&
          (sparse?validSparse(l,i):l.asset?.width===layers[0].asset.width&&l.asset?.height===layers[0].asset.height))))return false;
      if(mode==='ordinary-exact'){
        if(project.clips.length||project.trackAdjustment||project.trackColorAdjustment||project.stillWorkingColor||
          project.tracks.some(t=>t.psdRaster)||layers.length<3||layers.length>5||
          typeof includeHidden!=='boolean'||layers[0]?.visible!==true||layers.filter(l=>l?.visible===false).length!==Number(includeHidden)||
          !layers.every(l=>typeof l?.visible==='boolean'&&nestedPsdNameOK(l.name)&&!l.matteAsset&&l.opacity>0&&l.opacity<=1&&
            Math.abs(Math.round(l.opacity*255)/255-l.opacity)<1e-10&&l.asset?.width===project.width&&l.asset?.height===project.height&&
            l.psdRaster?.ordinaryExact===true&&Array.isArray(l.psdRaster.bounds)&&l.psdRaster.bounds.length===4&&
            l.psdRaster.bounds.every(Number.isSafeInteger)))return false;
      }
      if(mode==='nested-folders'){
        if(project.clips.length||project.trackAdjustment||project.trackColorAdjustment||project.stillWorkingColor||
          project.tracks.some(t=>t.psdRaster)||layers.length<3||layers.length>5||
          typeof includeHidden!=='boolean'||layers[0]?.visible!==true||layers.filter(l=>l?.visible===false).length!==Number(includeHidden)||
          !layers.every(l=>typeof l?.visible==='boolean'&&(l.visible||l.psdRaster?.folderPath?.length>0)&&nestedPsdNameOK(l.name)&&!l.matteAsset&&l.opacity>0&&l.opacity<=1&&
            Math.abs(Math.round(l.opacity*255)/255-l.opacity)<1e-10&&l.asset?.width===project.width&&l.asset?.height===project.height&&
            Array.isArray(l.psdRaster?.bounds)&&l.psdRaster.bounds.length===4&&l.psdRaster.bounds.every(Number.isSafeInteger)&&
            Array.isArray(l.psdRaster?.folderPath)&&l.psdRaster.folderPath.length<=2&&
            l.psdRaster.folderPath.every(f=>f&&typeof f.id==='string'&&nestedPsdNameOK(f.name)&&typeof f.closed==='boolean'))||
          layers[0].psdRaster.folderPath.length||Math.max(...layers.map(l=>l.psdRaster.folderPath.length))!==2)return false;
      }
      if(mode==='folder-children'&&(project.clips.length||project.tracks.some(t=>Array.isArray(t.psdRaster?.folderPath)||t.psdRaster?.ordinaryExact===true||t.psdRaster?.positionedMaskDefault!==undefined)||!layers.every(l=>l?.visible===true&&!l.matteAsset&&
          Array.isArray(l.psdRaster?.bounds)&&l.psdRaster.bounds.length===4&&
          l.asset?.width===project.width&&l.asset?.height===project.height)))return false;
      if(mode==='positioned-mask'){
        const l=layers[0],m=l?.psdMatteOrigin;
        if(project.clips.length||project.trackAdjustment||project.trackColorAdjustment||project.stillWorkingColor||
          project.tracks.some(t=>t.psdRaster)||layers.length!==1||l.visible!==true||!nestedPsdNameOK(l.name)||
          !(l.opacity>0&&l.opacity<=1&&Math.abs(Math.round(l.opacity*255)/255-l.opacity)<1e-10)||
          !l.matteAsset||l.asset?.width!==project.width||l.asset?.height!==project.height||
          ![0,255].includes(m?.positionedMaskDefault)||!Array.isArray(m?.bounds)||m.bounds.length!==4||
          !m.bounds.every(Number.isSafeInteger))return false;
      }
      if(mode==='normal-matte'&&(project.clips.length||project.trackAdjustment||project.trackColorAdjustment||project.stillWorkingColor||layers.length!==2||layers[0]?.opacity!==1||
        !(layers[1]?.opacity>0&&layers[1]?.opacity<1&&Math.abs(Math.round(layers[1].opacity*255)/255-layers[1].opacity)<1e-10)||
        layers[0]?.matteAsset||!layers[1]?.matteAsset||!layers.every(l=>l.visible===true&&l.blendMode==='normal'&&
        l.asset?.width===project.width&&l.asset?.height===project.height)))return false;
      if(mode==='masked-blend'&&(project.clips.length||layers.length!==2||layers[0]?.blendMode!=='normal'||
        !['multiply','screen'].includes(layers[1]?.blendMode)||layers[0]?.matteAsset||!layers[1]?.matteAsset||
        !layers.every(l=>l.visible===true&&l.asset?.width===project.width&&l.asset?.height===project.height)))return false;
      if(mode==='blend-pair'&&(project.clips.length||layers.length!==2||layers[0]?.blendMode!=='normal'||
         !['multiply','screen','overlay'].includes(layers[1]?.blendMode)||!layers.every(l=>l?.visible===true&&!l.matteAsset&&
          l.asset?.width===project.width&&l.asset?.height===project.height)))return false;
      const layerSlots=layers.reduce((n,l)=>n+(l?.matteAsset?2:1),0);
      if(project.id!==pid||layerSlots>Math.min(16-project.tracks.length,180-project.clips.length,500-project.assets.length)
         ||!layers.every(l=>l&&l.asset?.type==='image'&&typeof l.name==='string'&&(!l.matteAsset||
           l.matteAsset.type==='image'&&[l.asset,l.matteAsset].every(a=>a.width===project.width&&a.height===project.height))))return false;
      mutate(()=>{
        let first=null;
        const folders=new Map();
        for(const l of layers){
          const t={id:uid(),name:l.name.slice(0,80),type:'visual',muted:l.visible===false};
          if(mode==='ordinary-exact')t.psdRaster={bounds:l.psdRaster.bounds,ordinaryExact:true};
          if(mode==='nested-folders'){
            const path=l.psdRaster.folderPath;
            for(const f of path)if(!folders.has(f.id))folders.set(f.id,uid());
            t.psdRaster={bounds:l.psdRaster.bounds,folderPath:path.map(f=>({...f,id:folders.get(f.id)}))};
          }
          if(mode==='folder-children'){
            const folder=l.psdRaster.folder;
            if(folder&&!folders.has(folder.id))folders.set(folder.id,uid());
            t.psdRaster={bounds:l.psdRaster.bounds,folder:folder?{...folder,id:folders.get(folder.id)}:null};
          }
          project.tracks.push(t);
          if(!project.assets.some(a=>a.id===l.asset.id))project.assets.push(l.asset);
          let trackMatte;
          if(l.matteAsset){
            const m={id:uid(),name:(l.name.slice(0,62)+(locale()==='en-US'?' · Matte':' · 매트')),type:'visual',muted:true};
            if(mode==='positioned-mask')m.psdRaster={bounds:l.psdMatteOrigin.bounds,positionedMaskDefault:l.psdMatteOrigin.positionedMaskDefault};
            project.tracks.push(m);project.assets.push(l.matteAsset);
            project.clips.push(normaliseClip({...baseClip(),id:uid(),assetId:l.matteAsset.id,trackId:m.id,kind:'image',start:frame(playhead),duration:4}));
            trackMatte={track:m.id,mode:'alpha'};
          }
          const place=sparse?(()=>{
            const [left,top,width,height]=l.nativeRect;
            return {x:(left+width/2)/project.width,y:(top+height/2)/project.height,
                    scale:Math.max(width/project.width,height/project.height)};
          })():{};
          const c=normaliseClip({...baseClip(),id:uid(),assetId:l.asset.id,trackId:t.id,kind:'image',start:mode==='rgb16-copy'?0:frame(playhead),duration:4,...place,...(typeof l.opacity==='number'&&Number.isFinite(l.opacity)?{opacity:l.opacity}:{}),...(trackMatte?{trackMatte}:{}),...((mode==='blend-pair'||mode==='masked-blend'||mode==='rgb16-copy')&&l.blendMode&&l.blendMode!=='normal'?{blendMode:l.blendMode}:{})});
          if(mode==='vector-rectangle'&&l.nativeMask)Object.assign(c,l.nativeMask);
          if(['smart-raster','smart-exact'].includes(mode))c.linkedSource={version:1,originalId:l.asset.id};
          project.clips.push(c);
          if(mode==="styled-title-copy"){
            const titleTrack={id:uid(),name:locale()==="en-US"?"Declared editable title (hidden)":"선언된 편집 제목 (숨김)",type:"visual",muted:true};
            project.tracks.push(titleTrack);
            project.clips.push(normaliseClip({...baseClip(),...l.nativeStyledTitle,id:uid(),trackId:titleTrack.id,kind:"text",start:c.start,duration:c.duration}));
          }
          if(mode==='visible-title-copy'){
            const titleTrack={id:uid(),name:locale()==='en-US'?'Editable title copy (hidden)':'편집 제목 사본 (숨김)',type:'visual',muted:true};
            project.tracks.push(titleTrack);
            project.clips.push(normaliseClip({...baseClip(),id:uid(),trackId:titleTrack.id,kind:'text',start:c.start,duration:c.duration,text:l.nativeTitleCopy,fontSize:94,color:'#ffffff',fontFamily:availableTitleFonts[0]}));
          }
          if(mode==='invert-adjustment'){
            const ownerId=uid();
            project.tracks.push({id:ownerId,name:l.adjustmentName.slice(0,80),type:'visual'});
            project.trackAdjustment={version:2,ownerId,targetIds:[t.id],operation:l.adjustmentLevels===null?'invert':'posterize',...(l.adjustmentLevels===null?{}:{levels:l.adjustmentLevels}),amount:0,enabled:l.adjustmentEnabled,bounds:[0,0,1,1]};
          }
          if(!t.muted&&(!first||(mode==='vector-rectangle'&&l.nativeMask)))first=c;
        }
        if(first){selected=first.id;activeTrack=first.trackId;}
      },['PSD 레이어 배치','Place PSD layers']);return true;
    }
  });
  window.CutStudioPSDExportLayers?.mount({notify,getFrameLayers,getMatteRequest:()=>{
    stop();return {project,frame:Math.min(frameCount(playhead),frameCount(anim())-1)};
  },getVectorRequest:()=>{
    if(dirty||saving||importing||exporting||drag||project.version!==1)return null;
    stop();
    const graph=project,id=project.id,rev=revision,gen=projectGeneration;
    const index=Math.min(frameCount(playhead),frameCount(anim())-1);
    if(index<0)return null;
    const body=JSON.stringify({project,frame:index});
    const isCurrent=()=>project===graph&&project.id===id&&revision===rev&&projectGeneration===gen&&
      !dirty&&!saving&&!importing&&!exporting&&!drag&&!playing&&
      Math.min(frameCount(playhead),frameCount(anim())-1)===index&&JSON.stringify({project,frame:index})===body;
    return {body,isCurrent};
  }});
  {
    const viewer=document.querySelector('.viewer-panel .panel-head');
    const png=el('button',null);png.type='button';png.id='export-frame-png';
    const local=(ko,en)=>locale()==='en-US'?en:ko;
    const refresh=()=>{
      png.textContent=local('프레임 PNG','Frame PNG');
      png.title=project.stillWorkingColor==='srgb-linear-16'?
        local('프로젝트 색상으로 16비트 PNG 저장','Save a 16-bit PNG using the project color setting'):
        local('현재 합성 프레임을 투명 배경 PNG로 저장','Save the current composite as a transparent PNG');
    };
    if(viewer){
      const anchor=$('psd-layered-export');if(anchor)anchor.after(png);else viewer.append(png);
      new MutationObserver(refresh).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      refresh();
      const getSrgbFrame=async(transparent=false,linear16=false)=>{
        stop();
        const id=project.id, rev=revision, frameIndex=Math.min(frameCount(playhead),frameCount(anim())-1);
        if(frameIndex<0)throw Error(local('내보낼 프레임이 없어요.','No frame to export.'));
        const response=await fetch(linear16?'/api/srgb16-linear-frame':'/api/srgb-frame',{method:'POST',
          headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},
          body:JSON.stringify({project,frame:frameIndex,...(linear16?{}:{transparent})})});
        if(!response.ok){
          const body=await response.json().catch(()=>({}));
          throw Error(local(body.error||'sRGB 프루프 PNG를 저장하지 못했어요.',
            linear16?'16-bit linear-light sRGB proof requires up to four tagged 720p RGBA16 PNGs at integer positions with normal blending and no effects.':
            transparent?'Transparent sRGB proof requires up to two tagged RGBA PNGs at native size and integer positions without effects.':
            'sRGB proof requires opaque tagged stills at their native size and integer positions without effects.'));
        }
        return {frame:frameIndex,blob:await response.blob(),isCurrent:()=>project.id===id&&revision===rev&&
          (!linear16||Math.min(frameCount(playhead),frameCount(anim())-1)===frameIndex)};
      };
      window.CutStudioStillFormats?.mount({getFrameLayers,getSrgbFrame,notify,pngButton:png,onOpen:stop,
        canOpen:()=>!png.disabled&&!$('psd-layered-export')?.disabled,
        workingColor:enable=>{
          const supported=project.width===1280&&project.height===720;
          if(typeof enable==='boolean'&&supported){
            mutate(()=>{
              if(enable)project.stillWorkingColor='srgb-linear-16';
              else delete project.stillWorkingColor;
            },['정지 이미지 작업 색상 변경','Change still working color']);
            refresh();
          }
          return {id:project.id,supported,active:project.stillWorkingColor==='srgb-linear-16'};
        }});
      const captureBin=el('button',null);captureBin.type='button';captureBin.id='capture-frame-bin-copy';
      const captureLabel=()=>{
        captureBin.textContent=local('프레임 → 빈 사본','Frame → bin copy');
        captureBin.title=local('저장된 720p 태그 PNG 프루프 프레임을 새 프로젝트 사본에 추가해 PNG 내려받기',
          'Capture a saved 720p tagged PNG proof frame into a new project copy and download PNG');
      };
      png.after(captureBin);captureLabel();
      new MutationObserver(captureLabel).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
      captureBin.addEventListener('click',async()=>{
        if(captureBin.disabled)return;
        const refused=()=>local('저장된 일반 720p sRGB 프루프 프레임만 지원해요. 현재 프로젝트는 변경하지 않았어요.',
          'Only saved ordinary 720p sRGB proof frames are supported. The current project was not changed.');
        if(dirty||saving||importing||exporting||drag||project.version!==1||project.stillWorkingColor||
           project.width!==1280||project.height!==720){notify(refused(),true);return;}
        stop();
        const graph=project, id=project.id, rev=revision, gen=projectGeneration;
        const index=Math.min(frameCount(playhead),frameCount(anim())-1);
        const current=()=>project===graph&&project.id===id&&revision===rev&&projectGeneration===gen&&
          !dirty&&!saving&&!importing&&!exporting&&!drag&&!playing&&
          Math.min(frameCount(playhead),frameCount(anim())-1)===index;
        if(index<0||!current()){notify(refused(),true);return;}
        captureBin.disabled=true;
        let operation=null, attempted=false;
        try{
          const selector={project:clone(graph),frame:index};
          const plan=await json('/api/frame-bin-copy/preview',selector);
          if(!current()||!(/^[0-9a-f]{32}$/.test(plan.operationId))||!(/^[0-9a-f]{64}$/.test(plan.digest))||
             plan.frame!==index||plan.sourceProject!==id||plan.copyOnly!==true||
             plan.copyName!=='Frame capture '+plan.operationId.slice(0,8)){
            notify(refused(),true);return;
          }
          operation=plan.operationId;
          if(!window.confirm(local('현재 저장된 프로젝트는 유지하고, 태그 PNG 정지 이미지 프루프 프레임만 '+plan.copyName+' 사본의 미디어에 추가해 내려받을까요?',
              'Keep the saved project unchanged and capture the tagged still PNG proof frame into '+plan.copyName+' and download it?')))return;
          if(!current()){notify(refused(),true);return;}
          attempted=true;
          let result;
          try{
            result=await json('/api/frame-bin-copy/confirm',{...selector,operationId:operation,digest:plan.digest,approve:true});
          }catch(error){
            // Read successful receipt only. Never retry the create command,
            // even if the connection or publication outcome was uncertain.
            if(!window.confirm(local(plan.copyName+' 작업 결과를 확인하지 못했어요. 이미 완료된 사본만 조회할까요? 작업을 다시 실행하지 않아요.',
              'Could not confirm '+plan.copyName+'. Check the existing completed receipt only? The capture will not be repeated.')))throw error;
            result=await json('/api/frame-bin-copy/recover',{operationId:operation,approve:true});
          }
          const a=result.asset,p=result.project;
          if(result.copyOnly!==true||result.operationId!==operation||result.sourceProject!==id||result.frame!==index||
             p?.id!==operation||p.id===id||!Array.isArray(p.assets)||
             !/^[0-9a-f]{32}$/.test(a?.id)||a.url!=='/media/'+a.id||a.type!=='image'||
             a.name!=='Frame-'+String(index).padStart(6,'0')+'.png'||!p.assets.some(x=>x.id===a.id)||
             !/^[0-9a-f]{64}$/.test(result.pngSha256))throw Error(refused());
          if(!current()){
            notify(local('편집 중 프로젝트가 바뀌었어요. 생성된 Frame capture 사본은 프로젝트 열기에서 확인하세요.',
              'The editor changed. Find the saved Frame capture copy in Open Project.'),true);return;
          }
          loadProject(p);
          const link=el('a',null);link.href=a.url;link.download=a.name;link.click();
          notify(local('프레임을 새 프로젝트 사본의 빈에 추가했어요. 원본 프로젝트는 그대로예요.',
            'Added the frame to the new project copy’s bin. The original project is unchanged.'));
        }catch{
          const name=operation?'Frame capture '+operation.slice(0,8):'';
          notify(attempted?local(name+' 작업 결과를 확인하지 못했어요. 다시 실행하지 마세요. 기존 사본은 프로젝트 열기에서 확인하세요.',
             'Could not confirm '+name+'. Do not repeat the capture. Check any existing copy in Open Project.'):refused(),true);
        }finally{captureBin.disabled=false;}
      });
      png.addEventListener('click',async()=>{
        if(png.disabled)return;
        png.disabled=true;
        try{
          const linear=project.stillWorkingColor==='srgb-linear-16';
          const result=linear?await getSrgbFrame(false,true):await getFrameLayers({png:true});
          if(linear&&!result.isCurrent())throw Error(local('프로젝트가 바뀌어 저장하지 않았어요.','The project changed; the frame was not saved.'));
          const url=URL.createObjectURL(result.blob),link=el('a',null);
          link.href=url;link.download='cut-studio-frame-'+String(result.frame).padStart(6,'0')+(linear?'-srgb16-linear.png':'.png');
          link.click();setTimeout(()=>URL.revokeObjectURL(url),2000);
          notify(local('현재 프레임을 PNG로 저장했어요.','Saved the current frame as PNG.'));
        }catch(e){alertError(e);}
        finally{png.disabled=false;}
      });
    }
  }
  const effectPanelContext={api:json,notify,getSelection:()=>{
    const clip=project.clips.find(c=>c.id===selected);
    return {id:project.id,revision,clip,locked:clip&&(trackLocked(clip.trackId)||!!groupOf(clip)),hasAudio:!!(clip&&sourceOf(clip)?.hasAudio)};
  }};
  window.CutStudioPresets?.mount(effectPanelContext);
  window.CutStudioEffectPackages?.mount(effectPanelContext);
  window.CutStudioMulticam?.mount({
    syncAudio:ids=>json('/api/multicam/audio-sync',{assetIds:ids}),
    syncTimecode:(ids,fps)=>json('/api/multicam/timecode-sync',{assetIds:ids,fps}),
    getProject:()=>project,getPlayhead:()=>playhead,onOpen:stop,
    apply:({projectId,trackId,start,cuts,audio,angles})=>{
      if(project.id!==projectId||!project.tracks.some(t=>t.id===trackId&&t.type==='visual'&&!t.muted&&!t.locked)||!cuts.length||project.clips.length+cuts.length+(audio?1:0)>180)return false;
      const duration=frame(cuts.reduce((n,c)=>n+c.duration,0)),end=frame(start+duration);
      const source=audio?project.assets.find(a=>a.id===audio.assetId&&a.hasAudio&&['audio','video'].includes(a.type)):null;
      if(audio&&(!source||project.tracks.length>=16||!Number.isFinite(audio.sourceIn)||audio.sourceIn<0||
        frameCount(audio.sourceIn)+frameCount(duration)>Math.floor(source.duration*project.fps+1e-7)))return false;
      if(end>UPPER_TIME||project.clips.some(c=>c.trackId===trackId&&c.start<end-.00001&&c.start+c.duration>start+.00001))return false;
      if(!Array.isArray(angles)||angles.length<2||angles.length>4||new Set(angles.map(a=>a.assetId)).size!==angles.length)return false;
      const multicamGroup={version:1,groupId:uid(),fps:project.fps,angles};
      let cursor=start;
      mutate(()=>{
        for(const c of cuts){
          project.clips.push(normaliseClip({...baseClip(),id:uid(),kind:'video',trackId,assetId:c.assetId,start:cursor,sourceIn:c.sourceIn,duration:c.duration,volume:audio?0:1,multicamGroup}));
          cursor=frame(cursor+c.duration);
        }
        selected=project.clips.at(-cuts.length).id;activeTrack=trackId;
        if(source){
          const audioTrack={id:uid(),name:locale()==='en-US'?'Multicam fixed audio':'멀티캠 고정 오디오',type:'audio',muted:false};
          project.tracks.splice(Math.max(0,project.tracks.findIndex(t=>t.type==='visual')),0,audioTrack);
          project.clips.push(normaliseClip({...baseClip(),id:uid(),kind:'audio',trackId:audioTrack.id,
            assetId:source.id,start,sourceIn:audio.sourceIn,duration,...(source.type==='video'?{audioFromVideo:true,avOriginId:source.id}:{})}));
        }
      },['멀티캠 컷 추가','Add multicam cuts']);
      setTime(start);return true;
    }
  });
  window.CutStudioCaptions?.mount({
    project:()=>project,notify,
    applyStyle:(id,trackId,style)=>{
      if(project.id!==id||!project.tracks.some(t=>t.id===trackId&&t.role==='caption'&&!t.locked))return false;
      const cues=project.clips.filter(c=>c.trackId===trackId&&c.kind==='text');
      if(!cues.length)return false;
      mutate(()=>{for(const cue of cues)Object.assign(cue,style);},['자막 스타일 적용','Apply caption style']);
      return true;
    },
    insert:(id,rows,title)=>{
      if(project.id!==id||!rows.length||project.tracks.length>=16||project.clips.length+rows.length>180)return false;
      const track={id:uid(),name:title,type:'visual',role:'caption',muted:false};
      mutate(()=>{
        project.tracks.push(track);
        const clips=rows.map(x=>normaliseClip({...baseClip(),...x,id:uid(),trackId:track.id,kind:'text',fontSize:Math.max(24,Math.round(project.height*.052)),y:.83,color:'#ffffff'}));
        project.clips.push(...clips);selected=clips[0].id;activeTrack=track.id;
      },['자막 가져오기','Import captions']);
      return true;
    }
  });
  const zoomUI=$('timeline-zoom');if(zoomUI)zoom=timelineZoom.scale(Number(zoomUI.value))??72;refreshZoomControls();
  // The one object every feature module works with. State is read through live
  // getters; edits go through mutate(step,[ko,en]) so they share one undo history.
  features.start(Object.freeze({
    HEADER,UPPER_TIME,$,el,uid,limit,clone,tr,locale,text:(ko,en)=>locale()==='en-US'?en:ko,
    get project(){return project;},get revision(){return revision;},get generation(){return projectGeneration;},
    get selected(){return selected;},selectedIds,get activeTrack(){return activeTrack;},setActiveTrack(id){if(project.tracks.some(t=>t.id===id)){activeTrack=id;renderTimeline();}},
    get playhead(){return playhead;},get playing(){return playing;},get transportRate(){return transportRate;},
    get zoom(){return zoom;},zoomAround,fitTimeline,get dragging(){return !!drag;},get saving(){return saving;},
    get busy(){return saving||exporting||importing||!!drag;},get dirty(){return dirty;},
    get past(){return past;},get future(){return future;},get canvas(){return preview;},
    get audioContext(){return audioContext;},ensureAudio(){audioContext??=new AudioContext();return audioContext;},
    programmeInput:()=>audioMeter?.input(audioContext,null)||audioContext.destination,
    get proxyMode(){return proxyMode;},get sourceSession(){return sourceSession;},get exportFormat(){return exportFormat;},
    duration:anim,timecode,shortTime,frame,frameCount,label,sourceOf,availableFrames,matchTrack,defaultFor,retimed,
    trackLocked,clipLocked,groupOf,groups,groupNotice,peerOf,baseClip,normaliseClip,createProject,snapshot,remember,restore,
    notify,alertError,api,json,mutate,mutateGrouped,select,setTime,stop,startTransport,togglePlayback,undo,redo,jumpHistory,
    adopt,save,loadProject,openSaved,safeToChange,flushDraft,recoverDraft,addTrack,addText,addAsset,updateClip,removeClip,duplicateClip,splitClip,editClips,ripplePlan,
    openSource,upload,getFrameLayers,exportProject,renderQueue,rangeOk,renderAll,renderTimeline,renderInspector,renderAssets,refreshMarkers,
    redraw:()=>syncAndDraw(true),composite:(ctx,time,media,options={})=>{const snap={ctx,time,media,...options};syncAndDraw(true,snap);return !snap.incomplete;},
    audioBuses:()=>audioMeter?.buses()??new Map(),releaseAll,cleanupMedia,sourceMedia,mediaTime,previewSource,cutAt,snapTo,desiredExtent,titleFonts:()=>availableTitleFonts,
    get snapping(){return snapEnabled;},snapPlan,assetSnap,showEdit,laneAt,clipSpan,growTimeline,revealClip,clipNode:id=>clipNodes.get(id)??null,laneLine:id=>laneLines.get(id)??null,
    dragClip:beginClipDrag,setDrag(state){drag=state;},ripplePlan,rippleDelete,detachAudio,unlinkAV,relinkAV,blockFrameMask
  }));
  (async ()=>{
    renderAll();
    try{
      try{
        const {fonts}=await api('/api/title-fonts');
        availableTitleFonts=fonts.filter(f=>titleFonts.includes(f));
        inspector=mountInspector();renderAll();
      }catch{}
      const list=(await api('/api/projects')).projects;
      const last=localStorage.getItem('cutStudioLast');
      const id=(last&&list.some(m=>m.id===last))?last:list.find(m=>m.id==='first-cut')?.id;
      if(id&&await openSaved(id)){notify('프로젝트를 열었어요. 타임라인을 눌러 미리보세요.');}
      const shelf=await api('/api/recovery');
      if(shelf.drafts.length&&!dirty)notify('자동 저장 사본이 있어요. 열기에서 복구할 수 있습니다.');
    }catch(e){alertError(e);}
  })();
})();
