(() => {
  'use strict';
  const PROFILE='bottom-first-pair-v1', LIMIT=8*1024*1024, MIME='image/vnd.adobe.photoshop';
  const words={ko:{open:'호환 PSD 자산 쌍',help:'타임라인이 아닌 같은 크기의 등록 PNG 두 장을 교환합니다. 아래(배경)부터 위(전경) 순서의 전용 형식입니다. 기존 PSD의 레이어 순서를 자동 변경하지 않습니다. Photoshop 전체 호환은 아닙니다.',
    base:'아래 배경 PNG',top:'위 전경 PNG',baseName:'배경 레이어 이름',topName:'전경 레이어 이름',smart:'위 PNG를 내장 스마트 소스로 저장',refresh:'자산 목록 새로고침',export:'PSD 자산 쌍 미리 확인 후 저장',import:'이 전용 PSD 자산 쌍 가져오기',file:'아래→위 순서 PSD 파일',choose:'선택하세요',
    scope:'같은 크기(각 변 512픽셀 이하), 불투명 배경 + 불투명/이진 알파 전경만 지원합니다. 정확한 sRGB PNG와 픽셀 조건은 서버가 확인합니다.',
    exportConfirm:'선택한 PNG 두 장을 아래→위 순서 PSD로 저장할까요? 원본과 프로젝트 타임라인은 변경하지 않습니다.',
    importConfirm:'이 파일이 아래→위 순서 전용 형식인지 확인하세요. 기존 위→아래 순서의 PSD라면 일반 가져오기를 사용하세요. 등록 PNG 두 장만 추가하며 타임라인은 변경하지 않습니다.',
    exportDone:'호환 PSD 자산 쌍을 저장했어요.',importDone:'PNG 두 장을 현재 프로젝트 미디어에 추가했어요. 레이어 순서는 아래 0, 위 1이며 타임라인은 변경하지 않았어요.',cancel:'작업을 취소했어요.',bad:'정확한 전용 PNG/PSD 조건을 확인하지 못했어요. 입력과 이름을 다시 확인해 주세요.',stale:'선택이나 프로젝트 미디어가 바뀌었어요. 다시 선택해 진행하세요.',registered:'서버에서 PNG가 등록됐을 수 있지만 현재 프로젝트에는 추가하지 않았어요. 프로젝트와 미디어 상태를 확인하세요.',capacity:'프로젝트 미디어 공간이 두 장 이상 필요해요.',smartMode:'내장 스마트 PNG',ordinaryMode:'일반 PNG'},
    en:{open:'Compatible PSD asset pair',help:'Exchange two registered, same-size PNGs, not the timeline. This explicit format stores bottom (base) before top (foreground). It does not reinterpret existing PSD order or claim full Photoshop support.',
      base:'Bottom base PNG',top:'Top foreground PNG',baseName:'Base layer name',topName:'Top layer name',smart:'Embed top PNG as smart source',refresh:'Refresh assets',export:'Preview and save PSD asset pair',import:'Import this explicit PSD asset pair',file:'Bottom-first PSD file',choose:'Select…',
      scope:'Same size (max 512 pixels each side), opaque base and opaque/binary-alpha top only. The server verifies exact sRGB PNG and pixel conditions.',
      exportConfirm:'Save the selected two PNGs as a bottom-first PSD? Original assets and the project timeline are unchanged.',
      importConfirm:'Confirm this file uses the explicit bottom-first format. Use ordinary import for existing top-first PSDs. Adds two registered PNG assets only, not timeline clips.',
      exportDone:'Saved the compatible PSD asset pair.',importDone:'Added two PNGs to project media. Layer order is bottom 0, top 1; timeline unchanged.',cancel:'Cancelled.',bad:'The exact PNG/PSD profile could not be verified. Check the inputs and names.',stale:'Selection or project media changed. Select the assets again.',registered:'The server may have registered PNGs, but they were not added to this project. Check project and media state.',capacity:'The project needs room for two more media assets.',smartMode:'Embedded smart PNG',ordinaryMode:'Ordinary PNG'}};
  const exactKeys=(v,keys)=>v!==null&&typeof v==='object'&&!Array.isArray(v)&&Object.keys(v).sort().join('|')===[...keys].sort().join('|');
  const idOK=id=>typeof id==='string'&&/^[0-9a-f]{32}$/.test(id);
  const nameOK=s=>typeof s==='string'&&s.length>=1&&s.length<=65&&s.trim()===s&&!/^[.]|[.]$|[\\/:]/u.test(s)&&[...s].every(ch=>ch===' '||!/[\p{C}\p{Z}]/u.test(ch));
  const sizeOK=n=>Number.isSafeInteger(n)&&n>=1&&n<=512;
  const eligible=a=>a&&idOK(a.id)&&a.url==='/media/'+a.id&&a.type==='image'&&a.hasAudio===false&&typeof a.name==='string'&&/\.png$/i.test(a.name)&&sizeOK(a.width)&&sizeOK(a.height)&&!['previewUrl','previewFilename','colorConversion','nativeHdr10'].some(k=>k in a);
  const candidate=a=>({id:a.id,name:a.name,width:a.width,height:a.height,url:a.url});
  const digestOK=s=>typeof s==='string'&&/^[0-9a-f]{64}$/.test(s);
  function reportOK(r,w,h,smart){return exactKeys(r,['profile','width','height','layerCount','wireOrder','smartTop'])&&r.profile===PROFILE&&sizeOK(r.width)&&sizeOK(r.height)&&r.width===w&&r.height===h&&r.layerCount===2&&Array.isArray(r.wireOrder)&&r.wireOrder.length===2&&r.wireOrder[0]==='base'&&r.wireOrder[1]==='top'&&typeof r.smartTop==='boolean'&&r.smartTop===smart;}
  function previewOK(v,w,h,smart){return exactKeys(v,['digest','report'])&&digestOK(v.digest)&&reportOK(v.report,w,h,smart);}
  function importOK(v,preview){return exactKeys(v,['mode','report','layers'])&&v.mode===PROFILE&&reportOK(v.report,preview.width,preview.height,preview.smartTop)&&Array.isArray(v.layers)&&v.layers.length===2&&v.layers.every((row,i)=>exactKeys(row,['name','asset','visible','opacity','originalLayerIndex','smartSource'])&&nameOK(row.name)&&row.originalLayerIndex===i&&row.visible===true&&row.opacity===1&&row.smartSource===(i===1&&preview.smartTop)&&eligible(row.asset)&&row.asset.width===preview.width&&row.asset.height===preview.height&&row.asset.name===row.name+'.png'&&row.asset.duration===5)&&v.layers[0].name!==v.layers[1].name&&v.layers[0].asset.id!==v.layers[1].asset.id;}
  function mount({notify,getContext,addAssets}){
    const toolbar=document.querySelector('.media-toolbar');if(!toolbar||document.getElementById('psd-bottom-first-pair'))return;
    const en=()=>document.documentElement.lang==='en', label=()=>words[en()?'en':'ko'];
    function make(tag,id){const e=document.createElement(tag);e.id=id;return e;}
    const details=make('details','psd-bottom-first-pair'),summary=make('summary','psd-bottom-first-summary'),help=make('p','psd-bottom-first-help'),scope=make('p','psd-bottom-first-scope');
    const base=make('select','psd-bottom-first-base'),top=make('select','psd-bottom-first-top'),bn=make('input','psd-bottom-first-base-name'),tn=make('input','psd-bottom-first-top-name'),smart=make('input','psd-bottom-first-smart'),file=make('input','psd-bottom-first-file');
    const controls={base,top,baseName:bn,topName:tn,smart,file};
    bn.type=tn.type='text';bn.maxLength=tn.maxLength=65;smart.type='checkbox';file.type='file';file.accept='.psd,'+MIME;
    const labels={};for(const [key,input] of Object.entries(controls)){const l=make('label','psd-bottom-first-label-'+key);l.htmlFor=input.id;labels[key]=l;}
    const refreshButton=make('button','psd-bottom-first-refresh'),exportButton=make('button','psd-bottom-first-export'),importButton=make('button','psd-bottom-first-import');
    for(const b of [refreshButton,exportButton,importButton])b.type='button';
    details.append(summary,help,scope);for(const key of ['base','baseName','top','topName','smart'])details.append(labels[key],controls[key]);
    details.append(refreshButton,exportButton,labels.file,file,importButton);toolbar.after(details);
    let busy=false;
    function context(){const c=getContext();if(!c||typeof c.id!=='string'||!Array.isArray(c.assets)||c.assets.length>500)throw Error();return c;}
    function inventory(c){return c.assets.filter(eligible).filter((a,i,all)=>all.findIndex(b=>b.id===a.id)===i);}
    function selected(){const c=context(),assets=inventory(c),a=assets.find(x=>x.id===base.value),b=assets.find(x=>x.id===top.value);if(!a||!b||a.id===b.id||a.width!==b.width||a.height!==b.height||!nameOK(bn.value)||!nameOK(tn.value)||bn.value===tn.value)throw Error();
      const req={profile:PROFILE,base:{assetId:a.id,name:bn.value},top:{assetId:b.id,name:tn.value},smartTop:smart.checked===true};
      return {req,w:a.width,h:a.height,stamp:JSON.stringify([c.id,candidate(a),candidate(b),req])};}
    function current(stamp){try{return selected().stamp===stamp;}catch{return false;}}
    function importStamp(c){return JSON.stringify([c.id,c.assets.map(a=>a.id)]);}
    function currentImport(stamp,original){try{return importStamp(context())===stamp&&file.files?.[0]===original;}catch{return false;}}
    function fill(select,assets){const old=select.value;select.replaceChildren();const empty=document.createElement('option');empty.value='';empty.textContent=label().choose;select.append(empty);
      for(const a of assets){const o=document.createElement('option');o.value=a.id;o.textContent=`${a.name} (${a.width}×${a.height})`;select.append(o);}
      select.value=assets.some(a=>a.id===old)?old:'';}
    function refresh(){let assets=[];try{assets=inventory(context());}catch{}fill(base,assets);fill(top,assets);}
    function localize(){const l=label();summary.textContent=l.open;help.textContent=l.help;scope.textContent=l.scope;for(const k of Object.keys(labels))labels[k].textContent=l[k];refreshButton.textContent=l.refresh;exportButton.textContent=l.export;importButton.textContent=l.import;refresh();}
    function lock(value){busy=value;for(const input of [...Object.values(controls),refreshButton,exportButton,importButton])input.disabled=value;}
    details.addEventListener('toggle',()=>{if(details.open&&!busy)refresh();});refreshButton.addEventListener('click',()=>{if(!busy)refresh();});
    base.addEventListener('change',()=>{if(!bn.value){const a=inventory(context()).find(x=>x.id===base.value);const name=a?.name.replace(/\.png$/i,'');if(nameOK(name))bn.value=name;}});
    top.addEventListener('change',()=>{if(!tn.value){const a=inventory(context()).find(x=>x.id===top.value);const name=a?.name.replace(/\.png$/i,'');if(nameOK(name))tn.value=name;}});
    const stale=()=>{throw Error('stale');};
    async function jsonPreview(response){if(response.status!==409)throw Error();return await response.json();}
    exportButton.addEventListener('click',async()=>{
      if(busy)return;lock(true);
      try{
        const s=selected(),headers={'X-Cut-Studio':'local','Content-Type':'application/json'};
        const call=body=>fetch('/api/psd/export-bottom-first-pair',{method:'POST',headers,body:JSON.stringify(body)});
        const p=await jsonPreview(await call(s.req));if(!previewOK(p,s.w,s.h,s.req.smartTop))throw Error();if(!current(s.stamp))stale();
        const l=label(),accept=window.confirm(`${l.exportConfirm}\n${l.base}: ${s.req.base.name}\n${l.top}: ${s.req.top.name}\n${s.w}×${s.h} · ${s.req.smartTop?l.smartMode:l.ordinaryMode}`);
        if(!accept){notify(label().cancel);return;}if(!current(s.stamp))stale();
        const response=await call({...s.req,confirmationDigest:p.digest});if(response.status!==200||response.headers.get('Content-Type')!==MIME)throw Error();if(!current(s.stamp))stale();
        const blob=await response.blob();if(blob.size<32||blob.size>LIMIT||blob.type!==MIME)throw Error();
        const magic=new Uint8Array(await blob.slice(0,6).arrayBuffer());if(magic.length!==6||magic.some((v,i)=>v!==[56,66,80,83,0,1][i]))throw Error();if(!current(s.stamp))stale();
        const url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='cut-studio-bottom-first-pair.psd';try{a.click();}finally{setTimeout(()=>URL.revokeObjectURL(url),1500);}
        notify(label().exportDone);
      }catch(e){notify(e?.message==='stale'?label().stale:label().bad,true);}finally{lock(false);refresh();}
    });
    importButton.addEventListener('click',async()=>{
      if(busy)return;lock(true);let confirmed=false;
      try{
        const c=context(),original=file.files?.[0];if(c.assets.length>498){notify(label().capacity,true);return;}
        if(!original||typeof original.name!=='string'||! /\.psd$/i.test(original.name)||!Number.isSafeInteger(original.size)||original.size<32||original.size>LIMIT)throw Error();
        const stamp=importStamp(c),previousIds=c.assets.map(a=>a.id),headers={'X-Cut-Studio':'local','Content-Type':'application/octet-stream','X-PSD-Wire-Order':PROFILE,'X-PSD-Max-Layers':'2'};
        const call=extra=>fetch('/api/psd/bottom-first-pair',{method:'POST',headers:{...headers,...extra},body:original});
        const p=await jsonPreview(await call({}));if(!previewOK(p,p?.report?.width,p?.report?.height,p?.report?.smartTop))throw Error();if(!currentImport(stamp,original))stale();
        const l=label();if(!window.confirm(`${l.importConfirm}\n${p.report.width}×${p.report.height} · ${p.report.smartTop?l.smartMode:l.ordinaryMode}`)){notify(label().cancel);return;}
        if(!currentImport(stamp,original))stale();confirmed=true;
        const response=await call({'X-PSD-Confirm-Loss':'1','X-PSD-Bottom-First-Digest':p.digest});if(response.status!==201)throw Error();
        const result=await response.json();if(!importOK(result,p.report)||!currentImport(stamp,original))throw Error();
        const assets=result.layers.map(({asset:a})=>({id:a.id,name:a.name,type:a.type,duration:a.duration,width:a.width,height:a.height,hasAudio:a.hasAudio,url:a.url}));
        if(!addAssets(assets,c.id,previousIds))throw Error();
        confirmed=false;file.value='';refresh();base.value=assets[0].id;top.value=assets[1].id;bn.value=result.layers[0].name;tn.value=result.layers[1].name;smart.checked=p.report.smartTop;notify(label().importDone);
      }catch(e){notify(confirmed?label().registered:e?.message==='stale'?label().stale:label().bad,true);}finally{lock(false);refresh();}
    });
    new MutationObserver(localize).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});localize();
  }
  window.CutStudioPSDBottomFirstPair={mount};
})();
