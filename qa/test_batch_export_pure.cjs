// Pure checks of batch export: marker ranges, names, overlaps, formats and the job list texts.
const assert=require('node:assert/strict');
const {segments}=require('../static/marker-range.js');
const batch=require('../static/batch-export.js'),formats=require('../static/output-profiles.js'),jobs=require('../static/render-jobs.js');

const project={fps:30,markers:[{id:'b',name:'본편',time:7},{id:'a',name:'인트로',time:3},{id:'c',name:'끝',time:11}]};
const parts=segments(project,450);
assert.deepEqual(parts.map(p=>[p.startFrame,p.endFrame]),[[0,90],[90,210],[210,330],[330,450]]);
assert.deepEqual([parts[0].from,parts[0].to,parts[3].to],[null,'인트로',null]);
assert.deepEqual(segments({fps:30,markers:[]},450),[]);
assert.deepEqual(segments({fps:30,markers:[{name:'처음',time:0},{name:'겹침',time:0},{name:'밖',time:99}]},450).map(p=>[p.startFrame,p.endFrame]),[[0,450]]);

assert.equal(batch.fillName('{project} - {n} {range} {oops}',{project:'영상',n:'01',range:'인트로'}),'영상 - 01 인트로 {oops}');
assert.equal(batch.fillName('{n}{constructor}',{n:'1'}),'1{constructor}');
assert.equal(batch.frameName(30*3723+4,30),'01-02-03-04');
const chosen=[parts[0],parts[2],parts[3]].map((p,i)=>({...p,label:'구간 '+(i+1)}));
const list=batch.build({ranges:chosen,formats:[{label:'MP4',settings:{exportFormat:'mp4'}},{label:'MP3',settings:{profile:'audio-mp3'}}],pattern:'{project}_{n}_{range}_{format}_{in}',project:'영상',fps:30,now:new Date(2026,11,31,9,5)});
assert.equal(list.length,6);
assert.deepEqual(list.slice(0,3).map(j=>j.name),['영상_01_구간 1_MP4_00-00-00-00','영상_02_구간 1_MP3_00-00-00-00','영상_03_구간 2_MP4_00-00-07-00']);
assert.deepEqual(list[2].range,{startFrame:210,endFrame:330,label:'구간 2'});
assert.equal(batch.build({ranges:[{startFrame:0,endFrame:450,whole:true,label:'전체'}],formats:[{label:'x',settings:{}}],pattern:'{date} {time}',project:'',fps:30,now:new Date(2026,11,31,9,5)})[0].name,'20261231 0905');
assert.equal(batch.left(chosen,450),120);
assert.equal(batch.left([{startFrame:0,endFrame:300},{startFrame:200,endFrame:450}],450),0);
assert.deepEqual(batch.overlaps(chosen),[]);
assert.deepEqual(batch.overlaps([{startFrame:0,endFrame:90},{startFrame:60,endFrame:120},{startFrame:0,endFrame:90}]),[[0,1,false],[0,2,true],[1,2,false]]);

const mixed=[chosen[0],{startFrame:0,endFrame:48,fps:24,whole:true,sequence:'s2',label:'예고편'},chosen[1]];
const both=batch.build({ranges:mixed,formats:[{label:'A',settings:{}},{label:'B',settings:{}}],pattern:'{n} {range} {out}',project:'',fps:30,now:new Date(0)});
assert.deepEqual(both[2],{name:'03 예고편 00-00-02-00',range:null,settings:{}});
assert.deepEqual(batch.split(both,mixed,2).map(([id,rows])=>[id,rows.map(r=>r[0])]),[[null,[0,1,4,5]],['s2',[2,3]]]);

const mp4=formats.find('mp4');
assert.deepEqual(formats.settings(mp4,formats.defaults(mp4)),{exportFormat:'mp4'});
assert.deepEqual(formats.settings(mp4,{...formats.defaults(mp4),videoBitrateKbps:8000,loudnessTarget:-14}),{exportFormat:'mp4',videoBitrateKbps:8000,loudnessTarget:-14,loudnessPeak:-1});
assert.equal(formats.settings(mp4,{...formats.defaults(mp4),videoBitrateKbps:100}),null);
formats.use([{id:'h264-mov',group:'video',ko:'H.264 · MOV',en:'H.264 · MOV',ext:'.mov',bits:8,chroma:'4:2:0',encoder:'libx264',unavailable:null,controls:{
  mode:{type:'choice',values:['crf','bitrate','twopass'],default:'crf'},crf:{type:'int',min:0,max:51,default:18,when:['crf']},videoKbps:{type:'int',min:200,max:200000,default:8000,when:['bitrate','twopass']},
  audioCodec:{type:'choice',values:['aac','pcm24'],default:'aac'},audioKbps:{type:'choice',values:[96,192],default:192}}}]);
const mov=formats.find('h264-mov'),values=formats.defaults(mov);
assert.deepEqual(formats.settings(mov,values),{profile:'h264-mov',mode:'crf',crf:18,audioCodec:'aac',audioKbps:192});
assert.deepEqual(formats.settings(mov,{...values,mode:'twopass',audioCodec:'pcm24'}),{profile:'h264-mov',mode:'twopass',videoKbps:8000,audioCodec:'pcm24'});
assert.equal(formats.describe({profile:'h264-mov',mode:'crf',crf:22,audioCodec:'aac',audioKbps:192}),'H.264 · MOV, CRF 22');
assert.equal(formats.describe({exportFormat:'hdr10SourceCopy'}),'hdr10SourceCopy');
assert.ok(formats.keeps(mov).includes('libx264 (소프트웨어)'));

assert.equal(jobs.clock(3725),'1:02:05');assert.equal(jobs.clock(59.6),'1:00');
assert.equal(jobs.progressText({percent:43.7,stage:'render',elapsed:12,eta:16,trust:'high'}),'렌더링 43% · 경과 0:12 · 남은 시간 약 0:16 (꽤 정확)');
assert.equal(jobs.progressText({percent:3,stage:'prepare',elapsed:0,eta:null,trust:'none'},true),'Preparing 3%');
const before=[{id:'b1',jobs:[{id:'1',state:'rendering'},{id:'2',state:'queued'}]}],after=[{id:'b1',jobs:[{id:'1',state:'failed'},{id:'2',state:'queued'}]}];
assert.deepEqual(jobs.finished(before,after).map(x=>x.job.id),['1']);assert.deepEqual(jobs.finished(after,after),[]);
assert.equal(jobs.summary([{state:'complete'},{state:'failed'},{state:'complete'}]),'완료 2 · 실패 1');
assert.ok(jobs.brief('x'.repeat(900)).length<270);assert.equal(jobs.brief('짧은\n오류'),'짧은 오류');
for(const [ko,en] of Object.values(jobs.HINT))assert.ok(ko&&en);
console.log('PASS batch export: marker ranges, names, overlaps, formats and job texts');
