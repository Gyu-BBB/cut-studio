// Batch export: choose ranges and formats, see every file name, length and conflict before
// anything starts, then put all of them in the render queue as one batch.
(() => {
  'use strict';
  const TOKENS=Object.freeze({
    project:['프로젝트','Project'],range:['구간 이름','Range name'],n:['번호','Number'],format:['형식','Format'],
    in:['시작','Start'],out:['끝','End'],date:['날짜','Date'],time:['시각','Time']
  });
  const MAX_JOBS=60;
  const pad=(n,width=2)=>String(n).padStart(width,'0');
  // Unknown {words} stay visible, so a typing mistake can be seen in the preview.
  function fillName(pattern,values){
    return pattern.replace(/\{([a-z]+)\}/g,(all,key)=>Object.hasOwn(values,key)?String(values[key]):all).replace(/\s+/g,' ').trim();
  }
  function stamp(date){
    return {date:date.getFullYear()+pad(date.getMonth()+1)+pad(date.getDate()),time:pad(date.getHours())+pad(date.getMinutes())};
  }
  // 1:02:03 as 01-02-03-04 (hours, minutes, seconds, frames): safe in a file name.
  function frameName(frame,fps){
    const s=Math.floor(frame/fps);
    return [Math.floor(s/3600),Math.floor(s/60)%60,s%60,frame%fps].map(n=>pad(n)).join('-');
  }
  function overlaps(ranges){
    const found=[];
    for(let i=0;i<ranges.length;i++)for(let j=i+1;j<ranges.length;j++){
      const a=ranges[i],b=ranges[j];
      if(a.startFrame<b.endFrame&&b.startFrame<a.endFrame)found.push([i,j,a.startFrame===b.startFrame&&a.endFrame===b.endFrame]);
    }
    return found;
  }
  // Frames of the timeline that no chosen range covers.
  function left(ranges,total){
    let covered=0,at=0;
    for(const r of [...ranges].sort((a,b)=>a.startFrame-b.startFrame)){
      const from=Math.max(at,r.startFrame);
      if(r.endFrame>from){covered+=r.endFrame-from;at=r.endFrame;}
    }
    return total-covered;
  }
  // One batch holds one state of one sequence, so jobs of other sequences go in batches of their own.
  function split(jobs,ranges,perRange){
    const groups=new Map();
    jobs.forEach((job,index)=>{
      const key=ranges[Math.floor(index/perRange)].sequence??null;
      if(!groups.has(key))groups.set(key,[]);
      groups.get(key).push([index,job]);
    });
    return [...groups];
  }
  // Every chosen range in every chosen format, in that order.
  function build({ranges,formats,pattern,project,fps,now}){
    const when=stamp(now),digits=String(ranges.length*formats.length).length;let n=0;
    return ranges.flatMap(range=>formats.map(format=>{
      n++;
      return {
        name:fillName(pattern,{project,range:range.label,n:pad(n,Math.max(2,digits)),format:format.label,in:frameName(range.startFrame,range.fps??fps),out:frameName(range.endFrame,range.fps??fps),...when}),
        range:range.whole?null:{startFrame:range.startFrame,endFrame:range.endFrame,label:range.label.slice(0,200)},settings:format.settings
      };
    }));
  }
  const api={TOKENS,MAX_JOBS,fillName,frameName,overlaps,left,split,build};
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze(api);return;}

  const F=window.CutStudioFeatures,ui=F.ui,node=ui.node;
  F.register('batch-export',host=>{
    const t=(ko,en)=>host.text(ko,en),Profiles=()=>window.CutStudioOutputProfiles,Jobs=()=>window.CutStudioRenderJobs;
    ui.style('batch-export',`
.batch-ranges{max-height:26vh}
.batch-format{display:grid;gap:9px;border:1px solid #343742;border-radius:8px;padding:10px}
.batch-format-head{display:flex;gap:8px;align-items:end}
.batch-format-head label{flex:1;min-width:0}
.batch-tokens{display:flex;flex-wrap:wrap;gap:5px}
.batch-table{width:100%;border-collapse:collapse;font-size:11px}
.batch-table :is(th,td){text-align:start;padding:5px 7px;border-bottom:1px solid #343742;vertical-align:top;overflow-wrap:anywhere}
.batch-scroll{max-height:32vh;overflow:auto}
.batch-warning{color:#ffd9a0!important}
.batch-error{color:#ffbcae}`);
    let form=null,ticket=0,timer=0,sending=false;
    const total=()=>host.frameCount(host.duration());
    const time=(frame,fps=host.project.fps)=>host.timecode(frame/fps);
    function choices(){
      const p=host.project,end=total(),rows=[{key:'whole',startFrame:0,endFrame:end,whole:true,label:t('전체','Full')}];
      const cut=p.exportRange;
      if(host.rangeOk())rows.push({key:'range',startFrame:Math.round(cut.in*p.fps),endFrame:Math.round(cut.out*p.fps),label:t('선택 구간','Range')});
      window.CutStudioMarkerRange.segments(p,end).forEach((s,i)=>rows.push({key:'m'+s.startFrame+'-'+s.endFrame,startFrame:s.startFrame,endFrame:s.endFrame,
        label:s.from||(s.startFrame===0&&s.from===null?t('처음','Start'):t('구간 ','Part ')+(i+1)),until:s.to===null?t('끝','end'):s.to}));
      // A marker that covers a range is a range of its own.
      for(const m of p.markers??[]){
        const from=Math.round(m.time*p.fps),to=Math.min(end,Math.round((m.end??0)*p.fps));
        if(from<to&&!rows.some(r=>r.startFrame===from&&r.endFrame===to))rows.push({key:'k'+from+'-'+to,startFrame:from,endFrame:to,label:m.name});
      }
      return [...rows,...form.custom.filter(r=>r.endFrame<=end),...others()];
    }
    // The other sequences of the project, each from its start to its end.
    function others(){
      const p=host.project,tabs=window.CutStudioSequences;
      return (tabs?.list(p)??[]).filter(row=>row.id!==tabs.activeId(p)).map(row=>{
        const data=tabs.contentOf(p,row.id),endFrame=Math.max(0,...data.clips.map(c=>Math.round((c.start+c.duration)*data.fps)));
        return {key:'s'+row.id,sequence:row.id,whole:true,startFrame:0,endFrame,fps:data.fps,label:row.name||t('시퀀스 1','Sequence 1')};
      }).filter(row=>row.endFrame>0);
    }
    // The same project with another sequence open. The project on screen does not change.
    function projectFor(sequence){
      if(sequence===null)return host.project;
      const copy=structuredClone(host.project);window.CutStudioSequences.activate(copy,sequence);
      return copy;
    }
    function fresh(){
      const current=Profiles().find(host.exportFormat)??Profiles().find('mp4');
      const marked=window.CutStudioMarkerRange.segments(host.project,total()).length>1;
      return {project:host.project.id,custom:[],picked:new Set(marked?[]:['whole']),formats:[{id:current.id,values:Profiles().defaults(current)}],
        pattern:marked?'{project} - {n} {range}':'{project} - {range}',conflict:'rename',reuse:false,now:new Date(),plan:null,problem:''};
    }
    const ranges=()=>choices().filter(r=>form.picked.has(r.key));
    function wanted(){
      const formats=form.formats.map(f=>{
        const profile=Profiles().find(f.id);
        return {label:profile.ext.slice(1).toUpperCase()===profile.id.toUpperCase()?profile.id:(host.locale()==='en-US'?profile.en:profile.ko),settings:Profiles().settings(profile,f.values)};
      });
      if(formats.some(f=>!f.settings))return null;
      return build({ranges:ranges(),formats,pattern:form.pattern,project:host.project.name,fps:host.project.fps,now:form.now});
    }
    // Ask the server about every sequence, then look for equal names across all of them.
    async function ask(jobs){
      const rows=[],names=new Set();
      for(const [sequence,group] of split(jobs,ranges(),form.formats.length)){
        const answer=await Jobs().plan({project:projectFor(sequence),jobs:group.map(x=>x[1]),conflict:form.conflict});
        group.forEach(([index],i)=>{rows[index]=answer.jobs[i];});
      }
      for(const row of rows){
        const name=row.name?.toLowerCase();
        if(name){row.duplicate||=names.has(name);names.add(name);}
      }
      return rows;
    }

    const dialog=ui.dialog({id:'batch-export-dialog',ko:'여러 개 내보내기',en:'Batch export',wide:true,build:draw});
    function draw(root){
      if(!form||form.project!==host.project.id)form=fresh();
      const p=host.project;
      root.append(node('p',null,t('구간마다, 형식마다 파일을 하나씩 만들어요. 대기열에 넣는 순간의 편집 상태로 만들고, 이후 편집은 영향을 주지 않아요.','Makes one file per range and format from the edit as it is when you queue it. Later edits have no effect.')));
      // Ranges
      const area=node('fieldset');area.append(node('legend',null,t('1. 구간','1. Ranges')));
      const list=node('ul','batch-ranges'),rows=choices();
      for(const r of rows){
        const li=node('li'),box=ui.input('checkbox',form.picked.has(r.key));
        box.addEventListener('change',()=>{box.checked?form.picked.add(r.key):form.picked.delete(r.key);preview();});
        const text=(r.sequence?t('다른 시퀀스: ','Other sequence: '):'')+r.label+(r.until?' → '+r.until:'')+' · '+time(r.startFrame,r.fps)+'–'+time(r.endFrame,r.fps)+' · '+(r.endFrame-r.startFrame)+t('프레임',' frames');
        const field=ui.field(text,box,{inline:true});field.classList.add('grow');li.append(field);
        if(r.custom)li.append(ui.button(t('빼기','Remove'),()=>{form.custom=form.custom.filter(x=>x!==r);form.picked.delete(r.key);dialog.refresh();}));
        list.append(li);
      }
      const markers=[...new Map((p.markers??[]).map(m=>[Math.round(m.time*p.fps),m])).entries()].sort((a,b)=>a[0]-b[0]).filter(([frame])=>frame<total());
      area.append(list,ui.actions(
        ui.button(t('마커 구간 모두 선택','Select all marker ranges'),()=>{form.picked=new Set(rows.filter(r=>r.key.startsWith('m')).map(r=>r.key));dialog.refresh();},{disabled:!rows.some(r=>r.key.startsWith('m'))}),
        ui.button(t('모두 해제','Clear'),()=>{form.picked.clear();dialog.refresh();})));
      if(markers.length){
        const points=[['0',t('타임라인 처음','Start of the timeline')],...markers.map(([frame,m])=>[String(frame),m.name+' · '+time(frame)]),[String(total()),t('타임라인 끝','End of the timeline')]];
        const from=ui.select(points,points[0][0]),to=ui.select(points,points.at(-1)[0]),row=node('div','batch-format-head');
        row.append(ui.field(t('시작 마커','From marker'),from),ui.field(t('끝 마커','To marker'),to),ui.button(t('이 구간 추가','Add this range'),()=>{
          const start=Number(from.value),end=Number(to.value),key='m'+start+'-'+end;
          if(start>=end){dialog.say(t('끝 마커는 시작 마커보다 뒤에 있어야 해요.','The end marker must come after the start marker.'),true);return;}
          if(!choices().some(r=>r.key===key))form.custom.push({key,custom:true,startFrame:start,endFrame:end,label:points.find(x=>x[0]===from.value)[1].split(' · ')[0],until:points.find(x=>x[0]===to.value)[1].split(' · ')[0]});
          form.picked.add(key);dialog.say('');dialog.refresh();
        }));
        area.append(row);
      }
      root.append(area);
      // Formats
      const kinds=node('fieldset');kinds.append(node('legend',null,t('2. 형식','2. Formats')));
      form.formats.forEach((f,i)=>{
        const profile=Profiles().find(f.id),box=node('div','batch-format'),head=node('div','batch-format-head'),en=host.locale()==='en-US';
        head.append(ui.field(t('형식 ','Format ')+(i+1),Profiles().picker(f.id,id=>{form.formats[i]={id,values:Profiles().defaults(Profiles().find(id))};dialog.refresh();})),
          ui.button(t('이 형식 빼기','Remove this format'),()=>{form.formats.splice(i,1);dialog.refresh();},{disabled:form.formats.length===1}));
        box.append(head,node('p',null,[Profiles().keeps(profile,en),en?profile.noteEn:profile.noteKo].filter(Boolean).join(' · ')));
        if(profile.unavailable)box.append(node('p','batch-error',profile.unavailable));
        if(Object.keys(profile.controls).length)box.append(Profiles().form(profile,f.values,structure=>structure?dialog.refresh():preview()));
        kinds.append(box);
      });
      kinds.append(ui.actions(ui.button(t('형식 추가','Add a format'),()=>{form.formats.push({id:'mp4',values:Profiles().defaults(Profiles().find('mp4'))});dialog.refresh();},{disabled:form.formats.length>=8})));
      root.append(kinds);
      // Names
      const names=node('fieldset');names.append(node('legend',null,t('3. 파일 이름','3. File names')));
      const pattern=ui.input('text',form.pattern,{maxLength:200,id:'batch-pattern'});
      pattern.addEventListener('input',()=>{form.pattern=pattern.value;preview();});
      const tokens=node('div','batch-tokens');
      for(const [key,word] of Object.entries(TOKENS))tokens.append(ui.button('{'+key+'} '+t(...word),()=>{
        const at=pattern.selectionStart??pattern.value.length;
        pattern.setRangeText('{'+key+'}',at,pattern.selectionEnd??at,'end');form.pattern=pattern.value;pattern.focus();preview();
      }));
      const conflict=ui.select([['rename',t('번호를 붙여 새로 저장','Add a number and save a new file')],['skip',t('건너뛰기','Skip it')],['replace',t('여기서 만든 결과만 교체','Replace only results made here')]],form.conflict);
      conflict.addEventListener('change',()=>{form.conflict=conflict.value;preview();});
      const reuse=ui.input('checkbox',form.reuse);reuse.addEventListener('change',()=>{form.reuse=reuse.checked;});
      names.append(ui.field(t('이름 규칙','Name pattern'),pattern),tokens,ui.field(t('같은 이름의 파일이 있으면','If a file has the same name'),conflict),
        ui.field(t('편집과 설정이 똑같은 결과가 있으면 파일을 확인한 뒤 다시 쓰기','Reuse an identical result after verifying its file'),reuse,{inline:true}));
      root.append(names);
      // Preview
      const plan=node('fieldset');plan.append(node('legend',null,t('4. 만들 파일','4. Files to make')));
      const notes=node('div');notes.id='batch-notes';notes.setAttribute('aria-live','polite');
      const scroll=node('div','batch-scroll');scroll.id='batch-plan';scroll.tabIndex=0;scroll.setAttribute('role','region');scroll.setAttribute('aria-label',t('만들 파일 목록','Files to make'));
      plan.append(notes,scroll);root.append(plan);
      const submit=ui.button('',()=>void queue(),{primary:true,disabled:true});submit.id='batch-submit';
      root.append(ui.actions(ui.button(t('닫기','Close'),dialog.close),submit));
      preview();
    }
    function preview(){
      clearTimeout(timer);const mine=++ticket;form.plan=null;form.problem='';show();
      const jobs=wanted();
      if(!jobs||!jobs.length||jobs.length>MAX_JOBS)return;
      timer=setTimeout(async()=>{
        try{const rows=await ask(jobs);if(mine!==ticket||!dialog.isOpen)return;form.plan=rows;}
        catch(error){if(mine!==ticket||!dialog.isOpen)return;form.problem=error.message;}
        show();
      },250);
    }
    function status(row){
      if(row.error)return [row.error,true];
      if(row.duplicate)return [form.conflict==='rename'?t('이 목록 안에서 이름이 같아 번호를 붙여요','Same name in this list; a number is added'):t('이 목록 안에서 이름이 같아요. 이름 규칙을 바꾸세요.','Same name in this list. Change the pattern.'),form.conflict!=='rename'];
      if(row.exists)return [{rename:t('이미 있어요 → 번호를 붙여 저장','Exists → saved with a number'),skip:t('이미 있어요 → 건너뜀','Exists → skipped'),replace:t('이미 있어요 → 여기서 만든 파일일 때만 교체','Exists → replaced only if made here')}[form.conflict],false];
      return [t('새 파일','New file'),false];
    }
    function show(){
      const notes=document.getElementById('batch-notes'),scroll=document.getElementById('batch-plan'),submit=document.getElementById('batch-submit');
      if(!notes)return;
      const chosen=ranges(),own=chosen.filter(r=>!r.sequence),jobs=wanted(),lines=[],warn=[];
      if(!jobs)warn.push(t('형식 설정에 범위를 벗어난 값이 있어요.','A format setting is out of range.'));
      else if(!jobs.length)warn.push(t('구간을 하나 이상 고르세요.','Choose at least one range.'));
      else{
        const rest=own.length?left(own,total()):0,seconds=chosen.reduce((n,r)=>n+(r.endFrame-r.startFrame)/(r.fps??host.project.fps),0);
        lines.push(t('파일 '+jobs.length+'개 · 길이 합계 ',jobs.length+' files · total length ')+host.timecode(seconds*form.formats.length));
        if(Jobs().folder())lines.push(t('저장 위치: ','Folder: ')+Jobs().folder());
        if(rest>0)lines.push(t('고른 구간에 들지 않아 빠지는 부분: ','Not covered by any chosen range: ')+time(rest));
        if(jobs.length>MAX_JOBS)warn.push(t('한 번에 '+MAX_JOBS+'개까지 넣을 수 있어요.','Up to '+MAX_JOBS+' files at once.'));
        const twice=overlaps(own);
        if(twice.length)warn.push(t('구간이 겹쳐요: ','Ranges overlap: ')+twice.slice(0,4).map(([a,b,same])=>own[a].label+' ↔ '+own[b].label+(same?t(' (같은 구간)',' (identical)'):'')).join(', '));
      }
      if(form.problem)warn.push(form.problem);
      notes.replaceChildren(...lines.map(x=>node('p',null,x)),...warn.map(x=>node('p','batch-warning','⚠ '+x)));
      const table=node('table','batch-table'),head=node('tr');
      for(const name of [t('번호','No.'),t('파일 이름','File name'),t('구간','Range'),t('길이','Length'),t('형식','Format'),t('상태','Status')]){const th=node('th',null,name);th.scope='col';head.append(th);}
      table.append(head);
      (jobs??[]).slice(0,MAX_JOBS).forEach((job,i)=>{
        const row=form.plan?.[i],tr=node('tr'),area=chosen[Math.floor(i/form.formats.length)];
        const [text,bad]=row?status(row):[t('확인하는 중…','Checking…'),false];
        for(const value of [i+1,row?.name??job.name,area.label+' '+time(area.startFrame,area.fps)+'–'+time(area.endFrame,area.fps),(area.endFrame-area.startFrame)+t('프레임',' frames'),Profiles().describe(job.settings,host.locale()==='en-US')])tr.append(node('td',null,String(value)));
        tr.append(node('td',bad?'batch-error':'',(bad?'✕ ':'')+text));table.append(tr);
      });
      scroll.replaceChildren(...(jobs?.length?[table]:[]));
      submit.textContent=t('대기열에 추가','Add to the queue')+(jobs?.length?' ('+jobs.length+')':'');
      submit.disabled=sending||!form.plan||form.plan.length!==jobs?.length||form.plan.some(r=>status(r)[1]);
    }
    async function queue(){
      const jobs=wanted();
      if(sending||!jobs?.length)return;
      const chosen=ranges(),count=jobs.length;let done=0;
      sending=true;show();
      try{
        for(const [sequence,group] of split(jobs,chosen,form.formats.length)){
          const label=sequence===null?'':' · '+chosen.find(r=>r.sequence===sequence).label;
          await Jobs().add({project:projectFor(sequence),jobs:group.map(x=>x[1]),conflict:form.conflict,reuse:form.reuse,title:host.project.name+label+' · '+group.length+t('개',' files')});
          done+=group.length;
          for(const r of chosen)if((r.sequence??null)===sequence)form.picked.delete(r.key);
        }
        form=null;dialog.close();Jobs().show();
        host.notify(t(count+'개를 대기열에 넣었어요. 이어서 편집해도 돼요.',count+' jobs queued. You can keep editing.'));
      }catch(error){
        if(done)dialog.refresh();
        dialog.say((done?t(done+'개는 이미 대기열에 넣었어요. ',done+' files are already queued. '):'')+error.message,true);
      }finally{sending=false;if(dialog.isOpen)show();}
    }
    async function open(){
      if(!host.duration()){host.notify(t('내보낼 타임라인이 비어 있어요.','The timeline is empty.'),true);return;}
      let warning='';
      try{await Profiles().load();}catch(error){warning=t('추가 형식을 불러오지 못해 기본 형식만 보여요. ','Extra formats could not be loaded; only built-in ones are shown. ')+error.message;}
      form=null;dialog.open();if(warning)dialog.say(warning,true);
    }
    F.command({id:'output.batch',ko:'여러 개 내보내기…',en:'Batch export…',group:'output',keywords:'batch marker range format 마커 구간 일괄 형식 대기열',run:open});
    // A door in the marker dialog, next to the single-range export.
    const door=node('button','feature-button');door.type='button';
    const label=()=>{door.textContent=t('마커 구간 여러 개 내보내기…','Export several marker ranges…');};
    door.addEventListener('click',()=>{document.getElementById('marks-dialog').close();void open();});
    document.querySelector('#marks-dialog .marks-actions').append(door);
    // And one in the format dialog, where people look for other formats.
    const more=node('button','feature-button');more.type='button';
    more.addEventListener('click',()=>{document.getElementById('export-format-dialog').close();void open();});
    document.getElementById('export-format-form').append(more);
    const name=()=>{label();more.textContent=t('다른 형식·여러 개 내보내기…','More formats and batch export…');};
    name();ui.onLanguage(name);
  });
})();
