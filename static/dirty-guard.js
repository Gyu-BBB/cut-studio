/* Native event-latched unsaved-edit state. No DOM, storage or project content. */
(() => {
  'use strict';
  const initial=false;
  function transition(dirty,event){
    let warning=false,mayProceed=null;
    switch(event){
      case 'edit':case 'undo_applied':case 'redo_applied':case 'new_project_created':dirty=true;break;
      case 'save_current_success':case 'open_success':dirty=false;break;
      case 'save_failed':case 'save_stale':break;
      case 'change_cancelled':warning=dirty;mayProceed=!dirty;break;
      case 'change_confirmed':warning=dirty;mayProceed=true;break;
      case 'reload_requested':warning=dirty;mayProceed=dirty?null:true;break;
      default:throw Error('INVALID_DIRTY_EVENT');
    }
    return {dirty,warning,mayProceed};
  }
  const warningRequired=dirty=>transition(dirty,'reload_requested').warning;
  function simulate(events){
    let dirty=initial;
    return events.map(event=>{const step=transition(dirty,event);dirty=step.dirty;return {event,...step};});
  }
  const api=Object.freeze({initial,transition,warningRequired,simulate});
  if(typeof module==='object'&&module.exports)module.exports=api;else window.CutStudioDirtyGuard=api;
})();
