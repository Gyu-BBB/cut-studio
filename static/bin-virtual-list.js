// Virtual list for the media bin: only the rows near the visible part exist in the page, so
// 500 assets cost the same as 20. Keyboard focus and scroll position survive every redraw.
(() => {
  'use strict';
  const FOCUSABLE='button,input,select,a[href],[tabindex]';
  const clamp=(value,low,high)=>Math.max(low,Math.min(high,value));
  // First and last item to build. `viewTop` is the scroll offset measured from the top of the list.
  // A short list is built completely, and a list that is scrolled out of view keeps its first
  // rows, so the Tab key always finds a way in.
  function windowOf({count,columns=1,rowHeight,viewTop,viewHeight,overscan=4,small=40}){
    if(!(count>0)||!(rowHeight>0)||!(columns>=1))return {first:0,last:0,rows:0,height:0};
    const rows=Math.ceil(count/columns);
    if(count<=small)return {first:0,last:count,rows,height:rows*rowHeight};
    if(viewTop+viewHeight<=0)viewTop=0;
    const top=clamp(Math.floor(viewTop/rowHeight)-overscan,0,rows);
    const bottom=clamp(Math.ceil((viewTop+Math.max(0,viewHeight))/rowHeight)+overscan,0,rows);
    return {first:top*columns,last:Math.min(count,Math.max(top,bottom)*columns),rows,height:rows*rowHeight};
  }
  // Columns and tile width for an icon grid that fills the available width.
  function gridOf(width,wanted,gap=6){
    const columns=Math.max(1,Math.floor((width+gap)/(wanted+gap)));
    return {columns,width:Math.max(1,Math.floor((width-gap*(columns-1))/columns)),gap};
  }
  // Scroll change that brings one row into view, 0 when it is already visible.
  function scrollDelta(rowTop,rowHeight,viewTop,viewHeight){
    if(rowTop<viewTop)return rowTop-viewTop;
    return rowTop+rowHeight>viewTop+viewHeight?rowTop+rowHeight-viewTop-viewHeight:0;
  }
  // Runs at most `limit` tasks at a time. A task whose `alive()` turned false is skipped.
  function createQueue(limit=4){
    const waiting=[];let active=0;
    function next(){
      while(active<limit&&waiting.length){
        const job=waiting.shift();
        if(!job.alive())continue;
        active++;
        Promise.resolve().then(job.run).catch(()=>{}).then(()=>{active--;next();});
      }
    }
    return {add(run,alive=()=>true){waiting.push({run,alive});next();},get active(){return active;},get waiting(){return waiting.length;}};
  }
  if(typeof module==='object'&&module.exports){module.exports=Object.freeze({windowOf,gridOf,scrollDelta,createQueue});return;}

  const images=createQueue(4);
  // At most four thumbnails load at once; a card that scrolled away gives up its place.
  function queueImage(img){
    const src=img.getAttribute('src');
    if(!src)return;
    img.removeAttribute('src');img.decoding='async';
    images.add(()=>new Promise(done=>{
      for(const name of ['load','error'])img.addEventListener(name,done,{once:true});
      setTimeout(done,8000);
      img.loading='eager';img.src=src;
    }),()=>img.isConnected);
  }
  function create({root,scroller,layout,key=item=>item.id}){
    root.classList.add('is-virtual');
    const nodes=new Map();
    let items=[],build=null,at=new Map(),shape={columns:1,rowHeight:76,width:0,gap:0},frame=0,shownWidth=-1;
    const focusedKey=()=>{const n=document.activeElement;return n&&root.contains(n)?n.closest('[data-bin-key]')?.dataset.binKey??null:null;};
    const offset=()=>scroller.getBoundingClientRect().top+scroller.clientTop-root.getBoundingClientRect().top;
    function place(node,index){
      const column=index%shape.columns,row=Math.floor(index/shape.columns);
      node.style.top=row*shape.rowHeight+'px';node.style.height=shape.rowHeight-shape.gap+'px';
      node.style.left=shape.columns>1?column*(shape.width+shape.gap)+'px':'0';
      node.style.width=shape.columns>1?shape.width+'px':'100%';
    }
    function make(item,index){
      const node=build(item,index);node.dataset.binKey=key(item);node.classList.add('bin-virtual-item');
      place(node,index);root.append(node);nodes.set(key(item),node);
      for(const img of node.querySelectorAll('img[loading=lazy]'))queueImage(img);
    }
    function range(){
      const box=windowOf({count:items.length,columns:shape.columns,rowHeight:shape.rowHeight,viewTop:offset(),viewHeight:scroller.clientHeight});
      const height=box.height+'px';if(root.style.height!==height)root.style.height=height;
      return box;
    }
    function draw(){
      if(!build)return;
      const {first,last}=range(),keep=focusedKey(),wanted=new Set();
      for(let i=first;i<last;i++)wanted.add(key(items[i]));
      if(keep!==null&&at.has(keep))wanted.add(keep);
      for(const [id,node] of nodes)if(!wanted.has(id)){nodes.delete(id);node.remove();}
      for(const id of wanted)if(!nodes.has(id))make(items[at.get(id)],at.get(id));
    }
    const schedule=()=>{frame||=requestAnimationFrame(()=>{frame=0;draw();});};
    // Remember which control had the focus so the rebuilt card can take it back.
    function rememberFocus(){
      const id=focusedKey();if(id===null)return null;
      const node=nodes.get(id),active=document.activeElement;
      return {id,index:at.get(id),self:active===node,place:[...node.querySelectorAll(FOCUSABLE)].indexOf(active),name:active.className};
    }
    function restoreFocus(mark){
      if(!mark)return;
      const id=at.has(mark.id)?mark.id:items.length?key(items[Math.min(mark.index,items.length-1)]):null;
      if(id===null)return;
      if(!nodes.has(id))make(items[at.get(id)],at.get(id));
      const node=nodes.get(id),controls=[...node.querySelectorAll(FOCUSABLE)];
      const same=!mark.self&&id===mark.id?controls.find(n=>n.className===mark.name)??controls[mark.place]:null;
      (same??node).focus({preventScroll:true});
    }
    const api={
      root,
      show(next,make){
        const mark=rememberFocus();
        items=next;build=make;at=new Map(next.map((item,i)=>[key(item),i]));
        shape={columns:1,gap:0,width:0,...layout(root.clientWidth)};shownWidth=root.clientWidth;
        nodes.clear();root.replaceChildren();
        if(!next.length){build=null;root.style.height='';return;}
        draw();restoreFocus(mark);
      },
      // Builds one visible card again, for example after its picture arrived.
      node:id=>nodes.get(id)??null,
      visible:()=>[...nodes.keys()],
      ids:()=>items.map(key),
      get columns(){return shape.columns;},
      scrollTo(id,focus=false){
        const index=at.get(id);if(index===undefined)return false;
        range();
        const delta=scrollDelta(Math.floor(index/shape.columns)*shape.rowHeight,shape.rowHeight,offset(),scroller.clientHeight);
        if(delta)scroller.scrollTop+=delta;
        draw();
        if(!nodes.has(id))make(items[index],index);
        if(focus)nodes.get(id).focus({preventScroll:true});
        return true;
      },
      redraw(){if(build)api.show(items,build);}
    };
    scroller.addEventListener('scroll',schedule,{passive:true});
    new ResizeObserver(()=>{
      if(!build)return;
      if(root.clientWidth!==shownWidth&&layout(root.clientWidth).columns!==undefined)api.redraw();else schedule();
    }).observe(scroller);
    return api;
  }
  let main=null;
  const views=()=>window.CutStudioBinViews;
  window.CutStudioBinList=Object.freeze({
    create,windowOf,gridOf,
    // The media panel's own list. bin-views.js decides how its rows look.
    main(root){
      const scroller=root.closest('.media-pane-scroll');
      if(!scroller)return null;
      main??=create({root,scroller,layout:width=>views().layout(width),key:item=>item.binKey??item.id});
      return {show(items,build){const next=views().view(items,build);main.show(next.items,next.build);}};
    },
    get current(){return main;}
  });
  window.CutStudioFeatures.ui.style('bin-list',`
.is-virtual{position:relative}
.media-pane-scroll .asset-list.is-virtual{padding-inline:0;margin-inline:9px}
.bin-virtual-item{position:absolute;box-sizing:border-box;overflow:hidden;contain:layout paint style}
.bin-virtual-item:focus-visible,.bin-virtual-item :focus-visible{outline-offset:-2px}
`);
})();
