'use strict';
// Source-only operator handoff. The Premiere host, never this module,
// serializes .prfpset. No caller XML, raw effect IDs, or parameter mappings.
const OPACITY='AE.ADBE Opacity';
const DEFAULT_FILE='cut-studio-opacity.prfpset';
const DESCRIPTION='Selected static Premiere Opacity component';
class PresetHostError extends Error {constructor(code){super(code);this.code=code;}}
function must(value,code){if(!value)throw new PresetHostError(code);}
function safeText(value,max){
  return typeof value==='string'&&value.length>0&&value.length<=max&&!/[\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/.test(value);
}
function versionReady(value){
  if(typeof value!=='string')return false;
  const m=/^(\d{2,3})\.(\d{1,3})(?:\.\d{1,3})?$/.exec(value);
  return !!m&&(Number(m[1])>27||Number(m[1])===27&&Number(m[2])>=1);
}
function hostContract(ppro,host){
  must(versionReady(host&&host.version)&&typeof ppro?.EffectPresets?.createFile==='function'&&
       Number.isSafeInteger(ppro?.Constants?.EffectPresetTimingMode?.SCALE)&&
       Number.isSafeInteger(ppro?.Constants?.TrackItemType?.CLIP)&&ppro?.VideoClipTrackItem&&
       typeof ppro?.Project?.getActiveProject==='function','HOST_API_UNAVAILABLE');
  return {scale:ppro.Constants.EffectPresetTimingMode.SCALE,clipType:ppro.Constants.TrackItemType.CLIP};
}
function nameValue(value){
  must(safeText(value,80)&&value===value.trim()&&/[\p{L}\p{N}]/u.test(value)&&
       /^[\p{L}\p{M}\p{N} ._()+-]+$/u.test(value),'PRESET_NAME_INVALID');
  return value;
}
function guid(value){
  const raw=value?.toString();
  const v=typeof raw==='string'&&raw.startsWith('{')&&raw.endsWith('}')?raw.slice(1,-1):raw;
  must(typeof v==='string'&&/^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i.test(v),'CLIP_IDENTITY_UNAVAILABLE');
  return v.toLowerCase();
}
function ticks(value){
  const v=value?.ticks;
  must(typeof v==='string'&&/^(0|[1-9][0-9]{0,14})$/.test(v),'CLIP_TIMING_UNAVAILABLE');
  return v;
}
function same(a,b){return JSON.stringify(a)===JSON.stringify(b);}
async function staticValues(component,inPoint){
  const n=component.getParamCount();
  must(Number.isSafeInteger(n)&&n>0&&n<=16,'OPACITY_PARAMETERS_UNSUPPORTED');
  const values=[];
  for(let i=0;i<n;i++){
    const parameter=component.getParam(i);
    must(parameter&&typeof parameter.isTimeVarying==='function'&&typeof parameter.getValueAtTime==='function'&&
         typeof parameter.getKeyframeListAsTickTimes==='function','OPACITY_PARAMETERS_UNSUPPORTED');
    // No guessed parameter index semantics; every existing parameter is
    // read only for stale-state detection. Animated/complex values are refused.
    must(await parameter.isTimeVarying()===false,'OPACITY_ANIMATED_UNSUPPORTED');
    const keys=await parameter.getKeyframeListAsTickTimes();
    must(Array.isArray(keys)&&keys.length===0,'OPACITY_ANIMATED_UNSUPPORTED');
    const state=await parameter.getValueAtTime(inPoint);
    const v=state?.value;
    must(state&&Object.prototype.hasOwnProperty.call(state,'value')&&
         (typeof v==='boolean'||typeof v==='number'&&Number.isFinite(v)&&Math.abs(v)<=1e9||
          typeof v==='string'&&safeText(v,120)),'OPACITY_PARAMETERS_UNSUPPORTED');
    values.push(v);
  }
  return values;
}
async function selectedSnapshot(ppro,host){
  const contract=hostContract(ppro,host);
  const project=await ppro.Project.getActiveProject();
  const sequence=project&&await project.getActiveSequence();
  must(sequence,'SELECT_ONE_VIDEO_CLIP');
  const items=await (await sequence.getSelection()).getTrackItems();
  must(Array.isArray(items)&&items.length===1&&items[0] instanceof ppro.VideoClipTrackItem,'SELECT_ONE_VIDEO_CLIP');
  const clip=items[0];
  must(await clip.getType()===contract.clipType&&await clip.getIsSelected()===true&&
       await clip.isDisabled()===false&&await clip.isAdjustmentLayer()===false,'CLIP_UNSUPPORTED');
  const speed=await clip.getSpeed(),reversed=await clip.isSpeedReversed();
  must((speed===1||speed===100)&&(reversed===0||reversed===false),'CLIP_UNSUPPORTED');
  const rawItem=await clip.getProjectItem();
  const item=ppro.ClipProjectItem.cast(rawItem);
  must(item&&await item.isOffline()===false&&await item.isSequence()===false&&
       await item.isMulticamClip()===false&&await item.isMergedClip()===false,'CLIP_UNSUPPORTED');
  const track=await clip.getTrackIndex(),itemId=await rawItem.getId(),inRaw=await clip.getInPoint();
  const start=ticks(await clip.getStartTime()),end=ticks(await clip.getEndTime());
  const sourceIn=ticks(inRaw),sourceOut=ticks(await clip.getOutPoint());
  must(Number.isSafeInteger(track)&&track>=0&&track<256&&safeText(itemId,128)&&
       Number(end)>Number(start)&&Number(sourceOut)-Number(sourceIn)===Number(end)-Number(start),'CLIP_TIMING_UNAVAILABLE');
  const chain=await clip.getComponentChain(),n=chain?.getComponentCount();
  must(Number.isSafeInteger(n)&&n>=1&&n<=32,'OPACITY_COMPONENT_UNSUPPORTED');
  const matches=[],selected=[];
  for(let i=0;i<n;i++){
    const component=chain.getComponentAtIndex(i);
    must(component&&typeof component.getMatchName==='function','OPACITY_COMPONENT_UNSUPPORTED');
    const match=await component.getMatchName();
    must(safeText(match,160),'OPACITY_COMPONENT_UNSUPPORTED');
    matches.push(match);
    if(match===OPACITY)selected.push(component);
  }
  // Other components, including intrinsic Motion, are not exported or
  // inspected for parameter values. Exact known Opacity match once only.
  must(selected.length===1,'OPACITY_COMPONENT_UNSUPPORTED');
  const values=await staticValues(selected[0],inRaw);
  return {clip,component:selected[0],fingerprint:{host:host.version,mode:contract.scale,
    project:guid(project.guid),sequence:guid(sequence.guid),track,itemId,start,end,sourceIn,sourceOut,matches,values}};
}
function pathValue(fs,entry){
  must(entry?.isFile===true&&safeText(entry.name,120)&&/\.prfpset$/i.test(entry.name)&&
       !/[\\/:]/.test(entry.name)&&typeof fs.getNativePath==='function','PRESET_DESTINATION_INVALID');
  const path=fs.getNativePath(entry);
  must(safeText(path,1024)&&(/^\/(?!\/)/.test(path)||/^[A-Za-z]:[\\/]/.test(path))&&
       !/(^|[\\/])\.{1,2}([\\/]|$)/.test(path)&&!/^\\\\/.test(path)&&path.split(/[\\/]/).pop()===entry.name,
       'PRESET_DESTINATION_INVALID');
  return path;
}
function createController(ppro,host,fs){
  let pending=null,busy=false;
  async function operation(fn){
    must(!busy,'PRESET_BUSY');busy=true;
    try{return await fn();}
    catch(error){pending=null;if(error instanceof PresetHostError)throw error;
      throw new PresetHostError('HOST_OPERATION_FAILED');}
    finally{busy=false;}
  }
  async function assertCurrent(fingerprint){
    const current=await selectedSnapshot(ppro,host);
    must(same(current.fingerprint,fingerprint),'SELECTION_CHANGED');
    return current;
  }
  return {
    prepare(name){
      return operation(async()=>{
        pending=null;name=nameValue(name);
        const {fingerprint}=await selectedSnapshot(ppro,host);
        pending={name,fingerprint,phase:'prepared'};
        return {presetName:name,effect:'Opacity',timingMode:'Scale',staticParameterCount:fingerprint.values.length,
                selectedComponents:1,otherComponentsExcluded:fingerprint.matches.length-1,hostFileWritten:false,
                physicalHostCompatibilityVerified:false};
      });
    },
    choose(){
      return operation(async()=>{
        must(pending?.phase==='prepared'&&typeof fs?.getFileForSaving==='function','PREPARE_REQUIRED');
        const prior=pending;await assertCurrent(prior.fingerprint);
        const entry=await fs.getFileForSaving(DEFAULT_FILE,{types:['prfpset']});
        if(!entry){pending=null;return null;}
        const outputPath=pathValue(fs,entry);
        await assertCurrent(prior.fingerprint);
        pending={...prior,entry,outputPath,phase:'chosen'};
        // Destination shown only to the local approving operator.
        return {presetName:prior.name,outputPath,explicitConfirmationRequired:true,hostFileWritten:false};
      });
    },
    confirm(approved){
      return operation(async()=>{
        const prior=pending;pending=null; // every attempt consumes consent
        must(approved===true&&prior?.phase==='chosen','CONFIRMATION_REQUIRED');
        must(pathValue(fs,prior.entry)===prior.outputPath,'PRESET_DESTINATION_CHANGED');
        const current=await assertCurrent(prior.fingerprint);
        // Host API contract requires the exact live component, a host enum
        // and a newly named path; documentation explicitly disallows overwrite.
        const written=await ppro.EffectPresets.createFile(current.clip,[current.component],{
          name:prior.name,description:DESCRIPTION,timingMode:current.fingerprint.mode,outputPath:prior.outputPath});
        must(written===true,'HOST_EXPORT_NOT_CONFIRMED');
        return {hostReportedWritten:true,physicalHostCompatibilityVerified:false,
          standaloneCutStudioWriter:false,projectModifiedByAdapter:false};
      });
    },
    clear(){must(!busy,'PRESET_BUSY');pending=null;}
  };
}
module.exports={PresetHostError,createController,versionReady};
