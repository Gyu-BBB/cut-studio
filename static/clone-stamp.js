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
    const mode=$('stamp-mode'),items=$('stamp-operation'),enabled=$('stamp-operation-enabled'),
      add=$('stamp-operation-add'),remove=$('stamp-operation-remove'),up=$('stamp-operation-up'),down=$('stamp-operation-down');
    const original=document.createElement('canvas'),o=original.getContext('2d',{willReadFrequently:true});
    const MAX_OPS=6;
    let ctx=null,img=null,draft=null,stack=null,index=0,busy=false,healable=true;
    const healing=row=>row.mode==='healing'||row.version===2;
    const valid=row=>img&&Number.isInteger(row.radius)&&row.radius>=(healing(row)?4:1)&&row.radius<=128&&
      ['source','target'].every(k=>row[k]?.every((v,i)=>v>=row.radius&&v<[img.naturalWidth,img.naturalHeight][i]-row.radius))&&
      row.source.some((v,i)=>v!==row.target[i]);
    const fresh=()=>({mode:'clone',source:null,target:null,radius:Math.max(1,Math.min(16,Math.floor((Math.min(canvas.width,canvas.height)-1)/2))),enabled:true});
    function paint(out){
      const g=out.getContext('2d',{willReadFrequently:true});g.clearRect(0,0,out.width,out.height);g.drawImage(original,0,0);
      const rows=stack??[draft];
      for(const row of rows){
        if(!valid(row)||stack&&!row.enabled)continue;
        const {source:[sx,sy],target:[tx,ty],radius:r}=row,n=2*r+1;
        // The sample is always immutable original pixels; overlapping targets compose in listed order.
        const a=o.getImageData(sx-r,sy-r,n,n),b=g.getImageData(tx-r,ty-r,n,n);
        if(healing(row)){
          if(!heal(a.data,b.data,r))return false;
        }else for(let y=-r;y<=r;y++)for(let x=-r;x<=r;x++)if(x*x+y*y<=r*r){
          const i=((y+r)*n+x+r)*4;b.data.set(a.data.subarray(i,i+4),i);
        }
        g.putImageData(b,tx-r,ty-r);
      }
      return true;
    }
    function stackUI(){
      $('stamp-stack-controls').hidden=!stack;
      add.disabled=busy||!draft||!valid(draft)||(stack?.length??1)>=MAX_OPS;
      if(!stack)return;
      items.replaceChildren(...stack.map((row,i)=>{
        const label=healing(row)?tr('힐링','Healing'):tr('복제','Clone');
        return new Option((i+1)+'. '+label+(row.enabled?'':tr(' (숨김)',' (hidden)')),String(i));
      }));
      items.value=String(index);items.disabled=busy;enabled.checked=draft.enabled;enabled.disabled=busy;
      remove.disabled=busy||stack.length===1;up.disabled=busy||index===0;down.disabled=busy||index===stack.length-1;
    }
    function refresh(){
      if(img){
        healable=paint(canvas);
        if($('stamp-before').checked||!healable){
          const g=canvas.getContext('2d');g.clearRect(0,0,canvas.width,canvas.height);g.drawImage(original,0,0);
        }
      }
      stackUI();
      $('stamp-healing-warning').hidden=healable;
      save.disabled=busy||!(stack??[draft]).every(valid)||!healable;
      $('stamp-points').textContent=tr('샘플','Sample')+': '+(draft?.source?.join(', ')||'—')+' / '+tr('대상','Target')+': '+(draft?.target?.join(', ')||'—');
    }
    function select(i){
      index=i;if(stack)draft=stack[i];
      mode.value=healing(draft)?'healing':'clone';field.min=healing(draft)?4:1;field.value=draft.radius;
      $('stamp-point').value=draft.source?'target':'source';refresh();
    }
    function open(id){
      if(dialog.open)return;
      const next=get(id);if(!next)return;
      ctx=next;img=null;canvas.width=next.source.width;canvas.height=next.source.height;
      stack=[3,4].includes(next.doc?.version)?structuredClone(next.doc.operations):null;
      draft=stack?stack[0]:next.doc?structuredClone(next.doc):{...fresh(),mode:undefined,version:1,originalId:next.source.id};
      if(draft.version===1)delete draft.mode;
      healable=true;$('stamp-before').checked=false;$('stamp-status').textContent='';
      dialog.showModal();select(0);
      const candidate=new Image();
      candidate.onload=()=>{if(ctx===next&&dialog.open){
        if(candidate.naturalWidth!==canvas.width||candidate.naturalHeight!==canvas.height){
          $('stamp-status').textContent=tr('원본 크기가 맞지 않아요.','The source dimensions do not match.');return;
        }
        img=candidate;
        original.width=canvas.width;original.height=canvas.height;o.drawImage(img,0,0);
        refresh();
      }};
      candidate.onerror=()=>{if(ctx===next&&dialog.open)$('stamp-status').textContent=tr('원본을 불러오지 못했어요.','Could not load the original.');};
      candidate.src=next.source.url;
    }
    add.addEventListener('click',()=>{
      if(busy||!valid(draft)||(stack?.length??1)>=MAX_OPS)return;
      if(!stack)stack=[{...fresh(),mode:healing(draft)?'healing':'clone',source:[...draft.source],target:[...draft.target],radius:draft.radius}];
      stack.push(fresh());select(stack.length-1);
    });
    items.addEventListener('change',()=>{if(stack&&!busy)select(Number(items.value));});
    enabled.addEventListener('change',()=>{if(stack&&!busy){draft.enabled=enabled.checked;refresh();}});
    remove.addEventListener('click',()=>{
      if(!stack||busy||stack.length<2)return;
      stack.splice(index,1);select(Math.min(index,stack.length-1));
    });
    function move(delta){
      const next=index+delta;
      if(!stack||busy||next<0||next>=stack.length)return;
      [stack[index],stack[next]]=[stack[next],stack[index]];select(next);
    }
    up.addEventListener('click',()=>move(-1));down.addEventListener('click',()=>move(1));
    canvas.addEventListener('click',e=>{
      if(!img||busy)return;
      const rect=canvas.getBoundingClientRect(),p=[Math.floor((e.clientX-rect.left)*canvas.width/rect.width),Math.floor((e.clientY-rect.top)*canvas.height/rect.height)];
      if(p.some((v,i)=>v<0||v>=[canvas.width,canvas.height][i]))return;
      const box=$('stamp-point');draft[box.value]=p;if(box.value==='source')box.value='target';refresh();
    });
    mode.addEventListener('change',()=>{
      if(!draft||busy)return;
      if(stack)draft.mode=mode.value;
      else if(mode.value==='healing'){draft.version=2;draft.mode='healing';}
      else{draft.version=1;delete draft.mode;}
      field.min=healing(draft)?4:1;
      if(healing(draft)&&draft.radius<4)field.value=draft.radius=4;
      refresh();
    });
    field.addEventListener('input',()=>{if(draft&&!busy){draft.radius=field.valueAsNumber;refresh();}});
    $('stamp-before').addEventListener('change',refresh);
    $('stamp-close').addEventListener('click',()=>{if(!busy)dialog.close();});
    dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
    form.addEventListener('submit',async e=>{
      e.preventDefault();if(busy||!(stack??[draft]).every(valid)||!healable)return;
      const png=document.createElement('canvas');png.width=canvas.width;png.height=canvas.height;if(!paint(png))return;
      const recipe=ctx.doc?.version===4
        ?{version:4,originalId:ctx.source.id,layer:{...ctx.doc.layer},operations:structuredClone(stack)}
        :stack?{version:3,originalId:ctx.source.id,enabled:true,operations:structuredClone(stack)}:{...draft,enabled:true};
      const message=stack?tr('리터칭 작업 묶음을 적용했어요.','Applied the retouch stack.'):
        healing(draft)?tr('힐링을 적용했어요.','Applied manual healing.'):tr('복제 스탬프를 적용했어요.','Applied the clone stamp.');
      busy=true;refresh();
      try{
        const blob=await new Promise(r=>png.toBlob(r,'image/png'));if(!blob)throw Error(tr('PNG를 만들지 못했어요.','Could not create the PNG.'));
        await commit(ctx,recipe,blob);dialog.close();notify(message);
      }catch(err){$('stamp-status').textContent=err.message;}
      finally{busy=false;refresh();}
    });
    return {open,label:()=>tr('복제·힐링 편집','Edit clone or healing'),
      toggle:d=>d.version===4
        ?(d.layer.visible?tr('리터칭 레이어 숨기기','Hide retouch layer'):tr('리터칭 레이어 표시','Show retouch layer'))
        :d.version===3
        ?(d.enabled?tr('리터칭 묶음 끄기','Disable retouch stack'):tr('리터칭 묶음 켜기','Enable retouch stack'))
        :d.version===2
          ?(d.enabled?tr('힐링 끄기','Disable healing'):tr('힐링 켜기','Enable healing'))
          :(d.enabled?tr('복제 스탬프 끄기','Disable clone stamp'):tr('복제 스탬프 켜기','Enable clone stamp'))};
  }
  window.CutStudioStamp={mount};
})();
