const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {launch}=require('./test_audio_meter_browser.cjs');

(async()=>{
  const c=await launch();
  try{
    await c.page.goto(c.info,{waitUntil:'networkidle0'});
    const inventory=()=>Object.fromEntries(['projects','media','exports'].map(dir=>[
      dir,fs.readdirSync(path.join(c.store,dir)).sort().map(name=>{
        const file=path.join(c.store,dir,name);
        return [name,fs.statSync(file).size,fs.statSync(file).mtimeMs];
      })]));
    const before=inventory();
    const send=(route,body,headers={})=>fetch(c.info+route,{method:'POST',
      headers:{'X-Cut-Studio':'local','Content-Type':'application/json',...headers},body});
    // Plain inert markers, not Adobe or third-party packages.
    for(const extension of ['.ccx','.zxp','.uxp','.prm','.aex','.8bf']){
      const r=await send('api/assets','test label only',{'Content-Type':'application/octet-stream','X-Filename':'label'+extension});
      assert.equal(r.status,400);assert.match((await r.json()).error,/확장자/);
    }
    const manifest={manifestVersion:5,id:'fixture.only',host:{app:'premierepro',minVersion:'25.6.0'},
      entrypoints:[{type:'panel',id:'inert',label:{default:'Fixture'}}]};
    const r=await send('api/preset/check',JSON.stringify(manifest));
    assert.equal(r.status,400);assert.match((await r.json()).error,/프리셋/);
    const preset={schema:'cut-studio.visual-preset',version:1,name:'Foreign command marker',
      settings:{effects:[{type:'adobe-host-only',enabled:true}]}};
    const effect=await send('api/preset/check',JSON.stringify(preset));
    assert.equal(effect.status,400);assert.match((await effect.json()).error,/지원하지 않는/);
    const source=JSON.parse(fs.readFileSync(path.join(c.store,'projects','first-cut.cutstudio.json')));
    source.clips[0].pluginId='foreign-host-marker';
    const pack=await send('api/package/export',JSON.stringify(source));
    assert.equal(pack.status,400);
    assert.deepEqual(inventory(),before);
    assert.deepEqual(c.errors,[]);
    console.log('Synthetic Adobe boundary: binary extensions, UXP manifest-as-preset, unknown effect and plugin package reference refused; stores unchanged.');
  }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
