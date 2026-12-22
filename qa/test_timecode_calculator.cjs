'use strict';
const assert = require('node:assert/strict');
const {toLabel, toIndex} = require('../static/timecode-calculator.js');
const table = {
  '23976-ndf': [[23,'00:00:00:23'],[24,'00:00:01:00'],[1440,'00:01:00:00'],
    [86400,'01:00:00:00'],[2073599,'23:59:59:23']],
  '2997-ndf': [[1800,'00:01:00:00'],[108000,'01:00:00:00'],[2591999,'23:59:59:29']],
  '2997-df': [[1799,'00:00:59;29'],[1800,'00:01:00;02'],[3597,'00:01:59;29'],[3598,'00:02:00;02'],
    [17981,'00:09:59;29'],[17982,'00:10:00;00'],[107891,'00:59:59;29'],[107892,'01:00:00;00'],
    [2589407,'23:59:59;29']],
  '5994-ndf': [[3600,'00:01:00:00'],[216000,'01:00:00:00'],[5183999,'23:59:59:59']],
  '5994-df': [[3599,'00:00:59;59'],[3600,'00:01:00;04'],[7195,'00:01:59;59'],[7196,'00:02:00;04'],
    [35963,'00:09:59;59'],[35964,'00:10:00;00'],[215783,'00:59:59;59'],[215784,'01:00:00;00'],
    [5178815,'23:59:59;59']],
};
for (const [mode, vectors] of Object.entries(table)) {
  for (const [i, label] of vectors) {
    assert.equal(toLabel(i, mode), label, mode);
    assert.equal(toIndex(label, mode), i, mode);
  }
  const max = vectors.at(-1)[0];
  for (const invalid of [-1, 1.99, NaN, Infinity, max + 1, String(max)]) assert.throws(() => toLabel(invalid, mode), RangeError);
  for (let i = 0; i < max; i += 17) assert.equal(toIndex(toLabel(i, mode), mode), i, mode);
}
for (const [mode, bad] of [
  ['2997-df',['00:01:00;00','00:01:00;01','23:59:00;01','00:10:00;30','24:00:00;00','00:60:00;00','00:10:60;00','1:00:00;00','00:10:00:00','00:10:00;00\n']],
  ['5994-df',['00:01:00;00','00:01:00;03','00:10:00;60','24:00:00;00']],
  ['23976-ndf',['00:00:00;00','00:00:00:24']],
  ['2997-ndf',['00:00:00;00']], ['5994-ndf',['00:00:00:60']],
]) for (const label of bad) assert.throws(() => toIndex(label, mode), RangeError, label);
assert.throws(() => toIndex('00:00:00;00', '23-df'), RangeError);
assert.throws(() => toLabel(0, '__proto__'), RangeError);
console.log('SMPTE conversions: five modes, minute/ten-minute/hour/day and invalid boundaries passed.');
