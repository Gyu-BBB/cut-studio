window.CutStudioEffectPackages=(()=>{
  'use strict';
  let api,notify,getSelection,hasOpened=false;
  const limit=24*1024;
  const tr=(ko,en)=>document.documentElement.lang==='en'?en:ko;
  const make=(tag,text,id)=>{
    const n=document.createElement(tag);if(text)n.textContent=text;if(id)n.id=id;
    if(tag==='button')n.type='button';
    return n;
  };
  function mount(config){({api,notify,getSelection}=config);}
  function render(root,clip,update){
    root?.querySelector('#effect-packages')?.remove();
    if(!root||!api||!clip||!['image','video','audio'].includes(clip.kind))return;
    const audio=clip.kind==='audio', contract=audio?'audio-clip':'visual-clip';
    const box=make('details',null,'effect-packages');box.className='ceiSection';box.open=hasOpened;
    const title=make('summary',tr('효과 패키지 (선언형)','Effect packages (declarative)'));
    const pick=make('input',null,'fxpkg-file');pick.type='file';pick.hidden=true;pick.accept='.json,application/json';
    const install=make('button',tr('명세 검사 및 설치','Inspect and install manifest'));
    const preflight=make('p',null,'fxpkg-preflight');preflight.hidden=true;preflight.setAttribute('role','status');
    const batchPicker=make('input',null,'fxpkg-batch-files');
    batchPicker.type='file';batchPicker.accept=pick.accept;batchPicker.hidden=true;batchPicker.multiple=true;
    const batchOpen=make('button',tr('패키지 여러 개 검사','Inspect multiple packages'),'fxpkg-batch-open');
    const batchReport=make('div',null,'fxpkg-batch-report');batchReport.hidden=true;
    const batchStatus=make('p');batchStatus.setAttribute('role','status');
    const batchRows=make('ul'), batchCommit=make('button',tr('선택 항목 설치·업데이트','Install or update selected'),'fxpkg-batch-commit');
    batchReport.append(batchStatus,batchRows,batchCommit);
    const candidates=[];
    const select=make('select',null,'fxpkg-select');
    select.setAttribute('aria-label',tr('설치한 효과 패키지','Installed effect packages'));
    const toggle=make('button',null,'fxpkg-enable'),remove=make('button',tr('제거','Remove'),'fxpkg-remove');
    const apply=make('button',audio?tr('오디오 효과 적용','Apply audio effects'):tr('효과 추가','Append effects'),'fxpkg-apply');
    const backup=make('button',tr('선택 패키지 명세 백업','Back up selected manifest'),'fxpkg-backup');
    backup.title=tr('효과 설정 명세만 내보냅니다. 프로젝트, 클립, 활성화 상태는 들어가지 않아요.',
      'Exports only the effect recipe, without projects, clips or enabled state.');
    const controls=make('div',null,'fxpkg-controls');
    const local=make('p',audio?tr('선언된 오디오 효과만 교체해요. 다른 오디오 효과, 볼륨, 타임라인은 유지돼요.',
      'Only the declared audio effects are replaced. Other audio effects, volume, and timing stay in place.'):tr('내장 영상 효과만 사용해요. 기존 효과는 유지되고 제거 후에도 적용된 프로젝트는 그대로예요.',
      'Uses built-in visual filters only. Existing effects stay in place and installed packages are not needed to render saved projects.'));
    const ask=payload=>api('/api/effect-packages',payload);
    let list=[],params=[],busy=false;
    const release=v=>v===null||v===undefined?tr('개정 미지정','Unversioned'):'r'+v;
    const current=()=>list.find(p=>p.id===select.value);
    const init=getSelection();
    const selected=()=>{
      const now=getSelection();
      return init.id===now.id&&clip.id===now.clip?.id&&!now.locked?now.clip:null;
    };
    function status(){
      const item=current();
      install.disabled=select.disabled=batchOpen.disabled=busy;
      batchCommit.disabled=busy||!candidates.some(x=>x.check.checked);remove.disabled=toggle.disabled=busy||!item;
      backup.disabled=busy||!item;
      apply.disabled=busy||!item?.enabled||!selected();
      toggle.textContent=item?.enabled?tr('비활성화','Disable'):tr('활성화','Enable');
      for(const [,n] of params)n.disabled=busy||!item?.enabled;
    }
    function rebuild(){
      params=[];controls.replaceChildren();
      for(const c of current()?.controls||[]){
        const input=make('input');input.type='number';input.min=c.min;input.max=c.max;input.step='1';input.value=c.default;
        const label=make('label',c.label+' ');label.append(input);controls.append(label);params.push([c.id,input]);
      }
      status();
    }
    async function reload(id=select.value){
      list=(await ask({action:'list'})).items.filter(p=>p.contract===contract);
      select.replaceChildren(new Option(tr('패키지 선택','Choose a package'),''));
      for(const p of list)select.append(new Option(p.name+' ('+p.id+') · '+release(p.release),p.id));
      if(list.some(p=>p.id===id))select.value=id;
      rebuild();
    }
    async function perform(fn){
      if(busy)return;
      busy=true;status();
      try{await fn();}catch(e){notify(e.message,true);}
      finally{busy=false;status();}
    }
    box.addEventListener('toggle',()=>{
      if(box.open!==hasOpened){hasOpened=box.open;if(hasOpened)void perform(reload);}
    });
    select.addEventListener('change',rebuild);
    install.addEventListener('click',()=>pick.click());
    pick.addEventListener('change',()=>{
      const file=pick.files?.[0];pick.value='';if(!file)return;
      void perform(async()=>{
        preflight.hidden=true;preflight.textContent='';delete preflight.dataset.reason;
        if(file.size>limit)throw Error(tr('효과 패키지는 24 KiB 이하여야 해요.','The effect package must be at most 24 KiB.'));
        const manifest=await file.text();
        const {report}=await ask({action:'preflight',manifest});
        const messages={
          accepted:tr('내장 데이터 전용 명세를 확인했어요. 설치에는 별도 확인이 필요하며 실행 권한을 부여하지 않아요.','Built-in data-only manifest verified. Installation requires separate confirmation and grants no execution permission.'),
          'permission-declaration':tr('권한 요청을 선언한 패키지는 지원하지 않아요. 설치하지 않았어요.','Packages declaring permissions are unsupported. Nothing was installed.'),
          'execution-declaration':tr('실행 코드를 선언한 패키지는 지원하지 않아요. 설치하지 않았어요.','Packages declaring executable code are unsupported. Nothing was installed.'),
          'external-reference-declaration':tr('외부 참조를 선언한 패키지는 지원하지 않아요. 설치하지 않았어요.','Packages declaring external references are unsupported. Nothing was installed.'),
          'missing-builtin':tr('현재 앱에 없는 내장 효과가 필요해요. 설치하지 않았어요.','A built-in filter is unavailable. Nothing was installed.'),
          'invalid-manifest':tr('지원하지 않는 효과 패키지 명세예요. 설치하지 않았어요.','The manifest is unsupported. Nothing was installed.')
        };
        preflight.dataset.reason=report.reason;preflight.textContent=messages[report.reason]||messages['invalid-manifest'];preflight.hidden=false;
        if(report.accepted!==true)throw Error(preflight.textContent);
        const {item}=await ask({action:'check',manifest});
        if(item.contract!==contract)throw Error(tr('선택한 클립과 패키지 종류가 달라요.','Package and selected clip types differ.'));
        const message=tr('효과 패키지를 비활성 상태로 설치할까요? 클립은 바뀌지 않아요.',
          'Install this package disabled? This does not change any clip.');
        if(!box.isConnected||!confirm(message+'\n'+item.name+' ('+item.id+') · '+release(item.release)+'\n'+item.filters.join(', ')))return;
        await ask({action:'install',manifest});
        await reload(item.id);notify(tr('효과 패키지를 설치했어요.','Effect package installed.'));
      });
    });
    const batchAsk=(action,entries)=>api('/api/effect-packages/batch',{action,entries});
    const rowLabel={
      install:tr('신규 설치','New install'),update:tr('업데이트 (설치 후 비활성)','Update (disabled afterwards)'),
      rollback:tr('이전 개정으로 복원 (비활성)','Restore older release (disabled afterwards)'),
      'release-conflict':tr('같은 개정의 내용 또는 패키지 종류 충돌','Release content or package type conflict'),
      invalid:tr('형식 오류 또는 크기 초과','Invalid or oversized manifest'),
      unchanged:tr('같은 내용이 이미 설치됨','Identical package installed'),
      collision:tr('선택 파일의 패키지 ID 중복','Package ID repeats in this selection')
    };
    const dependencies=row=>{
      if(row.action==='missing')return tr('현재 앱에 없는 내장 효과','Built-in filters unavailable in this app')+
        ' ('+row.contract+'): '+row.filters.join(', ');
      if(['update','rollback'].includes(row.action))return tr('내장 효과 변경','Built-in filters before → after')+': '+
        row.installedFilters.join(', ')+' → '+row.item.filters.join(', ')+' · '+release(row.installedRelease)+' → '+release(row.item.release);
      return row.item?tr('내장 효과','Built-in filters')+': '+row.item.filters.join(', '):'';
    };
    batchOpen.addEventListener('click',()=>batchPicker.click());
    batchPicker.addEventListener('change',()=>{
      const files=[...batchPicker.files];batchPicker.value='';if(!files.length)return;
      void perform(async()=>{
        batchReport.hidden=false;batchRows.replaceChildren();candidates.length=0;batchStatus.textContent='';
        if(files.length>8){
          batchStatus.textContent=tr('한 번에 최대 8개를 검사할 수 있어요.','Inspect up to eight files at a time.');return;
        }
        const manifests=[];
        for(const file of files){
          let text='';
          if(file.size>0&&file.size<=limit){
            try{text=new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer());}catch{}
          }
          manifests.push(text);
        }
        const {rows,availableSlots}=await batchAsk('inspect',manifests);
        if(!box.isConnected)return;
        for(const [i,row] of rows.entries()){
          const li=make('li');li.dataset.action=row.action;
          const name=row.item?' · '+row.item.name+' ('+row.item.id+') · '+row.item.contract+' · '+release(row.item.release)+' · '+tr('형식 v','Schema v')+row.item.version:'';
          const revision=row.item?' · '+(['update','rollback'].includes(row.action)?row.expectedRevision.slice(0,8)+' → ':'')+
            row.item.revision.slice(0,8):'';
          const dep=dependencies(row);
          const line=make('span',files[i].name+name+revision+(rowLabel[row.action]?' · '+rowLabel[row.action]:'')+(dep?' · '+dep:''));
          if(['install','update','rollback'].includes(row.action)){
            const check=make('input');check.type='checkbox';
            const label=make('label');label.append(check,line);li.append(label);
            check.addEventListener('change',status);
            candidates.push({row,check,manifest:manifests[i]});
          }else li.append(line);
          batchRows.append(li);
        }
        batchStatus.textContent=tr('검사만 완료했어요. 신규 설치 가능 수: ','Inspection only. Available slots for new packages: ')+availableSlots;
      });
    });
    batchCommit.addEventListener('click',()=>perform(async()=>{
      const chosen=candidates.filter(x=>x.check.checked);
      if(!box.isConnected||!chosen.length)return;
      const titles=chosen.map(x=>x.row.item.name+' · '+rowLabel[x.row.action]+' · '+dependencies(x.row));
      const intro=tr('선택 항목을 한 번에 저장할까요? 신규·업데이트 모두 비활성 상태로 저장되며 클립은 변경하지 않아요.',
        'Save selected changes atomically? New or updated packages are disabled; clips do not change.');
      const rollback=chosen.some(x=>x.row.action==='rollback');
      const rollbackNote=rollback?'\n'+tr(
        '선택 항목에는 이전 개정 복원이 포함됩니다. 확인하면 목록의 현재 개정을 바꿔요.',
        'The selection includes restoring an older release. Confirm to replace the current catalog recipe.'
      ):'';
      if(!confirm(intro+rollbackNote+'\n'+titles.join('\n')))return;
      const result=await batchAsk('commit',chosen.map(({manifest,row})=>({
        manifest,expectedRevision:row.expectedRevision,expectedEnabled:row.expectedEnabled,candidateRevision:row.item.revision,
        ...(row.action==='rollback'?{allowRollback:true}:{})
      })));
      candidates.length=0;batchRows.replaceChildren();
      batchStatus.textContent=tr('설치 / 업데이트: ','Installed / updated: ')+result.installed+' / '+result.updated;
      await reload();notify(batchStatus.textContent);
    }));
    const identity=item=>({id:item.id,revision:item.revision});
    backup.addEventListener('click',()=>perform(async()=>{
      const item=current();
      if(!item||!box.isConnected)return;
      const reply=await ask({action:'export',...identity(item)});
      if(!box.isConnected||current()!==item||reply.revision!==item.revision)return;
      const url=URL.createObjectURL(new Blob([reply.manifest],{type:'application/json;charset=utf-8'}));
      const link=make('a');link.href=url;link.download=reply.filename;link.click();
      setTimeout(()=>URL.revokeObjectURL(url),2000);
      notify(tr('선택한 효과 패키지 명세를 백업했어요.','Backed up the selected effect manifest.'));
    }));
    toggle.addEventListener('click',()=>perform(async()=>{
      const item=current();
      if(item){await ask({action:'set-enabled',...identity(item),enabled:!item.enabled});await reload(item.id);}
    }));
    remove.addEventListener('click',()=>perform(async()=>{
      const item=current();
      if(!item||!confirm(tr('패키지를 제거할까요? 이전에 추가한 효과는 클립에 유지돼요.',
        'Remove package? Previously added effects stay on their clips.')))return;
      await ask({action:'remove',...identity(item)});await reload('');
    }));
    apply.addEventListener('click',()=>perform(async()=>{
      const item=current(),snapshot=selected();
      if(!snapshot||!item?.enabled)return;
      const max=8, audioBefore=JSON.stringify(snapshot.audioFX??null);
      if(!audio&&(snapshot.effects||[]).length+item.filters.length>max)
        throw Error(tr('효과는 클립마다 최대 8개예요. 일부만 추가하지 않았어요.','Clips allow up to eight effects. Nothing was appended.'));
      const values=Object.fromEntries(params.map(([key,input])=>[key,input.valueAsNumber]));
      const {effects,audioFX}=await ask({action:'apply',...identity(item),values});
      const live=selected();
      if(!box.isConnected||!live||(audio?audioBefore!==JSON.stringify(live.audioFX??null):(live.effects||[]).length+effects.length>max))
        throw Error(tr('선택 또는 효과 스택이 바뀌었어요. 추가하지 않았어요.','Selection or effect stack changed. Nothing was appended.'));
      if(audio){
        const confirmText=tr('표시된 기존 오디오 효과 설정을 교체할까요? 표시되지 않은 효과와 볼륨은 유지돼요.',
          'Replace the listed clip audio-effect settings? Unlisted effects and volume stay in place.');
        if(!confirm(confirmText+'\n'+Object.keys(audioFX).join(', ')))return;
        if(update(live.id,{audioFX:{...window.CutStudioAudioFX.normalize(live.audioFX),...audioFX}}))
          notify(tr('오디오 효과를 적용했어요.','Audio effects applied.'));
      }else if(update(live.id,{effects:[...(live.effects||[]),...effects]})){
        notify(tr('내장 효과를 추가했어요.','Built-in effects appended.'));
      }
    }));
    box.append(title,local,install,pick,preflight,batchOpen,batchPicker,batchReport,select,toggle,backup,remove,controls,apply);root.append(box);
    status();if(hasOpened)void perform(reload);
  }
  return Object.freeze({mount,render});
})();
