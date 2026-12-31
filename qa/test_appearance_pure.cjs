// Contrast of the shipped style sheet in the dark, light and high-contrast themes.
const assert=require('node:assert/strict');
const fs=require('node:fs'),path=require('node:path');
const look=require(path.join(__dirname,'..','static','appearance.js'));
const text=name=>fs.readFileSync(path.join(__dirname,'..','static',name),'utf8');
// The shared style sheet and the sheets that the feature host and these modules add.
const added=['feature-host.js','timeline-ruler.js','transport-nav.js','a11y-status.js','appearance.js','context-hints.js'].map(name=>[...text(name).matchAll(/style\('[\w-]+',`([\s\S]*?)`\)/g)].map(m=>m[1]).join('\n'));
assert.ok(added.every(css=>css.length>50));
const css=[text('styles.css'),...added].join('\n').replace(/\/\*[\s\S]*?\*\//g,'');

assert.deepEqual(look.settingsFrom(null),{...look.DEFAULTS});
assert.deepEqual(look.settingsFrom({theme:'pink',scale:125,targets:'large'}),{...look.DEFAULTS,scale:125,targets:'large'});
assert.equal(look.contrast([1,1,1],[0,0,0]),21);
assert.deepEqual(look.parse('#fff1').alpha.toFixed(3),'0.067');
assert.deepEqual(look.parse('rgba(255, 0, 0, 0.5)'),{rgb:[1,0,0],alpha:.5});
assert.equal(look.parse('url(#x)'),null);

const rules=[...css.matchAll(/([^{}@;]+)\{([^{}]*)\}/g)].map(m=>[m[1].trim(),look.declarationsOf(m[2])]);
assert.ok(rules.length>500);
const written=look.rootColours(rules.map(([selectorText,rows])=>({selectorText,style:{cssText:rows.map(r=>r.join(':')).join(';')}})));
assert.equal(written['--panel'],'#17191e');
const single=value=>{const c=value?.match(/#[0-9a-f]{3,8}\b|rgba?\([^)]*\)/gi);return c?.length===1?look.parse(c[0]):null;};
for(const [name,theme,ratio] of [['dark',{light:false,high:false},4.5],['light',{light:true,high:false},4.5],['dark high',{light:false,high:true},7],['light high',{light:true,high:true},7]]){
  const options={...theme,vars:written},plain=!options.light&&!options.high,pick=rows=>Object.fromEntries(rows);
  const [,rootRows]=rules.find(([selector])=>selector===':root'),root=pick(rootRows),mapped=plain?root:pick(look.themed(':root',rootRows,options));
  const solve=value=>value?.replace(/var\((--[\w-]+)(?:,[^)]*)?\)/g,(all,key)=>mapped[key]??all);
  let pairs=0;
  for(const [selector,declarations] of rules){
    if(/viewer-stage|canvas|::backdrop|tl-clip/.test(selector))continue;
    const rows=pick(look.themed(selector,declarations,options)),source=pick(declarations);
    const surface=single(solve(plain?source['background']??source['background-color']:rows['background']??rows['background-color'])),ink=single(solve(rows.color));
    if(!surface||!ink||surface.alpha<1||ink.alpha<1)continue;
    pairs++;
    assert.ok(look.contrast(ink.rgb,surface.rgb)>=ratio-.06,name+' '+selector+' '+look.contrast(ink.rgb,surface.rgb).toFixed(2));
  }
  assert.ok(pairs>=30,name+' pairs '+pairs);
}
const variables=Object.fromEntries(look.themed(':root',look.declarationsOf('--panel:#17191e;--text:#edf0f7;--muted:#a4aab7;--accent:#b8a5ff'),{light:true,high:false}).map(([k,v])=>[k,look.parse(v).rgb]));
for(const ink of ['--text','--muted','--accent'])assert.ok(look.contrast(variables[ink],variables['--panel'])>=4.5,ink);
// Clearing rules are repeated and pictures keep their surroundings.
assert.deepEqual(look.themed('.a',[['background','transparent'],['width','3px']],{light:true,high:false}),[['background','transparent']]);
assert.deepEqual(look.themed('#viewer-stage',[['background','#22232b']],{light:true,high:false}),[['background','#22232b']]);
for(const options of [{light:false,high:false},{light:true,high:false},{light:false,high:true}]){
  const [[,border]]=look.themed('.x input',[['border','1px solid var(--line)']],options);
  const panel=options.light||options.high?look.recolour(look.parse('#1e2127').rgb,'surface',options):look.parse('#1e2127').rgb;
  assert.ok(look.contrast(look.parse(border.slice('1px solid '.length)).rgb,panel)>=2.95,'entry fields have a visible outline');
}
const rule=(selectorText,cssText)=>({selectorText,style:{cssText}});
const derived=look.deriveRules([rule('.a','color: white; width: 3px;'),{cssRules:[rule('.b','color: #fff')],conditionText:'(max-width: 9px)',media:{}},
  {cssRules:[rule('.c','width: 3px')],conditionText:'(max-width: 9px)',media:{}},{cssRules:[rule('.d','color: #fff')],conditionText:'(min-width: 9px)',containerQuery:''}],{light:true,high:false});
assert.match(derived,/^\.a\{color:rgb\(\d+,\d+,\d+\)\}\n@media \(max-width: 9px\)\{\.b\{[^}]*\}\n\}\n@container \(min-width: 9px\)\{\.d/);
assert.ok(!derived.includes('.c{'));
console.log('PASS appearance');
