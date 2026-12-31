/* Session-only queue for explicitly requested renders. No automatic POST retry. */
(() => {
  'use strict';
  const ID=/^[0-9a-f]{32}$/;
  const terminal=new Set(['complete','failed','cancelled','rejected']);
  const active=job=>!terminal.has(job.state);
  const canCancel=job=>Boolean(job.id)&&active(job)&&!job.cancelling;
  function output(result,endings=/\.(mp4|mov|wav|flac|zip)$/){
    const {url,filename}=result;
    if(typeof url!=='string'||typeof filename!=='string'||!filename||filename.length>512||
       /[\\/\x00-\x1f\x7f]/.test(filename)||!endings.test(filename)||
       !url.startsWith('/exports/')||/[?#]/.test(url))return null;
    try{if(decodeURIComponent(url.slice('/exports/'.length))!==filename)return null;}catch{return null;}
    return {url,filename};
  }
  // Caption files saved beside a finished export.
  const companions=result=>(Array.isArray(result.companions)?result.companions.slice(0,16):[])
    .map(file=>file&&typeof file==='object'?output(file,/\.(srt|vtt|sbv|ass)$/):null).filter(Boolean);
  function create({post,get,wait,change=()=>{}}){
    let serial=0;
    const jobs=[];
    const canSubmit=()=>jobs.filter(active).length<2 && !jobs.some(j=>j.state==='submitting');
    const emit=(job,previous)=>change(job,previous);
    const commit=(job,result)=>{
      if(!active(job))return true;
      if(!result||typeof result!=='object'||!['queued','rendering','complete','failed','cancelled'].includes(result.state)||
        !Number.isFinite(result.percent)||result.percent<0||result.percent>100)throw Error('invalidStatus');
      let resultOutput=null,report=null;
      if(result.state==='complete'){
        if(job.measuring){
          if(!result.programLoudness||typeof result.programLoudness!=='object'||Array.isArray(result.programLoudness))throw Error('invalidStatus');
          report=result.programLoudness;
        }else if(!(resultOutput=output(result)))throw Error('invalidStatus');
      }
      const previous=job.state;
      job.state=result.state;job.percent=result.percent;job.phase=typeof result.phase==='string'?result.phase:'';
      job.paused=false;job.error='';job.output=resultOutput;job.report=report;
      if(result.state==='failed')job.error=typeof result.error==='string'?result.error.slice(0,2000):'';
      if(resultOutput){job.companions=companions(result);job.companionError=typeof result.companionError==='string'?result.companionError.slice(0,300):'';}
      emit(job,previous);
      return terminal.has(job.state);
    };
    async function poll(job){
      if(!job.id||!active(job)||job.polling||job.cancelling)return;
      job.polling=true;job.paused=false;emit(job,job.state);
      try{
        const early=[200,200,250,250,400];let i=0;
        while(active(job)&&!job.paused){
          await wait(early[i++]??650);
          if(!active(job)||job.paused)break;
          if(job.cancelling){continue;}
          try{
            const result=await get('/api/render/'+job.id);
            if(!active(job))break;
            if(commit(job,result))break;
          }catch{
            // Keep the known job and its slot; don't claim a render failed
            // because polling failed. User can explicitly resume GET or cancel.
            if(active(job)){job.paused=true;emit(job,job.state);}
          }
        }
      }finally{job.polling=false;emit(job,job.state);}
    }
    function start(endpoint,body,details){
      if(!canSubmit()||!['/api/render','/api/render-range'].includes(endpoint))return null;
      // Serialize synchronously, before any await and independent of later
      // project mutation. Keep only the display reference after admission.
      const snapshot=JSON.stringify(body);
      const job={...details,serial:++serial,id:null,state:'submitting',percent:0,phase:'',paused:false,polling:false,cancelling:false,
        error:'',output:null,report:null,encodingRoute:null};
      // Never evict active or uncertain rows. Retain at most 12 session rows.
      while(jobs.length>=12){const index=jobs.findIndex(j=>terminal.has(j.state));if(index<0)return null;jobs.splice(index,1);}
      jobs.push(job);emit(job,null);
      void (async()=>{
        try{
          const reply=await post(endpoint,snapshot);
          if(!reply||typeof reply.id!=='string'||!ID.test(reply.id)||jobs.some(j=>j!==job&&j.id===reply.id))throw Error('invalidAdmission');
          job.id=reply.id;job.encodingRoute=reply.encodingRoute??null;job.state='queued';emit(job,'submitting');void poll(job);
        }catch(e){
          // A lost/malformed admission response may have started a job.
          // Never invent a token, resend POST, or automatically free its slot.
          job.state=Number.isInteger(e?.httpStatus)&&e.httpStatus>=400&&e.httpStatus<500?'rejected':'uncertain';
          job.error=job.state==='rejected'&&typeof e.message==='string'?e.message.slice(0,2000):'';
          emit(job,'submitting');
        }
      })();
      return job;
    }
    async function cancel(job){
      if(!jobs.includes(job)||!canCancel(job))return;
      job.cancelling=true;emit(job,job.state);
      try{
        const result=await post('/api/render-cancel',JSON.stringify({id:job.id}));
        commit(job,result);
      }catch{
        // No automatic second cancel; inspect known job again.
        if(active(job)){job.paused=true;emit(job,job.state);}
      }finally{
        job.cancelling=false;emit(job,job.state);
        if(active(job)&&!job.paused)void poll(job);
      }
    }
    function resume(job){if(jobs.includes(job)&&job.paused&&!job.polling&&!job.cancelling&&job.id)void poll(job);}
    function forgetUncertain(job){
      if(!jobs.includes(job)||job.state!=='uncertain'||job.id!==null)return false;
      jobs.splice(jobs.indexOf(job),1);emit(null,null);return true;
    }
    return {jobs,canSubmit,start,cancel,resume,forgetUncertain,canCancel};
  }
  const native={create,active,output};
  if(typeof module==='object'&&module.exports)module.exports=native;
  if(typeof window!=='undefined')window.CutStudioRenderQueue=native;
})();
