'use strict';
const test=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const read=n=>fs.readFileSync(path.join(__dirname,'..',n),'utf8');
const g=require('../static/clip-groups.js'),guides=require('../static/guide-exchange.js');
test('group formats remain closed, ordinary guide syntax unaffected',()=>{
 for(const format of ['mp4','hevc','prores422','prores4444Alpha','wavPcm24','pngSequence','tiffSequence'])assert.equal(g.renderSupported(format,false),true);
 for(const format of ['flacPcm24','wavTrackStems','rec709Copy','hdr10HardCuts','unknown',null])assert.equal(g.renderSupported(format,false),false);
 assert.equal(g.renderSupported('wavPcm24',true),false);
 const p={version:1,fps:30,clips:[{start:0,duration:40}],markers:[{id:'a',name:'Start',time:0},{id:'b',name:'중간',time:10},{id:'c',name:'End',time:20}]};
 const s=guides.serialize(p);assert.equal(guides.parse(s.text,p).changed,false);assert.equal(guides.chapters(p).text,'00:00 Start\n00:10 중간\n00:20 End\n');
 for(const groups of [[],[{id:'g'}]]){const v2={...p,version:2,clipGroups:groups};assert.equal(guides.serialize(v2).error,'invalid');assert.equal(guides.parse(s.text,v2).error,'invalid');assert.equal(guides.chapters(v2).error,'invalid');}
});
test('prior queue, exact zoom bounds and selection navigation retained',()=>{
 const s=read('static/editor.js'),html=read('static/index.html'),server=read('server.py'),guide=read('static/guide-exchange.js');
 assert.match(server,/UI_ASSETS = \{'render-queue\.js'/);assert.match(server,/'av-link\.js','clip-groups\.js','clip-batch-move\.js'/);assert.match(server,/'\.flac':'audio\/flac'/);
 for(const n of ['render-queue','timeline-view-zoom','project-authored-metadata','project-notes','asset-usage','guide-exchange','clip-groups'])assert.ok(html.indexOf('/'+n+'.js')>=0&&html.indexOf('/'+n+'.js')<html.indexOf('/editor.js'));
 assert.match(s,/function loadProject\(p,groupToken=null\) \{\s*projectGeneration\+\+;groupSaveRevision=groupToken;\s*cancelWheelZoom\(\);zoomExtentAnchor=0;/);
 assert.ok(s.includes("clip.style.width=hit.width+'px'"));assert.ok(s.includes("bar.style.width=hit.width+'px'"));assert.ok(s.includes("if(!hit.keyboard)"));assert.ok(s.includes("!timelineZoom.interaction(zoom,project.fps,c.duration).pointer"));assert.doesNotMatch(s,/clip\.style\.width=Math\.max\(9,c\.duration\*zoom\)/);
 assert.ok(s.includes("selectedGroup.has(node.dataset.overviewClipId)"));assert.ok(s.includes("stop();select(row.clipId);setTime(row.start/fps)"));
 assert.ok(s.includes("project.version===2&&(!groups||!groups.renderSupported(override??exportFormat,measuring))"));assert.match(s,/renderQueue\.start\(range===true\?'\/api\/render-range':'\/api\/render',payload/);
 assert.equal((guide.match(/if\(getProject\(\).version===2\)\{clear\('group'\);return;\}/g)||[]).length,3);
});
