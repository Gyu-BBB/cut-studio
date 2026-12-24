'use strict';
const ppro=require('premierepro'),{host,storage}=require('uxp');
const {PresetHostError,createController}=require('./host-export.js');
const controller=createController(ppro,host,storage.localFileSystem);
const $=id=>document.getElementById(id);
let stage='idle',busy=false;
function view(){
  $('prepare').disabled=busy;$('choose').disabled=busy||stage!=='prepared';
  $('confirm').disabled=busy||stage!=='chosen';$('cancel').disabled=busy;$('preset-name').disabled=busy;
}
function reset(){
  controller.clear();stage='idle';$('plan').textContent='';$('destination').textContent='';view();
}
async function invoke(fn){
  if(busy)return;
  busy=true;view();
  try{await fn();}
  catch(error){controller.clear();stage='idle';$('plan').textContent='';$('destination').textContent='';
    $('status').textContent=error instanceof PresetHostError?error.code:'HOST_OPERATION_FAILED';}
  finally{busy=false;view();}
}
$('prepare').addEventListener('click',()=>invoke(async()=>{
  const plan=await controller.prepare($('preset-name').value);
  stage='prepared';$('destination').textContent='';
  $('plan').textContent=plan.presetName+' · Opacity 1개 · 정적 매개변수 '+plan.staticParameterCount+
    '개 · Scale · 다른 효과 '+plan.otherComponentsExcluded+'개 제외';
  $('status').textContent='호스트 저장은 아직 요청하지 않았습니다.';
}));
$('choose').addEventListener('click',()=>invoke(async()=>{
  const preview=await controller.choose();
  if(!preview){reset();$('status').textContent='취소했습니다.';return;}
  stage='chosen';$('destination').textContent=preview.outputPath;
  $('status').textContent='위 새 경로에 호스트 저장할 때만 3번을 선택하세요. 기존 파일은 지원하지 않습니다.';
}));
$('confirm').addEventListener('click',()=>invoke(async()=>{
  const result=await controller.confirm(true);
  stage='idle';$('destination').textContent='';$('plan').textContent='';
  $('status').textContent=result.hostReportedWritten?'호스트가 프리셋 생성 성공을 보고했습니다. 실제 적용·호환성 검수는 별도입니다.':'호스트 저장 미확인';
}));
$('cancel').addEventListener('click',()=>{if(!busy){reset();$('status').textContent='초기화했습니다.';}});
$('preset-name').addEventListener('input',()=>{if(!busy){reset();$('status').textContent='이름을 변경했습니다. 다시 확인하세요.';}});
view();
