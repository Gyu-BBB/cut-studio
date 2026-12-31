(() => {
'use strict';
const word=(ko,en)=>window.CutStudioLocale?.locale?.()==='en-US'?en:ko;
const warning=()=>word('모션 연결은 화면 비율이 같은 불투명 JPEG·H.264 MP4 두 클립의 깨끗한 겹침에만 사용할 수 있어요. 왜곡이 보이면 일반 디졸브를 사용하세요.',
                       'Motion match needs two unmodified opaque full-frame JPEG or H.264 MP4 clips. If motion distorts, use a normal dissolve.');
function supported(c,old,project){
 const defaults={x:.5,y:.5,scale:1,rotation:0,opacity:1,brightness:0,saturation:1,contrast:1,maskShape:'none',ratePercent:100};
 const blocked=['effects','lutId','motionKeys','transformKeys','maskKeys','maskSimilarity','maskFrameEdits',
                'maskCompound','trackMatte','blendMode','stabilization','reverseVideo','speedCurve','cropLeft','cropRight','cropTop','cropBottom','fadeIn','fadeOut'];
 return !!old&&!old.transition&&[c,old].every(clip=>{
  const a=project.assets.find(a=>a.id===clip.assetId);
  const nondefault=k=>Array.isArray(clip[k])?clip[k].length:Object.hasOwn(defaults,k)?clip[k]!==defaults[k]:!!clip[k]&&clip[k]!=='normal';
  return a&&a.width*project.height===a.height*project.width&&
    (clip.kind==='image'&&/\.jpe?g$/i.test(a.name)||clip.kind==='video'&&/\.mp4$/i.test(a.name)&&!a.previewUrl)&&
    Object.entries(defaults).every(([k,v])=>(clip[k]??v)===v)&&!blocked.some(nondefault)&&
    clip.freezeAt==null&&clip.endX==null&&clip.endY==null;
 });
}
// Both scenes are scaled independently to the full project frame before we shift.
const oldPlane=document.createElement('canvas'),newPlane=document.createElement('canvas');
function fillDest(draw,img,x,y,w,h){
 draw.drawImage(img,x,y);
 if(x>0)draw.drawImage(img,0,0,1,h,0,y,x,h);
 else if(x<0)draw.drawImage(img,w-1,0,1,h,w+x,y,-x,h);
 if(y>0)draw.drawImage(img,0,0,w,1,x,0,w,y);
 else if(y<0)draw.drawImage(img,0,h-1,w,1,x,h+y,w,-y);
 if(x&&y)draw.drawImage(img,x>0?0:w-1,y>0?0:h-1,1,1,x>0?0:w+x,y>0?0:h+y,Math.abs(x),Math.abs(y));
}
function render(draw,media,state,w,h){
 const ready=media&&(media.naturalWidth||media.videoWidth&&media.readyState>=2);
 if(!ready)return false;
 for(const plane of [oldPlane,newPlane]){
  if(plane.width!==w)plane.width=w;if(plane.height!==h)plane.height=h;
 }
 oldPlane.getContext('2d').drawImage(draw.canvas,0,0,w,h);
 newPlane.getContext('2d').drawImage(media,0,0,w,h);
 const {p,dx,dy}=state;
 draw.save();
 fillDest(draw,oldPlane,Math.round(p*dx*w),Math.round(p*dy*h),w,h);
 draw.globalAlpha=p;
 fillDest(draw,newPlane,Math.round((p-1)*dx*w),Math.round((p-1)*dy*h),w,h);
 draw.restore();return true;
}
window.CutStudioMotionMatch=Object.freeze({render,supported,warning});
})();
