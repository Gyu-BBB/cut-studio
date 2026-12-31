// Bulk relinking: choose files or a folder once, review every match, then link the approved ones.
// A file is recognised by its content first, then by name, size, length and picture size.
(() => {
  'use strict';
  const SAMPLE=1024*1024;
  const KINDS={video:['mp4','mov','m4v','mkv','mxf','webm','avi','mpg','mpeg'],audio:['mp3','wav','m4a','aac','flac','ogg','opus','aiff','aif'],image:['png','jpg','jpeg','webp','tiff','tif','bmp']};
  const kindOf=name=>{const ext=/\.([A-Za-z0-9]+)$/.exec(name)?.[1].toLowerCase();return Object.keys(KINDS).find(k=>KINDS[k].includes(ext))??null;};
  // Registered names were shortened and cleaned like server.py `slug`, so compare them the same way.
  const plainName=name=>name.normalize('NFC').trim().slice(0,80).replace(/[\u0000-\u001f\u007f/\\:]/g,'_').replace(/^[ .]+|[ .]+$/g,'').toLowerCase();
  const stem=name=>plainName(name).replace(/\.[a-z0-9]+$/,'');
  const labels=name=>({full:plainName(name),stem:stem(name)});

  // Same bytes and digest as media_index.py quick_digest.
  function sampleSpans(size){
    return size<=3*SAMPLE?[[0,size]]:[[0,SAMPLE],[Math.floor((size-SAMPLE)/2),SAMPLE],[size-SAMPLE,SAMPLE]];
  }
  async function quickDigest(blob,subtle=globalThis.crypto.subtle){
    const spans=sampleSpans(blob.size),bytes=new Uint8Array(8+spans.reduce((n,s)=>n+s[1],0));
    new DataView(bytes.buffer).setBigUint64(0,BigInt(blob.size));
    let at=8;
    for(const [from,length] of spans){bytes.set(new Uint8Array(await blob.slice(from,from+length).arrayBuffer()),at);at+=length;}
    return [...new Uint8Array(await subtle.digest('SHA-256',bytes))].map(b=>b.toString(16).padStart(2,'0')).join('');
  }

  // Why a file can never stand in for the source; the same rules as asset_references.py `refusal`.
  function conflict(source,file,fps){
    if(source.type&&file.type&&source.type!==file.type)return 'type';
    if(file.type!=='audio'&&source.width&&file.width&&(source.width!==file.width||source.height!==file.height))return 'size';
    if(typeof source.hasAudio==='boolean'&&typeof file.hasAudio==='boolean'&&source.hasAudio!==file.hasAudio)return 'sound';
    if(file.type!=='image'&&Number.isFinite(source.duration)&&Number.isFinite(file.duration)&&Math.abs(source.duration-file.duration)>0.49/fps)return 'length';
    return null;
  }
  // {file, level, confidence 0..100, reasons, conflict}
  function judge(source,file,fps,wanted=labels(source.name),label=labels(file.name)){
    const problem=conflict(source,file,fps),reasons=[];
    if(source.quick&&file.quick===source.quick)return {file,level:problem?'refused':'content',confidence:problem?0:100,reasons:['content'],conflict:problem};
    let points=0;
    const add=(ok,value,reason)=>{if(ok){points+=value;reasons.push(reason);}};
    const sameName=wanted.full===label.full;
    add(sameName,45,'name');
    add(!sameName&&wanted.stem===label.stem,30,'stem');
    add(source.size>0&&source.size===file.size,10,'bytes');
    add(file.type!=='image'&&Number.isFinite(source.duration)&&Number.isFinite(file.duration)&&!problem,25,'length');
    add(file.type!=='audio'&&source.width>0&&source.width===file.width&&source.height===file.height,15,'size');
    if(source.quick&&file.quick&&file.quick!==source.quick){points-=20;reasons.push('changed');}
    return {file,level:problem?'refused':'facts',confidence:problem?0:Math.max(0,Math.min(95,points)),reasons,conflict:problem};
  }
  const MINIMUM=25;
  // One row per missing source. Only a content match is approved in advance; everything else waits for a person.
  function match(sources,files,fps){
    const known=files.map(f=>labels(f.name));
    return sources.map(source=>{
      const own=labels(source.name),judged=files.map((f,i)=>judge(source,f,fps,own,known[i])),order=(a,b)=>b.confidence-a.confidence||(a.file.path<b.file.path?-1:1);
      const usable=judged.filter(j=>!j.conflict&&j.confidence>=MINIMUM).sort(order).slice(0,40);
      const refused=judged.filter(j=>j.conflict&&(j.reasons.includes('name')||j.reasons.includes('content'))).slice(0,10);
      const best=usable[0],tied=!!best&&best.level!=='content'&&usable[1]?.confidence===best.confidence;
      const state=!best?'none':best.level==='content'?'exact':tied?'ambiguous':'candidate';
      return {id:source.id,source,options:usable,refused,state,choice:state==='exact'?best.file.key:null,approved:state==='exact',error:null};
    });
  }
  // Rows after another search. What a person already decided stays, also for a file that they picked directly.
  function update(rows,sources,files,fps){
    const before=new Map(rows.map(r=>[r.id,r]));
    return match(sources,files,fps).map(row=>{
      const old=before.get(row.id),option=old?.approved?old.options.find(o=>o.file.key===old.choice):null;
      if(option)return {...row,choice:old.choice,approved:true,options:row.options.some(o=>o.file.key===old.choice)?row.options:[option,...row.options]};
      return old?.skipped?{...row,choice:null,approved:false,skipped:true}:row;
    });
  }
  // One file cannot stand in for two different sources unless both had exactly this content.
  function clashes(rows){
    const users=new Map();
    for(const r of rows)if(r.approved&&r.choice)users.set(r.choice,[...users.get(r.choice)??[],r]);
    return new Set([...users.values()].filter(list=>list.length>1&&list.some(r=>r.options.find(o=>o.file.key===r.choice)?.level!=='content')).flat().map(r=>r.id));
  }
  const approvedRows=rows=>rows.filter(r=>r.approved&&r.choice);
  const fileSize=bytes=>bytes<1048576?(bytes/1024).toFixed(1)+' KB':(bytes/1048576).toFixed(1)+' MB';
  const api=Object.freeze({fileSize,kindOf,plainName,sampleSpans,quickDigest,conflict,judge,match,update,clashes,approvedRows});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  const F=window.CutStudioFeatures,U=F.ui;

  F.register('relink-review',host=>{
    const T=host.text,node=U.node;
    U.style('relink-review',`
#relink-review .relink-files{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
#relink-review .relink-files input[type=file]{width:auto;max-width:100%}
#relink-review .relink-state{white-space:nowrap;font-weight:640}
#relink-review .relink-state[data-state=exact],#relink-review .relink-state[data-state=approved]{color:#9be3b4}
#relink-review .relink-state[data-state=none],#relink-review .relink-state[data-state=error]{color:#ffbcae}
#relink-review .relink-state[data-state=ambiguous],#relink-review .relink-state[data-state=candidate]{color:#ffd9a0}
#relink-review .relink-scroll{max-height:48vh;overflow:auto;border:1px solid #343742;border-radius:8px}
#relink-review .relink-why{color:var(--muted);margin-top:4px}
#relink-review .relink-error{color:#ffbcae;margin-top:4px}`);
    const kinds={video:['영상','Video'],audio:['오디오','Audio'],image:['이미지','Image']};
    const reason={content:['내용이 같은 파일','Same content'],name:['이름이 같음','Same name'],stem:['확장자만 다름','Same name, other extension'],bytes:['파일 크기가 같음','Same file size'],
      length:['길이가 같음','Same length'],size:['화면 크기가 같음','Same picture size'],changed:['기록된 내용과 다름','Differs from the recorded content']};
    const problems={type:['유형이 달라요','Different media type'],size:['화면 크기가 달라요','Different picture size'],sound:['오디오 구성이 달라요','Different audio'],length:['길이가 달라요','Different length']};
    const states={exact:['✓ 내용 일치','✓ Same content'],approved:['✓ 승인함','✓ Approved'],candidate:['? 후보 있음','? Candidate'],ambiguous:['≈ 여러 후보','≈ Ambiguous'],none:['× 후보 없음','× No candidate'],skipped:['– 건너뜀','– Skipped'],error:['! 연결 불가','! Cannot link'],ok:['● 정상','● Available'],changed:['△ 가져온 뒤 바뀜','△ Changed after import']};
    const filters=[['all',['모든 소스','All sources']],['missing',['누락·바뀐 소스','Missing or changed']],['attention',['확인이 필요한 소스','Needs a decision']],['ambiguous',['여러 후보','Ambiguous']],['refused',['속성이 맞지 않는 파일이 있는 소스','Has a mismatching file']]];
    // {kind:'saved'|'open'|'folder', id, name, fps, sources, files, rows, filter, busy, taken, ...}. `sources` rows:
    // {id, name, type, width, height, duration, hasAudio, state, size?, quick?, uses:[{start, duration, track}]}.
    let job=null;
    const dialog=U.dialog({id:'relink-review',ko:'누락 미디어 한 번에 연결',en:'Relink missing media',wide:true,build,onClose:()=>{if(!dialog.isOpen)job=null;}});
    // A saved project is relinked by the server, which only replaces files that are really gone.
    const wanted=s=>s.state==='missing'||job?.kind!=='saved'&&s.state!=='ok';
    const status=row=>row.error?'error':row.skipped?'skipped':row.approved?(row.state==='exact'?'exact':'approved'):row.state==='exact'?'candidate':row.state;
    const fileOf=row=>job.files.find(f=>f.key===row.choice);

    function begin(next){
      job={files:[],filter:'missing',busy:false,taken:new Map(),...next};
      job.rows=match(job.sources.filter(wanted),[],job.fps);
      if(!dialog.isOpen)dialog.open();else dialog.refresh();
    }
    async function reviewSaved(id,allowOmissions){
      try{const info=await host.api('/api/x/media/project/'+encodeURIComponent(id));begin({kind:'saved',id,allowOmissions,...info});}
      catch(error){host.notify(error.message,true);}
    }
    async function reviewCurrent(){
      const project=host.project,generation=host.generation;
      if(!project.assets.length){host.notify('프로젝트에 미디어가 없어요.',true);return;}
      try{
        const {assets}=await host.json('/api/x/media/status',{assetIds:project.assets.map(a=>a.id)});
        if(host.generation!==generation)return;
        const now=host.project,tracks=new Map(now.tracks.map((t,i)=>[t.id,(i+1)+' · '+t.name])),state=new Map(assets.map(a=>[a.id,a]));
        const sources=now.assets.filter(a=>state.has(a.id)).map(a=>({...a,...state.get(a.id),
          uses:now.clips.filter(c=>c.assetId===a.id).sort((x,y)=>x.start-y.start).map(c=>({start:c.start,duration:c.duration,track:tracks.get(c.trackId)}))}));
        if(!sources.some(wanted)){host.notify('모든 소스 파일이 보관함에 있어요.');return;}
        begin({kind:'open',id:now.id,generation,name:now.name,fps:now.fps,sources});
      }catch(error){host.notify(error.message,true);}
    }

    // A project folder opens only with all of its media, so every row has to be linked.
    function reviewFolder({name,fps,missing,open}){
      begin({kind:'folder',name,fps,open,sources:missing.map(m=>({...m,state:'missing'}))});
    }

    // Length and picture size as the browser reads them. Other formats stay unknown until they are linked.
    function measure(file,type){
      return new Promise(done=>{
        const url=URL.createObjectURL(file),media=document.createElement(type==='image'?'img':type),timer=setTimeout(()=>finish({}),4000);
        function finish(facts){clearTimeout(timer);media.onload=media.onloadedmetadata=media.onerror=null;media.removeAttribute('src');URL.revokeObjectURL(url);done(facts);}
        media.onerror=()=>finish({});
        media.onload=()=>finish({width:media.naturalWidth,height:media.naturalHeight});
        media.onloadedmetadata=()=>finish({...(Number.isFinite(media.duration)?{duration:media.duration}:{}),...(type==='video'?{width:media.videoWidth,height:media.videoHeight}:{})});
        media.preload='metadata';media.src=url;
      });
    }
    async function useFiles(list){
      const session=job;if(!session||session.busy)return;
      const chosen=[...list].map(file=>({file,name:file.name,path:file.webkitRelativePath||file.name,type:kindOf(file.name),size:file.size})).filter(f=>f.type&&f.size).slice(0,5000);
      await search(session,async()=>{
        const missing=session.sources.filter(wanted),sizes=new Set(missing.map(s=>s.size).filter(Boolean)),names=new Set(missing.flatMap(s=>[plainName(s.name),stem(s.name)]));
        const unknown=new Set(missing.filter(s=>!s.quick).map(s=>s.type));let measured=0;
        const files=[];
        for(const [i,f] of chosen.entries()){
          if(job!==session)return {files:[],searched:0};
          const named=names.has(plainName(f.name))||names.has(stem(f.name));
          if(!named&&!sizes.has(f.size)&&!unknown.has(f.type))continue;
          if(i%20===0)dialog.say(T('파일을 비교하고 있어요… ','Comparing files… ')+(i+1)+' / '+chosen.length);
          const row={...f,key:'file:'+f.path};
          if(named||sizes.has(f.size))row.quick=await quickDigest(f.file);
          if(named||measured<60){measured++;Object.assign(row,await measure(f.file,f.type));}
          files.push(row);
        }
        return {files,searched:chosen.length};
      });
    }
    const useWorkingFolder=()=>search(job,async()=>{
      const targets=job.sources.filter(wanted).map(({id,name,type,size})=>({id,name,type,...(size?{size}:{})}));
      const {files,searched}=await host.json('/api/x/media/scan',{targets});
      return {files:files.map(f=>({...f,key:'folder:'+f.path,local:true})),searched};
    });
    async function search(session,find){
      if(!session||session.busy)return;
      session.busy=true;dialog.refresh();dialog.say(T('파일을 찾고 있어요…','Searching…'));
      try{
        const {files,searched}=await find();
        if(job!==session)return;
        const known=new Map(session.files.map(f=>[f.key,f]));for(const f of files)known.set(f.key,f);
        session.files=[...known.values()];session.rows=update(session.rows,session.sources.filter(wanted),session.files,session.fps);
        const exact=session.rows.filter(r=>r.state==='exact').length,open=session.rows.filter(r=>r.state==='candidate'||r.state==='ambiguous').length;
        dialog.say(T(searched+'개 파일을 봤어요. 내용 일치 '+exact+'개, 확인 필요 '+open+'개, 후보 없음 '+(session.rows.length-exact-open)+'개.',
          'Checked '+searched+' files: '+exact+' same content, '+open+' to review, '+(session.rows.length-exact-open)+' without a candidate.'));
      }catch(error){if(job===session)dialog.say(error.message,true);}
      finally{session.busy=false;if(job===session)dialog.refresh();}
    }

    const describe=s=>[s.type?U.pick(kinds[s.type]):null,s.type&&s.type!=='audio'&&s.width?s.width+'×'+s.height:null,s.type!=='image'&&Number.isFinite(s.duration)?s.duration.toFixed(2)+T('초','s'):null,
      s.type==='video'&&typeof s.hasAudio==='boolean'?(s.hasAudio?T('소리 있음','with audio'):T('소리 없음','no audio')):null,s.size?fileSize(s.size):null].filter(Boolean).join(' · ');
    const time=t=>{const f=Math.round(t*job.fps),s=Math.floor(f/job.fps);return [Math.floor(s/60),s%60,f%job.fps].map(x=>String(x).padStart(2,'0')).join(':');};
    const place=s=>!s.uses.length?T('타임라인에서 쓰지 않음','Not on the timeline'):T('클립 '+s.uses.length+'개: ',s.uses.length+' clips: ')+s.uses.slice(0,4).map(u=>time(u.start)+' ('+u.track+')').join(', ')+(s.uses.length>4?' …':'');

    function build(body,api){
      if(!job)return;
      const missing=job.rows.length,busy=job.busy;
      body.append(node('p',null,job.name+' · '+T('소스 '+job.sources.length+'개 중 '+missing+'개를 찾아야 해요. 폴더나 파일을 한 번만 고르면 전체를 비교해요. 원본 파일과 저장된 프로젝트는 바꾸지 않아요.',
        missing+' of '+job.sources.length+' sources are missing. Choose a folder or files once to compare them all. Original files and the saved project are not changed.')));
      const bar=node('div','relink-files'),folder=U.input('file',null,{webkitdirectory:true,multiple:true,disabled:busy}),files=U.input('file',null,{multiple:true,accept:'video/*,audio/*,image/*,.mkv,.mxf',disabled:busy});
      folder.id='relink-review-folder';files.id='relink-review-files';
      for(const input of [folder,files])input.addEventListener('change',()=>{if(input.files.length)void useFiles(input.files);});
      bar.append(U.field(T('폴더 선택','Choose a folder'),folder),U.field(T('파일 여러 개 선택','Choose files'),files),U.button(T('작업 폴더에서 찾기','Search the working folder'),()=>void useWorkingFolder(),{disabled:busy}));
      body.append(bar);
      const filter=U.select(filters.map(([v,t])=>[v,U.pick(t)]),job.filter);filter.addEventListener('change',()=>{job.filter=filter.value;dialog.refresh();dialog.body.querySelector('#relink-review-filter')?.focus();});filter.id='relink-review-filter';
      body.append(U.field(T('보기','Show'),filter));

      const clash=clashes(job.rows),byId=new Map(job.rows.map(r=>[r.id,r]));
      const visible=job.sources.filter(s=>{
        const row=byId.get(s.id);
        return job.filter==='all'||!!row&&(job.filter==='missing'||job.filter==='attention'&&!row.approved&&!row.skipped||job.filter==='ambiguous'&&row.state==='ambiguous'||job.filter==='refused'&&row.refused.length>0);
      });
      const scroll=node('div','relink-scroll'),table=node('table','media-table'),head=node('tr'),rows=node('tbody'),thead=node('thead');
      scroll.tabIndex=0;scroll.setAttribute('role','region');scroll.setAttribute('aria-label',T('소스별 연결 상태','Link state of each source'));
      for(const t of [T('상태','State'),T('원래 소스','Original source'),T('연결할 파일과 근거','File and reason'),T('승인','Approve')]){const th=node('th',null,t);th.scope='col';head.append(th);}
      thead.append(head);table.append(thead,rows);scroll.append(table);
      for(const s of visible)rows.append(line(s,byId.get(s.id),clash));
      if(!visible.length)rows.append(node('tr')).append(Object.assign(node('td',null,T('이 조건에 맞는 소스가 없어요.','No source matches this filter.')),{colSpan:4}));
      body.append(scroll);

      const ready=approvedRows(job.rows),clips=ready.reduce((n,r)=>n+r.source.uses.length,0),left=missing-ready.length;
      body.append(node('p',null,T('승인한 '+ready.length+'개를 연결하면 클립 '+clips+'개가 새 파일을 가리켜요. 컷의 위치·길이·효과는 그대로예요.','Linking the '+ready.length+' approved sources points '+clips+' clips to the new files. Cut positions, lengths and effects stay the same.')+
        (left&&ready.length?' '+(job.kind==='folder'?T('남은 '+left+'개도 연결해야 열 수 있어요.','The other '+left+' sources must be linked too before the folder opens.'):job.kind==='saved'?T('남은 '+left+'개 때문에 아직 열 수 없어서, 연결한 만큼을 별도 프로젝트로 저장해요.',left+' sources are still missing, so the result is stored as a separate project that you can continue later.'):T('남은 '+left+'개는 그대로 둬요.',left+' sources stay as they are.')):'')));
      body.append(U.actions(U.button(T('취소','Cancel'),api.close),Object.assign(U.button(job.kind==='open'?T('승인한 파일 연결','Link the approved files'):T('새 사본에서 연결','Link in a new copy'),()=>void apply(),
        {primary:true,disabled:busy||!ready.length||clash.size>0||job.kind==='folder'&&left>0}),{id:'relink-review-apply'})));
    }
    function line(source,row,clash){
      const tr=node('tr'),state=node('td'),what=node('td'),how=node('td'),ok=node('td');tr.dataset.sourceId=source.id;
      const shownState=row?status(row):source.state==='ok'?'ok':'changed',badge=node('span','relink-state',U.pick(states[shownState]));badge.dataset.state=shownState;state.append(badge);
      what.append(node('strong',null,source.name),node('div','relink-why',describe(source)),node('div','relink-why',place(source)));
      tr.append(state,what,how,ok);
      if(!row)return tr;
      const pick=U.select([['',T('연결하지 않음','Do not link')],...row.options.map(o=>[o.file.key,o.confidence+'% · '+o.file.path])],row.choice??'');
      pick.setAttribute('aria-label',T('연결할 파일: ','File for: ')+source.name);pick.disabled=job.busy||!row.options.length;
      pick.addEventListener('change',()=>{row.choice=pick.value||null;row.approved=false;row.skipped=!pick.value;row.error=null;dialog.refresh();dialog.body.querySelector('[data-source-id="'+CSS.escape(source.id)+'"] input[type=checkbox]')?.focus();});
      const one=U.input('file',null,{accept:'video/*,audio/*,image/*,.mkv,.mxf',disabled:job.busy});one.dataset.assetId=source.id;one.setAttribute('aria-label',T('이 소스만 직접 선택: ','Choose a file for: ')+source.name);
      one.addEventListener('change',()=>void chooseOne(source,one.files?.[0]));
      how.append(pick);
      const shown=row.options.find(o=>o.file.key===(row.choice??row.options[0]?.file.key));
      if(shown)how.append(node('div','relink-why',shown.confidence+'% · '+shown.reasons.map(r=>U.pick(reason[r])).join(', ')+(describe(shown.file)?' · '+describe(shown.file):'')));
      for(const j of row.refused.slice(0,3))how.append(node('div','relink-error',j.file.path+': '+U.pick(problems[j.conflict])+' ('+describe(j.file)+')'));
      if(row.error)how.append(node('div','relink-error',row.error));
      if(clash.has(row.id))how.append(node('div','relink-error',T('같은 파일을 서로 다른 소스에 승인했어요. 하나만 남기세요.','The same file is approved for different sources. Keep only one.')));
      how.append(U.field(T('직접 선택','Choose directly'),one));
      const approve=U.input('checkbox',row.approved,{disabled:job.busy||!row.choice});approve.setAttribute('aria-label',T('연결 승인: ','Approve link for: ')+source.name);
      approve.addEventListener('change',()=>{row.approved=approve.checked;row.skipped=false;row.error=null;dialog.refresh();dialog.body.querySelector('[data-source-id="'+CSS.escape(source.id)+'"] input[type=checkbox]')?.focus();});
      ok.append(approve);
      return tr;
    }
    // A file picked for one source is an explicit choice, so it only has to pass the property check.
    async function chooseOne(source,file){
      const session=job;if(!file||!session||session.busy)return;
      const type=kindOf(file.name),row=session.rows.find(r=>r.id===source.id);
      if(!type){dialog.say(T('이 미디어 확장자는 아직 지원하지 않아요.','This file type is not supported.'),true);return;}
      session.busy=true;dialog.refresh();
      try{
        const found={file,name:file.name,path:file.name,key:'one:'+source.id+':'+file.name+':'+file.size,type,size:file.size,quick:await quickDigest(file),...await measure(file,type)};
        if(job!==session)return;
        const judged=judge(source,found,session.fps);
        session.files=[...session.files.filter(f=>f.key!==found.key),found];
        if(judged.conflict){row.error=file.name+': '+U.pick(problems[judged.conflict])+'.';row.approved=false;}
        else{row.options=[judged,...row.options.filter(o=>o.file.key!==found.key)];row.choice=found.key;row.approved=true;row.skipped=false;row.error=null;}
      }catch(error){dialog.say(error.message,true);}
      finally{session.busy=false;if(job===session)dialog.refresh();}
    }

    // Import each approved file once, compare its real properties, then link all of them or none.
    async function apply(){
      const session=job,rows=session?approvedRows(session.rows):[];
      if(!rows.length||session.busy||clashes(session.rows).size)return;
      session.busy=true;for(const r of rows)r.error=null;dialog.refresh();
      try{
        for(const [i,row] of rows.entries()){
          const file=fileOf(row);dialog.say(T('파일 확인 중… ','Checking files… ')+(i+1)+' / '+rows.length);
          try{
            if(!session.taken.has(file.key))session.taken.set(file.key,(file.local
              ?await host.json('/api/x/media/take',{path:file.path,...(file.quick?{quick:file.quick}:{})})
              :await host.api('/api/assets',file.file,{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(file.name)})).asset);
            const problem=conflict(row.source,session.taken.get(file.key),session.fps);
            if(problem)throw Error(U.pick(problems[problem])+' ('+describe(session.taken.get(file.key))+').');
          }catch(error){row.error=file.name+': '+error.message;row.approved=false;}
          if(job!==session)return;
        }
        const failed=rows.filter(r=>r.error).length;
        if(failed)throw Error(T(failed+'개 파일을 연결할 수 없어 아무것도 바꾸지 않았어요. 표에서 이유를 확인하세요.',failed+' files cannot be linked, so nothing was changed. See the reasons in the table.'));
        const pairs=rows.map(r=>[r.id,session.taken.get(fileOf(r).key)]);
        await {saved:finishSaved,open:finishOpen,folder:finishFolder}[session.kind](session,pairs);
      }catch(error){if(job===session)dialog.say(error.message,true);else host.notify(error.message,true);}
      finally{session.busy=false;if(job===session)dialog.refresh();}
    }
    async function finishSaved(session,pairs){
      const result=await host.json('/api/x/media/relink',{id:session.id,mapping:Object.fromEntries(pairs.map(([id,a])=>[id,a.id])),allowOmissions:session.allowOmissions===true});
      if(job!==session)return;
      dialog.close();
      if(result.project){
        host.loadProject(result.project);
        host.mutate(()=>{host.project.name=host.project.name.slice(0,68)+' ('+T('연결본','relinked')+')';},['누락 미디어 연결','Relink missing media']);
        host.notify('미디어를 다시 연결한 새 사본을 열었어요. 기존 프로젝트는 바뀌지 않았습니다.');
      }else host.notify(T('‘'+result.saved.name+'’ 프로젝트로 저장했어요. 아직 '+result.remaining.length+'개가 없어서 열지 않았어요. 프로젝트 열기에서 이어서 연결하세요.',
        'Stored as “'+result.saved.name+'”. '+result.remaining.length+' sources are still missing, so it was not opened. Continue from Open project.'));
    }
    async function finishFolder(session,pairs){
      const result=await session.open(Object.fromEntries(pairs.map(([id,a])=>[id,a.id])));
      if(job!==session)return;
      if(!result.project)throw Error(T('아직 없는 파일이 있어요: ','Files are still missing: ')+result.missing.map(m=>m.name).join(', '));
      dialog.close();host.loadProject(result.project);
      host.notify(T('프로젝트 폴더를 새 사본으로 열었어요.','Project folder opened as a new copy.'));
    }
    async function finishOpen(session,pairs){
      const {swap,commit}=window.CutStudioAssetReplace,revision=host.revision;
      let next=host.clone(host.project);
      if(next.id!==session.id||host.generation!==session.generation)throw Error(T('프로젝트가 바뀌었어요. 다시 열어 확인하세요.','The project changed. Open this window again.'));
      const locked=new Set(next.tracks.filter(t=>t.locked).map(t=>t.id));
      if(pairs.some(([id])=>next.clips.some(c=>c.assetId===id&&locked.has(c.trackId))))throw Error(T('잠긴 트랙의 클립은 바꿀 수 없어요. 트랙 잠금을 먼저 푸세요.','A clip is on a locked track. Unlock the track first.'));
      for(const [id,asset] of pairs)next={...next,...swap(next,id,asset)};
      await host.json('/api/x/media/check',{project:next});
      if(job!==session)return;
      if(host.revision!==revision||host.generation!==session.generation||host.busy)throw Error(T('확인하는 동안 프로젝트가 바뀌었어요. 다시 적용하세요.','The project changed during the check. Apply again.'));
      commit(host,next,['누락 미디어 연결','Relink missing media']);
      dialog.close();host.notify(T(pairs.length+'개 소스를 다시 연결했어요.',pairs.length+' sources relinked.'));
    }

    window.CutStudioRelinkReview=Object.freeze({...api,reviewFolder});
    F.addFilter('relink',(handled,{id,allowOmissions})=>{
      if(handled)return handled;
      host.$('open-overlay').close();void reviewSaved(id,allowOmissions);return true;
    });
    F.command({id:'media.relink',ko:'누락·바뀐 미디어 한 번에 연결…',en:'Relink missing or changed media…',group:'media',keywords:'relink offline missing 누락 재연결 폴더',enabled:()=>host.project.assets.length>0&&!host.busy,run:reviewCurrent});
    // Remember content while the files are here, so that they can be recognised after they go missing.
    const asked=new Set();
    F.on('assets',()=>{
      const ids=host.project.assets.map(a=>a.id).filter(id=>!asked.has(id)).slice(0,500);if(!ids.length)return;
      for(const id of ids)asked.add(id);
      host.json('/api/x/media/remember',{assetIds:ids}).catch(()=>{for(const id of ids)asked.delete(id);});
    });
  });
})();
