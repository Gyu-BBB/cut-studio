'use strict';

const TICKS_PER_SECOND = 254016000000;
const MAX_TIME = TICKS_PER_SECOND * 1800;
const SUPPORTED_RATES = new Set([24, 25, 30, 50, 60].map(fps => TICKS_PER_SECOND / fps));
const LIMIT = 300;

class HandoffError extends Error {}

function requireValue(ok, message) {
  if (!ok) throw new HandoffError(message);
}

function cutTicks(value, frameTicks) {
  requireValue(typeof value?.ticks === 'string' && /^(0|[1-9][0-9]{0,14})$/.test(value.ticks), '지원하지 않는 타임코드입니다.');
  const ticks = Number(value.ticks);
  requireValue(ticks <= MAX_TIME && ticks % frameTicks === 0, '컷 위치가 프레임에 맞지 않거나 30분 범위를 벗어났습니다.');
  return ticks;
}

function basename(path) {
  requireValue(typeof path === 'string' && path.length <= 2048, '원본 영상 이름을 확인할 수 없습니다.');
  const name = path.split(/[\\/]/).pop();
  requireValue(name.length <= 160 && !/[:\u0000-\u001f\u007f]/.test(name) && /\.(mp4|mov)$/i.test(name), 'MP4와 MOV 원본만 지원합니다.');
  return name;
}

async function readActiveCuts(ppro) {
  const project = await ppro.Project.getActiveProject();
  const sequence = project && await project.getActiveSequence();
  requireValue(sequence, '활성 시퀀스가 없습니다.');
  const frameTicks = (await (await sequence.getSettings()).getVideoFrameRate()).ticksPerFrame;
  requireValue(SUPPORTED_RATES.has(frameTicks), '24·25·30·50·60 정수 프레임률만 지원합니다.');
  const {width, height} = await sequence.getFrameSize();
  requireValue([width, height].every(x => Number.isInteger(x) && x >= 16 && x <= 4096), '지원하지 않는 시퀀스 크기입니다.');
  const types = ppro.Constants.TrackItemType;
  requireValue(Number.isInteger(types.CLIP) && Number.isInteger(types.TRANSITION), '트랙 유형을 확인할 수 없습니다.');

  const numVideo = await sequence.getVideoTrackCount();
  requireValue(Number.isInteger(numVideo) && numVideo > 0 && numVideo <= 32, '영상 트랙 수를 지원하지 않습니다.');
  let items = [];
  for (let i = 0; i < numVideo; i++) {
    const track = await sequence.getVideoTrack(i);
    const transitions = await track.getTrackItems(types.TRANSITION, false);
    requireValue(Array.isArray(transitions) && !transitions.length, '전환이 없는 컷 전용 시퀀스만 지원합니다.');
    const clips = await track.getTrackItems(types.CLIP, false);
    requireValue(Array.isArray(clips) && clips.length <= LIMIT, '영상 컷 수를 지원하지 않습니다.');
    if (clips.length) {
      requireValue(!items.length && await track.isMuted() === false, '음소거되지 않은 영상 트랙 하나만 지원합니다.');
      items = clips;
    }
  }
  requireValue(items.length, '내보낼 영상 컷이 없습니다.');

  const paths = new Map();
  const names = new Set();
  const sources = [];
  const cuts = [];
  for (const clip of items) {
    const reversed = await clip.isSpeedReversed();
    requireValue((reversed === false || reversed === 0) && await clip.isDisabled() === false &&
      await clip.isAdjustmentLayer() === false, '역재생, 비활성 클립과 조정 레이어는 지원하지 않습니다.');
    const item = ppro.ClipProjectItem.cast(await clip.getProjectItem());
    requireValue(item && await item.isOffline() === false && await item.isSequence() === false &&
      await item.isMulticamClip() === false && await item.isMergedClip() === false,
      '오프라인·중첩·멀티캠·병합 클립은 지원하지 않습니다.');
    const start = cutTicks(await clip.getStartTime(), frameTicks);
    const end = cutTicks(await clip.getEndTime(), frameTicks);
    const sourceIn = cutTicks(await clip.getInPoint(), frameTicks);
    const sourceOut = cutTicks(await clip.getOutPoint(), frameTicks);
    const speed = await clip.getSpeed();
    requireValue((speed === 1 || speed === 100) && end > start && end - start === sourceOut - sourceIn, '변속이나 맞지 않는 원본·시퀀스 길이는 지원하지 않습니다.');
    const path = await item.getMediaFilePath();
    const name = basename(path);
    let source = paths.get(path);
    if (!source) {
      const key = name.normalize('NFC').toLowerCase();
      requireValue(!names.has(key), '이름이 같은 서로 다른 원본을 구분할 수 없습니다.');
      names.add(key);
      source = {id: 'src' + (sources.length + 1), name};
      paths.set(path, source);
      sources.push(source);
    }
    cuts.push({sourceId: source.id, start, end, sourceIn, sourceOut});
  }
  cuts.sort((a, b) => a.start - b.start);
  requireValue(cuts.every((cut, i) => i === 0 || cuts[i - 1].end <= cut.start), '겹치는 컷은 지원하지 않습니다.');
  return {
    schema: 'cut-studio-premiere-picture-cuts-v1',
    ticksPerSecond: TICKS_PER_SECOND,
    ticksPerFrame: frameTicks,
    width, height, sources, cuts,
    exclusions: ['audio', 'captions', 'markers', 'effects', 'transforms', 'color', 'source-paths']
  };
}

async function saveActiveCuts(ppro, fileSystem) {
  const first = JSON.stringify(await readActiveCuts(ppro), null, 2) + '\n';
  const destination = await fileSystem.getFileForSaving('cut-studio-premiere-cuts.json', {types: ['json']});
  if (!destination) return false;
  requireValue(typeof destination.name === 'string' && /\.json$/i.test(destination.name), 'JSON 파일 이름만 사용할 수 있습니다.');
  const second = JSON.stringify(await readActiveCuts(ppro), null, 2) + '\n';
  requireValue(first === second, '저장 위치를 고르는 동안 컷 정보가 바뀌었습니다. 다시 시도하세요.');
  await destination.write(first);
  return true;
}

module.exports = {HandoffError, readActiveCuts, saveActiveCuts};
