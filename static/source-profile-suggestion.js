(() => {
  'use strict';
  const profiles=new Set(['1920x1080@25','720x1280@50']);
  const base=new Set(['version','id','name','width','height','fps','tracks','assets','clips','markers','exportRange']);
  function eligible(p,aid){
    return !!p&&p.version===1&&typeof p.id==='string'&&typeof aid==='string'
      &&Object.keys(p).every(k=>base.has(k))
      &&Array.isArray(p.clips)&&!p.clips.length
      &&(!('markers' in p)||Array.isArray(p.markers)&&!p.markers.length)
      &&(!('exportRange' in p)||p.exportRange&&typeof p.exportRange==='object'&&!Array.isArray(p.exportRange)&&!Object.keys(p.exportRange).length)
      &&Array.isArray(p.tracks)&&p.tracks.length>0&&p.tracks.length<=16
      &&p.tracks.every(t=>t&&typeof t.id==='string'&&['visual','audio'].includes(t.type)&&!t.locked
        &&Object.keys(t).every(k=>['id','name','type','muted','locked','syncRipple','editOff','insertTarget'].includes(k)))
      &&Array.isArray(p.assets)&&p.assets.length===1&&p.assets[0]?.id===aid&&p.assets[0].type==='video'
      &&p.assets[0].hasAudio===false;
  }
  function plan(p,aid,reply){
    if(!eligible(p,aid)||!reply||typeof reply!=='object'||Array.isArray(reply)||Object.keys(reply).length!==2||reply.assetId!==aid)return null;
    const v=reply.profile;
    if(!v||typeof v!=='object'||Array.isArray(v)||Object.keys(v).length!==3||!['width','height','fps'].every(k=>Number.isInteger(v[k]))
      ||!profiles.has(v.width+'x'+v.height+'@'+v.fps)
      ||p.assets[0].width!==v.width||p.assets[0].height!==v.height)return null;
    if(p.width===v.width&&p.height===v.height&&p.fps===v.fps)return null;
    return {width:v.width,height:v.height,fps:v.fps};
  }
  window.CutStudioSourceProfileSuggestion=Object.freeze({eligible,plan});
})();
