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
  const codec=Object.freeze({encode});
  if(typeof module==='object'&&module.exports){
    module.exports=codec;
    if(require.main===module){
      const chunks=[];
      let bytes=0;
      process.stdin.on('data',chunk=>{
        bytes+=chunk.length;
        if(bytes>256*1024)process.exit(1);
        chunks.push(chunk);
      });
      process.stdin.on('end',()=>{
        try{process.stdout.write(encode(JSON.parse(Buffer.concat(chunks).toString('utf8'))));}
        catch{process.exitCode=1;}
      });
    }
  }else{
    globalThis.CutStudioSrt=codec;
  }
})();
