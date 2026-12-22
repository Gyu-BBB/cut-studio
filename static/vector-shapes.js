(() => {
 const names={
   open:['벡터 도형','Vector shapes'],edit:['벡터 도형 편집','Edit vector shape'],
   invalid:['도형의 좌표·크기·색을 확인하세요.','Check the shape coordinates, size, and colors.'],
   done:['벡터 도형을 저장했어요.','Saved the vector shape.'],
   node:['점','Point'],curve:['곡선','Curve'],delete:['삭제','Delete'],
 };
 const tr=k=>names[k][document.documentElement.lang.startsWith('en')?1:0];
 const $=id=>document.getElementById(id);
 const clone=x=>JSON.parse(JSON.stringify(x));
 const unit=x=>Math.round(Math.max(0,Math.min(1,x))*10000)/10000;
 const make=(tag,txt)=>{const e=document.createElement(tag);if(txt)e.textContent=txt;return e;};
 function trace(g,d,w,h){
   g.beginPath();
   const [x,y,bw,bh]=d.bounds;
   if(d.kind==='ellipse')g.ellipse((x+bw/2)*w,(y+bh/2)*h,bw*w/2,bh*h/2,0,0,2*Math.PI);
   else if(d.kind==='rectangle')g.rect(x*w,y*h,bw*w,bh*h);
   else{
     d.nodes.forEach(([x,y,ax,ay,bx,by,curve],i)=>{
       if(!i)g.moveTo(x*w,y*h);
       else if(curve)g.bezierCurveTo(ax*w,ay*h,bx*w,by*h,x*w,y*h);
       else g.lineTo(x*w,y*h);
     });
     if(d.closed)g.closePath();
   }
   if(d.fill&&(d.kind!=='pen'||d.closed)){g.fillStyle=d.fill;g.fill();}
   if(d.stroke){g.strokeStyle=d.stroke;g.lineWidth=Math.min(w,h)*d.strokeWidth;g.lineJoin=g.lineCap='round';g.stroke();}
 }
 function paint(canvas,d){
   const g=canvas.getContext('2d');
   g.clearRect(0,0,canvas.width,canvas.height);
   trace(g,d,canvas.width,canvas.height);
 }
 // Draw directly into the destination resolution after normal image placement.
 // Keep the stored raster for video rendering and the full effect/mask pipeline.
 function drawPlain(g,c,project,w,h,state){
   const d=c.vectorDocument;
   if(!d||c.kind!=='image'||c.opacity!==1||state||c.transition||c.rotation||
      c.motionKeys?.length||Object.keys(c.transformKeys||{}).length||
      c.endX!=null||c.endY!=null||c.fadeIn||c.fadeOut||c.blendMode||g.globalAlpha!==1||
      g.globalCompositeOperation!=='source-over'||g.filter!=='none'||
      c.cropLeft||c.cropRight||c.cropTop||c.cropBottom||c.maskCompound||
      (c.maskShape&&c.maskShape!=='none')||c.trackMatte||c.lutId||
      c.effects?.length||c.stabilization||c.brightness||(c.contrast??1)!==1||(c.saturation??1)!==1||
      c.layerShadow||c.layerOutline||c.layerGloss||project.trackAdjustment)
      return false;
   const fit=Math.min(w/d.width,h/d.height)*c.scale, width=d.width*fit,height=d.height*fit;
   g.save();
   try{
     g.translate(-width/2,-height/2);
     g.beginPath();g.rect(0,0,width,height);g.clip();
     trace(g,d,width,height);
   }finally{g.restore();}
   return true;
 }
 function mount({get,commit,notify}){
   const dialog=$('vector-dialog'), preview=$('vector-canvas'),form=$('vector-form'), save=$('vector-save');
   const names=['x','y','width','height'];let draft=null, context=null, busy=false;
   const render=()=>paint(preview,draft);
   const good=()=>draft.bounds[2]>=.01&&draft.bounds[3]>=.01&&draft.bounds[0]+draft.bounds[2]<=1.000000001&&
       draft.bounds[1]+draft.bounds[3]<=1.000000001&&
       (draft.kind==='pen'?(draft.nodes.length>=2&&((draft.closed&&draft.fill)||draft.stroke)):(draft.fill||draft.stroke));
   function nodes(){
     const list=$('vector-nodes');list.replaceChildren();
     for(const [i,node] of draft.nodes.entries()){
       const row=make('fieldset'),legend=make('legend',tr('node')+' '+(i+1));row.className='vector-node';row.append(legend);
       const curve=make('input');curve.type='checkbox';curve.checked=node[6];curve.disabled=i===0;
       const cl=make('label',tr('curve'));cl.append(curve);row.append(cl);
       curve.addEventListener('change',()=>{node[6]=curve.checked;nodes();render();});
       for(const [k,key] of ['X','Y','C1 X','C1 Y','C2 X','C2 Y'].entries()){
         if(k>1&&!node[6])continue;
         const label=make('label',key),n=make('input');n.type='number';n.min=0;n.max=100;n.step=.01;
         n.value=Number((node[k]*100).toFixed(2));n.dataset.nodeField=String(k);
         n.addEventListener('change',()=>{if(!n.value||!Number.isFinite(n.valueAsNumber))return;node[k]=unit(n.valueAsNumber/100);n.value=Number((node[k]*100).toFixed(2));render();});
         label.append(n);row.append(label);
       }
       const del=make('button',tr('delete'));del.type='button';del.disabled=draft.nodes.length<=2;
       del.addEventListener('click',()=>{draft.nodes.splice(i,1);draft.nodes[0][6]=false;nodes();render();});row.append(del);
       list.append(row);
     }
     $('vector-node-add').disabled=draft.nodes.length>=12;
   }
   function type(){
     draft.kind=$('vector-kind').value;
     $('vector-bounds').hidden=draft.kind==='pen';
     $('vector-path').hidden=draft.kind!=='pen';
     render();
   }
   function open(id=null){
     if(dialog.open)return;
     const hit=get(id);if(!hit)return;
     context=hit;
     const f=Math.min(2,3840/Math.max(hit.width,hit.height),Math.sqrt(9900000/(hit.width*hit.height)));
     draft=hit.doc?clone(hit.doc):{version:1,width:Math.round(f*hit.width),height:Math.round(f*hit.height),kind:'rectangle',
       bounds:[.25,.25,.5,.5],nodes:[[.25,.70,.25,.70,.25,.70,false],[.70,.30,.35,.12,.58,.12,true]],
       fill:'#ff6a5b',stroke:null,strokeWidth:.013,closed:true};
     const rf=Math.min(1,720/Math.max(draft.width,draft.height));
     preview.width=Math.round(draft.width*rf);preview.height=Math.round(draft.height*rf);
     preview.style.aspectRatio=preview.width+' / '+preview.height;
     preview.style.setProperty('--vector-ratio',preview.width/preview.height);
     $('vector-kind').value=draft.kind;
     $('vector-fill-toggle').checked=!!draft.fill;$('vector-fill').value=draft.fill||'#ff6a5b';
     $('vector-stroke-toggle').checked=!!draft.stroke;$('vector-stroke').value=draft.stroke||'#ffffff';
     $('vector-stroke-width').value=Number((draft.strokeWidth*100).toFixed(2));$('vector-closed').checked=draft.closed;
     names.forEach((name,i)=>$('vector-'+name).value=Number((draft.bounds[i]*100).toFixed(2)));
     $('vector-status').textContent='';nodes();type();dialog.showModal();
   }
   $('vector-layer').addEventListener('click',()=>open());
   $('vector-close').addEventListener('click',()=>{if(!busy)dialog.close();});
   dialog.addEventListener('cancel',e=>{if(busy)e.preventDefault();});
   $('vector-kind').addEventListener('change',type);
   $('vector-node-add').addEventListener('click',()=>{
     if(draft.nodes.length>=12)return;
     const [x,y]=draft.nodes.at(-1)||[.20,.20],nx=unit(Math.min(.9,x+.1)),ny=unit(Math.min(.9,y+.12));
     draft.nodes.push([nx,ny,x,y,nx,ny,false]);nodes();render();
   });
   preview.addEventListener('click',e=>{
     if(!draft||draft.kind!=='pen'||draft.nodes.length>=12||busy)return;
     const r=preview.getBoundingClientRect(), x=unit((e.clientX-r.left)/r.width),y=unit((e.clientY-r.top)/r.height);
     const [ax,ay]=draft.nodes.at(-1)||[x,y];draft.nodes.push([x,y,ax,ay,x,y,false]);nodes();render();
   });
   form.addEventListener('input',e=>{
     if(e.target.closest('#vector-nodes'))return;
     names.forEach((name,i)=>{const input=$('vector-'+name);if(Number.isFinite(input.valueAsNumber))draft.bounds[i]=unit(input.valueAsNumber/100);});
     draft.fill=$('vector-fill-toggle').checked?$('vector-fill').value:null;
     draft.stroke=$('vector-stroke-toggle').checked?$('vector-stroke').value:null;
     draft.strokeWidth=unit(($('vector-stroke-width').valueAsNumber||1.3)/100);draft.closed=$('vector-closed').checked;
     render();
   });
   form.addEventListener('submit',async e=>{
     e.preventDefault();if(busy)return;
     if(!good()){$('vector-status').textContent=tr('invalid');return;}
     busy=true;save.disabled=true;
     try{
       const data=clone(draft);
       const raster=make('canvas');raster.width=data.width;raster.height=data.height;paint(raster,data);
       const blob=await new Promise(r=>raster.toBlob(r,'image/png'));
       if(!blob)throw Error(tr('invalid'));
       await commit(context,data,blob);dialog.close();notify(tr('done'));
     }catch(err){$('vector-status').textContent=err.message;}
     finally{busy=false;save.disabled=false;}
   });
   window.addEventListener('cutstudio:language',()=>{if(dialog.open)nodes();});
   return {open,editLabel:()=>tr('edit')};
 }
 window.CutStudioVector={mount,drawPlain};
})();
