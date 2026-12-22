# MSK-08: Track rotation and uniform scale
On a normal-speed rectangle or ellipse, place the mask over the visible marked target and choose **Track rotation and scale**. Ordinary translation tracking is unchanged. A native project preserves position, angle and scale trajectories; clearing tracking removes them. Split/trim and retime operations are blocked until the incompatible tracked geometry is cleared. Edit interchange refuses the tracked geometry instead of silently dropping it.

The tracker decodes grayscale at 6 Hz and samples a core within the initial mask. It compares normalized appearance over translation, clockwise angle and uniform scale, then refines the best candidate and rejects low contrast, poor matches or ambiguous distant matches. No partial application occurs when a sample is rejected. Intended for a single textured target with gradual relative movement: 0.67–6 s, aspect 0.5–2.4, relative angle within ±90° and scale 0.65–1.65, sampled then linearly interpolated. No perspective, independent axis scaling, re-identification after occlusion, or confidence/accuracy promise for real footage. Polygon and compound tracking are not covered. Render work is bounded to 90 million affected pixels; some long high-resolution clips cannot be exported with this option.

`node qa/test_mask_similarity_browser.cjs` runs an isolated actual Mac Chrome app with an asymmetric seeded test target. It tracks a known widening/rotating target, verifies native save/reopen and the alpha at four locations in a decoded transparent PNG from a nonzero timeline range, checks English control labels and rejects a textureless clip. It verifies the hard rectangle path; soft edges/ellipses share the same inverse geometry but were not independently compared here.

### 시작하기 전에 조건이 부족한 경우

회전·크기 추적을 시작할 수 없는 **원본 픽셀 부족**과 **화면 가장자리**
조건을 구분합니다. 첫 번째는 마스크를 조금 넓히거나 고해상도 원본을
고르고, 두 번째는 시작 위치를 영상 안쪽으로 옮겨 보세요. 이 두 조건은
프레임 분석 전에 판정하므로 아직 추적에 실패한 프레임이 있다는 뜻이
아닙니다. 이동 버튼이나 가짜 프레임을 표시하지 않으며, 기존의 실제
분석 실패 지점 이동은 그대로입니다. 어느 경우에도 키를 적용하거나
타임라인을 변경하지 않습니다. 추적 신뢰도 기준은 동일합니다.

`node qa/test_mask_similarity_browser.cjs --compact`는 격리된 Chrome에서
두 안내·이동 버튼 없음·저장 상태 보존과 기존 회전/크기 마스크의
ranged PNG 출력을 함께 확인합니다. `qa.test_mask_similarity_preflight`
에서는 두 조건 모두 FFmpeg를 호출하지 않는 것도 검사합니다.
