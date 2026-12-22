const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',sleep=ms=>new Promise(r=>setTimeout(r,ms));
(async()=>{
 assert.equal(process.env.CUT_STUDIO_QA_LOOPBACK_ONLY,'1');
 const c=await launch(),p=c.page;
 try{
  const post=(url,data,file)=>fetch(c.info+url,{method:'POST',headers:{'X-Cut-Studio':'local',
    'Content-Type':file?'application/octet-stream':'application/json',...(file?{'X-Filename':file}:{})},body:file?data:JSON.stringify(data)});
  const spec=[['Source-A.mp4','red',330,530,6,9,15,.5],['Source-B.mp4','blue',210,710,27,15,18,.75]];
  const assets=[],clips=[];
  for(const [i,[name,color,early,late,start,src,dur,gain]] of spec.entries()){
   const f=path.join(c.store,name),formula=`0.20*sin(2*PI*if(lt(t\\,${src/30})\\,${early}\\,${late})*t)`;
   cp.execFileSync(ff,['-v','error','-f','lavfi','-i',`color=${color}:s=1280x720:r=30:d=1.6`,
    '-f','lavfi','-i',`aevalsrc=${formula}:s=48000:d=1.6`,'-c:v','libx264','-preset','ultrafast','-threads','1','-pix_fmt','yuv420p','-c:a','aac',f]);
   const up=await post('api/assets',fs.readFileSync(f),name);assert.ok(up.ok,await up.clone().text());
   const {asset}=await up.json();assets.push(asset);
   const base={assetId:asset.id,start:start/30,sourceIn:src/30,duration:dur/30};
   clips.push({...base,id:'v'+i,trackId:'picture',kind:'video',audioDetached:true,avPeerId:'a'+i},
      {...base,id:'a'+i,trackId:'sound',kind:'audio',audioFromVideo:true,avOriginId:'v'+i,avPeerId:'v'+i,volume:gain});
  }
  const id='linked-xml-source';
  const saved=await post('api/save',{version:1,id,name:id,width:1280,height:720,fps:30,assets,clips,
    tracks:[{id:'picture',name:'Picture',type:'visual'},{id:'sound',name:'Editable Sound',type:'audio'}]});
  assert.ok(saved.ok,await saved.clone().text());
  const doc=(await saved.json()).project;
  const savedPath=path.join(c.store,'projects',id+'.cutstudio.json'), before=fs.readFileSync(savedPath);
  const defaultExport=await post('api/exchange/export',doc);assert.equal(defaultExport.status,400);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  async function open(to){
   await p.evaluate(id=>localStorage.setItem('cutStudioLast',id),to);
   await p.reload({waitUntil:'networkidle0'});
   await p.waitForFunction(n=>localStorage.getItem('cutStudioLast')===n&&document.querySelectorAll('.tl-clip[data-av-linked=true]').length===4,{},to);
  }
  await open(id);
  const download=fs.mkdtempSync(path.join(c.store,'xmeml-'));
  await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:download});
  await p.click('#exchange-menu summary');
  const xmlReply=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/exchange/export-linked');
  await p.click('#xml-editable-audio-export');
  const exported=await xmlReply;if(!exported.ok())throw Error(await exported.text());
  let file;
  for(let i=0;i<150&&!file;i++){
   const n=fs.readdirSync(download).find(x=>x.endsWith('.xml'));
   if(n)file=path.join(download,n);else await sleep(50);
  }
  assert.ok(file);
  const xml=fs.readFileSync(file,'utf8');
  const raw=JSON.parse(cp.execFileSync('python3',['-B','-c',
    'import xml.etree.ElementTree as E,json,sys; d=E.parse(sys.argv[1]).getroot(); print(json.dumps([[c.get("id"),[int(c.findtext(q)) for q in ("start","end","in","out")],[l.findtext("linkclipref") for l in c.findall("link")]] for c in d.iter("clipitem")]))',file],{encoding:'utf8'}));
  for(const [i,[, , , ,start,src,dur]] of spec.entries()){
   for(const kind of ['v','a']){
    const found=raw.find(r=>r[0]==='cut-'+kind+i);
    assert.deepEqual(found.slice(1),[[start,start+dur,src,src+dur],['cut-v'+i,'cut-a'+i]]);
   }
  }
  const missing=xml.replace(/(<sourcetrack>\s*<mediatype>audio<\/mediatype>\s*<trackindex>)1/, (_,prefix)=>prefix+'2');
  assert.notEqual(missing,xml);
  const denied=await post('api/exchange/import',{xml:missing,preserveLinkedAudio:true,assetIds:assets.map(x=>x.id)});
  assert.equal(denied.status,400);
  const pending=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/save'&&r.ok());
  await (await p.$('#xml-editable-audio-file')).uploadFile(file);
  const next=(await (await pending).json()).project;
  assert.notEqual(next.id,id);
  for(const [i,[, , , ,start,src,dur,gain]] of spec.entries()){
   const v=next.clips.find(x=>x.kind==='video'&&x.assetId===assets[i].id);
   const a=next.clips.find(x=>x.kind==='audio'&&x.assetId===assets[i].id);
   assert.deepEqual([a.start,a.duration,a.sourceIn,a.volume],[start/30,dur/30,src/30,gain]);
   assert.deepEqual([v.audioDetached,v.avPeerId,a.avOriginId,a.avPeerId,a.audioFromVideo],[true,a.id,v.id,v.id,true]);
  }
  assert.deepEqual(fs.readFileSync(savedPath),before);await open(next.id);
  await p.click('#project-export');
  await p.waitForFunction(()=>!document.querySelector('#export-link').hidden,{timeout:35000});
  const rendered=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
  const audio=cp.execFileSync(ff,['-v','error','-i',rendered,'-vn','-af','pan=mono|c0=FL','-ar','48000','-f','f32le','-']);
  const amp=(at,hz)=>{
   const base=Math.round(at*48000),n=4800;let s=0,c=0;
   for(let j=0;j<n;j++){const x=audio.readFloatLE(4*(base+j)),theta=2*Math.PI*hz*j/48000;s+=x*Math.sin(theta);c+=x*Math.cos(theta);}
   return 2*Math.hypot(s,c)/n;
  };
  const samples=[amp(.35,530),amp(1.1,710),amp(.02,530),amp(.72,530),amp(.35,330),amp(1.1,210)];
  assert.ok(samples[0]>.070&&samples[0]<.076&&samples[1]>.106&&samples[1]<.115&&samples.slice(2).every(v=>v<.002),JSON.stringify(samples));
  assert.deepEqual(c.errors,[]);
  console.log('Editable xmeml A/V: two exact reciprocal links, non-default source/record frames, native audio amplitude and silence at expected output windows',samples);
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
