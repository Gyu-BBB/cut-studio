'use strict';
// Read existing local evidence; this module never starts a benchmark or decodes video.
const assert=require('node:assert/strict'),fs=require('node:fs');
const {execFileSync}=require('node:child_process');

function report(text){
 if(Buffer.byteLength(text)>1024**2)throw Error('Benchmark log exceeds 1 MiB.');
 const rows=text.split(/\r?\n/).filter(x=>x.startsWith('{')).map(x=>JSON.parse(x));
 const one=phase=>{
  const found=rows.filter(r=>r.phase===phase);
  if(found.length>1)throw Error('Expected exactly one '+phase+' record.');
  return found[0];
 };
 const deferred=one('full_deferred');
 if(deferred)return {scope:'50-source full 4K',status:'deferred',stage:deferred.stage,
  reasons:deferred.reasonCodes,retryScheduled:false};
 const ready=one('full_ready');
 const start=one('start'), placed=one('layout_and_save'), render=one('long_render'),
  verify=one('long_verify'), ticks=one('full_timestamps'), result=one('result'), complete=one('qa03_complete');
 if(!start&&!render&&ready?.checkOnly===true)return {scope:'preflight only',status:'ready-observed',fullAccepted:false};
 const full=render?.seconds===600, seconds=full?600:120, expectedFrames=30*seconds, segments=seconds/12;
 if(!(start&&placed&&render&&verify&&result&&complete))return {scope:'captured log',status:'incomplete',fullAccepted:false};
 const integer=(value,min=0)=>Number.isSafeInteger(value)&&value>=min;
 const is=(r,fields)=>Object.entries(fields).every(([k,v])=>r[k]===v);
 if(!is(start,{count:50,duration:600})||!is(placed,{clipCount:50,duration:600})
  ||!is(render,{seconds,skippedFrames:full?0:8280,encoderPath:'videotoolbox-nosw',encoderCodec:'hevc_videotoolbox',renderFormat:'hevc'})
  ||!is(verify,{seconds,frames:expectedFrames,cutBoundaries:segments-1,audioWindows:3*segments})
  ||!integer(verify.audioSamples,seconds*48000-1024)||verify.audioSamples>seconds*48000+1024
  ||!Array.isArray(verify.signals)||verify.signals.length!==segments
  ||verify.signals.some((s,i)=>s!==(full?250:490)+i*10)
  ||!is(result,{observedBrowserErrors:0,observedHttpApiErrors:0})
  ||!is(complete,{full,seconds,sources:50})
  ||!(integer(render.bytes,1000)&&integer(render.wallMs,1)&&integer(verify.videoDecodeMs,1)
       &&integer(verify.audioDecodeMs,1)&&integer(result.sampleCount,1))
  ||(full&&!(ready?.checkOnly===false&&ready.observations?.length===3
             &&ticks&&is(ticks,{exactVideoPresentationTicks:18000,fps:30}))))
  return {scope:full?'50-source full 4K':'50-source range 4K',status:'inconsistent',fullAccepted:false};
 const indexes=[start,placed,render,verify,result,complete].map(row=>rows.indexOf(row));
 if(indexes.some((v,i)=>i>0&&v<=indexes[i-1])
  ||full&&!(rows.indexOf(ticks)>rows.indexOf(render)&&rows.indexOf(ticks)<rows.indexOf(verify)))
  return {scope:'captured log',status:'out-of-order',fullAccepted:false};
 return {scope:full?'50-source full 4K':'50-source range 4K',status:'verified',fullAccepted:full,
  sources:start.count,seconds,frames:verify.frames,cutBoundaries:verify.cutBoundaries,audioWindows:verify.audioWindows,
  audioSamples:verify.audioSamples,encoder:render.encoderPath,renderMs:render.wallMs,bytes:render.bytes,
  videoDecodeMs:verify.videoDecodeMs,audioDecodeMs:verify.audioDecodeMs,peakTreeRssMiB:result.peakProcessTreeRssMiB,
  minSystemFreePercent:result.minSystemFreePercent};
}

function inspectPrior120(file,probe='/opt/homebrew/bin/ffprobe'){
 const info=fs.lstatSync(file);
 if(info.isSymbolicLink()||!info.isFile()||info.size>256*1024**2)throw Error('Expected a bounded local artifact file.');
 const inspect=(args)=>JSON.parse(execFileSync(probe,['-v','error','-protocol_whitelist','file','-f','mov',
  '-enable_drefs','0','-use_absolute_path','0',...args,'-of','json',file],
  {timeout:10000,maxBuffer:1024*1024,encoding:'utf8'}));
 const streams=inspect(['-show_entries','stream=codec_type,codec_name,width,height,time_base,avg_frame_rate,nb_frames,duration,sample_rate']).streams;
 const [v,a]=streams;
 assert.equal(streams.length,2);
 assert.deepEqual([v.codec_type,v.codec_name,v.width,v.height,v.avg_frame_rate,+v.nb_frames,+v.duration],
  ['video','hevc',3840,2160,'30/1',3600,120]);
 assert.deepEqual([a.codec_type,a.codec_name,+a.duration,+a.sample_rate],['audio','aac',120,48000]);
 const [num,den]=v.time_base.split('/').map(Number),tick=den/num/30;
 const packets=inspect(['-select_streams','v:0','-read_intervals','%+#3601','-show_entries','packet=pts,duration']).packets;
 assert.equal(packets.length,3600);
 assert.ok(Number.isSafeInteger(tick)&&tick>0);
 const seen=new Set();
 for(const p of packets){
  const i=+p.pts/tick;
  assert.ok(Number.isInteger(i)&&i>=0&&i<3600&&!seen.has(i)&&+p.duration===tick);
  seen.add(i);
 }
 return {scope:'preserved 120-second range artifact',status:'metadata-verified',fullAccepted:false,
  width:v.width,height:v.height,seconds:120,fps:30,frames:3600,exactVideoPresentationTicks:seen.size,videoCodec:v.codec_name,
  audioCodec:a.codec_name,audioRate:+a.sample_rate,bytes:info.size,decodedNow:false,
  renderDurationKnownFromArtifact:false,encoderBackendKnownFromArtifact:false};
}
if(require.main===module){
 const [mode,file,...extra]=process.argv.slice(2);
 if(!file||extra.length||!['--log','--prior-120'].includes(mode))throw Error('Usage: node qa/report_media_volume.cjs [--log LOG | --prior-120 FILE]');
 if(mode==='--log'){
  const info=fs.lstatSync(file);
  if(!info.isFile()||info.isSymbolicLink()||info.size>1024**2)throw Error('Expected an ordinary local log under 1 MiB.');
 }
 console.log(JSON.stringify(mode==='--log'?report(fs.readFileSync(file,'utf8')):inspectPrior120(file)));
}
module.exports={report};
