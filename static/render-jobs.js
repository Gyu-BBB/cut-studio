// Render job list: every export the server knows, with its frozen snapshot, file name,
// progress and result.  The server owns the list, so it is the same after a reload.
// The panel never blocks editing; the server renders one job after another.
(() => {
  'use strict';
  const ACTIVE=new Set(['queued','rendering']);
  const MARK=Object.freeze({queued:'◷',rendering:'▶',complete:'✓',failed:'✕',cancelled:'⊘',skipped:'↷',interrupted:'‖'});
  const STATE=Object.freeze({
    queued:['대기','Waiting'],rendering:['렌더 중','Rendering'],complete:['완료','Done'],failed:['실패','Failed'],
    cancelled:['취소','Cancelled'],skipped:['건너뜀','Skipped'],interrupted:['중단됨','Interrupted']
  });
  const STAGE=Object.freeze({
    wait:['렌더 차례를 기다리는 중','Waiting for the renderer'],prepare:['준비하는 중','Preparing'],render:['렌더링','Rendering'],
    packaging:['묶는 중','Packaging'],loudness:['음량 맞추는 중','Adjusting loudness'],convert:['형식 변환 중','Converting'],
    meter:['음량 측정 중','Measuring loudness'],verify:['결과 확인 중','Checking the result'],publish:['저장하는 중','Saving']
  });
  const TRUST=Object.freeze({low:['대략','rough'],medium:['보통','fair'],high:['꽤 정확','good']});
  const CONFLICT=Object.freeze({
    rename:['같은 이름이 있으면 번호를 붙여요','Adds a number if the name exists'],
    skip:['같은 이름이 있으면 건너뛰어요','Skips if the name exists'],
    replace:['여기서 만든 결과만 교체하고, 다른 파일이면 번호를 붙여요','Replaces only results made here; otherwise adds a number']
  });
  const NOTE=Object.freeze({
    renamed:['같은 이름이 있어 번호를 붙였어요.','The name existed, so a number was added.'],
    replaceRefused:['같은 이름의 파일이 여기서 만든 결과가 아니라서 교체하지 않고 번호를 붙였어요.','The existing file was not made here, so it was kept and a number was added.'],
    exists:['같은 이름의 파일이 이미 있어 렌더하지 않았어요.','A file with this name already exists, so nothing was rendered.']
  });
  // One cause per code from the server, with what the person can do about it.
  const HINT=Object.freeze({
    disk:['저장 공간을 비운 뒤 다시 시도하세요.','Free some disk space, then try again.'],
    font:['없는 글꼴을 쓰는 제목을 고친 뒤 새 작업으로 추가하세요.','Replace the missing title font, then add a new job.'],
    encoder:['이 FFmpeg에 없는 인코더예요. 다른 형식을 고르세요.','This FFmpeg lacks the encoder. Choose another format.'],
    media:['미디어 보관함에서 원본이 열리는지 확인하세요.','Check that the source still opens in the media bin.'],
    mediaChanged:['지금 프로젝트로 새 작업을 추가하세요. 이 작업은 예전 원본을 기준으로 해요.','Add a new job from the current project. This job expects the earlier source.'],
    memory:['해상도를 낮추거나 구간을 짧게 나눠 보세요.','Lower the resolution or split the range.'],
    settings:['출력 설정이나 구간을 바꿔 새 작업으로 추가하세요.','Change the output settings or range and add a new job.'],
    snapshot:['지금 프로젝트로 새 작업을 추가하세요.','Add a new job from the current project.'],
    conflict:['파일 이름을 바꿔 새 작업으로 추가하세요.','Use another file name in a new job.'],
    verify:['로그를 확인한 뒤 한 번 더 시도하거나 다른 형식을 고르세요.','Read the log, then try once more or choose another format.'],
    engine:['로그에서 FFmpeg 메시지를 확인하세요. 같은 오류가 반복되면 구간을 나눠 원인 클립을 찾아보세요.','Read the FFmpeg message in the log. If it repeats, split the range to find the clip.'],
    interrupted:['다시 실행하면 저장해 둔 스냅샷으로 처음부터 만들어요.','Run it again to start over from the stored snapshot.'],
    other:['로그를 확인한 뒤 다시 시도하세요.','Read the log, then try again.']
  });
  const pick=(pair,en)=>pair?.[en?1:0]??'';
  function clock(seconds){
    const n=Math.max(0,Math.round(seconds)),h=Math.floor(n/3600),m=Math.floor(n/60)%60,s=String(n%60).padStart(2,'0');
    return h?h+':'+String(m).padStart(2,'0')+':'+s:m+':'+s;
  }
  function bytes(n){
    if(!Number.isFinite(n))return '';
    const units=['B','KB','MB','GB'];let i=0;while(n>=1000&&i<3){n/=1000;i++;}
    return (i&&n<100?n.toFixed(1):Math.round(n))+' '+units[i];
  }
  function counts(jobs){
    const out={};for(const job of jobs)out[job.state]=(out[job.state]??0)+1;return out;
  }
  function summary(jobs,en=false){
    const n=counts(jobs);
    return Object.keys(STATE).filter(s=>n[s]).map(s=>pick(STATE[s],en)+' '+n[s]).join(' · ');
  }
  function progressText(live,en=false){
    if(!live)return '';
    if(live.cancelling)return en?'Cancelling…':'취소하는 중…';
    const parts=[pick(STAGE[live.stage]??STAGE.render,en)+' '+Math.floor(live.percent)+'%'];
    if(live.elapsed>0)parts.push((en?'elapsed ':'경과 ')+clock(live.elapsed));
    if(live.eta!==null&&live.eta!==undefined)parts.push((en?'about ':'남은 시간 약 ')+clock(live.eta)+(en?' left (':' (')+pick(TRUST[live.trust]??TRUST.low,en)+')');
    return parts.join(' · ');
  }
  // Jobs that finished since the previous list, so that each result is announced once.
  function finished(before,after){
    const old=new Map(before.flatMap(b=>b.jobs).map(j=>[j.id,j.state]));
    return after.flatMap(batch=>batch.jobs.filter(j=>!ACTIVE.has(j.state)&&ACTIVE.has(old.get(j.id))).map(job=>({batch,job})));
  }
  // FFmpeg can answer with a whole filter graph. The list shows the start; the log has all of it.
  function brief(message,limit=260){
    const text=String(message??'').replace(/\s+/g,' ').trim();
    return text.length>limit?text.slice(0,limit).trimEnd()+'…':text;
  }
  const api={ACTIVE,STATE,HINT,CONFLICT,clock,bytes,counts,summary,progressText,finished,brief};
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze(api);return;}

  const F=window.CutStudioFeatures,ui=F.ui,node=ui.node;
  let host=null,state={revision:-1,batches:[],live:{}},timer=0,loading=false,capture=false,failures=0;
  const rows=new Map(),seen=new Set();
  const en=()=>host.locale()==='en-US',t=(ko,english)=>host.text(ko,english);
  const newId=()=>crypto.randomUUID().replaceAll('-','');
  const jobs=()=>state.batches.flatMap(b=>b.jobs);
  const activeJobs=()=>jobs().filter(j=>ACTIVE.has(j.state));
  const panel=()=>document.getElementById('render-queue-panel');

  function take(next){
    const before=state;
    if(next.batches)state={...state,...next};else state={...state,live:next.live,now:next.now};
    for(const job of jobs())seen.add(job.id);
    if(next.batches){
      if(before.revision>=0)announce(finished(before.batches,state.batches));
      draw();
    }else refreshLive();
    label();schedule();
  }
  function announce(done){
    for(const {batch,job} of done){
      if(batch.origin==='direct')continue;                 // the export button reports its own result
      if(batch.jobs.some(j=>ACTIVE.has(j.state))){
        if(job.state==='failed')host.notify(t('실패: ','Failed: ')+nameOf(job)+' — '+brief(job.error?.message,120),true);
        continue;
      }
      host.notify("'"+batch.name+"' "+t('내보내기가 끝났어요: ','export finished: ')+summary(batch.jobs,en()),batch.jobs.some(j=>j.state==='failed'));
      break;
    }
  }
  async function load(){
    if(loading)return;
    loading=true;
    try{
      take(await host.json('/api/x/render-queue'+(state.revision>=0?'?known='+state.revision:'')));failures=0;
    }catch{failures++;schedule();}
    finally{loading=false;}
  }
  function schedule(){
    clearTimeout(timer);
    // Poll only while something is running; an unreachable server is asked less and less often.
    if(activeJobs().length||failures)timer=setTimeout(()=>void load(),failures?Math.min(15000,1000*2**failures):panel().hidden?1500:700);
  }
  async function send(action,body){
    try{const next=await host.json('/api/x/render-queue/'+action,body);if(next.live)take(next);return next;}
    catch(error){host.notify(error.message,true);return null;}
  }
  function label(){
    const open=document.getElementById('render-queue-open'),n=F.filter('renderJobCount',0);
    open.textContent=t('렌더 작업','Render jobs')+' ('+n+')';
  }

  // -- Rows ----------------------------------------------------------------------
  const nameOf=job=>job.output?.filename??job.name??job.project.name;
  const formatOf=job=>window.CutStudioOutputProfiles?.describe(job.settings,en())??job.settings.profile??job.settings.exportFormat;
  function rangeOf(job){
    const fps=job.project.fps,at=f=>host.timecode(f/fps);
    return (job.range?(job.range.label?job.range.label+' ':'')+at(job.range.startFrame)+'–'+at(job.range.endFrame):t('전체 타임라인','Whole timeline'))+' · '+job.frames+t('프레임',' frames');
  }
  function action(text,run,options={}){
    const b=ui.button(text,async()=>{if(b.disabled)return;b.disabled=true;try{await run();}finally{b.disabled=options.disabled===true;}},options);
    b.classList.add('feature-button');return b;
  }
  async function verify(job){
    const answer=await send('verify',{id:job.id});
    if(answer)host.notify(answer.ok?t('파일이 만든 그대로예요: ','The file is unchanged: ')+nameOf(job):t('파일 내용이 기록과 달라요: ','The file differs from its record: ')+nameOf(job),!answer.ok);
    state.revision=-1;void load();
  }
  const importable=/\.(mp4|mov|mkv|webm|wav|flac|mp3|m4a|opus|ogg|webp)$/;
  async function bring(job){
    if(job.output.size>1e9){host.notify(t('1GB보다 큰 결과는 파일을 받은 뒤 미디어 가져오기로 넣어 주세요.','Download results over 1 GB and import them as media.'),true);return;}
    try{
      const answer=await fetch('/api/x/render-queue/file/'+job.id);
      if(!answer.ok)throw Error((await answer.json()).error);
      host.upload([new File([await answer.blob()],job.output.filename)]);
    }catch(error){host.notify(error.message,true);}
  }
  function facts(job){
    const probe=job.output.probe??{},v=probe.video,a=probe.audio,list=node('ul','render-job-facts');
    const add=text=>{if(text)list.append(node('li',null,text));};
    if(v)add([v.codec_name,v.profile,v.width+'×'+v.height,v.pix_fmt,v.packets+t('프레임',' frames'),v.color_space&&v.color_space!=='unknown'?v.color_space:t('색 태그 없음','no colour tag'),v.alpha||/yuva|rgba|bgra|gbrap/.test(v.pix_fmt??'')?t('투명도 있음','alpha'):''].filter(Boolean).join(' · '));
    const delay=a?a.initial_padding||Math.round(Math.abs(Number(a.start_time)||0)*Number(a.sample_rate)):0;
    if(a)add([a.codec_name,a.sample_rate+' Hz',a.channel_layout??a.channels+'ch',delay>0?t('앞쪽 인코더 지연 ','encoder delay ')+delay+t('샘플',' samples'):''].filter(Boolean).join(' · '));
    if(probe.entries)add('ZIP · '+probe.entries+t('장',' images'));
    if(job.meter)add(t('음량 ','Loudness ')+(job.meter.lufs??'—')+' LUFS · '+t('트루 피크 ','true peak ')+(job.meter.peakDb??'—')+' dBTP');
    if(job.encoder?.[0])add(t('인코더 ','Encoder ')+job.encoder[0]+' · '+(job.encoder[1]==='software'?t('소프트웨어','software'):t('하드웨어','hardware')));
    add('SHA-256 '+job.output.sha256);
    const eta=Object.entries(job.eta??{});
    if(eta.length)add(t('예상 시간 오차 ','ETA error ')+eta.map(([mark,off])=>mark+'%: '+(off>0?'+':'')+off+'%').join(', '));
    return list;
  }
  function jobRow(batch,job){
    const li=node('li','render-job'),english=en(),title=node('strong',null,nameOf(job)),head=node('div','render-job-head');
    li.dataset.state=job.state;li.dataset.job=job.id;
    head.append(node('span','render-job-state',MARK[job.state]+' '+pick(STATE[job.state],english)),title);li.append(head);
    const when=new Date(job.created*1000).toLocaleString(english?'en-US':'ko-KR',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',second:'2-digit'});
    li.append(node('p','render-job-meta',[formatOf(job),rangeOf(job)].join(' · ')));
    li.append(node('p','render-job-meta',job.project.name+' · '+t('스냅샷 ','Snapshot ')+when+(job.project.revision===null?'':' · '+t('편집 시점 ','edit ')+job.project.revision)+(job.project.unsaved?t(' (저장 전 편집 포함)',' (with unsaved edits)'):'')+' · '+job.snapshot.slice(0,8)));
    li.append(node('p','render-job-meta',t('저장 이름: ','File: ')+(job.output?.filename??job.name??t('자동 이름 (겹치지 않아요)','automatic name (never overwrites)'))+(job.name&&batch.origin==='queue'?' · '+pick(CONFLICT[job.conflict],english):'')));
    const entry={li,job};
    if(ACTIVE.has(job.state)){
      entry.bar=node('progress');entry.bar.max=100;entry.bar.setAttribute('aria-label',nameOf(job));
      entry.text=node('p','render-job-progress');li.append(entry.bar,entry.text);
    }
    if(job.error){
      li.append(node('p','render-job-error',brief(job.error.message)),node('p','render-job-meta',t('해결 방법: ','What to do: ')+pick(HINT[job.error.code]??HINT.other,english)));
    }
    for(const note of job.notes??[])if(NOTE[note])li.append(node('p','render-job-meta',pick(NOTE[note],english)));
    if(job.reused)li.append(node('p','render-job-meta',t('같은 스냅샷과 설정으로 만든 결과를 확인하고 다시 썼어요.','An identical, verified result was reused.')));
    for(const problem of job.output?.problems??[])li.append(node('p','render-job-error',t('확인 필요: ','Please check: ')+problem));
    const row=node('div','render-job-actions'),busy=ACTIVE.has(job.state);
    if(busy)row.append(action(t('취소','Cancel'),()=>send('cancel',{ids:[job.id]})));
    if(job.state==='complete'){
      if(job.output.present){
        const link=node('a','feature-button',t('파일 받기','Download'));
        link.href='/api/x/render-queue/file/'+job.id+'?download=1';link.download=job.output.filename;row.append(link);
        row.append(action(t('파일 확인','Verify file'),()=>verify(job)));
        if(importable.test(job.output.filename))row.append(action(t('미디어로 가져오기','Import as media'),()=>bring(job)));
        if(/Mac/.test(navigator.platform))row.append(action(t('Finder에서 보기','Show in Finder'),()=>send('reveal',{id:job.id})));
      }else row.append(node('span','render-job-error',job.output.replacedBy?t('새 결과로 교체됐어요.','Replaced by a newer result.'):t('파일이 없거나 바뀌었어요.','The file is missing or changed.')));
      row.append(node('span','render-job-meta',bytes(job.output.size)+(job.output.checked?.ok?' · '+t('확인함','verified'):'')));
    }else if(!busy)row.append(action(job.state==='failed'?t('다시 시도','Try again'):t('다시 실행','Run again'),()=>send('retry',{ids:[job.id]})));
    if(!busy){
      if(job.log){
        const log=node('a','feature-button',t('로그 받기','Download log'));
        log.href='/api/x/render-queue/log/'+job.id;log.download='cut-studio-export-log-'+job.id.slice(0,8)+'.txt';row.append(log);
      }
      row.append(action(t('목록에서 지우기','Remove from list'),()=>send('remove',{ids:[job.id]})));
    }
    li.append(row);
    if(job.state==='complete'){
      const more=node('details');more.append(node('summary',null,t('만든 결과 자세히','Result details')),facts(job));li.append(more);
    }
    rows.set(job.id,entry);return li;
  }
  function batchBox(batch){
    const box=node('section','render-batch'),head=node('div','render-job-head'),row=node('div','render-job-actions');
    head.append(node('h3',null,batch.name+(batch.rerunOf?t(' (다시 실행)',' (rerun)'):'')),node('span','render-job-meta',summary(batch.jobs,en())));
    const waiting=batch.jobs.filter(j=>ACTIVE.has(j.state)).length,broken=batch.jobs.filter(j=>['failed','interrupted'].includes(j.state)).length;
    if(batch.jobs.length>1){
      if(waiting)row.append(action(t('이 묶음 모두 취소','Cancel this batch'),()=>send('cancel',{batch:batch.id})));
      if(broken)row.append(action(t('실패·중단만 다시 시도 ('+broken+')','Retry failed only ('+broken+')'),()=>send('retry',{batch:batch.id})));
    }
    if(!waiting)row.append(action(t('묶음 전체 다시 실행','Run the batch again'),()=>send('rerun',{batch:batch.id,requestId:newId()})));
    const list=node('ol');list.append(...batch.jobs.map(job=>jobRow(batch,job)));
    box.append(head);if(row.childElementCount)box.append(row);box.append(list);
    return box;
  }
  function draw(){
    const root=document.getElementById('render-jobs');if(!root)return;
    const focus=document.activeElement,within=root.contains(focus)?focus.closest('[data-job]')?.dataset.job:null,label=focus?.textContent;
    const open=new Set([...root.querySelectorAll('details[open]')].map(d=>d.closest('[data-job]').dataset.job)),scroll=panel().scrollTop;
    rows.clear();root.replaceChildren();
    const bar=node('div','render-job-actions');
    bar.append(action(t('여러 개 내보내기…','Batch export…'),()=>F.run('output.batch')));
    bar.append(action(t('지금 설정으로 대기열에 추가','Queue with current settings'),()=>queueCurrent(false)));
    if(activeJobs().length)bar.append(action(t('모두 취소','Cancel all'),()=>send('cancel',{ids:activeJobs().map(j=>j.id)})));
    if(jobs().some(j=>!ACTIVE.has(j.state)))bar.append(action(t('끝난 기록 지우기','Clear finished'),()=>send('remove',{ids:jobs().filter(j=>!ACTIVE.has(j.state)).map(j=>j.id)})));
    root.append(bar);
    const limits=state.limits??{waiting:60};
    root.append(node('p','render-job-meta',t('저장 위치: ','Folder: ')+(state.folder??'')));
    root.append(node('p','render-job-meta',t(
      '렌더는 한 번에 한 개씩 하고, 대기열은 '+limits.waiting+'개까지 담아요. 렌더 중에 내보내기를 누르면 대기열에 이어서 넣어요. 창을 닫거나 새로고침해도 이어지고, 앱을 종료하면 끝나지 않은 작업이 ‘중단됨’으로 남아요. 자동으로 다시 실행하지 않아요. 기록을 지워도 만든 파일은 그대로예요.',
      'One render at a time; the queue holds '+limits.waiting+' jobs. Exporting while something renders joins the queue. Jobs continue after a reload. Quitting the app leaves unfinished jobs as “Interrupted”; nothing restarts by itself. Removing a record keeps the exported file.')));
    if(state.damaged)root.append(node('p','render-job-error',t('읽지 못한 작업 기록이 '+state.damaged+'개 있어요. 파일은 그대로 두었어요.',state.damaged+' job records could not be read. The files were left alone.')));
    if(!state.batches.length)root.append(node('p','render-job-meta',t('아직 내보낸 작업이 없어요.','No exports yet.')));
    root.append(...state.batches.map(batchBox));
    for(const id of open){const d=rows.get(id)?.li.querySelector('details');if(d)d.open=true;}
    refreshLive();panel().scrollTop=scroll;
    if(within){const row=rows.get(within)?.li;([...row?.querySelectorAll('button,a')??[]].find(b=>b.textContent===label)??row?.querySelector('button,a')??bar.querySelector('button'))?.focus();}
    for(const li of document.querySelectorAll('#render-queue-list>li'))if(li.dataset.job)li.hidden=known(li.dataset.job);
  }
  function refreshLive(){
    for(const [id,entry] of rows){
      const live=state.live[id];if(!entry.bar||!live)continue;
      entry.bar.value=live.percent;
      const text=entry.job.state==='queued'?t('차례를 기다리는 중','Waiting for its turn'):progressText(live,en());
      if(entry.text.textContent!==text)entry.text.textContent=text;
    }
    for(const job of jobs()){
      const entry=rows.get(job.id);
      if(entry?.text&&!state.live[job.id])entry.text.textContent=t('차례를 기다리는 중','Waiting for its turn');
    }
  }
  // Once the server listed a job, this list stands for it, even after its record is removed.
  const known=id=>seen.has(id);
  function show(){if(panel().hidden)document.getElementById('render-queue-open').click();}

  // -- Adding --------------------------------------------------------------------
  async function add({jobs:wanted,conflict='rename',title,reuse=false,project=host.project,requestId=newId()}){
    // JSON.stringify runs before the request leaves, so later edits cannot reach this snapshot.
    const next=await host.json('/api/x/render-queue/add',{project,jobs:wanted,conflict,title:title??project.name,reuse,requestId,revision:host.revision,unsaved:host.dirty});
    take(next);return next.batch;
  }
  const OPTIONS=['exportFormat','encodeAcceleration','outputSize','outputFps','videoBitrateKbps','audioBitrateKbps','loudnessTarget','loudnessPeak'];
  const queueable=(request,detail)=>!detail.measuring&&!request.stemsMasterReference&&['mp4','hevc','prores422','prores4444Alpha','wavPcm24','flacPcm24','pngSequence','tiffSequence'].includes(request.exportFormat);
  // The export button builds its request from the format dialog. Borrow that request
  // instead of starting it, so a queued job uses exactly the same settings.
  function queueCurrent(range){
    capture=true;
    try{void host.exportProject(range);}finally{capture=false;}
  }
  function addRequest(request,detail){
    const settings=Object.fromEntries(Object.entries(request).filter(([key,value])=>value!==null&&OPTIONS.includes(key)));
    const p=host.project,area=detail.range?{startFrame:Math.round(p.exportRange.in*p.fps),endFrame:Math.round(p.exportRange.out*p.fps),label:t('선택 구간','Range')}:null;
    add({jobs:[{name:p.name+(detail.range?' · '+t('구간','range'):''),range:area,settings}]}).then(()=>{show();host.notify(t('지금 편집 상태로 대기열에 넣었어요. 이어서 편집해도 이 작업은 바뀌지 않아요.','Queued the current edit. Later edits will not change this job.'));},error=>host.notify(error.message,true));
  }
  api.add=add;api.show=show;api.refresh=()=>load();api.redraw=()=>{if(host)draw();};api.folder=()=>state.folder??'';
  api.plan=body=>host.json('/api/x/render-queue/plan',body);
  window.CutStudioRenderJobs=Object.freeze(api);

  F.register('render-jobs',value=>{
    host=value;
    ui.style('render-jobs',`
#render-queue-panel{width:min(520px,calc(100vw - 24px));max-height:min(72vh,720px)}
#render-jobs{display:grid;gap:8px;font-size:12px}
#render-jobs p{margin:0;line-height:1.45;overflow-wrap:anywhere}
#render-jobs ol,#render-jobs ul{list-style:none;margin:0;padding:0;display:grid;gap:6px}
.render-batch{display:grid;gap:6px;border-top:1px solid var(--line);padding-top:8px}
.render-batch h3{margin:0;font-size:12px;overflow-wrap:anywhere}
.render-job{border:1px solid var(--line);border-inline-start-width:4px;border-radius:7px;padding:7px 9px;display:grid;gap:4px}
.render-job[data-state=rendering]{border-inline-start-color:var(--accent)}
.render-job[data-state=complete]{border-inline-start-color:#6fbf8f}
.render-job[data-state=failed],.render-job[data-state=interrupted]{border-inline-start-color:#e08a78}
.render-job-head{display:flex;flex-wrap:wrap;gap:4px 8px;align-items:baseline}
.render-job-head strong{overflow-wrap:anywhere;min-width:0}
.render-job-state{white-space:nowrap;font-weight:640}
.render-job-meta,.render-job-facts{color:var(--muted);font-size:11px}
#render-jobs .render-job-error{color:#ffbcae;white-space:pre-wrap}
.render-job progress{width:100%;height:7px;accent-color:var(--accent)}
.render-job-actions{display:flex;flex-wrap:wrap;gap:5px;align-items:center}
.render-job-actions a.feature-button{text-decoration:none}
.render-job li{overflow-wrap:anywhere}
.render-job summary:focus-visible{outline:2px solid var(--accent);outline-offset:2px}`);
    const root=node('div');root.id='render-jobs';panel().append(root);
    document.getElementById('render-queue-note').hidden=true;       // replaced by the note in this list
    F.addFilter('renderJobCount',session=>activeJobs().length+host.renderQueue.jobs.filter(j=>window.CutStudioRenderQueue.active(j)&&!known(j.id)).length);
    F.addFilter('renderRowHidden',(hidden,job)=>hidden||known(job.id));
    // While something renders, the export button joins the queue instead of being refused.
    F.addFilter('queueExport',(taken,request,detail)=>{
      if(taken||!capture&&!activeJobs().length)return taken;
      if(!request)return true;
      if(!queueable(request,detail))return taken;
      addRequest(request,detail);return true;
    });
    F.command({id:'output.queue',ko:'지금 설정으로 대기열에 추가',en:'Queue with current settings',group:'output',keywords:'render queue export 렌더 대기열',run:()=>queueCurrent(false)});
    F.command({id:'output.queue-range',ko:'선택 구간을 대기열에 추가',en:'Queue the selected range',group:'output',keywords:'render queue range 구간',enabled:()=>host.rangeOk(),run:()=>queueCurrent(true)});
    F.command({id:'output.jobs',ko:'렌더 작업 목록 열기',en:'Show render jobs',group:'output',keywords:'queue history log 기록 로그',run:show});
    document.getElementById('render-queue-open').addEventListener('click',()=>{if(!panel().hidden)void load();});
    // The export button's own list changes first; pick up the server's record of that job.
    new MutationObserver(()=>{if(host.renderQueue.jobs.some(j=>j.id&&!j.measuring&&!known(j.id)))void load();}).observe(document.getElementById('render-queue-list'),{childList:true,subtree:true,characterData:true});
    ui.onLanguage(()=>{draw();label();});
    draw();void load();
  });
})();
