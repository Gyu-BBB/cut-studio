// Scrub audition: two frames of the original sound at the playhead while the timeline is
// stopped. Sound comes from exact PCM chunks (audio_scrub.py), so a jump never lets old
// samples through: every snippet is cut when the next one starts and has a fixed end.
(() => {
  'use strict';
  const PART=4,RATE=48000,KEEP=16,VOICES=4,FADE=.003;
  const clamp=(n,a,b)=>Math.min(b,Math.max(a,n));
  // What can be heard at `time`: muted, unsoloed, detached, silent and frozen clips cannot.
  function voices(project,time,assetOf,sourceTime){
    const solo=project.tracks.some(t=>t.role!=='caption'&&!t.muted&&t.audioSolo===true),out=[];
    for(const clip of project.clips){
      if(!['audio','video'].includes(clip.kind)||clip.audioDetached||clip.freezeAt!=null||!(clip.volume>0)||time<clip.start-1e-6||time>=clip.start+clip.duration-1e-6)continue;
      const track=project.tracks.find(t=>t.id===clip.trackId),asset=assetOf(clip);
      if(!track||track.muted||solo&&track.audioSolo!==true||!(asset?.hasAudio??false))continue;
      out.push({asset:asset.id,at:sourceTime(clip,time),gain:clamp(clip.volume*10**((track.audioGainDb||0)/20),0,4)});
    }
    return out.slice(0,VOICES);
  }
  // Two frames: long enough to recognise, and nothing further than one frame away is heard.
  const lengthFor=fps=>clamp(2/fps,.016,.2);
  const locate=at=>{const part=Math.floor(Math.max(0,at)/PART+1e-9);return {part,offset:Math.max(0,at-part*PART)};};
  // Interleaved 16-bit stereo to two float channels.
  function channels(pcm){
    const left=new Float32Array(pcm.length>>1),right=new Float32Array(left.length);
    for(let i=0;i<left.length;i++){left[i]=pcm[i*2]/32768;right[i]=pcm[i*2+1]/32768;}
    return [left,right];
  }
  const api=Object.freeze({PART,RATE,voices,lengthFor,locate,channels});
  if(typeof module==='object'&&module.exports){module.exports=api;return;}
  const F=window.CutStudioFeatures,STORE='cutStudioAudioScrub';
  F.register('audio-scrub',host=>{
    const {button}=F.ui,text=host.text,chunks=new Map(),playing=new Set();
    let on=false,token=0,ignore=0,last=null,touched=-1e9,loading=0,waiting=null,failed=false;
    try{on=localStorage.getItem(STORE)==='1';}catch{}
    function silence(){
      token++;waiting=null;
      const ctx=host.audioContext;
      for(const {source,gain} of playing){
        try{gain.gain.cancelScheduledValues(ctx.currentTime);gain.gain.setTargetAtTime(0,ctx.currentTime,FADE/3);source.stop(ctx.currentTime+FADE*2);}catch{}
      }
      playing.clear();
    }
    async function load(key,asset,part){
      loading++;
      try{
        const response=await fetch(`/api/x/audio-scrub/${encodeURIComponent(asset)}?part=${part}`,{headers:{'X-Cut-Studio':'local'}});
        if(!response.ok)throw Error((await response.json().catch(()=>({}))).error||'');
        const [left,right]=channels(new Int16Array(await response.arrayBuffer())),buffer=host.audioContext.createBuffer(2,left.length,RATE);
        buffer.copyToChannel(left,0);buffer.copyToChannel(right,1);chunks.set(key,buffer);
        while(chunks.size>KEEP)chunks.delete(chunks.keys().next().value);
      }catch{
        chunks.set(key,null);
        if(!failed){failed=true;host.notify(text('일부 소스의 스크럽 소리를 준비하지 못했어요.','Scrub sound could not be prepared for some sources.'),true);}
      }finally{
        loading--;
        // Only the newest position is played; anything the playhead has left is dropped.
        if(waiting&&waiting.token===token){const {rows,fps,token:mine}=waiting;waiting=null;sound(rows,fps,mine);}
      }
    }
    function sound(rows,fps,mine){
      const ctx=host.audioContext,length=lengthFor(fps),missing=[];
      const ready=rows.map(row=>{
        const {part,offset}=locate(row.at),key=row.asset+':'+part;
        if(!chunks.has(key))missing.push([key,row.asset,part]);
        return {row,offset,buffer:chunks.get(key)};
      });
      if(missing.length){
        waiting={rows,fps,token:mine};
        if(loading<2)void load(...missing[0]);
        return;
      }
      for(const {row,offset,buffer} of ready){
        if(!buffer)continue;
        const source=ctx.createBufferSource(),gain=ctx.createGain(),at=ctx.currentTime+.002,item={source,gain};
        source.buffer=buffer;gain.gain.setValueAtTime(row.gain,at);gain.gain.setValueAtTime(row.gain,at+length-FADE);gain.gain.linearRampToValueAtTime(0,at+length);
        source.connect(gain);gain.connect(ctx.destination);source.onended=()=>{playing.delete(item);gain.disconnect();};
        source.start(at,offset,length);playing.add(item);
      }
    }
    function audition(rows,fps){
      silence();
      if(!on||!rows.length||host.playing)return;
      host.ensureAudio();
      const ctx=host.audioContext,mine=token;
      if(!ctx)return;
      if(ctx.state==='running')sound(rows,fps,mine);
      // A context that is still waking up must not play this position later.
      else void ctx.resume().then(()=>{if(mine===token&&ctx.state==='running')sound(rows,fps,mine);},()=>{});
    }
    // Used by the source monitor for its own position.
    window.CutStudioAudioScrub=Object.freeze({source(asset,at){
      if(on&&asset?.hasAudio&&at<asset.duration)audition([{asset:asset.id,at,gain:1}],host.project.fps);else silence();
    }});
    const touch=()=>{touched=performance.now();};
    for(const type of ['pointerdown','pointerup','keydown','wheel','input'])window.addEventListener(type,touch,{capture:true,passive:true});
    window.addEventListener('pointermove',ev=>{if(ev.buttons)touch();},{capture:true,passive:true});
    F.on('transport',({playing:runs})=>{silence();ignore=runs?0:1;});
    F.on('time',({time,playing:runs})=>{
      const before=last;last=time;
      if(runs)return;
      // The first position after a stop is where playback ended, not a scrub.
      if(ignore){ignore=0;return;}
      if(!on||before!==null&&Math.abs(before-time)<1e-6||performance.now()-touched>500)return;
      const project=host.project;
      audition(voices(project,time,host.sourceOf,(clip,t)=>host.mediaTime(host.sourceOf(clip),clip,t)),project.fps);
    });
    F.on('loading',()=>{silence();chunks.clear();last=null;failed=false;});
    document.addEventListener('visibilitychange',()=>{if(document.hidden)silence();});
    const toggle=button('',()=>set(!on));toggle.id='audio-scrub';
    document.getElementById('monitor-bar').append(toggle);
    function set(next){
      on=next;silence();try{localStorage.setItem(STORE,on?'1':'0');}catch{}
      if(on)host.ensureAudio();
      relabel();
    }
    function relabel(){
      toggle.textContent=on?text('스크럽 소리 켬','Scrub sound on'):text('스크럽 소리 끔','Scrub sound off');toggle.setAttribute('aria-pressed',String(on));
      toggle.title=text('재생 위치를 옮길 때 그 프레임의 소리를 짧게 들려줘요. 음소거한 트랙은 들리지 않아요.','Plays the sound of the frame briefly while you move the playhead. Muted tracks stay silent.');
    }
    F.ui.onLanguage(relabel);relabel();
    F.command({id:'audio-scrub.toggle',ko:'스크럽 소리 켜기 / 끄기',en:'Turn scrub sound on or off',group:'audio',keywords:'scrubbing 스크러빙 오디오',run:()=>set(!on)});
  });
})();
