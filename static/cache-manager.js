// Cache manager: sizes per kind, a list before every deletion, limits and regeneration.
// The server decides what may be deleted (cache_manager.py); this window only shows and asks.
(()=>{
  'use strict';
  const GIB=1024**3;
  function bytes(value){
    const units=['B','KB','MB','GB','TB'];let n=Math.max(0,value),i=0;
    while(n>=1024&&i<units.length-1){n/=1024;i++;}
    return (i===0||n>=100?Math.round(n):Math.round(n*10)/10)+' '+units[i];
  }
  const LIMITS=[1,2,5,10,20,50,100,200];
  // A stored limit that is not one of the usual steps stays selectable.
  const limitRows=value=>[...new Set([...LIMITS.map(n=>n*GIB),...(value?[value]:[])])].sort((a,b)=>a-b);
  const total=(items,ids)=>items.filter(i=>ids.has(i.id)).reduce((n,i)=>n+i.bytes,0);
  const api=Object.freeze({bytes,limitRows,total,GIB});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}

  const F=window.CutStudioFeatures,ui=F.ui,pick=(ko,en)=>ui.pick([ko,en]);
  const KINDS={proxies:['프록시','Proxies'],previews:['미리보기 렌더 캐시','Rendered previews'],thumbnails:['썸네일','Thumbnails'],waveforms:['파형 (메모리)','Waveforms (memory)'],temporary:['중단된 작업의 임시 파일','Leftovers of stopped jobs']};
  const KEPT={originals:['원본 미디어','Original media'],importPreviews:['가져오기 재생본','Import playback copies'],projects:['프로젝트','Projects'],recovery:['복구 사본','Recovery copies'],exports:['내보낸 파일','Exports']};
  const REBUILD={thumbnails:['화면에 다시 보일 때 자동으로 만들어져요.','Made again when they are shown.'],waveforms:['타임라인을 다시 그릴 때 자동으로 만들어져요.','Made again when the timeline is drawn.']};
  F.register('cache-manager',host=>{
    let state=null,list=null,chosen=new Set(),confirming=null,busy=false,note='',removed=[];
    const name=(kind,item)=>{
      const asset=host.project.assets.find(a=>a.id===item.id);
      if(asset)return asset.name;
      return kind==='previews'?pick('미리보기 조각 ','Preview segment ')+item.id.slice(0,8):item.name;
    };
    const inProject=()=>host.project.assets.filter(a=>a.type==='video').map(a=>a.id);
    async function guarded(work){
      if(busy)return;
      busy=true;panel.refresh();
      try{await work();}catch(error){panel.say(error.message,true);}
      finally{busy=false;if(panel.isOpen)panel.refresh();}
    }
    const load=async()=>{state=await host.api('/api/x/cache/status');};
    const show=kind=>guarded(async()=>{list=await host.json('/api/x/cache/plan',{kind});chosen=new Set();confirming=null;removed=[];note='';});
    // The user approves exactly the list whose digest is sent; the server deletes nothing else.
    const prepare=()=>guarded(async()=>{
      const kind=list.kind;confirming=await host.json('/api/x/cache/plan',list.items.length?{kind,ids:[...chosen]}:{kind});
    });
    const remove=()=>guarded(async()=>{
      const kind=list.kind,result=await host.json('/api/x/cache/delete',{digest:confirming.digest});
      removed=kind==='proxies'?confirming.items.map(i=>i.id).filter(id=>inProject().includes(id)):[];
      confirming=null;chosen=new Set();applied(kind);
      note=pick(`${result.deleted}개, ${bytes(result.bytes)}를 지웠어요. 원본과 프로젝트는 그대로예요.`,`Deleted ${result.deleted} items, ${bytes(result.bytes)}. Originals and projects are unchanged.`)
        +(result.kept.length?' '+pick(`${result.kept.length}개는 남겼어요: `,`Kept ${result.kept.length}: `)+result.kept[0].reason:'');
      list=await host.json('/api/x/cache/plan',{kind});await load();
    });
    // Playback goes back to the originals at once when their proxies are gone.
    async function applied(kind){
      if(kind==='previews')window.CutStudioPreviewCache?.forget();
      if(kind==='proxies'){
        const left=(await host.api('/api/x/proxies/queue')).proxies;let changed=false;
        for(const asset of host.project.assets)if(asset.proxyUrl&&!left[asset.id]){delete asset.proxyUrl;changed=true;}
        if(changed){host.releaseAll();host.renderAssets();host.redraw();}
      }
    }
    const regenerate=()=>guarded(async()=>{
      if(list.kind==='previews'){F.run('preview-cache.all');note=pick('미리보기를 다시 렌더하고 있어요.','Rendering the previews again.');return;}
      const rows=await host.json('/api/proxy-batch',{assetIds:removed.slice(0,6)});
      removed=removed.slice(6);window.CutStudioProxyPolicy?.watch();
      note=pick(`프록시 ${rows.items.length}개를 다시 만들고 있어요.`,`Making ${rows.items.length} proxies again.`);
    });
    const saveLimit=(kind,value)=>guarded(async()=>{
      state.settings=await host.json('/api/x/cache/settings',{...state.settings,limits:{...state.settings.limits,[kind]:value}});
      const result=await host.json('/api/x/cache/enforce',{kind,keep:kind==='proxies'?inProject():[]});
      if(result.deleted)await applied(kind);
      note=result.deleted?pick(`오래 쓰지 않은 ${result.deleted}개, ${bytes(result.bytes)}를 정리했어요.`,`Removed ${result.deleted} least recently used items, ${bytes(result.bytes)}.`):
        result.over?pick('지금 프로젝트가 쓰는 파일만으로 한도를 넘어요. 더 지우지 않았어요.','The open project alone exceeds the limit. Nothing more was removed.'):pick('저장 한도를 바꿨어요.','The storage limit is set.');
      await load();
    });
    function limitField(kind,limit){
      const input=ui.select([['',pick('제한 없음','No limit')],...limitRows(limit).map(v=>[v,bytes(v)])],limit??'');
      input.setAttribute('aria-label',pick(KINDS[kind][0]+' 저장 한도',KINDS[kind][1]+' storage limit'));input.disabled=busy;
      input.addEventListener('change',()=>saveLimit(kind,input.value===''?null:Number(input.value)));
      return input;
    }
    function table(head,rows){
      const node=ui.node('table','cache-table'),top=ui.node('tr');
      for(const text of head){const th=ui.node('th',null,text);th.scope='col';top.append(th);}
      const body=ui.node('tbody'),thead=ui.node('thead');thead.append(top);
      for(const cells of rows){const tr=ui.node('tr');cells.forEach((cell,i)=>{const td=ui.node(i?'td':'th');if(!i)td.scope='row';td.append(cell);tr.append(td);});body.append(tr);}
      node.append(thead,body);return node;
    }
    function drawList(body){
      const kind=list.kind;body.append(ui.node('h3',null,ui.pick(KINDS[kind])+pick(' 목록',' list')));
      if(!list.count){body.append(ui.node('p',null,pick('지울 파일이 없어요.','There is nothing to delete.')));}
      else if(list.items.length){
        const box=ui.node('div','cache-list');box.tabIndex=0;box.setAttribute('role','group');box.setAttribute('aria-label',ui.pick(KINDS[kind]));
        for(const item of list.items){
          const check=ui.input('checkbox',chosen.has(item.id));check.disabled=busy;
          check.addEventListener('change',()=>{if(check.checked)chosen.add(item.id);else chosen.delete(item.id);confirming=null;panel.refresh();});
          box.append(ui.field(`${name(kind,item)} · ${bytes(item.bytes)} · ${new Date(item.used).toLocaleString()}`,check,{inline:true}));
        }
        body.append(box);
        if(list.count>list.items.length)body.append(ui.node('p',null,pick(`큰 것부터 ${list.items.length}개만 보여요. 전체는 ${list.count}개예요.`,`Showing the largest ${list.items.length} of ${list.count}.`)));
      }
      const all=chosen.size===new Set(list.items.map(i=>i.id)).size;
      const actions=[];
      if(list.items.length)actions.push(ui.button(all?pick('선택 해제','Select none'):pick('모두 선택','Select all'),()=>{chosen=new Set(all?[]:list.items.map(i=>i.id));confirming=null;panel.refresh();},{disabled:busy}));
      if(list.count)actions.push(ui.button(list.items.length?pick(`선택한 ${chosen.size}개 삭제…`,`Delete ${chosen.size} selected…`):pick('비우기…','Clear…'),prepare,{disabled:busy||!!list.items.length&&!chosen.size}));
      if(kind==='previews'||removed.length)actions.push(ui.button(pick('다시 만들기','Make again'),regenerate,{disabled:busy}));
      body.append(ui.actions(...actions));
      if(REBUILD[kind])body.append(ui.node('p',null,ui.pick(REBUILD[kind])));
      if(confirming){
        const box=ui.node('div','cache-confirm');box.setAttribute('role','alert');
        box.append(ui.node('p',null,pick(`${confirming.count}개, ${bytes(confirming.bytes)}를 지워요. 원본, 프로젝트, 내보낸 파일은 지우지 않아요.`,`This deletes ${confirming.count} items, ${bytes(confirming.bytes)}. Originals, projects and exports stay.`)),
          ui.actions(ui.button(pick('삭제','Delete'),remove,{danger:true,disabled:busy}),ui.button(pick('취소','Cancel'),()=>{confirming=null;panel.refresh();},{disabled:busy})));
        body.append(box);
      }
    }
    const panel=ui.dialog({id:'cache-manager-dialog',ko:'캐시 관리',en:'Cache manager',wide:true,onClose(){list=null;confirming=null;removed=[];note='';},build(body){
      if(!state){body.append(ui.node('p',null,pick('용량을 세고 있어요…','Counting sizes…')));return;}
      const sum=state.kinds.filter(k=>k.kind!=='waveforms').reduce((n,k)=>n+k.bytes,0);
      body.append(ui.node('p',null,pick(`지울 수 있는 캐시 ${bytes(sum)}, 디스크 여유 ${bytes(state.free)}`,`${bytes(sum)} of removable caches, ${bytes(state.free)} free on disk`)));
      body.append(table([pick('종류','Kind'),pick('개수','Count'),pick('크기','Size'),pick('저장 한도','Limit'),pick('정리','Clean')],
        state.kinds.map(k=>[ui.pick(KINDS[k.kind]),String(k.count),bytes(k.bytes),k.kind in state.settings.limits?limitField(k.kind,k.limit):'–',
          ui.button(pick('목록 보기','Show list'),()=>show(k.kind),{disabled:busy})])));
      body.append(ui.node('p',null,pick('한도를 넘으면 가장 오래 쓰지 않은 것부터 지워요. 열린 프로젝트의 프록시는 남겨요.','Over the limit, the least recently used items go first. Proxies of the open project stay.')));
      if(list)drawList(body);
      body.append(ui.node('h3',null,pick('지우지 않는 파일','Files that are never deleted')),table([pick('종류','Kind'),pick('개수','Count'),pick('크기','Size')],
        Object.entries(state.protected).map(([k,v])=>[ui.pick(KEPT[k]),String(v.count),bytes(v.bytes)])));
      if(note)panel.say(note);
    }});
    ui.style('cache-manager',`
.cache-table{width:100%;border-collapse:collapse;font-size:12px}
.cache-table :is(th,td){padding:5px 8px;border-bottom:1px solid #3a3d49;text-align:start;font-weight:400}
.cache-table thead th{color:var(--muted,#a8acba)}
.cache-list{max-height:240px;overflow:auto;display:grid;gap:4px;border:1px solid #3a3d49;border-radius:8px;padding:8px}
.cache-list:focus-visible{outline:2px solid var(--accent);outline-offset:2px}
.cache-confirm{border:1px solid #a85a55;border-radius:8px;padding:10px 12px}`);
    function open(){state=null;panel.open();guarded(load);}
    F.command({id:'cache-manager.open',ko:'캐시 관리',en:'Cache manager',group:'project',keywords:'cache storage proxy preview thumbnail waveform 용량 정리 프록시 썸네일 파형',run:open});
    window.CutStudioCacheManager=Object.freeze({open,bytes});
  });
})();
