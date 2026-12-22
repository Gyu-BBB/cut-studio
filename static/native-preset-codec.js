/* One native visual preset export serialization for the browser and MCP. */
(() => {
  'use strict';
  const serialize=preset=>JSON.stringify(preset,null,2)+'\n';
  const codec=Object.freeze({serialize});
  if(typeof module==='object'&&module.exports){
    module.exports=codec;
    if(require.main===module){
      const chunks=[];let size=0;
      process.stdin.on('data',chunk=>{
        size+=chunk.length;
        if(size>32*1024)process.exit(1);
        chunks.push(chunk);
      });
      process.stdin.on('end',()=>{
        try{process.stdout.write(serialize(JSON.parse(Buffer.concat(chunks).toString('utf8'))));}
        catch{process.exitCode=1;}
      });
    }
  }else{
    globalThis.CutStudioNativePresetCodec=codec;
  }
})();
