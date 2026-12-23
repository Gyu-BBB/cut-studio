/* Bounded, read-only .prfpset XML inspector. No imports, reference I/O or effect dispatch. */
window.CutStudioPremierePreset=(()=>{
  'use strict';
  const BYTES=512*1024,TICKS_PER_SECOND=254016000000;
  const id=/^[1-9][0-9]{0,8}$/;
  const tick=/^-?(?:0|[1-9][0-9]{0,17})$/;
  const number=/^[+-]?(?:[0-9]{1,12}(?:\.[0-9]{0,18})?|\.[0-9]{1,18})(?:e[+-]?[0-9]{1,2})?$/i;
  const definitions={
    Tree:['177f2841-dd5b-43bd-9d9a-79e231bd47dd',[1]],
    BinTreeItem:['5e0f46fa-384f-4c09-bc53-0b8e2b7005b5',[4]],
    TreeItem:['025f59ac-1f29-42c0-9897-ada1059bd547',[3]],
    FilterPresetItem:['e56c9ba0-91cb-4f21-9174-c1b52448c6c9',[2]],
    FilterPreset:['ee52a7d2-069e-47f7-aa30-e3e3286b65a3',[3]],
    VideoFilterComponent:['d10da199-beea-4dd1-b941-ed3a78766d50',[7,8]],
  };
  const fail=code=>{throw Error(code);};
  const invalid=()=>fail('INVALID');
  const direct=(node,tag)=>([...node.children].filter(x=>x.tagName===tag));
  const one=(node,tag)=>{
    const xs=direct(node,tag);if(xs.length!==1)invalid();return xs[0];
  };
  function leaf(node,tag,max=128){
    const xs=direct(node,tag);
    if(xs.length>1)invalid();
    if(!xs.length)return null;
    if(xs[0].children.length||xs[0].textContent.length>max)invalid();
    return xs[0].textContent.trim();
  }
  function label(text){
    // Render only bounded editorial labels, not URI/path syntax or control text.
    return typeof text==='string'&&text.length<=96&&/^[\p{L}\p{M}\p{N} ._()\-+%°]+$/u.test(text)?text:'';
  }
  function scalar(text){
    if(text===null||!number.test(text))return null;
    const n=Number(text);return Number.isFinite(n)&&Math.abs(n)<=1e9?n:null;
  }
  function timing(text){
    if(text===null||!tick.test(text))return null;
    const seconds=Number(text)/TICKS_PER_SECOND;
    return {ticks:text,seconds};
  }
  const metadataNum=x=>typeof x==='string'&&/^[0-9]{1,3}$/.test(x)?Number(x):null;
  function keys(text){
    if(!text)return [];
    const fs=text.split(';');if(fs[fs.length-1]==='')fs.pop();
    if(!fs.length||fs.length>128)return null;
    const parsed=[];
    for(const f of fs){
      const fields=f.trim().split(',');
      if(fields.length!==8||fields.slice(1).some(v=>scalar(v)===null))return null;
      const position=timing(fields[0]);if(position===null)return null;
      if(parsed.length&&BigInt(position.ticks)<=BigInt(parsed.at(-1).ticks))return null;
      parsed.push({...position,value:scalar(fields[1])});
    }
    return parsed;
  }
  function parse(input){
    if(typeof input!=='string'||!input.length||input.length>BYTES||
       new TextEncoder().encode(input).length>BYTES)fail('LIMIT');
    const body=input.replace(/^\uFEFF?/,'').replace(/^<\?xml\s+version=["']1\.0["']\s+encoding=["']UTF-8["']\s*\?>/i,'');
    // Reject instructions and declarations before XML decode. Comments/CDATA are not needed for this subset.
    if(/<\?|<!|[\u0000-\u0008\u000b\u000c\u000e-\u001f]/.test(body))fail('UNSUPPORTED');
    const doc=new DOMParser().parseFromString(body,'application/xml');
    return parseTree(doc.documentElement);
  }
  function parseTree(root){
    if(root?.tagName!=='PremiereData'||root.getAttribute('Version')!=='3')fail('UNSUPPORTED');
    let count=0;
    function guard(node,d){
      if(++count>12000||d>16)fail('LIMIT');
      if(node.namespaceURI||node.attributes.length>8||node.hasAttribute('xmlns'))fail('UNSUPPORTED');
      for(const child of node.children)guard(child,d+1);
    }
    guard(root,0);
    const catalog=new Map();
    for(const child of root.children){
      const key=child.getAttribute('ObjectID');
      if(key===null)continue;
      if(!id.test(key)||catalog.has(key)||catalog.size>=512)invalid();
      catalog.set(key,child);
    }
    function ref(node,tags){
      const key=node.getAttribute('ObjectRef');
      if(!key||!id.test(key)||node.children.length||node.textContent.trim())invalid();
      const target=catalog.get(key);
      if(!target||!tags.includes(target.tagName))invalid();
      const type=definitions[target.tagName];
      if(type&&(target.getAttribute('ClassID')!==type[0]||
                !type[1].includes(Number(target.getAttribute('Version')))))fail('UNSUPPORTED');
      return target;
    }
    function indexed(node,tag,max){
      const rows=[...node.children];
      if(rows.length>max||rows.some((x,i)=>x.tagName!==tag||x.getAttribute('Index')!==String(i)))invalid();
      if(new Set(rows.map(x=>x.getAttribute('ObjectRef'))).size!==rows.length)invalid();
      return rows;
    }
    let nParams=0,nKeys=0,nFilters=0;
    function param(refNode){
      if(++nParams>256)fail('LIMIT');
      const p=ref(refNode,['VideoComponentParam','PointComponentParam']);
      const kind=p.tagName==='VideoComponentParam'?'scalar':'point';
      const version=p.getAttribute('Version');
      const name=label(leaf(p,'Name')),unit=label(leaf(p,'UnitsString'));
      if((kind==='scalar'&&version!=='9')||(kind==='point'&&version!=='3'))
        return {name,kind:'unsupported',units:'',animated:false,value:null,keyframes:null};
      const animated=leaf(p,'IsTimeVarying')==='true';
      const stored=leaf(p,'CurrentValue');
      const tracks=leaf(p,'Keyframes',32768);
      let value=kind==='scalar'?scalar(stored):null;
      if(kind==='point'&&stored!==null){
        const coordinates=stored.split(',').map(scalar);
        if(coordinates.length===2&&coordinates.every(v=>v!==null))value=coordinates;
      }
      const keyframes=kind==='scalar'&&animated&&tracks?keys(tracks):tracks||animated?null:[];
      nKeys+=keyframes?.length||0;if(nKeys>512)fail('LIMIT');
      return {name,kind,units:unit,value,animated,keyframes};
    }
    function filter(refNode){
      if(++nFilters>96)fail('LIMIT');
      const f=ref(refNode,['FilterPreset']),refComponent=one(f,'Component');
      const component=ref(refComponent,['VideoFilterComponent','AudioFilterComponent','VideoTransitionComponent',
                                       'AudioTransitionComponent']);
      if(component.tagName!=='VideoFilterComponent')return {kind:'unsupported'};
      const wrapper=one(component,'Component'), name=label(leaf(wrapper,'DisplayName'));
      const match=label(leaf(component,'MatchName'));
      if(!match||match!==leaf(f,'FilterMatchName'))return {kind:'unsupported'};
      const nodes=indexed(one(wrapper,'Params'),'Param',64);
      return {kind:'video',name,matchName:match,
              bypassed:leaf(wrapper,'Bypass')==='true',hasOpaqueData:direct(component,'PremiereFilterPrivateData').length>0,
              timingCode:metadataNum(leaf(f,'Type')),anchorIn:timing(leaf(f,'AnchorInPoint')),
              anchorOut:timing(leaf(f,'AnchorOutPoint')),parameters:nodes.map(param)};
    }
    const entryRefs=direct(root,'Tree').filter(n=>n.hasAttribute('ObjectRef'));
    if(entryRefs.length!==1)invalid();
    const tree=ref(entryRefs[0],['Tree']), bin=ref(one(tree,'RootBin'),['BinTreeItem']);
    const visited=new Set(),presets=[];
    function walk(entry,depth){
      if(depth>8||visited.size>=192||visited.has(entry))invalid();visited.add(entry);
      const base=one(entry,'TreeItemBase');
      if(entry.tagName==='BinTreeItem'){
        for(const link of indexed(one(entry,'Items'),'Item',80))walk(ref(link,['BinTreeItem','TreeItem']),depth+1);
      }else{
        if(presets.length>=32)fail('LIMIT');
        const data=ref(one(base,'Data'),['FilterPresetItem','EffectBinItem']);
        if(data.tagName!=='FilterPresetItem')return;
        const effects=indexed(one(data,'FilterPresets'),'FilterPreset',12).map(filter);
        presets.push({name:label(leaf(base,'Name')),effects});
      }
    }
    walk(bin,0);
    if(!presets.length)fail('UNSUPPORTED');
    return {version:3,presets};
  }

  // Exact recognized match identifiers from the existing native inspector
  // fixtures only; recognition does NOT assert parameter unit or Adobe parity.
  function summarize(plan){
    const row={kind:'approved_premiere_preset_diagnostic',presetCount:plan.presets.length,knownMotionCount:0,
      knownSpherizeCount:0,otherVideoEffectCount:0,unsupportedEffectCount:0,
      parameterCount:0,animatedParameterCount:0,unsupportedParameterCount:0,opaqueEffectCount:0,
      rawUnitsUnverified:true,applied:false};
    for(const preset of plan.presets)for(const fx of preset.effects){
      if(fx.kind!=='video'){row.unsupportedEffectCount++;continue;}
      if(fx.matchName==='AE.ADBE Motion')row.knownMotionCount++;
      else if(fx.matchName==='AE.ADBE Spherize')row.knownSpherizeCount++;
      else row.otherVideoEffectCount++;
      if(fx.hasOpaqueData)row.opaqueEffectCount++;
      for(const parameter of fx.parameters){
        row.parameterCount++;
        if(parameter.animated)row.animatedParameterCount++;
        if(parameter.kind==='unsupported'||parameter.value===null||parameter.keyframes===null)row.unsupportedParameterCount++;
      }
    }
    return row;
  }

  function mount(){
    const $=name=>document.getElementById('prfpset-'+name);
    const panel=$('dialog'),picker=$('file'),status=$('status'),report=$('report');
    if(!panel)return;
    const tr=(ko,en)=>document.documentElement.lang==='en'?en:ko;
    const el=(tag,label)=>{const x=document.createElement(tag);if(label)x.textContent=label;return x;};
    let generation=0;
    const reset=()=>{generation++;picker.value='';status.textContent='';report.replaceChildren();};
    $('open').onclick=()=>{if(!panel.open){reset();panel.showModal();}};
    $('close').onclick=()=>panel.close();
    panel.addEventListener('close',reset);
    picker.addEventListener('change',async()=>{
      const file=picker.files?.[0], ticket=++generation;
      picker.value='';report.replaceChildren();status.textContent='';if(!file)return;
      try{
        if(!/\.prfpset$/i.test(file.name))fail('UNSUPPORTED');
        if(file.size>BYTES)fail('LIMIT');
        const plan=parse(new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()));
        if(ticket!==generation||!panel.open)return;
        status.textContent=tr('읽기 전용. 프리셋 '+plan.presets.length+'개. 적용하지 않았어요.',
          'Read-only. '+plan.presets.length+' presets. Nothing applied.');
        const counts=summarize(plan),known=counts.knownMotionCount+counts.knownSpherizeCount,
          other=counts.otherVideoEffectCount+counts.unsupportedEffectCount;
        const summary=el('p',tr('알려진 효과 '+known+'개 · 기타 또는 미지원 '+other+'개 · 단위 미검증',
          'Recognized effects: '+known+' · Other or unsupported: '+other+' · Units unverified'));
        summary.className='prfpset-diagnostic';summary.dataset.diagnostic=JSON.stringify(counts);
        report.append(summary);
        for(const preset of plan.presets){
          const section=el('details');section.append(el('summary',preset.name||tr('이름 없는 프리셋','Unnamed preset')));
          for(const fx of preset.effects){
            const group=el('div');group.className='prfpset-effect';
            if(fx.kind!=='video'){
              group.append(el('p',tr('미지원 효과 종류','Unsupported effect kind')));section.append(group);continue;
            }
            group.append(el('h4',(fx.name||fx.matchName)+' ['+fx.matchName+']'));
            if(fx.bypassed)group.append(el('p',tr('원본에서 비활성','Disabled in source')));
            if(fx.hasOpaqueData)group.append(el('p',tr('플러그인 전용 데이터 무시','Private effect data ignored')));
            const meta=[tr('기록된 타이밍 코드: ','Recorded timing code: ')+(fx.timingCode??'—')];
            if(fx.anchorIn)meta.push(tr('인 앵커: ','In anchor: ')+fx.anchorIn.ticks+' ticks');
            if(fx.anchorOut)meta.push(tr('아웃 앵커: ','Out anchor: ')+fx.anchorOut.ticks+' ticks');
            group.append(el('p',meta.join(' · ')));
            const params=el('ul');
            for(const p of fx.parameters){
              const row=el('li',p.name||tr('이름 없는 매개변수','Unnamed parameter'));
              if(p.value!==null)row.append(document.createTextNode(' · '+p.value.toString()+(p.units?' '+p.units:'')));
              if(p.keyframes===null)row.append(document.createTextNode(' · '+tr('키프레임 형식 미지원','Unsupported keyframe encoding')));
              else if(p.keyframes.length){
                const ks=el('ol');
                for(const k of p.keyframes)ks.append(el('li',k.ticks+' ticks ('+k.seconds.toFixed(6)+' s) → '+k.value));
                row.append(ks);
              }
              params.append(row);
            }
            group.append(params);section.append(group);
          }
          report.append(section);
        }
      }catch(e){
        if(ticket!==generation||!panel.open)return;
        status.textContent=e.message==='LIMIT'?tr('프리셋 검사 한도를 넘었어요.','Preset inspection limit exceeded.'):
          tr('지원하지 않는 형식이거나 프리셋 구조를 읽을 수 없어요.','Unsupported or malformed preset format.');
      }
    });
  }
  return Object.freeze({parse,parseTree,summarize,mount});
})();
