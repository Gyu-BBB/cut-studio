const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const {execFileSync} = require('node:child_process');
const {launch} = require('./test_audio_meter_browser.cjs');
const ff=process.env.FFMPEG||'ffmpeg', fp=process.env.FFPROBE||'ffprobe';
const colorKeys=['color_primaries','color_transfer','color_space','color_range','pix_fmt'];
const expectedColor=['bt709','bt709','bt709','tv','yuv420p'];
const FRAME=1280*720*3/2;
function run(cmd,args,maxBuffer=40*1024*1024){return execFileSync(cmd,args,{maxBuffer});}
function fixture(file,{fps=30,tone=250,untagged=false,rate=48000,start=0,aac=false,codedTags=true}={}){
  run(ff,['-hide_banner','-loglevel','error','-y','-f','lavfi','-i',
    `testsrc2=size=1280x720:rate=${fps}:duration=0.8`,
    '-f','lavfi','-i',`aevalsrc=0.1*sin(2*PI*${tone}*t)|0.13*sin(2*PI*${tone+83}*t):s=${rate}:d=0.8`,
    '-vf',`setsar=1/1,hue=h=${start}`,'-c:v','libx264','-threads','1','-preset','ultrafast','-qp','0',
    '-pix_fmt','yuv420p','-chroma_sample_location','left',
    ...(untagged?[]:['-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709','-color_range','tv',...(codedTags?['-x264-params','colorprim=bt709:transfer=bt709:colormatrix=bt709']:[])]),
    '-c:a',aac?'aac':'pcm_s24le','-channel_layout','stereo',...(untagged?[]:['-movflags','+write_colr']),file]);
}
function video(file){return run(ff,['-v','error','-threads','1','-i',file,'-an','-pix_fmt','yuv420p','-f','rawvideo','-']);}
function audio(file){return run(ff,['-v','error','-i',file,'-vn','-c:a','pcm_s24le','-f','s24le','-']);}
function probe(file,args){return JSON.parse(run(fp,['-v','error',...args,'-of','json',file]));}
const equalBytes=(a,b,label)=>assert.ok(a.equals(b),label);
(async()=>{
  const c=await launch({isolatedServerTemp:true}), p=c.page;
  try {
    const projectPost=async(endpoint,body)=>{
      const r=await fetch(c.info+endpoint,{method:'POST',headers:{'Content-Type':'application/json','X-Cut-Studio':'local'},body:JSON.stringify(body)});
      return {status:r.status,data:await r.json()};
    };
    const upload=async(name,options)=>{
      const file=path.join(c.store,name);fixture(file,options);
      const sourceBytes=fs.readFileSync(file);
      const r=p.waitForResponse(r=>r.request().method()==='POST'&&new URL(r.url()).pathname==='/api/assets');
      await (await p.$('#media-input')).uploadFile(file);
      const response=await r;
      assert.equal(response.status(),201,await exportStatus());
      const media=path.join(c.store,'media');
      const id=fs.readdirSync(media).filter(n=>n.endsWith('.json')).map(n=>JSON.parse(fs.readFileSync(path.join(media,n)))).find(a=>a.name===name)?.id;
      assert.ok(id, name);
      return {id,file,sourceBytes};
    };
    const saved=async(body)=>{
      const r=await projectPost('api/save',body);
      assert.equal(r.status,200,JSON.stringify(r));
      return r.data.project;
    };
    const exportStatus=async()=>p.$eval('#project-status',e=>e.textContent);
    await p.goto(c.info,{waitUntil:'networkidle0'});await p.waitForSelector('#media-input');
    const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
    await (await p.createCDPSession()).send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
    for(const fps of [30,25]){
      const a=await upload('A'+fps+'.mov',{fps}), b=await upload('B'+fps+'.mov',{fps,tone:368,start:91,aac:fps===25});
      const pieces=[[a,2,6],[b,4,5]], samples=48000/fps*6;
      const project={version:1,id:'rec709-'+fps,name:'Rec.709 cuts '+fps,width:1280,height:720,fps,
        assets:[a,b].map(({id})=>({id})),tracks:[{id:'v1',type:'visual',name:'Video',muted:false}],
        clips:pieces.map(([asset,offset,length],i)=>({id:'c'+i,kind:'video',trackId:'v1',assetId:asset.id,
          start:i?6/fps:0,sourceIn:offset/fps,duration:length/fps}))};
      const canonical=await saved(project);
      await p.click('#project-open');await p.waitForFunction(n=>[...document.querySelectorAll('#project-list button')].some(e=>e.textContent.includes(n)),{},project.name);
      await p.$$eval('#project-list button',(es,n)=>es.find(e=>e.textContent.includes(n)).click(),project.name);
      await p.waitForFunction(n=>document.querySelector('#project-name').value===n,{},project.name);
      assert.equal(await p.$$eval('.tl-clip[data-kind=video]',es=>es.length),2);
      await p.click('#export-format-open');await p.click('#export-rec709-cuts');
      await p.waitForFunction(()=>!document.querySelector('#export-link').hidden ||
        document.querySelector('#project-status').dataset.state==='error',{timeout:35000});
      assert.equal(await p.$eval('#export-link',e=>e.hidden),false,await exportStatus());
      const name=await p.$eval('#export-link',e=>e.download);
      assert.match(name,/Rec.709 cuts.*\.mov$/);
      const output=path.join(c.store,'exports',name);
      await p.click('#export-link');
      const downloaded=path.join(downloads,name);
      for(let i=0;i<100&&!fs.existsSync(downloaded);++i)await new Promise(r=>setTimeout(r,60));
      equalBytes(fs.readFileSync(downloaded),fs.readFileSync(output),'Chrome downloaded the exact published file');
      const [v,audioStream]=probe(output,['-show_streams']).streams;
      assert.deepEqual(colorKeys.map(k=>v[k]),expectedColor);
      assert.deepEqual([v.avg_frame_rate,v.nb_frames,audioStream.sample_rate,audioStream.channels,audioStream.codec_name],
        [fps+'/1','11','48000',2,'pcm_s24le']);
      const frames=probe(output,['-select_streams','v:0','-show_frames','-show_entries',
        'frame=best_effort_timestamp,color_primaries,color_transfer,color_space,color_range,pix_fmt']).frames;
      assert.deepEqual(frames.map(f=>f.best_effort_timestamp),Array.from({length:11},(_,i)=>i*30000/fps));
      assert.ok(frames.every(f=>colorKeys.every((k,i)=>f[k]===expectedColor[i])));
      const exactVideo=Buffer.concat(pieces.map(([obj,st,n])=>video(obj.file).subarray(st*FRAME,(st+n)*FRAME)));
      const exactAudio=Buffer.concat(pieces.map(([obj,st,n])=>audio(obj.file).subarray(st*48000/fps*6,(st+n)*48000/fps*6)));
      assert.equal(exactAudio.length,11*samples);
      equalBytes(video(output),exactVideo,'every YUV byte agrees with independently cut source frames');
      equalBytes(audio(output),exactAudio,'stereo PCM samples agree across hard cut');
      for(const item of [a,b]){
        const asset=JSON.parse(fs.readFileSync(path.join(c.store,'media',item.id+'.json')));
        equalBytes(fs.readFileSync(path.join(c.store,'media',asset.filename)),item.sourceBytes,'original media unchanged');
      }
      await p.keyboard.press('Escape');
      await p.click('#project-export');
      await p.waitForFunction(()=>!document.querySelector('#export-link').hidden,{timeout:30000});
      const baseline=path.join(c.store,'exports',await p.$eval('#export-link',e=>e.download));
      assert.match(baseline,/\.mp4$/);
      const baseStreams=probe(baseline,['-show_streams']).streams;
      assert.equal(Number(baseStreams[0].nb_frames),11);
      assert.equal(baseStreams[1].channels,2);
      const rejection=async(mutate,endpoint='api/render',asyncFailure=false)=>{
        const body=structuredClone(canonical);body.exportFormat='rec709HardCuts';mutate(body);
        const before=fs.readdirSync(path.join(c.store,'exports')).sort();
        const resp=await projectPost(endpoint,body);
        assert.equal(resp.status,asyncFailure?202:400,JSON.stringify(resp));
        if(asyncFailure){
          let info;
          for(let i=0;i<50;++i){
            info=await fetch(c.info+'api/render/'+resp.data.id).then(r=>r.json());
            if(!['queued','rendering'].includes(info.state))break;
            await new Promise(r=>setTimeout(r,80));
          }
          assert.equal(info.state,'failed',JSON.stringify(info));assert.match(info.error,/규격을 확인/);
        }
        assert.deepEqual(fs.readdirSync(path.join(c.store,'exports')).sort(),before);
      };
      if(fps===30){
        await rejection(x=>x.clips[1].start+=1/fps);
        await rejection(x=>x.clips[1].brightness=.1);
        await rejection(x=>x.tracks[0].audioGainDb=-2);
        await rejection(x=>x.outputFps=25);
        await rejection(()=>{},'api/render-range');
        const unknown=await upload('unknown.mov',{untagged:true});
        const unknownSPS=await upload('unspecified-sps.mov',{codedTags:false});
        const mismatch=await upload('mismatch.mov',{fps:25});
        const badAudio=await upload('wrong-audio.mov',{rate:44100});
        for(const media of [unknown,unknownSPS,mismatch,badAudio]){
          await rejection(x=>{x.assets.push({id:media.id});x.clips[1].assetId=media.id;},'api/render',true);
        }
      }
      await p.keyboard.press('Escape');
      console.log(`Rec.709 ${fps}fps: ${exactVideo.length} YUV, ${exactAudio.length} PCM bytes and 11 timestamps exact; original unchanged`);
    }
    assert.deepEqual(c.errors,[]);
  } finally {await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
