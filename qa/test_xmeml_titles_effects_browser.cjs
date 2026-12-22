const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const {launch}=require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg';
const sleep=n=>new Promise(r=>setTimeout(r,n));
(async()=>{
 const c=await launch(),p=c.page,dialogTexts=[],downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
 try{
  p.on('dialog',d=>dialogTexts.push(d.message()));
  const s=await p.createCDPSession();await s.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  const wav=path.join(c.store,'exchange-tone.wav');
  execFileSync(ff,['-v','error','-f','lavfi','-i','sine=frequency=480:sample_rate=48000','-t','0.3',wav]);
  await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('.tl-clip');
  await p.click('#project-new');await p.select('#new-project-form [name=profile]','1280x720');await p.click('#new-project-form button[type=submit]');
  await (await p.$('#media-input')).uploadFile(wav);await p.waitForSelector('.asset-card');
  await p.click('#project-save');await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('저장했어요'));
  const sourceId=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
  const sourceFile=path.join(c.store,'projects',sourceId+'.cutstudio.json'),sourceBefore=fs.readFileSync(sourceFile);
  const ptag=(name,value)=>'<parameter><parameterid>'+name+'</parameterid><value>'+value+'</value></parameter>';
  const e=(id,type,lane,inner)=>'<effect><effectid>'+id+'</effectid><effecttype>'+type+'</effecttype><mediatype>'+lane+'</mediatype>'+inner+'</effect>';
  const title=e('Text','generator','video',ptag('str','한글 &amp; XML&#13;Title')+ptag('fontname','Georgia')+
   ptag('fontsize','52')+ptag('fontalign','3')+ptag('fontstyle','2')+
   ptag('fontcolor','<red>34</red><green>102</green><blue>238</blue><alpha>255</alpha>')+
   ptag('origin','<horiz>0</horiz><vert>0.2</vert>'));
  const gain=e('audiolevels','audiolevels','audio',ptag('level','0.42'));
  const timeline=(start,end)=>'<start>'+start+'</start><end>'+end+'</end><in>0</in><out>'+(end-start)+'</out>';
  const bad=e('private-shape','generator','video',ptag('str','omit'));
  const xml='<?xml version="1.0"?><!DOCTYPE xmeml><xmeml version="5"><sequence><name>Fixture roundtrip</name>'+
    '<rate><timebase>30</timebase><ntsc>FALSE</ntsc></rate><media><video>'+
    '<format><samplecharacteristics><width>1280</width><height>720</height></samplecharacteristics></format>'+
    '<track><generatoritem>'+timeline(1,6)+title+'</generatoritem><generatoritem>'+timeline(6,8)+bad+'</generatoritem></track></video>'+
    '<audio><track><clipitem>'+timeline(0,8)+'<file><name>exchange-tone.wav</name><pathurl>file:///different/Mac/exchange-tone.wav</pathurl></file><filter>'+gain+'</filter></clipitem></track></audio>'+
    '</media></sequence></xmeml>';
  const input=path.join(c.store,'authoring-fixture.xml');fs.writeFileSync(input,xml);
  const pick=async f=>{await (await p.$('#exchange-menu > input[accept=".xml,text/xml,application/xml"]')).uploadFile(f);};
  const saved=async(id)=>{
   await p.waitForFunction(id=>localStorage.getItem('cutStudioLast')!==id,{},id);
   const next=await p.evaluate(()=>localStorage.getItem('cutStudioLast'));
   assert.notEqual(next,id);
   return JSON.parse(fs.readFileSync(path.join(c.store,'projects',next+'.cutstudio.json')));
  };
  const confirmImported=()=>p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('지원하는 제목·마커를 새 프로젝트'));
  await pick(input);await confirmImported();
  const first=await saved(sourceId);
  const check=doc=>{
   assert.equal(doc.clips.length,2);const title=doc.clips.find(x=>x.kind==='text'),audio=doc.clips.find(x=>x.kind==='audio');
   assert.deepEqual([title.text,title.fontFamily,title.fontSize,title.color,title.textAlign],['한글 & XML\nTitle','Georgia',52,'#2266ee','right']);
   assert.deepEqual([title.start,title.duration,audio.start,audio.duration,audio.volume],[1/30,5/30,0,8/30,0.42]);
  };
  check(first);assert.ok(fs.readFileSync(sourceFile).equals(sourceBefore));
  assert.ok(dialogTexts.some(text=>/제목 글꼴 스타일/.test(text)&&/추가 스타일/.test(text)&&/미지원 제목 생성기/.test(text)),JSON.stringify(dialogTexts));
  await p.click('#exchange-menu summary');
  await p.$$eval('#exchange-menu button',a=>a.find(b=>b.textContent==='컷·제목·마커 XML 내보내기').click());
  for(let i=0;i<100&&!fs.readdirSync(downloads).some(f=>f.endsWith('.xml'));i++)await sleep(40);
  const output=path.join(downloads,fs.readdirSync(downloads).find(f=>f.endsWith('.xml'))||'error.txt');
  const encoded=fs.readFileSync(output,'utf8');
  assert.match(encoded,/<generatoritem\b/);assert.match(encoded,/<effectid>audiolevels<\/effectid>/);assert.match(encoded,/<value>0.42<\/value>/);
  const rendered=await p.evaluate(xml=>{
   const d=new DOMParser().parseFromString(xml,'text/xml');return [d.querySelector('parsererror')?.textContent??'',d.querySelector('generatoritem effect parameter value')?.textContent];
  },encoded);
  assert.deepEqual(rendered,['','한글 & XML\nTitle']);
  await pick(output);await confirmImported();check(await saved(first.id));
  assert.ok(fs.readFileSync(sourceFile).equals(sourceBefore));
  await p.select('#ui-language','en');
  assert.equal(await p.$$eval('#exchange-menu button',a=>a.some(b=>b.textContent==='Export cuts, titles and markers XML')),true);
  assert.deepEqual(c.errors,[]);
  console.log('XCH-05 Chrome: static Text and Audio Levels import/export/import, exact safe fields, omission warnings, unchanged source');
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1});
