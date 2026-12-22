/* Shared fixed native recipe templates: browser insertion and bounded MCP replacement. */
(() => {
  'use strict';
  const pose=(t,x,y,ease='linear')=>({t,x,y,ease});
  const key=(t,v,ease='linear')=>({t,v,ease});
  const recipes={
    title:()=>({x:.5,y:.47,textAlign:'center',fontSize:94,motionKeys:[pose(0,.5,.56,'easeOut'),pose(.32,.5,.47),pose(1,.5,.47)],
     transformKeys:{opacity:[key(0,.25,'easeOut'),key(.28,1),key(.85,1,'easeIn'),key(1,0)]}}),
    lower:()=>({x:.16,y:.79,textAlign:'left',fontSize:60,motionKeys:[pose(0,.05,.79,'easeOut'),pose(.34,.16,.79),pose(.8,.16,.79,'easeIn'),pose(1,.05,.79)],
     transformKeys:{opacity:[key(0,.32,'easeOut'),key(.30,1),key(.8,1,'easeIn'),key(1,0)]}}),
    intro:()=>({x:.5,y:.48,textAlign:'center',fontSize:116,motionKeys:[pose(0,.5,.48),pose(1,.5,.48)],
     transformKeys:{scale:[key(0,.7,'easeOut'),key(.38,1),key(.8,1,'easeIn'),key(1,1.12)],opacity:[key(0,.25,'easeOut'),key(.27,1),key(.8,1,'easeIn'),key(1,0)]}})
  };
  Object.freeze(recipes);
  const store=Object.freeze({recipes});
  if(typeof module==='object'&&module.exports){
    module.exports=store;
    if(require.main===module)process.stdout.write(JSON.stringify(Object.fromEntries(
      Object.entries(recipes).map(([name,recipe])=>[name,recipe()]))));
  }else{
    globalThis.CutStudioTitleMotionPresets=store;
  }
})();
