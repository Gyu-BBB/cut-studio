'use strict';
const {HandoffError} = require('./cuts.js');

const CLOCK=254016000000;
const MAX_BYTES=256*1024;
const MAX_TICKS=CLOCK*1800;
const SIZES=new Set(['1920x1080','1080x1920','1080x1080','1280x720','720x1280','720x720','3840x2160','2160x3840']);
const EXCLUSIONS=['audio','captions','markers','effects','transforms','color','source-paths'];
const TYPE='cut-studio-premiere-picture-cuts-v1';
const INVALID='지원하는 컷 스튜디오 영상 컷 JSON이 아닙니다.';
const UNREADY='Premiere 프로젝트 패널에서 이 JSON에 해당하는 원본만 직접 선택하세요.';
const UNSUPPORTED='선택한 원본의 프레임률·시작점·길이를 확인할 수 없습니다. Premiere 26.5 이상이 필요합니다.';
const nameKey=name=>name.normalize('NFC').toLowerCase();
function must(condition,message=INVALID) { if(!condition)throw new HandoffError(message); }
function shape(o,fields) {
  must(o&&Object.getPrototypeOf(o)===Object.prototype&&Object.keys(o).sort().join(' ')===fields.split(' ').sort().join(' '));
}
function basename(name) {
  return typeof name==='string'&&name.length>4&&name.length<=160&&!/[\\/:\u0000-\u001f\u007f\u202a-\u202e\u2066-\u2069]/.test(name)&&/\.(mp4|mov)$/i.test(name);
}

function parseManifest(raw) {
  must(typeof raw==='string'&&raw.length<=MAX_BYTES);
  let doc;
  try { doc=JSON.parse(raw); } catch (_) { throw new HandoffError(INVALID); }
  shape(doc,'schema ticksPerSecond ticksPerFrame width height sources cuts exclusions');
  const {sources,cuts,ticksPerFrame:step}=doc;
  const fps=CLOCK/step;
  must(doc.schema===TYPE&&doc.ticksPerSecond===CLOCK&&Number.isSafeInteger(step)&&[24,25,30,50,60].includes(fps)&&
    Number.isInteger(doc.width)&&Number.isInteger(doc.height)&&SIZES.has(doc.width+'x'+doc.height)&&
    Array.isArray(doc.exclusions)&&EXCLUSIONS.length===doc.exclusions.length&&EXCLUSIONS.every((x,i)=>doc.exclusions[i]===x)&&
    Array.isArray(sources)&&sources.length>0&&sources.length<=8&&Array.isArray(cuts)&&cuts.length>0&&cuts.length<=300);
  const names=new Set(), required=new Map();
  sources.forEach((source,i)=>{
    shape(source,'id name');
    must(source.id==='src'+(i+1)&&basename(source.name)&&!names.has(nameKey(source.name)));
    names.add(nameKey(source.name));
    required.set(source.id,0);
  });
  let priorEnd=0;
  for(const cut of cuts){
    shape(cut,'sourceId start end sourceIn sourceOut');
    must(required.has(cut.sourceId)&&[cut.start,cut.end,cut.sourceIn,cut.sourceOut].every(
      x=>Number.isSafeInteger(x)&&x>=0&&x<=MAX_TICKS&&x%step===0)&&
      cut.start>=priorEnd&&cut.end>cut.start&&cut.end-cut.start===cut.sourceOut-cut.sourceIn);
    priorEnd=cut.end;
    required.set(cut.sourceId,Math.max(required.get(cut.sourceId),cut.sourceOut));
  }
  must([...required.values()].every(x=>x>0));
  return {doc,fps,required};
}

async function inspectSelectedMedia(raw,ppro) {
  const {doc,fps,required}=parseManifest(raw);
  const project=await ppro.Project.getActiveProject();
  const sequence=project&&await project.getActiveSequence();
  must(sequence,'확인할 활성 시퀀스를 먼저 여세요.');
  const {width,height}=await sequence.getFrameSize();
  const step=(await (await sequence.getSettings()).getVideoFrameRate()).ticksPerFrame;
  must(width===doc.width&&height===doc.height&&step===doc.ticksPerFrame,
    '활성 시퀀스 해상도와 프레임률이 JSON과 일치하지 않습니다.');
  const selected=await (await ppro.ProjectUtils.getSelection(project)).getItems();
  must(Array.isArray(selected)&&selected.length===doc.sources.length,UNREADY);
  const names=new Map(doc.sources.map(s=>[nameKey(s.name),s]));
  const found=new Map();
  for(const selectedItem of selected){
    const item=ppro.ClipProjectItem.cast(selectedItem);
    must(item&&await item.isOffline()===false&&await item.isSequence()===false&&await item.isMulticamClip()===false&&
      await item.isMergedClip()===false,UNREADY);
    const path=await item.getMediaFilePath();
    must(typeof path==='string'&&path.length<=2048,UNREADY);
    const name=path.split(/[\\/]/).pop();
    const key=basename(name)&&nameKey(name);
    must(key&&names.has(key)&&!found.has(key),UNREADY);
    const footage=await item.getFootageInterpretation();
    const media=await item.getMedia();
    must(footage&&media&&typeof media.getStart==='function'&&typeof media.getDuration==='function'&&
      await footage.getFrameRate()===fps,UNSUPPORTED);
    const start=(await media.getStart()).ticks, rawEnd=(await media.getDuration()).ticks;
    must(start==='0'&&typeof rawEnd==='string'&&/^[1-9][0-9]{0,15}$/.test(rawEnd),UNSUPPORTED);
    const duration=Number(rawEnd);
    const need=required.get(names.get(key).id);
    must(Number.isSafeInteger(duration)&&duration%step===0&&duration>=need,UNSUPPORTED);
    found.set(key,{source:names.get(key).name,requiredEndFrame:need/step,availableFrames:duration/step});
  }
  return {sources:doc.sources.map(s=>found.get(nameKey(s.name))),cuts:doc.cuts.length,lastFrame:doc.cuts[doc.cuts.length-1].end/step,fps,width,height};
}

async function readManifest(fileSystem,formats){
  const file=await fileSystem.getFileForOpening({types:['json'],allowMultiple:false});
  if(!file)return null;
  must(file.isFile===true&&typeof file.name==='string'&&/\.json$/i.test(file.name));
  const {size}=await file.getMetadata();
  must(Number.isSafeInteger(size)&&size>0&&size<=MAX_BYTES);
  const buffer=await file.read({format:formats.binary});
  must(buffer instanceof ArrayBuffer&&buffer.byteLength===size&&buffer.byteLength<=MAX_BYTES);
  const raw=await new Blob([buffer]).text();
  must(typeof raw==='string'&&!raw.includes('\ufffd'));
  return raw;
}

module.exports={parseManifest,inspectSelectedMedia,readManifest};
