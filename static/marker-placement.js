(function(root){
  'use strict';
  const FPS=[24,25,30,50,60], MAX_COUNT=100, MAX_SECONDS=1800;
  function check(count,fps,frame,kind) {
    if(kind!=='plain')return 'MARKER_KIND_UNSUPPORTED';
    if(!FPS.includes(fps)||!Number.isInteger(count)||count<0||count>MAX_COUNT)return 'BAD_SNAPSHOT';
    if(!Number.isInteger(frame)||frame<0||frame>MAX_SECONDS*fps)return 'MARKER_FRAME_INVALID';
    if(count>=MAX_COUNT)return 'MARKER_LIMIT';
    return null;
  }
  const entry={check};
  if(typeof module==='object'&&module.exports)module.exports=entry;
  if(root)root.CutStudioMarkerPlacement=entry;
})(typeof window==='object'?window:null);
