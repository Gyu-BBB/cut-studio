// Named source ranges of any video or audio asset (project field `binSubclips`): save from the
// source monitor, search, open, insert, edit, and find their uses. The older format-3 list of
// verified silent MP4 ranges (`subclips`) stays separate and keeps working.
(() => {
  'use strict';
  const LIMITS=Object.freeze({rows:500,name:80,note:500,tags:12}),RATES=[24,25,30,50,60];
  const MIME='application/x-cut-subclip';
  const fold=value=>String(value??'').normalize('NFKC').toLowerCase().trim();
  const framesOf=(asset,fps)=>Math.max(0,Math.floor((asset?.duration??0)*fps+1e-6));
  const timed=asset=>asset?.type==='video'||asset?.type==='audio';
  const whole=value=>Number.isSafeInteger(value)&&value>=0;
  // A range keeps the frame rate it was made at, so it still points at the same moments when
  // the project frame rate changes later.
  function rangeAt(row,fps){
    if(row.fps===fps)return {inFrame:row.inFrame,outFrame:row.outFrame};
    const inFrame=Math.round(row.inFrame*fps/row.fps);
    return {inFrame,outFrame:Math.max(inFrame+1,Math.round(row.outFrame*fps/row.fps))};
  }
  // 'ok', 'missing' (the source left the project) or 'outside' (the source is now shorter).
  function statusOf(row,project){
    const asset=project.assets.find(a=>a.id===row.assetId);
    if(!timed(asset))return 'missing';
    return rangeAt(row,project.fps).outFrame<=framesOf(asset,project.fps)?'ok':'outside';
  }
  // Checks all rows before anything changes. `clean` is {line,lines} of bin-metadata.js.
  function plan(project,rows,newId,clean){
    const refuse=(ko,en)=>({ok:false,error:[ko,en]});
    const existing=project.binSubclips??[],known=new Set((project.binMetadata?.tags??[]).map(t=>t.id)),out=[];
    if(!RATES.includes(project.fps))return refuse('이 프레임 속도에서는 서브클립을 저장할 수 없어요.','Subclips are not available at this frame rate.');
    if(!Array.isArray(rows)||!rows.length)return refuse('저장할 구간이 없어요.','There is no range to save.');
    if(existing.length+rows.length>LIMITS.rows)return refuse('서브클립은 500개까지 저장할 수 있어요.','A project can hold up to 500 subclips.');
    for(const raw of rows){
      const asset=project.assets.find(a=>a.id===raw?.assetId),name=clean.line(raw?.name,LIMITS.name);
      if(!timed(asset))return refuse('영상이나 오디오 원본을 찾지 못했어요.','The video or audio source was not found.');
      if(!name)return refuse('서브클립 이름을 입력하세요.','Enter a subclip name.');
      if(!whole(raw.inFrame)||!whole(raw.outFrame)||raw.outFrame<=raw.inFrame||raw.outFrame>framesOf(asset,project.fps))
        return refuse('원본 안에서 한 프레임 이상의 구간을 고르세요.','Choose a range of at least one frame inside the source.');
      const note=clean.lines(raw.note,LIMITS.note),tags=[...new Set(raw.tags??[])].filter(t=>known.has(t));
      if(tags.length>LIMITS.tags)return refuse('태그는 12개까지 붙일 수 있어요.','Up to 12 tags are allowed.');
      out.push({id:newId(),assetId:asset.id,name,fps:project.fps,inFrame:raw.inFrame,outFrame:raw.outFrame,...(note?{note}:{}),...(tags.length?{tags}:{})});
    }
    return {ok:true,rows:out,ids:out.map(r=>r.id)};
  }
  function search(rows,project,query){
    const words=fold(query).split(/\s+/).filter(Boolean);if(!words.length)return rows;
    const names=new Map(project.assets.map(a=>[a.id,a.name])),tags=new Map((project.binMetadata?.tags??[]).map(t=>[t.id,t.name]));
    return rows.filter(r=>{const text=fold([r.name,r.note??'',names.get(r.assetId)??'',...(r.tags??[]).map(t=>tags.get(t)??'')].join('\n'));return words.every(w=>text.includes(w));});
  }
  // Timeline uses whose source range touches the subclip; `exact` when it is the same range.
  function usesOf(row,occurrences,fps){
    return (occurrences??[]).filter(o=>o.sourceStart!=null).map(o=>{
      const r=rangeAt(row,o.fps??fps);
      return o.sourceStart<r.outFrame&&o.sourceEnd>r.inFrame?{...o,exact:o.sourceStart===r.inFrame&&o.sourceEnd===r.outFrame}:null;
    }).filter(Boolean);
  }
  function store(project,rows){if(rows.length)project.binSubclips=rows;else delete project.binSubclips;}
  function prune(project){
    const rows=project.binSubclips;if(!rows)return false;
    const ids=new Set(project.assets.filter(timed).map(a=>a.id)),next=rows.filter(r=>ids.has(r.assetId));
    if(next.length===rows.length)return false;
    store(project,next);return true;
  }
  function dropTag(project,id){
    if(!project.binSubclips?.some(r=>r.tags?.includes(id)))return;
    project.binSubclips=project.binSubclips.map(r=>{
      if(!r.tags?.includes(id))return r;
      const {tags,...rest}=r,left=tags.filter(t=>t!==id);return left.length?{...rest,tags:left}:rest;
    });
  }
  function transfer(project,from,to){
    if(project.binSubclips)project.binSubclips=project.binSubclips.map(r=>r.assetId===from?{...r,assetId:to}:r);
  }
  const pure=Object.freeze({LIMITS,rangeAt,statusOf,plan,search,usesOf,prune,dropTag,transfer,framesOf});
  if(typeof module==='object'&&module.exports){module.exports=pure;return;}

  const F=window.CutStudioFeatures,ui=F.ui,{node}=ui,t=(ko,en)=>ui.pick([ko,en]);
  let add=()=>({ok:false,ids:[],error:t('편집기가 아직 준비되지 않았어요.','The editor is not ready yet.')});
  window.CutStudioSubclips=Object.freeze({...pure,add:(rows,label)=>add(rows,label)});
  F.declareRootField('binSubclips');
  F.register('bin-subclips',host=>{
    const $=id=>document.getElementById(id),clean=window.CutStudioBinMetadata;
    const rows=()=>host.project.binSubclips??[],find=id=>rows().find(r=>r.id===id);
    const assetOf=row=>host.project.assets.find(a=>a.id===row.assetId);
    const problems={missing:['원본이 프로젝트에 없어요.','The source is not in this project.'],
      outside:['원본이 짧아져서 저장한 구간을 벗어났어요. 구간을 다시 정하세요.','The source is now shorter than the saved range. Set the range again.']};
    add=(list,label)=>{
      const planned=plan(host.project,list,host.uid,clean);
      if(!planned.ok)return {ok:false,ids:[],error:ui.pick(planned.error)};
      try{host.mutate(()=>{host.project.binSubclips=[...rows(),...planned.rows];},label??['서브클립 저장','Save subclips']);}
      catch(error){return {ok:false,ids:[],error:error.message};}
      return {ok:true,ids:planned.ids,error:null};
    };
    // Applies one changed row, checked by the same rules as a new one.
    function update(id,patch){
      const old=find(id);if(!old)return t('서브클립이 바뀌었어요. 다시 여세요.','The subclip changed. Open this again.');
      const checked=plan({...host.project,binSubclips:[]},[{...old,...patch}],()=>id,clean);
      if(!checked.ok)return ui.pick(checked.error);
      if(JSON.stringify(checked.rows[0])!==JSON.stringify(old))
        host.mutate(()=>{host.project.binSubclips=rows().map(r=>r.id===id?checked.rows[0]:r);},['서브클립 수정','Edit subclip']);
      return null;
    }
    function usable(row){
      const state=row?statusOf(row,host.project):'missing';
      if(state!=='ok')host.notify(ui.pick(problems[state]),true);
      return state==='ok';
    }
    function open(id){
      const row=find(id);if(!usable(row))return;
      host.openSource(row.assetId);
      const session=host.sourceSession;if(session?.asset.id!==row.assetId)return;
      const range=rangeAt(row,host.project.fps);
      for(const [name,value] of [['source-in-frame',range.inFrame],['source-out-frame',range.outFrame]]){
        const input=$(name);if(input){input.value=value;input.dispatchEvent(new Event('input',{bubbles:true}));}
      }
      if($('source-name'))$('source-name').textContent=row.name+' · '+session.asset.name;
      const at=(range.inFrame+.5)/host.project.fps,seek=()=>{if(host.sourceSession===session)session.node.currentTime=at;};
      if(session.node.readyState>=1)seek();else session.node.addEventListener('loadedmetadata',seek,{once:true});
    }
    function insert(id,time=host.playhead,track=null){
      const row=find(id);if(!usable(row))return;
      if(host.project.clips.length>=180){host.notify('클립은 최대 180개까지 사용할 수 있어요.',true);return;}
      const {inFrame,outFrame}=rangeAt(row,host.project.fps),fps=host.project.fps;
      host.addAsset(row.assetId,time,track,{start:inFrame/fps,duration:(outFrame-inFrame)/fps});
    }
    function remove(id){
      const row=find(id);if(!row)return;
      host.mutate(()=>store(host.project,rows().filter(r=>r.id!==id)),['서브클립 삭제','Delete subclip']);
      host.notify(t('서브클립을 지웠어요. 원본과 타임라인은 그대로예요.','Subclip deleted. The source and the timeline are unchanged.'));
    }
    // One dialog edits an existing row or names a new range from the source monitor.
    let draft=null;
    const editor=ui.dialog({id:'bin-subclip-dialog',ko:'서브클립',en:'Subclip',build(body,dialog){
      const row=draft?.id?find(draft.id):draft,asset=row&&assetOf(row);
      if(!row||!asset){body.append(node('p',null,ui.pick(problems.missing)));return;}
      const fps=host.project.fps,range=draft.id?rangeAt(row,fps):row,max=framesOf(asset,fps);
      const name=ui.input('text',row.name,{maxLength:160}),from=ui.input('number',range.inFrame,{min:0,max:max-1,step:1}),to=ui.input('number',range.outFrame,{min:1,max,step:1});
      const note=node('textarea');note.rows=2;note.value=row.note??'';note.maxLength=1000;
      const length=node('p'),show=()=>{const a=from.valueAsNumber,b=to.valueAsNumber;length.textContent=asset.name+' · '+(b>a?t(b-a+'프레임',b-a+' frames')+' · '+host.timecode(a/fps)+' – '+host.timecode(b/fps)+' · '+fps+'fps':t('끝은 시작보다 뒤여야 해요.','The end must be after the start.'));};
      from.addEventListener('input',show);to.addEventListener('input',show);show();
      const marks=node('div','bin-inline');marks.append(ui.field(t('시작 프레임','In frame'),from),ui.field(t('끝 프레임 (미포함)','Out frame (exclusive)'),to));
      const tags=node('fieldset','bin-filter-tags'),boxes=clean.read(host.project).tags.map(tag=>{
        const input=ui.input('checkbox',row.tags?.includes(tag.id)===true),label=node('label');label.append(input,clean.chip(tag));tags.append(label);return [tag.id,input];
      });
      tags.prepend(node('legend',null,t('태그','Tags')));
      body.append(ui.field(t('이름','Name'),name),marks,length,...(boxes.length?[tags]:[]),ui.field(t('메모','Note'),note),
        ui.actions(ui.button(t('저장','Save'),()=>{
          const patch={name:name.value,inFrame:from.valueAsNumber,outFrame:to.valueAsNumber,fps,note:note.value,tags:boxes.filter(([,i])=>i.checked).map(([id])=>id)};
          const error=draft.id?update(draft.id,patch):add([{assetId:draft.assetId,...patch}],['서브클립 저장','Save subclip']).error;
          if(error){dialog.say(error,true);return;}
          dialog.close();host.notify(t('서브클립을 저장했어요.','Subclip saved.'));
        },{primary:true})));
    }});
    const usageDialog=ui.dialog({id:'bin-subclip-uses',ko:'서브클립 사용 위치',en:'Subclip uses',build(body,dialog){
      const row=draft&&find(draft.id);if(!row)return;
      const found=usesOf(row,graph()?.rows.get(row.assetId),host.project.fps),list=node('ul');
      body.append(node('p',null,row.name+' · '+t('같은 원본 구간을 쓰는 클립 '+found.length+'개',found.length+' clips use this source range')));
      for(const use of found){
        const li=node('li'),fps=use.fps??host.project.fps;
        li.append(node('span','grow',(use.sequenceId?use.sequenceName+' · ':'')+use.trackName+' · '+host.timecode(use.start/fps)+' – '+host.timecode(use.end/fps)+' · '+(use.exact?t('같은 구간','same range'):t('일부 겹침','overlaps'))),
          ui.button(t('이동','Go to'),async()=>{
            if(use.sequenceId&&!await window.CutStudioAssetUsage.openSequence(use.sequenceId)){dialog.say(t('이 시퀀스를 열지 못했어요.','This sequence could not be opened.'),true);return;}
            if(!host.project.clips.some(c=>c.id===use.clipId)){dialog.say(t('사용 위치가 바뀌었어요. 다시 여세요.','The use changed. Open this again.'),true);return;}
            dialog.close();host.stop();host.select(use.clipId);host.setTime(use.start/fps);
            const clip=[...document.querySelectorAll('.tl-clip')].find(n=>n.dataset.clipId===use.clipId);
            clip?.scrollIntoView({block:'nearest',inline:'nearest'});clip?.focus({preventScroll:true});
          }));
        list.append(li);
      }
      if(found.length)body.append(list);
    }});
    const graph=()=>window.CutStudioAssetUsage.build(host.project,window.CutStudioRetime);

    // The list below the media: a second virtual list with its own scroll area.
    const section=node('section','bin-subclips'),heading=node('h3'),query=ui.input('search','',{maxLength:120}),scroller=node('div','bin-subclip-scroll'),root=node('div'),empty=node('p');
    section.id='bin-subclips';scroller.append(root);section.append(heading,query,empty,scroller);$('asset-list')?.after(section);
    const list=window.CutStudioBinList.create({root,scroller,layout:()=>({rowHeight:54,gap:4})});
    function rowNode(row,uses){
      const item=node('div','bin-subclip'),asset=assetOf(row),state=statusOf(row,host.project),fps=host.project.fps,range=rangeAt(row,fps);
      item.tabIndex=-1;item.draggable=state==='ok';item.dataset.subclipId=row.id;
      item.addEventListener('dragstart',ev=>{ev.dataTransfer.setData('application/x-cut-asset',row.assetId);ev.dataTransfer.setData(MIME,row.id);ev.dataTransfer.effectAllowed='copy';});
      const name=ui.button(row.name,()=>open(row.id));name.className='bin-subclip-name';name.title=row.note||row.name;
      name.setAttribute('aria-label',t('서브클립 열기: ','Open subclip: ')+row.name);
      const plus=ui.button('+',()=>insert(row.id),{disabled:state!=='ok'});plus.title=t('재생 위치에 추가','Add at the playhead');plus.setAttribute('aria-label',plus.title+': '+row.name);
      const edit=ui.button(t('편집','Edit'),()=>{draft={id:row.id};editor.open();});edit.setAttribute('aria-label',t('서브클립 편집: ','Edit subclip: ')+row.name);
      const erase=ui.button('×',()=>remove(row.id));erase.title=t('삭제','Delete');erase.setAttribute('aria-label',t('서브클립 삭제: ','Delete subclip: ')+row.name);
      const used=ui.button(t('사용 '+uses+'회','Used '+uses+'×'),()=>{draft={id:row.id};usageDialog.open();},{disabled:!uses});used.setAttribute('aria-label',t('사용 위치: ','Uses: ')+row.name+' · '+uses);
      const detail=node('span','bin-subclip-detail',state==='ok'?host.timecode(range.inFrame/fps)+' – '+host.timecode(range.outFrame/fps)+' · '+(range.outFrame-range.inFrame)+'f · '+(asset?.name??''):'⚠ '+ui.pick(problems[state]));
      for(const id of row.tags??[]){const tag=clean.read(host.project).tags.find(x=>x.id===id);if(tag)detail.append(' ',clean.chip(tag));}
      const top=node('div','bin-subclip-top'),bottom=node('div','bin-subclip-top');
      top.append(name,plus,edit,erase);bottom.append(detail,used);item.append(top,bottom);return item;
    }
    function render(){
      const all=rows();
      section.hidden=!all.length&&!query.value;
      if(section.hidden)return;
      heading.textContent=t('서브클립 ','Subclips ')+all.length;query.placeholder=t('서브클립 검색','Search subclips');query.setAttribute('aria-label',query.placeholder);
      const shown=search(all,host.project,query.value),used=graph();
      empty.hidden=shown.length>0;empty.textContent=t('찾는 서브클립이 없어요.','No subclip matches.');scroller.hidden=!shown.length;
      scroller.style.height=Math.min(4.5,shown.length)*54+'px';
      list.show(shown,row=>rowNode(row,usesOf(row,used?.rows.get(row.assetId),host.project.fps).length));
    }
    query.addEventListener('input',render);
    F.on('render',()=>{prune(host.project);render();},20);
    F.on('loading',()=>{query.value='';});
    ui.onLanguage(render);

    // Save the marked range of the source monitor.
    const save=ui.button('',()=>{
      const session=host.sourceSession,from=$('source-in-frame')?.valueAsNumber,to=$('source-out-frame')?.valueAsNumber;
      if(!timed(session?.asset))return;
      if(!whole(from)||!whole(to)||to<=from){host.notify('시작점과 끝점 사이에 한 프레임 이상의 구간을 선택하세요.',true);return;}
      const count=rows().filter(r=>r.assetId===session.asset.id).length+1;
      draft={assetId:session.asset.id,name:session.asset.name.replace(/\.[^.]{1,5}$/,'')+' '+count,inFrame:from,outFrame:to};editor.open();
    });
    save.id='source-save-bin-subclip';
    const label=()=>{save.textContent=t('구간을 서브클립으로 저장','Save range as subclip');};label();ui.onLanguage(label);
    const overlay=$('source-overlay');$('source-save-subclip')?.before(save);
    if(overlay)new MutationObserver(()=>{save.hidden=!timed(host.sourceSession?.asset);}).observe(overlay,{attributes:true,attributeFilter:['open']});

    // The timeline accepts asset drops; a subclip drop adds only its range.
    document.addEventListener('drop',ev=>{
      const line=ev.dataTransfer?.types.includes(MIME)&&ev.target instanceof Element?ev.target.closest('.tl-line'):null;
      const track=line&&host.project.tracks.find(x=>x.id===line.closest('.tl-track')?.dataset.trackId);
      if(!track)return;
      ev.preventDefault();ev.stopPropagation();line.classList.remove('is-drop');
      insert(ev.dataTransfer.getData(MIME),host.snapTo(host.cutAt(ev,line),null,ev.shiftKey),track);
    },true);
    F.command({id:'bin.subclips',ko:'서브클립 검색',en:'Search subclips',group:'media',keywords:'subclip range 서브클립 구간',enabled:()=>rows().length>0,run:()=>{render();query.focus();section.scrollIntoView({block:'nearest'});}});
  },110);
  ui.style('bin-subclips',`
.bin-subclips{margin:6px 9px;display:grid;gap:5px;min-width:0}.bin-subclips[hidden]{display:none}
.bin-subclips h3{margin:0;font-size:11px}
.bin-subclips input{width:100%;height:26px;padding:3px 6px;background:#181a23;color:var(--text);border:1px solid #4a445d;border-radius:6px;font-size:11px}
.bin-subclips p{margin:0;font-size:11px;color:var(--muted)}
.bin-subclip-scroll{overflow:auto;max-height:246px}
.bin-subclip{display:grid;gap:3px;padding:4px 6px;border:1px solid #343742;border-radius:6px;background:#1d1f27}
.bin-subclip-top{display:flex;align-items:center;gap:4px;min-width:0}
.bin-subclip-name{flex:1;min-width:0;border:0;background:none;padding:0 2px;text-align:start;font-weight:640;white-space:nowrap!important;overflow:hidden;text-overflow:ellipsis}
.bin-subclip-top button:not(.bin-subclip-name){flex:none;min-height:20px;padding:0 6px;font-size:10px}
.bin-subclip-detail{flex:1;min-width:0;font-size:10px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.bin-subclips :focus-visible{outline:2px solid var(--accent);outline-offset:-2px}
`);
})();
