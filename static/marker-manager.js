// Marker manager: categories with colour and symbol, memos, ranges, markers that move with ripple
// edits, markers that belong to a source, and one search over markers, notes and captions.
(() => {
  'use strict';
  const MAX_MARKERS=100,MAX_PER_SOURCE=100,MAX_CATEGORIES=24,MAX_NOTE=500,MAX_SECONDS=1800;
  const SYMBOLS=Object.freeze({circle:['●','원','Circle'],triangle:['▲','세모','Triangle'],square:['■','네모','Square'],diamond:['◆','마름모','Diamond'],
    star:['★','별','Star'],check:['✓','체크','Check'],alert:['!','느낌표','Exclamation'],question:['?','물음표','Question']});
  const BUILT_IN=Object.freeze([
    {id:'general',ko:'일반',en:'General',color:'#ffba57',symbol:'circle'},{id:'review',ko:'검토',en:'Review',color:'#ff8a80',symbol:'alert'},
    {id:'todo',ko:'할 일',en:'To do',color:'#8ab4ff',symbol:'square'},{id:'good',ko:'좋은 컷',en:'Good take',color:'#77deb5',symbol:'star'}]);
  // The project's own categories, or the built-in ones named in the current language.
  const categories=(project,en=false)=>Array.isArray(project.markerCategories)&&project.markerCategories.length?project.markerCategories
    :BUILT_IN.map(({id,color,symbol,...names})=>({id,name:en?names.en:names.ko,color,symbol}));
  const categoryOf=(list,marker)=>list.find(c=>c.id===marker.category)??list[0];
  const frames=(seconds,fps)=>Math.round(seconds*fps);
  function parseTimecode(value,fps){
    const m=/^(\d{1,3}):([0-5]?\d):(\d{1,2})$/.exec(String(value).trim());
    if(!m||Number(m[3])>=fps)return null;
    return (Number(m[1])*60+Number(m[2]))*fps+Number(m[3]);
  }
  // A ripple edit inserts (`delta` > 0) at frame `at`, or removes the `-delta` frames that end at `at`.
  // Only markers set to move take part; the others keep their time.
  function shift(markers,{at,delta},fps,limit=MAX_SECONDS*fps){
    const move=f=>Math.min(limit,delta>0?(f>=at?f+delta:f):f>=at?f+delta:Math.min(f,Math.max(0,at+delta)));
    return markers.map(m=>{
      if(m.ripple!==true)return m;
      const start=frames(m.time,fps),end=m.end===undefined?null:frames(m.end,fps);
      const next={...m,time:move(start)/fps};
      if(end!==null){
        // The end is a boundary: material inserted exactly there stays outside the range.
        const stop=delta>0&&end===at?end:move(end);
        if(stop>frames(next.time,fps))next.end=stop/fps;else delete next.end;
      }
      return next.time===m.time&&next.end===m.end?m:next;
    });
  }
  // Recognises a finished ripple trim: one clip changed length and every moved clip followed it.
  function rippleOf(before,after,fps){
    const old=new Map(before.clips.map(c=>[c.id,c]));let trimmed=null;const moved=[];
    if(before.clips.length!==after.clips.length)return null;
    for(const c of after.clips){
      const o=old.get(c.id);if(!o)return null;
      const d=frames(c.duration,fps)-frames(o.duration,fps),m=frames(c.start,fps)-frames(o.start,fps);
      if(d){
        if(trimmed||m)return null;
        const start=frames(o.start,fps),end=start+frames(o.duration,fps),head=frames(c.sourceIn??0,fps)!==frames(o.sourceIn??0,fps);
        trimmed={end,delta:d,at:head?(d<0?start-d:start):end};
      }else if(m)moved.push([frames(o.start,fps),m]);
    }
    return trimmed&&moved.length&&moved.every(([at,m])=>m===trimmed.delta&&at>=trimmed.end)?{at:trimmed.at,delta:trimmed.delta}:null;
  }
  // Where a source marker is seen inside a clip, in frames from the clip's start: {from,to}, or null.
  // `sourceAt(k)` is the source frame shown at clip frame k and must only rise or only fall.
  function onClip(marker,clip,fps,sourceAt){
    const length=frames(clip.duration,fps),start=frames(marker.time,fps),end=marker.end===undefined?start+1:frames(marker.end,fps);
    if(length<1)return null;
    const first=sourceAt(0),last=sourceAt(length-1);
    if(first===last&&length>1)return start<=first&&first<end?{from:0,to:length}:null;
    const back=first>last,at=back?k=>sourceAt(length-1-k):sourceAt,rate=Math.max(1,Math.ceil((clip.ratePercent??100)/100));
    if(start>=at(length-1)+rate||end<=at(0))return null;
    const reach=frame=>{let a=0,b=length;while(a<b){const m=(a+b)>>1;if(at(m)>=frame)b=m;else a=m+1;}return a;};
    // A frame skipped by a faster speed is covered by the clip frame before it.
    let from=reach(start);if(from===length||from&&at(from)!==start)from--;
    const to=Math.max(from+1,reach(end));
    return back?{from:length-to,to:length-from}:{from,to};
  }
  const norm=s=>String(s??'').normalize('NFC').toLocaleLowerCase();
  // Rows of the list: timeline markers, every place a source marker is seen, notes and captions.
  function search(project,{query='',category='',kinds=null}={},{en=false,sourceAt,links=()=>[]}={}){
    const fps=project.fps,list=categories(project,en),words=norm(query).split(/\s+/).filter(Boolean),rows=[];
    const add=row=>{
      if(kinds&&!kinds.includes(row.kind)||category&&row.category?.id!==category)return;
      const text=norm([row.title,row.note,row.category?.name,row.place].join(' '));
      if(words.every(w=>text.includes(w)))rows.push(row);
    };
    for(const m of project.markers??[])add({kind:'marker',id:m.id,marker:m,title:m.name,note:m.note??'',category:categoryOf(list,m),frame:frames(m.time,fps),end:m.end===undefined?null:frames(m.end,fps)});
    const tracks=new Map(project.tracks.map(t=>[t.id,t.name]));
    for(const [assetId,markers] of Object.entries(project.sourceMarkers??{})){
      const asset=project.assets.find(a=>a.id===assetId);if(!asset)continue;
      const clips=project.clips.filter(c=>c.assetId===assetId).sort((a,b)=>a.start-b.start);
      for(const m of markers){
        const base={kind:'source',id:m.id,marker:m,assetId,title:m.name,note:m.note??'',category:categoryOf(list,m),source:frames(m.time,fps),sourceEnd:m.end===undefined?null:frames(m.end,fps),asset:asset.name};
        const seen=clips.map((clip,i)=>({clip,i,at:onClip(m,clip,fps,k=>sourceAt(clip,k))})).filter(x=>x.at);
        if(!seen.length)add({...base,frame:null,end:null,place:base.asset});
        for(const {clip,i,at} of seen){
          const start=frames(clip.start,fps);
          add({...base,clipId:clip.id,instance:i+1,instances:clips.length,track:tracks.get(clip.trackId)??'',place:base.asset+' '+(tracks.get(clip.trackId)??''),
            frame:start+at.from,end:m.end===undefined?null:start+at.to});
        }
      }
    }
    for(const n of project.projectNotes??[]){
      add({kind:'note',id:n.id,title:n.text.split('\n',1)[0],note:n.text,frame:n.frame,end:null});
      // Every other time written in the note is a place of its own.
      for(const l of links(n.text,fps))if(l.frame!==n.frame)add({kind:'note',id:n.id+':'+l.index,title:l.words||n.text.split('\n',1)[0],note:n.text,frame:l.frame,end:null});
    }
    const captionTracks=new Set(project.tracks.filter(t=>t.role==='caption').map(t=>t.id));
    for(const c of project.clips)if(captionTracks.has(c.trackId)&&c.kind==='text')add({kind:'caption',id:c.id,title:c.text??'',note:'',place:tracks.get(c.trackId)??'',frame:frames(c.start,fps),end:frames(c.start,fps)+frames(c.duration,fps)});
    return rows.sort((a,b)=>(a.frame??Infinity)-(b.frame??Infinity)||a.kind.localeCompare(b.kind)||a.id.localeCompare(b.id));
  }
  // Plain text as the server accepts it: other kinds of space become a normal space or a line break.
  const clean=value=>String(value??'').replace(/\r\n?|[\p{Zl}\p{Zp}]/gu,'\n').replace(/\t|(?! )\p{Zs}/gu,' ');
  const line=value=>clean(value).replace(/\n/g,' ').replace(/^[ .]+|[ .]+$/g,'');
  // Checks the edit form and returns the stored marker, or a [Korean, English] reason.
  function build({name,start,end,category,note,ripple},{fps,limit,known}){
    const title=line(name),memo=clean(note).trim();
    if(!title||Array.from(title).length>80||/[\p{Cc}\p{Cs}/\\:]/u.test(title))return {error:['이름은 80자까지, / \\ : 없이 입력하세요.','Use up to 80 characters without / \\ : in the name.']};
    if(Array.from(memo).length>MAX_NOTE||/(?!\n)[\p{Cc}\p{Cs}]/u.test(memo))return {error:['메모는 500자까지 입력하세요.','Use up to 500 characters in the memo.']};
    if(!Number.isInteger(start)||start<0||start>limit)return {error:['시작 시간을 확인하세요. 분:초:프레임으로 입력해요.','Check the start time. Use minutes:seconds:frames.']};
    if(end!==null&&(!Number.isInteger(end)||end<=start||end>limit))return {error:['끝 시간은 시작보다 뒤여야 해요.','The end has to be after the start.']};
    return {marker:{name:title,time:start/fps,...(end===null?{}:{end:end/fps}),...(known.includes(category)&&category!==known[0]?{category}:{}),...(memo?{note:memo}:{}),...(ripple?{ripple:true}:{})}};
  }
  const api=Object.freeze({SYMBOLS,BUILT_IN,categories,categoryOf,parseTimecode,line,shift,rippleOf,onClip,search,build});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  const F=window.CutStudioFeatures;
  window.CutStudioMarkers=api;
  F.declareRootField('markerCategories');F.declareRootField('sourceMarkers');
  F.register('marker-manager',host=>{
    const {node,button,field,input,select,actions,style,dialog}=F.ui,text=host.text,en=()=>host.locale()==='en-US';
    style('marker-manager',`
.tl-marker-pin.has-category{width:15px;height:15px;transform:translateX(-7px);border:0;background:transparent;color:var(--marker-color);font:700 12px/15px var(--mono);text-shadow:0 0 2px #000,0 0 2px #000}
.tl-marker-pin.has-category:hover{background:#0008}
.tl-marker-range{position:absolute;bottom:0;height:4px;background:var(--marker-color);opacity:.75;pointer-events:none;z-index:1}
.tl-source-marker{position:absolute;top:0;z-index:2;height:12px;color:var(--marker-color);font:700 10px/12px var(--mono);text-shadow:0 0 2px #000,0 0 2px #000;}
.tl-source-range{position:absolute;top:0;height:3px;background:var(--marker-color);opacity:.8;pointer-events:none;z-index:1}
#marker-manager .marker-form{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:9px}
#marker-manager .marker-form .is-wide{grid-column:1/-1}
#marker-manager li{flex-wrap:wrap}
#marker-manager li fieldset{flex-basis:100%}
#marker-manager .marker-symbol{color:var(--marker-color);font-weight:700;width:1.3em;text-align:center}
#marker-manager .marker-time{font:12px var(--mono)}
#marker-manager input[type=color]{width:46px;height:30px;padding:2px}
#marker-manager .marker-kinds{display:flex;flex-wrap:wrap;gap:12px}
#marker-manager summary{cursor:pointer}`);
    const fps=()=>host.project.fps;
    const sourceAt=(clip,k)=>Math.floor(window.CutStudioRetime.time(clip,clip.start+k/fps(),fps())*fps()+1e-6);
    const symbol=c=>SYMBOLS[c.symbol]?.[0]??'●';
    const timecode=f=>host.timecode(f/fps());
    const span=(from,to)=>timecode(from)+(to===null||to===undefined?'':'–'+timecode(to));

    // -- Timeline -----------------------------------------------------------
    F.on('ruler',({line,zoom,overview})=>{
      const list=categories(host.project,en());
      for(const m of host.project.markers??[]){
        const c=categoryOf(list,m);
        if(m.end!==undefined){
          const bar=node('span','tl-marker-range');bar.style.left=m.time*zoom+'px';bar.style.width=Math.max(1,(m.end-m.time)*zoom)+'px';bar.style.setProperty('--marker-color',c.color);bar.setAttribute('aria-hidden','true');line.append(bar);
        }
        const pin=overview?null:line.querySelector(`.tl-marker-pin[data-marker-id="${m.id}"]`);if(!pin)continue;
        pin.classList.add('has-category');pin.style.setProperty('--marker-color',c.color);pin.textContent=symbol(c);
        pin.title=[m.name,c.name,span(Math.round(m.time*fps()),m.end===undefined?null:Math.round(m.end*fps())),m.note].filter(Boolean).join(' · ');
        pin.setAttribute('aria-label',pin.title);
      }
    });
    F.on('clipNode',({node:root,clip})=>{
      const markers=host.project.sourceMarkers?.[clip.assetId];if(!markers?.length)return;
      const list=categories(host.project,en()),names=[];
      for(const m of markers){
        const at=onClip(m,clip,fps(),k=>sourceAt(clip,k));if(!at)continue;
        const c=categoryOf(list,m),left=at.from/fps()*host.zoom+'px';
        if(m.end!==undefined){const bar=node('span','tl-source-range');bar.style.left=left;bar.style.width=(at.to-at.from)/fps()*host.zoom+'px';bar.style.setProperty('--marker-color',c.color);root.append(bar);}
        const mark=node('span','tl-source-marker',symbol(c));mark.style.left=left;mark.style.setProperty('--marker-color',c.color);mark.setAttribute('aria-hidden','true');
        mark.title=[text('원본 마커','Source marker'),m.name,c.name,m.note].filter(Boolean).join(' · ');root.append(mark);names.push(m.name);
      }
      if(names.length)root.setAttribute('aria-label',root.getAttribute('aria-label')+' · '+text('원본 마커 ','source markers ')+names.join(', '));
    });

    // -- Ripple edits -------------------------------------------------------
    // `ripple` is emitted inside the edit, so the markers move in the same undo step.
    function follow(edit){
      const markers=host.project.markers;
      if(markers?.some(m=>m.ripple))host.project.markers=shift(markers,edit,fps());
    }
    let last=null;
    F.on('ripple',edit=>{if(Number.isInteger(edit?.at)&&Number.isInteger(edit.delta)&&edit.delta)follow(edit);});
    F.on('history',({past})=>{
      const entry=past.at(-1);
      if(entry===last)return;
      last=entry;
      // A ripple trim by dragging is already on the timeline when it enters the history.
      // Redoing it brings the moved markers along, so markers that already differ are left alone.
      if(!entry||host.future.length||!document.getElementById('ripple-trim')?.checked||!host.project.markers?.some(m=>m.ripple)||
        JSON.stringify(entry.project.markers)!==JSON.stringify(host.project.markers))return;
      const edit=rippleOf(entry.project,host.project,fps());if(edit)follow(edit);
    });

    // -- Dialog -------------------------------------------------------------
    const KINDS={marker:['타임라인 마커','Timeline markers'],source:['원본 마커','Source markers'],note:['노트','Notes'],caption:['자막','Captions']};
    const ONE={marker:['타임라인 마커','Timeline marker'],source:['원본 마커','Source marker'],note:['노트','Note'],caption:['자막','Caption']};
    let view={query:'',category:'',kinds:Object.keys(KINDS)},editing=null,results=null;
    const newId=()=>host.uid();
    // Redraws the dialog and keeps the keyboard focus at the same place in it.
    function redraw(){
      const controls=()=>[...manager.body.querySelectorAll('button,input,select,textarea,summary')],at=controls().indexOf(document.activeElement);
      manager.refresh();const all=controls();
      if(at>=0)all[Math.min(at,all.length-1)]?.focus();
    }
    const keyOf=row=>row.kind+':'+(row.assetId??'')+':'+row.id;
    function form(values,{source=false}={}){
      const list=categories(host.project,en()),box=node('div','marker-form');
      const name=input('text',values.name??'',{maxLength:80}),kind=select(list.map(c=>[c.id,symbol(c)+' '+c.name]),values.category??list[0].id);
      const start=input('text',timecode(values.start??0),{maxLength:9,spellcheck:false}),end=input('text',values.end===null||values.end===undefined?'':timecode(values.end),{maxLength:9,spellcheck:false,placeholder:text('비우면 한 지점','Empty for a point')});
      const memo=node('textarea');memo.rows=2;memo.maxLength=MAX_NOTE;memo.value=values.note??'';
      const ripple=input('checkbox',values.ripple===true),memoField=field(text('메모','Memo'),memo);memoField.className='is-wide';
      box.append(field(text('이름','Name'),name),field(text('분류','Category'),kind),field(source?text('원본 시작 (분:초:프레임)','Source start (min:sec:frame)'):text('시작 (분:초:프레임)','Start (min:sec:frame)'),start),
        field(source?text('원본 끝','Source end'):text('구간 끝','Range end'),end),memoField);
      if(!source)box.append(field(text('리플 편집과 함께 이동','Move with ripple edits'),ripple,{inline:true}));
      return {box,name,read(limit){
        const at=parseTimecode(start.value,fps()),stop=end.value.trim()?parseTimecode(end.value,fps()):null;
        return build({name:name.value,start:at,end:end.value.trim()&&stop===null?NaN:stop,category:kind.value,note:memo.value,ripple:!source&&ripple.checked},{fps:fps(),limit,known:list.map(c=>c.id)});
      }};
    }
    const sourceLimit=id=>{const a=host.project.assets.find(x=>x.id===id);return a&&a.type!=='image'?host.availableFrames(a):MAX_SECONDS*fps();};
    function putSource(assetId,change){
      const all={...host.project.sourceMarkers},rows=change([...(all[assetId]??[])]);
      if(rows.length)all[assetId]=rows;else delete all[assetId];
      if(Object.keys(all).length)host.project.sourceMarkers=all;else delete host.project.sourceMarkers;
    }
    function apply(row,result){
      if(result.error){manager.say(text(...result.error),true);return;}
      const {id}=row,marker={id,...result.marker};
      if(JSON.stringify(row.marker)===JSON.stringify(marker)){editing=null;redraw();return;}
      if(row.kind==='source')host.mutate(()=>putSource(row.assetId,rows=>rows.map(m=>m.id===id?marker:m)),['원본 마커 편집','Edit source marker']);
      else host.mutate(()=>{host.project.markers=host.project.markers.map(m=>m.id===id?marker:m);},['마커 편집','Edit marker']);
      editing=null;redraw();manager.say(text('마커를 바꿨어요.','Marker changed.'));
    }
    function remove(row){
      if(row.kind==='source')host.mutate(()=>putSource(row.assetId,rows=>rows.filter(m=>m.id!==row.id)),['원본 마커 삭제','Delete source marker']);
      else host.mutate(()=>{host.project.markers=host.project.markers.filter(m=>m.id!==row.id);},['마커 삭제','Delete marker']);
      editing=null;redraw();manager.say(text('마커를 삭제했어요. 실행 취소로 되돌릴 수 있어요.','Marker deleted. Undo brings it back.'));
    }
    function jump(row){
      host.stop();if(row.clipId)host.select(row.clipId);
      host.setTime(row.frame/fps());manager.say(text(`${timecode(row.frame)} 위치로 이동했어요.`,`Moved to ${timecode(row.frame)}.`));
    }
    // The source frame under the playhead inside the selected clip.
    function underPlayhead(){
      const clip=host.project.clips.find(c=>c.id===host.selected),asset=clip&&host.sourceOf(clip);if(!asset)return null;
      const k=host.frameCount(host.playhead)-host.frameCount(clip.start);
      return k<0||k>=host.frameCount(clip.duration)?null:{asset,frame:asset.type==='image'?0:sourceAt(clip,k)};
    }
    function drawResults(){
      if(!results?.isConnected)return;
      const rows=search(host.project,view,{en:en(),sourceAt,links:window.CutStudioProjectNotes?.links}),items=rows.slice(0,300).map(row=>{
        const item=node('li'),grow=node('div','grow'),mark=node('span','marker-symbol',row.category?symbol(row.category):row.kind==='note'?'✎':'“'),open=editing===keyOf(row)+':'+(row.clipId??'');
        if(row.category){mark.style.setProperty('--marker-color',row.category.color);mark.title=row.category.name;}
        grow.append(node('strong',null,row.title||text('(이름 없음)','(no name)')),node('div','marker-time',row.frame===null?text('타임라인에 보이지 않음','Not visible on the timeline'):span(row.frame,row.end)),
          node('div',null,[text(...ONE[row.kind]),row.category?.name,row.kind==='source'?row.asset+' '+span(row.source,row.sourceEnd)+(row.clipId?' · '+text(`사용 위치 ${row.instance}/${row.instances} · ${row.track}`,`use ${row.instance} of ${row.instances} · ${row.track}`):''):row.kind==='caption'?row.place:'',
            row.marker?.ripple?text('리플 이동','Moves with ripple'):row.kind==='marker'?text('고정','Pinned'):''].filter(Boolean).join(' · ')));
        if(row.note&&row.kind!=='note')grow.append(node('div',null,row.note));
        const go=button(text('이동','Go'),()=>jump(row),{disabled:row.frame===null});go.setAttribute('aria-label',text('이동: ','Go to ')+row.title);item.append(mark,grow,go);
        if(row.marker){
          const edit=button(open?text('접기','Close'):text('편집','Edit'),()=>{editing=open?null:keyOf(row)+':'+(row.clipId??'');drawResults();results.querySelector('fieldset input')?.focus();});
          edit.setAttribute('aria-expanded',String(open));edit.setAttribute('aria-label',(open?text('접기: ','Close '):text('편집: ','Edit '))+row.title);item.append(edit);
        }
        if(open&&row.marker){
          const source=row.kind==='source',f=form({...row.marker,category:row.category.id,start:source?row.source:row.frame,end:source?row.sourceEnd:row.end},{source}),box=node('fieldset');
          box.append(node('legend',null,source?text('원본 마커 편집: 같은 원본을 쓰는 모든 클립에 적용돼요','Edit source marker: applies to every clip of this source'):text('마커 편집','Edit marker')),f.box,
            actions(button(text('삭제','Delete'),()=>remove(row),{danger:true}),button(text('적용','Apply'),()=>apply(row,f.read(source?sourceLimit(row.assetId):MAX_SECONDS*fps())),{primary:true})));
          item.append(box);
        }
        return item;
      });
      if(!items.length)items.push(node('li',null,text('조건에 맞는 항목이 없어요.','Nothing matches.')));
      if(rows.length>300)items.push(node('li',null,text(`처음 300개만 보여요. 전체 ${rows.length}개`,`Showing the first 300 of ${rows.length}`)));
      results.replaceChildren(...items);
    }
    function categoryEditor(){
      const box=node('details'),list=node('ul');box.append(node('summary',null,text('분류 이름·색·기호','Category names, colours and symbols')),list);
      const save=(rows,name)=>{host.mutate(()=>{host.project.markerCategories=rows;},name);redraw();document.querySelector('#marker-manager details').open=true;};
      const current=categories(host.project,en()).map(({id,name,color,symbol:s})=>({id,name,color,symbol:s}));
      for(const [i,c] of current.entries()){
        const item=node('li'),name=input('text',c.name,{maxLength:40}),color=input('color',c.color),mark=select(Object.entries(SYMBOLS).map(([k,v])=>[k,v[0]+' '+text(v[1],v[2])]),c.symbol);
        name.setAttribute('aria-label',text('분류 이름','Category name'));color.setAttribute('aria-label',c.name+' '+text('색','colour'));mark.setAttribute('aria-label',c.name+' '+text('기호','symbol'));
        const change=patch=>save(current.map((x,n)=>n===i?{...x,...patch}:x),['마커 분류 변경','Change marker category']);
        name.addEventListener('change',()=>{const v=line(name.value);if(v&&!/\p{C}/u.test(v))change({name:v});else name.value=c.name;});
        color.addEventListener('change',()=>change({color:color.value.toLowerCase()}));mark.addEventListener('change',()=>change({symbol:mark.value}));
        const used=(host.project.markers??[]).some(m=>m.category===c.id)||Object.values(host.project.sourceMarkers??{}).some(rows=>rows.some(m=>m.category===c.id));
        const gone=button(text('삭제','Delete'),()=>save(current.filter((_,n)=>n!==i),['마커 분류 삭제','Delete marker category']),{danger:true,disabled:i===0||used});
        gone.title=i===0?text('첫 분류는 기본값이라 지울 수 없어요.','The first category is the default and stays.'):used?text('이 분류를 쓰는 마커가 있어요.','Markers use this category.'):'';
        item.append(name,color,mark,gone);list.append(item);
      }
      box.append(actions(button(text('분류 추가','Add category'),()=>save([...current,{id:'c'+newId().replaceAll('-','').slice(0,12),name:text('새 분류','New category'),color:'#d7a6ff',symbol:'diamond'}],['마커 분류 추가','Add marker category']),{disabled:current.length>=MAX_CATEGORIES})));
      return box;
    }
    const manager=dialog({id:'marker-manager',ko:'마커·노트 찾기',en:'Markers and notes',wide:true,onClose(){if(!manager.isOpen)editing=null;},build(body){
      const project=host.project,list=categories(project,en()),at=host.frameCount(host.playhead),range=project.exportRange??{},whole=host.rangeOk();
      const add=node('fieldset'),f=form({start:at,end:null}),here=underPlayhead();
      add.append(node('legend',null,text('마커 추가','Add marker')),f.box);
      const insert=source=>{
        const limit=MAX_SECONDS*fps(),result=f.read(limit);
        if(result.error){manager.say(text(...result.error),true);return;}
        if(!source){
          if((project.markers??[]).length>=MAX_MARKERS){manager.say(text('마커는 100개까지 추가할 수 있어요.','You can add up to 100 markers.'),true);return;}
          host.mutate(()=>{(host.project.markers??=[]).push({id:newId(),...result.marker});},['마커 추가','Add marker']);
        }else{
          // The form holds timeline times; the source marker starts at the source frame under the playhead.
          const {ripple,time,end,...rest}=result.marker,length=end===undefined?null:Math.round((end-time)*fps()),stop=length===null?null:Math.min(sourceLimit(here.asset.id),here.frame+length);
          if((project.sourceMarkers?.[here.asset.id]??[]).length>=MAX_PER_SOURCE){manager.say(text('원본마다 마커는 100개까지 추가할 수 있어요.','You can add up to 100 markers per source.'),true);return;}
          host.mutate(()=>putSource(here.asset.id,rows=>[...rows,{id:newId(),...rest,time:here.frame/fps(),...(stop!==null&&stop>here.frame?{end:stop/fps()}:{})}]),['원본 마커 추가','Add source marker']);
        }
        redraw();manager.say(source?text('원본 마커를 추가했어요. 같은 원본을 쓰는 모든 클립에 보여요.','Source marker added. Every clip of this source shows it.'):text('마커를 추가했어요.','Marker added.'));
        document.querySelector('#marker-manager .marker-form input')?.focus();
      };
      const useRange=button(text('내보내기 구간 가져오기','Use export range'),()=>{
        const [start,end]=add.querySelectorAll('.marker-form input[type=text]:not([maxlength="80"])');
        start.value=timecode(host.frameCount(range.in));end.value=timecode(host.frameCount(range.out));
      },{disabled:!whole});
      const toSource=button(here?text(`원본 마커로 추가 (${timecode(here.frame)})`,`Add to source (${timecode(here.frame)})`):text('원본 마커로 추가','Add to source'),()=>insert(true),{disabled:!here});
      toSource.title=here?here.asset.name:text('클립을 고르고 재생 위치를 클립 안에 놓으세요.','Select a clip and place the playhead inside it.');
      add.append(actions(useRange,toSource,button(text('타임라인 마커 추가','Add timeline marker'),()=>insert(false),{primary:true})));
      const find=node('fieldset'),query=input('search',view.query,{maxLength:80}),kind=select([['',text('모든 분류','All categories')],...list.map(c=>[c.id,symbol(c)+' '+c.name])],list.some(c=>c.id===view.category)?view.category:'');
      view.category=kind.value;
      query.addEventListener('input',()=>{view.query=query.value;drawResults();});kind.addEventListener('change',()=>{view.category=kind.value;drawResults();});
      const kinds=node('div','marker-kinds');
      for(const [id,names] of Object.entries(KINDS)){
        const box=input('checkbox',view.kinds.includes(id));box.addEventListener('change',()=>{view.kinds=Object.keys(KINDS).filter(k=>k===id?box.checked:view.kinds.includes(k));drawResults();});
        kinds.append(field(text(...names),box,{inline:true}));
      }
      find.append(node('legend',null,text('찾기','Find')),field(text('이름, 메모, 노트, 자막 검색','Search names, memos, notes and captions'),query),field(text('분류로 거르기','Filter by category'),kind),kinds);
      results=node('ul');results.setAttribute('aria-label',text('찾은 항목','Results'));
      body.append(add,find,results,categoryEditor());drawResults();
    }});
    F.on('loaded',()=>{editing=null;view={query:'',category:'',kinds:Object.keys(KINDS)};last=null;if(manager.isOpen)redraw();});
    const open=button('',()=>manager.open());open.id='marker-manager-open';open.setAttribute('aria-haspopup','dialog');
    document.getElementById('project-notes-open')?.after(open);
    const label=()=>{open.textContent=text('마커·노트 찾기','Markers and notes');};
    F.ui.onLanguage(label);label();
    F.command({id:'timeline.markers',ko:'마커·노트 찾기와 편집',en:'Find and edit markers and notes',group:'timeline',keywords:'marker category note search 마커 분류 메모 원본 검색 구간',run:()=>manager.open()});
  });
})();
