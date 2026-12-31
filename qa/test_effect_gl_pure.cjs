'use strict';
// Shader helper: the generated GLSL and the names it refuses. Running shaders needs a browser.
const assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const {fragment,declaration}=require('../static/effect-gl.js');
const read=n=>fs.readFileSync(path.join(__dirname,'..',n),'utf8');

assert.equal(declaration('amount',.5),'uniform float amount;');
assert.equal(declaration('invert',true),'uniform bool invert;');
assert.equal(declaration('centre',[.5,.5]),'uniform vec2 centre;');
assert.equal(declaration('matrix',Array(9).fill(0)),'uniform float matrix[9];');
for(const name of ['size','at','filter','active','half','1x','a b','a;b',''])assert.throws(()=>declaration(name,1),/Invalid shader uniform/,name);
for(const value of [[1],Array(65).fill(0),'1',null,{}])assert.throws(()=>declaration('x',value),/Invalid shader value/);

const code=fragment('vec4 effect(vec2 p){return at(p)*amount;}',{amount:1},{matte:{}});
assert.ok(code.startsWith('#version 300 es\n'),'the version line must come first');
assert.match(code,/uniform sampler2D matte;/);assert.match(code,/uniform float amount;/);
assert.ok(code.indexOf('vec4 at(vec2 p)')<code.indexOf('vec4 effect(vec2 p)'),'helpers before the pass body');
assert.throws(()=>fragment('',{},{image:{}}),/Invalid shader texture/);

const html=read('static/index.html');
assert.ok(html.indexOf('/effect-registry.js')<html.indexOf('/effect-gl.js')&&html.indexOf('/effect-gl.js')<html.indexOf('/video-effects-'),'loaded before the effects that use it');
console.log('PASS effect shader helper');
