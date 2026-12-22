'use strict';
(() => {
  const $=id=>document.getElementById(id);
  const localized={title:'Nested Editor (Experimental)',description:'Separate single-track editor for still PNGs only. No video or audio. Ordinary projects are untouched; work files refer to original media on this Mac.',new:'New from PNG',open:'Open nested file',save:'Save work file',sequence:'Sequence',add:'Register PNG',apply:'Apply to selected sequence',item:'Item',start:'Start frame',source:'Source frame',length:'Length (frames)',media:'Media',duration:'Sequence length',frame:'Parent preview frame',export:'Export validated state to MP4',download:'Download MP4',play:'Play parent',publish:'Save as new protected project',native:'Open protected viewer'};
  let chosen='',recipe=null,snapshot=null,revision='',busy=false,pending=false,dirty=false,stamp=0,assetIds=[],liveUrl=null,playing=0;
  const images=new Map();
  const en=()=>$('language').value==='en';
  const t=(ko,english)=>en()?english:ko;
  function text(id,message){$(id).textContent=message;}
  function language(){
    document.documentElement.lang=$('language').value;
    document.querySelectorAll('[data-i18n]').forEach(el=>{
      if(!el.dataset.ko)el.dataset.ko=el.textContent;
      el.textContent=en()?localized[el.dataset.i18n]:el.dataset.ko;
    });
  }
  $('language').value=localStorage.getItem('cutStudioLanguage')==='en'?'en':'ko';
  $('language').onchange=()=>{localStorage.setItem('cutStudioLanguage',$('language').value);language();};language();
  function sync(){
    for(const id of ['new','open'])$(id).disabled=busy;
    for(const id of ['add','node','apply','duration'])$(id).disabled=busy||!recipe;
    $('items').querySelectorAll('input,select').forEach(el=>el.disabled=busy);
    for(const id of ['save','export','publish-native'])$(id).disabled=busy||!recipe||pending;
  }
  async function request(path,body,upload){
    const options={headers:{'X-Cut-Studio':'local'}};
    if(body!==undefined){
      options.method='POST';
      options.headers['Content-Type']=upload?'application/octet-stream':'application/json';
      if(upload)options.headers['X-Filename']=encodeURIComponent(body.name);
      options.body=upload?body:JSON.stringify(body);
    }
    const response=await fetch(path,options);
    const result=await response.json();
    if(!response.ok)throw Error(result.error||response.statusText);
    return result;
  }
  function action(run){
    if(busy)return;
    busy=true;sync();text('status','');
    return Promise.resolve().then(run).catch(e=>text('status',e.message)).finally(()=>{busy=false;sync();});
  }
  function labeledNumber(value,label,min=0){
    const input=document.createElement('input');input.type='number';input.step='1';input.min=min;
    input.value=value;input.setAttribute('aria-label',label);return input;
  }
  function cell(tr,content){
    const c=tr.insertCell();
    if(typeof content==='string')c.textContent=content;
    else c.append(content);
  }
  const selected=()=>recipe.graph.nodes.find(n=>n.id===$('node').value);
  function remember(){
    pending=true;$('output').hidden=true;sync();
    text('status',t('아직 적용되지 않은 수정이 있어요.','Unapplied edits.'));
  }
  function selectRows(){
    const node=selected();$('duration').value=node.durationFrames;
    $('items').replaceChildren();
    for(const item of node.items){
      const r=$('items').insertRow();r.dataset.item=item.id;
      cell(r,item.kind==='sequence'?item.id+' → '+item.sequenceId:item.id);
      for(const [k,label,min] of [['startFrame','start',0],['sourceFrame','source',0],['lengthFrames','length',1]]){
        const el=labeledNumber(item[k],item.id+' '+label,min);el.dataset.key=k;cell(r,el);
      }
      if(item.kind==='sequence')cell(r,'—');
      else{
        const sel=document.createElement('select');sel.dataset.key='assetId';sel.setAttribute('aria-label',item.id+' media');
        for(const id of assetIds)sel.add(new Option(snapshot.assets.find(a=>a.id===id)?.name||id,id));
        sel.value=item.assetId;cell(r,sel);
      }
    }
    sync();
  }
  function readRows(){
    const original=selected();
    return {...original,durationFrames:$('duration').valueAsNumber,
      items:original.items.map((item,i)=>{
        const changed={...item};
        for(const el of $('items').rows[i].querySelectorAll('[data-key]'))
          changed[el.dataset.key]=el.tagName==='INPUT'?el.valueAsNumber:el.value;
        return changed;
      })};
  }
  function frameMaximum(){
    return recipe.graph.nodes.find(n=>n.id===recipe.graph.rootId).durationFrames-1;
  }
  function stop(){
    if(playing)cancelAnimationFrame(playing);
    playing=0;text('play',t('상위 재생','Play parent'));
  }
  async function draw(){
    if(!snapshot)return;
    const current=++stamp,frame=$('frame').valueAsNumber,canvas=$('preview'),ctx=canvas.getContext('2d');
    ctx.fillStyle='#000';ctx.fillRect(0,0,canvas.width,canvas.height);canvas.dataset.frame='';
    if(!Number.isInteger(frame)||frame<0||frame>frameMaximum())return;
    const fps=snapshot.fps;
    const clip=snapshot.clips.find(c=>frame>=Math.round(c.start*fps)&&frame<Math.round((c.start+c.duration)*fps));
    if(clip){
      const asset=snapshot.assets.find(a=>a.id===clip.assetId);
      if(!asset)return;
      let img=images.get(asset.id);
      if(!img){img=new Image();img.src='/media/'+encodeURIComponent(asset.id);images.set(asset.id,img);}
      try{if(!img.complete||!img.naturalWidth)await img.decode();}
      catch{if(current===stamp)text('status',t('미리보기 PNG를 읽지 못했어요.','Could not decode the preview PNG.'));return;}
      if(current!==stamp)return;
      const scale=Math.min(canvas.width/img.naturalWidth,canvas.height/img.naturalHeight);
      const even=n=>Math.max(2,2*(n%1===.5?2*Math.round((n-.5)/2):Math.round(n)));
      const w=even(img.naturalWidth*scale/2),h=even(img.naturalHeight*scale/2);
      ctx.drawImage(img,(canvas.width-w)/2,(canvas.height-h)/2,w,h);
    }
    canvas.dataset.frame=String(frame);canvas.dataset.revision=revision;
  }
  function adopt(doc,result,preferred,unsaved){
    stop();images.clear();recipe=doc;snapshot=result.project;revision=result.graphRevision;assetIds=[...doc.assetIds];
    dirty=unsaved;pending=false;$('output').hidden=true;
    $('node').replaceChildren(...doc.graph.nodes.map(n=>new Option(n.id,n.id)));
    $('node').value=doc.graph.nodes.some(n=>n.id===preferred)?preferred:doc.graph.rootId;
    chosen=$('node').value;
    $('editor').hidden=false;$('preview').width=doc.width;$('preview').height=doc.height;
    $('frame').max=frameMaximum();
    if(!Number.isInteger($('frame').valueAsNumber)||$('frame').valueAsNumber>frameMaximum())$('frame').value=0;
    text('revision','rev '+revision.slice(0,12));selectRows();draw();
  }
  async function upload(file){
    if(!file||!/\.png$/i.test(file.name)||file.size===0||file.size>32*1024**2)
      throw Error(t('32MiB 이하의 정지 PNG를 선택하세요.','Select a still PNG up to 32 MiB.'));
    const signature=new Uint8Array(await file.slice(0,33).arrayBuffer());
    if(signature.length<33||![137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82].every((v,i)=>signature[i]===v)
      ||new DataView(signature.buffer).getUint32(16)>4096||new DataView(signature.buffer).getUint32(20)>4096)
      throw Error(t('최대 4096픽셀의 정지 PNG만 지원해요.','Only still PNGs up to 4096 pixels per side are supported.'));
    return (await request('/api/assets',file,true)).asset.id;
  }
  function guard(){return !(pending||dirty)||confirm(t('현재 작업을 저장하지 않고 바꿀까요?','Replace the unsaved work?'));}
  function fileAction(id,fn){
    $(id).onchange=()=>{
      const file=$(id).files[0];$(id).value='';
      if(file)action(()=>fn(file));
    };
  }
  fileAction('new',async file=>{
    if(!guard())return;
    const assetId=await upload(file);
    const child=(id,startFrame)=>({id,kind:'sequence',sequenceId:'child',startFrame,sourceFrame:0,lengthFrames:30});
    const doc={width:1280,height:720,assetIds:[assetId],graph:{version:1,fps:30,rootId:'parent',nodes:[
      {id:'parent',durationFrames:72,items:[child('instance-1',0),child('instance-2',42)]},
      {id:'child',durationFrames:30,items:[{id:'still-1',kind:'media',assetId,startFrame:0,sourceFrame:0,lengthFrames:30}]}
    ]}};
    adopt(doc,await request('/api/nested-preview',doc),'parent',true);
  });
  fileAction('open',async file=>{
    if(!guard())return;
    if(file.size>128*1024)throw Error(t('작업 파일이 너무 커요.','Work file is too large.'));
    const doc=JSON.parse(await file.text());
    adopt(doc,await request('/api/nested-preview',doc),'parent',false);
  });
  fileAction('add',async file=>{
    if(assetIds.length>=32)throw Error(t('PNG는 최대 32장까지 쓸 수 있어요.','Up to 32 PNGs are supported.'));
    const edited=readRows();
    const id=await upload(file);
    assetIds.push(id);selectRows();
    $('duration').value=edited.durationFrames;
    edited.items.forEach((item,i)=>{
      for(const el of $('items').rows[i].querySelectorAll('[data-key]'))el.value=item[el.dataset.key];
    });
    remember();
  });
  $('items').oninput=remember;
  $('duration').oninput=remember;
  $('frame').oninput=()=>{stop();draw();};
  $('play').onclick=()=>{
    if(playing){stop();return;}
    const field=$('frame'),end=frameMaximum();
    const start=Number.isInteger(field.valueAsNumber)&&field.valueAsNumber>=0&&field.valueAsNumber<end?field.valueAsNumber:0;
    const time=performance.now(),fps=snapshot.fps;
    text('play',t('일시 정지','Pause'));
    const tick=now=>{
      const frame=Math.min(end,start+Math.floor(Math.max(0,now-time)*fps/1000));
      if(field.valueAsNumber!==frame){field.value=frame;draw();}
      if(frame>=end)stop();
      else playing=requestAnimationFrame(tick);
    };
    playing=requestAnimationFrame(tick);
  };
  document.addEventListener('visibilitychange',()=>{if(document.hidden)stop();});
  $('node').onchange=()=>{
    if(pending&&!confirm(t('적용하지 않은 수정을 버릴까요?','Discard unapplied edits?'))){
      $('node').value=chosen;return;
    }
    chosen=$('node').value;pending=false;selectRows();
  };
  $('apply').onclick=()=>action(async()=>{
    const result=await request('/api/nested-edit',{recipe,expectedRevision:revision,node:readRows(),assetIds});
    adopt(result.recipe,result,selected().id,true);
    text('status',t('선택 시퀀스를 반영했어요.','Changes applied.'));
  });
  $('save').onclick=()=>{
    const link=document.createElement('a');
    liveUrl&&URL.revokeObjectURL(liveUrl);
    liveUrl=URL.createObjectURL(new Blob([JSON.stringify(recipe,null,2)],{type:'application/json'}));
    link.href=liveUrl;link.download='nested-'+revision.slice(0,12)+'.json';link.click();dirty=false;
  };
  $('publish-native').onclick=()=>action(async()=>{
    if(recipe.width!==1280||recipe.height!==720||recipe.graph.fps!==30)
      throw Error(t('보호 프로젝트는 720p30만 지원해요.','Protected projects require 720p30.'));
    const root=recipe.graph.nodes.find(n=>n.id===recipe.graph.rootId);
    const instances=root.items.filter(i=>i.kind==='sequence');
    if(!instances.length)throw Error(t('연결된 자식 시퀀스가 하나 이상 필요해요.','At least one linked child is required.'));
    const id='nest-native-'+crypto.randomUUID().replaceAll('-','');
    const trackId='nested-native-visual';
    const project={id,version:1,name:t('보호 중첩 프로젝트','Protected nested project'),width:1280,height:720,fps:30,
      tracks:[{id:trackId,name:'Nested',type:'visual'}],assets:recipe.assetIds.map(id=>({id})),
      clips:root.items.filter(i=>i.kind==='media').map(i=>({id:i.id,trackId,
        kind:'image',assetId:i.assetId,start:i.startFrame/30,duration:i.lengthFrames/30})),
      nestedTimeline:{version:1,projectId:id,trackId,fps:30,instances,
        children:recipe.graph.nodes.filter(n=>n.id!==root.id)}};
    await request('/api/nested-native/save',{project,expectedRevision:null});
    $('native-view-link').href='/nested-native-view.html?id='+encodeURIComponent(id);
    text('status',t('새 보호 프로젝트를 저장했어요. ‘보호 프로젝트 보기’를 누르세요.','Protected project saved. Open it in the protected viewer.'));
  });
  $('export').onclick=()=>action(async()=>{
    $('output').hidden=true;
    const {id}=await request('/api/render',{...snapshot,exportFormat:'mp4'});
    for(let i=0;i<600;i++){
      const r=await request('/api/render/'+encodeURIComponent(id));
      text('status',r.state==='complete'?t('MP4 저장 완료','MP4 ready'):t('내보내는 중…','Exporting…'));
      if(r.state==='failed'||r.state==='cancelled')throw Error(r.error||r.state);
      if(r.state==='complete'){
        const out=new URL(r.url,location.origin);
        if(out.origin!==location.origin||!out.pathname.startsWith('/exports/'))throw Error('Export URL');
        $('output').href=out.href;$('output').hidden=false;return;
      }
      await new Promise(resolve=>setTimeout(resolve,250));
    }
    throw Error(t('내보내기를 기다리는 시간이 지났어요.','Timed out waiting for export.'));
  });
  addEventListener('beforeunload',e=>{if(dirty||pending){e.preventDefault();e.returnValue=true;}});
})();
