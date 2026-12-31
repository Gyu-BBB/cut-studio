// Native Kdenlive project files: an export dialog that lists every change before saving, and
// an import dialog that connects media and opens each sequence as a new project.
(() => {
  'use strict';
  const MAX_FILE=8*1024*1024,MAX_SEQUENCES=24;
  const fileName=(text,end)=>(String(text??'').replace(/[\\/:*?"<>|\u0000-\u001f]/g,'_').replace(/^[ .]+|[ .]+$/g,'').slice(0,80)||'cut-studio')+end;
  // The words carry the meaning; colour only repeats it.
  const HOW=Object.freeze({
    path:['같은 위치의 파일이에요','Same file location'],
    content:['내용이 같은 파일이에요','Same file content'],
    name:['이름과 길이가 같아요. 맞는지 확인하세요','Same name and length. Please check'],
    chosen:['직접 고른 파일이에요','Chosen by you'],
    none:['연결할 파일을 고르세요','Choose a file to connect']
  });
  const howOf=source=>HOW[source.assetId?source.how??'chosen':'none'];
  function lossText(row,english){
    const kind=english?(row.changed?'Changes':'Left out'):(row.changed?'바뀜':'빠짐');
    const names=row.names?.length?' — '+row.names.join(', ')+(row.count>row.names.length?english?' and more':' 외':''):'';
    return {kind,text:(english?row.en:row.ko)+(row.count>1?english?' ('+row.count+')':' ('+row.count+'개)':'')+names};
  }
  // English for the refusals of kdenlive_*.py; $1… are the parts that vary.
  const SERVER_TEXT=Object.freeze([
    [/^DTD, /,'Files with a DTD, entities or processing instructions are not opened.'],
    [/^Kdenlive 파일이 너무/,'The Kdenlive file is too large or too complex.'],
    [/^XML을 읽을/,'The XML cannot be read. Check whether the file is damaged.'],
    [/^Kdenlive 파일의 시간/,'A time value in the Kdenlive file cannot be read.'],
    [/^Kdenlive 키프레임을/,'Keyframes in the Kdenlive file cannot be read.'],
    [/^Kdenlive 변형 효과의/,'A Transform effect in the Kdenlive file cannot be read.'],
    [/^제목 문서를/,'A title in the file cannot be read.'],
    [/^빠지거나 바뀌는 항목을/,'Check the list of changes and try again. The list may be different now.'],
    [/^잘못된 프로젝트 ID/,'The project ID is not valid.'],
    [/^함께 넣을 프로젝트를/,'A project to add was not found.'],
    [/^한 파일에는 시퀀스를 (\d+)/,'One file can hold up to $1 sequences.'],
    [/^현재 프로젝트는 이미/,'The current project is already included.'],
    [/^‘(.*)’은 화면 크기나/,'‘$1’ has another size or frame rate and cannot go into the same Kdenlive file.'],
    [/^가져올 시퀀스를 다시/,'Choose the sequences to import again.'],
    [/^‘(.*)’에 종류가 다른/,'‘$1’ is connected to another kind of media.'],
    [/^연결하지 않은 미디어가 있어요: (.*)/,'Some media is not connected: $1'],
    [/^‘(.*)’의 (.*)초 클립을 그대로 옮길 수 없어요 \((.*)\)/,'The clip at $2 s in ‘$1’ cannot be carried over exactly ($3).'],
    [/^요청 형식이/,'The request is not valid.'],
    [/^미디어 연결 정보가/,'The media connections are not valid.'],
    [/^Kdenlive 프로젝트 파일이 아니에요/,'This is not a Kdenlive project. Choose a .kdenlive file.'],
    [/^Kdenlive 파일 안의 연결이/,'References inside the Kdenlive file are broken. Save it again in Kdenlive and retry.'],
    [/^이 파일에는 타임라인이/,'This file has no timeline.'],
    [/^이 파일의 프레임 속도 (.*)fps는/,'$1 fps is not supported. Change the project to 24, 25, 30, 50 or 60 fps in Kdenlive and save it.'],
    [/^이 파일의 화면 크기 (.*)는 지원/,'A size of $1 is not supported. Change the project to an HD, QHD, 4K or square profile in Kdenlive and save it.'],
    [/^비월 주사나/,'Profiles with interlacing or non-square pixels are not supported.'],
    [/^같은 트랙에서 완전히/,'Clips on one track overlap completely, so the file cannot be read.'],
    [/^클립이 너무 많은/,'The file has too many clips.'],
    [/^길이가 0인/,'The file has a clip without length and cannot be read.'],
    [/^30분보다 긴/,'Timelines longer than 30 minutes cannot be imported.'],
    [/^미디어가 (\d+)개를/,'Files with more than $1 media items cannot be opened.'],
    [/^‘(.*)’에는 (트랙|클립)이 (\d+)개 있어요\. (\d+)/,(_,name,kind,count,most)=>`‘${name}’ has ${count} ${kind==='트랙'?'tracks':'clips'}. Up to ${most} can be imported.`],
    [/^‘(.*)’의 소리를 쓰는/,'A clip uses the sound of ‘$1’, but the connected file has no audio.'],
    [/^‘(.*)’에는 영상이나/,'‘$1’ needs a video or an image, but an audio file is connected.'],
    [/^‘(.*)’에 연결한 파일이 .* (\d+)프레임 짧아요/,'The file connected to ‘$1’ is $2 frames shorter than the timeline needs. Connect the same file as the original.'],
    [/^‘(.*)’ 트랙의 (.*)초에 전환 없이/,'Clips overlap without a transition at $2 s on track ‘$1’. Add a transition or move a clip, then export.'],
    [/^내보낼 클립이 없어요/,'There is nothing to export. Put clips on the timeline first.'],
    [/^중첩한 시퀀스 ‘(.*)’가 (.*)초 클립보다/,'The nested sequence ‘$1’ is shorter than its clip at $2 s. Shorten or remove the clip, then export.']
  ]);
  function serverText(message,english,otherwise=text=>text){
    if(!english)return message;
    const row=SERVER_TEXT.find(([pattern])=>pattern.test(message));
    return row?message.replace(new RegExp(row[0].source+'.*$','s'),row[1]):otherwise(message);
  }
  // Library rows that can stand for a source: stills for stills, moving picture or sound otherwise.
  const choices=(source,library)=>library.filter(a=>source.kind==='image'?a.type==='image':a.type!=='image');
  const blocked=({busy,missing=[],losses=[],accepted,sequences=1})=>!!busy||missing.length>0||sequences<1||(losses.length>0&&!accepted);
  const api=Object.freeze({MAX_FILE,HOW,fileName,howOf,lossText,serverText,choices,blocked});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}

  const F=window.CutStudioFeatures;
  F.register('kdenlive-exchange',host=>{
    const {node,button,field,input,select,actions}=F.ui,text=host.text,english=()=>host.locale()==='en-US';
    F.ui.style('kdenlive-exchange',`
.kdenlive-losses li{align-items:flex-start}
.kdenlive-losses b{flex:none;min-width:4.2em;padding:1px 7px;border:1px solid #6b6780;border-radius:20px;text-align:center;font-size:11px;font-weight:600}
.kdenlive-losses b[data-kind=dropped]{border-color:#c9736b;color:#ffc9c2}
.kdenlive-sources li{flex-wrap:wrap}
.kdenlive-sources select{flex:0 1 320px}
.kdenlive-sources small{display:block;color:var(--muted)}
.kdenlive-sources [data-state=none] small{color:#ffbcae}`);
    const paragraph=words=>node('p',null,words);
    const errorText=e=>serverText(e.message,english(),window.CutStudioLocale?.error);
    // Rebuilding a dialog must not lose the keyboard position.
    function redraw(dialog){
      const at=document.activeElement,key=dialog.body.contains(at)?at.dataset.key:null;
      dialog.refresh();
      if(key)[...dialog.body.querySelectorAll('[data-key]')].find(n=>n.dataset.key===key)?.focus();
    }
    const keyed=(control,key)=>{control.dataset.key=key;return control;};
    function report(losses,accepted,onAccept){
      const box=node('fieldset'),list=node('ul','kdenlive-losses');
      box.append(node('legend',null,losses.length?text('그대로 옮길 수 없는 항목','Items that cannot be carried over as they are'):text('검사 결과','Check result')));
      if(!losses.length){box.append(paragraph(text('빠지거나 바뀌는 항목이 없어요.','Nothing is left out or changed.')));return box;}
      for(const row of losses){
        const li=node('li'),shown=lossText(row,english()),kind=node('b',null,shown.kind);kind.dataset.kind=row.changed?'changed':'dropped';
        li.append(kind,node('span','grow',shown.text));list.append(li);
      }
      const check=keyed(input('checkbox',accepted),'accept');check.addEventListener('change',()=>onAccept(check.checked));
      box.append(list,field(text('위 내용을 확인했고, 이대로 진행할게요','I have read this list and want to continue'),check,{inline:true}));
      return box;
    }
    function download(name,content,type){
      const url=URL.createObjectURL(new Blob([content],{type:type+';charset=utf-8'})),link=node('a');
      link.href=url;link.download=name;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),5000);
    }

    // -- Export --------------------------------------------------------------
    const out={others:[],saved:[],plan:null,accepted:false,busy:false,turn:0};
    async function check(){
      const turn=++out.turn;out.plan=null;out.accepted=false;out.busy=true;redraw(exporter);
      exporter.say(text('옮길 수 있는지 검사하는 중…','Checking what can be carried over…'));
      try{
        const plan=await host.json('/api/x/kdenlive/plan',{project:host.project,others:out.others});
        if(turn!==out.turn)return;
        out.plan=plan;exporter.say('');
      }catch(e){if(turn===out.turn)exporter.say(errorText(e),true);}
      finally{if(turn===out.turn){out.busy=false;redraw(exporter);}}
    }
    async function store(){
      if(out.busy||!out.plan)return;
      const turn=++out.turn;out.busy=true;redraw(exporter);
      try{
        const result=await host.json('/api/x/kdenlive/export',{project:host.project,others:out.others,accept:out.accepted?out.plan.digest:''});
        if(turn!==out.turn)return;
        download(fileName(result.name,'.kdenlive'),result.xml,'application/x-kdenlive');
        for(const row of result.captions)download(fileName(row.sequence+' '+row.track,'.srt'),row.text,'application/x-subrip');
        exporter.close();
        host.notify(text('Kdenlive 프로젝트를 저장했어요.','Kdenlive project saved.')+(result.captions.length?text(' 자막은 SRT 파일로 따로 저장했어요.',' Captions were saved as SRT files.'):''));
      }catch(e){
        if(turn!==out.turn)return;
        // The timeline may have changed since the check: show the new list instead of the old one.
        const message=errorText(e);await check();if(!exporter.body.isConnected||turn+1!==out.turn)return;exporter.say(message,true);
      }finally{if(turn===out.turn){out.busy=false;redraw(exporter);}}
    }
    const exporter=F.ui.dialog({id:'kdenlive-export',ko:'Kdenlive 프로젝트로 내보내기',en:'Export as a Kdenlive project',onClose(){out.turn++;out.busy=false;},build(body){
      body.append(paragraph(text('지금 타임라인을 Kdenlive에서 이어서 편집할 수 있는 파일로 저장해요. 미디어는 복사하지 않고 이 컴퓨터의 파일 위치를 적어 두니, 다른 컴퓨터에서는 미디어를 다시 연결하세요.',
        'Saves this timeline as a file you can keep editing in Kdenlive. Media is not copied: the file holds the locations on this computer, so reconnect the media on another one.')));
      if(out.saved.length){
        const box=node('fieldset'),list=node('ul');box.append(node('legend',null,text('시퀀스로 함께 넣을 프로젝트 (화면 크기와 프레임 속도가 같아야 해요)','Projects to add as sequences (same size and frame rate)')));
        for(const row of out.saved){
          const li=node('li'),mark=keyed(input('checkbox',out.others.includes(row.id)),'other-'+row.id);
          mark.addEventListener('change',()=>{out.others=mark.checked?[...out.others,row.id]:out.others.filter(id=>id!==row.id);check();});
          li.append(field(row.name,mark,{inline:true}));list.append(li);
        }
        box.append(list);body.append(box);
      }
      if(out.plan){
        const list=node('ul');
        for(const s of out.plan.sequences)list.append(node('li',null,s.name+' · '+text(`트랙 ${s.tracks}개, 클립 ${s.clips}개, 마커 ${s.markers}개`,`${s.tracks} tracks, ${s.clips} clips, ${s.markers} markers`)));
        body.append(list,report(out.plan.losses,out.accepted,value=>{out.accepted=value;save.disabled=!out.plan||blocked({...out,...out.plan,sequences:1});}));
      }
      const save=button(text('파일 저장','Save file'),store,{primary:true,disabled:!out.plan||blocked({...out,...out.plan,sequences:1})});
      body.append(actions(keyed(button(text('다시 검사','Check again'),check),'check'),keyed(save,'save')));
    }});
    async function openExport(){
      host.stop();Object.assign(out,{others:[],saved:[],plan:null,accepted:false});exporter.open();
      const current=host.project.id;
      try{out.saved=((await host.api('/api/projects')).projects??[]).filter(p=>p.id!==current);}catch{out.saved=[];}
      if(exporter.isOpen)check();
    }

    // -- Import --------------------------------------------------------------
    const bring={name:'',xml:'',found:null,manual:{},sequences:null,accepted:false,busy:false,locked:false,turn:0};
    async function inspect(){
      const turn=++bring.turn;bring.busy=true;bring.accepted=false;redraw(importer);importer.say(text('파일을 읽는 중…','Reading the file…'));
      try{
        const found=await host.json('/api/x/kdenlive/inspect',{xml:bring.xml,name:bring.name,mapping:bring.manual,...(bring.sequences?{sequences:bring.sequences}:{})});
        if(turn!==bring.turn)return;
        bring.found=found;bring.sequences??=found.sequences.slice(0,MAX_SEQUENCES).map(s=>s.id);importer.say('');
      }catch(e){if(turn===bring.turn){if(!bring.found)bring.xml='';importer.say(errorText(e),true);}}
      finally{if(turn===bring.turn){bring.busy=bring.locked=false;redraw(importer);}}
    }
    async function choose(file){
      if(!file)return;
      if(file.size>MAX_FILE)return importer.say(text('Kdenlive 파일은 8MB까지 열 수 있어요.','Kdenlive files can be up to 8 MB.'),true);
      const turn=++bring.turn,xml=await file.text();
      if(turn!==bring.turn)return;
      Object.assign(bring,{name:file.name,xml,found:null,manual:{},sequences:null});await inspect();
    }
    async function upload(files){
      if(!files.length||bring.busy)return;
      const turn=++bring.turn,failed=[];bring.busy=bring.locked=true;redraw(importer);
      for(const file of files){
        importer.say(text(`‘${file.name}’ 가져오는 중…`,`Importing ‘${file.name}’…`));
        try{await host.api('/api/assets',file,{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(file.name)});}
        catch(e){failed.push(file.name+': '+errorText(e));}
        if(turn!==bring.turn)return;
      }
      await inspect();
      if(failed.length&&importer.isOpen)importer.say(failed.slice(0,3).join(' / '),true);
    }
    async function open(){
      if(bring.busy||!bring.found||!host.safeToChange())return;
      const turn=++bring.turn;bring.busy=bring.locked=true;redraw(importer);importer.say(text('새 프로젝트를 만드는 중…','Creating the new project…'));
      const mapping=Object.fromEntries(bring.found.sources.filter(s=>s.assetId).map(s=>[s.key,s.assetId])),saved=[];
      try{
        const {projects}=await host.json('/api/x/kdenlive/import',{xml:bring.xml,name:bring.name,mapping,sequences:bring.sequences,accept:bring.accepted?bring.found.digest:''});
        for(const project of projects)saved.push((await host.json('/api/save',project)).project);
        if(turn!==bring.turn){host.notify(text('가져온 프로젝트는 ‘열기’ 목록에 있어요.','The imported project is in the Open list.'));return;}
        importer.close();host.loadProject(saved[0]);
        host.notify(saved.length>1?text(`시퀀스 ${saved.length}개를 각각 새 프로젝트로 가져왔어요. 나머지는 ‘열기’ 목록에 있어요.`,`Imported ${saved.length} sequences as new projects. The others are in the Open list.`)
          :text('Kdenlive 프로젝트를 새 프로젝트로 가져왔어요.','Imported the Kdenlive project as a new project.'));
      }catch(e){if(turn===bring.turn)importer.say(errorText(e)+(saved.length?text(` 먼저 저장한 시퀀스 ${saved.length}개는 ‘열기’ 목록에 있어요.`,` The ${saved.length} sequences saved before are in the Open list.`):''),true);}
      finally{if(turn===bring.turn){bring.busy=bring.locked=false;redraw(importer);}}
    }
    function sourceRow(source){
      const li=node('li'),label=node('span','grow',source.name),how=howOf(source);li.dataset.state=source.assetId?'connected':'none';
      if(source.file!==source.name)label.append(' ('+source.file+')');
      label.append(node('small',null,text(...how)));
      const rows=choices(source,bring.found.library).map(a=>[a.id,a.name+(a.type==='image'?'':' · '+host.shortTime(a.duration))]);
      const pick=select([['',text('연결 안 함','Not connected')],...rows],source.assetId??'');
      pick.setAttribute('aria-label',text('연결할 미디어: ','Media for ')+source.name);pick.disabled=bring.locked;keyed(pick,'source-'+source.key);
      pick.addEventListener('change',()=>{bring.manual={...bring.manual,[source.key]:pick.value};inspect();});
      li.append(label,pick);return li;
    }
    const importer=F.ui.dialog({id:'kdenlive-import',ko:'Kdenlive 프로젝트 가져오기',en:'Import a Kdenlive project',wide:true,
      onClose(){bring.turn++;bring.busy=bring.locked=false;},build(body){
        const file=keyed(input('file',null,{accept:'.kdenlive,.mlt',disabled:bring.locked}),'file');file.addEventListener('change',()=>choose(file.files?.[0]));
        body.append(paragraph(text('새 프로젝트로 가져와요. 지금 프로젝트와 원본 파일은 바꾸지 않아요. 파일 안의 경로는 열지 않고, 이미 가져온 미디어와 맞는지만 비교해요.',
          'The file opens as a new project. The current project and the original files are not changed. Paths in the file are never opened, only compared with media you already imported.')),
          field(bring.name?text('다른 파일 고르기 (지금: ','Choose another file (now: ')+bring.name+')':text('.kdenlive 파일','.kdenlive file'),file));
        const found=bring.found;if(!found)return;
        const refresh=()=>{go.disabled=blocked({...bring,...found,sequences:bring.sequences.length});};
        const parts=node('fieldset'),list=node('ul');parts.append(node('legend',null,text('시퀀스','Sequences')+' · '+found.width+'×'+found.height+' · '+found.fps+'fps'));
        for(const s of found.sequences){
          const li=node('li'),mark=keyed(input('checkbox',bring.sequences.includes(s.id)),'sequence-'+s.id);mark.disabled=bring.locked||found.sequences.length===1;
          mark.addEventListener('change',()=>{
            const next=found.sequences.map(x=>x.id).filter(id=>id===s.id?mark.checked:bring.sequences.includes(id));
            if(!next.length){mark.checked=true;return importer.say(text('시퀀스를 하나 이상 고르세요.','Choose at least one sequence.'),true);}
            if(next.length>MAX_SEQUENCES){mark.checked=false;return importer.say(text(`시퀀스는 ${MAX_SEQUENCES}개까지 함께 가져올 수 있어요.`,`Up to ${MAX_SEQUENCES} sequences can be imported together.`),true);}
            bring.sequences=next;inspect();
          });
          li.append(field(s.name+' · '+text(`트랙 ${s.tracks}개, 클립 ${s.clips}개, 마커 ${s.markers}개`,`${s.tracks} tracks, ${s.clips} clips, ${s.markers} markers`)+' · '+host.shortTime(s.seconds),mark,{inline:true}));list.append(li);
        }
        parts.append(list);
        if(found.sequences.length>1)parts.append(paragraph(found.together?text('고른 시퀀스를 한 프로젝트에 모두 넣어요.','The chosen sequences go into one project.'):text('시퀀스마다 새 프로젝트를 하나씩 만들어요.','Each sequence becomes its own project.')));
        body.append(parts);
        const used=found.sources.filter(s=>s.used);
        if(used.length){
          const media=node('fieldset'),rows=node('ul','kdenlive-sources'),more=keyed(input('file',null,{multiple:true,disabled:bring.locked}),'more');
          media.append(node('legend',null,text('미디어 연결','Media')));for(const s of used)rows.append(sourceRow(s));
          more.addEventListener('change',()=>upload([...more.files]));
          media.append(rows,field(text('빠진 미디어를 파일에서 가져와 자동으로 연결','Import missing media files and connect them automatically'),more));body.append(media);
        }
        body.append(report(found.losses,bring.accepted,value=>{bring.accepted=value;refresh();}));
        const go=button(text('새 프로젝트로 가져오기','Import as new project'),open,{primary:true});refresh();body.append(actions(go));
      }});
    function openImport(){
      host.stop();Object.assign(bring,{name:'',xml:'',found:null,manual:{},sequences:null,accepted:false});importer.open();
    }

    const idle=()=>!host.busy;
    F.command({id:'kdenlive.import',ko:'Kdenlive 프로젝트 가져오기…',en:'Import a Kdenlive project…',group:'project',keywords:'kdenlive mlt 교환 exchange',run:openImport,enabled:idle});
    F.command({id:'kdenlive.export',ko:'Kdenlive 프로젝트로 내보내기…',en:'Export as a Kdenlive project…',group:'output',keywords:'kdenlive mlt 교환 exchange',run:openExport,enabled:()=>idle()&&host.project.clips.length>0});
    // The same two actions next to the other exchange formats.
    const menu=document.querySelector('#exchange-menu > div');
    if(menu){
      const rows=['kdenlive.export','kdenlive.import'].map(id=>{const b=button('',()=>{menu.parentElement.open=false;if(!F.run(id))host.notify(text('지금은 사용할 수 없어요. 타임라인에 클립이 있는지, 다른 작업이 끝났는지 확인하세요.','Not available now. Check that the timeline has clips and no other task is running.'),true);});b.dataset.action=id;menu.append(b);return b;});
      const label=()=>{rows[0].textContent=text('Kdenlive 프로젝트로 내보내기','Export as Kdenlive project');rows[1].textContent=text('Kdenlive 프로젝트 가져오기','Import Kdenlive project');};
      label();F.ui.onLanguage(label);
    }
  });
})();
