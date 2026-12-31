// Project profile: what the project uses, named profiles for new projects, and what a later change would affect.
(() => {
  'use strict';
  // The sizes and frame rates the server accepts. Pixels are square and scanning is progressive throughout.
  const SIZES=Object.freeze(['1920x1080','1080x1920','1080x1080','1280x720','720x1280','720x720','2560x1440','3840x2160','2160x3840']),RATES=Object.freeze([24,25,30,50,60]);
  const MAX=30,KEY='cutStudioProfiles';
  function ratio(width,height){let a=width,b=height;while(b)[a,b]=[b,a%b];return width/a+':'+height/a;}
  const title=value=>Array.from(String(value??'').replace(/[\p{C}\p{Z}]+/gu,' ').trim()).slice(0,40).join('').trim();
  const known=p=>!!p&&typeof p==='object'&&SIZES.includes(p.width+'x'+p.height)&&RATES.includes(p.fps);
  // Stored text may be old or damaged: only complete, supported and differently named profiles are used.
  function read(raw){
    let rows;try{rows=JSON.parse(raw);}catch{return [];}
    const names=new Set();
    return (Array.isArray(rows)?rows:[]).filter(p=>known(p)&&typeof p.name==='string'&&p.name&&p.name===title(p.name)&&!names.has(p.name)&&names.add(p.name))
      .slice(0,MAX).map(({name,width,height,fps})=>({name,width,height,fps}));
  }
  // Keyframes are lists (`motionKeys`, an effect's `keyframes`) or one list per property (`transformKeys`).
  const points=value=>Array.isArray(value)?value.length:value&&typeof value==='object'?Object.values(value).reduce((n,v)=>n+points(v),0):0;
  // Clips and keyframes whose place or time depends on the size and frame rate of the project.
  function impact(project){
    let keyframes=0;
    const walk=value=>{
      if(Array.isArray(value))value.forEach(walk);
      else if(value&&typeof value==='object')for(const [k,v] of Object.entries(value)){if(/key(s|frames)$/i.test(k))keyframes+=points(v);else walk(v);}
    };
    walk(project.clips);
    const timed=project.clips.length+(project.markers?.length??0)+(project.projectNotes?.length??0)+Object.keys(project.sourceMarkers??{}).length+Object.keys(project.exportRange??{}).length+(project.subclips?.length??0);
    return {clips:project.clips.length,keyframes,free:project.version===1&&!timed};
  }
  const api=Object.freeze({SIZES,RATES,ratio,title,read,impact});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  const F=window.CutStudioFeatures;
  F.register('project-profile',host=>{
    const {node,button,field,input,select,actions,dialog,onLanguage}=F.ui,text=host.text;
    const load=()=>{try{return read(localStorage.getItem(KEY));}catch{return [];}};
    const facts=p=>`${p.width} × ${p.height} · ${ratio(p.width,p.height)} · ${p.fps} fps`;
    const form=document.getElementById('new-project-form'),size=form?.elements.profile,rate=form?.elements.fps;
    // Saved profiles are offered where a project is made; choosing one also sets its frame rate.
    function offer(){
      if(!size)return;
      size.querySelector('optgroup')?.remove();
      const rows=load();if(!rows.length)return;
      const group=node('optgroup');group.label=text('저장된 프로필','Saved profiles');
      for(const p of rows){const o=node('option',null,p.name+' · '+facts(p));o.value=p.width+'x'+p.height;o.dataset.fps=p.fps;group.append(o);}
      size.append(group);
    }
    size?.addEventListener('change',()=>{const fps=size.selectedOptions[0]?.dataset.fps;if(fps)rate.value=fps;});
    function store(rows,ko,en){
      try{localStorage.setItem(KEY,JSON.stringify(rows));}catch{panel.say(text('이 브라우저에 프로필을 저장하지 못했어요.','This browser could not store the profile.'),true);return;}
      offer();panel.refresh();panel.say(text(ko,en));
    }
    function start(p){
      panel.close();document.getElementById('project-new')?.click();
      if(!document.getElementById('new-overlay')?.open||!size)return;
      const at=[...size.options].findIndex(o=>o.dataset.fps===String(p.fps)&&o.textContent.startsWith(p.name+' · '));
      if(at>=0)size.selectedIndex=at;rate.value=p.fps;form.elements.name.focus();
    }
    function use(p){
      const {width,height,fps}=p;
      if(host.busy||!impact(host.project).free)return;
      host.stop();host.mutate(()=>Object.assign(host.project,{width,height,fps}),['프로젝트 프로필 적용','Apply project profile']);
      panel.refresh();panel.say(text(`"${p.name}" 프로필을 적용했어요. 실행 취소로 되돌릴 수 있어요.`,`Applied "${p.name}". Undo brings the old settings back.`));
    }
    const panel=dialog({id:'project-profile',ko:'프로젝트 프로필',en:'Project profile',build(body){
      const project=host.project,rows=load(),{clips,keyframes,free}=impact(project),now=node('fieldset'),saved=node('ul'),add=node('fieldset');
      now.append(node('legend',null,text('지금 프로젝트','This project')),node('p',null,facts(project)+' · '+text('정사각 픽셀(1:1) · 프로그레시브','square pixels (1:1) · progressive')),
        node('p',null,free?text('빈 프로젝트라서 아래 프로필을 바로 적용할 수 있어요.','This project is empty, so a profile below can be applied to it.')
          :text(`크기나 프레임 속도를 바꾸면 클립 ${clips}개와 키프레임 ${keyframes}개의 위치와 시간이 달라져요. 그래서 이 프로젝트에는 적용하지 않고 새 프로젝트로 시작해요.`,
            `A different size or frame rate would shift ${clips} clips and ${keyframes} keyframes, so a profile starts a new project instead of changing this one.`)),
        node('p',null,text('지원하지 않아요: 4:3 화면, 23.976·29.97·59.94 fps, 50i 같은 인터레이스, 정사각이 아닌 픽셀. 이런 원본도 가져올 수 있지만 출력은 위 형식으로 만들어요.',
          'Not supported: 4:3 frames, 23.976, 29.97 and 59.94 fps, interlaced video such as 50i, and non-square pixels. Such sources can be imported, but the output uses the format above.')));
      saved.setAttribute('aria-label',text('저장된 프로필','Saved profiles'));
      for(const p of rows){
        const item=node('li'),grow=node('div','grow'),make=button(text('새 프로젝트','New project'),()=>start(p)),apply=button(text('적용','Apply'),()=>use(p),{disabled:!free||host.busy}),
          gone=button(text('삭제','Delete'),()=>store(rows.filter(x=>x!==p),'프로필을 삭제했어요.','Profile deleted.'),{danger:true});
        grow.append(node('strong',null,p.name),node('div',null,facts(p)));
        for(const b of [make,apply,gone])b.setAttribute('aria-label',b.textContent+': '+p.name);
        item.append(grow,make,apply,gone);saved.append(item);
      }
      if(!rows.length)saved.append(node('li',null,text('저장된 프로필이 없어요.','No saved profiles.')));
      const name=input('text','',{maxLength:40}),frame=select(SIZES.map(v=>{const [w,h]=v.split('x').map(Number);return [v,`${w} × ${h} (${ratio(w,h)})`];}),project.width+'x'+project.height),fps=select(RATES.map(v=>[String(v),v+' fps']),String(project.fps));
      add.append(node('legend',null,text('프로필 저장','Save a profile')),field(text('이름','Name'),name),field(text('화면 크기','Frame size'),frame),field(text('프레임 속도','Frame rate'),fps),
        actions(button(text('저장','Save'),()=>{
          const label=title(name.value),[width,height]=frame.value.split('x').map(Number);
          if(!label){panel.say(text('프로필 이름을 입력하세요.','Enter a profile name.'),true);name.focus();return;}
          const others=rows.filter(p=>p.name!==label);
          if(others.length>=MAX){panel.say(text(`프로필은 ${MAX}개까지 저장할 수 있어요.`,`You can save up to ${MAX} profiles.`),true);return;}
          store([...others,{name:label,width,height,fps:Number(fps.value)}],others.length===rows.length?'프로필을 저장했어요.':'같은 이름의 프로필을 바꿨어요.',others.length===rows.length?'Profile saved.':'Replaced the profile of that name.');
        },{primary:true})));
      body.append(now,saved,add);
    }});
    const manage=button('',()=>{document.getElementById('new-overlay')?.close();panel.open();});manage.id='project-profile-open';
    form?.querySelector('.form-actions')?.prepend(manage);
    F.on('loaded',()=>{if(panel.isOpen)panel.refresh();});
    // The editor offers the profile of a first source to an empty project. With clips in place it only says what a change would affect.
    let seen={generation:null,videos:0};
    F.on('assets',()=>{
      const all=host.project.assets.filter(a=>a.type==='video'),before=seen;seen={generation:host.generation,videos:all.length};
      if(before.generation===seen.generation&&!before.videos&&all.length===1&&host.project.clips.length&&!host.future.length)void compare(all[0]);
    });
    async function compare(asset){
      const {generation}=host;let profile;
      // The server answers only for a source whose size and constant frame rate it has checked.
      try{({profile}=await host.json('/api/assets/source-profile-suggestion',{assetId:asset.id}));}catch{return;}
      const p=host.project;
      if(host.generation!==generation||!known(profile)||['width','height','fps'].every(k=>p[k]===profile[k]))return;
      const {clips,keyframes}=impact(p);
      host.notify(text(`첫 원본은 ${facts(profile)}, 이 프로젝트는 ${facts(p)}예요. 맞추면 클립 ${clips}개와 키프레임 ${keyframes}개의 위치와 시간이 달라져서 바꾸지 않았어요. 원본에 맞추려면 '프로젝트 프로필'에서 새 프로젝트로 시작하세요.`,
        `The first source is ${facts(profile)}, this project is ${facts(p)}. Matching it would shift ${clips} clips and ${keyframes} keyframes, so nothing was changed. To match the source, start a new project from "Project profile".`));
    }
    onLanguage(()=>{manage.textContent=text('프로필 관리','Manage profiles');offer();});
    manage.textContent=text('프로필 관리','Manage profiles');offer();
    F.command({id:'project.profile',ko:'프로젝트 프로필',en:'Project profile',group:'project',keywords:'profile resolution fps size 프로필 해상도 프레임 속도',run:()=>panel.open()});
  });
})();
