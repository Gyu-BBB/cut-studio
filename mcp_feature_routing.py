"""Read-only feature-ID to actual local MCP mode routing, never an authorization."""
from typing import Literal
from typing_extensions import TypedDict
from mcp_capability_report import MODES,DEFAULT_TOOLS

# Feature IDs are the stable 1.0 specification IDs. This mapping is maintained
# explicitly: capability existence alone is not feature parity or proof.
# Tokens beginning @ select one default read-only tool, otherwise name a mode.
ROUTE_GROUPS={
 'UI':(
  'enable-workspace-topology','enable-locale-catalog','enable-locale-catalog','enable-workspace-resize',
  'enable-shortcut-route','enable-shortcut-profile','enable-workspace-plan','enable-effect-browser','enable-command-catalog'),
 'PRJ':(
  '@list_projects @get_timeline approve-new-project','enable-dirty-guard','approve-native-recovery-copy',
  'approve-missing-media-relink-copy','approve-project-package','approve-project-migration-summary','scope-project-effect-review'),
 'MED':(
  'approve-video-import','approve-png-import','approve-audio-import','approve-media-bin-assign-copy','approve-preview-recovery',
  'approve-short-proxy','approve-proxy-selection','approve-proxy-original-render','approve-proxy-batch',
  'approve-vfr-frame-map','enable-analysis-window','approve-source-technical','approve-png-sequence'),
 'CUT':(
  'approve-source-thumbnail','approve-av-assembly-copy','@preview_move_clip approve-move-copy approve-cross-track-move-copy',
  '@preview_trim @preview_trim_batch approve-trim-copy','@preview_split @preview_split_batch enable-split-copy-approval-preview approve-split-copy',
  'approve-ripple-delete-copy','approve-ripple-trim-copy','approve-sync-ripple-trim-copy','approve-trim-history-copy','approve-snap-placement',
  'approve-track-insert-copy approve-track-mute-copy approve-track-order-copy','approve-track-lock-copy approve-track-rename-copy approve-track-order-copy',
  'approve-shuttle-plan','@get_timeline_guides approve-marker-copy approve-marker-move-copy approve-marker-omit-copy approve-export-range-marks-copy',
  'approve-roll-copy approve-slip-copy approve-slide-copy','approve-video-clip-retime-copy','scope-native-nested-structure',
  'approve-source-insert-copy','approve-three-point-insert-copy','approve-av-detach-copy','approve-silent-reverse-copy','scope-native-fractional-clock'),
 'GFX':(
  'approve-title-text-copy','approve-title-size-copy approve-title-alignment-copy approve-title-spacing-copy approve-title-font-copy approve-title-color-copy',
  'approve-clip-position-copy approve-clip-scale-copy approve-clip-rotation-copy approve-clip-opacity-copy',
  'approve-brush-dab-add-copy','approve-brush-dab-remove-copy','approve-layer-blend-mode-copy','approve-group-brightness-copy',
  'approve-stamp-clone-copy','approve-srt-import-copy','approve-srt-export',
  '@get_track_states approve-track-mute-copy','approve-region-rectangle-fill-copy','approve-vector-rectangle-bounds-copy',
  'approve-solid-fill-color-copy','approve-linked-raster-source-copy','approve-brush-pressure','approve-image-outline-width-copy',
  'approve-caption-style-copy','approve-title-motion-recipe-copy'),
 'MSK':(
  'approve-edge-crop-copy','approve-mask-geometry-copy','approve-polygon-mask-add-copy','approve-native-mask-track',
  'approve-mask-extent-plan','approve-native-polygon-track','approve-mask-feather-copy','approve-native-similarity-track',
  'approve-compound-mask-add-copy','approve-mask-track-report','approve-track-alpha-add-copy'),
 'MOT':(
  'approve-position-keys-copy','approve-position-ease-copy','approve-motion-split-copy','approve-scale-keys-copy','approve-rotation-keys-copy',
  'approve-opacity-keys-copy','approve-position-bezier-copy','approve-brightness-keys-copy','approve-speed-curve-map'),
 'FX':(
  'approve-dissolve-copy','approve-video-fades-copy','enable-transition-catalog','approve-native-visual-preset',
  'approve-strict-frei0r-video-copy','approve-effect-order-copy','approve-gaussian-blur-copy','approve-directional-blur-copy',
  'approve-sharpen-amount-copy','approve-static-grain-copy','approve-chroma-key-copy','approve-privacy-mosaic-add-copy',
  'approve-highlight-glow-copy','approve-lens-amount-copy','approve-native-stabilization','approve-wipe-copy',
  'approve-spatial-transition-copy','approve-color-dip-copy','approve-motion-match-copy','approve-audio-crossfade-copy','approve-posterize-levels-copy'),
 'COL':(
  'approve-clip-brightness-copy','approve-color-controls-copy','approve-lut-detach-copy','approve-frame-luma-waveform',
  'approve-frame-rgb-parade','approve-sdr-exposure-copy approve-sdr-white-balance-copy','approve-rgb-curve-midpoint-copy',
  'approve-native-hdr-proof','approve-frame-histogram','approve-group-rgb-copy','approve-still-icc-proof'),
 'AUD':(
  'approve-track-gain-copy approve-clip-volume-copy','approve-audio-fades-copy','approve-clip-waveform',
  'approve-track-gain-copy approve-track-mute-copy approve-track-solo-copy','approve-clip-noise-reduction-copy approve-clip-audio-eq-copy',
  'approve-loudness-range-render-job','approve-clip-audio-eq-copy','approve-clip-compressor-copy approve-clip-limiter-copy',
  'approve-clip-dialogue-cleanup-copy','scope-apple-au-capability approve-fixed-vst3-copy approve-fixed-vst3-parameter-copy approve-audio-plugin-selection approve-vst3-preset-pair'),
 'MC':(
  'approve-multicam-alignment','approve-multicam-insert-copy','approve-multicam-audio-sync','approve-multicam-timecode-sync',
  'approve-multicam-fixed-audio','approve-multicam-angle-copy'),
 'OUT':(
  'approve-range-render-job','approve-4k-output-plan','scope-portrait-output-plan','approve-long-output-plan',
  'approve-range-render-job','enable-range-plan approve-range-render approve-range-render-job','approve-range-render-job',
  'approve-range-render-job','approve-native-output-preset','approve-range-render-job'),
 'XCH':(
  'approve-fcp7-relink-export','approve-fcp7-relink-import','approve-premiere-xml-comparison','approve-premiere-native-inventory approve-premiere-native-timing','approve-fcp7-title-gain','approve-psd-composite-import',
  'approve-still-psd-export','approve-psd-pixel-layers','approve-three-layer-psd approve-hidden-layer-psd approve-psd-bottom-first-preview approve-psd-bottom-first-export','approve-psd-structure approve-psd-vector-rectangle approve-psd-visible-title-copy approve-psd-bottom-first-preview approve-psd-bottom-first-export',
  'approve-aaf-offline-import','approve-aaf-offline-export','approve-edl-export','approve-offline-fcpxml-export','',
  'approve-psb-composite-import','approve-psd16-source-layer','approve-title-font-availability'),
 'PST':(
  'approve-native-visual-preset-import-copy','approve-native-visual-preset-release','approve-premiere-preset-diagnostic approve-premiere-preset-reference','',
  'approve-mogrt-declarations','approve-abr-layout','approve-atn-posterize','approve-grd-preview','approve-pat-layout',
  'approve-ase-palette','approve-cube-diagnostics','approve-visual-preset-batch'),
 'PLG':(
  'approve-effect-package-manifest','approve-premiere-uxp-manifest','approve-photoshop-uxp-manifest',
  'enable-frei0r-video-capability','approve-effect-package-policy'),
 'QA':(
  'approve-package-roundtrip-audit','approve-kdenlive-stock-stack-copy','approve-bounded-cut-preflight approve-chunk-checkpoint-status approve-chunk-checkpoint-action',
  'approve-offline-source-readiness approve-offline-assembly-readiness','approve-migration-acceptance approve-mlt-elementary-plan approve-mlt-native-profile-plan'),
}
ROUTES={f'{prefix}-{n:02d}':tuple(entry.split()) for prefix,records in ROUTE_GROUPS.items() for n,entry in enumerate(records,1)}
# Static feature labels and partial-coverage brief follow the checked-in 1.0
# specification; this module is intentionally not an Excel reader at runtime.
FEATURES={
    'AUD-01': ('트랙과 클립 볼륨','트랙·클립 게인'),
    'AUD-02': ('음량 페이드','일반 음향 페이드'),
    'AUD-03': ('타임라인 파형 표시','명시 승인된 짧은 단일 PCM 클립의 타임라인 파형 집계 조회; 320구간 네이티브 SVG 일치, 원음·경로 비반환.'),
    'AUD-04': ('트랙 믹서·피크 미터','솔로·음소거·게인'),
    'AUD-05': ('노이즈 감소·음성 EQ','저레벨 클립 잡음 감소와 승인된 3밴드 EQ 설정'),
    'AUD-06': ('라우드니스 정상화','720p30 MP4 ≤180 프레임, 목표 LUFS·트루 피크 승인 출력'),
    'AUD-07': ('파라메트릭 EQ','네이티브 3밴드 클립 EQ 정확 승인 사본'),
    'AUD-08': ('컴프레서·리미터 클립 설정','네이티브 클립 컴프레서·하드 피크 리미터 승인 사본'),
    'AUD-09': ('디에서·험 제거','네이티브 디에서 및 50/60Hz 험 제거 쌍 승인 사본'),
    'AUD-10': ('오디오 플러그인 VST3/AU','정확 saved scope 고정 Apple EQ/HiPass/Dynamics 로컬 worker 준비 상태와 격리 전제 조회. Mac 3개 native 작업창 일치; 미구성 시 처리 차단. 고정 및 선택형 4단계 VST3 gain은 별도 정확 승인 합성 PCM 복사본만 지원. 사전 해시 고정된 비공개 선택 번들 인벤토리 조회와 별도 정확 승인 V3P1 프리셋 쌍의 익명 상태 비교 지원. 실제 효과 적용과 일반 AU/VST3 호스트 미검증.'),
    'COL-01': ('밝기 조정','일반 클립 밝기'),
    'COL-02': ('대비·채도','기존 일반 클립 대비 50–150%·채도 0–200% 쌍'),
    'COL-03': ('표준 .cube 3D LUT','기존 등록 LUT 정확 ID 승인 사본에서 해제, 파일 보존'),
    'COL-04': ('휘도 파형','승인 단일 SDR 합성 프레임 휘도 파형 180×64 집계. Rec.709 컬러바 실제 Mac 스코프와 일치; 미태그/복잡한 색상 경계/HDR 차이 가능.'),
    'COL-05': ('RGB 퍼레이드','승인 단일 SDR 합성 프레임 RGB 퍼레이드 3×58×64 집계. Rec.709 컬러바 11,136셀 Mac 표시와 일치. 그 외 색소스/프로파일 일반화 미검증.'),
    'COL-06': ('노출·화이트밸런스·하이라이트','기존 SDR 색보정 노출·화이트밸런스 쌍 승인 사본'),
    'COL-07': ('RGB 곡선·색상 휠','기존 RGB 곡선 한 채널의 중간점 5–95% 승인 사본'),
    'COL-08': ('HDR/색공간 관리','승인된 짧은 HDR10 원본과 Rec.709 SDR 사본의 native 변환 재현 확인. Mac 6프레임, 사본 바이트·오디오 일치. HDR 편집/납품 미지원.'),
    'COL-09': ('벡터스코프·히스토그램','정확 승인된 짧은 8비트 SDR 한 프레임의 RGB 768개 히스토그램 집계. 실제 스코프와 일치, 벡터스코프·HDR 미지원.'),
    'COL-10': ('클립·조정 레이어 색보정 범위','기존 승인된 두 정지 트랙 그룹의 RGB 오프셋만 변경. 실제 Mac 저장·재열기 PNG 일치, 비대상 트랙 및 영역 외 전체 픽셀 유지.'),
    'COL-11': ('ICC·작업 색공간·소프트 프루프','승인된 작은 opaque P3/sRGB PNG의 native ColorSync 프루프 체크섬 조회. Mac proof 일치, 독립 P3 채널 ≤2 코드. 전체 ICC/CMYK 미지원.'),
    'CUT-01': ('소스 모니터 미리보기','승인 원본 1프레임'),
    'CUT-02': ('소스 In·Out 구간 삽입','승인 동기 영상/PCM 조립'),
    'CUT-03': ('클립 드래그 이동','동일 트랙 및 호환 트랙 이동, 승인 사본'),
    'CUT-04': ('왼쪽·오른쪽 트리밍','승인 단축 트림'),
    'CUT-05': ('재생 위치에서 분할','승인 단일 분할'),
    'CUT-06': ('선택 트랙 리플 삭제','승인 사본에서 단일 트랙 리플 삭제, 일반 후속 클립 ≤8'),
    'CUT-07': ('리플 트리밍','단일 트랙 오른쪽 끝 단축 리플 트림 및 일반 후속 클립 ≤8'),
    'CUT-08': ('연결 트랙 동기 리플','이미 동기 리플 켜진 1–3 트랙 명시 승인, 단축 후 최대 8 일반 클립 동기 이동'),
    'CUT-09': ('실행 취소·다시 실행','승인된 단일 일반 트림 전·후 저장본 whole relationship 확인 후 Undo/Redo 결과를 별도 UUID에 발행. Mac 30/19프레임·PCM 일치; live history 미지원.'),
    'CUT-10': ('프레임 스냅·스냅 전환','승인 저장 타임라인에서 explicit 후보/플레이헤드/줌과 스냅·Shift 입력의 magnetic frame 계획. Mac 실제 드래그 150/149/149 일치, 설정 변경 없음.'),
    'CUT-11': ('트랙 추가·음소거','음소거·빈 영상/음성 트랙 추가 및 같은 종류 빈 트랙 이동(승인 사본)'),
    'CUT-12': ('트랙 잠금·이름 변경·순서','정확 잠금·해제·이름 변경 및 빈 동일 종류 트랙 순서 변경'),
    'CUT-13': ('J/K/L 셔틀 탐색','승인 저장 일반 정수 타임라인과 explicit J/K/L 속도·경과시간 입력에 프레임/속도 계획. Mac 18키 단계와 정확 일치. 실제 playback 제어 없음.'),
    'CUT-14': ('마커·구간 표시','마커·내보내기 In/Out'),
    'CUT-15': ('롤·슬립·슬라이드 편집','롤·슬립·슬라이드'),
    'CUT-16': ('클립 배속·정지 프레임','승인 고정 배속·정지'),
    'CUT-17': ('중첩 시퀀스','보호된 저장 중첩 시퀀스의 정확한 리비전 구조, 구간·깊이·개수 익명 조회. Mac 작업창 동일, 미디어 열기/편집/렌더 미지원.'),
    'CUT-18': ('삽입 편집과 덮어쓰기 편집','기존 영상 하드컷 경계의 무음 등록 영상 삽입, 후속 일반 클립 ≤8'),
    'CUT-19': ('세 점 편집과 트랙 타깃','4점 중 정확 1점 계산 후 등록 무음 영상 기존 경계 삽입 승인 사본'),
    'CUT-20': ('링크 선택·영상/음성 분리','일반 영상 음성을 새 연결 트랙에 분리, 원본 사본 및 중복 음성 방지'),
    'CUT-21': ('가변 속도·역재생·광학 흐름','정상 짧은 무음 영상의 승인 사본 역재생. 실제 Mac H.264 출력 프레임 순서/PTS·PCM 일치. 속도 램프/광학흐름 미검증.'),
    'CUT-22': ('VFR·드롭프레임 타임코드 표시','승인 저장된 분수 프레임 워크벤치의 프레임/타임코드 읽기; 23.976 NDF/29.97 DF/59.94 DF. Mac 실제 저장/재열기 검증, VFR 원본 미지원.'),
    'FX-01': ('겹친 클립 디졸브','동일 트랙 기존 겹침의 일반 불투명 영상 디졸브 승인 사본'),
    'FX-02': ('화면 페이드 인·아웃','일반 영상·이미지 프레임 기반 페이드 인·아웃 승인 사본'),
    'FX-03': ('전환 효과 라이브러리','네이티브 전환 16종 한영 목록·프레임 범위·출력 제한 읽기 전용'),
    'FX-04': ('효과 프리셋 저장·재사용','지원 네이티브 시각 효과 스택 승인 비공개 프리셋 내보내기'),
    'FX-05': ('서드파티 플러그인','정확 승인 짧은 단일 고정 Frei0r Invert0r 복사본, strict macOS worker/원본 해시 필수; 실제 영상·PCM 일치와 편집 후 격리 보존. 일반 플러그인 미지원.'),
    'FX-06': ('효과 스택·순서·우회','기존 활성 샤픈·포스터화 두 효과 인접 순서 교체'),
    'FX-07': ('가우시안 블러','기존 Gaussian 블러 가로·세로 0–24 정수 강도 쌍 승인 사본'),
    'FX-08': ('방향성·방사형 블러','기존 방향 블러 각도 0–179도·길이 0–72 px 승인 사본'),
    'FX-09': ('샤픈·언샵 마스크','기존 샤픈 효과 강도 0–200 정확 승인 사본'),
    'FX-10': ('노이즈 제거·필름 그레인','기존 정적 필름 그레인 강도 0–100·시드 0–255 승인 사본'),
    'FX-11': ('색상 키와 스필 제거','기존 일반 크로마 키 색상·허용·소프트니스·스필 정확 설정'),
    'FX-12': ('모자이크·가림 효과','일반 정지 이미지에 새 고정 영역 프라이버시 모자이크만 추가. 기존 가림 수정·해제 불가. Chrome PNG/ProRes 출력과 일치.'),
    'FX-13': ('광선·글로우','기존 하이라이트 글로우 임계값·반경·강도 승인 사본'),
    'FX-14': ('왜곡·렌즈 보정','기존 렌즈 왜곡 강도 −30…+30 승인 사본'),
    'FX-15': ('흔들림 안정화','승인된 짧은 무음 native 정수 CFR 영상의 평행이동 안정화 분석 및 사본 저장. 합성 표식 RMS 29.27→0px, Mac 출력 6프레임 일치.'),
    'FX-16': ('와이프 전환','기존 같은 트랙 겹침의 네 방향 와이프·길이 승인 사본'),
    'FX-17': ('푸시·슬라이드 전환','기존 일반 같은 트랙 겹침 푸시·슬라이드 8개 방향, 정확 승인 사본'),
    'FX-18': ('딥투블랙·딥투화이트','기존 동일 트랙 겹침 딥투블랙·딥투화이트 승인 사본'),
    'FX-19': ('워프·모션 연결 전환','승인된 JPEG 정지 두 장의 제한된 기준점 모션 전환 적용. 실제 Mac 36프레임 일치, 중간점 정렬 확인. 자동 추적·영상 미지원.'),
    'FX-20': ('오디오 크로스페이드','동일 트랙 기존 겹침의 정확 gain/power 크로스페이드 승인 사본'),
    'FX-21': ('사진 필터 갤러리·실시간 비교','기존 포스터화의 색상 단계 2–32 승인 사본'),
    'GFX-01': ('한글 텍스트 레이어','일반 한영 제목 문구 정확 승인 교체(기존 문구 비공개)'),
    'GFX-02': ('제목 글꼴·정렬 세부 선택','일반 제목 크기·색·정렬·줄 간격·기본 글꼴, 색·정렬 승인 묶음'),
    'GFX-03': ('그래픽 레이어 변형','위치·크기·회전·불투명도'),
    'GFX-04': ('브러시·지우개 레이어','독립 투명 그림 레이어의 승인된 빈 영역에 한 개 48px 네이티브 붓 도장 추가. Mac 재열기 및 PNG 픽셀 일치, 기존 획/원본 보존.'),
    'GFX-05': ('브러시 획의 재편집','독립 투명 그림 레이어의 승인된 단일 붓 획만 삭제, 기존 다른 획과 원본 보존. Mac 재열기·PNG 일치. 하위 원본 없음.'),
    'GFX-06': ('레이어 블렌드 모드','일반 래스터 레이어 보통·곱하기·스크린·오버레이'),
    'GFX-07': ('레이어 그룹·조정 레이어','기존 정지 두 트랙 조정 그룹 밝기만 변경. 실제 Mac 저장·재열기 PNG와 일치, 비대상 영역 불변.'),
    'GFX-08': ('복제 스탬프·힐링','승인된 독립 기하 도형의 지정 원형 복제 스탬프 자식 레이어만 생성. Mac native/SDK PNG 일치 및 레이어 끄기 검증. 실제 사진/가림 제외.'),
    'GFX-09': ('SRT 자막 가져오기','정확 UTF-8 SRT 승인, 새 자막 트랙 가져오기 후 원본 유지'),
    'GFX-10': ('SRT 자막 내보내기','정확 승인된 모든 기존 자막 트랙의 비공개 SRT 출력'),
    'GFX-11': ('레이어 리스트·잠금·가시성','조회·가시성만'),
    'GFX-12': ('선택·영역 수정 도구','동일한 기존 사각형 채우기 색상만 승인 사본에서 변경. 저장 및 실제 PNG 일치, 범위·외부·원본 보존.'),
    'GFX-13': ('벡터 도형·펜 경로','승인 사본의 기존 채우기 사각형 위치·크기 수정. 픽셀 정렬 윤곽 한정; Mac 편집 및 재열기 결과 투명 PNG 일치.'),
    'GFX-14': ('조정·채우기 레이어','기존 불투명 단색 채우기 재색상 승인 새 미디어·프로젝트 사본'),
    'GFX-15': ('스마트 필터·스마트 오브젝트','승인 사본의 동일 크기 8비트 PNG 연결 원본 교체·복원; 필터·정적 변환 유지, 실제 PNG 비교 일치. 원본 파일 불변.'),
    'GFX-16': ('브러시 압력·경도·텍스처','승인된 독립 synthetic 투명 작품의 저장 획 압력·간격·질감·radius 기하 집계. Mac 모의 펜/마우스와 실제 PNG 경계 일치. 실물 태블릿 미검증.'),
    'GFX-17': ('레이어 스타일·블렌드 옵션','기존 래스터 외곽선 두께 1–16 px 승인 사본'),
    'GFX-18': ('자막 스타일·열린 자막 출력','기존 자막 트랙 전체 큐의 여섯 스타일 설정, 문구/시간 보존'),
    'GFX-19': ('타이포 모션 템플릿 편집','기존 기본 모션 제목 레시피와 정확 길이 교체 승인 사본'),
    'MC-01': ('수동 오프셋과 동기 미리보기','저장된 고정 리비전 멀티캠 그룹 2~4각도 수동 오프셋·컷 시간 읽기. 실제 Mac 미리보기와 출력 검증; 자동 동기화·편집 미지원.'),
    'MC-02': ('앵글 컷 삽입·내보내기','2각도 2~3개 전환의 초기 컷 목록을 승인 사본에 배치. Mac A→B→A 33프레임·PCM 일치, 재편집 그룹 유지.'),
    'MC-03': ('오디오 기반 자동 동기화','승인된 두 짧은 원본의 native 오디오 동기화 제안. 0.3초=9프레임 실제 UI/SDK 및 렌더 오디오 정렬 확인, 프로젝트 수정 없음.'),
    'MC-04': ('타임코드 기반 동기화','승인된 두 짧은 ProRes MOV의 실 컨테이너 타임코드·연속 프레임 검사 후 오프셋 조회. 6프레임 차이/30프레임 공통 실제 Mac 확인. MXF/DF 미지원.'),
    'MC-05': ('선택 앵글과 별도 고정 음성','저장된 정확 승인 멀티캠 고정 카메라/녹음기 오디오 구조 조회. 실제 Mac 영상 앵글 변경에도 고정 톤 유지 검증; 편집 미지원.'),
    'MC-06': ('재편집 가능한 멀티캠 묶음','기존 저장 멀티캠 컷 앵글 하나를 승인 사본에서 재선택. Mac 24프레임·고정 PCM 일치, 원본 불변. 초기 삽입 별도.'),
    'MED-01': ('영상 파일 가져오기','정확 SHA 승인·비공개 H.264 SDR MP4 등록 및 등록 ID 연결'),
    'MED-02': ('투명 PNG 가져오기','정확 SHA 승인·비공개 투명 RGBA8 PNG 등록 및 연결'),
    'MED-03': ('오디오 파일 가져오기','정확 SHA 승인·비공개 48kHz PCM16/24 WAV 등록 및 연결'),
    'MED-04': ('미디어 빈 검색·폴더','정확 승인 자산 1개 기존 폴더에 배정, 파일/타임라인 불변'),
    'MED-05': ('브라우저 호환 미리보기','기등록 320×180 ProRes 422 짧은 원본의 누락된 미리보기만 복구. 기존 미리보기 덮어쓰기 불가. Chrome 미리보기와 원본 출력 불변.'),
    'MED-06': ('프록시 생성','승인된 등록 320×180 30fps SDR H.264 ≤1초 프록시 생성, 원본·기존 프록시 불변'),
    'MED-07': ('프록시 전환','정확 승인 원본/프록시 SHA 기반 명시 toggle의 소스 선택 계획. Mac 원본→프록시→원본 실제 재생과 출력 원본 일치. 사용자 재생 설정 변경 없음.'),
    'MED-08': ('프록시 사용 중 원본 내보내기','정확한 승인 원본/프록시 SHA 지정, 짧은 720p30 단일 클립 구간 원본으로 내보내기. 실제 Mac 프록시 on과 영상·PCM 원본 일치, 원본 누락 거부.'),
    'MED-09': ('프록시 일괄 생성·취소','정확 승인 2항목 프록시 대기열, 명시 시작·대기 항목 취소·상태 확인. Mac 실제 프록시 사용/원본 출력 일치, 활성 항목 취소 거부.'),
    'MED-10': ('가변 프레임레이트·시간 기준','정확 승인 짧은 VFR H264 MP4/저장 클립에서 1~8 프레임 독립 컨테이너 시간 맵. Mac 8 query, 7 distinct callbacks ≤2µs 및 hold 일치. 실제 물리 sync/전체 출력 미검증.'),
    'MED-11': ('시간 코드·카메라 메타데이터','저장된 타임코드 조회'),
    'MED-12': ('ProRes·HEVC·MXF 원본 검사','정확한 저장 리비전과 등록 자산 ID의 기술 메타데이터 조회; Mac Chrome ProRes/HEVC 소스 정보와 일치. MXF 새 재생/출력 미검증.'),
    'MED-13': ('이미지 시퀀스 가져오기','명시 승인된 번호 PNG 2~4장, 24/30fps, 320×180 이하 원본 순서대로 등록. Mac 미리보기/재열기/MP4 검증, 기존 파일 불변.'),
    'MOT-01': ('X/Y 다중 위치 키프레임','승인 사본의 일반 정지 이미지 두 X/Y 위치 키를 선형 적용. 실제 Mac 수동 UI와 18 프레임 일치; 기존 애니메이션 미변경.'),
    'MOT-02': ('키별 이징','기존 두 위치 키의 네이티브 이징 모드만 승인 사본에서 조정. Mac 18프레임 및 예상 궤적 일치; 시간/위치 원본 불변.'),
    'MOT-03': ('클립 분할 시 위치 경로 유지','일반 정지 이미지 두 선형 위치 키를 분할 시 유지. 네이티브 정수 프레임 경계 오류 수정, 분할 전·수동·SDK 18프레임 일치.'),
    'MOT-04': ('크기 키프레임','정지 이미지 두 크기 키프레임 선형 적용. 실제 Mac UI 및 ProRes 18프레임 일치, 기존 애니메이션 미변경.'),
    'MOT-05': ('회전 키프레임','일반 정지 이미지 두 회전 키 선형 적용, Mac 실제 ProRes 18프레임과 비교 일치; 기존 애니메이션 불변.'),
    'MOT-06': ('불투명도 키프레임','단일 독립 PNG의 두 투명도 키프레임. Mac 투명 ProRes 18프레임 알파 일치. 기존 가림/다른 레이어 있는 프로젝트 제외.'),
    'MOT-07': ('베지어 곡선 편집기','기존 일반 두 위치 키의 베지어 핸들 4개 조정. Mac 수동 및 MCP 18프레임 일치; 위치·시간 보존.'),
    'MOT-08': ('효과 매개변수 키프레임','정지 PNG의 SDR 밝기 키 두 개를 승인 사본에 적용. Mac 18프레임 실제 출력과 독립 밝기 경로 확인; 플러그인 등 미지원.'),
    'MOT-09': ('시간 리매핑 곡선','승인된 일반 무음 CFR 영상의 저장 속도곡선에서 출력별 원본 프레임 맵 조회. Mac 실제 커스텀 곡선 18프레임 일치, 미디어 파일 검증 없음.'),
    'MSK-01': ('영상·사진 가장자리 크롭','기존 일반 클립 네 방향 가장자리 크롭 0–45% 승인 사본'),
    'MSK-02': ('사각형·타원 마스크','기존 비반전 정적 사각·타원 마스크 중심·폭·높이 정확 승인 사본'),
    'MSK-03': ('자유형 다각형 마스크','정적 3~6점 다각형 마스크 신규 추가. 기존 마스크 수정/제거 불가. Mac PNG/ProRes 알파 일치.'),
    'MSK-04': ('도형 마스크 자동 위치 추적','기존 마스크 없는 승인된 짧은 무음 영상에 새 사각형 위치 추적 추가. Mac 6프레임 RGBA 일치; 원본/기존 가림 변경 없음.'),
    'MSK-05': ('실촬영 추적 강건성','별도 보호 작업실의 정확 승인 저장 버전 독립 가로·세로 기하 read-only SDK 계획; 실제 Mac 별도 UI/ZIP 검증. 일반 편집/자동 추적/미디어 MCP 없음.'),
    'MSK-06': ('다각형 마스크 추적','기존 마스크 없는 승인 단순 무음 영상에 3~6점 새 다각형 마스크 및 native 평행이동 추적. Mac 출력 3프레임·오목 경계 일치, 원본 불변.'),
    'MSK-07': ('마스크 페더·반전','기존 정적 비반전 사각 마스크 페더 0–120 px'),
    'MSK-08': ('마스크 회전·크기 변화 추적','기존 마스크 없는 승인 무음 짧은 영상에 고정 직사각형 native 회전/크기 추적 추가. Mac 3프레임 일치 및 독립 34.50°/1.42배 검증.'),
    'MSK-09': ('베지어 경로·마스크 결합','기존 마스크 없는 독립 PNG의 새 두 베지어 경로 교차 마스크 추가. Mac RGBA 720×720 전체 일치, 기존 가림 변경 없음.'),
    'MSK-10': ('프레임별 추적 경로 수정','저장된 사각형 선형 추적 키 및 수동 보정 후 유효 중심 읽기. Mac 12프레임 픽셀 위치 일치; 편집/미디어 읽기 없음.'),
    'MSK-11': ('색상 키·알파 매트','독립 두 PNG 트랙에서 이미 숨겨진 별도 매트 소스의 알파 추가. Mac 3프레임 RGBA 일치; 기존 마스크/가림 수정 없음.'),
    'OUT-01': ('1080p H.264/AAC MP4','승인된 1080p30 H.264/AAC 비공개 async 출력 최대 1초. 실제 native server/SDK 18프레임·28,800 PCM sample frame 일치; 장시간 MCP 미검증.'),
    'OUT-02': ('가로 4K MP4','정확 승인 saved 4K 가로 MP4 padding, 기하, 시간/프레임 계획. Mac 실제 H264 3840x2160/60fps 선택 일치. 자원 보류로 MCP 4K 렌더 미실행.'),
    'OUT-03': ('세로 4K 및 프레임레이트 조합','정확 승인 saved 2160x3840 30/60 세로 4K whole profile, geometry/cadence 계획. Mac MP4/HEVC/alpha MOV 설정 일치. 실제 렌더 미실행.'),
    'OUT-04': ('긴 4K 편집·렌더 성능','정확 승인 saved whole timeline native duration/frame/output caps 계산. 600s 4K30 18,000 프레임 계획, Mac 짧은 24fps 출력 일치. 장시간 MCP 렌더 미지원.'),
    'OUT-05': ('ProRes·HEVC 출력','720p30 ProRes422 ≤2초·4444 ≤1초'),
    'OUT-06': ('구간 내보내기','승인 MP4/WAV ≤10초·ProRes422 ≤2초·투명 4444 ≤1초'),
    'OUT-07': ('내보내기 대기열 취소','승인 작업 진행·취소'),
    'OUT-08': ('투명 배경·알파 출력','720p30 ProRes4444 투명 MOV ≤1초 승인 작업'),
    'OUT-09': ('출력 프리셋 가져오기·실행','승인된 자체 v4 프리셋 소프트웨어 H.264/AAC 720p30 짧은 구간 렌더. Mac 6프레임·PCM 일치. 다른 형식·Adobe EPR 미지원.'),
    'OUT-10': ('스틸·이미지 시퀀스 출력','승인 PNG 1프레임'),
    'PLG-01': ('컷 스튜디오 자체 효과 SDK','승인된 설치 내장 선언형 효과 패키지 활성·필터·익명 조절 범위 읽기. Mac native UI 설치·활성화 및 PNG 효과 증거; 외부 실행 없음.'),
    'PLG-02': ('Premiere UXP 플러그인 호환 평가','승인된 작은 Premiere UXP v5 manifest 선언·권한 유형 읽기. Mac native 비실행 검사와 SDK 일치; Adobe host 실행/설치 미지원.'),
    'PLG-03': ('Photoshop UXP 플러그인 호환 평가','승인된 작은 Photoshop UXP v4/v5 선언 및 제한된 권한 유형 읽기. Mac actual native inspector와 SDK 일치; Photoshop 실행/설치 미지원.'),
    'PLG-04': ('네이티브 영상 효과 플러그인','고정 Invert0r 영상 효과의 native 등록 및 격리 전제·입력 제약 읽기. Mac missing/verified/rejected/recovered 상태 일치; MCP 워커 실행 없음.'),
    'PLG-05': ('플러그인 권한·격리·충돌 복구','승인된 native 선언형 효과 패키지의 권한/코드/외부 참조 사전검사. Mac 5종 거부·수정본 확인 요구 및 SDK 6종 일치; 외부 실행/OS 격리 인증 없음.'),
    'PRJ-01': ('프로젝트 저장·재열기','저장본 조회·승인 사본·고정 720p30 빈 프로젝트 생성'),
    'PRJ-02': ('미저장 변경 경고','정확 native 이벤트 래치 미저장 경고를 explicit sequence로 예측. Mac 14개 edit/undo/save/cancel/reload 일치, 제목 입력창 overlap 실제 UI 수정. Live 상태 미접근.'),
    'PRJ-03': ('자동 저장·복구 사본','소유자 전용 자동저장 사본과 저장본 리비전 일치 확인 후 기존 클립 이름·시간 편집만 승인 새 프로젝트로 복구; 원본 불변. 실제 Mac Chrome 복구와 영상 30프레임·PCM 일치.'),
    'PRJ-04': ('누락 미디어 다시 연결','누락 일반 MP4 1개를 명시 승인 호환 등록 원본 ID로 재연결'),
    'PRJ-05': ('미디어 포함 프로젝트 패키지','정확 프로젝트+등록 MP4 1개 원본 SHA 승인 비공개 ZIP 출력'),
    'PRJ-06': ('프로젝트 버전 이전·호환 검사','승인된 작은 legacy schema1 asset-free 제목 native migration 진단. Mac 실제 3종 보고·네이티브 복사본 저장/재열기 일치. 다른 스키마/리소스 미지원.'),
    'PRJ-07': ('작업 복구·검수 리포트','정확 저장 리비전의 효과 호환성 기술 집계 읽기 전용'),
    'PST-01': ('자체 프리셋 파일 가져오기','승인된 작은 자체 .cutpreset.json 단일 포스터화 프리셋을 새 프로젝트 사본에 적용. Mac native 파일 가져오기와 설정·PNG 일치.'),
    'PST-02': ('자체 프리셋 파일 내보내기','승인된 native 자체 효과 프리셋 개정 번호·소수점 가우시안 반경 저장. Mac 다운로드 바이트·재적용 PNG 일치.'),
    'PST-03': ('Premiere 효과 프리셋 가져오기','승인된 작은 Premiere .prfpset native 진단에서 알려진 효과 식별·미지원/매개변수 개수만 확인. Mac picker 4건 일치. raw 단위 미검증, 효과 적용 없음.'),
    'PST-04': ('Premiere 효과 프리셋 내보내기','No verified MCP route in the feature specification.'),
    'PST-05': ('MOGRT 가져오기 및 재편집','승인된 작은 MOGRT 선언에 native 제목·불투명 swatch·미지원 control 집계. Mac 수동 가져오기·재편집 PNG 검증. Adobe 원본 템플릿/SDK 생성 미지원.'),
    'PST-06': ('Photoshop 브러시 ABR 가져오기','승인된 작은 단순 ABR geometric tip의 크기·간격·보이는 범위 읽기. Mac 빈 캔버스 적용·재열기 알파 정확. MCP 설치 없음.'),
    'PST-07': ('Photoshop 액션 ATN 가져오기','승인된 단순 ATN에서 단일 native 포스터화 선언 읽기. Mac 사용자 직접 적용 후 PNG 값 확인, MCP 실행·등록 없음.'),
    'PST-08': ('그라디언트 GRD 가져오기','승인된 작은 단순 GRD RGB/알파 두 정지점과 적용 기하 읽기. Mac 실제 90°/80% PNG 일치. MCP 등록·Photoshop 미지원.'),
    'PST-09': ('패턴 PAT 가져오기','승인된 작은 단순 RGB8 PAT 타일 크기·반복 결과 조회. Mac native 실제 144 RGBA 픽셀 일치. MCP 등록 미지원.'),
    'PST-10': ('스와치 ASE 가져오기','승인된 작은 ASE 1.0 RGB 색상값만 원래 순서대로 조회. Mac 네이티브 팔레트 적용·재열기 확인; MCP 등록 없음.'),
    'PST-11': ('LUT .cube 외부 라이브러리 관리','승인된 작은 3D CUBE의 격자와 한 RGB 변환값 진단. Mac 실제 적용 PNG 세 값과 ≤2단계 일치; MCP 라이브러리 등록 없음.'),
    'PST-12': ('일괄 설치·업데이트·누락 진단','승인된 6개 이하 자체 프리셋 텍스트 묶음의 유효·거절 및 LUT 누락 진단. Mac picker 2통과/4거절 일치; 설치 없음.'),
    'QA-01': ('대표 작업 왕복 검수','정확 승인 native portable ZIP manifest/원본 및 복원 saved project 구조 검사. Mac 실제 2source 2track 3clip roundtrip 12프레임·PCM 정확. MCP는 미디어 추출/디코딩 안 함.'),
    'QA-02': ('효과 프리셋 재현성 검증','승인된 데이터 전용 Kdenlive stock XML의 고정 좌우 반전/RGB 교환/상하 반전 스택을 일반 정지 사본에 적용. Mac 전체 RGBA 일치; 외부 플러그인/엔진 미실행.'),
    'QA-03': ('대량 미디어·장시간 성능 회귀','승인 저장 하드컷 타임라인의 정확한 native HEVC 출력 구조 적격성 preflight. Mac eligible/noneligible 90프레임 출력 경로 확인. 하드컷 preflight는 미디어 인증/자원/전체 4K 실행 없음. 별도 명시 승인 720p 3초 체크포인트 상태·한 구간·최종 결합 경로, 4K 제외.'),
    'QA-04': ('의존성 없는 오프라인 실사용','승인된 native v2 오프라인 ZIP digest/무결성 및 현 커밋 소스 동일성 읽기. Native CLI 빌드·SDK 검사, 비공개 조립 폴더 digest/전체 파일 동일성 및 정적 검증 영수증 일치. 실행/독립 런타임·라이선스 미검증.'),
    'QA-05': ('이관 승인과 예외 처리','명시 승인 native EDL 이전 수락 항목 보존·손실 경고 확인. 실제 Mac 화면 3경고와 일치. 별도 승인 elementary MLT 선언 원본별 익명 길이 및 집계 시간 진단; 소스·호스트 검증 없음. 사용자 승인/외부 호스트 없음.'),
    'UI-01': ('미디어·모니터·타임라인·속성 한 화면','실제 native 4패널 topology/ARIA와 시각 순서를 명시 viewport/profile에서 확인. Mac 7배치와 일치. 실제 현재 UI/사용자 상태 접근 없음.'),
    'UI-02': ('최초 실행 한국어','공유 native 한국어 기본 로케일·고정 UI 16개 라벨 읽기. Mac 새 browser 한국어 기본·잘못된 저장값 복구 일치, 현재 설정 읽기/쓰기 없음.'),
    'UI-03': ('영어 즉시 전환 및 기억','공유 native KO/EN 선택 및 고정 라벨, 로컬 브라우저 유지 조건 조회. Mac 영어 선택 재열기 및 한국어 복귀 검증. MCP는 실제 설정을 변경하지 않음.'),
    'UI-04': ('작업 영역 크기 조절','명시적 창 크기/신규 숫자 프리셋/패널 드래그에 shared native clamp·최소최대·좌우 반전/활성 계산. Mac 실제 5 pointer 조건 일치; user 설정 변경 없음.'),
    'UI-05': ('기본 편집 단축키','명시적 기본 키 바인딩과 focus/modifier/IME 문맥으로 native keydown 경로 예측. Mac 21개 실제 입력/guard 일치. 명령 실행 없음.'),
    'UI-06': ('단축키 변경·검색','native 한·영 단축키 12행 검색 및 explicit 기본/프로필 바인딩 제안 검증. Mac 충돌·예약키 거부 및 별도 브라우저 재열기 일치. 사용자 설정 변경 없음.'),
    'UI-07': ('작업 공간 프리셋','명시적 native 업무 공간 edit/color/audio/graphics/custom과 창 크기 입력에 레이아웃 계획. Mac 7조건 실제 CSS/패널 일치; 설정 적용 없음.'),
    'UI-08': ('효과 브라우저 검색·즐겨찾기','native 효과 패널의 한·영 이름/축약 별칭 및 caller-declared 즐겨찾기 필터 검색. Mac 27조건 일치. 실제 즐겨찾기 변경/효과 적용 없음.'),
    'UI-09': ('명령 검색 및 키보드 접근성','네이티브 한·영 명령/효과 목록을 explicit 활성 컨트롤 문맥으로 검색. Mac 실제 명령 선택기 19조건 일치. 사용자 미디어·명령 실행·설정 변경 없음.'),
    'XCH-01': ('FCP 7 XML 컷 내보내기','승인된 짧은 단일 소스 네이티브 FCP7 XML 컷/연결 AAC를 비공개 익명 재연결 파일로 출력. Mac 일반 XML과 시간·구조 일치; Adobe 실호스트 미검증.'),
    'XCH-02': ('FCP 7 XML 컷 가져오기','승인 canonical FCP7 익명 재연결 XML과 등록 원본에서 신규 편집 가능한 영상/음성 링크 프로젝트 생성. Mac 일반 가져오기 8프레임+PCM 일치. Adobe 실호스트 미검증.'),
    'XCH-03': ('Premiere 앱에서 XML 왕복','승인된 엄격한 무음 하드컷 FCP7 XML 두 문서의 선언 메타데이터 비교. 컷/소스 구간·트랙·마커·소스 정합 여부만 반환. 실제 Premiere 호스트, 미디어·프레임 검증 미지원.'),
    'XCH-04': ('네이티브 .prproj 직접 교환','승인된 단일 .prproj 일반 영상·음성 참조 개수와 선언된 tick 인·아웃, 시퀀스 유리수 프레임 속도, 익명 미연결 미디어를 별도 모드로 진단. 고정 CC0 표본에서 확인; 실제 소스 오프셋/효과/미디어/네이티브 교환 및 호스트 미검증.'),
    'XCH-05': ('XML 제목·효과 교환','승인된 합성 제목+짧은 mono PCM gain native FCP7 XML 비공개 출력. Mac 원본 및 두 reimport 8프레임·PCM 일치. Adobe host/임의 제목 효과 미지원.'),
    'XCH-06': ('PSD 합성 이미지 가져오기','승인된 512px 이하 비압축 평면 RGB8 PSD를 native PNG 등록; Mac 일반 import 및 PNG 전체 픽셀 일치. Photoshop·ICC/레이어 미지원.'),
    'XCH-07': ('현재 프레임 PSD 저장','승인된 1~2개 등록 정지 PNG의 현재 프레임을 비공개 레이어 PSD로 저장. 실제 Mac PSD 바이트 일치 및 레이어 좌표/픽셀 독립 확인. Photoshop 호스트 미검증.'),
    'XCH-08': ('개별 PSD 픽셀 레이어 가져오기','승인된 작은 PSD1 RGB8 일반 픽셀 레이어 1~2개를 새 편집 가능 트랙으로 불러오기. Mac 재열기 PNG·개별 위치·숨김 일치. Photoshop/3개 이상/MP4 미검증.'),
    'XCH-09': ('레이어드 PSD 내보내기','승인된 3개 합성 PNG 레이어 위치·불투명도·활성 상태 반영 private PSD 출력. 별도 명시 승인 시 숨긴 1개 픽셀 레이어 보존(숨겨도 픽셀은 파일에 남음). 기본 출력은 숨긴 레이어 생략. Photoshop host 미검증.'),
    'XCH-10': ('PSD 텍스트·마스크·스마트 오브젝트','승인된 작은 RGB8 PSD 구조의 text/smartObject/raster/vector mask marker 개수 진단. Mac native 보고 일치, 평면 합성·불투명도 편집 검증. 안전한 고정 사각형 벡터 마스크 복사 및 독립 검증된 visible synthetic plain text의 별도 native 제목 사본(기존 typography 보존 안 됨)을 정확 승인. 실제 editable Photoshop 미지원.'),
    'XCH-11': ('AAF 가져오기','승인된 오프라인 AAF 25fps 그림 및 음성 한 컷을 등록 원본에 재연결해 새 프로젝트 저장. Mac 13프레임+PCM 일치. 외부 호스트 미검증.'),
    'XCH-12': ('AAF 내보내기','승인된 25fps 짧은 그림/PCM 컷을 locator/essence 없는 비공개 AAF 출력. Mac 원본/native/SDK 재가져오기 13프레임+PCM 일치. 외부 Avid/Adobe 미검증.'),
    'XCH-13': ('EDL CMX3600 읽기·쓰기','승인된 단일 무음 하드컷 NDF 프로젝트의 CMX3600 EDL 비공개 출력. 원본 경로/이름 비공개, native 25fps 두 컷/빈 구간 일치.'),
    'XCH-14': ('현행 FCPXML 읽기·쓰기','승인된 단일 무음 컷의 비공개 FCPXML 1.14 익명 오프라인 URI로 내보내기. Mac 기본 내보내기 타이밍·2프레임 갭 일치; Final Cut 호스트 미검증.'),
    'XCH-15': ('Premiere 네이티브 역방향 저장','No verified MCP route in the feature specification.'),
    'XCH-16': ('PSB 대형 문서 가져오기','승인된 작은 평면 PSB v2 raw/PackBits RGB8 native PNG 등록. Mac 재열기 전체 픽셀 일치; 대형/다층/Photoshop 미검증.'),
    'XCH-17': ('PSD 색심도·ICC·블렌드 왕복','승인된 작은 RGB16 PSD 원본 레이어의 native PNG16 proof 저장, 정확 sRGB/P3 ICC·RGBA16·좌표 불투명도 및 숨김 정보. Photoshop/32비트/편집 합성 미검증.'),
    'XCH-18': ('외부 폰트 가져오기·누락 처리','승인된 저장 제목의 native 고정 시스템 글꼴 사용 가능/누락 확인. 실제 Mac 누락 출력 거부 및 사용자 직접 대체·PNG 검증; 외부 글꼴 설치 미지원.'),
}

UNLINKED=frozenset(('XCH-15','PST-04'))

class FeatureSummary(TypedDict):
    featureId: str
    name: str
    coverage: Literal['partial','unlinked','unmapped']
    scope: str

class FeatureRoute(TypedDict):
    startupFlag: str|None
    tools: list[str]
    access: str
    requiresExactOperatorApproval: bool
    startupArguments: list[str]
    opensMedia: bool
    scope: str

class FeatureRoutingList(TypedDict):
    kind: Literal['local_mcp_feature_index']
    schemaVersion: Literal[1]
    target: Literal['1.0']
    grantsApproval: Literal[False]
    fullCoverage: Literal[False]
    features: list[FeatureSummary]

class FeatureRoutingResult(TypedDict):
    kind: Literal['local_mcp_feature_route']
    schemaVersion: Literal[1]
    target: Literal['1.0']
    grantsApproval: Literal[False]
    featureId: str
    name: str
    coverage: Literal['partial','unlinked','unmapped']
    scope: str
    modesAreExclusive: Literal[True]
    routes: list[FeatureRoute]


def _summary(feature_id):
    name,scope=FEATURES[feature_id]
    return dict(featureId=feature_id,name=name,coverage='partial' if ROUTES.get(feature_id) else 'unlinked' if feature_id in UNLINKED else 'unmapped',scope=scope)


def feature_index():
    return dict(kind='local_mcp_feature_index',schemaVersion=1,target='1.0',grantsApproval=False,
                fullCoverage=False,features=[_summary(i) for i in sorted(FEATURES)])


def _actual_modes():
    return {r[0]:dict(startupFlag=r[0],tools=list(r[1]),access=r[2],requiresExactOperatorApproval=r[3],
                      opensMedia=r[4],scope=r[5]) for r in MODES}


def feature_route(feature_id,startup_arguments):
    """Return selected actual modes plus exact ordered parser metavariables.

    Caller may not turn lookup into approval or run any mode. Unknown or stale
    source mapping raises without echoing the untrusted identifier.
    """
    if feature_id not in FEATURES:raise ValueError('UNKNOWN_FEATURE_ID')
    modes=_actual_modes()
    routes=[];seen=set();default=[]
    for token in ROUTES.get(feature_id,()):
        if token.startswith('@'):
            tool=token[1:]
            if tool not in DEFAULT_TOOLS:raise ValueError('STALE_FEATURE_ROUTING')
            default.append(tool);continue
        flag='--'+token
        if flag not in modes or flag not in startup_arguments:raise ValueError('STALE_FEATURE_ROUTING')
        record=modes[flag]
        # Read-only alternative is valid only when its entire additional tool
        # set is already present in this exact copy-mode's explicit tool set.
        if record['access']=='approved_copy_only':
            for alternative,row in modes.items():
                if (alternative.startswith('--enable-') and row['access']=='read_only' and
                    row['tools'] and set(row['tools'])<=set(record['tools']) and alternative not in seen):
                    if alternative not in startup_arguments:raise ValueError('STALE_FEATURE_ROUTING')
                    routes.append({**row,'startupArguments':startup_arguments[alternative]})
                    seen.add(alternative)
        if flag not in seen:
            routes.append({**record,'startupArguments':startup_arguments[flag]})
            seen.add(flag)
    if default:
        routes.insert(0,dict(startupFlag=None,tools=default,access='read_only',requiresExactOperatorApproval=False,
                            startupArguments=[],opensMedia=False,scope='Saved metadata or eligible nonmutating edit preview; no live browser state or edits.'))
    return dict(kind='local_mcp_feature_route',schemaVersion=1,target='1.0',grantsApproval=False,modesAreExclusive=True,
                **_summary(feature_id),routes=routes)
