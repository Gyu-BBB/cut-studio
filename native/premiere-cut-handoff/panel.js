'use strict';
const ppro = require('premierepro');
const {storage} = require('uxp');
const {HandoffError, saveActiveCuts} = require('./cuts.js');

const {inspectSelectedMedia, readManifest} = require('./preflight.js');
const preflight=document.getElementById('preflight');
const checked=document.getElementById('checked-sources');

const save = document.getElementById('save');
const status = document.getElementById('status');
save.addEventListener('click', async () => {
  if (save.disabled) return;
  save.disabled = preflight.disabled = true;
  checked.replaceChildren();
  try {
    status.textContent = await saveActiveCuts(ppro, storage.localFileSystem) ? '컷 정보 JSON을 저장했습니다.' : '저장을 취소했습니다.';
  } catch (error) {
    status.textContent = error instanceof HandoffError ? error.message : 'Premiere에서 컷 정보를 읽거나 JSON을 저장하지 못했습니다.';
  } finally {
    save.disabled = preflight.disabled = false;
  }
});

preflight.addEventListener('click',async()=>{
  if(preflight.disabled)return;
  save.disabled=preflight.disabled=true;
  checked.replaceChildren();
  try {
    const raw=await readManifest(storage.localFileSystem,storage.formats);
    if(raw===null){status.textContent='검사를 취소했습니다.';return;}
    const result=await inspectSelectedMedia(raw,ppro);
    for(const s of result.sources){
      const li=document.createElement('li');
      li.textContent=s.source+' · 필요 '+s.requiredEndFrame+' / 원본 '+s.availableFrames+' 프레임';
      checked.append(li);
    }
    status.textContent=result.cuts+'개 컷, '+result.fps+'fps. 메타데이터 확인만 완료했습니다. 시퀀스는 변경하지 않았습니다.';
  }catch(error){
    status.textContent=error instanceof HandoffError?error.message:'Premiere에서 선택한 원본을 확인하지 못했습니다.';
  }finally{
    save.disabled=preflight.disabled=false;
  }
});
