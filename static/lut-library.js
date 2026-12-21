/* Project-independent LUT catalog. All profile data stays in the local asset store. */
window.CutStudioLutLibrary=(()=>{
  'use strict';
  const {tr,error}=window.CutStudioLocale;
  const $=id=>document.getElementById(id);
  const make=(tag,label)=>{const e=document.createElement(tag);if(label!=null)e.textContent=label;return e;};
  const fold=value=>String(value||'').normalize('NFKC').toLocaleLowerCase();
  function mount({api,json,notify,getTarget,applyToTarget}) {
    const dialog=$('lut-library-dialog');if(!dialog)return null;
    const list=$('lut-library-list'),details=$('lut-library-details'),search=$('lut-library-search'),filter=$('lut-library-filter');
    const categoryList=$('lut-library-categories'),name=$('lut-library-name'),category=$('lut-library-category');
    const remove=$('lut-library-remove'),apply=$('lut-library-apply'),save=$('lut-library-save'),remember=$('lut-library-remember');
    const picker=$('lut-library-file'),choose=$('lut-library-choose'),status=$('lut-library-status'),targetLabel=$('lut-library-target');
    let rows=[],picked=null,target=null,busy=false;
    const selected=()=>rows.find(r=>r.id===picked);
    const setStatus=(word,failed=false)=>{status.textContent=tr(word);status.dataset.error=String(failed);};
    function updateTarget(){
      targetLabel.textContent=target
        ? tr(target.locked?'잠긴 트랙에는 적용할 수 없어요.':'적용 대상: {0}',target.name)
        :tr('영상이나 이미지를 선택하면 이 LUT를 적용할 수 있어요.');
      remember.hidden=!target?.lutId;
      apply.disabled=busy||!target||target.locked||!selected()?.available;
      choose.disabled=save.disabled=remove.disabled=remember.disabled=busy;
      dialog.setAttribute('aria-busy',String(busy));
    }
    function render(){
      const filterBefore=filter.value;
      const categories=Array.from(new Set(rows.map(r=>r.category).filter(Boolean)))
        .sort((a,b)=>a.localeCompare(b));
      const all=make('option',tr('모든 분류'));all.value='';
      const no=make('option',tr('미분류'));no.value='empty';
      const opts=categories.map(x=>{const o=make('option',x);o.value='category:'+x;return o;});
      filter.replaceChildren(all,no,...opts);
      if([...filter.options].some(o=>o.value===filterBefore))filter.value=filterBefore;
      categoryList.replaceChildren(...categories.map(x=>{const o=make('option');o.value=x;return o;}));
      const query=fold(search.value.trim()), mode=filter.value;
      const visible=rows.filter(r=>(!query||fold(r.name+' '+r.category).includes(query))
        && (!mode||(mode==='empty'?!r.category:mode.slice(9)===r.category)));
      if(!visible.some(r=>r.id===picked))picked=visible[0]?.id??null;
      if(!visible.length){
        const p=make('p',tr(rows.length?'조건에 맞는 LUT가 없어요.':'아직 라이브러리에 LUT가 없어요.'));
        p.className='lut-library-hint';list.replaceChildren(p);
      }else{
        const buttons=visible.map(r=>{
          const b=make('button');b.type='button';b.dataset.lutId=r.id;b.setAttribute('aria-pressed',String(r.id===picked));
          b.append(make('span',r.name),make('small',tr('{0}³ · {1}',r.size,r.available?(r.category||tr('미분류')):tr('파일 없음'))));
          b.addEventListener('click',()=>{if(!busy){picked=r.id;render();list.querySelector('[aria-pressed=true]')?.focus();}});return b;
        });
        list.replaceChildren(...buttons);
      }
      const row=selected();
      details.hidden=!row;
      name.value=row?.name||'';category.value=row?.category||'';
      updateTarget();
    }
    async function refresh({show,kick=false}={}){
      const data=await api('/api/lut-library');
      rows=Array.isArray(data.items)?data.items:[];
      if(show)picked=show;
      if(kick){search.value='';filter.value='';}
      render();
    }
    async function task(fn){
      if(busy)return;
      busy=true;updateTarget();setStatus('확인 중…');
      try{await fn();}
      catch(e){setStatus(error(e?.message||String(e)),true);}
      finally{busy=false;updateTarget();}
    }
    const post=data=>json('/api/lut-library',data);
    function open(clipId){
      if(dialog.open)return;
      target=getTarget(clipId);
      rows=[];picked=target?.lutId||null;search.value='';filter.value='';picker.value='';
      setStatus('');render();dialog.showModal();
      void task(async()=>{await refresh({show:target?.lutId});setStatus('');});
    }
    $('close-lut-library').addEventListener('click',()=>{if(!busy)dialog.close();});
    $('open-lut-library').addEventListener('click',()=>open());
    dialog.addEventListener('cancel',ev=>{if(busy)ev.preventDefault();});
    dialog.addEventListener('close',()=>{target=null;});
    search.addEventListener('input',render);filter.addEventListener('change',render);
    choose.addEventListener('click',()=>picker.click());
    picker.addEventListener('change',()=>{
      const f=picker.files?.[0];picker.value='';if(!f)return;
      if(f.size>1500000){setStatus('LUT 파일은 1.5 MB 이하여야 해요.',true);return;}
      void task(async()=>{
        const folder=filter.value.startsWith('category:')?filter.value.slice(9):'';
        const reply=await post({action:'upload',cube:await f.text(),name:f.name.replace(/\.cube$/i,''),category:folder});
        await refresh({show:reply.item.id,kick:true});
        setStatus(reply.duplicate?'같은 데이터의 LUT가 이미 있어 기존 항목을 표시했어요.':'LUT를 라이브러리에 추가했어요.');
      });
    });
    remember.addEventListener('click',()=>{
      if(!target?.lutId)return;
      void task(async()=>{
        const r=await post({action:'remember',id:target.lutId,name:target.lutName});
        await refresh({show:r.item.id,kick:true});
        setStatus(r.duplicate?'같은 데이터의 LUT가 이미 있어 기존 항목을 표시했어요.':'LUT를 라이브러리에 추가했어요.');
      });
    });
    details.addEventListener('submit',event=>{
      event.preventDefault();
      const row=selected();if(!row)return;
      void task(async()=>{
        await post({action:'rename',id:row.id,name:name.value,category:category.value});
        await refresh({show:row.id,kick:true});setStatus('LUT 이름과 분류를 저장했어요.');
      });
    });
    remove.addEventListener('click',()=>{
      const row=selected();if(!row||!window.confirm(tr('라이브러리에서만 제거할까요? 이 LUT를 쓰는 저장본·복구 사본·프리셋은 그대로 유지돼요.')))return;
      void task(async()=>{
        await post({action:'remove',id:row.id});await refresh();
        setStatus('LUT 원본은 보존하고 라이브러리에서만 제거했어요.');
      });
    });
    apply.addEventListener('click',()=>{
      const row=selected(),ctx=target;
      if(!ctx||!row?.available||ctx.locked)return;
      void task(async()=>{
        const {item}=await post({action:'resolve',id:row.id});
        if(!applyToTarget(ctx,item)){setStatus('적용할 클립이 바뀌어 LUT를 적용하지 않았어요.',true);return;}
        notify('LUT를 적용했어요.');
        dialog.close();
      });
    });
    window.addEventListener('cutstudio:language',()=>{if(dialog.open)render();});
    return Object.freeze({open});
  }
  return Object.freeze({mount});
})();