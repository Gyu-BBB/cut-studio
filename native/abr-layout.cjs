'use strict';
// Server-owned stdin-only adapter to the browser's data-only native parser.
globalThis.window={};
require('../static/abr-brush.js');
const MAX=16384;
const fail=()=>{throw Error('UNSUPPORTED_LAYOUT');};

function layout(bytes){
  const {list,skipped}=window.CutStudioABR.parse(bytes);
  if(list.length!==1||skipped||list[0].bitmap.compression!==0)fail();
  const {spacing,diameter,bitmap}=window.CutStudioABR.select(list[0]);
  const {width,height}=bitmap;
  if(width>32||height>32||diameter>64)fail();
  const alpha=Buffer.from(bitmap.alpha,'base64');
  if(alpha.length!==width*height)fail();
  let left=width,top=height,right=0,bottom=0,opaque=false;
  for(let y=0;y<height;y++)for(let x=0;x<width;x++){
    const value=alpha[y*width+x];
    if(value){
      if(value===255)opaque=true;
      left=Math.min(left,x);right=Math.max(right,x+1);top=Math.min(top,y);bottom=Math.max(bottom,y+1);
    }
  }
  if(!opaque||left>=right||top>=bottom)fail();
  // Allow only an axis-aligned bar with symmetric nondecreasing edge alpha.
  // Arbitrary imagery, glyphs, and masks are not reportable by this mode.
  for(let y=top;y<bottom;y++)for(let x=left;x<right;x++){
    const a=alpha[y*width+x];
    if(!a||a!==alpha[top*width+x]||a!==alpha[y*width+right-1-(x-left)]||
       x>left&&x<(left+right)/2&&a<alpha[y*width+x-1])fail();
  }
  const max=Math.max(width,height),dabWidth=width*diameter/max,dabHeight=height*diameter/max;
  if(!Number.isInteger(dabWidth)||!Number.isInteger(dabHeight))fail();
  return {kind:'approved_abr_geometric_layout',tipWidth:width,tipHeight:height,diameterPx:diameter,
          spacingPercent:spacing,dabWidth,dabHeight,visibleWidth:right-left,visibleHeight:bottom-top,
          installedInEditor:false};
}

const chunks=[];let size=0;
process.stdin.on('data',chunk=>{
  size+=chunk.length;
  if(size>MAX){process.stdin.destroy();process.exitCode=1;return;}
  chunks.push(chunk);
});
process.stdin.on('end',()=>{
  try{process.stdout.write(JSON.stringify(layout(Buffer.concat(chunks))));}
  catch{process.exitCode=1;}
});
