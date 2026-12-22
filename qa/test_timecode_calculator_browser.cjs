'use strict';
const assert = require('node:assert/strict');
const {launch} = require('./test_audio_meter_browser.cjs');
(async () => {
  const {page:p,info,cleanup,errors} = await launch();
  try {
    await p.goto(info,{waitUntil:'networkidle0'});
    await p.waitForSelector('.tl-clip');
    const visibleState = () => p.evaluate(() => [
      document.querySelector('#project-name').value,document.querySelector('#playhead-time').textContent,
      document.querySelector('#duration-time').textContent,[...document.querySelectorAll('.tl-clip')].map(x=>x.title),
    ]);
    const before = await visibleState(), writes = [];
    p.on('request',r=>{if (r.method() !== 'GET' && r.url().startsWith(info)) writes.push(r.url());});
    const fill = async (selector, value) => {
      await p.click(selector);
      await p.$eval(selector, el => el.select());
      await p.type(selector, value);
    };
    const value = s => p.$eval(s,e=>e.value);
    await p.click('#tc-calc-open');
    assert.equal(await p.$eval('#tc-calc-heading',x=>x.textContent),'타임코드 계산기');
    await fill('#tc-calc-frame','107892'); await p.keyboard.press('Enter');
    assert.equal(await value('#tc-calc-frame'),'107892');
    assert.equal(await value('#tc-calc-label'),'01:00:00;00');
    await fill('#tc-calc-label','00:01:00;01'); await p.click('#tc-calc-from-label');
    assert.equal(await value('#tc-calc-frame'),'');
    assert.match(await p.$eval('#tc-calc-status',x=>x.textContent),/건너뛰는 번호/);
    await p.select('#tc-calc-mode','5994-df');
    await fill('#tc-calc-label','00:01:00;04'); await p.click('#tc-calc-from-label');
    assert.equal(await value('#tc-calc-frame'),'3600');
    await p.select('#tc-calc-mode','23976-ndf');
    assert.equal(await value('#tc-calc-label'),'00:02:30:00');
    await p.keyboard.press('Escape');
    await p.waitForFunction(()=>!document.querySelector('#tc-calc-dialog').open);
    assert.deepEqual(await visibleState(),before);
    await p.select('#ui-language','en');
    await p.click('#tc-calc-open');
    assert.equal(await p.$eval('#tc-calc-heading',x=>x.textContent),'Timecode calculator');
    assert.match(await p.$eval('#tc-calc-note',x=>x.textContent),/not elapsed time/);
    await p.click('#tc-calc-close');
    assert.deepEqual(writes,[]);
    assert.deepEqual(errors,[]);
    console.log('Chrome: bilingual conversions and validation, Escape/close, no timeline or write requests.');
  } finally { await cleanup(); }
})().catch(error=>{console.error(error);process.exitCode=1;});
