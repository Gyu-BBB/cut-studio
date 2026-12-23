(function(root){
  'use strict';
  const keys=['media','properties','timeline'];
  const defaults=Object.freeze({
    edit:Object.freeze({flipped:false,media:null,properties:null,timeline:null}),
    color:Object.freeze({flipped:true,media:165,properties:420,timeline:230}),
    audio:Object.freeze({flipped:false,media:180,properties:250,timeline:405}),
    graphics:Object.freeze({flipped:true,media:245,properties:475,timeline:245})
  });
  const validSize=x=>x===null||(Number.isInteger(x)&&x>=0&&x<=3072);
  const validCustom=x=>x&&typeof x.flipped==='boolean'&&keys.every(k=>validSize(x[k]));
  const clamp=(n,min,max)=>Math.max(min,Math.min(max,n)),round=Math.round;
  function plan(prefs,geometry,breaks){
    const {viewportWidth,viewportHeight,width,height}=geometry;
    const {narrow,mid,short}=breaks??{narrow:viewportWidth<=845,mid:viewportWidth<=1100,short:viewportHeight<=690};
    const center=narrow?215:mid?295:345;
    const minMedia=narrow?136:mid?152:160,minProperties=narrow?181:mid?185:190;
    const minUpper=short?275:290,minTimeline=short?186:209;
    const d={width,height,center,minUpper,minTimeline,minMedia,minProperties,
      media:narrow?136:mid?178:Math.max(184,width*.2),
      properties:narrow?181:mid?215:Math.max(215,width*.24),
      timeline:Math.max(minTimeline,viewportHeight*.33)};
    const compact=breaks?.compact??viewportWidth<=819;
    const columns=!compact&&width>=center+minMedia+minProperties+2;
    const rows=!compact&&viewportHeight>=580&&height>=minUpper+minTimeline+12;
    const space=width-center-2,capMedia=Math.max(620,round(d.media)),capProperties=Math.max(650,round(d.properties));
    const maxMedia=Math.min(capMedia,space-minProperties);
    const media=columns?round(clamp(prefs.media??d.media,minMedia,maxMedia)):0;
    const properties=columns?round(clamp(prefs.properties??d.properties,minProperties,Math.min(capProperties,space-media))):0;
    const maxTimeline=Math.min(Math.max(720,round(d.timeline)),height-minUpper-1);
    const time=rows?round(clamp(prefs.timeline??d.timeline,minTimeline,maxTimeline)):0;
    const swap=columns&&prefs.flipped;
    const useColumns=columns&&(swap||prefs.media!=null||prefs.properties!=null);
    const useRows=rows&&prefs.timeline!=null;
    return {columns,rows,swap,useColumns,useRows,media,properties,time,center,minUpper,minTimeline,minMedia,minProperties,
      space,capMedia,capProperties,maxTimeline};
  }
  const api=Object.freeze({defaults,validCustom,plan});
  if(typeof module==='object'&&module.exports)module.exports=api;
  if(root)root.CutStudioWorkspacePlan=api;
})(typeof window==='object'?window:null);
