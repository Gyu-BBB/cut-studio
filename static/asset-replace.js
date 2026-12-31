// Point clips at another source file: every use of an asset, or one chosen clip.
// The plan is checked here and by the server first; the edit is then one undo step.
(() => {
  'use strict';
  const usage=()=>typeof module==='object'&&module.exports?require('./asset-usage.js'):window.CutStudioAssetUsage;
  const object=v=>v!==null&&typeof v==='object'&&!Array.isArray(v);
  const frames=(seconds,fps)=>Math.round((Number(seconds)||0)*fps);
  const available=(asset,fps)=>Math.max(1,Math.floor(asset.duration*fps+1e-6));
  // Shortening a clip would move these, so such a clip keeps its length or is refused.
  const TIMED=['transformKeys','motionKeys','maskKeys','maskFrameEdits','maskSimilarity','maskSourceSpan','stabilization',
    'speedCurve','reverseVideo','frameInterpolation','transition','audioCrossfade','multicamGroup'];

  // First source frame after the ones a clip reads, in project frames.
  function sourceEnd(clip,fps){
    if(clip.freezeAt!=null)return frames(clip.freezeAt,fps)+1;
    return frames(clip.sourceIn,fps)+Math.ceil(frames(clip.duration,fps)*(clip.ratePercent??100)/100);
  }
  // The last source frame that any clip below `value` reads from the asset; other sequences keep clips too.
  function longestUse(value,assetId,fps){
    if(Array.isArray(value))return Math.max(0,...value.map(v=>longestUse(v,assetId,fps)));
    if(!object(value))return 0;
    const own=value.assetId===assetId&&Number.isFinite(value.sourceIn)&&Number.isFinite(value.duration)?sourceEnd(value,fps):0;
    return Math.max(own,...Object.values(value).map(v=>longestUse(v,assetId,fps)));
  }
  function remap(value,from,to){
    if(typeof value==='string')return value===from?to:value;
    if(Array.isArray(value))return value.map(v=>remap(v,from,to));
    if(!object(value))return value;
    const {PLAIN}=usage();
    return Object.fromEntries(Object.entries(value).map(([k,v])=>[k===from?to:k,PLAIN.has(k)?v:remap(v,from,to)]));
  }
  // A clip and the extracted sound that is linked to it always share one source.
  function together(project,clipId){
    const clip=project.clips.find(c=>c.id===clipId);
    return clip?[clip.id,...(clip.avPeerId&&project.clips.some(c=>c.id===clip.avPeerId)?[clip.avPeerId]:[])]:[];
  }
  // Root fields after the swap. `clipIds` null means every use, wherever a feature keeps it.
  function swap(project,oldId,asset,clipIds=null){
    const {BIN,SCALARS}=usage(),known=project.assets.some(a=>a.id===asset.id),next={};
    if(clipIds){
      const chosen=new Set(clipIds);
      next.clips=project.clips.map(c=>chosen.has(c.id)?remap(c,oldId,asset.id):c);
      if(Array.isArray(project.clipGroups))next.clipGroups=project.clipGroups.map(g=>({...g,members:g.members.map(m=>chosen.has(m.clipId)?remap(m,oldId,asset.id):m)}));
    }else for(const [key,value] of Object.entries(project)){
      if(SCALARS.has(key)||key==='assets'||known&&(BIN.test(key)||key.startsWith('bin')||key==='sourceMarkers'))continue;
      next[key]=remap(value,oldId,asset.id);
    }
    if(known)return next;
    // A new file takes the place of the old one in the bin; for one clip it is added beside it.
    next.assets=project.assets.flatMap(a=>a.id!==oldId?[a]:clipIds?[a,asset]:[asset]);
    const folder=project.mediaBin?.assignments?.[oldId];
    if(clipIds&&project.binEffects?.[oldId])next.binEffects={...project.binEffects,[asset.id]:project.binEffects[oldId]};
    if(clipIds&&folder)next.mediaBin={...project.mediaBin,assignments:{...project.mediaBin.assignments,[asset.id]:folder}};
    return next;
  }
  const sameRate=(a,b)=>{
    const [n,d]=a.split('/').map(Number),[m,e]=b.split('/').map(Number);
    return Math.abs(n/d-m/e)/(n/d)<0.0005;
  };
  const rateText=r=>{if(!r)return null;const [n,d]=r.split('/').map(Number);return (n/d).toFixed(3).replace(/\.?0+$/,'')+' fps';};
  // Rows for the comparison table. `block` stops the swap, `note` is only shown.
  function differences(before,after,{needsAudio=false}={}){
    const size=x=>x.type==='audio'?null:x.width+'×'+x.height;
    const row=(id,a,b,level)=>({id,before:a,after:b,level:a===b?'same':level});
    const rows=[row('type',before.type,after.type,'block')];
    if(before.type!=='image'&&after.type!=='image'){
      rows.push(row('length',before.duration.toFixed(2),after.duration.toFixed(2),'note'));
      if(before.type==='video'&&after.type==='video'){
        const known=before.rate&&after.rate;
        rows.push({id:'rate',before:rateText(before.rate),after:rateText(after.rate),level:!known?'note':sameRate(before.rate,after.rate)?'same':'block'});
      }
      rows.push(row('sound',before.hasAudio,after.hasAudio,needsAudio&&!after.hasAudio?'block':'note'));
      if(before.hasAudio&&after.hasAudio)rows.push(row('sampleRate',before.sampleRate??null,after.sampleRate??null,'note'));
    }
    if(before.type!=='audio'&&after.type!=='audio')rows.push(row('size',size(before),size(after),'note'));
    return rows;
  }
  // What each clip needs from the new file. mode 'keep' refuses a file that is too short,
  // 'clamp' ends the clip earlier and leaves the space after it empty.
  function plan({project,oldId,asset,facts,clipIds=null,mode='keep'}){
    const fps=project.fps,errors=[],changes=[],chosen=clipIds?new Set(clipIds):null;
    const clips=project.clips.filter(c=>chosen?chosen.has(c.id):c.assetId===oldId);
    if(!project.assets.some(a=>a.id===oldId)||oldId===asset.id||chosen&&(!clips.length||clips.some(c=>c.assetId!==oldId)))return {errors:[{id:'selection'}],changes,rows:[],fields:null};
    if(chosen&&clips.some(c=>project.clips.some(o=>o.avPeerId===c.id&&!chosen.has(o.id))))return {errors:[{id:'linked'}],changes,rows:[],fields:null};
    const locked=new Set(project.tracks.filter(t=>t.locked).map(t=>t.id));
    const rows=differences(facts.before,facts.after,{needsAudio:clips.some(c=>c.kind==='audio')});
    for(const row of rows)if(row.level==='block')errors.push({id:row.id});
    const cap=asset.type==='image'?Infinity:available(asset,fps),shorter=new Map();
    for(const clip of clips){
      if(locked.has(clip.trackId))errors.push({id:'locked',clipId:clip.id});
      if(clip.kind==='image'||facts.after.type==='image')continue;
      const end=sourceEnd(clip,fps);if(end<=cap)continue;
      const start=frames(clip.sourceIn,fps),length=Math.floor((cap-start)*100/(clip.ratePercent??100));
      if(mode!=='clamp')errors.push({id:'short',clipId:clip.id,frames:end-cap});
      else if(clip.freezeAt!=null||length<1)errors.push({id:'outside',clipId:clip.id});
      else if(TIMED.some(k=>clip[k])||project.clips.some(c=>[c.transition,c.audioCrossfade].some(t=>t?.fromId===clip.id))||
        project.clipGroups?.some(g=>g.members.some(m=>m.clipId===clip.id)))errors.push({id:'timed',clipId:clip.id});
      else{shorter.set(clip.id,length);changes.push({clipId:clip.id,before:frames(clip.duration,fps),after:length});}
    }
    const {clips:_,...others}=project;
    if(!chosen&&longestUse(others,oldId,fps)>cap)errors.push({id:'elsewhere'});
    if(errors.length)return {errors,changes:[],rows,fields:null};
    const fields=swap(project,oldId,asset,clipIds);
    if(shorter.size)fields.clips=fields.clips.map(c=>{
      if(!shorter.has(c.id))return c;
      const duration=shorter.get(c.id)/fps,next={...c,duration};
      for(const k of ['fadeIn','fadeOut','audioFadeIn','audioFadeOut'])if(next[k]!=null)next[k]=Math.min(next[k],duration/2);
      return next;
    });
    return {errors,changes,rows,fields,clips:clips.length};
  }
  // One undo step. The clips stay in their groups, so a grouped project takes the swap as a group change.
  function commit(host,fields,label){
    const step=()=>Object.assign(host.project,fields);
    return host.project.version===2?host.mutateGrouped(step,true,label):host.mutate(step,label);
  }
  const api=Object.freeze({sourceEnd,remap,together,swap,differences,plan,rateText,longestUse,commit});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  const F=window.CutStudioFeatures,U=F.ui;
  window.CutStudioAssetReplace=api;

  F.register('asset-replace',host=>{
    const T=host.text,node=U.node;
    U.style('asset-replace',`
.asset-card-actions{grid-column:1/-1;display:flex;justify-content:flex-end;gap:5px;min-width:0}
.asset-card-actions button{font-size:10px;min-height:22px;padding:1px 7px}
.media-table{width:100%;border-collapse:collapse;font-size:12px}
.media-table :is(th,td){padding:5px 7px;border-bottom:1px solid #343742;text-align:start;vertical-align:top;overflow-wrap:anywhere}
.media-table thead th{color:var(--muted);font-weight:600}
.media-table [data-level=block]{color:#ffbcae;font-weight:640}
.media-table [data-level=note]{color:#ffd9a0}
.media-problems{margin:0;padding:8px 10px;border:1px solid #a85a55;border-radius:8px;color:#ffc9c2;display:grid;gap:4px;list-style:none}`);
    let open=null; // {projectId, oldId, clipId, scope, mode, asset, facts, state, busy, tried}
    const names={type:['유형','Type'],length:['길이(초)','Length (s)'],rate:['프레임 속도','Frame rate'],sound:['오디오','Audio'],sampleRate:['오디오 샘플 속도','Audio sample rate'],size:['화면 크기','Picture size']};
    const kinds={video:['영상','Video'],audio:['오디오','Audio'],image:['이미지','Image']};
    const reasons={
      type:['유형이 달라 바꿀 수 없어요.','The media type is different.'],
      rate:['프레임 속도(클록)가 달라요. 같은 프레임 속도로 다시 만든 파일을 선택하세요.','The frame rate (clock) is different. Choose a file with the same frame rate.'],
      sound:['이 소스의 소리를 쓰는 클립이 있는데 새 파일에는 오디오가 없어요.','A clip uses the sound of this source, but the new file has no audio.'],
      selection:['바꿀 클립을 다시 선택하세요.','Choose the clip to change again.'],
      linked:['링크된 영상과 오디오는 함께 바꿔야 해요.','Linked video and audio must change together.'],
      locked:['잠긴 트랙의 클립은 바꿀 수 없어요. 트랙 잠금을 먼저 푸세요.','A clip is on a locked track. Unlock the track first.'],
      short:['새 파일이 짧아서 클립의 소스 구간을 채우지 못해요.','The new file is too short for the source range of a clip.'],
      elsewhere:['다른 시퀀스에서 쓰는 구간보다 새 파일이 짧아요.','The new file is shorter than a range used in another sequence.'],
      outside:['클립의 시작점이 새 파일 밖에 있어 줄여도 남는 구간이 없어요.','The clip starts after the end of the new file, so nothing would remain.'],
      timed:['키프레임·전환·속도 변경·그룹이 있는 클립은 자동으로 줄이지 않아요. 먼저 직접 줄이세요.','Clips with keyframes, transitions, speed changes or a group are not shortened automatically. Trim them first.']
    };
    const project=()=>host.project;
    const uses=id=>{
      const p=project(),tracks=new Map(p.tracks.map((t,i)=>[t.id,(i+1)+' · '+t.name]));
      return p.clips.filter(c=>c.assetId===id).sort((a,b)=>a.start-b.start).map(c=>({id:c.id,label:host.timecode(c.start)+' – '+host.timecode(c.start+c.duration)+' · '+tracks.get(c.trackId)}));
    };
    const current=()=>open&&project().id===open.projectId&&project().assets.some(a=>a.id===open.oldId);
    const dialog=U.dialog({id:'asset-replace',ko:'소스 다시 읽기·교체',en:'Reload or replace source',wide:true,build,onClose:()=>{if(!dialog.isOpen)open=null;}});

    function start(oldId,clipId=null){
      if(host.busy){host.notify('진행 중인 작업이 끝난 뒤 다시 시도하세요.',true);return;}
      host.stop();
      open={projectId:project().id,oldId,clipId,scope:clipId?'one':'all',mode:'keep',asset:null,facts:null,state:null,busy:false};
      dialog.open();void inspect(open);
    }
    async function inspect(session){
      try{
        const {assets:[row]}=await host.json('/api/x/media/status',{assetIds:[session.oldId]});
        if(open!==session)return;
        session.state=row.state;dialog.refresh();
      }catch(error){if(open===session)dialog.say(error.message,true);}
    }
    // Every way to get a new file ends here, with a library asset and the measured facts of both files.
    async function propose(fetchAsset){
      const session=open;if(!current()||session.busy)return;
      session.busy=true;session.asset=null;dialog.refresh();dialog.say(T('파일을 확인하고 있어요…','Checking the file…'));
      try{
        const asset=await fetchAsset();
        if(open!==session)return;
        if(!asset){dialog.say(T('바뀐 파일을 찾지 못했어요.','No changed file was found.'));return;}
        const {assets}=await host.json('/api/x/media/status',{assetIds:[session.oldId,asset.id],probe:true});
        if(open!==session||!current())return;
        const old=project().assets.find(a=>a.id===session.oldId);
        session.asset=asset;
        // The project was cut with the registered file. A missing or changed one can no longer be measured.
        const registered={...old,rate:old.sourceTechnical?.declaredRate??null};
        session.facts={before:assets[0].state==='ok'?{...registered,...assets[0].facts,duration:old.duration}:registered,
          after:{...asset,rate:null,...assets[1].facts,duration:asset.duration}};
        dialog.say('');
      }catch(error){if(open===session)dialog.say(error.message,true);}
      finally{session.busy=false;if(open===session)dialog.refresh();}
    }
    const upload=async file=>(await host.api('/api/assets',file,{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(file.name)})).asset;
    const reload=async()=>(await host.json('/api/x/media/reload',{assetId:open.oldId})).asset;
    async function newer(){
      const old=project().assets.find(a=>a.id===open.oldId),{assets:[row]}=await host.json('/api/x/media/status',{assetIds:[old.id]});
      const {files}=await host.json('/api/x/media/scan',{targets:[{id:old.id,name:old.name,type:old.type,size:row.size??0}]});
      const same=files.filter(f=>f.name.normalize('NFC')===old.name.normalize('NFC')&&f.quick&&f.quick!==row.quick);
      if(same.length>1)throw Error(T('작업 폴더에 이름이 같은 파일이 여러 개예요. 파일을 직접 선택하세요.','Several files in the working folder have this name. Choose the file yourself.'));
      return same.length?(await host.json('/api/x/media/take',{path:same[0].path,quick:same[0].quick})).asset:null;
    }
    const planned=()=>plan({project:project(),oldId:open.oldId,asset:open.asset,facts:open.facts,mode:open.mode,
      clipIds:open.scope==='one'?together(project(),open.clipId):null});
    const shown=(row,value)=>value==null?T('알 수 없음','Unknown'):row.id==='type'?U.pick(kinds[value]):row.id==='sound'?(value?T('있음','Yes'):T('없음','No')):row.id==='sampleRate'?value+' Hz':String(value);

    function build(body,api){
      if(!current()){body.append(node('p',null,T('이 소스가 프로젝트에 없어요.','This source is not in the project.')));return;}
      const old=project().assets.find(a=>a.id===open.oldId),places=uses(old.id),busy=open.busy;
      body.append(node('p',null,old.name+' · '+T('타임라인에서 '+places.length+'회 사용','used '+places.length+' times on the timeline')));
      if(open.state==='changed'||open.state==='missing')body.append(node('p',null,open.state==='changed'
        ?T('가져온 뒤에 보관함의 파일 내용이 바뀌었어요. 다시 읽으면 길이와 형식을 새로 확인해요.','The library file changed after it was imported. Reload it to read its length and format again.')
        :T('보관함에 이 파일이 없어요. 같은 원본이나 대체 파일을 선택하세요.','The library file is missing. Choose the same original or a substitute.')));

      const source=node('fieldset'),pick=U.input('file',null,{accept:'video/*,audio/*,image/*,.mkv,.mxf',disabled:busy});
      source.append(node('legend',null,T('새 파일','New file')));
      pick.addEventListener('change',()=>{const file=pick.files?.[0];if(file)void propose(()=>upload(file));});
      const others=project().assets.filter(a=>a.id!==old.id&&a.type===old.type);
      const bin=U.select([['',T('빈에서 선택','Choose from the bin')],...others.map(a=>[a.id,a.name])],open.asset&&others.some(a=>a.id===open.asset.id)?open.asset.id:'');
      bin.disabled=busy||!others.length;
      bin.addEventListener('change',()=>{const asset=others.find(a=>a.id===bin.value);if(asset)void propose(async()=>asset);});
      source.append(U.field(T('다시 만든 파일이나 대체 파일','Re-exported or substitute file'),pick),U.field(T('이미 가져온 소스','Imported source'),bin),
        U.actions(U.button(T('작업 폴더에서 바뀐 파일 찾기','Find the changed file in the working folder'),()=>void propose(newer),{disabled:busy}),
          ...(open.state==='changed'?[U.button(T('바뀐 파일 다시 읽기','Reload the changed file'),()=>void propose(reload),{disabled:busy})]:[])));
      body.append(source);

      const scope=node('fieldset');scope.append(node('legend',null,T('바꿀 곳','Where to change')));
      const choice=(name,value,label,set)=>{const i=U.input('radio',null,{name:'asset-replace-'+name});i.checked=open[name]===value;i.addEventListener('change',()=>{open[name]=value;set?.();dialog.refresh();dialog.body.querySelector('input[name="asset-replace-'+name+'"]:checked')?.focus();});return U.field(label,i,{inline:true});};
      scope.append(choice('scope','all',T('모든 인스턴스 ('+places.length+'개)','Every instance ('+places.length+')')));
      if(places.length){
        const one=U.select(places.map(p=>[p.id,p.label]),places.some(p=>p.id===open.clipId)?open.clipId:places[0].id);
        one.disabled=open.scope!=='one';one.addEventListener('change',()=>{open.clipId=one.value;dialog.refresh();});
        scope.append(choice('scope','one',T('지정한 클립 하나','One chosen clip'),()=>{open.clipId=one.value;}),U.field(T('클립','Clip'),one));
      }
      const mode=node('fieldset');mode.append(node('legend',null,T('새 파일이 짧을 때','When the new file is shorter')),
        choice('mode','keep',T('컷을 그대로 두고, 모자라면 바꾸지 않기','Keep the cuts; refuse a file that is too short')),
        choice('mode','clamp',T('모자란 클립의 끝을 줄이기 (뒤 클립은 움직이지 않아요)','Shorten the clips that do not fit (later clips do not move)')));
      body.append(scope,mode);

      if(!open.asset)return;
      const result=planned(),table=node('table','media-table'),head=node('tr');
      for(const text of [T('항목','Property'),T('지금','Now'),T('새 파일','New file')]){const th=node('th',null,text);th.scope='col';head.append(th);}
      const thead=node('thead'),rows=node('tbody');thead.append(head);table.append(thead,rows);
      for(const row of result.rows){
        const tr=node('tr'),th=node('th',null,U.pick(names[row.id])),after=node('td',null,shown(row,row.after)+(row.level==='same'?'':row.level==='block'?' · '+T('바꿀 수 없음','not allowed'):' · '+T('다름','different')));
        th.scope='row';after.dataset.level=row.level;tr.append(th,node('td',null,shown(row,row.before)),after);rows.append(tr);
      }
      body.append(node('p',null,T('새 파일: ','New file: ')+open.asset.name),table);
      const label=id=>places.find(p=>p.id===id)?.label??id;
      if(result.errors.length){
        const list=node('ul','media-problems');
        for(const e of result.errors.slice(0,12))list.append(node('li',null,U.pick(reasons[e.id])+(e.clipId?' ('+label(e.clipId)+(e.frames?' · '+T(e.frames+'프레임 부족',e.frames+' frames short'):'')+')':'')));
        body.append(list);
      }else{
        body.append(node('p',null,T(result.clips+'개 클립의 소스를 바꿔요. 효과·위치·자르기 등 클립 설정은 그대로예요.','Changes the source of '+result.clips+' clips. Effects, position, trims and other clip settings stay.')));
        // Source effects belong to a file.  A file that is already in the bin keeps its own.
        if(project().binEffects?.[old.id]&&project().assets.some(a=>a.id===open.asset.id))
          body.append(node('p',null,T('‘'+old.name+'’에 넣은 소스 효과는 옮겨지지 않아요. 새 파일의 소스 효과가 적용돼요.','Source effects of “'+old.name+'” do not move. The source effects of the new file apply.')));
        if(result.changes.length){
          const list=node('ul');
          for(const c of result.changes)list.append(node('li',null,label(c.clipId)+' · '+T(c.before+' → '+c.after+'프레임',c.before+' → '+c.after+' frames')));
          body.append(list);
        }
      }
      body.append(U.actions(U.button(T('취소','Cancel'),api.close),U.button(T('적용','Apply'),()=>void apply(),{primary:true,disabled:busy||!!result.errors.length})));
    }
    async function apply(){
      const session=open;if(!current()||session.busy||!session.asset)return;
      const result=planned();if(!result.fields)return;
      const revision=host.revision,generation=host.generation;session.busy=true;dialog.refresh();
      try{
        await host.json('/api/x/media/check',{project:{...host.clone(project()),...result.fields}});
        if(open!==session)return;
        if(host.revision!==revision||host.generation!==generation||host.busy)throw Error(T('확인하는 동안 프로젝트가 바뀌었어요. 다시 적용하세요.','The project changed during the check. Apply again.'));
        const name=project().assets.find(a=>a.id===session.oldId).name;
        commit(host,result.fields,['소스 교체','Replace source']);
        dialog.close();host.notify(T('소스를 바꿨어요: ','Source replaced: ')+name+' → '+session.asset.name);
      }catch(error){if(open===session){session.busy=false;dialog.refresh();dialog.say(error.message,true);}}
    }

    F.on('assetCard',({card,asset})=>{
      const used=card.querySelector('.asset-usage-open'),row=node('div','asset-card-actions');
      const button=U.button(T('교체','Replace'),()=>start(asset.id));
      button.className='asset-replace-open';button.setAttribute('aria-haspopup','dialog');
      button.setAttribute('aria-label',T('소스 다시 읽기·교체: ','Reload or replace source: ')+asset.name);
      card.append(row);row.append(button,...(used?[used]:[]));
    });
    const chosen=()=>project().clips.find(c=>c.id===host.selected&&c.assetId);
    F.command({id:'media.replace-source',ko:'선택 클립의 소스 다시 읽기·교체…',en:'Reload or replace the source of the selected clip…',group:'media',
      keywords:'replace relink reload footage 교체 재로드 소스 바꾸기',enabled:()=>!!chosen()&&!host.busy,run:()=>{const clip=chosen();start(clip.assetId,clip.id);}});
  });
})();
