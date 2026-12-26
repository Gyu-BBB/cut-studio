/* Project-local tag controls; server planner owns validation and edit semantics. */
(function(root){'use strict';
 const colors=['red','orange','yellow','green','blue','purple'],empty=()=>({tags:[],assignments:{}});
 const data=p=>p.assetTags??empty();
 function matches(metadata,id,selected,mode){
   if(!Array.isArray(selected)||!selected.length)return true;
   const values=Object.hasOwn(metadata.assignments,id)?metadata.assignments[id]:[];
   return mode==='and'?selected.every(t=>values.includes(t)):mode==='or'&&selected.some(t=>values.includes(t));
 }
 // Bind editable fields to an exact saved tag and current project object.
 // Filter/locale redraws do not overwrite a same-tag draft.
 function reconcileForm(previous,project,wanted){
   const tags=data(project).tags,t=tags.find(x=>x.id===wanted)??tags[0]??null;
   const binding={project,id:t?.id??'',name:t?.name??'',color:t?.color??'blue'};
   return {binding,reset:!previous||previous.project!==project||previous.id!==binding.id||previous.name!==binding.name||previous.color!==binding.color};
 }
 const labels={ko:{title:'미디어 태그',close:'닫기',filter:'태그 필터',all:'모두 일치 (AND)',any:'하나라도 일치 (OR)',clear:'필터 초기화',name:'태그 이름',color:'색상',create:'태그 생성',update:'태그 수정',remove:'태그 삭제',tag:'선택 태그',assets:'미디어',add:'선택 미디어에 태그 추가',detach:'선택 미디어에서 태그 제거',confirm:'이 태그와 모든 연결을 삭제할까요? 미디어는 유지됩니다.',stale:'프로젝트가 변경되어 적용하지 않았어요.',error:'태그 요청을 완료하지 못했어요.',done:'태그를 저장했어요.',red:'빨강',orange:'주황',yellow:'노랑',green:'초록',blue:'파랑',purple:'보라'},en:{title:'Media tags',close:'Close',filter:'Tag filter',all:'Match all (AND)',any:'Match any (OR)',clear:'Clear filter',name:'Tag name',color:'Color',create:'Create tag',update:'Update tag',remove:'Delete tag',tag:'Selected tag',assets:'Media',add:'Add tag to selected media',detach:'Remove tag from selected media',confirm:'Delete this tag and all its links? Media will remain.',stale:'The project changed; no edit was applied.',error:'Could not complete the tag edit.',done:'Tag metadata saved.',red:'Red',orange:'Orange',yellow:'Yellow',green:'Green',blue:'Blue',purple:'Purple'}};
 function mount({getProject,getRevision,plan,commit,refresh}){
   const list=document.getElementById('asset-list'),words=()=>labels[document.documentElement.lang==='en'?'en':'ko'];
   function el(tag,parent,text){const n=document.createElement(tag);if(text!==undefined)n.textContent=text;parent?.append(n);return n;}
   function button(parent){const n=el('button',parent);n.type='button';return n;}
   function option(parent,id,label){const n=el('option',parent,label);n.value=id;}
   const bar=el('div',null);bar.className='asset-tags-bar';list.parentElement.insertBefore(bar,list);
   const open=button(bar);open.setAttribute('aria-haspopup','dialog');
   const dlg=el('dialog',document.body);dlg.id='asset-tags-dialog';dlg.setAttribute('aria-labelledby','asset-tags-heading');
   const head=el('header',dlg);head.className='modal-head';const title=el('h2',head);title.id='asset-tags-heading';const close=button(head);close.textContent='×';
   const body=el('div',dlg);body.className='asset-tags-body';const filterField=el('fieldset',body),fl=el('legend',filterField),checks=el('div',filterField),mode=el('select',filterField),clear=button(filterField);
   const manage=el('fieldset',body),ml=el('legend',manage),choose=el('select',manage),label=el('label',manage),name=el('input',label),colorLabel=el('label',manage),color=el('select',colorLabel);
   name.maxLength=80;const create=button(manage),update=button(manage),remove=button(manage);
   const assetField=el('fieldset',body),al=el('legend',assetField),assets=el('div',assetField);assets.className='asset-tags-assets';const add=button(assetField),detach=button(assetField),status=el('p',body);status.setAttribute('role','status');
   let owner=null,selected=[],modeValue='and',chosen='',checked=new Set(),pending=false,sig='',formBinding=null;
   function ensure(p){if(owner===p.id)return;owner=p.id;selected=[];modeValue='and';chosen='';checked.clear();sig='';formBinding=null;if(dlg.open)dlg.close();}
   function controls(){const t=words();open.textContent=t.title+(selected.length?' ('+selected.length+')':'');title.textContent=t.title;close.setAttribute('aria-label',t.close);fl.textContent=t.filter;clear.textContent=t.clear;ml.textContent=t.tag;choose.setAttribute('aria-label',t.tag);name.setAttribute('aria-label',t.name);name.placeholder=t.name;color.setAttribute('aria-label',t.color);create.textContent=t.create;update.textContent=t.update;remove.textContent=t.remove;al.textContent=t.assets;add.textContent=t.add;detach.textContent=t.detach;mode.setAttribute('aria-label',t.filter);for(const b of [close,choose,name,color,create,update,remove,add,detach,mode,clear,...checks.querySelectorAll('input'),...assets.querySelectorAll('input')])b.disabled=pending;update.disabled=remove.disabled=add.disabled=detach.disabled=pending||!chosen;}
   function redraw(){const p=getProject();ensure(p);const m=data(p),t=words();checked=new Set([...checked].filter(id=>p.assets.some(a=>a.id===id)));selected=selected.filter(i=>m.tags.some(x=>x.id===i));const next=reconcileForm(formBinding,p,chosen);chosen=next.binding.id;controls();if(!dlg.open)return;
     const stamp=JSON.stringify([p.id,p.assets.map(a=>[a.id,a.name]),m,selected,modeValue,chosen,[...checked],document.documentElement.lang]);if(stamp===sig&&!next.reset)return;sig=stamp;
     const focusTag=document.activeElement?.dataset?.tagFilterId,focusAsset=document.activeElement?.dataset?.tagAssetId;
     checks.replaceChildren();for(const tag of m.tags){const l=el('label',checks),b=el('input',l);b.type='checkbox';b.dataset.tagFilterId=tag.id;b.checked=selected.includes(tag.id);const sw=el('span',l,'● '+tag.name);sw.dataset.tagColor=tag.color;b.addEventListener('change',()=>{selected=b.checked?[...selected,tag.id]:selected.filter(i=>i!==tag.id);refresh();});}
     mode.replaceChildren();option(mode,'and',t.all);option(mode,'or',t.any);mode.value=modeValue;
     choose.replaceChildren();for(const tag of m.tags)option(choose,tag.id,tag.name);choose.value=chosen;
     const prevColor=color.value;color.replaceChildren();for(const c of colors)option(color,c,t[c]);color.value=colors.includes(prevColor)?prevColor:'blue';
     formBinding=next.binding;if(next.reset){name.value=formBinding.name;color.value=formBinding.color;}
     assets.replaceChildren();for(const a of p.assets){const l=el('label',assets),b=el('input',l);b.type='checkbox';b.dataset.tagAssetId=a.id;b.checked=checked.has(a.id);el('span',l,a.name+' · '+(m.assignments[a.id]??[]).map(i=>m.tags.find(t=>t.id===i)?.name??'').join(', '));b.addEventListener('change',()=>{if(b.checked)checked.add(a.id);else checked.delete(a.id);});}controls();
     if(!pending){const target=focusTag?[...checks.querySelectorAll('input')].find(b=>b.dataset.tagFilterId===focusTag):focusAsset?[...assets.querySelectorAll('input')].find(b=>b.dataset.tagAssetId===focusAsset):null;target?.focus({preventScroll:true});}
   }
   function filter(p,rows){ensure(p);const m=data(p);selected=selected.filter(i=>m.tags.some(t=>t.id===i));redraw();return rows.filter(a=>matches(m,a.id,selected,modeValue));}
   async function submit(edit){if(pending)return;const p=getProject(),rev=getRevision();pending=true;controls();try{const result=await plan({metadata:data(p),assetIds:p.assets.map(a=>a.id),edit});if(!dlg.open||getProject()!==p||getRevision()!==rev){status.textContent=words().stale;return;}if(result.changed){if(edit.action==='create')chosen=edit.tag.id;commit(result.metadata);}status.textContent=words().done;sig='';redraw();}catch(e){sig='';redraw();status.textContent=words().error;}finally{pending=false;controls();}}
   open.addEventListener('click',()=>{if(dlg.open)return;ensure(getProject());sig='';formBinding=null;dlg.showModal();redraw();});close.addEventListener('click',()=>{if(!pending)dlg.close();});dlg.addEventListener('cancel',e=>{if(pending)e.preventDefault();});
   choose.addEventListener('change',()=>{chosen=choose.value;sig='';redraw();});mode.addEventListener('change',()=>{modeValue=mode.value;refresh();});clear.addEventListener('click',()=>{selected=[];refresh();});
   create.addEventListener('click',()=>void submit({action:'create',tag:{id:crypto.randomUUID(),name:name.value.normalize('NFC').trim(),color:color.value}}));
   update.addEventListener('click',()=>void submit({action:'update',tag:{id:chosen,name:name.value.normalize('NFC').trim(),color:color.value}}));
   remove.addEventListener('click',()=>{if(chosen&&confirm(words().confirm))void submit({action:'delete',tagId:chosen});});
   for(const [btn,action] of [[add,'add'],[detach,'remove']])btn.addEventListener('click',()=>void submit({action,tagId:chosen,assetIds:[...checked]}));
   function chips(asset){const m=data(getProject()),ids=Object.hasOwn(m.assignments,asset.id)?m.assignments[asset.id]:[];if(!ids.length)return null;
     const row=el('div');row.className='asset-tag-chips';for(const id of ids){const t=m.tags.find(t=>t.id===id);if(t){const chip=el('span',row,t.name);chip.dataset.tagColor=t.color;}}return row;}
   window.addEventListener('cutstudio:language',()=>{sig='';redraw();});controls();return {filter,redraw,chips};
 }
 function transfer(p,old,next){if(old===next)return;const m=p.assetTags?.assignments;if(m&&Object.hasOwn(m,old)){if(Object.hasOwn(m,next))throw Error('tag identity collision');m[next]=m[old];delete m[old];}}
 const api={mount,matches,transfer,reconcileForm};if(root)root.CutStudioAssetTags=api;if(typeof module==='object'&&module.exports)module.exports=api;
})(typeof window==='object'?window:null);
