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
  function mount({get,commit,notify}){
    const dialog=$('fill-layer-dialog'), form=$('fill-layer-form'), preview=$('fill-layer-preview');
    let selected=null, draft=null, busy=false, generation=0, importBlocked=false;
    const grdFile=$('fill-grd-file'), grdStops=$('fill-grd-stops');
    const GRD=window.CutStudioGRD;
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
      grdStops.hidden=draft.mode!=='grd';
      $('fill-layer-size-control').hidden=draft.mode!=='checker';
      draw(preview,draft);
    };
    function open(id=null){
      if(dialog.open)return;
      selected=get(id);if(!selected)return;
      const {width,height,doc}=selected, factor=Math.min(1,1920/Math.max(width,height));
      draft=doc?clone(doc):{version:1,width:Math.round(width*factor),height:Math.round(height*factor),mode:'solid',
        first:'#ff0000',second:'#0000ff',angle:0,size:32,opacity:1};
      generation++;grdFile.value='';importBlocked=false;$('fill-layer-save').disabled=false;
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
    dialog.addEventListener('close',()=>{generation++;grdFile.value='';});
    grdFile.addEventListener('change',async()=>{
      const file=grdFile.files[0], token=++generation;
      if(!file)return;
      importBlocked=true;$('fill-layer-save').disabled=true;
      try{
        if(!/\.grd$/i.test(file.name)||file.size>GRD.MAX_FILE)throw Error('GRD_UNSUPPORTED');
        const preset=GRD.toEditable(GRD.parse(new Uint8Array(await file.arrayBuffer())));
        if(token!==generation||!dialog.open||busy)return;
        importBlocked=false;$('fill-layer-save').disabled=false;
        draft.grd=preset;draft.mode='grd';
        $('fill-layer-mode').querySelector('[value=grd]').hidden=false;$('fill-layer-mode').value='grd';
        status(msg('RGB와 알파 정지점을 가져왔어요. 컷 스튜디오의 선형 보간으로 편집할 수 있어요.','Imported RGB and alpha stops with editable Cut Studio linear interpolation.'));
        stops();show();
      }catch(err){
        if(token!==generation||!dialog.open||busy)return;
        status(err.message==='GRD_INTERPOLATION'?msg('이 GRD의 스무딩 또는 중간점 방식은 보존할 수 없어요. 스무딩 0%, 중간점 50%인 사전 설정만 지원해요.',
            'This GRD uses unsupported smoothness or midpoints. Only 0% smoothness and 50% midpoints can be imported.')
          :msg('단일 Photoshop GRD v5 RGB 사용자 정지점 파일만 지원해요.','Only single Photoshop GRD v5 files with custom RGB stops are supported.'));
      }
    });
    const read=ev=>{
      if(ev.target===grdFile||grdStops.contains(ev.target))return;
      if(ev.target===$('fill-layer-mode')&&importBlocked){importBlocked=false;$('fill-layer-save').disabled=false;status('');}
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
      busy=true;generation++;grdFile.disabled=$('fill-layer-save').disabled=$('fill-layer-close').disabled=true;
      try{
        const target=document.createElement('canvas');target.width=data.width;target.height=data.height;draw(target,data);
        const blob=await new Promise(r=>target.toBlob(r,'image/png'));
        if(!blob)throw Error(msg('채우기 이미지를 만들지 못했어요.','Could not create the fill image.'));
        await commit(selectedContext,data,blob);dialog.close();notify(msg('편집 가능한 채우기 레이어를 저장했어요.','Saved the editable fill layer.'));
      }catch(err){status(err.message);}
      finally{busy=false;grdFile.disabled=$('fill-layer-save').disabled=$('fill-layer-close').disabled=false;}
    });
    return {open,label:()=>msg('채우기 레이어 편집','Edit fill layer')};
  }
  window.CutStudioFillLayer={mount};
})();
