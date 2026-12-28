/* Native SRT serializer used by the browser and the local approved MCP export. */
(() => {
  'use strict';
  function stamp(n){
    const p=(x,w=2)=>String(x).padStart(w,'0'), ms=Math.max(0,Math.round(n*1000)), s=Math.floor(ms/1000);
    return p(Math.floor(s/3600))+':'+p(Math.floor(s/60)%60)+':'+p(s%60)+','+p(ms%1000,3);
  }
  function encode(p){
    const tracks=new Set(p.tracks.filter(t=>t.role==='caption').map(t=>t.id));
    const srt=p.clips.filter(c=>tracks.has(c.trackId)&&c.kind==='text'&&c.text?.trim())
      .sort((a,b)=>a.start-b.start).map((c,i)=>(i+1)+'\n'+stamp(c.start)+' --> '+stamp(c.start+c.duration)+'\n'+c.text.trim().replace(/\n[ \t]*\n+/g,'\n')).join('\n\n');
    return srt?srt+'\n':'';
  }
  function parseTime(s){
    const m=/^(\d{2}):([0-5]\d):([0-5]\d)[,.](\d{3})$/.exec(s);
    if(!m)return NaN;
    return +m[1]*3600 + +m[2]*60 + +m[3] + +m[4]/1000;
  }
  function parse(s,fps,{strict=false}={}){
    const data=s.replace(/^\uFEFF/,'').replace(/\r\n?/g,'\n').trim();
    const groups=data.split(/\n[ \t]*\n+/), rows=[];
    if(!data||groups.length>180)throw Error('INVALID_SRT');
    for(const b of groups){
      const ls=b.split('\n');
      if(/^\d+$/.test(ls[0]?.trim()))ls.shift();
      const timeLine=ls.shift()?.trim()||'';
      const timing=/^(\d{2}:[0-5]\d:[0-5]\d[,.]\d{3})[ \t]+-->[ \t]+(\d{2}:[0-5]\d:[0-5]\d[,.]\d{3})(?:[ \t]+.*)?$/.exec(timeLine);
      if(!timing)throw Error('INVALID_SRT');
      const a=parseTime(timing[1]),z=parseTime(timing[2]);
      const begin=Math.round(a*fps),end=Math.round(z*fps);
      const text=ls.join('\n').replace(/<\/?(?:i|b|u)>/gi,'').trim();
      if(!Number.isFinite(a)||!Number.isFinite(z)||a<0||z>1800||end<=begin||!text||text.length>240)throw Error('INVALID_SRT');
      if(strict&&(!/^\d{2}:[0-5]\d:[0-5]\d[,.]\d{3}[ \t]+-->[ \t]+\d{2}:[0-5]\d:[0-5]\d[,.]\d{3}$/.test(timeLine)||z<=a||text.split('\n').length>16||
          /[<>]/.test(text)||/[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(text.replace(/[\n\t]/g,''))))throw Error('INVALID_SRT');
      rows.push({start:begin/fps,duration:(end-begin)/fps,text,...(strict?{a,z,begin,end}:{})});
    }
    rows.sort((a,b)=>a.start-b.start);
    if(!strict)return rows;
    if(rows.some((row,i)=>i>0&&(rows[i-1].z>row.a||rows[i-1].end>row.begin)))throw Error('OVERLAPPING_SRT');
    return rows.map(({start,duration,text})=>({start,duration,text}));
  }
  // Explicit plain-text subset; unsupported cue layout/markup is refused,
  // never silently flattened. Milliseconds and frame arithmetic are bounded.
  function parsePlainTimed(s,format,fps){
    if(typeof s!=='string'||s.length>1048576||!['vtt','sbv'].includes(format)||![24,25,30,50,60].includes(fps))throw Error('INVALID_PLAIN_CAPTION');
    const data=s.replace(/^\uFEFF/,'').replace(/\r\n?/g,'\n').replace(/\n+$/,'');
    let body=data;
    if(format==='vtt'){
      if(!body.startsWith('WEBVTT\n\n'))throw Error('INVALID_PLAIN_CAPTION');
      body=body.slice(8);
    }
    if(!body)throw Error('INVALID_PLAIN_CAPTION');
    const groups=body.split(/\n[ \t]*\n+/),rows=[];
    if(groups.length>180)throw Error('INVALID_PLAIN_CAPTION');
    const ms=value=>{
      const match=(format==='vtt'?/^(?:(\d{2}):)?([0-5]\d):([0-5]\d)\.(\d{3})$/:/^(\d{1,2}):([0-5]\d):([0-5]\d)\.(\d{3})$/).exec(value);
      if(!match)throw Error('INVALID_PLAIN_CAPTION');
      return (Number(match[1]||0)*3600+Number(match[2])*60+Number(match[3]))*1000+Number(match[4]);
    };
    for(const group of groups){
      const ls=group.split('\n');
      if(format==='vtt'&&!ls[0].includes('-->')){
        // Cue identifiers have no native equivalent; accept only a simple
        // identifier, not NOTE/STYLE/REGION or arbitrary header metadata.
        if(!/^[A-Za-z0-9_-]{1,64}$/.test(ls[0])||/^(NOTE|STYLE|REGION)$/.test(ls[0]))throw Error('INVALID_PLAIN_CAPTION');
        ls.shift();
      }
      const timing=ls.shift()||'';
      const tokens=format==='vtt'?timing.split(/[ \t]+-->[ \t]+/):timing.split(',');
      if(tokens.length!==2)throw Error('INVALID_PLAIN_CAPTION');
      const a=ms(tokens[0]),z=ms(tokens[1]),begin=Math.round(a*fps/1000),end=Math.round(z*fps/1000);
      const cue=ls.join('\n'),text=cue.trim();
      if(z<=a||z>1800000||end<=begin||!text||text.length>240||ls.length>16||
         /[<>]/.test(text)||/&(?:#[xX]?[0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);/.test(text)||
         /[\p{Cc}\p{Cf}\p{Cs}\p{Zl}\p{Zp}]/u.test(cue.replace(/[\n\t]/g,'')))throw Error('INVALID_PLAIN_CAPTION');
      rows.push({a,z,begin,end,text});
    }
    rows.sort((a,b)=>a.begin-b.begin);
    if(rows.some((row,i)=>i>0&&(rows[i-1].z>row.a||rows[i-1].end>row.begin)))throw Error('OVERLAPPING_PLAIN_CAPTION');
    return rows.map(({begin,end,text})=>({start:begin/fps,duration:(end-begin)/fps,text}));
  }
  // Plain interchange intentionally supports only the native imported cue
  // layout. Explicit non-default appearance, unknown per-cue fields, muted
  // tracks, and lossy text/timing transformations all fail closed.
  function encodePlainTimed(p,format){
    const invalid=()=>{throw Error('INVALID_PLAIN_CAPTION');};
    if(!p||!['vtt','sbv'].includes(format)||![24,25,30,50,60].includes(p.fps)||
       !Number.isSafeInteger(p.height)||p.height<1||p.height>4320||
       !Array.isArray(p.tracks)||p.tracks.length>16||!Array.isArray(p.clips)||p.clips.length>180)invalid();
    const ids=new Set(),tracks=new Set();
    for(const t of p.tracks){
      if(!t||typeof t.id!=='string'||!t.id||ids.has(t.id))invalid();
      ids.add(t.id);
      if(t.role==='caption'){
        if(t.type!=='visual'||t.muted!==false)invalid();
        tracks.add(t.id);
      }
    }
    const defaults={sourceIn:0,x:.5,y:.83,endX:null,endY:null,scale:1,rotation:0,opacity:1,
      brightness:0,volume:1,cropLeft:0,cropRight:0,cropTop:0,cropBottom:0,
      maskShape:'none',maskX:.5,maskY:.5,maskWidth:.7,maskHeight:.7,
      contrast:1,saturation:1,fadeIn:0,fadeOut:0,audioFadeIn:0,audioFadeOut:0,
      fontFamily:'Apple SD Gothic Neo',textAlign:'center',lineSpacing:8,color:'#ffffff',
      blendMode:'normal',fontSize:Math.max(24,Math.round(p.height*.052))};
    const keys=new Set(['id','trackId','kind','start','duration','text',...Object.keys(defaults)]);
    const seen=new Set(),rows=[];
    const frame=n=>{
      if(typeof n!=='number'||!Number.isFinite(n))invalid();
      const scaled=n*p.fps,value=Math.round(scaled);
      if(!Number.isSafeInteger(value)||Math.abs(scaled-value)>1e-7)invalid();
      return value;
    };
    for(const c of p.clips){
      if(!c||!ids.has(c.trackId))invalid();
      if(!tracks.has(c.trackId))continue;
      if(c.kind!=='text'||typeof c.id!=='string'||!c.id||seen.has(c.id)||
         Object.keys(c).some(k=>!keys.has(k))||
         Object.keys(defaults).some(k=>Object.hasOwn(c,k)&&c[k]!==defaults[k])||
         c.y!==defaults.y||c.fontSize!==defaults.fontSize||c.color!==defaults.color||
         typeof c.text!=='string'||!c.text||c.text.includes('-->')||(format==='vtt'&&c.text.includes('&')))invalid();
      seen.add(c.id);
      const begin=frame(c.start),duration=frame(c.duration),end=begin+duration;
      if(begin<0||duration<=0||end>1800*p.fps)invalid();
      rows.push({begin,end,text:c.text});
    }
    if(!rows.length)return '';
    rows.sort((a,b)=>a.begin-b.begin);
    if(rows.some((r,i)=>i&&rows[i-1].end>r.begin))invalid();
    const timestamp=f=>{
      const m=Math.round(f*1000/p.fps),s=Math.floor(m/1000),pad=(n,w)=>String(n).padStart(w,'0');
      return pad(Math.floor(s/3600),format==='vtt'?2:1)+':'+pad(Math.floor(s/60)%60,2)+':'+pad(s%60,2)+'.'+pad(m%1000,3);
    };
    const out=(format==='vtt'?'WEBVTT\n\n':'')+rows.map(r=>timestamp(r.begin)+
      (format==='vtt'?' --> ':',')+timestamp(r.end)+'\n'+r.text).join('\n\n')+'\n';
    // The same strict import subset must reconstruct exact native frame
    // indices and text; do not silently trim/flatten malformed cue bodies.
    const parsed=parsePlainTimed(out,format,p.fps);
    if(parsed.length!==rows.length||parsed.some((r,i)=>r.start!==rows[i].begin/p.fps||
        r.duration!==(rows[i].end-rows[i].begin)/p.fps||r.text!==rows[i].text))invalid();
    return out;
  }
  const codec=Object.freeze({encode,parse,parsePlainTimed,encodePlainTimed});
  if(typeof module==='object'&&module.exports){
    module.exports=codec;
    if(require.main===module){
      const parseOnly=process.argv[2]==='--parse-srt';
      const chunks=[];
      let bytes=0;
      process.stdin.on('data',chunk=>{
        bytes+=chunk.length;
        if(bytes>(parseOnly?384:256)*1024)process.exit(1);
        chunks.push(chunk);
      });
      process.stdin.on('end',()=>{
        try{
          const p=JSON.parse(Buffer.concat(chunks).toString('utf8'));
          process.stdout.write(parseOnly?JSON.stringify(parse(p.srt,p.fps,{strict:true})):encode(p));
        }catch(e){process.exitCode=e.message==='OVERLAPPING_SRT'?2:1;}
      });
    }
  }else{
    globalThis.CutStudioSrt=codec;
  }
})();
