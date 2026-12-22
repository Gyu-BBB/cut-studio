(() => {
  const $=id=>document.getElementById(id);
  const msg=(a,b)=>document.documentElement.lang.startsWith('en')?b:a;
  const clone=d=>JSON.parse(JSON.stringify(d));
  const limits={angle:[0,359],size:[6,128],opacity:[0,100]};
  function draw(canvas,d){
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
    let selected=null, draft=null, busy=false;
    const status=m=>{$('fill-layer-status').textContent=m;};
    const show=()=>{
      $('fill-layer-second-control').hidden=draft.mode==='solid';
      $('fill-layer-angle-control').hidden=draft.mode!=='gradient';
      $('fill-layer-size-control').hidden=draft.mode!=='checker';
      draw(preview,draft);
    };
    function open(id=null){
      if(dialog.open)return;
      selected=get(id);if(!selected)return;
      const {width,height,doc}=selected, factor=Math.min(1,1920/Math.max(width,height));
      draft=doc?clone(doc):{version:1,width:Math.round(width*factor),height:Math.round(height*factor),mode:'solid',
        first:'#ff0000',second:'#0000ff',angle:0,size:32,opacity:1};
      $('fill-layer-mode').value=draft.mode;$('fill-layer-first').value=draft.first;$('fill-layer-second').value=draft.second;
      for(const key of Object.keys(limits))$('fill-layer-'+key).value=key==='opacity'?draft[key]*100:draft[key];
      const f=Math.min(1,640/Math.max(draft.width,draft.height));preview.width=Math.round(draft.width*f);preview.height=Math.round(draft.height*f);
      preview.style.aspectRatio=preview.width+' / '+preview.height;preview.style.setProperty('--fill-preview-ratio',preview.width/preview.height);
      status('');show();dialog.showModal();
    }
    $('fill-layer-open').addEventListener('click',()=>open());
    $('fill-layer-close').addEventListener('click',()=>{if(!busy)dialog.close();});
    dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
    const read=()=>{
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
      e.preventDefault();if(busy)return;
      const selectedContext=selected, data=clone(draft);
      busy=true;$('fill-layer-save').disabled=$('fill-layer-close').disabled=true;
      try{
        const target=document.createElement('canvas');target.width=data.width;target.height=data.height;draw(target,data);
        const blob=await new Promise(r=>target.toBlob(r,'image/png'));
        if(!blob)throw Error(msg('채우기 이미지를 만들지 못했어요.','Could not create the fill image.'));
        await commit(selectedContext,data,blob);dialog.close();notify(msg('편집 가능한 채우기 레이어를 저장했어요.','Saved the editable fill layer.'));
      }catch(err){status(err.message);}
      finally{busy=false;$('fill-layer-save').disabled=$('fill-layer-close').disabled=false;}
    });
    return {open,label:()=>msg('채우기 레이어 편집','Edit fill layer')};
  }
  window.CutStudioFillLayer={mount};
})();
