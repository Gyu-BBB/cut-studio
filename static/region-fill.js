(() => {
  const $=id=>document.getElementById(id);
  const terms={
    title:['선택 영역 채우기','Fill image selection'],
    source:['원본 이미지를 불러오지 못했어요.','Could not load the original image.'],
    invalid:['사각형 범위 또는 올가미 점을 확인하세요.','Check the rectangle or lasso points.'],
    applied:['선택 영역을 채웠어요. 원본은 그대로예요.','Filled the selection. The original is unchanged.']
  };
  const tr=k=>terms[k][document.documentElement.lang.startsWith('en')?1:0];
  const clone=d=>JSON.parse(JSON.stringify(d));
  const norm=v=>Math.round(Math.max(0,Math.min(1,v))*10000)/10000;
  const area=pts=>{
    if(pts.length<3)return false;
    const [a,...others]=pts;
    return others.some((b,i)=>others.slice(i+1).some(c=>Math.abs((b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]))>1e-8));
  };
  const good=d=>d.mode==='lasso'?area(d.vertices):d.bounds[2]>=.004&&d.bounds[3]>=.004;
  function trace(g,d,w,h){
    if(d.mode==='rectangle'){
      const [x,y,r,b]=d.bounds;g.rect(x*w,y*h,r*w,b*h);
    }else{
      d.vertices.forEach(([x,y],i)=>i?g.lineTo(x*w,y*h):g.moveTo(x*w,y*h));g.closePath();
    }
  }
  function paint(canvas,img,d,guides=false){
    const g=canvas.getContext('2d'),w=canvas.width,h=canvas.height;
    g.clearRect(0,0,w,h);g.imageSmoothingEnabled=guides;g.drawImage(img,0,0,w,h);
    if(good(d)){
      g.save();g.globalCompositeOperation='source-atop';g.fillStyle=d.color;g.beginPath();
      if(d.invert)g.rect(0,0,w,h);
      trace(g,d,w,h);g.fill('evenodd');g.restore();
    }
    if(guides){
      g.save();g.beginPath();trace(g,d,w,h);g.lineWidth=1;g.setLineDash([4,3]);g.strokeStyle='#ffffff';
      g.shadowColor='#000';g.shadowBlur=3;g.stroke();g.restore();
      if(d.mode==='lasso'){
        g.fillStyle='#ffffff';
        for(const [x,y] of d.vertices){g.beginPath();g.arc(x*w,y*h,2.5,0,Math.PI*2);g.fill();}
      }
    }
  }
  function mount({get,commit,notify}){
    const dialog=$('region-dialog'),canvas=$('region-canvas'), form=$('region-form'),apply=$('region-save');
    const coord=['x','y','width','height'];
    let context=null,draft=null,image=null,drag=null,pending=false;
    const visible=()=>{
      $('region-bounds').hidden=draft.mode!=='rectangle';
      $('region-lasso-tools').hidden=draft.mode!=='lasso';
      $('region-back').disabled=!draft.vertices.length;
      apply.disabled=pending||!image||!good(draft);
    };
    const draw=()=>{if(image)paint(canvas,image,draft,true);visible();};
    const fillBounds=()=>coord.forEach((key,i)=>$('region-'+key).value=Number((draft.bounds[i]*100).toFixed(2)));
    const position=e=>{const r=canvas.getBoundingClientRect();return [norm((e.clientX-r.left)/r.width),norm((e.clientY-r.top)/r.height)];};
    function bounds(a,b){
      const x=Math.min(a[0],b[0]),y=Math.min(a[1],b[1]);
      draft.bounds=[x,y,norm(Math.abs(a[0]-b[0])),norm(Math.abs(a[1]-b[1]))];fillBounds();
    }
    function open(id){
      if(dialog.open)return;
      const selection=get(id);if(!selection)return;
      context=selection;image=null;drag=null;
      const a=selection.source;
      draft=selection.doc?clone(selection.doc):{version:1,originalId:a.id,mode:'rectangle',bounds:[.25,.25,.5,.5],vertices:[],invert:false,color:'#e65a3d'};
      $('region-mode').value=draft.mode;$('region-invert').checked=draft.invert;$('region-color').value=draft.color;fillBounds();
      const factor=Math.min(1,680/Math.max(a.width,a.height));canvas.width=Math.round(a.width*factor);canvas.height=Math.round(a.height*factor);
      canvas.style.aspectRatio=canvas.width+' / '+canvas.height;canvas.style.setProperty('--region-ratio',canvas.width/canvas.height);
      $('region-status').textContent='';
      dialog.showModal();visible();
      const candidate=new Image();
      candidate.onload=()=>{
        if(context!==selection||!dialog.open)return;
        if(candidate.naturalWidth!==a.width||candidate.naturalHeight!==a.height){$('region-status').textContent=tr('source');return;}
        image=candidate;draw();
      };
      candidate.onerror=()=>{if(context===selection&&dialog.open)$('region-status').textContent=tr('source');};
      candidate.src=a.previewUrl||a.url;
    }
    $('region-close').addEventListener('click',()=>{if(!pending)dialog.close();});
    dialog.addEventListener('cancel',e=>{if(pending)e.preventDefault();});
    dialog.addEventListener('cancel',e=>{if(pending)e.preventDefault();});
    $('region-mode').addEventListener('change',e=>{draft.mode=e.target.value;drag=null;draw();});
    $('region-back').addEventListener('click',()=>{draft.vertices.pop();draw();});
    $('region-clear').addEventListener('click',()=>{draft.vertices=[];draw();});
    $('region-color').addEventListener('input',e=>{draft.color=e.target.value;draw();});
    $('region-invert').addEventListener('change',e=>{draft.invert=e.target.checked;draw();});
    for(const [i,key] of coord.entries())$('region-'+key).addEventListener('change',e=>{
      if(!Number.isFinite(e.target.valueAsNumber)){fillBounds();return;}
      draft.bounds[i]=norm(e.target.valueAsNumber/100);
      if(i<2)draft.bounds[i]=Math.min(draft.bounds[i],.996);
      draft.bounds[2]=norm(Math.max(.004,Math.min(draft.bounds[2],1-draft.bounds[0])));
      draft.bounds[3]=norm(Math.max(.004,Math.min(draft.bounds[3],1-draft.bounds[1])));
      fillBounds();draw();
    });
    canvas.addEventListener('pointerdown',e=>{
      if(!image||pending||e.button!==0)return;
      if(draft.mode==='lasso'){
        if(draft.vertices.length<20){draft.vertices.push(position(e));draw();}return;
      }
      drag={id:e.pointerId,a:position(e),old:draft.bounds.slice()};canvas.setPointerCapture(e.pointerId);
    });
    canvas.addEventListener('pointermove',e=>{if(drag?.id===e.pointerId){bounds(drag.a,position(e));draw();}});
    canvas.addEventListener('pointerup',e=>{if(drag?.id===e.pointerId){
      bounds(drag.a,position(e));if(!good(draft)){draft.bounds=drag.old;fillBounds();}drag=null;draw();
    }});
    canvas.addEventListener('pointercancel',e=>{if(drag?.id===e.pointerId){draft.bounds=drag.old;drag=null;fillBounds();draw();}});
    form.addEventListener('submit',async e=>{
      e.preventDefault();if(pending||!image)return;
      if(!good(draft)){$('region-status').textContent=tr('invalid');return;}
      const data=clone(draft),selected=context;
      pending=true;visible();$('region-close').disabled=true;
      try{
        const render=document.createElement('canvas');render.width=selected.source.width;render.height=selected.source.height;
        paint(render,image,data);
        const png=await new Promise(r=>render.toBlob(r,'image/png'));if(!png)throw Error(tr('source'));
        await commit(selected,data,png);dialog.close();notify(tr('applied'));
      }catch(err){$('region-status').textContent=err.message;}
      finally{pending=false;$('region-close').disabled=false;visible();}
    });
    return {open,label:()=>tr('title')};
  }
  window.CutStudioRegion={mount};
})();
