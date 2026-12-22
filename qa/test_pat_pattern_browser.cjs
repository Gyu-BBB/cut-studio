const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const ints=(n,...v)=>{const b=Buffer.alloc(n*v.length);v.forEach((x,i)=>b.writeUIntBE(x,n*i,n));return b;};
const u32=(...v)=>ints(4,...v),u16=(...v)=>ints(2,...v),bytes=Buffer.from;
const size=240,stage=720;
const sourceColor=(x,y)=>[x,(3*y+17)%256,(x^y^125),255];
function fixture(){
 const rect=u32(0,0,size,size),name=bytes('P\x00A\x00T\x00\x00\x00','latin1').swap16();
 const channel=chan=>{
  const pixels=Buffer.alloc(size*size);
  for(let y=0;y<size;y++)for(let x=0;x<size;x++)pixels[y*size+x]=sourceColor(x,y)[chan];
  const c=Buffer.concat([u32(8),rect,u16(8),bytes([0]),pixels]);return Buffer.concat([u32(1,c.length),c]);
 };
 const vm=Buffer.concat([rect,u32(24),channel(0),channel(1),channel(2),u32(...Array(23).fill(0))]);
 return Buffer.concat([bytes('8BPT'),u16(1),u32(1,1,3),u16(size,size),u32(4),name,bytes([2]),bytes('id'),u32(3,vm.length),vm]);
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
 const generated=fixture(),f=path.join(c.store,'raw-single.pat'),broken=path.join(c.store,'truncated.pat'),wrong=path.join(c.store,'wrong-format.pat');
 fs.writeFileSync(f,generated);fs.writeFileSync(broken,generated.subarray(0,generated.length-1));fs.writeFileSync(wrong,bytes('Another program PAT'));
 const project={version:1,id:'pat-fixture',name:'Pattern test',width:stage,height:stage,fps:24,
   tracks:[{id:'t',name:'Visual',type:'visual'}],assets:[],clips:[]};
 const r=await fetch(c.info+'api/save',{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':'application/json'},body:JSON.stringify(project)});
 assert.ok(r.ok,await r.text());
 await p.goto(c.info,{waitUntil:'networkidle0'});
 await p.evaluate(()=>localStorage.setItem('cutStudioLast','pat-fixture'));
 await p.reload({waitUntil:'networkidle0'});
 await p.click('#pat-open');
 const upload=async file=>{const node=await p.$('#pat-file');await node.uploadFile(file);};
 for(const invalid of [wrong,broken]){
   await upload(invalid);
   await p.waitForFunction(()=>document.querySelector('#pat-status').textContent.includes('지원'));
   assert.equal(await p.$eval('#pat-save',e=>e.disabled),true);
   assert.equal(await p.$$('.tl-clip').then(a=>a.length),0);
 }
 if(process.env.CUT_STUDIO_EXTERNAL_PAT){
   await upload(process.env.CUT_STUDIO_EXTERNAL_PAT);
   await p.waitForFunction(()=>!document.querySelector('#pat-save').disabled);
   assert.deepEqual(await p.$eval('#pat-preview',e=>[e.width,e.height]),[300,300]);
   assert.match(await p.$eval('#pat-status',n=>n.textContent),/hue/);
   const mark=await p.$eval('#pat-preview',e=>{
    const z=e.getContext('2d').getImageData(0,0,300,300).data;let mismatch=0,solid=0,partial=0;
    for(let y=0;y<300;y++)for(let x=0;x<300;x++){
      const i=4*(y*300+x),j=4*((y%100)*300+x%100);
      for(let c=0;c<4;c++)if(z[i+c]!==z[j+c])mismatch++;
      if(z[i+3]===255)solid++;else if(z[i+3]>0)partial++;
    }
    return {mismatch,solid,partial};
   });
   assert.equal(mark.mismatch,0);assert.ok(mark.solid>100&&mark.partial>100,JSON.stringify(mark));
   console.log('Independent RGB8 PackBits and sheet-alpha fixture:',mark);
 }
 await upload(f);
 await p.waitForFunction(()=>!document.querySelector('#pat-save').disabled);
 assert.deepEqual(await p.$eval('#pat-preview',e=>[e.width,e.height]),[stage,stage]);
 await p.$eval('#pat-scale',e=>{e.value='2';e.dispatchEvent(new Event('input'));});
 assert.deepEqual(await p.$eval('#pat-preview',e=>[e.width,e.height]),[1440,1440]);
 await p.$eval('#pat-scale',e=>{e.value='4';e.dispatchEvent(new Event('input'));});
 assert.ok(await p.$eval('#pat-save',e=>e.disabled));
 await p.$eval('#pat-scale',e=>{e.value='1';e.dispatchEvent(new Event('input'));});
 await p.click('#pat-save');await p.waitForFunction(()=>!document.querySelector('#pat-dialog').open);
 await p.click('#project-save');
 await p.waitForFunction(()=>/저장했어요|saved/i.test(document.querySelector('#project-status').textContent));
 const saved=JSON.parse(fs.readFileSync(path.join(c.store,'projects','pat-fixture.cutstudio.json')));
 assert.equal(saved.clips.length,1);assert.equal(saved.assets[0].width,stage);assert.equal(saved.assets[0].height,stage);
 await p.reload({waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
 await p.waitForFunction(()=>{const z=document.querySelector('#viewer-canvas').getContext('2d').getImageData(313,389,1,1).data;return z[0]===73&&z[1]===208&&z[3]===255;});
 const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
 await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
 await p.click('#export-frame-png');
 let file;for(let i=0;i<100&&!file;i++){file=fs.readdirSync(downloads).find(n=>n.endsWith('.png'));if(!file)await new Promise(r=>setTimeout(r,100));}
 assert.ok(file);
 const raw=execFileSync(ff,['-v','error','-i',path.join(downloads,file),'-pix_fmt','rgba','-frames:v','1','-f','rawvideo','-'],{maxBuffer:stage*stage*4+65536});
 assert.equal(raw.length,stage*stage*4);
 let errors=0;
 for(let y=0;y<stage;y++)for(let x=0;x<stage;x++){
  const i=4*(y*stage+x),e=sourceColor(x%size,y%size);
  if(e.some((v,j)=>raw[i+j]!==v))errors++;
 }
 assert.equal(errors,0);
 await p.select('#ui-language','en');await p.click('#pat-open');
 assert.match(await p.$eval('#pat-heading',n=>n.textContent),/Photoshop PAT pattern/);
 assert.deepEqual(c.errors,[]);
 console.log('PST-09 PASS: all 518400 downloaded RGBA pixels match original modulation coordinates over a 3×3 grid; native reopen, unsupported files, memory bounds and language tested.');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
