// Movable project folders in a working folder, and the choice of what a project package contains.
(() => {
  'use strict';
  // What the person sees before a package is written; `scope` is 'used' or 'all'.
  function packageChoice(plan,scope){
    const row=plan[scope];
    return {count:row.count,bytes:row.bytes,left:scope==='used'?plan.omitted.length:0,saved:scope==='used'?plan.all.bytes-plan.used.bytes:0,
      blocked:!row.fits?'limit':row.count===0?'empty':null};
  }
  const api=Object.freeze({packageChoice});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  const F=window.CutStudioFeatures,U=F.ui;

  F.register('project-folder',host=>{
    const T=host.text,node=U.node,{fileSize}=window.CutStudioRelinkReview;
    const kinds={video:['영상','Video'],audio:['오디오','Audio'],image:['이미지','Image']};
    const facts=a=>U.pick(kinds[a.type])+(a.type==='audio'?'':' · '+a.width+'×'+a.height)+(a.type==='image'?'':' · '+a.duration.toFixed(1)+T('초','s'))+' · '+fileSize(a.bytes);

    // A window may be opened again before the browser reports that it was closed; onClose then keeps the new state.

    // -- Package contents -------------------------------------------------------
    let pack=null; // {project, plan, scope, busy}
    const contents=U.dialog({id:'package-contents',ko:'프로젝트 패키지 저장',en:'Save project package',build:drawPackage,onClose:()=>{if(!contents.isOpen)pack=null;}});
    async function choosePackage(){
      if(host.busy){host.notify('진행 중인 작업이 끝난 뒤 다시 시도하세요.',true);return;}
      const session=pack={project:host.clone(host.project),plan:null,scope:'used',busy:true};
      host.$('open-overlay').close();contents.open();contents.say(T('포함할 미디어를 확인하고 있어요…','Checking the media…'));
      try{session.plan=await host.json('/api/x/package/plan',{project:session.project});if(pack===session)contents.say('');}
      catch(error){if(pack===session)contents.say(error.message,true);}
      finally{session.busy=false;if(pack===session)contents.refresh();}
    }
    function drawPackage(body,api){
      const plan=pack?.plan;if(!plan)return;
      const set=node('fieldset');set.append(node('legend',null,T('포함할 미디어','Media to include')));
      for(const [scope,ko,en] of [['used','타임라인에서 쓰는 미디어만','Only media used by the timeline'],['all','프로젝트의 모든 미디어','All media in the project']]){
        const c=packageChoice(plan,scope),radio=U.input('radio',null,{name:'package-scope',disabled:pack.busy});radio.checked=pack.scope===scope;
        radio.addEventListener('change',()=>{pack.scope=scope;contents.refresh();contents.body.querySelector('input:checked')?.focus();});
        set.append(U.field(T(ko,en)+' · '+T(c.count+'개',c.count+' files')+' · '+fileSize(c.bytes)+(c.blocked==='limit'?' · '+T('패키지 한도 초과','over the package limit'):''),radio,{inline:true}));
      }
      body.append(set,node('p',null,T('매트·중첩 시퀀스·소스 효과가 쓰는 미디어도 ‘쓰는 미디어’로 세요.','Media used by mattes, nested sequences and source effects counts as used.')));
      const choice=packageChoice(plan,pack.scope);
      if(choice.left){
        body.append(node('p',null,T('⚠ 미디어 '+choice.left+'개('+fileSize(choice.saved)+')는 패키지에 들어가지 않아요. 이 패키지만으로는 되살릴 수 없으니 원본을 따로 보관하세요. 지금 프로젝트에서는 지우지 않아요.',
          '⚠ '+choice.left+' files ('+fileSize(choice.saved)+') are left out. They cannot be restored from this package, so keep the originals. Nothing is removed from this project.')));
        const list=node('ul');list.setAttribute('aria-label',T('제외할 미디어','Media left out'));
        for(const a of plan.omitted){const li=node('li');li.append(node('span','grow',a.name),node('span',null,facts(a)));list.append(li);}
        body.append(list);
      }else body.append(node('p',null,T('제외하는 미디어가 없어요.','Nothing is left out.')));
      if(choice.blocked==='limit')body.append(node('p',null,T('패키지는 미디어 '+plan.limit.count+'개, 합계 '+fileSize(plan.limit.bytes)+'까지예요. 더 큰 프로젝트는 ‘작업 폴더에 프로젝트 저장’을 쓰세요.',
        'A package holds up to '+plan.limit.count+' files and '+fileSize(plan.limit.bytes)+'. Use “Save project to the working folder” for larger projects.')));
      body.append(U.actions(U.button(T('취소','Cancel'),api.close),U.button(T('패키지 저장','Save package'),()=>void savePackage(),{primary:true,disabled:pack.busy||!!choice.blocked})));
    }
    async function savePackage(){
      const session=pack;if(!session?.plan||session.busy)return;
      session.busy=true;contents.refresh();contents.say(T('패키지를 만들고 원본과 비교하고 있어요…','Writing the package and comparing it with the originals…'));
      try{
        const reply=await fetch('/api/x/package/export',{method:'POST',headers:{'Content-Type':'application/json','X-Cut-Studio':'local'},body:JSON.stringify({project:session.project,scope:session.scope,revision:session.plan.revision})});
        if(!reply.ok)throw Error((await reply.json()).error);
        const blob=await reply.blob();if(pack!==session)return;
        const url=URL.createObjectURL(blob),link=node('a');link.href=url;link.download=session.scope==='used'?T('Cut Studio 사용 미디어.zip','Cut Studio used media.zip'):T('Cut Studio 프로젝트.zip','Cut Studio project.zip');
        link.click();setTimeout(()=>URL.revokeObjectURL(url),15000);
        contents.close();host.notify(T('패키지를 저장했어요. 담긴 파일이 원본과 같은 것을 확인했어요. ('+fileSize(blob.size)+')','Package saved. Its files match the originals. ('+fileSize(blob.size)+')'));
      }catch(error){if(pack===session)contents.say(error.message,true);}
      finally{session.busy=false;if(pack===session)contents.refresh();}
    }
    F.addFilter('packageContents',()=>{void choosePackage();return true;});
    F.command({id:'project.package',ko:'프로젝트 패키지 저장 (포함할 미디어 선택)…',en:'Save project package (choose media)…',group:'project',keywords:'package zip archive 패키지 압축',enabled:()=>host.project.assets.length>0&&!host.busy,run:choosePackage});

    // -- Media a package left out ---------------------------------------------------
    let left=null; // {projectId, rows, chosen:Set, busy, added:Set}
    const restore=U.dialog({id:'package-omitted',ko:'패키지에서 빠진 미디어',en:'Media left out of the package',build:drawOmitted,onClose:()=>{if(!restore.isOpen)left=null;}});
    F.on('packageOmitted',({omitted})=>{left={projectId:host.project.id,rows:omitted,chosen:new Set(omitted.map(r=>r.id)),added:new Set(),busy:false};restore.open();});
    function drawOmitted(body,api){
      if(!left)return;
      body.append(node('p',null,T('이 패키지는 타임라인에서 쓰지 않는 미디어 '+left.rows.length+'개를 빼고 저장했어요. 타임라인은 그대로 열렸어요. 다시 가져올 항목을 고르고 원본 파일을 선택하세요.',
        'This package was saved without '+left.rows.length+' unused files. The timeline is complete. Choose what to bring back, then select the original files.')));
      const list=node('ul');
      for(const r of left.rows){
        const li=node('li'),box=U.input('checkbox',left.chosen.has(r.id),{disabled:left.busy||left.added.has(r.id)});
        box.addEventListener('change',()=>{if(box.checked)left.chosen.add(r.id);else left.chosen.delete(r.id);restore.refresh();});
        const label=U.field(r.name+' · '+facts(r)+(left.added.has(r.id)?' · ✓ '+T('가져옴','Added'):''),box,{inline:true});label.classList.add('grow');li.append(label);list.append(li);
      }
      const waiting=left.rows.filter(r=>left.chosen.has(r.id)&&!left.added.has(r.id));
      const pick=U.input('file',null,{multiple:true,accept:'video/*,audio/*,image/*,.mkv,.mxf',disabled:left.busy||!waiting.length});
      pick.addEventListener('change',()=>void bringBack([...pick.files]));
      body.append(list,U.field(T('고른 '+waiting.length+'개의 원본 파일','Original files for the '+waiting.length+' chosen items'),pick),U.actions(U.button(T('빠진 채로 계속','Continue without them'),api.close,{primary:true})));
    }
    async function bringBack(files){
      const session=left;if(!session||session.busy||!files.length)return;
      const {plainName,conflict}=window.CutStudioRelinkReview;
      session.busy=true;restore.refresh();restore.say(T('파일을 확인하고 있어요…','Checking the files…'));
      const found=[],problems=[];
      try{
        for(const row of session.rows.filter(r=>session.chosen.has(r.id)&&!session.added.has(r.id))){
          const same=files.filter(f=>f.size===row.bytes),file=same.find(f=>plainName(f.name)===plainName(row.name))??(same.length===1?same[0]:null);
          if(!file){problems.push(row.name+': '+T('크기가 같은 파일이 없어요','no file of the same size'));continue;}
          const {asset}=await host.api('/api/assets',file,{'Content-Type':'application/octet-stream','X-Filename':encodeURIComponent(file.name)});
          if(left!==session||host.project.id!==session.projectId)return;
          if(conflict(row,asset,host.project.fps))problems.push(row.name+': '+T('속성이 달라요','its properties are different'));
          else found.push([row.id,asset]);
        }
        if(found.length){
          host.mutate(()=>{host.project.assets.push(...found.map(([,a])=>a));},['빠진 미디어 다시 가져오기','Bring back left-out media']);
          for(const [id] of found)session.added.add(id);
        }
        restore.say(T(found.length+'개를 가져왔어요.',found.length+' files added.')+(problems.length?' '+problems.join(' · '):''),problems.length>0);
      }catch(error){if(left===session)restore.say(error.message,true);}
      finally{session.busy=false;if(left===session)restore.refresh();}
    }

    // -- Working folder -----------------------------------------------------------
    let folder=null; // {info, typed, busy}
    const work=U.dialog({id:'work-folder',ko:'작업 폴더와 프로젝트 폴더',en:'Working folder and project folders',wide:true,build:drawFolder,onClose:()=>{if(!work.isOpen)folder=null;}});
    async function openWork(){
      const session=folder={info:null,typed:null,busy:true};work.open();
      try{session.info=await host.api('/api/x/workfolder');}
      catch(error){if(folder===session)work.say(error.message,true);}
      finally{session.busy=false;if(folder===session)work.refresh();}
    }
    async function step(message,run){
      const session=folder;if(!session||session.busy)return;
      session.busy=true;work.refresh();work.say(message);
      try{const text=await run();if(folder===session)work.say(text??'');}
      catch(error){if(folder===session)work.say(error.message,true);}
      finally{session.busy=false;if(folder===session)work.refresh();}
    }
    function drawFolder(body){
      const info=folder?.info,busy=folder?.busy!==false;if(!info)return;
      const path=U.input('text',folder.typed??info.path??'',{maxLength:1024,spellcheck:false,disabled:busy,placeholder:'/Users/…/Movies/Cut Studio'});
      path.addEventListener('input',()=>{folder.typed=path.value;});
      body.append(node('p',null,T('프로젝트 폴더에는 프로젝트와 미디어가 상대 경로로 함께 들어 있어요. 폴더째 옮긴 뒤 새 위치를 작업 폴더로 지정하면 다시 열 수 있어요. Finder에서 폴더를 고르고 ⌥⌘C를 누르면 경로가 복사돼요.',
        'A project folder keeps the project and its media together with relative paths. After moving it, choose its new place as working folder to open it again. In Finder, select the folder and press ⌥⌘C to copy its path.')),
        U.field(T('작업 폴더의 전체 경로','Full path of the working folder'),path));
      if(info.path&&!info.ready)body.append(node('p',null,T('⚠ 이 위치에 폴더가 없어요. 옮긴 위치를 지정하세요.','⚠ There is no folder at this place. Enter its new location.')));
      const scope=U.select([['used',T('쓰는 미디어만','Only used media')],['all',T('모든 미디어','All media')]],'all');scope.disabled=busy;
      body.append(U.actions(U.button(T('이 폴더 사용','Use this folder'),()=>void step(T('폴더를 확인하고 있어요…','Checking the folder…'),async()=>{folder.info=await host.json('/api/x/workfolder',{path:path.value});folder.typed=null;return T('작업 폴더를 정했어요.','Working folder set.');}),{disabled:busy})));
      if(!info.ready)return;
      const save=node('fieldset');save.append(node('legend',null,T('지금 프로젝트를 폴더로 저장','Save the current project as a folder')),U.field(T('포함할 미디어','Media to include'),scope),
        U.actions(U.button(T('작업 폴더에 프로젝트 저장','Save project to the working folder'),()=>void step(T('복사하고 원본과 비교하고 있어요…','Copying and comparing with the originals…'),async()=>{
          const r=await host.json('/api/x/workfolder/save',{project:host.clone(host.project),scope:scope.value});
          folder.info=await host.api('/api/x/workfolder');
          return T('‘'+r.folder+'’ 폴더에 미디어 '+r.verified+'개를 저장하고 원본과 같은지 확인했어요.','Saved '+r.verified+' files to “'+r.folder+'” and checked them against the originals.')+
            (r.omitted?' '+T('쓰지 않는 '+r.omitted+'개는 뺐어요.',r.omitted+' unused files were left out.'):'')+(r.notes.length?' '+T('LUT와 글꼴 파일은 폴더에 들어가지 않으니 다른 맥에서는 따로 설치하세요.','LUT and font files are not in the folder; install them separately on another Mac.'):'');
        }),{primary:true,disabled:busy||!host.project.assets.length})));
      const list=node('ul');list.setAttribute('aria-label',T('작업 폴더의 프로젝트','Projects in the working folder'));
      for(const p of info.folders){
        const li=node('li'),text=node('span','grow',p.name+' · '+(p.folder==='.'?T('작업 폴더 자체','the working folder itself'):p.folder)+' · '+T('미디어 '+p.media+'개',p.media+' files')+(p.error?' · ⚠ '+p.error:p.missing.length?' · ⚠ '+T('없거나 바뀐 파일: ','missing or changed: ')+p.missing.slice(0,3).join(', '):''));
        li.append(text,U.button(T('새 사본으로 열기','Open as a new copy'),()=>void openFolder(p.folder),{disabled:busy||!!p.error}));list.append(li);
      }
      body.append(save,info.folders.length?list:node('p',null,T('이 폴더에는 아직 프로젝트 폴더가 없어요.','There is no project folder here yet.')));
    }
    async function openFolder(name,mapping={}){
      if(!host.safeToChange())return;
      await step(T('상대 경로를 확인하고 미디어를 가져오고 있어요…','Checking relative paths and importing media…'),async()=>{
        const result=await host.json('/api/x/workfolder/open',{folder:name,mapping});
        if(!result.project){
          work.close();window.CutStudioRelinkReview.reviewFolder({name:result.name,fps:result.fps,missing:result.missing,open:pairs=>host.json('/api/x/workfolder/open',{folder:name,mapping:{...mapping,...pairs}})});
          return;
        }
        work.close();host.loadProject(result.project);
        host.notify(result.changed?T('프로젝트 폴더를 새 사본으로 열었어요. 이 맥에 없는 LUT는 빠졌어요.','Project folder opened as a new copy. LUTs that are not on this Mac were left out.'):T('프로젝트 폴더를 새 사본으로 열었어요.','Project folder opened as a new copy.'));
      });
    }
    F.command({id:'project.working-folder',ko:'작업 폴더·이동 가능한 프로젝트 폴더…',en:'Working folder and movable project folders…',group:'project',keywords:'working directory relative path portable folder 상대 경로 이동 작업폴더',enabled:()=>!host.busy,run:openWork});
  });
})();
