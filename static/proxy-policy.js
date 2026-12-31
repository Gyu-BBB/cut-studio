// Proxy policy: which videos get a proxy automatically, the queue and its storage limit.
// Originals are only read.  Exports always use the originals.
(()=>{
  'use strict';
  const CODECS=['h264','hevc','prores','mpeg2video','unknown'],SIDES=[0,1280,1920,2560,3840];
  const codecOf=asset=>{const c=asset.sourceTechnical?.videoCodec;return CODECS.includes(c)?c:'unknown';};
  // Why the rule wants a proxy: resolution or codec, but only for clips of at least the minimum length.
  function reasons(asset,policy){
    if(asset?.type!=='video'||!((asset.duration||0)>=policy.seconds))return [];
    const found=[];
    if(policy.side&&Math.max(asset.width||0,asset.height||0)>=policy.side)found.push('side');
    if(policy.codecs.includes(codecOf(asset)))found.push('codec');
    return found;
  }
  // Up to six videos per request, never more than the queue can take.
  function nextBatch(assets,queue,policy){
    const waiting=new Set(queue.jobs.map(j=>j.assetId)),room=Math.min(6,queue.capacity);
    return assets.filter(a=>reasons(a,policy).length&&!queue.proxies[a.id]&&!waiting.has(a.id)&&!(a.id in queue.failures)).slice(0,Math.max(0,room)).map(a=>a.id);
  }
  const api=Object.freeze({CODECS,SIDES,codecOf,reasons,nextBatch});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}

  const F=window.CutStudioFeatures,ui=F.ui,pick=(ko,en)=>ui.pick([ko,en]);
  const NAMES={h264:'H.264',hevc:'HEVC (H.265)',prores:'ProRes',mpeg2video:'MPEG-2',unknown:['기타','Other']};
  const codecName=c=>Array.isArray(NAMES[c])?ui.pick(NAMES[c]):NAMES[c];
  F.register('proxy-policy',host=>{
    let settings=null,queue=null,timer=0,polling=false,offered='';
    const videos=()=>host.project.assets.filter(a=>a.type==='video');
    async function load(){
      queue=await host.api('/api/x/proxies/queue');
      let changed=false;
      for(const asset of videos())if(queue.proxies[asset.id]&&!asset.proxyUrl){asset.proxyUrl='/proxy/'+asset.id;changed=true;}
      if(changed){host.renderAssets();host.redraw();}
    }
    async function save(policy){
      try{settings=await host.json('/api/x/cache/settings',{...settings,policy});check();}
      catch(error){panel.say(error.message,true);}
      if(panel.isOpen)panel.refresh();
    }
    async function submit(ids){
      await host.json('/api/proxy-batch',{assetIds:ids});await load();watch();
    }
    // Follow running jobs; when room is free, the rule adds the next videos.
    async function watch(){
      if(polling)return;
      polling=true;
      try{
        do{
          await load();
          const ids=settings?.policy.auto?nextBatch(videos(),queue,settings.policy):[];
          if(ids.length){await host.json('/api/proxy-batch',{assetIds:ids});await load();}
          if(panel.isOpen)drawQueue();
          if(queue.jobs.length)await new Promise(done=>setTimeout(done,1500));
        }while(queue.jobs.length);
        await host.json('/api/x/cache/enforce',{kind:'proxies',keep:videos().map(a=>a.id)});
      }catch(error){if(panel.isOpen)panel.say(error.message,true);}
      finally{polling=false;}
    }
    function check(){
      clearTimeout(timer);
      if(settings?.policy.auto)timer=setTimeout(()=>{if(host.playing||host.busy)check();else watch();},1500);
    }
    const act=work=>async()=>{try{await work();}catch(error){panel.say(error.message,true);}await load().catch(()=>{});if(panel.isOpen)drawQueue();};
    const cancel=id=>act(async()=>{
      const row=await host.json('/api/x/proxies/cancel',{assetId:id});watch();
      panel.say(row.state==='running'?pick('이미 만들기 시작해서 끝까지 만들어요. 필요 없으면 끝난 뒤 지우세요.','It has already started and will finish. Delete it afterwards if you do not need it.'):pick('대기를 취소했어요.','Removed from the queue.'));
    });
    let drawQueue=()=>{};
    const panel=ui.dialog({id:'proxy-policy-dialog',ko:'프록시 규칙과 대기열',en:'Proxy rules and queue',wide:true,onClose(){drawQueue=()=>{};},build(body){
      if(!settings||!queue){body.append(ui.node('p',null,pick('불러오는 중이에요…','Loading…')));return;}
      const policy=settings.policy,auto=ui.input('checkbox',policy.auto),side=ui.select(SIDES.map(v=>[v,v?pick(`긴 변 ${v}px 이상`,`Long side ${v}px or more`):pick('해상도로 정하지 않음','Not by resolution')]),policy.side);
      const seconds=ui.input('number',policy.seconds,{min:0,max:3600,step:1}),codecs=ui.node('fieldset');
      codecs.append(ui.node('legend',null,pick('이 코덱이면 만들기','Make one for these codecs')));
      auto.addEventListener('change',()=>save({...policy,auto:auto.checked}));
      side.addEventListener('change',()=>save({...policy,side:Number(side.value)}));
      seconds.addEventListener('change',()=>{const n=Math.round(Number(seconds.value));if(seconds.value!==''&&n>=0&&n<=3600)save({...policy,seconds:n});else{seconds.value=policy.seconds;panel.say(pick('0에서 3600 사이로 입력하세요.','Enter 0 to 3600.'),true);}});
      for(const codec of CODECS){
        const box=ui.input('checkbox',policy.codecs.includes(codec));
        box.addEventListener('change',()=>save({...policy,codecs:box.checked?[...policy.codecs,codec]:policy.codecs.filter(c=>c!==codec)}));
        codecs.append(ui.field(codecName(codec),box,{inline:true}));
      }
      const list=ui.node('ul','proxy-policy-list'),status=ui.node('p');status.setAttribute('role','status');
      body.append(ui.field(pick('조건에 맞는 영상의 프록시를 자동으로 만들기','Make proxies automatically for matching videos'),auto,{inline:true}),
        ui.field(pick('해상도 조건','Resolution'),side),codecs,ui.field(pick('최소 길이 (초)','Minimum length (seconds)'),seconds),
        ui.node('p',null,pick('대기 중인 작업은 취소하면 바로 빠져요. 이미 만드는 중인 작업은 끝까지 만들어요. 원본은 읽기만 하고, 내보내기는 항상 원본을 써요.','A waiting job leaves the queue at once. A job that has started finishes. Originals are only read, and exports always use them.')),
        status,list,ui.actions(ui.button(pick('조건에 맞는 영상 지금 만들기','Make matching proxies now'),act(async()=>{const ids=nextBatch(videos(),queue,policy);if(ids.length)await submit(ids);else panel.say(pick('새로 만들 영상이 없어요.','No video needs a new proxy.'));})),
          ui.button(pick('용량과 저장 한도','Sizes and storage limit'),()=>{panel.close();window.CutStudioCacheManager?.open();})));
      drawQueue=()=>{
        const waiting=queue.jobs.filter(j=>j.state==='queued').length,active=queue.jobs.length-waiting,rows=videos();
        status.textContent=pick(`만드는 중 ${active}, 대기 ${waiting}, 이 프로젝트의 프록시 ${rows.filter(a=>queue.proxies[a.id]).length}/${rows.length}`,`${active} running, ${waiting} waiting, ${rows.filter(a=>queue.proxies[a.id]).length}/${rows.length} proxies in this project`);
        list.replaceChildren(...rows.map(asset=>{
          const item=ui.node('li'),job=queue.jobs.find(j=>j.assetId===asset.id),made=queue.proxies[asset.id],failure=queue.failures[asset.id],why=reasons(asset,policy);
          const state=job?(job.state==='queued'?pick('대기 중','Waiting'):pick('만드는 중','Running')):made?pick('준비됨 · ','Ready · ')+(window.CutStudioCacheManager?.bytes(made.bytes)??made.bytes+' B'):asset.id in queue.failures?pick('실패: ','Failed: ')+(failure||pick('이유를 알 수 없어요','unknown reason')):pick('없음','None');
          const rule=why.length?pick('조건: ','Rule: ')+why.map(r=>r==='side'?pick('해상도','resolution'):pick('코덱','codec')).join(', '):pick('조건에 해당 없음','No rule applies');
          const button=job?(job.state==='queued'?ui.button(pick('대기 취소','Cancel'),cancel(asset.id)):null):made?null:ui.button(pick('만들기','Make'),act(()=>submit([asset.id])),{disabled:queue.capacity<1});
          button?.setAttribute('aria-label',button.textContent+': '+asset.name);
          item.append(ui.node('span',null,`${asset.name} · ${asset.width}×${asset.height} · ${codecName(codecOf(asset))}`),ui.node('small',null,`${state} · ${rule}`));if(button)item.append(button);
          return item;
        }));
      };
      drawQueue();
    }});
    ui.style('proxy-policy',`
.proxy-policy-list{list-style:none;margin:0;padding:0;display:grid;gap:6px}
.proxy-policy-list li{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 10px;align-items:center;border-bottom:1px solid #3a3d49;padding-bottom:6px;overflow-wrap:anywhere}
.proxy-policy-list small{grid-column:1;color:var(--muted,#a8acba)}
.proxy-policy-list button{grid-column:2;grid-row:1/3}`);
    async function open(){
      panel.open();
      try{settings=(await host.api('/api/x/cache/status')).settings;await load();panel.refresh();if(queue.jobs.length)watch();}catch(error){panel.say(error.message,true);}
    }
    F.command({id:'proxy-policy.open',ko:'프록시 규칙과 대기열',en:'Proxy rules and queue',group:'media',keywords:'proxy queue codec resolution 프록시 대기열 해상도 코덱',run:open});
    // Proxies that this project uses count as used now, so the storage limit removes others first.
    F.on('loaded',()=>{
      offered='';const ids=videos().filter(a=>a.proxyUrl).map(a=>a.id);
      if(ids.length)host.json('/api/x/cache/used',{assetIds:ids}).catch(()=>{});
      check();
    });
    F.on('assets',()=>{const now=host.project.id+videos().map(a=>a.id).join();if(now!==offered){offered=now;check();}});
    host.api('/api/x/cache/status').then(state=>{settings=state.settings;check();}).catch(()=>{});
    window.CutStudioProxyPolicy=Object.freeze({open,watch,reasons});
  });
})();
