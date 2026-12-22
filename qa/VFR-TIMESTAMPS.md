# MED-10 — Five-minute VFR source/preview/export audit

Run `node qa/test_vfr_timestamps_browser.cjs` on Mac Chrome for a diagnostic report. Set `REQUIRE_MED10=1` to make any one-frame acceptance miss fail the command. Run it again with `MED10_ALTERNATE=1 REQUIRE_MED10=1` for an independently timed second fixture. The strict command failed on 0.29.0 prior to the source offset correction.

The test generates a five-minute H.264/AAC fixture with alternating 33/83 ms source frame intervals, a magenta lead-in near the end, and cyan and 800 Hz audio appearing at exactly 299.500 s. It uploads using the editor, generates an actual proxy, samples original and proxy with Chrome at three timestamps, edits two adjacent 30 fps cuts using the app, saves and reopens the project, and decodes the actual 30-frame output. The second cut starts at timeline frame 15 with source In at 299.266667 s (between two source frames); the color/tone event should land at timeline frame 22.

Mac mini output (0.29.0, one synthetic asset):
- Original/proxy each contained 6,300 video frames; every displayed packet timestamp in the checked frame sequence matched without measurable difference. The audio cue in both decoded streams started at 299.49975 s.
- Chrome decoded matching red/magenta/cyan previews at 0.2667 s, 299.35 s and 299.56 s.
- The actual cut starts on frame 15, but the magenta-to-cyan edge was frame 20 (expected 22). Audio onset was 0.733 s (expected 0.733333 s), about 1.99 frames away from the video edge. **The 0.29.0 baseline does not pass the one-frame limit.**
- Independent post-seek rebasing causes the first surviving video frame (potentially later than Source In) to move to the cut start; later video events then move ahead relative to audio.

Correction: normal-speed video exports with nonzero Source In read up to 250 ms of preceding media and keep timestamps relative to the requested source point before sampling at the project rate. Audio from that input is trimmed by the matching amount. Retimed/frozen video and isolated MCP rendering retain their existing processing paths.

- First fixture after correction: visual cue at frame 22; audio at 0.733 s, for 0.010 frame of A/V difference.
- Independent fixture: source/proxy 5,787 frames with 17–133 ms source cadence and exact matching PTS. Previous magenta is correctly held at the in-between cut, followed by lime and cyan. The cyan cue appears at frame 21 as expected; audio at 0.69975 s gives approximately 0.008 frame of A/V difference.
- Existing CFR proxy-original full/range export, MOV/MXF multicam, and clip retime/freeze browser regressions pass.

These are synthetic H.264/AAC video and ordinary 30 fps MP4 cuts, not actual phone-native files, HEVC, fractional rates, intentional stream offsets, or gaps longer than the available preroll. Geometry and A/V beyond this tested scope are not guaranteed.

## Five-minute variable-duration source with a 700 ms late hold

    PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_vfr_long_hold_browser.cjs

Set REQUIRE_MED10_LONG_HOLD=1 to make the one-frame acceptance checks fail
the command. The ordinary command remains a diagnostic until this case
is fixed. It uses no user or external media and commits no fixture binary.

A separate neutral synthetic input has 3,926 displayed H.264 frames
(two B-frames enabled) and AAC at 44.1 kHz. Decoded PTS spacings vary from
8 ms to 700 ms. Two short cuts from this five-minute source are placed
adjacently in a 30 fps project through the actual Mac Chrome UI, then saved,
reopened and exported to H.264. The second source In is 299.333333 s.
The reference comes from independently pairing decoded source RGB with
its per-frame PTS, not from assuming average FPS or trusting a browser
seek. A last magenta frame at 298.900 s is still the correct image at
Source In; lime begins at 299.600 s. An independent cyan/800 Hz cue at
299.800 s checks late A/V alignment. Browser original and proxy are
also sampled against the same source decode.

Mac M1 Chrome baseline 0.62.0:

- Original and generated proxy match all 3,926 displayed PTS exactly.
  Chrome displays magenta at Source In on both; decoded source/proxy
  audio onset both measure 299.79975 s.
- The exported clip switches to the second cut at the correct timeline
  frame 15, but begins with lime instead of the held magenta. All eight
  required magenta frames (15–22) are missing; lime appears 8 frames
  ahead of its expected frame 23. This is localized export-frame
  selection failure, not a change in the cut position or a proxy glitch.
- Cyan appears at expected frame 29 and audio onset is 0.966375 s.
  Their alignment error is only 0.00875 frames. A single end-of-source
  audio check would therefore miss the eight bad visual frames.
- The source predecessor is 433.3 ms older than Source In, outside the
  renderer's current 250 ms read window; the ordinary route is consistent
  with seeking past that frame. No renderer is altered by this probe.

This deliberately difficult fixture is not the output of a native phone
or screen recorder. Research found an FFmpeg [iOS simulator reproduction
without a qualifying source file](https://trac.ffmpeg.org/ticket/10529)
and a [Chrome screen capture repro](https://github.com/trms/mediabunny-screen-capture)
that reports long source gaps, but neither supplied a provenance-verified
five-minute phone file and an independent A/V reference used here.
Phone-native acceptance remains open.

### Bounded displayed-predecessor correction

A normal-speed H.264 MOV/MP4/M4V cut now checks a bounded FFprobe decoded
display-timestamp interval when Source In could precede the available
250 ms context. The repair requires monotonically increasing decoded
PTS, a zero-based container and video stream, and both a predecessor
and a successor bracketing Source In. The workaround applies only if
the known predecessor is outside the original window and is no more
than two seconds old. It seeks an independent video decoder two
milliseconds **before that observed PTS** and reuses the original cut
clock. The original audio decoder seek, audio trim and mixing chain
are unchanged. An exact boundary and an ordinary short-gap predecessor
do not widen the seek. This is not a global extension of the preroll.

Each export allows at most 16 distinct probes, 512 demuxed packets per
probe, at most 1.5 seconds per probe and five seconds aggregate probing.
The probe decodes at most one video stream using the local format
whitelist. Unsupported media, invalid timestamps, a terminal gap with
no decoded successor, or timeout/budget exhaustion retain the legacy
path. This does not assert support for all camera timing, HEVC origins,
nonzero container offsets, unusually long GOPs, or arbitrary display
holds. No retimed or isolated MCP path is changed.

    PATH=/opt/homebrew/bin:/usr/bin:/bin python3 -B -m unittest qa.test_vfr_predecessor qa.test_video_frame_boundary qa.test_range_prefix
    PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 REQUIRE_MED10_LONG_HOLD=1 node qa/test_vfr_long_hold_browser.cjs
    PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 REQUIRE_MED10_LONG_HOLD=1 MED10_HOLD_VARIANT=exact node qa/test_vfr_long_hold_browser.cjs
    PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 REQUIRE_MED10_LONG_HOLD=1 MED10_HOLD_VARIANT=short node qa/test_vfr_long_hold_browser.cjs

With the correction, the late hold case exactly matches all 33 expected
decoded output frames: magenta is restored on frames 15–22, lime starts
at 23, cyan at 29, and AAC onset remains 0.966375 s (0.00875 frames from
the cyan cue). Exact source boundary 299.600 s and short-gap Source In
299.700 s also pass against the independently decoded source timestamp
oracle without using the additional decoder. These are generated tests;
actual recorder/phone acceptance is still unverified.

### Independent phone capture: 10.3587 s SDR HEVC compatibility preview

An independent original from [Immich's test media collection](https://github.com/immich-app/test-assets)
(the repository dedicates its assets to the public domain) is an unmodified
[Pixel 6 Pro camera MP4](https://github.com/immich-app/test-assets/blob/ee92ed3e9e209a07a8a6ed5e7f78e58f73f04034/videos/waterfall.mp4).
The file's camera provenance is described in the [sample distributor's
credits](https://wiseapps.com.au/sample-data/#phone-videos). Use the pinned
Immich original, not the distributor's resized derivative. The original is
56,464,866 bytes, SHA-256
`c75ae1775964d2e4844a640aff03246c4c971aed96ecb8970bed222966139ba7`;
no original, re-encode or location information is saved to the repository.

The clip is 4K SDR HEVC Main with AAC, 309 displayed frames, zero-based
container/video stream and 1/90000 source clock. Full decoded frame
spacing ranges from 32.144 to 66.700 ms; it is not assessed from the
nominal frame-rate header. On 0.71.0 the actual H.264 browser-compatible
derivative produced 309 frames but rewrote presentation timestamps on a
1/15360 clock. The maximum source-versus-preview frame timing error was
13.511 ms.

Supported zero-based H.264/HEVC MOV/MP4/M4V compatibility previews now pass
through the original presentation timestamps with independent encoder and
MP4 track timescales derived from the bounded numeric source clock. On the
Mac test this preserved **all 309 frame timestamps exactly** and Chrome
decoded and sought to the new derivative. The existing AAC start/duration
checks (<40 ms from source) and the original's exact byte hash passed. A
separate two-second generated VFR H.264 MOV matched all 44 timestamps.
Compatible direct files, optional proxy generation, the final export path,
HDR policy, nonzero-origin/unknown-clock handling and audio encoding are
unchanged.

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_phone_vfr_preview_browser.cjs
CUT_STUDIO_QA_LOOPBACK_ONLY=1 CUT_STUDIO_PIXEL6_VFR=/path/to/waterfall.mp4 \
  node qa/test_phone_vfr_preview_browser.cjs
```

This is **not** five-minute phone footage or a measured audiovisual event
sync claim: the original clip has no independent synchrony cue. A separately
inspected [native iPhone 12 Pro train sample](https://github.com/immich-app/test-assets/blob/ee92ed3e9e209a07a8a6ed5e7f78e58f73f04034/videos/train.mov)
(21.738 s, 1,229 VFR frames) is HLG HDR and out of the app's current normal
ingest profile; no iPhone HLG preview support is claimed. The existing
five-minute synthetic acceptance evidence remains separate.

### SDR HEVC의 오래 유지된 프레임에서 자르기 (MED-10 부분 지원)

0시작 MP4/MOV/M4V의 H.264뿐 아니라, 검증 가능한 일반 SDR HEVC 소스에서도 편집점 직전의 실제 보이는 프레임을 보존합니다. HEVC는 컨테이너 스트림과 조회한 실제 프레임 모두 BT.709 제한 범위·8비트 4:2:0을 나타내는 AVC와 별개인 HEVC Main `hvc1`/`hev1` 범위입니다. VFR의 긴 간격이 기존 0.25초 디코딩 준비 범위를 넘고 앞뒤 관측 타임스탬프가 결정되는 경우에만, 영상용 별도 디코더가 가장 가까운 과거 프레임을 읽습니다. 오디오 소스와 샘플 컷은 원래 경로를 그대로 씁니다. 검사 실패, 다른 색공간/HDR/미지정, 2초 초과 또는 자원 제한에 걸리면 이 특별 경로를 적용하지 않습니다. 영상 변환본의 시간축이나 소스 파일은 바뀌지 않습니다.

```sh
PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_hevc_vfr_held_browser.cjs
PYTHONPATH=. python3 -B -m unittest qa.test_vfr_predecessor
```

Mac Chrome에서 합성 8초 160×90 HEVC Main MOV(44.1kHz AAC)의 123개 원본/브라우저 미리보기 프레임 타임스탬프가 전부 일치했습니다. 6.9–7.6초 사이의 유지 프레임을 가로지르는 7.333초 소스 편집에서 이전판은 다음 녹색 프레임을 너무 일찍 썼지만, 새 버전의 컷은 원래 자홍색을 사용했습니다. 33개 최종 프로그램 프레임의 색을 소스 직접 디코딩 기준과 대조해 일치했습니다. 마지막 표식 영상 0.966667초와 음성 0.966375초 차이는 0.3ms 미만이며, 이전/새 출력의 디코딩 PCM은 전체 바이트가 동일했습니다. 5분 HEVC 실촬영·장시간 4K, HLG/PQ 및 다른 컨테이너까지 검증한 것은 아닙니다.

### WebM VP9/Opus 원본의 시계와 가변 프레임 컷 (MED-10 부분)

등록된 WebM의 0시작 1ms VP9 Profile 0, 8비트 BT.709 행렬 제한 범위 영상과
선택적인 단일 48kHz mono/stereo Opus를 지원합니다(최대 30초, 230,400픽셀,
보고된 프레임 속도 최대 240 fps). WebM의 Opus 패킷이 −7ms에서 시작해도
프라이밍을 제거한 첫 디코딩 샘플이 0이고, 각 후속 샘플 위치가 WebM의
1ms 반올림 오차 이내로 이어질 때에만 이 경로를 씁니다. HDR 신호나 다른
트랙 구성·기준은 기존 호환성 경로로 남습니다.

새로 만드는 호환 미리보기와 프록시는 VP9의 PTS가 하나도 밀리지 않도록
원래 기준을 사용하고, 변환 뒤 실제 프레임 패킷 시계가 맞지 않으면
결과를 사용하지 않습니다. 미리보기의 오디오는 새 AAC로 인코딩되므로
원본과 같은 바이트를 주장하지 않습니다. 지원되는 단순 1배속 MP4 컷은
범위가 정해진 비용 안에서 원본 VP9를 프레임 0부터 읽고, 컷 직전의 실제
프레임을 유지합니다. Opus는 초 단위 탐색 오차 대신 첫 디코딩 샘플부터
세어서 자릅니다. 누적 접두 프레임 비용을 넘기거나 효과·전환·배속·분리
오디오가 있는 경우 이 특별 컷 경로를 적용하지 않습니다. 원본 파일은
다시 쓰지 않습니다.

```sh
PATH=/opt/homebrew/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_webm_vfr_clock_browser.cjs
PYTHONPATH=. python3 -B -m unittest qa.test_webm_clock
```

독립 8초 160×90 WebM의 123개 원본 프레임 PTS가 호환 미리보기/프록시의
모든 PTS와 일치했고, Mac Chrome에서 두 경로의 7.333초 탐색에서 같은
유지 프레임을 표시했습니다. 저장·다시 열기 후 이전 버전은 다음 녹색
프레임을 일찍 표시했지만 새 버전은 원래 자홍색을 살렸습니다. 전체 MP4
33장과 구간 MP4의 18장 모두 직접 디코딩한 원본 시계의 기준과 일치했고,
마지막 영상·음성 표식 차이는 약 0.292ms였습니다. 5분 실촬영 전화기,
복합 효과, 일반 WebM 지원, 고해상도 검증은 별도입니다.
