(() => {
  const $=id=>document.getElementById(id);
  const tr=(ko,en)=>document.documentElement.lang.startsWith('en')?en:ko;
  function heal(sample,destination,r) {
    const n=2*r+1,lo=(r*.72)**2,hi=r*r;
    const meanA=[0,0,0],meanB=[0,0,0];
    let countA=0,countB=0;
    // Estimate light/color using only the ring around the center, not the defect.
    for(let y=-r;y<=r;y++)for(let x=-r;x<=r;x++){
      const d=x*x+y*y;if(d<lo||d>hi)continue;
      const i=((y+r)*n+x+r)*4, wa=sample[i+3]/255, wb=destination[i+3]/255;
      countA+=wa;countB+=wb;
      for(let k=0;k<3;k++){meanA[k]+=sample[i+k]*wa;meanB[k]+=destination[i+k]*wb;}
    }
    if(countA<8||countB<8)return false;
    const shift=meanB.map((v,k)=>v/countB-meanA[k]/countA);
    for(let y=-r;y<=r;y++)for(let x=-r;x<=r;x++){
      const d=x*x+y*y;if(d>=hi)continue;
      const i=((y+r)*n+x+r)*4;
      if(!destination[i+3]||!sample[i+3])continue;
      const t=Math.max(0,Math.min(1,(1-Math.sqrt(d)/r)/.45));
      const blend=t*t*(3-2*t)*sample[i+3]/255;
      for(let k=0;k<3;k++){
        const matched=Math.max(0,Math.min(255,sample[i+k]+shift[k]));
        destination[i+k]=Math.round(destination[i+k]+(matched-destination[i+k])*blend);
      }
    }
    return true;
  }
  function mount({get,commit,notify}){
    const dialog=$('stamp-dialog'),canvas=$('stamp-canvas'),form=$('stamp-form'),field=$('stamp-radius'),save=$('stamp-save');
    const mode=$('stamp-mode');
    let ctx=null,img=null,draft=null,busy=false,healable=true;
    const valid=()=>img&&Number.isInteger(draft.radius)&&draft.radius>=(draft.version===2?4:1)&&draft.radius<=128&&
      ['source','target'].every(k=>draft[k]?.every((v,i)=>v>=draft.radius&&v<[img.naturalWidth,img.naturalHeight][i]-draft.radius))&&
      draft.source.some((v,i)=>v!==draft.target[i]);
    function paint(out){
      const g=out.getContext('2d',{willReadFrequently:true});g.clearRect(0,0,out.width,out.height);g.drawImage(img,0,0);
      if(!valid())return;
      const {source:[sx,sy],target:[tx,ty],radius:r}=draft, n=2*r+1;
      // Read both patches before writing so deliberately overlapping sample/target areas are stable.
      const a=g.getImageData(sx-r,sy-r,n,n),b=g.getImageData(tx-r,ty-r,n,n);
      if(draft.version===2){
        if(!heal(a.data,b.data,r))return false;
      }else for(let y=-r;y<=r;y++)for(let x=-r;x<=r;x++)if(x*x+y*y<=r*r){
        const i=((y+r)*n+x+r)*4;b.data.set(a.data.subarray(i,i+4),i);
      }
      g.putImageData(b,tx-r,ty-r);return true;
    }
    function refresh(){
      if(img){
        const before=$('stamp-before').checked;
        healable=paint(canvas)!==false;
        if(before){const g=canvas.getContext('2d');g.clearRect(0,0,canvas.width,canvas.height);g.drawImage(img,0,0);}
      }
      $('stamp-healing-warning').hidden=healable;
      save.disabled=busy||!valid()||!healable;
      $('stamp-points').textContent=tr('샘플','Sample')+': '+(draft?.source?.join(', ')||'—')+' / '+tr('대상','Target')+': '+(draft?.target?.join(', ')||'—');
    }
    function open(id){
      if(dialog.open)return;
      const next=get(id);if(!next)return;
      ctx=next;img=null;canvas.width=next.source.width;canvas.height=next.source.height;
      draft=next.doc?structuredClone(next.doc):{version:1,originalId:next.source.id,source:null,target:null,radius:Math.max(1,Math.min(16,Math.floor((Math.min(canvas.width,canvas.height)-1)/2))),enabled:true};
      healable=true;mode.value=draft.version===2?'healing':'clone';field.min=draft.version===2?4:1;field.value=draft.radius;$('stamp-point').value=draft.source?'target':'source';$('stamp-before').checked=false;$('stamp-status').textContent='';
      dialog.showModal();refresh();
      const candidate=new Image();
      candidate.onload=()=>{if(ctx===next&&dialog.open){
        if(candidate.naturalWidth!==canvas.width||candidate.naturalHeight!==canvas.height){
          $('stamp-status').textContent=tr('원본 크기가 맞지 않아요.','The source dimensions do not match.');return;
        }img=candidate;refresh();
      }};
      candidate.onerror=()=>{if(ctx===next&&dialog.open)$('stamp-status').textContent=tr('원본을 불러오지 못했어요.','Could not load the original.');};
      candidate.src=next.source.url;
    }
    canvas.addEventListener('click',e=>{
      if(!img||busy)return;
      const rect=canvas.getBoundingClientRect(),p=[Math.floor((e.clientX-rect.left)*canvas.width/rect.width),Math.floor((e.clientY-rect.top)*canvas.height/rect.height)];
      if(p.some((v,i)=>v<0||v>=[canvas.width,canvas.height][i]))return;
      const box=$('stamp-point');draft[box.value]=p;if(box.value==='source')box.value='target';refresh();
    });
    mode.addEventListener('change',()=>{
      if(!draft||busy)return;
      if(mode.value==='healing'){draft.version=2;draft.mode='healing';field.min=4;if(draft.radius<4)field.value=draft.radius=4;}
      else{draft.version=1;delete draft.mode;field.min=1;}
      refresh();
    });
    field.addEventListener('input',()=>{if(draft&&!busy){draft.radius=field.valueAsNumber;refresh();}});
    $('stamp-before').addEventListener('change',refresh);
    $('stamp-close').addEventListener('click',()=>{if(!busy)dialog.close();});
    dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
    form.addEventListener('submit',async e=>{
      e.preventDefault();if(busy||!valid()||!healable)return;
      const png=document.createElement('canvas');png.width=canvas.width;png.height=canvas.height;if(!paint(png))return;
      busy=true;refresh();
      try{
        const blob=await new Promise(r=>png.toBlob(r,'image/png'));if(!blob)throw Error(tr('PNG를 만들지 못했어요.','Could not create the PNG.'));
        await commit(ctx,{...draft,enabled:true},blob);dialog.close();notify(draft.version===2?tr('힐링을 적용했어요.','Applied manual healing.'):tr('복제 스탬프를 적용했어요.','Applied the clone stamp.'));
      }catch(err){$('stamp-status').textContent=err.message;}
      finally{busy=false;refresh();}
    });
    return {open,label:()=>tr('복제·힐링 편집','Edit clone or healing'),
      toggle:d=>d.version===2
        ?(d.enabled?tr('힐링 끄기','Disable healing'):tr('힐링 켜기','Enable healing'))
        :(d.enabled?tr('복제 스탬프 끄기','Disable clone stamp'):tr('복제 스탬프 켜기','Enable clone stamp'))};
  }
  window.CutStudioStamp={mount};
})();
