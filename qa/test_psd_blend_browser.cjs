// Mac: CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_psd_blend_browser.cjs
const {launch}=require('./test_audio_meter_browser.cjs');
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {execFileSync}=require('node:child_process');
const ff=process.env.FFMPEG||'/opt/homebrew/bin/ffmpeg',py=process.env.PYTHON||'python3',w=1280,h=720;
const lower=[64,128,192,255],upper=[192,128,64,128];
const pts=[[500,300],[330,300],[955,300],[100,100]];
const shots={};
function blend(mode,b,s){
  const ba=b[3]/255,sa=s[3]/255,a=sa+ba*(1-sa);
  if(a===0)return [0,0,0,0];
  return b.slice(0,3).map((B,i)=>{
    const S=s[i],mixed=mode==='multiply'?B*S/255:mode==='screen'?B+S-B*S/255:
      mode==='overlay'?(B<127.5?2*B*S/255:255-2*(255-B)*(255-S)/255):S;
    return Math.round(((1-sa)*ba*B+(1-ba)*sa*S+ba*sa*mixed)/a);
  }).concat(Math.round(a*255));
}
const zero=[0,0,0,0],black=[0,0,0,255];
function samples(mode){
 return [[lower,upper],[lower,zero],[lower,upper],[lower,zero]].map(([b,s])=>blend(mode,b,s));
}
function fixture(dir,name,rgba,x0,x1){
 const out=path.join(dir,name),p=Buffer.alloc(w*h*4);
 for(let y=x0===0?0:200;y<(x0===0?h:500);y++)for(let x=x0;x<x1;x++)p.set(rgba,(y*w+x)*4);
 execFileSync(ff,['-v','error','-f','rawvideo','-pixel_format','rgba','-video_size',w+'x'+h,'-i','-',
    '-frames:v','1','-threads','1','-c:v','png',out],{input:p});
 return out;
}
function check(key,actual,expected,cap){
 const errors=actual.flatMap((px,j)=>px.map((v,i)=>Math.abs(v-expected[j][i])));
 const max=Math.max(...errors);shots[key]={max,actual};
 assert.ok(max<=cap,JSON.stringify({key,max,actual,expected}));
}
function pixels(src){
  const raw=execFileSync(ff,['-v','error','-i',src,'-frames:v','1','-pix_fmt','rgba','-f','rawvideo','-'],{maxBuffer:8*1024*1024});
  return pts.map(([x,y])=>[...raw.subarray((y*w+x)*4,(y*w+x)*4+4)]);
}
(async()=>{
 const c=await launch(),p=c.page;
 try{
  const post=async(route,d,filename)=>{
    const r=await fetch(c.info+route,{method:'POST',headers:{'X-Cut-Studio':'local','Content-Type':filename?'application/octet-stream':'application/json',
      ...(filename?{'X-Filename':filename}:{})},body:filename?d:JSON.stringify(d)});
    const data=await r.json();return {ok:r.ok,status:r.status,data};
  };
  const a='base.png',b='top.png';
  const [ab,bb]=await Promise.all([post('api/assets',fs.readFileSync(fixture(c.store,a,lower,0,w)),a),
    post('api/assets',fs.readFileSync(fixture(c.store,b,upper,450,1060)),b)]);
  assert.ok(ab.ok&&bb.ok);
  const base=ab.data.asset,top=bb.data.asset;
  const image=(id,assetId)=>({id,assetId,trackId:id==='upper'?'upper-track':'visual',kind:'image',start:0,duration:4/30});
  const doc={version:1,id:'blend-qa',name:'Blend QA',width:w,height:h,fps:30,assets:[base,top],
   tracks:[{id:'visual',name:'Blend track',type:'visual'},{id:'upper-track',name:'Upper editable pixels',type:'visual'}],clips:[image('lower',base.id),image('upper',top.id)],exportRange:{in:0,out:1/30}};
  assert.ok((await post('api/save',doc)).ok);
  await p.goto(c.info,{waitUntil:'networkidle0'});
  await p.evaluate(()=>localStorage.setItem('cutStudioLast','blend-qa'));
  const reopen=async()=>{
    await p.reload({waitUntil:'networkidle0'});
    await p.waitForFunction(()=>document.querySelector('#project-name').value==='Blend QA'&&document.querySelectorAll('.tl-clip').length===2);
  };
  await reopen();
  const selectTop=()=>p.$eval('.tl-clip[data-clip-id=upper]',e=>e.focus()).then(()=>p.keyboard.press('Enter'));
  const modeSel='[data-clip-field=blendMode]';
  await selectTop();
  assert.match(await p.$eval(modeSel,e=>e.parentElement.textContent),/혼합 모드/);
  async function preview(mode){
    const exact=samples(mode);
    await p.waitForFunction((coords,wanted)=>{
      const d=document.querySelector('#viewer-canvas').getContext('2d');
      return coords.every(([x,y],i)=>[...d.getImageData(x,y,1,1).data].every((v,k)=>Math.abs(v-wanted[i][k])<=4));
    },{timeout:7000},pts,exact);
    const actual=await p.evaluate(coords=>{const d=document.querySelector('#viewer-canvas').getContext('2d');return coords.map(([x,y])=>[...d.getImageData(x,y,1,1).data]);},pts);
    check('browser-'+mode,actual,exact,4);
  }

  const downloads=path.join(c.store,'downloads');fs.mkdirSync(downloads);
  const session=await p.createCDPSession();
  await session.send('Browser.setDownloadBehavior',{behavior:'allow',downloadPath:downloads});
  for(const [mode,key] of [['multiply','mul '],['screen','scrn']]){
    await p.select(modeSel,mode);await preview(mode);
    const response=p.waitForResponse(r=>new URL(r.url()).pathname==='/api/psd/export-layers');
    await p.click('#psd-layered-export');const file=await response;
    if(!file.ok())throw Error(await file.text());
    const data=await file.buffer();
    const actualPath=path.join(downloads,'cut-studio-layers.psd');
    for(let i=0;i<100&&!fs.existsSync(actualPath);i++)await new Promise(r=>setTimeout(r,50));
    assert.deepEqual(fs.readFileSync(actualPath),data);
    check('merged-'+mode,pixels(actualPath),samples(mode),2);
    function inspectLayerRecords(data){
      let pos=26;
      for(let j=0;j<2;j++)pos+=4+data.readUInt32BE(pos);
      pos+=8;
      assert.equal(data.readInt16BE(pos),2);pos+=2;
      const layers=[];
      for(let i=0;i<2;i++){
        const top=data.readInt32BE(pos),left=data.readInt32BE(pos+4),bottom=data.readInt32BE(pos+8),right=data.readInt32BE(pos+12);
        const channels=data.readUInt16BE(pos+16);assert.equal(channels,4);
        const chanPos=pos+18, sig=chanPos+6*channels;
        assert.equal(data.toString('ascii',sig,sig+4),'8BIM');
        const ids=[],lengths=[];
        for(let ch=0;ch<channels;ch++){ids.push(data.readInt16BE(chanPos+6*ch));lengths.push(data.readUInt32BE(chanPos+6*ch+2));}
        assert.deepEqual(ids,[0,1,2,-1]);assert.equal(data[sig+8],255);
        layers.push({key:data.toString('ascii',sig+4,sig+8),top,left,bottom,right,lengths});
        pos=sig+16+data.readUInt32BE(sig+12);
      }
      for(let i=0;i<2;i++){
        const l=layers[i],actual=[];
        for(const length of l.lengths){
          assert.equal(data.readUInt16BE(pos),0);
          actual.push(data[pos+2+(300-l.top)*(l.right-l.left)+(500-l.left)]);
          pos+=length;
        }
        const expected=i===0?upper:lower;
        assert.ok(actual.every((x,j)=>Math.abs(x-expected[j])<=1),JSON.stringify(actual));
      }
      assert.deepEqual(layers.map(l=>l.key),[key,'norm']);
    }
    inspectLayerRecords(data);
    fs.unlinkSync(actualPath);
  }
  let psdPosts=0;
  p.on('request',r=>{if(new URL(r.url()).pathname==='/api/psd/export-layers')psdPosts++;});
  await p.select(modeSel,'overlay');await preview('overlay');
  await p.click('#psd-layered-export');
  await p.waitForFunction(()=>document.querySelector('#project-status').textContent.includes('합성 PNG'));
  assert.equal(psdPosts,0);
  assert.deepEqual(c.errors,[]);
  console.log('Layered PSD: native Multiply/Screen keys, independent RGB+alpha channels, merged preview matches W3C formula; Overlay refused',JSON.stringify(shots));
 }finally{await c.cleanup();}
})().catch(e=>{console.error(e);process.exitCode=1;});
