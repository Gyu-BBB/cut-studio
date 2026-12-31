'use strict';
// Colour tools: curve node editing, matrix presets, the selection measure, the automatic
// balance on gray charts with a known cast, and the scope counting code.
const assert=require('node:assert/strict');
const tools=require('../static/scopes-panel.js'),color=require('../static/video-effects-color.js');

// Nodes stay between their neighbours, inside 0..255 and at 2 to 16 per channel.
const line=[[0,0],[255,255]],three=tools.addNode(line,100,140);
assert.deepEqual(three,{nodes:[[0,0],[100,140],[255,255]],index:1});
assert.deepEqual(tools.moveNode(three.nodes,1,999,-5),[[0,0],[254,0],[255,255]]);
assert.deepEqual(tools.moveNode(three.nodes,0,120,30),[[99,30],[100,140],[255,255]]);
assert.equal(tools.addNode(three.nodes,100,3),null);assert.equal(tools.removeNode(line,0),null);
assert.deepEqual(tools.removeNode(three.nodes,1),line);
let nodes=line;
for(let i=0;i<14;i++)nodes=tools.splitGap(nodes).nodes;
assert.equal(nodes.length,16);assert.ok(color.validNodes(nodes));assert.equal(tools.splitGap(nodes),null);
assert.ok(nodes.every(([x,y])=>x===y),'a node added to a straight curve lies on it');
const effect={type:'toneCurves',interpolation:'smooth'},changed=tools.withNodes(effect,'red',three.nodes);
assert.deepEqual(changed.nodes,{red:three.nodes});assert.equal(effect.nodes,undefined,'the original effect is not changed');
assert.deepEqual(tools.withNodes(changed,'red',line),effect,'a straight channel is not stored');
assert.deepEqual(tools.nodesOf(changed,'red'),three.nodes);assert.deepEqual(tools.nodesOf({nodes:{red:[[5,5]]}},'red'),line);
for(const [,,,preset] of tools.CURVE_PRESETS)assert.ok(color.validNodes(preset));

// Matrix presets
const registry=require('../static/effect-registry.js');for(const def of color.EFFECTS)registry.register(def);
const matrix=name=>color.matrixRows({...registry.create('colorMatrix'),...tools.matrixPreset(name)});
assert.ok(color.neutralRows(matrix('identity')));
for(const [name] of tools.MATRIX_PRESETS)assert.deepEqual(registry.normalize({...registry.create('colorMatrix'),...tools.matrixPreset(name)}),{...registry.create('colorMatrix'),...tools.matrixPreset(name)});
for(const row of matrix('gray'))assert.ok(Math.abs(row[0]+row[1]+row[2]-1)<1e-9,'white stays white');
assert.deepEqual(color.matrixReach(matrix('identity')),[[0,255],[0,255],[0,255]]);
assert.deepEqual(color.matrixReach(matrix('cross'))[0],[-76,332],'the clipping note names the reachable range (130% of 255 is 331.5)');

// Selection measure
const chart=[[255,0,0],[255,255,0],[0,255,0],[0,255,255],[0,0,255],[255,0,255],[128,128,128],[0,0,0]];
const sheet=Uint8ClampedArray.from([...chart,...chart].flatMap((rgb,i)=>[...rgb,i<8?255:0]));
assert.deepEqual(tools.selectedShare(registry.normalize({type:'selectiveColor',hue:240}),sheet),{full:12.5,edge:0});
assert.equal(tools.selectedShare(registry.create('selectiveColor'),new Uint8ClampedArray(64)),null);

// Automatic balance: eleven gray steps under a known light
function grayChart(light,stops=0){
  const data=[];
  for(let i=0;i<4096;i++){const v=.02*1.45**((i>>5)%11)*2**stops;data.push(...light.map(gain=>color.code(255*color.toCode(v*gain))),255);}
  return Uint8ClampedArray.from(data);
}
for(const [light,stops] of [[[1.45,1,.62],0],[[.7,1,1.5],-1],[[.85,1.2,.8],.4]]){
  const found=tools.estimate(grayChart(light,stops));
  assert.ok(found.ok&&found.confidence===100);
  assert.ok(found.before.cast>8&&found.after.cast<2,'cast '+found.before.cast+' -> '+found.after.cast);
  const {redGain,greenGain,blueGain}=found.values;
  assert.ok(Math.abs(redGain/greenGain*light[0]/light[1]-1)<.03&&Math.abs(blueGain/greenGain*light[2]/light[1]-1)<.03,'the gains undo the light');
  assert.ok(Math.max(...found.after.mean)-Math.min(...found.after.mean)<4);
  assert.deepEqual(registry.normalize({type:'autoBalance',...found.values}),{type:'autoBalance',enabled:true,...found.values},'the proposal is a valid setting');
}
// Manual settings are measured with the same chart; chosen items only change their own values.
const manual=tools.estimate(grayChart([1.45,1,.62]),{balance:true,exposure:false,points:false},registry.normalize({type:'autoBalance',redGain:80}));
assert.ok(manual.current.cast<manual.before.cast&&manual.after.cast<manual.current.cast);
assert.deepEqual([manual.values.exposure,manual.values.blackPoint,manual.values.whitePoint],[0,0,100]);
const flat=(...rgba)=>Uint8ClampedArray.from({length:4096},(_,i)=>rgba[i%4]);
assert.deepEqual([flat(220,20,15,255),flat(0,0,0,255),flat(255,255,255,255),flat(90,90,90,0)].map(data=>tools.estimate(data).reason),['cast','dark','clipped','empty']);
const even=tools.estimate(flat(118,118,118,255));
assert.deepEqual([even.values.blackPoint,even.values.whitePoint],[0,100],'a flat picture is not stretched');
assert.ok(tools.colorDifference([255,0,0],[255,0,0])===0&&Math.abs(tools.colorDifference([0,0,0],[255,255,255])-100)<.01);

// Scopes: known levels land in known rows; every pixel is counted once.
const strip=Uint8ClampedArray.from([[0,0,0],[255,255,255],[255,0,0],[64,128,192]].flatMap(rgb=>[...rgb,255]));
const row=(picture,x,c=2)=>[...Array(picture.height).keys()].filter(y=>picture.data[(y*picture.width+x)*4+c]);
const wave=color.scopePicture('waveform',strip,4,1,100);
assert.deepEqual([wave.width,wave.height],[4,256]);assert.deepEqual([0,1,2,3].map(x=>row(wave,x)),[[255],[0],[201],[136]]);
const parade=color.scopePicture('parade',strip,4,1,100);
assert.equal(parade.width,12);assert.deepEqual([row(parade,3,0),row(parade,7,1),row(parade,11,2)],[[191],[127],[63]]);
const bars=color.scopePicture('histogram',strip,4,1,100);
assert.equal(row(bars,255,0).length,200,'the largest bin fills the height');assert.equal(row(bars,0,0).length,100);
const vector=color.scopePicture('vectorscope',strip,4,1,100),lit=[];
for(let i=0;i<65536;i++)if(vector.data[i*4]||vector.data[i*4+1]||vector.data[i*4+2])lit.push([i%256,i>>8]);
assert.equal(lit.length,3,'black and white share the centre');assert.ok(lit.some(([x,y])=>x===128&&y===127));
console.log('PASS colour tools and scopes');
