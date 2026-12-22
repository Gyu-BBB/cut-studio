(() => {
  'use strict';
  const $=id=>document.getElementById(id);
  const en=()=>document.documentElement.lang.startsWith('en');
  const msg=(a,b)=>en()?b:a;
  const KEY='cutstudio.titleMotion.library.v1', LIMIT=20;
  const label={title:['제목 등장','Title reveal'],lower:['로어 서드','Lower third'],intro:['인트로','Intro']};
  const pose=(t,x,y,ease='linear')=>({t,x,y,ease});
  const key=(t,v,ease='linear')=>({t,v,ease});
  const recipes={
    title:()=>({x:.5,y:.47,textAlign:'center',fontSize:94,motionKeys:[pose(0,.5,.56,'easeOut'),pose(.32,.5,.47),pose(1,.5,.47)],
     transformKeys:{opacity:[key(0,.25,'easeOut'),key(.28,1),key(.85,1,'easeIn'),key(1,0)]}}),
    lower:()=>({x:.16,y:.79,textAlign:'left',fontSize:60,motionKeys:[pose(0,.05,.79,'easeOut'),pose(.34,.16,.79),pose(.8,.16,.79,'easeIn'),pose(1,.05,.79)],
     transformKeys:{opacity:[key(0,.32,'easeOut'),key(.30,1),key(.8,1,'easeIn'),key(1,0)]}}),
    intro:()=>({x:.5,y:.48,textAlign:'center',fontSize:116,motionKeys:[pose(0,.5,.48),pose(1,.5,.48)],
     transformKeys:{scale:[key(0,.7,'easeOut'),key(.38,1),key(.8,1,'easeIn'),key(1,1.12)],opacity:[key(0,.25,'easeOut'),key(.27,1),key(.8,1,'easeIn'),key(1,0)]}})
  };
  function valid(v){
    if(!v||typeof v!=='object'||Object.getPrototypeOf(v)!==Object.prototype||!Object.hasOwn(recipes,v.recipe)
       ||typeof v.text!=='string'||!v.text.trim()||v.text.length>120||/[\u0000-\u0008\u000b-\u001f\u007f]/u.test(v.text)
       ||typeof v.font!=='string'||v.font.length>80||/[\u0000-\u001f\u007f]/u.test(v.font)||!v.font
       ||typeof v.color!=='string'||!/^#[0-9a-f]{6}$/iu.test(v.color)
       ||typeof v.duration!=='number'||!Number.isFinite(v.duration)||v.duration<.6||v.duration>10)return null;
    return {recipe:v.recipe,text:v.text,font:v.font,color:v.color,duration:v.duration};
  }
  function mount({fonts,add,stop}){
    const list=$('title-motion-library'), dialog=$('title-motion-dialog'),form=$('title-motion-form');
    const status=$('title-motion-status');
    let library=[];
    try{
      const raw=JSON.parse(localStorage.getItem(KEY)||'[]');
      if(Array.isArray(raw))library=raw.slice(0,LIMIT).flatMap(s=>{
        const name=s?.name,settings=valid(s?.settings);
        return typeof name==='string'&&name.length<=40&&name.trim()&&!/[\u0000-\u001f\u007f]/u.test(name)&&settings?[{name,settings}]:[];
      });
    }catch{}
    const option=(v,name)=>new Option(name,v);
    const error=(ko,en)=>{status.textContent=msg(ko,en);};
    const capture=()=>valid({recipe:$('title-motion-recipe').value,text:$('title-motion-text').value,
      font:$('title-motion-font').value,color:$('title-motion-color').value,duration:$('title-motion-duration').valueAsNumber});
    function assign(v){
      $('title-motion-recipe').value=v.recipe;$('title-motion-text').value=v.text;
      $('title-motion-color').value=v.color;$('title-motion-font').value=v.font;$('title-motion-duration').value=String(v.duration);
      if(!fonts().includes(v.font))error('저장한 글꼴이 없어요. 다른 글꼴을 선택하세요.','The saved font is unavailable; choose another font.');
    }
    function refreshLibrary(index=''){
      list.replaceChildren(option('',msg('저장된 템플릿 선택','Choose a saved template')),
        ...library.map((s,i)=>option(String(i),s.name)));
      list.value=index;$('title-motion-load').disabled=$('title-motion-delete').disabled=index==='';
    }
    function write(next){
      try{localStorage.setItem(KEY,JSON.stringify(next));library=next;return true;}
      catch{error('템플릿을 브라우저에 저장할 수 없어요.','Could not save templates in this browser.');return false;}
    }
    $('title-motion-open').addEventListener('click',()=>{
      if(dialog.open)return;stop();
      const installed=fonts();
      $('title-motion-font').replaceChildren(...installed.map(v=>option(v,v)));
      $('title-motion-recipe').replaceChildren(...Object.entries(label).map(([v,l])=>option(v,msg(...l))));
      status.textContent='';$('title-motion-name').value='';
      assign({recipe:'title',text:msg('새 제목','New title'),font:installed[0],color:'#ffffff',duration:2.4});
      refreshLibrary();dialog.showModal();
    });
    $('title-motion-close').addEventListener('click',()=>dialog.close());
    list.addEventListener('change',()=>{$('title-motion-load').disabled=$('title-motion-delete').disabled=list.value==='';});
    $('title-motion-store').addEventListener('click',()=>{
      const settings=capture(),name=$('title-motion-name').value.trim();
      if(!settings||!name||name.length>40||/[\u0000-\u001f\u007f]/u.test(name)){
        error('템플릿 이름과 문구·글꼴·길이를 확인하세요.','Check the template name, wording, font, and duration.');return;
      }
      if(library.some(s=>s.name===name)||library.length>=LIMIT){
        error('이름이 이미 있거나 저장 한도(20개)에 도달했어요.','The name already exists or the 20-template limit is reached.');return;
      }
      if(write([...library,{name,settings}])){refreshLibrary(String(library.length-1));error('템플릿을 저장했어요.','Saved the template.');}
    });
    $('title-motion-load').addEventListener('click',()=>{
      const template=list.value===''?null:library[Number(list.value)];if(!template)return;
      status.textContent='';assign(template.settings);$('title-motion-name').value=template.name;
    });
    $('title-motion-delete').addEventListener('click',()=>{
      if(list.value==='')return;
      const at=Number(list.value);
      if(write(library.filter((_,i)=>i!==at))){refreshLibrary();error('저장된 템플릿을 지웠어요.','Deleted the saved template.');}
    });
    window.addEventListener('cutstudio:language',()=>{
      if(!dialog.open)return;
      const recipe=$('title-motion-recipe'),chosen=recipe.value,index=list.value;
      recipe.replaceChildren(...Object.entries(label).map(([v,l])=>option(v,msg(...l))));recipe.value=chosen;
      refreshLibrary(index);
    });
    form.addEventListener('submit',e=>{
      e.preventDefault();
      const cfg=capture();if(!cfg||!fonts().includes(cfg.font)){error('문구·글꼴·길이를 확인하세요.','Check the title, font and duration.');return;}
      if(add({...recipes[cfg.recipe](),text:cfg.text,fontFamily:cfg.font,color:cfg.color,duration:cfg.duration}))dialog.close();
      else error('편집 가능한 영상 트랙과 재생 위치를 확인하세요.','Check the editable video track and playhead position.');
    });
  }
  window.CutStudioTitleMotion={mount};
})();
