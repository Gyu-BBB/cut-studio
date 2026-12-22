(() => {
  'use strict';
  const MAX_BYTES=2*1024**2, MAX_BLOCKS=2048, MAX_COLORS=512, MAX_NAME=120, MAX_NESTING=8;
  const decoder=new TextDecoder('utf-16be',{fatal:true}), clean=x=>x.replace(/[\u0000-\u001F\u007F-\u009F]/gu,' ').trim();
  class Reader{
    constructor(bytes){this.bytes=bytes;this.view=new DataView(bytes.buffer,bytes.byteOffset,bytes.byteLength);this.p=0;}
    space(){return this.bytes.length-this.p;}
    take(n){if(n<0||n>this.space())throw Error('truncated');const start=this.p;this.p+=n;return this.bytes.subarray(start,this.p);}
    u16(){const pos=this.p;this.take(2);return this.view.getUint16(pos);}
    u32(){const pos=this.p;this.take(4);return this.view.getUint32(pos);}
    f32(){const pos=this.p;this.take(4);return this.view.getFloat32(pos);}
    ascii(n){return String.fromCharCode(...this.take(n));}
    name(){
      const n=this.u16();if(n<1||n>MAX_NAME+1)throw Error('name');
      const b=this.take(n*2);if(b[n*2-1]||b[n*2-2])throw Error('name');
      try{return clean(decoder.decode(b.subarray(0,-2)));}catch{throw Error('name');}
    }
  }
  function parse(raw){
    const bytes=raw instanceof Uint8Array?raw:new Uint8Array(raw);
    if(bytes.length>MAX_BYTES)throw Error('limit');
    const r=new Reader(bytes);
    if(r.ascii(4)!=='ASEF')throw Error('signature');
    if(r.u16()!==1||r.u16()!==0)throw Error('version');
    const count=r.u32();if(count>MAX_BLOCKS)throw Error('limit');
    const items=[],warnings=[],path=[], groups=[];
    let swatches=0,more=0;
    const warn=(code,name='',model='')=>{if(warnings.length<128)warnings.push({code,name,model});else more++;};
    for(let n=0;n<count;n++){
      const type=r.u16(), q=new Reader(r.take(r.u32()));
      if(type===0xc001){
        if(path.length>=MAX_NESTING)throw Error('limit');
        const group={id:n+1,name:q.name(),parent:path.at(-1)?.id??0};
        path.push(group);groups.push(group);
      }else if(type===0xc002){
        if(!path.length)throw Error('groups');
        path.pop();
      }else if(type===1){
        if(++swatches>MAX_COLORS)throw Error('limit');
        const name=q.name(),model=q.ascii(4);
        const dims={'RGB ':3,Gray:1,CMYK:4,'LAB ':3}[model];
        if(!dims){warn('unsupported',name,clean(model));continue;}
        const components=Array.from({length:dims},()=>q.f32());
        if(!components.every(Number.isFinite))throw Error('channel');
        const kind=q.u16();
        if(model==='CMYK'||model==='LAB '){warn('unsupported',name,model.trim());}
        else{
          if(components.some(c=>c<0||c>1))throw Error('channel');
          if(kind===1){warn('spot',name,model.trim());}
          else if(kind!==0&&kind!==2)warn('unknownType',name,String(kind));
          else{
            if(kind===0)warn('global',name,model.trim());
            const hex='#'+(dims===1?[components[0],components[0],components[0]]:components)
                        .map(c=>Math.round(c*255).toString(16).padStart(2,'0')).join('');
            items.push({name,hex,group:path.at(-1)?.id??0});
          }
        }
      }else{
        warn('block', '', '0x'+type.toString(16).padStart(4,'0'));continue;
      }
      if(q.space())throw Error(type===0xc002?'groups':'blockLength');
    }
    if(r.space())throw Error('blockLength');
    if(path.length)throw Error('groups');
    return {groups,items,warnings,more};
  }
  function parseAco(raw){
    const bytes=raw instanceof Uint8Array?raw:new Uint8Array(raw);
    if(bytes.length>MAX_BYTES)throw Error('limit');
    const r=new Reader(bytes), version=r.u16();
    if(version!==1&&version!==2)throw Error('acoVersion');
    const read=(version)=>{
      const count=r.u16();
      if(count===0||count>MAX_COLORS)throw Error('limit');
      const rows=[];
      for(let i=0;i<count;i++){
        const fields=Array.from({length:5},()=>r.u16());
        let name='';
        if(version===2){
          const n=r.u32();
          if(n<1||n>MAX_NAME+1)throw Error('name');
          const b=r.take(n*2);
          if(b.at(-1)||b.at(-2))throw Error('name');
          try{name=clean(decoder.decode(b.subarray(0,-2)));}catch{throw Error('name');}
        }
        rows.push({fields,name});
      }
      return rows;
    };
    let colors=read(version);
    if(version===1&&r.space()){
      if(r.u16()!==2)throw Error('acoVersion');
      const named=read(2);
      if(colors.length!==named.length||named.some((c,i)=>c.fields.some((n,j)=>n!==colors[i].fields[j])))throw Error('acoSections');
      colors=named;
    }
    if(r.space())throw Error('acoSections');
    const items=[],warnings=[];
    let more=0;
    const models={1:'HSB',2:'CMYK',7:'Lab',8:'Gray',9:'Wide CMYK'};
    for(const {fields:[space,red,green,blue,reserved],name} of colors){
      if(space!==0&&space!==1){
        if(warnings.length<128)warnings.push({code:'unsupported',name,model:models[space]||'ID '+space});else more++;
        continue;
      }
      if(reserved)throw Error('channel');
      let channels=[red,green,blue].map(n=>n/65535);
      if(space===1){
        // ACO stores HSB as an untagged unsigned 16-bit triple. Map normalized
        // HSV to encoded sRGB swatch values; do not infer an ICC profile.
        const h=red*6/65536,s=green/65536,v=blue/65536,c=v*s;
        const x=c*(1-Math.abs(h%2-1)),m=v-c;
        channels=[[c,x,0],[x,c,0],[0,c,x],[0,x,c],[x,0,c],[c,0,x]][Math.floor(h)].map(n=>n+m);
        if(warnings.length<128)warnings.push({code:'hsbFixed',name,model:'HSB'});else more++;
      }
      const hex='#'+channels.map(n=>Math.round(n*255).toString(16).padStart(2,'0')).join('');
      items.push({name,hex,group:0});
    }
    return {groups:[],items,warnings,more};
  }
  const words={
    ko:{open:'Adobe 스와치',heading:'Adobe ASE·ACO 스와치',load:'ASE 또는 ACO 파일 열기',close:'닫기',cancel:'취소',use:'지원되는 색상 사용',apply:'팔레트 색상 선택',unnamed:'이름 없는 색상',group:'그룹',
      export:'적용한 팔레트 ASE 저장',exportLimits:'현재 색상을 고정 RGB로 저장해요. 원래 색상 모델·정밀도, 빈 그룹과 글로벌·스폿 설정은 포함하지 않아요.',exported:'적용한 팔레트를 RGB ASE로 저장했어요.',
      none:'가져올 기존 또는 선택된 팔레트가 없어요.',loaded:'스와치 {0}개를 읽었어요.',saved:'이 브라우저에 팔레트를 저장했어요.',
      mem:'현재 창에만 팔레트를 보관했어요.',limits:'ASE: RGB와 Gray. ACO: RGB와 HSB(고정 sRGB로 변환). 스폿 색은 제외하고, 글로벌 색은 고정 색상으로만 가져옵니다.',
      unsupported:'{0}: {1} 색 모델은 제외했어요.',spot:'{0}: 스폿 색은 제외했어요.',unknownType:'{0}: 지원하지 않는 색 유형이어서 제외했어요.',
      hsbFixed:'{0}: HSB를 고정 sRGB 색상으로 변환했어요.',global:'{0}: 글로벌 연결 없이 고정 색상으로 가져옵니다.',block:'알 수 없는 데이터 블록 {1}은 제외했어요.',more:'다른 안내 {0}개',
      limit:'파일 또는 색상 수가 앱의 한도를 넘어요.',truncated:'스와치 파일이 잘렸거나 손상됐어요.',signature:'Adobe ASE 파일이 아니에요.',version:'ASE 1.0만 지원해요.',acoVersion:'ACO 버전 1과 2만 지원해요.',acoSections:'ACO 색상 섹션이 서로 다르거나 뒷부분 형식을 읽을 수 없어요.',
      name:'일부 색상·그룹 이름의 형식이 올바르지 않아요.',groups:'ASE 그룹의 시작과 끝이 맞지 않아요.',channel:'색상 값이 올바르지 않아요.',blockLength:'ASE 데이터 길이가 맞지 않아요.',
      noSupported:'사용 가능한 RGB/Gray/HSB 색상이 없어요. 기존 팔레트는 바뀌지 않았어요.',emptyGroup:'이름 없는 그룹'
    },
    en:{open:'Adobe Swatches',heading:'Adobe ASE / ACO Swatches',load:'Open ASE or ACO file',close:'Close',cancel:'Cancel',use:'Use supported colors',apply:'Choose palette color',unnamed:'Unnamed color',group:'Group',
      export:'Export applied palette as ASE',exportLimits:'Export current colors as fixed RGB. Original models or precision, empty groups, global links and spot settings are not included.',exported:'Exported the applied palette as RGB ASE.',
      none:'No saved or selected palette.',loaded:'Read {0} swatches.',saved:'Palette saved in this browser.',
      mem:'Palette is available in this window only.',limits:'ASE: RGB and Gray. ACO: RGB and HSB (converted to fixed sRGB). Spot colors are skipped; global colors are imported as fixed colors.',
      unsupported:'{0}: skipped unsupported {1} color model.',spot:'{0}: skipped a spot color.',unknownType:'{0}: skipped an unsupported color type.',
      hsbFixed:'{0}: HSB converted to a fixed sRGB color.',global:'{0}: imported as a fixed color without global linking.',block:'Skipped unknown data block {1}.',more:'{0} additional notices',
      limit:'The swatch file or number of colors is over the limit.',truncated:'The swatch file is incomplete or corrupted.',signature:'The file is not an Adobe ASE swatch file.',version:'Only ASE 1.0 is supported.',acoVersion:'Only ACO versions 1 and 2 are supported.',acoSections:'ACO color sections differ or contain unsupported trailing data.',
      name:'A swatch or group name is malformed.',groups:'ASE group boundaries do not match.',channel:'Invalid color channel value.',blockLength:'An ASE block has an invalid length.',
      noSupported:'No supported RGB/Gray/HSB swatches. The existing palette was not changed.',emptyGroup:'Unnamed group'
    }
  };
  const storeKey='cutStudioAsePaletteV1';
  const namesafe=v=>typeof v==='string'?clean(v).slice(0,MAX_NAME):'';
  function safe(value){
    if(!value||!Array.isArray(value.groups)||value.groups.length>MAX_BLOCKS||!Array.isArray(value.items)||value.items.length>MAX_COLORS)return null;
    const seen=new Set([0]), groups=[];
    for(const g of value.groups){
      if(!g||!Number.isInteger(g.id)||g.id<1||g.id>MAX_BLOCKS||seen.has(g.id)||!seen.has(g.parent))return null;
      seen.add(g.id);groups.push({id:g.id,name:namesafe(g.name),parent:g.parent});
    }
    const items=[];
    for(const c of value.items){
      if(!c||typeof c.hex!=='string'||!/^#[\da-f]{6}$/i.test(c.hex)||!seen.has(c.group))return null;
      items.push({name:namesafe(c.name),hex:c.hex,group:c.group});
    }
    const warnings=Array.isArray(value.warnings)?value.warnings.slice(0,128).filter(x=>x&&['unsupported','spot','unknownType','global','block','hsbFixed'].includes(x.code))
                  .map(x=>({code:x.code,name:namesafe(x.name),model:namesafe(x.model)})):[];
    return {groups,items,warnings,source:namesafe(value.source),more:Number.isInteger(value.more)?Math.max(0,Math.min(MAX_BLOCKS,value.more)):0};
  }
  function encode(value){
    const current=safe(value);
    if(!current?.items.length)throw Error('noSupported');
    const groups=new Map(current.groups.map(g=>[g.id,g]));
    const parts=[];
    const number=(n,size)=>{const b=new Uint8Array(size),d=new DataView(b.buffer);
      if(size===2)d.setUint16(0,n);else d.setUint32(0,n);return b;};
    const tag=s=>Uint8Array.from([...s].map(c=>c.charCodeAt(0)));
    function name(s){
      const b=new Uint8Array(2+2*(s.length+1)),d=new DataView(b.buffer);
      d.setUint16(0,s.length+1);
      for(let i=0;i<s.length;i++)d.setUint16(2+i*2,s.charCodeAt(i));
      // Avoid emitting a UTF-16 string this same tool would refuse on reimport.
      try{decoder.decode(b.subarray(2,-2));}catch{throw Error('name');}
      return b;
    }
    let blocks=0;
    function append(type,...fields){
      if(++blocks>MAX_BLOCKS)throw Error('limit');
      parts.push(number(type,2),number(fields.reduce((n,b)=>n+b.length,0),4),...fields);
    }
    const open=[],emitted=new Set();
    for(const item of current.items){
      const target=[];
      for(let id=item.group;id;id=groups.get(id).parent){
        target.unshift(id);
        if(target.length>MAX_NESTING)throw Error('limit');
      }
      let shared=0;
      while(shared<open.length&&shared<target.length&&open[shared]===target[shared])shared++;
      while(open.length>shared){append(0xc002);open.pop();}
      for(const id of target.slice(shared)){
        if(emitted.has(id))throw Error('groups');
        append(0xc001,name(groups.get(id).name));
        emitted.add(id);open.push(id);
      }
      const rgb=new Uint8Array(12),d=new DataView(rgb.buffer);
      for(let i=0;i<3;i++)d.setFloat32(i*4,parseInt(item.hex.slice(1+2*i,3+2*i),16)/255);
      append(1,name(item.name),tag('RGB '),rgb,number(2,2));
    }
    while(open.length){append(0xc002);open.pop();}
    const header=[tag('ASEF'),number(1,2),number(0,2),number(blocks,4)], all=[...header,...parts];
    const size=all.reduce((n,b)=>n+b.length,0);
    if(size>MAX_BYTES)throw Error('limit');
    const output=new Uint8Array(size);let index=0;
    for(const b of all){output.set(b,index);index+=b.length;}
    return output;
  }
  let palette=null, mounted=false;
  function language(){return words[document.documentElement.lang==='en'?'en':'ko'];}
  function text(key,...args){const word=language()[key];return (typeof word==='string'?word:language().truncated).replace(/\{([0-9])\}/g,(_,i)=>String(args[i]??''));}
  function node(tag,text){const x=document.createElement(tag);if(text!==undefined)x.textContent=text;return x;}
  function pathFor(groups,id){
    const names=[];
    for(let n=0;n<MAX_NESTING&&id;n++){
      const g=groups.get(id);if(!g)break;
      names.unshift(g.name||text('emptyGroup'));id=g.parent;
    }
    return names.join(' / ');
  }
  function rebuild(select){
    select.replaceChildren();
    select.setAttribute('aria-label',text('apply'));
    const first=node('option',text('apply'));first.value='';select.append(first);
    select.hidden=!palette?.items.length;
    if(!palette?.items.length)return;
    const groups=new Map(palette.groups.map(g=>[g.id,g]));
    let last=-1,target=select;
    palette.items.forEach((c,i)=>{
      if(c.group!==last){
        target=select;last=c.group;
        if(c.group){target=node('optgroup');target.label=pathFor(groups,c.group);select.append(target);}
      }
      const option=node('option',(c.name||text('unnamed'))+' · '+c.hex.toUpperCase());option.value=String(i);target.append(option);
    });
  }
  function bind(input,target=input.parentElement){
    if(!input||!target)return;
    const select=node('select');select.className='ase-swatches-select';select.dataset.aseFor=input.id||input.dataset.clipField||'color';
    select.addEventListener('change',()=>{
      const item=select.value===''?null:palette?.items[Number(select.value)];
      if(!item)return;
      input.value=item.hex;input.dispatchEvent(new Event('input',{bubbles:true}));input.dispatchEvent(new Event('change',{bubbles:true}));
      select.value='';
    });
    target.append(select);rebuild(select);
  }
  function mount(){
    if(mounted)return;
    const toolbar=document.querySelector('.media-toolbar');
    if(!toolbar)return;
    mounted=true;
    try{const str=localStorage.getItem(storeKey);if(str&&str.length<=MAX_BYTES)palette=safe(JSON.parse(str));}catch{}
    const button=node('button');button.id='ase-swatches';button.type='button';toolbar.append(button);
    const dialog=node('dialog');dialog.className='ase-swatches-dialog';dialog.setAttribute('aria-labelledby','ase-swatches-title');
    const heading=node('h2');heading.id='ase-swatches-title';
    const summary=node('p');summary.setAttribute('role','status');
    const limits=node('p'), list=node('ul'), restrictions=node('ul'), actions=node('div');actions.className='ase-swatches-actions';
    const file=node('input');file.id='ase-swatches-file';file.type='file';file.accept='.ase,.aco,application/octet-stream';file.hidden=true;
    const load=node('button'),close=node('button'),apply=node('button'),save=node('button');
    load.id='ase-swatches-load';close.id='ase-swatches-close';apply.id='ase-swatches-apply';
    save.id='ase-swatches-export';
    for(const b of [load,close,apply,save])b.type='button';
    actions.append(load,close,apply,save,file);dialog.append(heading,summary,limits,list,restrictions,actions);document.body.append(dialog);
    let selected=null,error='',status='',fetchId=0;
    function refresh(){
      button.textContent=text('open');heading.textContent=text('heading');limits.textContent=text('limits');
      load.textContent=text('load');close.textContent=text(selected?'cancel':'close');apply.textContent=text('use');
      apply.hidden=!selected;apply.disabled=!selected?.items.length;
      save.hidden=!!selected||!!error||!palette?.items.length;save.textContent=text('export');save.title=text('exportLimits');
      const view=selected||palette;
      summary.textContent=error?text(error):status?text(status):view?(view.source?view.source+' · ':'')+text('loaded',view.items.length):text('none');
      list.replaceChildren();restrictions.replaceChildren();
      if(!view)return;
      const groups=new Map(view.groups.map(g=>[g.id,g]));
      for(const item of view.items){
        const path=pathFor(groups,item.group), li=node('li'), swatch=node('span');
        swatch.className='ase-sample';swatch.style.setProperty('--ase-color',item.hex);swatch.setAttribute('aria-hidden','true');
        li.append(swatch,document.createTextNode((path?path+' / ':'')+(item.name||text('unnamed'))+' · '+item.hex.toUpperCase()));
        list.append(li);
      }
      for(const w of view.warnings)restrictions.append(node('li',text(w.code,w.name||text('unnamed'),w.model)));
      if(view.more)restrictions.append(node('li',text('more',view.more)));
    }
    function update(){for(const s of document.querySelectorAll('.ase-swatches-select'))rebuild(s);refresh();}
    button.addEventListener('click',()=>{if(dialog.open)return;selected=null;error=status='';refresh();dialog.showModal();});
    load.addEventListener('click',()=>file.click());
    close.addEventListener('click',()=>dialog.close());
    dialog.addEventListener('close',()=>{fetchId++;selected=null;error=status='';file.value='';});
    file.addEventListener('change',async()=>{
      const f=file.files?.[0];file.value='';if(!f)return;
      const current=++fetchId;selected=null;error=status='';
      try{
        if(f.size>MAX_BYTES)throw Error('limit');
        const buffer=await f.arrayBuffer();
        const parsed=/\.aco$/i.test(f.name)?parseAco(buffer):parse(buffer);
        if(current!==fetchId)return;
        selected={...parsed,source:namesafe(f.name)};
        if(!selected.items.length)error='noSupported';
      }catch(e){
        if(current!==fetchId)return;
        error=e.message;
      }
      refresh();
    });
    save.addEventListener('click',()=>{
      if(selected||error||!palette?.items.length||!window.confirm(text('exportLimits')))return;
      try{
        const bytes=encode(palette),url=URL.createObjectURL(new Blob([bytes],{type:'application/octet-stream'}));
        const link=node('a');link.href=url;link.download='cut-studio-swatches.ase';link.click();
        setTimeout(()=>URL.revokeObjectURL(url),2000);
        status='exported';
      }catch(e){error=e.message;}
      refresh();
    });
    apply.addEventListener('click',()=>{
      if(!selected?.items.length)return;
      palette=selected;selected=null;error='';status='saved';
      try{localStorage.setItem(storeKey,JSON.stringify(palette));}catch{status='mem';}
      update();
    });
    new MutationObserver(update).observe(document.documentElement,{attributes:true,attributeFilter:['lang']});
    update();
  }
  const api=Object.freeze({parse,parseAco,encode,bind,mount});
  if(typeof window==='undefined'){if(typeof module!=='undefined')module.exports=api;}else window.CutStudioASE=api;
})();
