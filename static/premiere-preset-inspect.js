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
  function decode(input){
    if(typeof input!=='string'||!input.length||input.length>BYTES||
       new TextEncoder().encode(input).length>BYTES)fail('LIMIT');
    const body=input.replace(/^\uFEFF?/,'').replace(/^<\?xml\s+version=["']1\.0["']\s+encoding=["']UTF-8["']\s*\?>/i,'');
    // Reject instructions and declarations before XML decode. Comments/CDATA are not needed for this subset.
    if(/<\?|<!|[\u0000-\u0008\u000b\u000c\u000e-\u001f]/.test(body))fail('UNSUPPORTED');
    const doc=new DOMParser().parseFromString(body,'application/xml');
    return doc.documentElement;
  }
  function parse(input){return parseTree(decode(input));}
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

  // Independent exact lexical projection of the graph already accepted by
  // parseTree. Not a serializer or a claim that the Adobe effect is identical.
  // Private/unknown content is counted, never copied to comparison rows.
  function projectEvidence(root){
    const catalog=new Map([...root.children].filter(x=>x.hasAttribute('ObjectID')).map(x=>[x.getAttribute('ObjectID'),x]));
    const seen=new Set(),firstReference=new Map(),records=new Map();
    const coverage={unrepresentedNodes:0,unrepresentedFields:0,unsupportedKinds:0,opaqueEffects:0};
    const add=(path,value)=>{if(records.has(path)||records.size>=4096)fail('LIMIT');records.set(path,value);};
    function note(node,attrs=[],isLeaf=false){
      if(seen.has(node))return;
      seen.add(node);
      if([...node.attributes].some(a=>!attrs.includes(typeof a==='string'?a:a.name)))coverage.unrepresentedFields++;
      if(!isLeaf){
        // Any mixed non-whitespace text outside its child nodes is not in the
        // known structural representation (including synthetic tree adapters).
        let offset=0,unknown=false;
        for(const child of node.children){
          const text=child.textContent,i=node.textContent.indexOf(text,offset);
          if(i<0||node.textContent.slice(offset,i).trim()){unknown=true;break;}
          offset=i+text.length;
        }
        if(unknown||node.textContent.slice(offset).trim())coverage.unrepresentedFields++;
      }
    }
    function structural(node,tag){const v=one(node,tag);note(v);return v;}
    function indexed(node,tag,max){
      const children=[...node.children];
      if(children.length>max||children.some((x,i)=>x.tagName!==tag||x.getAttribute('Index')!==String(i))||
         new Set(children.map(x=>x.getAttribute('ObjectRef'))).size!==children.length)invalid();
      return children;
    }
    function read(node,tag,max=128){
      const value=leaf(node,tag,max),n=direct(node,tag)[0];
      if(n)note(n,[],true);
      return value;
    }
    function safe(path,value,accept){
      if(value!==null&&!accept(value)){coverage.unrepresentedFields++;add(path,null);return;}
      add(path,value);
    }
    const safeLabel=v=>v===''||label(v)===v;
    function claim(node,path,indexedRef=false){
      note(node,indexedRef?['ObjectRef','Index']:['ObjectRef']);
      const target=catalog.get(node.getAttribute('ObjectRef'));
      if(!target)invalid(); // parseTree already validated all visited references.
      const known=Object.hasOwn(definitions,target.tagName);
      // Unknown param ClassID has no verified mapping. Count as unrepresented
      // rather than allowing it to masquerade as a known stored parameter.
      note(target,known?['ObjectID','ClassID','Version']:['ObjectID','Version']);
      if(!firstReference.has(target))firstReference.set(target,path);
      add(path+'/reference',firstReference.get(target));
      add(path+'/kind',target.tagName); // tags drawn from parseTree's closed ref lists
      safe(path+'/version',target.getAttribute('Version'),v=>metadataNum(v)!==null);
      return target;
    }
    function param(node,path){
      const target=claim(node,path,true),kind=target.tagName,version=target.getAttribute('Version');
      if((kind==='VideoComponentParam'&&version!=='9')||(kind==='PointComponentParam'&&version!=='3')){
        coverage.unsupportedKinds++;return;
      }
      safe(path+'/name',read(target,'Name'),safeLabel);
      safe(path+'/units',read(target,'UnitsString'),safeLabel);
      const animated=read(target,'IsTimeVarying'),value=read(target,'CurrentValue'),raw=read(target,'Keyframes',32768);
      safe(path+'/time-varying',animated,v=>v==='true'||v==='false');
      if(value===null)coverage.unrepresentedFields++;
      if(kind==='VideoComponentParam')safe(path+'/current',value,v=>scalar(v)!==null);
      else{
        const xy=value===null?null:value.split(',');
        if(xy===null||xy.length!==2||xy.some(v=>scalar(v)===null)){
          if(value!==null)coverage.unrepresentedFields++;
          add(path+'/current',null);
        }else add(path+'/current',xy);
      }
      // Keep every recognized scalar keyframe token lexically, including the
      // six uninterpreted numeric fields. Do not map them to easing/units.
      if(raw&&kind==='VideoComponentParam'&&animated==='true'&&keys(raw)!==null){
        const records=raw.split(';');if(records.at(-1)==='')records.pop();
        add(path+'/keys/count',records.length);
        records.forEach((r,i)=>add(path+'/keys/'+i,r.trim().split(',')));
      }else if(raw||animated==='true'){
        coverage.unrepresentedFields++;add(path+'/keys/count',null);
      }else add(path+'/keys/count',0);
    }
    function effect(node,path){
      const f=claim(node,path,true),component=claim(one(f,'Component'),path+'/component');
      if(component.tagName!=='VideoFilterComponent'){
        coverage.unsupportedKinds++;return;
      }
      if(direct(component,'PremiereFilterPrivateData').length)coverage.opaqueEffects++;
      const wrapper=structural(component,'Component');
      const match=read(component,'MatchName'),filterMatch=read(f,'FilterMatchName');
      if(!match||match!==filterMatch||label(match)!==match){coverage.unsupportedKinds++;return;}
      add(path+'/match',match);
      safe(path+'/display-name',read(wrapper,'DisplayName'),safeLabel);
      safe(path+'/bypass',read(wrapper,'Bypass'),v=>v==='true'||v==='false');
      safe(path+'/timing-code',read(f,'Type'),v=>metadataNum(v)!==null);
      safe(path+'/anchor-in',read(f,'AnchorInPoint'),v=>timing(v)!==null);
      safe(path+'/anchor-out',read(f,'AnchorOutPoint'),v=>timing(v)!==null);
      const params=indexed(structural(wrapper,'Params'),'Param',64);
      add(path+'/parameter-count',params.length);
      params.forEach((n,i)=>param(n,path+'/param/'+i));
    }
    function entry(node,path,isIndexed){
      const item=claim(node,path,isIndexed),base=structural(item,'TreeItemBase');
      safe(path+'/name',read(base,'Name'),safeLabel);
      if(item.tagName==='BinTreeItem'){
        const children=indexed(structural(item,'Items'),'Item',80);
        add(path+'/child-count',children.length);
        children.forEach((n,i)=>entry(n,path+'/item/'+i,true));
      }else{
        const data=claim(one(base,'Data'),path+'/data');
        if(data.tagName!=='FilterPresetItem'){coverage.unsupportedKinds++;return;}
        const filters=indexed(structural(data,'FilterPresets'),'FilterPreset',12);
        add(path+'/effect-count',filters.length);
        filters.forEach((n,i)=>effect(n,path+'/effect/'+i));
      }
    }
    note(root,['Version']);
    const tree=claim(direct(root,'Tree').filter(n=>n.hasAttribute('ObjectRef'))[0],'tree');
    entry(one(tree,'RootBin'),'root',false);
    function countUnknown(node){if(!seen.has(node))coverage.unrepresentedNodes++;for(const c of node.children)countUnknown(c);}
    countUnknown(root);
    return {records,coverage};
  }
  function evidenceTree(root){parseTree(root);return projectEvidence(root);}
  function compareEvidence(before,after){
    const keys=[...new Set([...before.records.keys(),...after.records.keys()])].sort();
    let differenceCount=0;const differences=[];
    for(const key of keys){
      const hasBefore=before.records.has(key),hasAfter=after.records.has(key),
        a=before.records.get(key),b=after.records.get(key);
      if(hasBefore===hasAfter&&JSON.stringify(a)===JSON.stringify(b))continue;
      differenceCount++;
      if(differences.length<64)differences.push({field:key,before:hasBefore?{present:true,value:a}:{present:false},
                                                  after:hasAfter?{present:true,value:b}:{present:false}});
    }
    const complete=c=>Object.values(c).every(n=>n===0);
    const incomplete=!complete(before.coverage)||!complete(after.coverage);
    return {status:differenceCount?'recorded-different':incomplete?'inconclusive':'recorded-match',
      differenceCount,differences,truncated:differenceCount>differences.length,
      beforeCoverage:before.coverage,afterCoverage:after.coverage,unrepresentedContent:incomplete,
      recordedFieldsOnly:true,wholePresetEquivalenceVerified:false,rawUnitsUnverified:true,applied:false};
  }
  function compareTrees(before,after){return compareEvidence(evidenceTree(before),evidenceTree(after));}
  function compareText(before,after){return compareTrees(decode(before),decode(after));}
  // Manual native draft eligibility only. A recognized static scalar is
  // evidence of the reference record, NOT a verified Adobe parameter mapping.
  function manualOpacityTree(root){
    const plan=parseTree(root),e=projectEvidence(root),r=e.records;
    if(plan.presets.length!==1||plan.presets[0].effects.length!==1||Object.values(e.coverage).some(n=>n!==0))invalid();
    const preset=plan.presets[0],fx=preset.effects[0];
    if(!preset.name||fx.kind!=='video'||fx.matchName!=='AE.ADBE Opacity'||fx.bypassed||fx.hasOpaqueData||fx.parameters.length!==1)invalid();
    const p=fx.parameters[0];
    if(p.kind!=='scalar'||p.name!=='Opacity'||p.units!=='%'||p.animated||p.value===null||!Array.isArray(p.keyframes)||p.keyframes.length)invalid();
    const effects=[...r.keys()].filter(k=>k.endsWith('/match'));if(effects.length!==1)invalid();
    const path=effects[0].slice(0,-6),param=path+'/param/0',current=r.get(param+'/current');
    // The general inspector can present absent flags as false. This lane
    // requires explicit recorded false states, no missing/opaque content,
    // and preserves the exact lexical scalar without interpreting it.
    if(r.get(path+'/bypass')!=='false'||r.get(param+'/time-varying')!=='false'||r.get(param+'/keys/count')!==0||
       r.get(param+'/kind')!=='VideoComponentParam'||r.get(param+'/units')!=='%'||r.get(param+'/name')!=='Opacity'||
       r.get(path+'/parameter-count')!==1||r.get(param+'/reference')!==param||r.get(path+'/reference')!==path||
       typeof current!=='string'||scalar(current)===null||r.get(path+'/timing-code')===null||
       timing(r.get(path+'/anchor-in'))===null||timing(r.get(path+'/anchor-out'))===null)invalid();
    return {presetName:preset.name,matchName:fx.matchName,parameterName:p.name,recordedScalar:current,recordedUnits:'%',rawUnitsUnverified:true,mappingVerified:false};
  }
  function manualOpacityText(text){return manualOpacityTree(decode(text));}
  // Operator-authored native linear key sequence, never an Adobe decoder
  // for key interpolation, time units, anchor semantics or scalar scaling.
  function manualOpacityKeysTree(root){
    const plan=parseTree(root),e=projectEvidence(root),r=e.records;
    if(plan.presets.length!==1||plan.presets[0].effects.length!==1||Object.values(e.coverage).some(n=>n!==0))invalid();
    const preset=plan.presets[0],fx=preset.effects[0];
    if(!preset.name||fx.kind!=='video'||fx.matchName!=='AE.ADBE Opacity'||fx.bypassed||fx.hasOpaqueData||fx.parameters.length!==1)invalid();
    const p=fx.parameters[0];
    if(p.kind!=='scalar'||p.name!=='Opacity'||p.units!=='%'||!p.animated||p.value===null||
       !Array.isArray(p.keyframes)||p.keyframes.length<2||p.keyframes.length>16)invalid();
    const effects=[...r.keys()].filter(k=>k.endsWith('/match'));if(effects.length!==1)invalid();
    const path=effects[0].slice(0,-6),param=path+'/param/0',current=r.get(param+'/current'),keyCount=r.get(param+'/keys/count');
    if(r.get(path+'/bypass')!=='false'||r.get(param+'/time-varying')!=='true'||keyCount!==p.keyframes.length||
       r.get(param+'/kind')!=='VideoComponentParam'||r.get(param+'/units')!=='%'||r.get(param+'/name')!=='Opacity'||
       r.get(path+'/parameter-count')!==1||r.get(param+'/reference')!==param||r.get(path+'/reference')!==path||
       typeof current!=='string'||scalar(current)===null||r.get(path+'/timing-code')===null||
       timing(r.get(path+'/anchor-in'))===null||timing(r.get(path+'/anchor-out'))===null)invalid();
    const recordedKeys=[];
    for(let i=0;i<keyCount;i++){
      const tokens=r.get(param+'/keys/'+i);
      if(!Array.isArray(tokens)||tokens.length!==8||!tick.test(tokens[0])||tokens.slice(1).some(v=>typeof v!=='string'||scalar(v)===null)||
         (i&&BigInt(tokens[0])<=BigInt(recordedKeys[i-1][0])))invalid();
      recordedKeys.push(tokens.slice());
    }
    return {presetName:preset.name,matchName:fx.matchName,parameterName:p.name,recordedScalar:current,recordedUnits:'%',
      recordedTimingCode:r.get(path+'/timing-code'),recordedAnchorIn:r.get(path+'/anchor-in'),recordedAnchorOut:r.get(path+'/anchor-out'),
      recordedKeys,rawUnitsUnverified:true,sourceInterpolationVerified:false,mappingVerified:false};
  }
  function manualOpacityKeysText(text){return manualOpacityKeysTree(decode(text));}


  function mount(){
    const $=name=>document.getElementById('prfpset-'+name);
    const panel=$('dialog'),picker=$('file'),status=$('status'),report=$('report');
    const compare=$('compare-file'),compareStatus=$('compare-status'),compareReport=$('compare-report');
    if(!panel)return;
    const tr=(ko,en)=>document.documentElement.lang==='en'?en:ko;
    const el=(tag,label)=>{const x=document.createElement(tag);if(label)x.textContent=label;return x;};
    let generation=0,compareGeneration=0,baseline=null;
    const clearCompare=()=>{compareGeneration++;baseline=null;compare.disabled=true;compare.value='';compareStatus.textContent='';compareReport.replaceChildren();};
    const reset=()=>{generation++;picker.value='';status.textContent='';report.replaceChildren();clearCompare();};
    $('open').onclick=()=>{if(!panel.open){reset();panel.showModal();}};
    $('close').onclick=()=>panel.close();
    panel.addEventListener('close',reset);
    picker.addEventListener('change',async()=>{
      const file=picker.files?.[0], ticket=++generation;
      picker.value='';report.replaceChildren();status.textContent='';clearCompare();if(!file)return;
      try{
        if(!/\.prfpset$/i.test(file.name))fail('UNSUPPORTED');
        if(file.size>BYTES)fail('LIMIT');
        const root=decode(new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer()));
        const plan=parseTree(root);
        if(ticket!==generation||!panel.open)return;
        // Keep only the bounded recognized projection, not the input XML.
        // Extra comparison limits must not change the original inspector.
        try{baseline=projectEvidence(root);compare.disabled=false;}catch{
          baseline=null;compareStatus.textContent=tr('이 파일은 검사 가능하지만 기록 비교 한도를 넘었어요.','This file can be inspected but exceeds the recorded comparison limit.');
        }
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
    compare.addEventListener('change',async()=>{
      const file=compare.files?.[0],base=baseline,ticket=++compareGeneration;
      compare.value='';compareReport.replaceChildren();compareStatus.textContent='';
      if(!file||!base)return;
      try{
        if(!/\.prfpset$/i.test(file.name))fail('UNSUPPORTED');
        if(file.size>BYTES)fail('LIMIT');
        const candidate=evidenceTree(decode(new TextDecoder('utf-8',{fatal:true}).decode(await file.arrayBuffer())));
        if(ticket!==compareGeneration||baseline!==base||!panel.open)return;
        const result=compareEvidence(base,candidate);
        compareStatus.textContent=result.status==='recorded-match'?
          tr('기록된 필드가 일치합니다. 전체 프리셋 동등성은 검증되지 않았어요.','Recorded fields match. Whole-preset equivalence is unverified.'):
          result.status==='inconclusive'?
          tr('비교한 필드는 같지만 미지원 또는 비공개 정보 때문에 판정할 수 없어요.','Recorded fields match, but unsupported/private content makes the comparison inconclusive.'):
          tr('기록된 필드 '+result.differenceCount+'개 차이.','Recorded field differences: '+result.differenceCount+'.');
        if(result.unrepresentedContent)compareReport.append(el('p',tr('미표현 내용이 있습니다. 파일 전체가 같다는 뜻이 아니에요.','Unrepresented content exists. This is not whole-file equivalence.')));
        const coverage=c=>[c.unrepresentedNodes,c.unrepresentedFields,c.unsupportedKinds,c.opaqueEffects].join(' / ');
        compareReport.append(el('p',tr('미표현 노드 / 필드 / 미지원 종류 / 비공개 효과 (기준 → 비교): ',
          'Unrepresented nodes / fields / unsupported kinds / private effects (reference → comparison): ')+
          coverage(result.beforeCoverage)+' → '+coverage(result.afterCoverage)));
        const list=el('ol');
        const format=v=>!v.present?tr('(없음)','(absent)'):JSON.stringify(v.value);
        for(const diff of result.differences)list.append(el('li',diff.field+' · '+format(diff.before)+' → '+format(diff.after)));
        compareReport.append(list);
        if(result.truncated)compareReport.append(el('p',tr('처음 64개 차이만 표시합니다.','Showing the first 64 differences.')));
        compareReport.append(el('p',tr('숫자와 타이밍은 기록 문자열만 비교하며 실제 Premiere 효과, 단위, 보간 및 적용 결과를 판단하지 않아요.',
          'Compares recorded numeric/timing strings only; Premiere effect behavior, units, interpolation and application are unverified.')));
      }catch(e){
        if(ticket!==compareGeneration||baseline!==base||!panel.open)return;
        compareStatus.textContent=e.message==='LIMIT'?tr('비교 한도를 넘었어요.','Comparison limit exceeded.'):
          tr('지원하지 않는 형식이거나 프리셋 구조를 읽을 수 없어요.','Unsupported or malformed preset format.');
      }
    });
  }
  return Object.freeze({parse,parseTree,summarize,compareTrees,compareText,manualOpacityTree,manualOpacityText,manualOpacityKeysTree,manualOpacityKeysText,mount});
})();
