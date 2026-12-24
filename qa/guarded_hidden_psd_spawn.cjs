'use strict';
// QA-only preloader. Puppeteer's installed launcher defaults to detached on
// macOS; keep that exact isolated browser inside the runner's owned session.
const cp=require('node:child_process'),path=require('node:path');
const {syncBuiltinESMExports}=require('node:module');
function normalizeSpawn(file,args,options,ownedTemp,chromePath){
  if(!Array.isArray(args)){options=args??{};args=[];}
  const opts={...(options||{})};
  if(file===chromePath){
    const prefix='--user-data-dir=';
    const dirs=args.filter(a=>typeof a==='string'&&a.startsWith(prefix));
    const relative=dirs.length===1?path.relative(ownedTemp,path.resolve(dirs[0].slice(prefix.length))):'';
    if(!relative||relative.startsWith('..')||path.isAbsolute(relative))throw Error('Chrome profile outside owned QA directory');
    args=[...args,'--disable-breakpad','--disable-crash-reporter','--disable-crashpad-for-testing'];
    opts.detached=false;
  }else if(opts.detached===true){
    throw Error('Unexpected detached QA child refused');
  }
  return [file,args,opts];
}
if(process.env.CUT_STUDIO_QA_OWNED_GROUP==='1'){
  const own=process.env.CUT_STUDIO_QA_OWNED_TEMP,chrome=process.env.CHROME_PATH;
  if(!own||!path.isAbsolute(own)||!chrome||!path.isAbsolute(chrome)||process.platform!=='darwin')
    throw Error('Owned browser process group guard not initialized');
  const original=cp.spawn;
  cp.spawn=function(file,args,options){return original.call(cp,...normalizeSpawn(file,args,options,own,chrome));};
  syncBuiltinESMExports();
}
module.exports={normalizeSpawn};
