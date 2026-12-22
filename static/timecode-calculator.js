(() => {
  'use strict';
  const formats = Object.freeze({
    '23976-ndf': [24, 0], '2997-ndf': [30, 0], '2997-df': [30, 2],
    '5994-ndf': [60, 0], '5994-df': [60, 4],
  });
  function format(mode) {
    if (!Object.hasOwn(formats, mode)) throw new RangeError('format');
    return formats[mode];
  }
  function toLabel(index, mode) {
    const [nominal, drop] = format(mode);
    const ten = nominal * 600 - drop * 9;
    if (!Number.isSafeInteger(index) || index < 0 || index >= ten * 144) throw new RangeError('frame');
    const remainder = index % ten;
    const missed = drop * (9 * Math.floor(index / ten) +
      Math.max(0, Math.floor((remainder - drop) / (nominal * 60 - drop))));
    const count = index + missed;
    const seconds = Math.floor(count / nominal);
    const pad = n => String(n).padStart(2, '0');
    return [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60].map(pad).join(':') +
      (drop ? ';' : ':') + pad(count % nominal);
  }
  function toIndex(label, mode) {
    const [nominal, drop] = format(mode);
    const match = /^(\d{2}):(\d{2}):(\d{2})([:;])(\d{2})$/.exec(label);
    if (typeof label !== 'string' || !match || match[0] !== label || match[4] !== (drop ? ';' : ':')) throw new RangeError('label');
    const [hour, minute, second, frame] = [match[1], match[2], match[3], match[5]].map(Number);
    if (hour >= 24 || minute >= 60 || second >= 60 || frame >= nominal ||
        (drop && minute % 10 !== 0 && second === 0 && frame < drop)) throw new RangeError('label');
    const minutes = hour * 60 + minute;
    return ((minutes * 60 + second) * nominal + frame) - drop * (minutes - Math.floor(minutes / 10));
  }
  function nativeProjectBoundary(frame,mode,projectFps) {
    if (!['23976-ndf','2997-df','5994-df'].includes(mode) ||
        !Number.isSafeInteger(frame) || frame<0 || frame>=220000 ||
        format(mode)[0]!==projectFps) return null;
    // Exact ceil(frame*1001/1000) on matching nominal project clocks.
    return frame+Math.floor((frame+999)/1000);
  }
  if (typeof module !== 'undefined' && module.exports) {
    module.exports = {toLabel, toIndex, nativeProjectBoundary};
    return;
  }
  window.CutStudioTimecode=Object.freeze({toLabel,toIndex,nativeProjectBoundary});
  const node = id => document.getElementById('tc-calc-' + id);
  const dialog = node('dialog'), mode = node('mode'), frame = node('frame'), label = node('label');
  if(!dialog)return; // The isolated fractional editor only uses the exact conversion helpers.
  const language = {
    ko: ['타임코드 계산기', '원본 비율 · 표시 방식', '프레임 번호 (0부터)', '타임코드', '변환 →', '← 변환',
      '닫기', '프레임 번호와 타임코드만 변환합니다. 타임코드는 경과시간이 아닙니다. 프로젝트 FPS, 타임라인, 편집점, 내보내기는 바뀌지 않습니다.',
      '해당 모드의 24시간 범위 안에서 0 이상의 정수 프레임 번호를 입력하세요.',
      '이 모드에 맞는 타임코드를 입력하세요. 드롭프레임에서 건너뛰는 번호는 쓸 수 없어요.'],
    en: ['Timecode calculator', 'Source rate · display mode', 'Frame index (zero-based)', 'Timecode', 'Convert →', '← Convert',
      'Close', 'Converts frame indices and timecode labels only. Timecode is not elapsed time. Project rates, timeline edits, and exports are unchanged.',
      'Enter a nonnegative whole frame index within the 24-hour range.',
      'Enter a valid label for this mode. Skipped drop-frame labels are not valid.'],
  };
  const words = () => language[document.documentElement.lang === 'en' ? 'en' : 'ko'];
  let error = null;
  function validateMessage() { node('status').textContent = error === null ? '' : words()[error]; }
  function translate() {
    const w = words();
    ['open', 'rate-caption', 'frame-caption', 'label-caption', 'from-frame', 'from-label'].forEach((id, i) => {node(id).textContent = w[i];});
    node('heading').textContent = w[0];
    node('close').setAttribute('aria-label', w[6]);
    node('note').textContent = w[7];
    validateMessage();
  }
  function fromFrame() {
    try {
      if (!/^\d+$/.test(frame.value.trim())) throw new RangeError('frame');
      label.value = toLabel(Number(frame.value.trim()), mode.value);
      error = null;
    } catch {
      label.value = '';
      error = 8;
    }
    validateMessage();
  }
  node('open').addEventListener('click', () => { dialog.showModal(); frame.focus(); });
  node('close').addEventListener('click', () => dialog.close());
  node('from-label').addEventListener('click', () => {
    try { frame.value = toIndex(label.value.trim(), mode.value); error = null; }
    catch { frame.value = ''; error = 9; }
    validateMessage();
  });
  node('form').addEventListener('submit', event => { event.preventDefault(); fromFrame(); });
  mode.addEventListener('change', fromFrame);
  window.addEventListener('cutstudio:language', translate);
  translate();
  fromFrame();
})();
