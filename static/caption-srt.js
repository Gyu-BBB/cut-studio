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
  const codec=Object.freeze({encode,parse,parsePlainTimed});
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
