'use strict';
// Prepared pure context gate and source binding; no browser or publication.
const assert=require('node:assert/strict'),test=require('node:test'),fs=require('node:fs'),path=require('node:path'),vm=require('node:vm');
const read=name=>fs.readFileSync(path.join(__dirname,'..',name),'utf8');
const src=read('static/psd_layers.js'),env={window:{}};
vm.runInNewContext(src,env,{timeout:1000});
const {positionedContextAllowed:allowed,samePositionedContext:same}=env.window.CutStudioPSDLayers;
const ref={id:'p',version:1},base={id:'p',projectRef:ref,projectVersion:1,hasClipGroups:false,projectRevision:4,projectGeneration:2};
test('group active/empty/stray schema and ordinary context identity',()=>{
 assert.equal(allowed(base),true);assert.equal(same(base,{...base}),true);
 for(const bad of [{projectVersion:2,hasClipGroups:true},{projectVersion:2,hasClipGroups:false},{hasClipGroups:true},{projectVersion:undefined},{projectRevision:NaN},{projectGeneration:null},{projectRef:null}]){assert.equal(allowed({...base,...bad}),false);assert.equal(same(base,{...base,...bad}),false);}
 for(const changed of [{projectRevision:5},{projectGeneration:3},{projectRef:{...ref}}])assert.equal(same(base,{...base,...changed}),false);
});
test('schema gate precedes preview transport and current exact identity before approval',()=>{
 const editor=read('static/editor.js'),report=read('static/psd-report.js');
 const selected=src.slice(src.indexOf('async function selected('),src.indexOf("input.addEventListener('change'"));
 assert.ok(selected.indexOf("!positionedContextAllowed(ctx)")<selected.indexOf('CutStudioPSDReport.request('));
 assert.match(selected,/samePositionedContext\(ctx,now\)/);
 assert.doesNotMatch(selected,/mode==='psb-positioned-mask'&&!positionedContextAllowed/);
 assert.match(selected,/if\(!window.CutStudioPSDReport.confirmPublicationInspection\(\)\)return/);
 assert.match(selected,/if\(positionedRegistered\)warnPositioned\('registered'\)/);
 assert.match(editor,/projectRef:project,projectVersion:project.version,hasClipGroups:Object.hasOwn\(project,'clipGroups'\),projectRevision:revision,projectGeneration/);
 assert.match(report,/if\(beforeApply&&!beforeApply\(\)\)return \{mode:'changed'\}/);
 const composite=read('static/psd_io.js');
 assert.ok(composite.indexOf('positionedContextAllowed(ctx)')<composite.indexOf('CutStudioPSDReport.request('));
 assert.match(composite,/samePositionedContext\(ctx,getContext\?\.\(\)\)/);
 assert.match(composite,/confirmPublicationInspection/);
 assert.match(composite,/markPublicationInspection/);

});
test('shared uncertainty locks a later different import mode until inspection',async()=>{
 const code=read('static/psd-report.js'),calls=[];let accepted=false;
 const context={window:{confirm:()=>accepted},document:{documentElement:{lang:'ko'}},fetch:async(route)=>{calls.push(route);throw Error('lost');}};
 vm.runInNewContext(code,context,{timeout:1000});
 const r=context.window.CutStudioPSDReport;
 for(const mode of ['positioned-mask','normal-matte','masked-blend','masked-layers','nested-folders','ordinary-exact','folder-children','smart-raster','smart-exact','invert-adjustment','layers','psb-positioned-mask','composite']){
   await assert.rejects(r.request({name:'synthetic.psd'},mode,2,()=>true,{width:720,height:720}),e=>e.positionedPublication==='uncertain');
   assert.equal(r.confirmPublicationInspection(),false);
   accepted=true;assert.equal(r.confirmPublicationInspection(),true);accepted=false;
 }
 assert.equal(calls.length,13);
});
