'use strict';
const assert=require('node:assert/strict'),{test}=require('node:test'),fsNode=require('node:fs'),vm=require('node:vm');
const {createController,versionReady}=require('../native/premiere-preset-host-export/host-export.js');
const guidA='11111111-2222-3333-4444-555555555555',guidB='22222222-3333-4444-5555-666666666666';
const named='Operator opacity';
const secret='PRIVATE_FIXTURE_SOURCE';
const timing=t=>({ticks:String(t)});
function fixture(){
  const writes=[],picks=[],paramState=[{value:63,varying:false,keys:[]},{value:0,varying:false,keys:[]}];
  const nonOpacity={getMatchName:()=> 'FIXTURE.OtherComponent',getParamCount:()=>assert.fail('other effect param read')};
  const opacity={getMatchName:()=> 'AE.ADBE Opacity',getParamCount:()=>paramState.length,
    getParam:i=>({isTimeVarying:()=>paramState[i].varying,getKeyframeListAsTickTimes:()=>paramState[i].keys,
      getValueAtTime:t=>{assert.equal(t.ticks,'100');return {value:paramState[i].value};}})};
  const chain={components:[nonOpacity,opacity],getComponentCount(){return this.components.length;},
    getComponentAtIndex(i){return this.components[i];}};
  class VideoClip {
    getComponentChain(){return chain;}
    getType(){return 77;}
    getIsSelected(){return true;}
    isDisabled(){return false;}
    isAdjustmentLayer(){return false;}
    isSpeedReversed(){return 0;}
    getSpeed(){return 1;}
    getTrackIndex(){return 1;}
    getInPoint(){return timing(100);}
    getOutPoint(){return timing(200);}
    getStartTime(){return timing(300);}
    getEndTime(){return timing(400);}
    getProjectItem(){return item;}
  }
  const item={getId:()=>secret,isOffline:()=>false,isSequence:()=>false,isMulticamClip:()=>false,isMergedClip:()=>false};
  const clip=new VideoClip(),selection={items:[clip],getTrackItems(){return this.items;}};
  const sequence={guid:{toString:()=>guidB},getSelection:()=>selection};
  const project={guid:{toString:()=>guidA},getActiveSequence:()=>sequence};
  const host={version:'27.1.0'};
  const ppro={Project:{getActiveProject:()=>project},VideoClipTrackItem:VideoClip,ClipProjectItem:{cast:x=>x},
    Constants:{TrackItemType:{CLIP:77},EffectPresetTimingMode:{SCALE:43}},
    EffectPresets:{createFile:(...args)=>{writes.push(args);return true;}}};
  const entry={isFile:true,name:'host-test.prfpset',nativePath:'/approved/new/host-test.prfpset',
    write:()=>assert.fail('adapter must never serialize native file')};
  const fs={getFileForSaving:(...args)=>{picks.push(args);return entry;},getNativePath:e=>e.nativePath};
  return {writes,picks,paramState,nonOpacity,opacity,chain,clip,item,selection,sequence,project,host,ppro,entry,fs,
    controller:createController(ppro,host,fs)};
}
const ready=async f=>{await f.controller.prepare(named);await f.controller.choose();};
test('manifest and runtime gate: official host minimum and request-only filesystem, no inferred timing codes',async()=>{
  const manifest=JSON.parse(fsNode.readFileSync(require.resolve('../native/premiere-preset-host-export/manifest.json'),'utf8'));
  assert.deepEqual(manifest.host,{app:'premierepro',minVersion:'27.1.0'});
  assert.deepEqual(manifest.requiredPermissions,{localFileSystem:'request'});
  for(const version of ['26.5.0','27.0.99','not-a-version','27.1-beta'])assert.equal(versionReady(version),false);
  for(const version of ['27.1.0','27.22.4','28.0.0'])assert.equal(versionReady(version),true);
  for(const change of [f=>f.host.version='27.0.9',f=>delete f.ppro.EffectPresets.createFile,
                        f=>delete f.ppro.Constants.EffectPresetTimingMode.SCALE]){
    const f=fixture();change(f);
    await assert.rejects(f.controller.prepare(named),/HOST_API_UNAVAILABLE/);
    assert.equal(f.picks.length+f.writes.length,0);
  }
});
test('exact live selected component, explicit path then approval, native API receives official enum sentinel only',async()=>{
  const f=fixture();
  const p=await f.controller.prepare('불투명도 시험');
  assert.deepEqual(p,{presetName:'불투명도 시험',effect:'Opacity',timingMode:'Scale',staticParameterCount:2,
    selectedComponents:1,otherComponentsExcluded:1,hostFileWritten:false,physicalHostCompatibilityVerified:false});
  assert.doesNotMatch(JSON.stringify(p),new RegExp(secret+'|'+guidA+'|'+guidB));
  assert.equal(f.picks.length+f.writes.length,0);
  const preview=await f.controller.choose();
  assert.deepEqual(f.picks,[['cut-studio-opacity.prfpset',{types:['prfpset']}]]);
  assert.deepEqual(preview,{presetName:'불투명도 시험',outputPath:f.entry.nativePath,
    explicitConfirmationRequired:true,hostFileWritten:false});
  assert.equal(f.writes.length,0);
  const result=await f.controller.confirm(true);
  assert.deepEqual(f.writes,[[f.clip,[f.opacity],{name:'불투명도 시험',description:'Selected static Premiere Opacity component',
    timingMode:43,outputPath:f.entry.nativePath}]]);
  assert.deepEqual(result,{hostReportedWritten:true,physicalHostCompatibilityVerified:false,
    standaloneCutStudioWriter:false,projectModifiedByAdapter:false});
  await assert.rejects(f.controller.confirm(true),/CONFIRMATION_REQUIRED/);assert.equal(f.writes.length,1);
});
test('selection, effect kind, animation, complex parameter, unsupported clip and unsafe names refuse before file picker',async()=>{
  for(const [change,code] of [
    [f=>f.selection.items=[],/SELECT_ONE_VIDEO_CLIP/],
    [f=>f.selection.items=[f.clip,f.clip],/SELECT_ONE_VIDEO_CLIP/],
    [f=>f.selection.items=[{}],/SELECT_ONE_VIDEO_CLIP/],
    [f=>f.clip.isAdjustmentLayer=()=>true,/CLIP_UNSUPPORTED/],
    [f=>f.item.isOffline=()=>true,/CLIP_UNSUPPORTED/],
    [f=>f.clip.getSpeed=()=>.5,/CLIP_UNSUPPORTED/],
    [f=>f.clip.getEndTime=()=>timing(499),/CLIP_TIMING_UNAVAILABLE/],
    [f=>f.chain.components=[f.nonOpacity],/OPACITY_COMPONENT_UNSUPPORTED/],
    [f=>f.chain.components=[f.opacity,f.opacity],/OPACITY_COMPONENT_UNSUPPORTED/],
    [f=>f.paramState[0].varying=true,/OPACITY_ANIMATED_UNSUPPORTED/],
    [f=>f.paramState[0].keys=[timing(100)],/OPACITY_ANIMATED_UNSUPPORTED/],
    [f=>f.paramState[0].value=[.1,.2],/OPACITY_PARAMETERS_UNSUPPORTED/],
    [f=>f.paramState[0].value=Infinity,/OPACITY_PARAMETERS_UNSUPPORTED/]
  ]){
    const f=fixture();change(f);await assert.rejects(f.controller.prepare(named),code);
    assert.equal(f.picks.length+f.writes.length,0);
  }
  for(const name of ['','../other','bad:name','a\nb','<html>','  whitespace','a'.repeat(81)]){
    const f=fixture();await assert.rejects(f.controller.prepare(name),/PRESET_NAME_INVALID/);
    assert.equal(f.picks.length+f.writes.length,0);
  }
});
test('picker cancellation, unsupported destination or refusal never call host; new one-use approval',async()=>{
  const cancelled=fixture();cancelled.fs.getFileForSaving=()=>null;
  await cancelled.controller.prepare(named);assert.equal(await cancelled.controller.choose(),null);
  await assert.rejects(cancelled.controller.confirm(true),/CONFIRMATION_REQUIRED/);
  assert.equal(cancelled.writes.length,0);
  for(const change of [f=>f.entry.name='bad.epr',f=>f.entry.nativePath='relative/host-test.prfpset',
    f=>f.entry.nativePath='/dir/../host-test.prfpset',f=>f.entry.nativePath='/dir/other.prfpset',
    f=>f.entry.nativePath='\\\\remote\\host-test.prfpset',f=>f.entry.isFile=false]){
    const f=fixture();change(f);await f.controller.prepare(named);
    await assert.rejects(f.controller.choose(),/PRESET_DESTINATION_INVALID/);assert.equal(f.writes.length,0);
  }
  const refused=fixture();await ready(refused);
  await assert.rejects(refused.controller.confirm(false),/CONFIRMATION_REQUIRED/);
  await assert.rejects(refused.controller.confirm(true),/CONFIRMATION_REQUIRED/);
  assert.equal(refused.writes.length,0);
});
test('changing host selection, static values, source timing, chain or destination after review is refused',async()=>{
  for(const change of [
    f=>f.paramState[0].value=15,
    f=>f.project.guid={toString:()=>guidB},
    f=>f.item.getId=()=> 'OTHER_SOURCE',
    f=>f.clip.getTrackIndex=()=>2,
    f=>f.clip.getStartTime=()=>timing(301),
    f=>f.chain.components=[f.opacity,f.nonOpacity],
  ]){
    const f=fixture();await ready(f);change(f);
    await assert.rejects(f.controller.confirm(true),/SELECTION_CHANGED|CLIP_TIMING_UNAVAILABLE/);
    assert.equal(f.writes.length,0);
  }
  const whilePicker=fixture();
  whilePicker.fs.getFileForSaving=()=>{whilePicker.paramState[1].value=1;return whilePicker.entry;};
  await whilePicker.controller.prepare(named);await assert.rejects(whilePicker.controller.choose(),/SELECTION_CHANGED/);
  assert.equal(whilePicker.writes.length,0);
  const pathChanged=fixture();await ready(pathChanged);pathChanged.entry.nativePath='/other/host-test.prfpset';
  await assert.rejects(pathChanged.controller.confirm(true),/PRESET_DESTINATION_CHANGED/);
  assert.equal(pathChanged.writes.length,0);
});
test('host false or rejection is not success, no automatic retry, raw host messages withheld',async()=>{
  for(const mode of ['false','throw']){
    const f=fixture();f.ppro.EffectPresets.createFile=(...args)=>{
      f.writes.push(args);
      if(mode==='throw')throw Error('/private/host/path: PRIVATE_MESSAGE');
      return false;
    };
    await ready(f);await assert.rejects(f.controller.confirm(true),e=>{
      assert.doesNotMatch(e.message,/private|PRIVATE_MESSAGE/);
      return ['HOST_OPERATION_FAILED','HOST_EXPORT_NOT_CONFIRMED'].includes(e.code);
    });
    await assert.rejects(f.controller.confirm(true),/CONFIRMATION_REQUIRED/);assert.equal(f.writes.length,1);
  }
});
test('second overlapping confirm cannot invoke host twice',async()=>{
  const f=fixture();let resolve;
  const wait=new Promise(r=>{resolve=r;});
  f.ppro.EffectPresets.createFile=(...args)=>{f.writes.push(args);return wait;};
  await ready(f);
  const one=f.controller.confirm(true);await assert.rejects(f.controller.confirm(true),/PRESET_BUSY/);
  resolve(true);await one;assert.equal(f.writes.length,1);
});

test('source-only panel click path requires visible destination confirmation and clears stale text',async()=>{
  const f=fixture(),keys=['prepare','choose','confirm','cancel','preset-name','plan','destination','status'];
  const nodes=Object.fromEntries(keys.map(id=>[id,{textContent:'',disabled:false,events:{},
    addEventListener(kind,fn){this.events[kind]=fn;}}]));
  nodes['preset-name'].value=named;
  vm.runInNewContext(fsNode.readFileSync(require.resolve('../native/premiere-preset-host-export/panel.js'),'utf8'),{
    document:{getElementById:id=>nodes[id]},
    require:name=>name==='premierepro'?f.ppro:name==='uxp'?{host:f.host,storage:{localFileSystem:f.fs}}:
      name==='./host-export.js'?require('../native/premiere-preset-host-export/host-export.js'):assert.fail(name)
  });
  assert.ok(nodes.choose.disabled&&nodes.confirm.disabled);
  await nodes.prepare.events.click();
  assert.equal(nodes.choose.disabled,false);assert.ok(nodes.confirm.disabled);assert.equal(f.writes.length,0);
  await nodes.choose.events.click();assert.equal(nodes.destination.textContent,f.entry.nativePath);
  assert.ok(!nodes.confirm.disabled);assert.equal(f.writes.length,0);
  nodes['preset-name'].value='Changed';nodes['preset-name'].events.input();
  assert.ok(nodes.confirm.disabled);assert.equal(nodes.destination.textContent,'');assert.equal(f.writes.length,0);
  await nodes.prepare.events.click();await nodes.choose.events.click();await nodes.confirm.events.click();
  assert.equal(f.writes.length,1);assert.equal(f.writes[0][2].name,'Changed');
  assert.ok(nodes.confirm.disabled);assert.equal(nodes.destination.textContent,'');
});
