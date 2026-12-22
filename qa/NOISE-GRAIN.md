# FX-10 · 노이즈 감소 및 고정 시드 그레인

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_noise_grain_browser.cjs
```

Mac mini의 실제 Chrome에서 합성 SDR 사진과 H.264 영상(1280×720, 30fps, 2프레임)을 검사합니다. 평탄한 회색에 ±12 밝기 잡음을 더하고, 다른 부분에는 폭 1픽셀의 고대비 수직선과 단일 밝은 픽셀을 배치합니다. 같은 원본을 효과 없이 먼저 내보낸 뒤, 노이즈 감소 75%에서 다시 내보냅니다. 디코딩 RGB의 회색 성분을 잡음 없는 기준과 대조하여, 평탄 영역과 세부 영역의 각 16×16 픽셀을 프레임마다 독립 채점합니다.

- 평탄 무늬의 기준 오차 RMS: 두 영상 프레임 모두 10.834 → 6.391, 약 41% 감소.
- 1픽셀 세로줄 영역의 기준 오차 RMS: 두 영상 프레임 모두 2.703 → 1.510. 이 고대비 무늬에서 세부 손실은 관찰되지 않음.
- 그레인 강도 80%, 시드 23으로 두 번 내보낸 영상은 두 프레임의 디코딩 RGBA가 동일. MP4 컨테이너 바이트 동일성을 뜻하지 않음.
- 스틸 PNG도 반복 렌더링 시 디코딩 RGBA 전체가 동일하며 투명 픽셀의 알파 유지. 시드를 24로 바꾸면 미리보기 패턴 변화. 저장했던 프로젝트를 다시 열면 시드 23의 미리보기 복원.
- 미리보기와 압축 출력은 같은 샘플 위치를 비교하되, MP4 압축 및 색 변환 허용 오차를 적용. 측정된 영상 노이즈 감소의 미리보기와 MP4 최대 차이는 8비트 기준 3. PNG의 표본 미리보기 일치도 별도 확인.

공간 기반 SDR 처리의 합성 샘플 검증입니다. 실제 센서 잡음 전반, 낮은 대비의 세부, 시간축 노이즈 제거, 움직이거나 크기를 조절할 수 있는 그레인, 긴 영상 처리, Adobe 효과 프리셋 호환은 증명하지 않습니다.

## 프레임마다 그레인 변경 (FX-10 부분 확장)

**노이즈 감소·필름 그레인 → 프레임마다 그레인 변경**을 켜면 같은
시드에서도 클립 첫 프레임을 0으로 세어 다른 패턴을 고릅니다. 재생 헤드를
되돌리거나 프로젝트를 다시 열어도 같은 프레임은 같은 패턴을 고릅니다.
옵션을 끄면 기존의 공간 고정 그레인과 저장 형식이 그대로입니다.

시퀀스와 같은 정수 프레임률의 호환 H.264 MP4/M4V를 일반 속도로
편집하는 동영상에 적용할 수 있습니다. 사진은 기존 고정 패턴만 유지합니다.
적용된 상태에서는 다른 배속으로 변경할 수 없으며, 안정화·전환·멀티캠과는
함께 저장하지 않습니다. 가져올 때 얻은 프레임률 정보로 지원 범위를
확인하므로 모든 VFR 원본의 프레임 일치를 보증하지 않습니다.
정확한 효과 프레임을 위해 동영상 출력의 영상 입력만 초 단위 위치부터
읽어 프레임을 정수로 배치하고, 음성 처리와 원본 파일은 바꾸지 않습니다.
In/Out 내보내기에서도 패턴 번호가 범위 시작으로 재설정되지 않습니다.

Mac Chrome 합성 확인: 시퀀스 시작 2번과 원본 In 3번에 배치된 5프레임에서
독립 정수 공식으로 계산한 색 별 64픽셀을 비교했습니다. 같은 프레임으로
재이동·재열기하면 값이 같고 각 프레임은 다른 패턴입니다. 디코딩 H.264
전체 결과와 실제 구간 PNG 3개에서도 같은 클립 상대 패턴이 나왔습니다.
PNG는 비교 지점당 오차가 8비트 기준 최대 2였으며 마스크 바깥 알파 0,
내부 255를 유지했습니다. H.264는 압축 특성상 더 큰 픽셀 차이가 있으며
화면 크기/스케일이 다른 모든 조건이나 센서 잡음 전반의 개선은 검증하지
않았습니다.

    PATH=/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin CUT_STUDIO_QA_LOOPBACK_ONLY=1 \
      nice -n 12 node qa/test_animated_grain_browser.cjs

## Local MCP: static film-grain settings (FX-10 partial)

`--enable-static-grain-preview` exposes read-only `preview_static_grain`.
`--approve-static-grain-copy SOURCE_ID CLIP_ID TRACK_ID GRAIN_AMOUNT
GRAIN_SEED REVISION` additionally exposes
`apply_approved_static_grain_copy` for a single exact edit in a separate
private project. Both settings are required integers: amount 0–100% and
seed 0–255. The existing enabled canonical static effect row keeps its
noise-reduction value; animation and ambiguous or complex stacks are
refused. Canonical mirror/posterize/gray companions retain values and
order. No original project, media, or other settings are written.

A real Mac Chrome three-frame synthetic 720p fixture retained denoise 23%
while changing grain 0%/9 to 80%/97. Native inspector and official SDK copy
were byte-identical after save/reopen, separately for decoded PNG and ProRes
4444. The flat gray patch went from one red-channel level to 39 in the PNG
and 42 in ProRes. The latter's first and third RGBA frames were identical,
confirming static behavior. PNG alpha remained unchanged, and 745,213
pixels differed by at least four RGB levels. Targeted official SDK tests
cover exact values, redacted errors, stale revision, one-shot write, and
animated-row refusal.
