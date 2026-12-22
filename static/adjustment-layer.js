(() => {
  const $=id=>document.getElementById(id);
  const msg=(a,b)=>document.documentElement.lang.startsWith('en')?b:a;
  const MAX_SIDE=1920;
  const BRIGHTNESS='trackAdjustment',COLOR='trackColorAdjustment';
  const clone=x=>JSON.parse(JSON.stringify(x));
  const groups=d=>d.version===1?[d.targetId]:d.targetIds;
  function active(project,key=BRIGHTNESS) {
    const d=project[key];
    if(!d?.enabled||!(d.version===3?d.rgb.some(Boolean):d.amount||d.operation==='invert'||d.operation==='posterize'))return null;
    const o=project.tracks.findIndex(x=>x.id===d.ownerId);
    if(o<1||project.tracks[o].muted)return null;
    const allowed=project.tracks.slice(0,o).filter(t=>!t.muted&&groups(d).includes(t.id)).map(t=>t.id);
    if(!allowed.length)return null;
    return d.version===1?d:{...d,targetIds:allowed};
  }
  const videoMessage=()=>msg('RGB 영상 보정은 같은 FPS의 검증된 짧은 BT.709 H.264 원본과 정속·시작점 0·정수 픽셀 배치의 일반 컷만 지원해요.',
    'Video RGB needs a verified short BT.709 H.264 source with matching FPS, at normal speed, source in-point zero, and integer raster placement.');
  function fitted(project,c,a){
    if(!a?.width||!a.height)return null;
    const f=Math.min(project.width/a.width,project.height/a.height)*c.scale;
    const dw=a.width*f,dh=a.height*f,w=Math.round(dw),h=Math.round(dh);
    if([dw,dh,project.width*c.x-dw/2,project.height*c.y-dh/2].some(n=>Math.abs(n-Math.round(n))>1e-6)
      ||w%2||h%2||Math.min(w,h)<2||Math.max(w,h)>640||w*h>307200)return null;
    return [w,h];
  }
  function videoRoute(project,c,a,override){
    if(c.kind!=='video')return null;
    const d=active(override?{...project,[COLOR]:override}:project,COLOR);
    if(!d?.includeVideo||!groups(d).includes(c.trackId))return null;
    const fps=project.fps, info=a?.rgbVideoSource;
    const duration=Math.round(c.duration*fps);
    const outgoing=project.clips.some(x=>!project.tracks.some(t=>t.id===x.trackId&&t.muted)&&x.transition?.fromId===c.id);
    const keys=['transition','multicamGroup','stabilization','avPeerId','audioDetached','maskCompound','maskKeys',
      'maskFrameEdits','maskSimilarity','trackMatte','transformKeys','motionKeys','lutId','rotation','cropLeft','cropRight',
      'cropTop','cropBottom','fadeIn','fadeOut'];
    return !!fitted(project,c,a)&&info?.fps===fps&&duration>=1&&duration<=Math.min(180,info.frames)&&c.sourceIn===0&&!a.previewUrl&&!outgoing
      &&(c.ratePercent??100)===100&&c.freezeAt==null&&!c.reverseVideo&&(c.opacity??1)===1&&(c.maskShape??'none')==='none'
      &&!(c.brightness??0)&&(c.contrast??1)===1&&(c.saturation??1)===1
      &&!keys.some(k=>Array.isArray(c[k])?c[k].length:typeof c[k]==='object'&&c[k]!=null?Object.keys(c[k]).length:c[k])
      &&(c.endX==null||c.endX===c.x)&&(c.endY==null||c.endY===c.y)
      &&!c.effects?.some(f=>f.enabled!==false)?'original':'unsupported';
  }
  function canUseVideo(project,recipe){
    const assets=new Map(project.assets.map(a=>[a.id,a]));
    const mattes=window.CutStudioTrackMatte?.sourceRefs(project)??new Set();let pixels=0;
    for(const c of project.clips){
      if(mattes.has(c.trackId))continue;
      const a=assets.get(c.assetId),route=videoRoute(project,c,a,recipe);
      if(route==='unsupported')return videoMessage();
      if(route==='original'){const [w,h]=fitted(project,c,a);pixels+=w*h*Math.round(c.duration*project.fps);}
    }
    return pixels>48000000?msg('RGB 영상 보정 계산량을 넘었어요. 적용할 영상 구간이나 그룹을 줄이세요.',
      'A video RGB workload limit was reached. Shorten the target videos or select fewer groups.'):'';
  }
  function apply(project,c,media,w,h,a){
    const video=c.kind==='video';
    if(video){
      if(videoRoute(project,c,a)!=='original')return media;
      [w,h]=fitted(project,c,a);
    }else if(c.kind!=='image')return media;
    if(!w||!h||Math.max(w,h)>MAX_SIDE)return media;
    const recipes=(video?[COLOR]:[BRIGHTNESS,COLOR]).map(name=>active(project,name)).filter(d=>d&&groups(d).includes(c.trackId));
    if(!recipes.length)return media;
    const key=recipes.map(d=>[d.version,d.operation,d.levels,d.amount,...(d.rgb??[]),...d.bounds].join(',')).join(';');
    const old=cache.get(media);
    if(!video&&old?.key===key&&old.w===w&&old.h===h){cache.delete(media);cache.set(media,old);return old.canvas;}
    const canvas=video&&old?.w===w&&old?.h===h?old.canvas:document.createElement('canvas');
    if(canvas.width!==w)canvas.width=w;if(canvas.height!==h)canvas.height=h;
    const ctx=canvas.getContext('2d',{willReadFrequently:true});
    if(video)ctx.clearRect(0,0,w,h);
    ctx.drawImage(media,0,0,w,h);
    for(const d of recipes){
      const [x,y,bw,bh]=d.bounds;
      const l=Math.max(0,Math.ceil(w*x-.5)),t=Math.max(0,Math.ceil(h*y-.5));
      const r=Math.min(w,Math.ceil(w*(x+bw)-.5)),b=Math.min(h,Math.ceil(h*(y+bh)-.5));
      if(r<=l||b<=t)continue;
      const pixels=ctx.getImageData(l,t,r-l,b-t),data=pixels.data,mult=1+(d.amount??0);
      for(let j=0;j<data.length;j+=4)for(let k=0;k<3;k++)
        data[j+k]=d.operation==='posterize'?Math.floor(Math.floor(data[j+k]*d.levels/256)*255/(d.levels-1)):
          d.operation==='invert'?255-data[j+k]:d.version===3?data[j+k]+d.rgb[k]:Math.floor(data[j+k]*mult+.5);
      ctx.putImageData(pixels,l,t);
    }
    cache.delete(media);
    if(cache.size>=4)cache.delete(cache.keys().next().value);
    cache.set(media,{key,w,h,canvas});return canvas;
  }
  const cache=new Map();
  function mount({get,commit,clear,notify,stop}){
    const dialog=$('adjustment-dialog'),form=$('adjustment-form'),owner=$('adjustment-owner'),target=$('adjustment-target');
    const keys=['x','y','width','height'],rgbKeys=['red','green','blue'];
    const levelsRow=document.createElement('label'), levelsLabel=document.createElement('span'), levelsInput=document.createElement('input');
    levelsInput.id='adjustment-posterize-levels';levelsInput.type='number';levelsInput.min='2';levelsInput.max='255';levelsInput.step='1';
    levelsRow.append(levelsLabel,levelsInput);$('adjustment-amount-row').after(levelsRow);levelsRow.hidden=true;levelsInput.disabled=true;
    let currentKey=BRIGHTNESS;
    const names=()=>get().tracks.filter(t=>t.type==='visual'&&t.role!=='caption');
    const show=()=>{const d=get()[currentKey];$('adjustment-remove').disabled=!d;};
    function targets(saved){
      const rows=names(), oi=rows.findIndex(t=>t.id===owner.value);
      target.replaceChildren(...rows.slice(0,Math.max(0,oi)).reverse().map(t=>new Option(t.name,t.id)));
      for(const op of target.options)op.selected=!!saved?.includes(op.value);
      $('adjustment-apply').disabled=!target.options.length;
    }
    function open(key){
      if(dialog.open)return;
      const rows=names();if(rows.length<2){
        notify(msg('두 개 이상의 영상 트랙이 필요해요.','At least two visual tracks are required.'),true);return;
      }
      stop();currentKey=key;const color=key===COLOR,old=get()[key];
      const d=old?clone(old):{...(color?{version:3,targetIds:[rows.at(-2).id],rgb:[0,0,0]}:{version:1,targetId:rows.at(-2).id,amount:.2}),
        ownerId:rows.at(-1).id,enabled:true,bounds:[.25,.25,.5,.5]};
      const invert=d.operation==='invert',posterize=d.operation==='posterize',fixed=invert||posterize;
      levelsRow.hidden=!posterize;levelsInput.disabled=!posterize;
      levelsLabel.textContent=msg('단계 수','Levels');levelsInput.value=d.levels??3;
      $('adjustment-heading').textContent=posterize?msg('PSD 포스터화','PSD Posterize'):invert?msg('PSD 색 반전','PSD Invert'):color?msg('하위 트랙 색 조정','Lower-track RGB adjustment'):msg('하위 트랙 조정','Lower-track adjustment');
      $('adjustment-amount-row').hidden=color||fixed;$('adjustment-amount').disabled=color||fixed;
      $('adjustment-rgb-row').hidden=!color;$('adjustment-rgb-row').disabled=!color;
      $('adjustment-video').checked=!!d.includeVideo;
      rgbKeys.forEach((name,i)=>{$('adjustment-'+name).value=d.rgb?.[i]??0;});
      owner.replaceChildren(...rows.slice(1).reverse().map(t=>new Option(t.name,t.id)));
      if(Array.from(owner.options).some(x=>x.value===d.ownerId))owner.value=d.ownerId;
      targets(groups(d));owner.disabled=target.disabled=fixed;
      keys.forEach(k=>{$('adjustment-'+k).disabled=fixed;});
      $('adjustment-enabled').checked=d.enabled;
      $('adjustment-amount').value=Math.round((d.amount??0)*100);
      for(const [i,k] of keys.entries())$('adjustment-'+k).value=Number((d.bounds[i]*100).toFixed(2));
      $('adjustment-status').textContent='';show();dialog.showModal();
    }
    $('adjustment-open').addEventListener('click',()=>open(BRIGHTNESS));
    $('adjustment-color-open').addEventListener('click',()=>open(COLOR));
    $('adjustment-close').addEventListener('click',()=>dialog.close());
    owner.addEventListener('change',()=>targets());
    $('adjustment-remove').addEventListener('click',()=>{clear(currentKey);dialog.close();});
    form.addEventListener('submit',e=>{
      e.preventDefault();
      const bounds=keys.map(k=>$('adjustment-'+k).valueAsNumber/100), amount=$('adjustment-amount').valueAsNumber/100;
      const selected=Array.from(target.selectedOptions,op=>op.value),color=currentKey===COLOR;
      const rgb=rgbKeys.map(k=>$('adjustment-'+k).valueAsNumber);
      if(!owner.value||!selected.length||selected.length>8||!bounds.every(Number.isFinite)||bounds[2]<.01||bounds[3]<.01||
           bounds[0]+bounds[2]>1.000000001||bounds[1]+bounds[3]>1.000000001||(color?rgb.some(v=>!Number.isInteger(v)||v< -64||v>64):!Number.isFinite(amount))){
        $('adjustment-status').textContent=msg('보정 범위와 밝기를 확인하세요.','Check the adjustment rectangle and brightness.');return;
      }
      const video=color&&$('adjustment-video').checked?{includeVideo:true}:{};
      const prior=get()[currentKey],invert=prior?.operation==='invert',posterize=prior?.operation==='posterize';
      const levels=levelsInput.valueAsNumber;
      if(posterize&&(!Number.isInteger(levels)||levels<2||levels>255)){
        $('adjustment-status').textContent=msg('단계 수는 2부터 255까지예요.','Use a whole number from 2 to 255.');return;
      }
      const routing=posterize?{version:2,targetIds:prior.targetIds,amount:0,operation:'posterize',levels}:invert?{version:2,targetIds:prior.targetIds,amount:0,operation:'invert'}:color?{version:3,targetIds:selected,rgb,...video}:selected.length===1?{version:1,targetId:selected[0],amount}:{version:2,targetIds:selected,amount};
      const recipe={...routing,ownerId:owner.value,enabled:$('adjustment-enabled').checked,bounds};
      if(video.includeVideo){
        const error=canUseVideo(get(),recipe);
        if(error){$('adjustment-status').textContent=error;return;}
      }
      if(commit(recipe,currentKey)){
        dialog.close();notify(msg('선택한 하위 이미지 그룹에 보정을 반영했어요.','Updated adjustment on the selected lower image groups.'));
      }
    });
  }
  window.CutStudioAdjustment={active,apply,mount,videoRoute,videoMessage};
})();
