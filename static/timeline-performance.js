// How fast the timeline answers: times for selecting, zooming and dragging, a repeatable
// measurement that leaves the project as it is, and a test project at the size limits.
(() => {
  'use strict';
  // The 95th percentile that 16 tracks, 180 clips and 30 minutes should stay below, in milliseconds.
  const BUDGETS=Object.freeze({selection:100,zoom:200,drag:33});
  const KINDS=Object.freeze(Object.keys(BUDGETS)),RUNS=5;
  const round=value=>Math.round(value*10)/10;
  // The smallest value that at least `share` percent of all values do not exceed.
  const percentile=(sorted,share)=>sorted[Math.max(0,Math.ceil(share/100*sorted.length)-1)];
  function summarise(values){
    const sorted=[...values].sort((a,b)=>a-b);
    return sorted.length?{count:sorted.length,p50:round(percentile(sorted,50)),p95:round(percentile(sorted,95)),max:round(sorted.at(-1))}:{count:0,p50:null,p95:null,max:null};
  }
  // Keeps the newest `room` values of every kind.
  function createMeter(room=600){
    const rows=new Map(KINDS.map(kind=>[kind,[]]));
    return Object.freeze({
      add(kind,ms){
        const row=rows.get(kind);
        if(!row||!(ms>=0&&ms<60000))return false;
        row.push(ms);if(row.length>room)row.shift();
        return true;
      },
      values:kind=>[...rows.get(kind)??[]],
      summary:()=>Object.fromEntries(KINDS.map(kind=>[kind,summarise(rows.get(kind))])),
      clear(){for(const row of rows.values())row.length=0;}
    });
  }
  const verdict=(kind,row)=>!row?.count?'none':row.p95<=BUDGETS[kind]?'within':'over';
  // Tracks and clips at the limits: 16 tracks, 180 clips, 30 minutes. Clips use `assets` when there are
  // any, and titles otherwise. `clip` gives the default fields and `id` makes new ids.
  function testProject({project,assets,clip,id,frames}){
    const fps=project.fps,END=1800*fps,video=assets.filter(a=>a.type!=='audio'),audio=assets.filter(a=>a.type==='audio');
    const sound=audio.length?4:0,tracks=[];
    for(let i=0;i<16;i++)tracks.push({id:id(),type:i<sound?'audio':'visual',muted:false,name:(i<sound?'A':'V')+(i<sound?i+1:i-sound+1)});
    const clips=[];
    for(let i=0;i<180;i++){
      const track=tracks[i%16],round_=Math.floor(i/16),slot=Math.floor(END/12);
      // Every track has a clip in each of eleven or twelve parts of the half hour, at a place of its own.
      const start=round_*slot+(i%16)*Math.floor(slot/20),pool=track.type==='audio'?audio:video,asset=pool.length?pool[i%pool.length]:null;
      const wanted=Math.floor(slot*(i%3===0?.9:i%3===1?.4:.05)),room=slot-(i%16)*Math.floor(slot/20);
      const available=asset&&asset.type!=='image'?frames(asset):Infinity,length=Math.max(1,Math.min(wanted,room,available,END-start));
      clips.push({...clip(),id:id(),trackId:track.id,start:start/fps,duration:length/fps,sourceIn:0,
        ...(asset?{assetId:asset.id,kind:asset.type}:{kind:'text',text:'Clip '+(i+1),fontSize:94,color:'#ffffff'})});
    }
    // The last clip ends exactly at 30 minutes when its source is long enough.
    const last=clips.at(-1);last.start=(END-Math.round(last.duration*fps))/fps;
    return {...project,assets,tracks,clips};
  }
  function report({clips,tracks,seconds,runs,kinds}){
    const lines=['Cut Studio timeline: '+tracks+' tracks, '+clips+' clips, '+Math.round(seconds)+' s, '+runs+' runs'];
    for(const kind of KINDS){
      const row=kinds[kind];
      lines.push(kind+': '+(row.count?'p50 '+row.p50+' ms, p95 '+row.p95+' ms, max '+row.max+' ms, n '+row.count+', limit '+BUDGETS[kind]+' ms, '+verdict(kind,row):'not measured'));
    }
    return lines.join('\n');
  }
  const pure=Object.freeze({BUDGETS,KINDS,RUNS,summarise,createMeter,verdict,testProject,report});
  if(typeof module==='object'&&module.exports){module.exports=pure;return;}

  const F=window.CutStudioFeatures,{node,pick}=F.ui;
  const live=createMeter();
  let sink=live,hides=0;
  document.addEventListener('visibilitychange',()=>{hides++;});
  const note=(kind,ms)=>{sink.add(kind,ms);};
  // Called after the timeline changed: measures until the next picture is on the screen. The time counts
  // from the input event when there is one.
  function painted(kind,begun){
    const input=window.event?.isTrusted?window.event.timeStamp:NaN,from=begun-input>=0&&begun-input<2000?input:begun,turn=hides;
    if(document.hidden)return;
    requestAnimationFrame(()=>setTimeout(()=>{if(turn===hides)note(kind,performance.now()-from);},0));
  }
  const nextPaint=()=>new Promise(done=>requestAnimationFrame(()=>setTimeout(done,0)));
  window.CutStudioTimelinePerformance=Object.freeze({...pure,note,painted,summary:()=>live.summary()});

  F.register('timeline-performance',host=>{
    let running=false,result=null;
    const names={selection:['클립 선택','Selecting a clip'],zoom:['확대·축소','Zooming'],drag:['끌기 (프레임마다)','Dragging (per frame)']};
    const words={none:['아직 재지 않았어요','Not measured yet'],within:['기준 안','Within the limit'],over:['기준 초과','Over the limit']};
    const seconds=()=>host.project.clips.reduce((end,clip)=>Math.max(end,clip.start+clip.duration),0);

    // One run: 20 selections, 20 zoom steps and 60 dragged frames, always from the same view.
    async function runOnce(check){
      const clips=host.project.clips,scroll=document.getElementById('timeline-scroll');
      host.fitTimeline(false);await nextPaint();
      for(let i=0;i<20;i++){check();host.select(clips[Math.floor(i*clips.length/20)].id);await nextPaint();}
      host.zoomAround(host.project.fps*1.5);await nextPaint();
      for(let i=0;i<20;i++){check();host.zoomAround(host.zoom*(i<10?1.25:1/1.25));await nextPaint();await nextPaint();}
      const id=clips.find(clip=>!host.trackLocked(clip.trackId)&&!clip.avPeerId&&!host.groupOf(clip)&&clip.duration*host.zoom>=30)?.id;
      if(!id)return;
      host.revealClip(id);await nextPaint();
      const box=host.clipNode(id)?.getBoundingClientRect(),view=scroll.getBoundingClientRect();
      if(!box)return;
      const x=Math.min(box.left+box.width/2,view.right-80),y=box.top+box.height/2;
      const pointer=(name,target,at)=>target.dispatchEvent(new PointerEvent(name,{bubbles:true,cancelable:true,pointerId:1,isPrimary:true,button:name==='pointermove'?-1:0,buttons:1,clientX:at,clientY:y}));
      pointer('pointerdown',host.clipNode(id),x);
      try{for(let i=1;i<=60;i++){check();pointer('pointermove',window,x+(i<=30?i:60-i)*3);await nextPaint();}}
      finally{window.CutStudioDragUx.active?.cancel();}
    }
    async function measure(){
      if(running)return;
      if(host.busy||host.playing||document.querySelector('dialog[open]')||document.hidden){host.notify(pick(['재생, 저장, 끌기, 열린 창을 먼저 끝내 주세요.','Finish playback, saving, dragging and open windows first.']),true);return;}
      if(!host.project.clips.length){host.notify(pick(['클립이 있어야 잴 수 있어요. 점검용 프로젝트를 열어 보세요.','There must be clips to measure. Try the test project.']),true);return;}
      const before={revision:host.revision,project:host.project.id,zoom:host.zoom,selected:host.selected,track:host.activeTrack,left:document.getElementById('timeline-scroll').scrollLeft,edits:host.past.length};
      const own=createMeter(5000);let stopped=null;
      const halt=event=>{if(event.isTrusted)stopped='input';};
      const check=()=>{if(stopped||document.hidden||host.project.id!==before.project||host.revision!==before.revision)throw Error('stopped');};
      running=true;sink=own;
      for(const name of ['pointerdown','keydown','wheel'])window.addEventListener(name,halt,{capture:true,passive:true});
      window.CutStudioTimelineTools?.setTool('select');
      host.notify(pick(['타임라인 반응 속도를 재고 있어요. 끝날 때까지 마우스와 키보드를 쓰지 마세요.','Measuring the timeline. Leave the mouse and keyboard alone until it ends.']));
      const runs=[];
      try{
        for(let i=0;i<RUNS;i++){const from=KINDS.map(kind=>own.values(kind).length);await runOnce(check);runs.push(Object.fromEntries(KINDS.map((kind,k)=>[kind,summarise(own.values(kind).slice(from[k]))])));}
        result={clips:host.project.clips.length,tracks:host.project.tracks.length,seconds:seconds(),runs:RUNS,kinds:own.summary(),each:runs};
      }catch(error){
        if(error.message!=='stopped')throw error;
        result=null;host.notify(pick(['측정을 멈췄어요. 프로젝트는 바뀌지 않았어요.','The measurement stopped. The project did not change.']),true);
      }finally{
        for(const name of ['pointerdown','keydown','wheel'])window.removeEventListener(name,halt,true);
        sink=live;running=false;
        if(host.project.id===before.project){
          host.select(before.selected);host.setActiveTrack(before.track);host.zoomAround(before.zoom);document.getElementById('timeline-scroll').scrollLeft=before.left;
        }
      }
      if(!result)return;
      result.unchanged=host.revision===before.revision&&host.past.length===before.edits;
      const {clips,tracks,runs:count,kinds}=result;
      try{await host.json('/api/x/timeline-performance',{clips,tracks,seconds:round(result.seconds),runs:count,kinds});}
      catch{host.notify(pick(['측정 결과를 저장하지 못했어요. 화면에는 보여 드릴게요.','The result could not be stored. It is still shown here.']),true);}
      dialog.open();
    }
    function openTest(){
      if(host.busy){host.notify(pick(['저장이나 끌기를 먼저 끝내 주세요.','Finish saving or dragging first.']),true);return;}
      const assets=host.clone(host.project.assets),base=host.createProject(pick(['점검용 (16트랙 · 180클립 · 30분)','Test (16 tracks, 180 clips, 30 min)']),host.project.width,host.project.height,host.project.fps);
      if(!host.safeToChange())return;
      dialog.close();
      host.loadProject(testProject({project:base,assets,clip:host.baseClip,id:host.uid,frames:host.availableFrames}));
      host.notify(pick(['점검용 프로젝트를 열었어요. 저장하기 전에는 이 컴퓨터에 남지 않아요.','Opened the test project. Nothing is stored until you save it.']));
    }
    function table(caption,columns,rows){
      const out=node('table');out.append(node('caption',null,caption));
      const head=node('tr');for(const text of columns){const cell=node('th',null,text);cell.scope='col';head.append(cell);}
      const top=node('thead');top.append(head);const body=node('tbody');
      for(const row of rows){const line=node('tr');row.forEach((text,i)=>{const cell=node(i?'td':'th',null,text);if(!i)cell.scope='row';line.append(cell);});body.append(line);}
      out.append(top,body);return out;
    }
    const ms=value=>value===null||value===undefined?'–':value+' ms';
    const lines=kinds=>KINDS.map(kind=>{
      const row=kinds[kind],state=verdict(kind,row);
      return [pick(names[kind]),String(row.count),ms(row.p50),ms(row.p95),ms(row.max),'≤ '+BUDGETS[kind]+' ms',({none:'–',within:'✓ ',over:'! '})[state]+(state==='none'?'':pick(words[state]))];
    });
    const columns=()=>[pick(['동작','Action']),pick(['횟수','Count']),'p50','p95',pick(['최대','Max']),pick(['p95 기준','p95 limit']),pick(['판정','Result'])];
    const dialog=F.ui.dialog({id:'timeline-performance-dialog',ko:'타임라인 성능',en:'Timeline performance',wide:true,build(body,view){
      body.append(node('p',null,pick(['입력부터 화면에 그려질 때까지 걸린 시간이에요. 내용이나 파일 이름은 기록하지 않아요.','The time from the input to the picture on screen. No content or file names are recorded.'])));
      if(result){
        body.append(table(pick(['반복 측정 '+result.runs+'회: '+result.tracks+'트랙 · '+result.clips+'클립 · '+host.shortTime(result.seconds),result.runs+' measured runs: '+result.tracks+' tracks, '+result.clips+' clips, '+host.shortTime(result.seconds)]),columns(),lines(result.kinds)));
        body.append(table(pick(['회차별 p95','p95 of each run']),[pick(['회차','Run']),...KINDS.map(kind=>pick(names[kind]))],result.each.map((row,i)=>[String(i+1),...KINDS.map(kind=>ms(row[kind].p95))])));
        body.append(node('p',null,result.unchanged?pick(['측정하는 동안 프로젝트는 바뀌지 않았어요.','The project did not change during the measurement.']):pick(['측정하는 동안 다른 편집이 있었어요. 다시 재 주세요.','There was another edit during the measurement. Measure again.'])));
        const text=node('textarea');text.readOnly=true;text.rows=4;text.value=report(result);text.setAttribute('aria-label',pick(['복사할 결과','Result to copy']));
        body.append(text,F.ui.button(pick(['결과 복사','Copy the result']),async()=>{
          try{await navigator.clipboard.writeText(text.value);view.say(pick(['결과를 복사했어요.','Result copied.']));}
          catch{text.focus();text.select();view.say(pick(['자동으로 복사하지 못했어요. 선택된 글을 직접 복사해 주세요.','Could not copy. Copy the selected text yourself.']),true);}
        }));
      }
      body.append(table(pick(['이 창에서 편집하며 잰 값','Measured while editing in this window']),columns(),lines(live.summary())));
      const earlier=node('div');body.append(earlier);
      host.api('/api/x/timeline-performance').then(({records})=>{
        if(records.length)earlier.append(table(pick(['지난 측정의 p95','p95 of earlier measurements']),[pick(['날짜','Date']),pick(['크기','Size']),...KINDS.map(kind=>pick(names[kind]))],
          records.slice(-8).reverse().map(row=>[new Date(row.at*1000).toLocaleString(host.locale()),pick([row.tracks+'트랙 · '+row.clips+'클립',row.tracks+' tracks, '+row.clips+' clips']),...KINDS.map(kind=>ms(row.kinds[kind].p95))])));
      }).catch(()=>{earlier.append(node('p',null,pick(['지난 측정을 읽지 못했어요.','Earlier measurements could not be read.'])));});
      body.append(F.ui.actions(
        F.ui.button(pick(['지금 '+RUNS+'회 재기','Measure '+RUNS+' runs now']),()=>{view.close();void measure();},{primary:true,disabled:!host.project.clips.length}),
        F.ui.button(pick(['점검용 프로젝트 열기','Open the test project']),openTest)));
    }});
    F.ui.style('timeline-performance',`
#timeline-performance-dialog table{width:100%;margin:8px 0;border-collapse:collapse;font-size:12px;font-variant-numeric:tabular-nums}
#timeline-performance-dialog caption{padding:4px 0;text-align:start;font-weight:650}
#timeline-performance-dialog :is(th,td){padding:4px 7px;border-bottom:1px solid #3a3e4a;text-align:end;font-weight:400}
#timeline-performance-dialog :is(th,td):first-child{text-align:start}
#timeline-performance-dialog thead th{color:var(--muted);font-size:11px}
#timeline-performance-dialog textarea{width:100%;font:11px/1.5 var(--mono)}
`);
    F.command({id:'timeline.performance',ko:'타임라인 성능 보기',en:'Timeline performance',group:'timeline',keywords:'speed latency benchmark 속도 느림 측정',run:()=>dialog.open()});
  });
})();
