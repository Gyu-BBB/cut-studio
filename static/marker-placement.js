(function(root){
  'use strict';
  const FPS=[24,25,30,50,60], MAX_COUNT=100, MAX_SECONDS=1800;
  function bounds(count,fps,frame,kind) {
    if(kind!=='plain')return 'MARKER_KIND_UNSUPPORTED';
    if(!FPS.includes(fps)||!Number.isInteger(count)||count<0||count>MAX_COUNT)return 'BAD_SNAPSHOT';
    if(!Number.isInteger(frame)||frame<0||frame>MAX_SECONDS*fps)return 'MARKER_FRAME_INVALID';
    return null;
  }
  function check(count,fps,frame,kind) {
    return bounds(count,fps,frame,kind)||(count>=MAX_COUNT?'MARKER_LIMIT':null);
  }
  function checkMove(count,fps,before,target) {
    const failure=bounds(count,fps,target,'plain');
    if(failure)return failure;
    if(!count||bounds(count,fps,before,'plain'))return 'BAD_SNAPSHOT';
    return before===target?'MARKER_MOVE_NO_CHANGE':null;
  }
  const entry={check,checkMove};
  if(typeof module==='object'&&module.exports)module.exports=entry;
  if(root)root.CutStudioMarkerPlacement=entry;
})(typeof window==='object'?window:null);
