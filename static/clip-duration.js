// Changes the length of all selected clips in one step. When a clip cannot go as far as asked, either all
// clips stop at the tightest limit or each one goes as far as it can. Ripple keeps every gap as it is.
(() => {
  'use strict';
  const batch=typeof module==='object'&&module.exports?require('./clip-batch-move.js'):window.CutStudioClipBatchMove;
  const fit=(value,low,high)=>Math.min(high,Math.max(low,value));
  const lengthOf=row=>row.end-row.start;

  // The shortest and longest length of one clip while its first frame stays in place, and what stops it.
  // The part of a clip that lies under its transitions cannot be cut away.
  function room(project,rows,row,{ripple,maxFrame}){
    const length=lengthOf(row),lane=rows.filter(r=>r!==row&&r.lane===row.lane),by=new Map(rows.map(r=>[r.id,r]));
    const joins=batch.joined(rows).filter(p=>p.from===row.id||p.to===row.id);
    if(!ripple&&joins.some(p=>p.from===row.id))return {error:'transition',id:row.id};
    const covered=joins.reduce((sum,p)=>sum+by.get(p.from).end-by.get(p.to).start,0);
    const limits=[[maxFrame-row.start,'range'],[batch.sourceFrames(project,row.clip)-batch.nearest(row.clip.sourceIn??0,project.fps),'source']];
    if(!ripple){
      const under=lane.some(r=>r.start<row.end&&r.end>row.end);
      limits.push([under?length:Math.min(...lane.filter(r=>r.start>=row.end).map(r=>r.start))-row.start,'next']);
    }
    const [high,reason]=limits.reduce((a,b)=>b[0]<a[0]?b:a);
    return {low:Math.min(length,covered+1),high:Math.max(length,high),reason};
  }
  const tighter=(a,b)=>({low:Math.max(a.low,b.low),high:Math.min(a.high,b.high),reason:b.high<a.high?b.reason:a.reason});

  // mode 'set' gives every clip `frames` frames, 'change' adds them. limit: 'common' or 'individual'.
  function planLengths(project,{ids,mode,frames,limit,ripple=false,maxFrame}){
    const refuse=(error,id=null)=>({error,id,report:[]});
    const rows=batch.layout(project);
    if(!rows)return refuse('geometry');
    const chosen=batch.withLinks(rows,ids);
    if(chosen.error)return refuse(chosen.error,chosen.id);
    if(!Number.isSafeInteger(frames)||(mode==='set'?frames<1:frames===0))return refuse(mode==='set'?'length':'offset');
    const picked=rows.filter(r=>chosen.has(r.id)),rooms=new Map();
    for(const row of picked){
      const block=row.track.locked?'locked':batch.lengthBlock(row.clip),space=block?{error:block,id:row.id}:room(project,rows,row,{ripple,maxFrame});
      if(space.error)return refuse(space.error,space.id);
      rooms.set(row.id,space);
    }
    for(const row of picked){const mate=rooms.get(row.clip.avPeerId);if(mate)rooms.set(row.id,tighter(rooms.get(row.id),mate));}
    const wanted=row=>mode==='set'?frames:lengthOf(row)+frames;
    let result=row=>fit(wanted(row),rooms.get(row.id).low,rooms.get(row.id).high);
    if(limit==='common'){
      const offset=row=>mode==='set'?0:lengthOf(row);
      const low=Math.max(...picked.map(r=>rooms.get(r.id).low-offset(r))),high=Math.min(...picked.map(r=>rooms.get(r.id).high-offset(r)));
      if(low>high)return refuse('noShared');
      result=row=>offset(row)+fit(frames,low,high);
    }
    const lengths=new Map(picked.map(r=>[r.id,result(r)]));
    const report=picked.map(row=>{
      const {low,high,reason}=rooms.get(row.id),to=lengths.get(row.id),ask=wanted(row);
      return {id:row.id,from:lengthOf(row),to,ask,reason:to===ask?null:to<ask&&to===high?reason:to>ask&&to===low?'minimum':'shared'};
    });
    if(report.every(r=>r.to===r.from))return {...refuse('unchanged'),report};
    const events=ripple?picked.map(r=>({lane:r.lane,start:r.start,end:r.end,delta:lengths.get(r.id)-lengthOf(r)})).filter(e=>e.delta):[];
    const shifted=batch.follow(project,rows,events);
    if(shifted.error)return refuse(shifted.error,shifted.id);
    const after=shifted.map(r=>lengths.has(r.id)?{...r,end:r.start+lengths.get(r.id)}:r);
    const bad=batch.problem(project,rows,after,{maxFrame,edited:chosen});
    if(bad)return refuse(bad.error,bad.id);
    const changes=after.flatMap((r,i)=>{
      const patch={};
      if(r.start!==rows[i].start)patch.start=r.start/project.fps;
      if(lengthOf(r)!==lengthOf(rows[i]))patch.duration=lengthOf(r)/project.fps;
      return Object.keys(patch).length?[{id:r.id,patch}]:[];
    });
    return batch.editPlan({changes,report,events});
  }

  if(typeof module==='object'&&module.exports){module.exports=Object.freeze({planLengths});return;}
  const F=window.CutStudioFeatures,{node,button,field,input,actions,style}=F.ui;
  const texts={
    length:['1프레임 이상의 정수 길이를 입력하세요.','Enter a whole length of at least 1 frame.'],
    unchanged:['이 조건에서는 바뀌는 클립이 없어요.','No clip would change with these settings.'],
    noShared:['모두 맞출 수 있는 길이가 없어요. ‘클립마다 가능한 만큼’을 고르세요.','There is no length that all clips can share. Choose “Each clip as far as it can”.']
  };
  const causes={
    next:['다음 클립에 닿음','reaches the next clip'],source:['원본의 끝','end of the source'],range:['30분 한계','30-minute limit'],
    minimum:['가장 짧은 길이','shortest possible'],shared:['다른 클립의 한계에 맞춤','held by the tightest clip']
  };

  style('clip-duration',`
#clip-duration-form{display:grid;gap:12px}
#clip-duration-form legend{padding:0 5px;color:var(--muted)}
#clip-duration-list{max-height:30vh}
#clip-duration-list li{justify-content:space-between}
#clip-duration-list .is-held{color:#ffd9a0}
`);

  F.register('clip-duration',host=>{
    const {text,notify}=host,batchText=code=>text(...texts[code]??batch.explain(code));
    const form={mode:'set',frames:1,limit:'common',ripple:false};
    let ids=[];
    const plan=()=>planLengths(host.project,{...form,ids,maxFrame:host.UPPER_TIME*host.project.fps});
    const clipOf=id=>host.project.clips.find(c=>c.id===id);

    function choice(name,legend,rows,changed){
      const set=node('fieldset');set.append(node('legend',null,legend));
      for(const [value,label] of rows){
        const radio=input('radio',form[name]===value,{name:'clip-duration-'+name});
        radio.addEventListener('change',()=>{form[name]=value;changed();});set.append(field(label,radio,{inline:true}));
      }
      return set;
    }
    function build(body,api){
      const root=node('form'),list=node('ul'),save=node('button','primary',text('적용','Apply')),close=button(text('닫기','Close'),()=>api.close());
      root.id='clip-duration-form';list.id='clip-duration-list';save.type='submit';
      const frames=input('number',form.frames,{step:'1',required:true}),clock=node('span');
      const name=()=>form.mode==='set'?text('새 길이 (프레임)','New length (frames)'):text('더할 프레임 (음수 = 줄이기)','Frames to add (negative = shorter)');
      const amount=field(name(),frames);amount.append(clock);
      function show(){
        const result=plan(),fps=host.project.fps,n=form.frames;
        clock.textContent=Number.isSafeInteger(n)?(form.mode==='change'&&n<0?'−':'')+host.timecode(Math.abs(n)/fps):'';
        list.replaceChildren(...result.report.map(row=>{
          const clip=clipOf(row.id),li=node('li'),track=host.project.tracks.find(t=>t.id===clip.trackId);
          li.append(node('span','grow',host.label(clip)+' · '+track.name),node('span',row.reason?'is-held':null,
            row.from+' → '+row.to+text('프레임',' frames')+(row.reason?' · '+text(...causes[row.reason]):'')));
          return li;
        }));
        save.disabled=!!result.error;api.say(result.error?batchText(result.error):'',!!result.error&&result.error!=='offset');
      }
      frames.addEventListener('input',()=>{form.frames=frames.valueAsNumber;show();});
      const ripple=input('checkbox',form.ripple);
      ripple.addEventListener('change',()=>{form.ripple=ripple.checked;show();});
      root.append(
        node('p',null,text('선택한 클립 '+ids.length+'개. 각 클립의 첫 화면은 그대로 두고 끝을 바꿔요.','Selected clips: '+ids.length+'. The first frame of each clip stays, its end changes.')),
        choice('mode',text('바꾸는 방법','How to change'),[
          ['set',text('모두 같은 길이로','All to the same length')],
          ['change',text('지금 길이에서 늘리거나 줄이기','Add to or take from the current length')]
        ],()=>{form.frames=form.mode==='set'?lengthNow():0;frames.value=form.frames;amount.querySelector('span').textContent=name();show();}),
        amount,
        choice('limit',text('더 갈 수 없는 클립이 있으면','If a clip cannot go that far'),[
          ['common',text('모두 가장 좁은 한계에 맞추기','Stop all clips at the tightest limit')],
          ['individual',text('클립마다 가능한 만큼','Each clip as far as it can')]
        ],show),
        field(text('리플: 뒤 클립을 함께 옮겨 간격을 그대로 유지','Ripple: move later clips along and keep every gap'),ripple,{inline:true}),
        list,actions(close,save)
      );
      root.addEventListener('submit',ev=>{ev.preventDefault();if(submit())api.close();else show();});
      body.append(root);show();
    }
    const lengthNow=()=>host.frameCount((clipOf(host.selected)??clipOf(ids[0])).duration);
    function submit(){
      const result=plan(),n=result.report.filter(r=>r.to!==r.from).length;
      if(result.error)return false;
      const label=['클립 '+n+'개 길이 변경','Change length of '+n+(n===1?' clip':' clips')];
      const steps=batch.rippleSteps(host.project,result,clipOf(host.selected)?.trackId);
      if(!host.editClips(()=>{batch.apply(host.project,result);for(const step of steps)F.emit('ripple',step);host.releaseAll();},label))return false;
      notify(text('클립 '+n+'개의 길이를 바꿨어요.','Changed the length of '+n+(n===1?' clip.':' clips.')));
      return true;
    }
    const dialog=F.ui.dialog({id:'clip-duration-dialog',ko:'클립 길이',en:'Clip length',build});
    F.command({id:'clips.duration',ko:'선택 클립 길이…',en:'Length of selected clips…',group:'timeline',keys:'Shift+D',keywords:'duration 길이 시간 리플 ripple',run(){
      ids=host.selectedIds();
      if(!ids.length){window.CutStudioSelection.refuse({error:'empty'});return;}
      host.stop();form.frames=form.mode==='set'?lengthNow():0;dialog.open();
    }});
  });
})();
