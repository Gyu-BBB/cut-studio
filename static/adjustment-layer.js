(() => {
  const $=id=>document.getElementById(id);
  const msg=(a,b)=>document.documentElement.lang.startsWith('en')?b:a;
  const MAX_SIDE=1920;
  const TRACK_KEY='trackAdjustment';
  const clone=x=>JSON.parse(JSON.stringify(x));
  const groups=d=>d.version===2?d.targetIds:[d.targetId];
  function active(project) {
    const d=project[TRACK_KEY];
    if(!d?.enabled||!d.amount)return null;
    const o=project.tracks.findIndex(x=>x.id===d.ownerId);
    if(o<1||project.tracks[o].muted)return null;
    const allowed=project.tracks.slice(0,o).filter(t=>!t.muted&&groups(d).includes(t.id)).map(t=>t.id);
    if(!allowed.length)return null;
    return d.version===1?d:{...d,targetIds:allowed};
  }
  function apply(project,c,media,w,h){
    const d=active(project);
    if(!d||c.kind!=='image'||!groups(d).includes(c.trackId)||!w||!h||Math.max(w,h)>MAX_SIDE)return media;
    const key=[d.amount,...d.bounds].join(',');
    const old=cache.get(media);
    if(old?.key===key&&old.w===w&&old.h===h){cache.delete(media);cache.set(media,old);return old.canvas;}
    const canvas=document.createElement('canvas');canvas.width=w;canvas.height=h;
    const ctx=canvas.getContext('2d',{willReadFrequently:true});
    ctx.drawImage(media,0,0,w,h);
    const [x,y,bw,bh]=d.bounds;
    const l=Math.max(0,Math.ceil(w*x-.5)),t=Math.max(0,Math.ceil(h*y-.5));
    const r=Math.min(w,Math.ceil(w*(x+bw)-.5)),b=Math.min(h,Math.ceil(h*(y+bh)-.5));
    if(r>l&&b>t){
      const pixels=ctx.getImageData(l,t,r-l,b-t),data=pixels.data, mult=1+d.amount;
      for(let j=0;j<data.length;j+=4)for(let k=0;k<3;k++)data[j+k]=Math.floor(data[j+k]*mult+.5);
      ctx.putImageData(pixels,l,t);
    }
    cache.delete(media);
    if(cache.size>=4)cache.delete(cache.keys().next().value);
    cache.set(media,{key,w,h,canvas});return canvas;
  }
  const cache=new Map();
  function mount({get,commit,clear,notify,stop}){
    const dialog=$('adjustment-dialog'),form=$('adjustment-form'),owner=$('adjustment-owner'),target=$('adjustment-target');
    const keys=['x','y','width','height'];
    const names=()=>get().tracks.filter(t=>t.type==='visual'&&t.role!=='caption');
    const show=()=>{const d=get()[TRACK_KEY];$('adjustment-remove').disabled=!d;};
    function targets(saved){
      const rows=names(), oi=rows.findIndex(t=>t.id===owner.value);
      target.replaceChildren(...rows.slice(0,Math.max(0,oi)).reverse().map(t=>new Option(t.name,t.id)));
      for(const op of target.options)op.selected=!!saved?.includes(op.value);
      $('adjustment-apply').disabled=!target.options.length;
    }
    $('adjustment-open').addEventListener('click',()=>{
      if(dialog.open)return;
      const rows=names();if(rows.length<2){
        notify(msg('두 개 이상의 영상 트랙이 필요해요.','At least two visual tracks are required.'),true);return;
      }
      stop();const old=get()[TRACK_KEY], d=old?clone(old):{version:1,ownerId:rows.at(-1).id,targetId:rows.at(-2).id,enabled:true,amount:.2,bounds:[.25,.25,.5,.5]};
      owner.replaceChildren(...rows.slice(1).reverse().map(t=>new Option(t.name,t.id)));
      if(Array.from(owner.options).some(x=>x.value===d.ownerId))owner.value=d.ownerId;
      targets(groups(d));$('adjustment-enabled').checked=d.enabled;
      $('adjustment-amount').value=Math.round(d.amount*100);
      for(const [i,k] of keys.entries())$('adjustment-'+k).value=Number((d.bounds[i]*100).toFixed(2));
      $('adjustment-status').textContent='';show();dialog.showModal();
    });
    $('adjustment-close').addEventListener('click',()=>dialog.close());
    owner.addEventListener('change',()=>targets());
    $('adjustment-remove').addEventListener('click',()=>{clear();dialog.close();});
    form.addEventListener('submit',e=>{
      e.preventDefault();
      const bounds=keys.map(k=>$('adjustment-'+k).valueAsNumber/100), amount=$('adjustment-amount').valueAsNumber/100;
      const selected=Array.from(target.selectedOptions,op=>op.value);
      if(!owner.value||!selected.length||selected.length>8||!bounds.every(Number.isFinite)||bounds[2]<.01||bounds[3]<.01||
           bounds[0]+bounds[2]>1.000000001||bounds[1]+bounds[3]>1.000000001||!Number.isFinite(amount)){
        $('adjustment-status').textContent=msg('보정 범위와 밝기를 확인하세요.','Check the adjustment rectangle and brightness.');return;
      }
      const routing=selected.length===1?{version:1,targetId:selected[0]}:{version:2,targetIds:selected};
      if(commit({...routing,ownerId:owner.value,enabled:$('adjustment-enabled').checked,amount,bounds})){
        dialog.close();notify(msg('선택한 하위 이미지 그룹에 보정을 반영했어요.','Updated adjustment on the selected lower image groups.'));
      }
    });
  }
  window.CutStudioAdjustment={active,apply,mount};
})();
