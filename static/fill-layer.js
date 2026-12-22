(() => {
  const $=id=>document.getElementById(id);
  const msg=(a,b)=>document.documentElement.lang.startsWith('en')?b:a;
  const clone=d=>JSON.parse(JSON.stringify(d));
  const limits={angle:[0,359],size:[6,128],opacity:[0,100]};
  function draw(canvas,d){
    if(d.mode==='grd'){window.CutStudioGRD.raster(canvas,d.grd,d.angle,d.opacity);return;}
    const ctx=canvas.getContext('2d'),w=canvas.width,h=canvas.height;
    ctx.clearRect(0,0,w,h);ctx.save();ctx.globalAlpha=d.opacity;
    if(d.mode==='gradient'){
      const radians=d.angle*Math.PI/180,x=Math.cos(radians),y=Math.sin(radians);
      const l=(Math.abs(x)*w+Math.abs(y)*h)/2;
      const gradient=ctx.createLinearGradient(w/2-x*l,h/2-y*l,w/2+x*l,h/2+y*l);
      gradient.addColorStop(0,d.first);gradient.addColorStop(1,d.second);
      ctx.fillStyle=gradient;
    }else if(d.mode==='checker'){
      const factor=Math.min(w/d.width,h/d.height), p=Math.max(1,Math.round(d.size*factor));
      const cell=document.createElement('canvas');cell.width=cell.height=p*2;
      const c=cell.getContext('2d');c.fillStyle=d.first;c.fillRect(0,0,p*2,p*2);c.fillStyle=d.second;c.fillRect(p,0,p,p);c.fillRect(0,p,p,p);
      ctx.fillStyle=ctx.createPattern(cell,'repeat');
    }else ctx.fillStyle=d.first;
    ctx.fillRect(0,0,w,h);ctx.restore();
  }
  function mount({get,commit,notify,collection}){
    const dialog=$('fill-layer-dialog'), form=$('fill-layer-form'), preview=$('fill-layer-preview');
    let selected=null, draft=null, busy=false, generation=0, importBlocked=false;
    const grdFile=$('fill-grd-file'), grdStops=$('fill-grd-stops');
    const GRD=window.CutStudioGRD, grdExport=$('fill-grd-export'), grdCollection=$('fill-grd-collection-export');
    const grdInspect=$('fill-grd-inspect'), grdChoose=$('fill-grd-selection'), grdUse=$('fill-grd-use'), readout=$('fill-grd-inspect-values');
    let entries=[];
    const node=(type,text)=>{const el=document.createElement(type);el.textContent=text;return el;};
    function lockImport(lock){importBlocked=lock;$('fill-layer-save').disabled=lock;grdExport.disabled=lock;}
    function resetImport(){
      entries=[];grdInspect.hidden=true;grdChoose.replaceChildren();readout.replaceChildren();grdUse.hidden=true;
    }
    function prepare(preset){
      lockImport(false);draft.grd=GRD.toEditable(preset);draft.mode='grd';
      $('fill-layer-mode').querySelector('[value=grd]').hidden=false;$('fill-layer-mode').value='grd';
      status(msg('RGB와 알파 정지점을 가져왔어요. 컷 스튜디오의 선형 보간으로 편집할 수 있어요.','Imported RGB and alpha stops with editable Cut Studio linear interpolation.'));
      stops();show();
    }
    function inspectRow(){
      const idx=Number(grdChoose.value),row=entries[idx];
      readout.replaceChildren();grdUse.disabled=!row?.editable;grdUse.hidden=entries.length<2;
      if(!row)return;
      if(!row.preset){
        status(msg('이 그라디언트의 정지점 형식은 읽거나 가져올 수 없어요.','Cannot read or import this gradient’s stop format.'));
        return;
      }
      const {preset}=row;
      const fmt=n=>new Intl.NumberFormat(document.documentElement.lang,{maximumFractionDigits:6,useGrouping:false}).format(n);
      readout.append(node('p',msg('원본 스무딩 ','Source smoothness ')+fmt(preset.smoothness/4096*100)+'%'));
      for(const [key,label] of [['colors',msg('원본 색 정지점','Source color stops')],['alphas',msg('원본 불투명도 정지점','Source opacity stops')]]){
        const group=node('div',''), rows=node('ul','');
        group.dataset.grdTrack=key;group.append(node('strong',label),rows);readout.append(group);
        for(const stop of preset[key]){
          const v=key==='colors'?stop.value:fmt(stop.value)+'%';
          rows.append(node('li',stop.at+' / 4096 · '+v+' · '+msg('중간점 ','midpoint ')+fmt(stop.midpoint)+'%'));
        }
      }
      if(!row.editable){
        status(msg('이 GRD의 스무딩 또는 중간점 방식은 보존할 수 없어요. 스무딩 0%, 중간점 50%인 사전 설정만 지원해요.',
          'This GRD uses unsupported smoothness or midpoints. Only 0% smoothness and 50% midpoints can be imported.'));
      }else if(entries.length>1){
        status(msg('정지점을 확인하고 선택한 그라디언트 사용을 누르세요.','Inspect the stops, then choose Use selected gradient.'));
      }
    }
    grdChoose.addEventListener('change',()=>{lockImport(true);inspectRow();});
    grdUse.addEventListener('click',()=>{
      if(!busy&&entries.length>1&&entries[Number(grdChoose.value)]?.editable){
        prepare(entries[Number(grdChoose.value)].preset);grdUse.disabled=true;
      }
    });
    function stops(){
      grdStops.replaceChildren();
      if(!draft?.grd)return;
      const label=(root,caption)=>{
        const s=document.createElement('label');s.textContent=caption;root.append(s);return s;
      };
      const named=document.createElement('p');named.textContent=draft.grd.name;grdStops.append(named);
      for(const [key,cap] of [['colors',msg('색 정지점','Color stops')],['alphas',msg('불투명도 정지점','Opacity stops')]]){
        const group=document.createElement('fieldset'), legend=document.createElement('legend');legend.textContent=cap;group.append(legend);grdStops.append(group);
        const series=draft.grd[key];
        series.forEach((row,i)=>{
          const line=document.createElement('div');line.className='fill-layer-fields';group.append(line);
          const pos=document.createElement('input');pos.type='number';pos.step='1';pos.value=row.at;
          pos.min=i?series[i-1].at+1:0;pos.max=i<series.length-1?series[i+1].at-1:4096;
          pos.disabled=!i||i===series.length-1;pos.dataset.grdStopPosition=key+'-'+i;
          label(line,msg('위치 (0–4096)','Position (0–4096)')).append(pos);
          pos.addEventListener('change',()=>{
            const v=pos.valueAsNumber;
            if(!Number.isInteger(v)||v<=series[i-1].at||v>=series[i+1].at){pos.value=row.at;return;}
            row.at=v;stops();show();
          });
          const value=document.createElement('input');value.type=key==='colors'?'color':'number';value.value=row.value;
          if(key==='alphas'){value.min='0';value.max='100';value.step='any';}
          value.dataset.grdStopValue=key+'-'+i;label(line,key==='colors'?msg('색','Color'):msg('불투명도 (%)','Opacity (%)')).append(value);
          value.addEventListener('change',()=>{
            if(key==='colors')row.value=value.value;
            else if(Number.isFinite(value.valueAsNumber)&&value.valueAsNumber>=0&&value.valueAsNumber<=100)row.value=value.valueAsNumber;
            else value.value=row.value;
            show();
          });
        });
      }
    }
    const status=m=>{$('fill-layer-status').textContent=m;};
    const show=()=>{
      $('fill-layer-first-control').hidden=draft.mode==='grd';
      $('fill-layer-second-control').hidden=draft.mode==='solid'||draft.mode==='grd';
      $('fill-layer-angle-control').hidden=!['gradient','grd'].includes(draft.mode);
      grdStops.hidden=grdExport.hidden=draft.mode!=='grd';
      grdExport.textContent=msg('GRD 정지점 저장','Export GRD stops');
      grdExport.title=msg('RGB와 불투명도 정지점만 저장해요. 채우기 각도와 전체 불투명도는 포함하지 않아요.', 'Export RGB and opacity stops only. Fill angle and overall opacity are not included.');
      $('fill-layer-size-control').hidden=draft.mode!=='checker';
      const quantity=collection(selected.projectId).length;
      grdCollection.hidden=quantity<2;
      grdCollection.disabled=quantity>16;
      grdCollection.textContent=msg('프로젝트 GRD 컬렉션 저장','Export project GRD collection')+' ('+quantity+')';
      grdCollection.title=msg('현재 프로젝트에 반영된 그라디언트 정지점을 모아 저장합니다. 편집 중인 초안은 빠집니다.',
        'Export the gradients applied to this project. Unapplied edits are omitted.');
      draw(preview,draft);
    };
    function open(id=null){
      if(dialog.open)return;
      selected=get(id);if(!selected)return;
      const {width,height,doc}=selected, factor=Math.min(1,1920/Math.max(width,height));
      draft=doc?clone(doc):{version:1,width:Math.round(width*factor),height:Math.round(height*factor),mode:'solid',
        first:'#ff0000',second:'#0000ff',angle:0,size:32,opacity:1};
      generation++;grdFile.value='';resetImport();lockImport(false);
      $('fill-layer-mode').querySelector('[value=grd]').hidden=!draft.grd;
      $('fill-layer-mode').value=draft.mode;$('fill-layer-first').value=draft.first;$('fill-layer-second').value=draft.second;
      for(const key of Object.keys(limits))$('fill-layer-'+key).value=key==='opacity'?draft[key]*100:draft[key];
      const f=Math.min(1,640/Math.max(draft.width,draft.height));preview.width=Math.round(draft.width*f);preview.height=Math.round(draft.height*f);
      preview.style.aspectRatio=preview.width+' / '+preview.height;preview.style.setProperty('--fill-preview-ratio',preview.width/preview.height);
      status('');stops();show();dialog.showModal();
    }
    $('fill-layer-open').addEventListener('click',()=>open());
    $('fill-layer-close').addEventListener('click',()=>{if(!busy)dialog.close();});
    dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
    dialog.addEventListener('close',()=>{generation++;grdFile.value='';resetImport();});
    grdFile.addEventListener('change',async()=>{
      const file=grdFile.files[0], token=++generation;
      if(!file)return;
      resetImport();lockImport(true);
      try{
        if(!/\.grd$/i.test(file.name)||file.size>GRD.MAX_FILE)throw Error('GRD_UNSUPPORTED');
        const result=GRD.inspect(new Uint8Array(await file.arrayBuffer()));
        if(token!==generation||!dialog.open||busy)return;
        entries=result;grdInspect.hidden=false;
        $('fill-grd-selection-heading').textContent=msg('파일 내 그라디언트','Gradients in file');
        grdUse.textContent=msg('선택한 그라디언트 사용','Use selected gradient');
        for(const [i,row] of entries.entries()){
          grdChoose.append(new Option((i+1)+'. '+(row.name||msg('이름 없음','Untitled'))+
            (row.editable?'':msg(' · 읽기 전용 또는 미지원',' · Read-only or unsupported')),String(i)));
        }
        $('fill-grd-selection-label').hidden=entries.length<2;
        inspectRow();
        if(entries.length===1&&entries[0].editable)prepare(entries[0].preset);
      }catch(err){
        if(token!==generation||!dialog.open||busy)return;
        status(msg('지원하는 Photoshop GRD v5 RGB 사용자 정지점 파일이 아니에요.','This is not a supported Photoshop GRD v5 custom RGB stop file.'));
      }
    });
    grdExport.addEventListener('click',()=>{
      if(importBlocked||busy||draft?.mode!=='grd'||!draft.grd)return;
      try{
        const bytes=GRD.encode(draft.grd);
        const url=URL.createObjectURL(new Blob([bytes],{type:'application/octet-stream'}));
        const link=document.createElement('a');link.href=url;link.download='cut-studio-gradient.grd';link.click();
        setTimeout(()=>URL.revokeObjectURL(url),2000);
        status(msg('RGB와 불투명도 정지점을 저장했어요. 각도와 전체 불투명도는 포함하지 않았어요.',
          'Saved RGB and opacity stops. Fill angle and overall opacity were not included.'));
      }catch{
        status(msg('이 정지점은 GRD로 저장할 수 없어요.','These stops cannot be written as a GRD.'));
      }
    });
    grdCollection.addEventListener('click',()=>{
      if(busy||!selected)return;
      const presets=collection(selected.projectId);
      if(presets.length<2||presets.length>16)return;
      try{
        const bytes=GRD.encodeCollection(presets);
        const url=URL.createObjectURL(new Blob([bytes],{type:'application/octet-stream'}));
        const link=document.createElement('a');link.href=url;link.download='cut-studio-gradient-collection.grd';link.click();
        setTimeout(()=>URL.revokeObjectURL(url),2000);
        status(msg('프로젝트에 적용된 정지점만 저장했어요. 편집 중인 초안, 각도와 전체 불투명도는 제외했어요.',
          'Saved applied project stops only. Unapplied edits, fill angle and overall opacity were omitted.'));
      }catch{
        status(msg('컬렉션이 GRD 정지점 지원 범위 또는 파일 한도를 넘어요. 개별 그라디언트를 저장해 주세요.',
          'The collection exceeds GRD stop or file limits. Export individual gradients instead.'));
      }
    });
    const read=ev=>{
      if(ev.target===grdFile||grdStops.contains(ev.target)||grdInspect.contains(ev.target))return;
      if(ev.target===$('fill-layer-mode')&&importBlocked){lockImport(false);status('');}
      draft.mode=$('fill-layer-mode').value;draft.first=$('fill-layer-first').value;draft.second=$('fill-layer-second').value;
      for(const [key,[lo,hi]] of Object.entries(limits)){
        const v=$('fill-layer-'+key).valueAsNumber;
        if(!Number.isFinite(v))continue;
        const n=Math.max(lo,Math.min(hi,Math.round(v)));draft[key]=key==='opacity'?n/100:n;
      }
      show();
    };
    form.addEventListener('input',read);form.addEventListener('change',read);
    form.addEventListener('submit',async e=>{
      e.preventDefault();if(busy||importBlocked)return;
      const selectedContext=selected, data=clone(draft);
      if(data.mode!=='grd')delete data.grd;
      busy=true;generation++;grdExport.disabled=grdFile.disabled=$('fill-layer-save').disabled=$('fill-layer-close').disabled=true;
      try{
        const target=document.createElement('canvas');target.width=data.width;target.height=data.height;draw(target,data);
        const blob=await new Promise(r=>target.toBlob(r,'image/png'));
        if(!blob)throw Error(msg('채우기 이미지를 만들지 못했어요.','Could not create the fill image.'));
        await commit(selectedContext,data,blob);dialog.close();notify(msg('편집 가능한 채우기 레이어를 저장했어요.','Saved the editable fill layer.'));
      }catch(err){status(err.message);}
      finally{busy=false;grdExport.disabled=grdFile.disabled=$('fill-layer-save').disabled=$('fill-layer-close').disabled=false;}
    });
    return {open,label:()=>msg('채우기 레이어 편집','Edit fill layer')};
  }
  window.CutStudioFillLayer={mount};
})();
