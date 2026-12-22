const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readActiveCuts, saveActiveCuts} = require('../native/premiere-cut-handoff/cuts.js');
const T = 8467200000;
const ticks = frames => ({ticks: String(frames * T)});
function clip(path, start, end, input) {
  return {getSpeed: () => 1, isSpeedReversed: () => false, isDisabled: () => false, isAdjustmentLayer: () => false,
    getStartTime: () => ticks(start), getEndTime: () => ticks(end), getInPoint: () => ticks(input),
    getOutPoint: () => ticks(input + end - start), getProjectItem: () => ({getMediaFilePath: () => path,
      isOffline: () => false, isSequence: () => false, isMulticamClip: () => false, isMergedClip: () => false})};
}
function host(clips, transitions = []) {
  const track = {isMuted: () => false, getTrackItems: (type, includeEmpty) => {
    assert.equal(includeEmpty, false);
    return type === 1 ? clips : transitions;
  }};
  return {ClipProjectItem: {cast: x => x}, Constants: {TrackItemType: {CLIP: 1, TRANSITION: 2}},
    Project: {getActiveProject: () => ({getActiveSequence: () => ({
      getSettings: () => ({getVideoFrameRate: () => ({ticksPerFrame: T})}), getFrameSize: () => ({width: 1280, height: 720}),
      getVideoTrackCount: () => 1, getVideoTrack: () => track
    })})}};
}
test('two ordinary cuts retain integer record/source time and omit private directories', async () => {
  const ppro = host([clip('E:\\folder\\file.mov', 22, 30, 7), clip('/home/유저/부산.mp4', 0, 12, 44)]);
  let saved;
  assert.equal(await saveActiveCuts(ppro, {getFileForSaving: (n, opts) => {
    assert.equal(n, 'cut-studio-premiere-cuts.json');
    assert.deepEqual(opts.types, ['json']);
    return {name: n, write: s => { saved = s; }};
  }}), true);
  assert.doesNotMatch(saved, /folder|유저|home|E:/);
  const x = JSON.parse(saved);
  assert.equal(x.ticksPerFrame, T);
  assert.deepEqual(x.sources.map(x => x.name).sort(), ['file.mov', '부산.mp4']);
  assert.deepEqual(x.cuts.map(x => [x.start/T, x.end/T, x.sourceIn/T, x.sourceOut/T]), [[0, 12, 44, 56], [22, 30, 7, 15]]);
});
test('preflight rejects overlapping cuts, ambiguous basenames, and transitions before opening picker', async () => {
  await assert.rejects(readActiveCuts(host([clip('/x/one.mp4', 0, 10, 0), clip('/x/two.mp4', 5, 12, 0)])), /겹치는/);
  await assert.rejects(readActiveCuts(host([clip('/x/one.mp4', 0, 10, 0), clip('/y/ONE.mp4', 10, 12, 0)])), /같은/);
  await assert.rejects(saveActiveCuts(host([clip('/x/one.mp4', 0, 10, 0)], [{}]), {getFileForSaving: () => assert.fail('picker')}), /전환/);
});
test('no write on cancel, non-JSON destination, fractional ticks or changed cuts', async () => {
  const c = clip('/x/one.mp4', 0, 10, 0);
  const ppro = host([c]);
  assert.equal(await saveActiveCuts(ppro, {getFileForSaving: () => null}), false);
  await assert.rejects(saveActiveCuts(ppro, {getFileForSaving: () => ({name:'output.mov', write: () => assert.fail('write')})}), /JSON/);
  await assert.rejects(saveActiveCuts(ppro, {getFileForSaving: () => {
    c.getStartTime = () => ticks(1);
    c.getInPoint = () => ticks(1);
    return {name: 'output.json', write: () => assert.fail('write')};
  }}), /바뀌었습니다/);
  c.getStartTime = () => ({ticks: '3'});
  await assert.rejects(readActiveCuts(ppro), /프레임/);
});
