/* Cut Studio UI translations. Project content stays in its original language. */
window.CutStudioLocale = (() => {
  'use strict';
  const english = {
  "글로우 렌더링 한도를 넘었어요. 효과가 걸린 클립 길이, 개수 또는 해상도를 줄이세요.": "Glow rendering exceeds the limit. Shorten affected clips or reduce their count or resolution.",
  "결합 마스크는 교환 형식으로 보존할 수 없어요. 합성 출력 형식을 사용하세요.": "This exchange format cannot preserve compound masks. Use a rendered output.",
  "결합 마스크 렌더 크기 한도를 넘었어요.": "Compound mask size exceeds the render limit.",
  "사진 흑백·엠보스는 교환 형식으로 보존할 수 없어요. 합성 출력 형식을 사용하세요.": "This interchange format cannot preserve photo grayscale or emboss. Export a flattened render instead.",
  "사진 필터 렌더 한도를 넘었어요. 크기나 개수를 줄이세요.": "Photo filter rendering budget exceeded. Reduce affected dimensions or clip count.",
  "노이즈·그레인은 교환 형식으로 보존할 수 없어요. 합성 출력 형식을 사용하세요.": "This interchange format cannot preserve noise reduction or grain. Export a flattened render instead.",
  "노이즈·그레인 렌더 한도를 넘었어요. 효과가 걸린 길이, 개수 또는 해상도를 줄이세요.": "Noise and grain rendering budget exceeded. Reduce the affected duration, number of clips, or resolution.",
  "렌즈 효과는 교환 형식으로 보존할 수 없어요. MP4 또는 다른 합성 출력 형식을 사용하세요.": "This interchange format cannot preserve lens distortion. Export a flattened render instead.",
  "렌즈 효과 렌더링 한도를 넘었어요. 효과가 걸린 길이, 개수 또는 해상도를 줄이세요.": "Lens rendering budget exceeded. Reduce the affected duration, number of clips, or resolution.",
  "글로우는 교환 형식으로 보존할 수 없어요. MP4 또는 다른 합성 출력 형식을 사용하세요.": "This interchange format cannot preserve glow. Export MP4 or another flattened render instead.",
  "모자이크가 효과 스택 한도(8개)를 벗어나 적용할 수 없어요.": "Mosaic is outside the eight-effect stack limit and cannot be applied.",
  "모자이크 렌더링 한도를 넘었어요. 효과가 걸린 클립 길이, 개수 또는 해상도를 줄이세요.": "Mosaic rendering exceeds the limit. Shorten affected clips or reduce their count or resolution.",
  "모자이크는 교환 형식으로 보존할 수 없어요. MP4 또는 다른 합성 출력 형식을 사용하세요.": "This interchange format cannot preserve mosaic. Export MP4 or another flattened render instead.",
  "미리보기에서 모자이크를 적용하지 못해 해당 클립을 가렸어요. 정확한 결과는 합성 내보내기로 확인하세요.": "Mosaic preview failed, so this clip is hidden. Verify the result with a flattened export.",
  "혼합 모드": "Blend mode",
  "보통": "Normal",
  "곱하기": "Multiply",
  "스크린": "Screen",
  "오버레이": "Overlay",
  "혼합 모드는 이미지 클립에서만 사용할 수 있어요.": "Blend modes are only available for image clips.",
  "혼합 모드가 지정된 이미지와 전환을 함께 내보낼 수 없어요. 혼합을 보통으로 바꾸거나 전환을 제거하세요.": "Blend modes cannot be combined with a transition on the same image. Choose Normal or remove the transition.",
  "혼합 모드 렌더링 한도를 넘었어요. 프로젝트 크기나 전체 길이를 줄이세요.": "The blend render budget was exceeded. Reduce the project resolution or total duration.",
  "혼합 모드를 교환 형식으로 보존할 수 없어요. 영상 또는 컷 스튜디오 프로젝트를 사용하세요.": "This interchange format cannot preserve blend modes. Use video or a native Cut Studio project.",
  "혼합 모드는 레이어 PSD로 보존할 수 없어요. 합성 PNG를 저장하세요.": "Layered PSD cannot preserve blend modes. Save a composite PNG instead.",
  "지원하지 않는 영상 인코딩 가속 설정이에요.": "Unsupported video encoding acceleration setting.",
  "이 FFmpeg에 HEVC 하드웨어 인코더가 없어요. 자동 또는 끔을 선택하세요.": "This FFmpeg has no HEVC hardware encoder. Choose Auto or Off.",
  "이 FFmpeg에 소프트웨어 HEVC 인코더가 없어요.": "This FFmpeg has no software HEVC encoder.",
  "소프트웨어 HEVC 인코더를 확인하지 못해 내보내지 않았어요.": "Software HEVC could not be verified. The export did not start.",
  "이 FFmpeg에 확인된 HEVC 인코더가 없어요.": "No HEVC encoder was found in this FFmpeg build.",
  "이 FFmpeg에 선택한 영상 형식의 인코더가 없어요.": "This FFmpeg does not contain the selected format’s video encoder.",
"LUT 라이브러리":"LUT Library","이름·분류 검색":"Search by name or category","LUT 검색":"Search LUTs","분류":"Category",".cube 파일 추가":"Add .cube File","저장된 LUT":"Saved LUTs","LUT 이름":"LUT Name","이름·분류 저장":"Save name and category","목록에서 제거":"Remove from library","선택 클립에 적용":"Apply to selected clip","목록에서 제거해도 프로젝트가 쓰는 LUT 원본은 유지돼요.":"Removing a library entry keeps the LUT files used by projects.","이 클립의 LUT 등록":"Add this clip’s LUT","모든 분류":"All categories","미분류":"Uncategorized","파일 없음":"File missing","{0}³ · {1}":"{0}³ · {1}","조건에 맞는 LUT가 없어요.":"No matching LUTs.","아직 라이브러리에 LUT가 없어요.":"The LUT library is empty.","적용 대상: {0}":"Apply to: {0}","영상이나 이미지를 선택하면 이 LUT를 적용할 수 있어요.":"Select a video or image clip to apply a LUT.","잠긴 트랙에는 적용할 수 없어요.":"A LUT cannot be applied to a locked track.","LUT를 라이브러리에 추가했어요.":"Added LUT to the library.","같은 데이터의 LUT가 이미 있어 기존 항목을 표시했어요.":"This LUT already exists. Showing the existing entry.","LUT 이름과 분류를 저장했어요.":"Saved the LUT name and category.","라이브러리에서만 제거할까요? 이 LUT를 쓰는 저장본·복구 사본·프리셋은 그대로 유지돼요.":"Remove only the library entry? Saved projects, recovery drafts, and presets keep their LUT.","LUT 원본은 보존하고 라이브러리에서만 제거했어요.":"Removed only the library entry; the LUT file was kept.","적용할 클립이 바뀌어 LUT를 적용하지 않았어요.":"The selected clip changed; the LUT was not applied.","같은 이름의 LUT가 이미 있어요.":"A LUT with that name already exists.","LUT 보관함 위치가 올바르지 않아요.":"The LUT storage location is invalid.","LUT 라이브러리 파일의 크기나 형식이 올바르지 않아요.":"The LUT library file size or format is invalid.","LUT 라이브러리 목록을 읽지 못했어요.":"Could not read the LUT catalog.","LUT 원본 파일이 없어요.":"The LUT source file is missing.","LUT 원본의 내용이 다르거나 손상됐어요.":"The LUT data does not match its ID or is damaged.","LUT 라이브러리에는 500개까지 등록할 수 있어요.":"The LUT library can hold up to 500 entries.","LUT 라이브러리 요청이 올바르지 않아요.":"Invalid LUT library request.","LUT가 라이브러리에 없어요.":"The LUT is not in the library.","LUT 이름을 입력하세요.":"Enter a LUT name.","확인 중…":"Checking…",

  "영상·오디오 링크": "Video / audio link",
  "오디오 분리 · 새 트랙": "Detach audio to new track",
  "링크 해제": "Unlink",
  "다시 링크하고 동기화": "Relink and synchronize",
  "같은 소스의 분리 오디오 선택": "Choose audio extracted from this source",
  "오디오를 분리한 영상에 다시 링크해요.": "Relink to the video this audio was extracted from.",
  "영상의 내장 오디오는 꺼져 있어요.": "The video’s embedded audio is disabled.",
  "함께 이동하는 클립: {0}": "Moves with: {0}",
  "다른 편집을 하려면 먼저 영상·오디오 링크를 해제하세요.": "Unlink video and audio before this edit.",
  "영상·오디오 링크 중 잠긴 트랙이 있어요.": "A track in the linked video/audio pair is locked.",
  "링크된 클립은 원래 트랙에서만 함께 이동할 수 있어요.": "Linked clips can only move together on their current tracks.",
  "옮기면 같은 트랙의 다른 클립과 겹쳐요.": "Moving would overlap another clip on the same track.",
  "같은 원본·소스 In/Out의 영상과 오디오를 선택하세요.": "Choose video and audio with the same original source and In/Out points.",
  "영상·오디오 이동 범위가 시퀀스를 벗어나요.": "The video/audio move exceeds the sequence limits.",
  "영상·오디오를 함께 이동했어요.": "Moved video and audio together.",
  "영상과 오디오를 다시 링크했어요.": "Relinked and synchronized video and audio.",
  "링크를 해제했어요. 두 클립을 따로 이동할 수 있어요.": "Unlinked. You can now move each clip independently.",
  "같은 소스의 오디오를 새 트랙에 분리하고 영상을 링크했어요.": "Detached the source audio to a new track and linked it to the video.",
  "분리 오디오": "Detached audio",
  "분리 오디오의 원본 영상 정보를 확인하지 못했어요.": "The original video for the detached audio could not be verified.",
  "영상·오디오 링크가 일치하지 않아요.": "The video/audio link is inconsistent.",
  "분리 오디오는 이 교환 형식으로 보존할 수 없어요. MP4 또는 컷 스튜디오 프로젝트를 사용하세요.": "This interchange format cannot preserve detached audio. Use MP4 or the native Cut Studio project.",

  "세 점 편집·트랙 타깃": "Three-point editing and track targeting",
  "세 점을 지정하면 나머지 한 점을 계산해요. 두 Out 프레임은 범위에 포함하지 않아요.": "Set three points to calculate the fourth. Both Out frames are exclusive.",
  "편집 기준": "Edit points",
  "소스 In·Out + 시퀀스 In": "Source In + Out, sequence In",
  "소스 In·Out + 시퀀스 Out": "Source In + Out, sequence Out",
  "시퀀스 In·Out + 소스 In": "Sequence In + Out, source In",
  "시퀀스 In·Out + 소스 Out": "Sequence In + Out, source Out",
  "세 점 편집 대상 트랙": "Three-point target track",
  "소스 In 프레임": "Source In frame",
  "소스 Out 프레임": "Source Out frame",
  "시퀀스 In 프레임": "Sequence In frame",
  "시퀀스 Out 프레임": "Sequence Out frame",
  "세 점 삽입": "Three-point insert",
  "세 점 덮어쓰기": "Three-point overwrite",
  "호환되는 대상 트랙을 선택하세요.": "Choose a compatible target track.",
  "잠긴 대상": "Locked target",
  "호환되지 않는 대상": "Incompatible target",
  "세 점을 지정하세요. 나머지 한 점은 자동으로 계산해요.": "Enter exactly three points. The fourth is calculated.",
  "네 점을 동시에 지정할 수 없어요.": "You cannot specify all four points.",
  "세 점을 모두 정수 프레임으로 지정하세요.": "Enter all authored points as whole frames.",
  "Out은 In보다 한 프레임 이상 뒤여야 해요.": "Out must be at least one frame after In.",
  "한 점이 소스 또는 시퀀스 허용 범위를 벗어나요.": "A point is outside the source or sequence frame limits.",
  "소스 [{0}, {1}) → 시퀀스 [{2}, {3}) · {4}프레임 ({5}fps)": "Source [{0}, {1}) → sequence [{2}, {3}) · {4} frames ({5} fps)",
  "자동 계산값": "Calculated point",

  "페더 (px)": "Feather (px)",
  "마스크 반전": "Invert mask",
  "페더 픽셀은 애니메이션 배율 적용 전 클립을 기준으로 합니다.": "Feather pixels refer to the clip before animated scaling.",
  "시작 프레임": "In frame",
  "끝 프레임 (미포함)": "Out frame (exclusive)",
  "삽입": "Insert",
  "덮어쓰기": "Overwrite",
  "선택 {0}프레임 · 시퀀스 {1}fps": "{0} selected frames · sequence {1} fps",
  "대상: {0} · 시퀀스 재생 위치 {1}": "Target: {0} · sequence playhead {1}",
  "삽입·덮어쓰기를 하려면 먼저 호환되는 대상 트랙을 선택하세요.": "Select a compatible target track before using Insert or Overwrite.",
  "대상 트랙이 잠겨 있어 편집하지 않았어요.": "The target track is locked. No edit was made.",
  "이 경계에 키프레임, 페이드 또는 오디오 효과가 있어 그대로 잘라낼 수 없어요. 편집하지 않았어요.": "This boundary would split keyframes, fades, or audio effects. No edit was made.",
  "이 편집은 전환이나 크로스페이드 연결을 끊을 수 있어 적용하지 않았어요.": "This edit would break a transition or crossfade. No edit was made.",
  "편집 결과가 프로젝트 시간 범위를 벗어나요.": "The result would exceed the project time limit.",
  "편집 결과가 프로젝트 클립 한도를 넘어요.": "The result would exceed the project clip limit.",
  "{0}프레임을 삽입했어요. 대상 트랙의 뒤 클립만 이동했어요.": "Inserted {0} frames and moved later material on this track only.",
  "{0}프레임을 덮어썼어요. 다른 구간은 그대로예요.": "Overwrote {0} frames and left other material in place.",
  "닫았다가 소스 모니터를 다시 여세요.": "Close and reopen the Source Monitor.",

  "지원하지 않는 프리셋 형식이에요.": "Unsupported preset format.",
  "프리셋에 지원하지 않는 항목이 있어요.": "The preset contains unsupported settings.",
  "프리셋의 설정값이 허용 범위를 넘어요.": "A preset setting is out of range.",
  "프리셋의 LUT를 찾지 못했어요.": "The preset LUT file could not be found.",
  "프리셋에 포함된 LUT가 너무 커요.": "The embedded LUT exceeds the limit.",
  "사진이나 영상 클립을 선택하세요.": "Select an image or video clip.",

  "내보내기 취소": "Cancel export",
  "내보내기를 취소했어요.": "Export cancelled.",

  "현재 위치에 보이는 레이어가 없어요.": "No visible layers at the current frame.",
  "이 프레임은 PSD 레이어 내보내기 한도를 넘어요.": "This frame exceeds the layered PSD export limits.",
  "프레임을 읽지 못해 PSD를 저장하지 않았어요.": "The frame could not be read; no PSD was saved.",
  "프로젝트가 바뀌어 PSD를 저장하지 않았어요.": "The project changed; no PSD was saved.",

  "마커·구간": "Markers & Range",
  "재생 위치": "Playhead",
  "마커 이름": "Marker name",
  "현재 위치에 추가": "Add at playhead",
  "마커로 이동": "Go to marker",
  "마커 삭제": "Delete marker",
  "마커 위치 바꾸기": "Set marker to playhead",
  "현재 위치를 구간 시작으로": "Set In at playhead",
  "현재 위치를 구간 끝으로": "Set Out at playhead",
  "구간 지우기": "Clear range",
  "구간 PNG 시퀀스 ZIP": "Export range to PNG sequence ZIP",
  "이 맥에서 PNG 시퀀스 렌더링을 시작했어요.": "Started rendering PNG frames on this Mac.",
  "PNG 시퀀스 ZIP을 만들었어요.": "PNG sequence ZIP is ready.",
  "PNG 시퀀스를 저장했어요: {0}": "Saved PNG sequence: {0}",
  "PNG 시퀀스 ZIP 열기": "Download PNG sequence ZIP",
  "PNG 묶는 중 {0}%": "Packaging PNG frames {0}%",
  "PNG 시퀀스는 시작과 끝을 지정한 구간에서만 내보낼 수 있어요.": "Mark an In and Out to export a PNG sequence.",
  "PNG 시퀀스는 최대 240장과 RGBA 기준 512 MiB까지 내보낼 수 있어요. 구간을 줄이세요.": "PNG sequences are limited to 240 frames and 512 MiB of raw RGBA. Shorten the range.",
  "이 위치까지 계산할 PNG 시퀀스 프레임이 너무 많아요. 해상도를 낮추거나 구간을 앞당기세요.": "Preparing frames up to this range is too expensive. Lower the resolution or choose an earlier range.",
  "PNG 시퀀스 임시 저장 공간이 부족해요.": "Not enough room to stage the PNG sequence.",
  "PNG 시퀀스 프레임이 누락되었거나 RGBA 출력이 올바르지 않아요.": "PNG frames are missing or invalid.",
  "PNG 시퀀스 ZIP의 최대 크기를 넘었어요.": "The PNG sequence exceeded the ZIP size limit.",
  "이름이 같은 PNG 시퀀스 ZIP이 이미 있어요. 기존 파일을 변경하지 않았어요.": "A PNG sequence ZIP with that name already exists and was not changed.",
  "PNG 시퀀스는 투명도를 보존하므로 구간 내 디프·푸시·슬라이드 전환을 지원하지 않아요.": "PNG sequences preserve alpha and do not support dip, push, or slide within the range.",
  "구간 MP4 내보내기": "Export range to MP4",
  "RGB 곡선과 색상 휠은 교환 형식으로 보존할 수 없어요. 합성 출력 형식을 사용하세요.": "Interchange cannot preserve RGB curves and color wheels. Use a flattened export.",
  "RGB 곡선 설정 조합이 너무 많아요. 여러 클립에 같은 설정을 쓰거나 나눠 내보내세요.": "There are too many unique RGB curve settings. Reuse settings across clips or export in sections.",
  "색 보정 설정 조합이 너무 많아요. 여러 클립에 같은 설정을 쓰거나 나눠 내보내세요.": "There are too many unique color grades. Reuse grades across clips or export in sections.",
  "방향·방사형 블러 계산량이 너무 커요. 효과가 걸린 클립 길이, 개수 또는 해상도를 줄이세요.": "Directional/radial blur would take too much processing. Shorten the clips, use fewer effects, or lower the resolution.",
  "빈 배경과 레이어 알파 보존 · 디프·푸시·슬라이드 제외": "Preserves the empty background and layer alpha · excludes dip, push, and slide",
  "투명 MOV 내보내기": "Export transparent MOV",
  "구간 투명 MOV 내보내기": "Export range to transparent MOV",
  "이 맥에서 투명 MOV 렌더링을 시작했어요.": "Started rendering the transparent MOV on this Mac.",
  "투명 MOV 내보내기를 완료했어요.": "Transparent MOV export complete.",
  "투명 MOV를 저장했어요: {0}": "Transparent MOV saved: {0}",
  "트랙 스템 내보내기를 시작했어요.": "Started track stem export.",
  "트랙 스템 ZIP을 만들었어요.": "Track stem ZIP complete.",
  "트랙 스템을 저장했어요: {0}": "Track stems saved: {0}",
  "트랙 스템 ZIP 받기": "Download track stems ZIP",
  "스템 ZIP 묶는 중 {0}%": "Packaging stems ZIP {0}%",
  "트랙 스템은 30초 이내 타임라인, 오디오가 있는 최대 6트랙·24클립을 지원해요.": "Track stems support timelines up to 30 seconds, with up to six audio-bearing tracks and 24 clips.",
  "스템으로 내보낼 오디오 포함 트랙이 없어요.": "There are no audio-bearing tracks to export.",
  "측정할 오디오 트랙": "Audio track to measure",
  "트랙 선택": "Select track",
  "이 트랙 전체 음량 측정": "Measure full track loudness",
  "이 트랙 구간 음량 측정": "Measure track range loudness",
  "트랙 게인과 솔로·음소거가 반영된 마스터 리미터 전 스템이에요. 파일을 저장하지 않아요. 전체 30초까지 지원해요.": "Measures the pre-master stem, including track gain, solo and mute. Does not save a file. Timelines up to 30 seconds.",
  "전체 트랙 음량 (마스터 전)": "Full track loudness (pre-master)",
  "구간 트랙 음량 (마스터 전)": "Range track loudness (pre-master)",
  "트랙 음소거 적용": "Track muted",
  "솔로 설정으로 제외": "Excluded by solo",
  "오디오가 있는 트랙을 선택하세요.": "Choose a track containing audio.",
  "트랙 음량 측정에는 트랙 하나만 선택할 수 있고 마스터 참조를 함께 내보낼 수 없어요.": "Track loudness analysis selects one track and cannot export a master reference.",
  "프로그램 음량 측정 중…": "Measuring program loudness…",
  "프로그램 음량 측정을 완료하지 못했어요.": "Could not measure program loudness.",
  "프로그램 음량은 전체 120초와 오디오 포함 클립 32개까지 측정할 수 있어요.": "Program analysis supports timelines up to 120 seconds with at most 32 audio-bearing clips.",
  "프로그램 음량 측정은 WAV 편집 믹스에서만 사용할 수 있어요.": "Program loudness analysis requires the native WAV program mix.",
  "구간 음량": "Range loudness",
  "전체 음량": "Full program loudness",
  "0.4초 미만 구간에서는 트루 피크만 표시해요.": "Only true peak is shown for ranges under 0.4 seconds.",
  "무음": "Silence",
  "음량 측정 기준 미만": "Below loudness gate",
  "최종 믹스 참조 옵션은 트랙 스템 ZIP에서만 사용할 수 있어요.": "The final mix reference option is only available for stems ZIPs.",
  "트랙 스템은 마스터 리미터 및 별도 음량 정상화 없이 저장해요.": "Track stems exclude the master limiter and additional loudness normalization.",
  "스템의 PCM 길이 또는 형식을 검증하지 못했어요.": "Could not verify stem PCM timing or format.",
  "WAV 내보내기를 시작했어요.": "Started WAV export.",
  "WAV 내보내기를 완료했어요.": "WAV export complete.",
  "WAV를 저장했어요: {0}": "WAV saved: {0}",
  "WAV 받기": "Download WAV",
  "WAV는 편집 믹스를 그대로 저장하므로 별도 음량 정상화를 지원하지 않아요.": "WAV preserves the edit mix without additional loudness normalization.",
  "투명 MOV 열기": "Download transparent MOV",
  "투명 MOV는 푸시·슬라이드 전환을 지원하지 않아요. 불투명 형식을 선택하세요.": "Transparent MOV does not support push or slide. Choose an opaque export format.",
  "푸시·슬라이드 전환과 아래 영상 트랙이 겹쳐요. 아래 트랙을 숨기거나 전환을 바꾸세요.": "A lower visual track overlaps a push or slide. Hide the lower track or change the transition.",
  "푸시·슬라이드·모션 연결 전환 중에는 투명 PNG 또는 레이어 PSD를 내보낼 수 없어요.": "Transparent PNG and layered PSD cannot be exported during push, slide, or motion match.",
  "투명 MOV에서는 검정·흰색으로 전환할 수 없어요. 와이프 또는 페이드로 바꾸거나 불투명 형식으로 내보내세요.": "Transparent MOV cannot use dip to black or white. Choose a wipe, use a fade, or export to an opaque format.",
  "내보내기 형식": "Export format",
  "출력 해상도": "Output resolution",
  "화면을 자르거나 늘리지 않고, 빈 여백을 채워요. 알파 MOV의 여백은 투명합니다.": "Fits the picture without cropping or stretching. Padding stays transparent in alpha MOV.",
  "지원하지 않는 출력 해상도예요.": "Unsupported output resolution.",
  "선택한 내보내기 형식에는 별도 해상도를 설정할 수 없어요.": "The selected export format does not support independent output resolution.",
  "출력 프레임 속도": "Output frame rate",
  "편집과 오디오 시간은 그대로 두고 영상만 다시 샘플링해요.": "Resamples the picture without changing edit or audio timing.",
  "프로젝트와 같게": "Match project",
  "지원하지 않는 내보내기 프레임 속도예요.": "Unsupported export frame rate.",
  "선택한 내보내기 형식에는 별도 프레임 속도를 설정할 수 없어요.": "This export format does not support an independent frame rate.",
  "선택한 프레임 속도에서 정확한 길이를 표현할 수 없어요. 내보낼 범위 또는 프레임 속도를 바꾸세요.": "The selected frame rate cannot represent this exact duration. Change the range or output frame rate.",
  "H.264 목표 영상 비트레이트": "H.264 target video bitrate",
  "500~80000 kbps. 비워 두면 기본 품질을 사용합니다. 실제 파일 비트레이트와 크기는 달라질 수 있어요.": "500–80000 kbps. Leave blank for default quality. Actual bitrate and file size may vary.",
  "AAC 목표 오디오 비트레이트": "AAC target audio bitrate",
  "H.264·HEVC MP4 전용입니다.": "H.264 and HEVC MP4 only.",
  "내보내기 비트레이트가 지원되는 범위를 벗어났어요.": "Export bitrate is out of range.",
  "선택한 내보내기 형식은 이 비트레이트 설정을 지원하지 않아요.": "The selected export format does not support this bitrate setting.",
  "기본값": "Default",
  "내보내기 음량 정상화": "Export loudness normalization",
  "최대 트루 피크": "Maximum true peak",
  "음량 정상화를 적용하는 경우에만 사용합니다.": "Used only when loudness normalization is enabled.",
  "완성 파일의 통합 음량만 바꾸며, 편집 프로젝트는 그대로 유지됩니다.": "Changes only the integrated loudness of the exported file; leaves the project unchanged.",
  "사용 안 함": "Off",
  "내보낸 음량 측정 중…": "Measuring export loudness…",
  "내보낸 음량 조정 중…": "Normalizing export loudness…",
  "최종 음량 확인 중…": "Verifying final loudness…",
  "지원하지 않는 정상화 목표 음량이에요.": "Unsupported loudness target.",
  "PNG 시퀀스에는 음량 정상화를 적용할 수 없어요.": "PNG sequences do not support loudness normalization.",
  "구간 TIFF 시퀀스 ZIP": "Export range to TIFF sequence ZIP",
  "이 맥에서 TIFF 시퀀스 렌더링을 시작했어요.": "Started rendering TIFF frames on this Mac.",
  "TIFF 시퀀스 ZIP을 만들었어요.": "TIFF sequence ZIP is ready.",
  "TIFF 시퀀스를 저장했어요: {0}": "Saved TIFF sequence: {0}",
  "TIFF 시퀀스 ZIP 열기": "Download TIFF sequence ZIP",
  "TIFF 시퀀스는 시작과 끝을 지정한 구간에서만 내보낼 수 있어요.": "Mark an In and Out to export a TIFF sequence.",
  "TIFF 시퀀스는 최대 240장과 RGBA 기준 512 MiB까지 내보낼 수 있어요. 구간을 줄이세요.": "TIFF sequences are limited to 240 frames and 512 MiB of raw RGBA. Shorten the range.",
  "이 위치까지 계산할 TIFF 시퀀스 프레임이 너무 많아요. 해상도를 낮추거나 구간을 앞당기세요.": "Preparing frames up to this range is too expensive. Lower the resolution or choose an earlier range.",
  "TIFF 시퀀스 임시 저장 공간이 부족해요.": "Not enough room to stage the TIFF sequence.",
  "TIFF 시퀀스 ZIP의 최대 크기를 넘었어요.": "The TIFF sequence exceeded the ZIP size limit.",
  "이름이 같은 TIFF 시퀀스 ZIP이 이미 있어요. 기존 파일을 변경하지 않았어요.": "A TIFF sequence ZIP with that name already exists and was not changed.",
  "TIFF 시퀀스는 투명도를 보존하므로 구간 내 디프·푸시·슬라이드 전환을 지원하지 않아요.": "TIFF sequences preserve alpha and do not support dip, push, or slide within the range.",
  "TIFF 시퀀스에는 음량 정상화를 적용할 수 없어요.": "TIFF sequences do not support loudness normalization.",
  "TIFF 시퀀스의 비압축 8비트 RGBA 프레임을 확인하지 못했어요.": "The TIFF sequence contains an invalid uncompressed RGBA8 frame.",
  "음량을 측정할 수 없어요. 무음 또는 너무 짧은 구간인지 확인하세요.": "Loudness cannot be measured. Check for silence or a very short range.",
  "음량 정상화를 완료하지 못했어요.": "Loudness normalization did not finish.",
  "최종 파일이 목표 음량 또는 피크 범위에 맞지 않아 저장하지 않았어요.": "Output was not saved because final loudness or peak missed its target.",
  "형식 적용": "Apply format",
  "공유와 재생에 적합한 기본 형식": "Default for sharing and playback",
  "후속 편집용 · 10비트 4:2:2 · 알파 없음 · 파일이 더 큼": "For further editing · 10-bit 4:2:2 · no alpha · larger file",
  "8비트 4:2:0 · 알파 없음. 인코더는 아래 설정을 따릅니다.": "8-bit 4:2:0 · no alpha. The encoder follows the setting below.",
  "HEVC 내보내기": "Export HEVC",
  "구간 HEVC 내보내기": "Export range to HEVC",
  "이 맥에서 HEVC 렌더링을 시작했어요.": "Started rendering HEVC on this Mac.",
  "HEVC 내보내기를 완료했어요.": "HEVC export complete.",
  "HEVC MP4를 저장했어요: {0}": "HEVC MP4 saved: {0}",
  "HEVC 파일 열기": "Download HEVC",
  "지원하지 않는 내보내기 형식이에요.": "Unsupported export format.",
  "MOV 내보내기": "Export MOV",
  "MOV 열기": "Download MOV",
  "구간 MOV 내보내기": "Export range to MOV",
  "이 맥에서 ProRes 렌더링을 시작했어요.": "Started rendering ProRes on this Mac.",
  "MOV 내보내기를 완료했어요.": "MOV export complete.",
  "MOV를 저장했어요: {0}": "MOV saved: {0}",
  "내보내기가 끝난 뒤 종료하세요.": "Wait for the export to finish before closing.",
  "마커는 100개까지 추가할 수 있어요.": "You can add up to 100 markers.",
  "내보낼 구간의 시작과 끝을 지정하세요.": "Set both In and Out for the export range.",
  "시작과 끝은 타임라인 안에 있고 시작이 끝보다 빨라야 해요.": "In must precede Out and both must be inside the timeline.",
  "구간 내보내기 중…": "Exporting range…",
  "지정하지 않음": "Not set",

  "리플 트림": "Ripple Trim",
  "먼저 타임라인에서 편집할 클립을 선택하세요.": "Select a timeline clip first.",
  "프레임 편집을 적용했어요. 실행 취소로 되돌릴 수 있습니다.": "Frame edit applied. Undo is available.",
  "미디어를 가져오는 동안 프로젝트가 바뀌었어요. 다른 프로젝트의 목록에는 추가하지 않았어요.": "The project changed during import. The media was not added to the other project.",
  "경계 스냅": "Boundary snapping",
  "켜짐": "On",
  "꺼짐": "Off",
  "가까운 클립 경계와 재생 위치에 붙입니다. Shift를 누르면 잠시 건너뜁니다.": "Align to nearby clip boundaries and the playhead. Hold Shift to bypass.",
  "경계에 붙이지 않고 가장 가까운 프레임에 놓습니다.": "Place on the nearest frame without magnetically aligning to a boundary.",
  "동기 이동": "Sync ripple",
  "리플 범위에 겹치는 클립이 있어 편집하지 않았어요.": "A clip overlaps the ripple range. Nothing was moved.",
  "동기 이동할 트랙이 잠겨 있어 편집하지 않았어요.": "A ripple-linked track is locked. Nothing was moved.",
  "리플 이동이 프로젝트 시간 범위를 벗어나요.": "The ripple move exceeds the timeline limits.",
  "리플 트리밍으로 뒤 클립을 함께 이동했어요.": "Ripple trimmed and shifted downstream clips.",
  "동기 트랙의 뒤 클립도 함께 이동했어요.": "Shifted downstream clips on linked tracks too.",
  "위에 있는 영상 트랙이 화면 앞에 합성됩니다. 동기 이동을 켠 트랙은 리플 편집을 따라갑니다.": "Higher video tracks appear in front. Tracks with Sync ripple enabled follow ripple edits.",

  "레이어 목록": "Layer list",
  "영상 트랙마다 레이어 그룹을 만들고 그 안에 클립을 표시합니다. 위쪽 그룹이 화면 앞에 보입니다.": "A layer group represents one video track and lists its clips. Higher groups are composited in front.",
  "선택 그룹 복제": "Duplicate selected groups",
  "선택 그룹 잠금": "Lock selected groups",
  "선택 그룹 잠금 해제": "Unlock selected groups",
  "선택 그룹 숨기기": "Hide selected groups",
  "선택 그룹 표시": "Show selected groups",
  "영상 레이어 그룹": "Video layer groups",
  "레이어 그룹 선택: {0}": "Select layer group: {0}",
  "레이어 그룹 이름: {0}": "Layer group name: {0}",
  "레이어 그룹 이름을 바꿨어요.": "Renamed the layer group.",
  "잠김": "Locked",
  "잠금 해제": "Unlocked",
  "숨김": "Hidden",
  "표시": "Visible",
  "클립 {0}개": "{0} clips",
  "선택 그룹을 잠갔어요.": "Locked selected groups.",
  "선택 그룹의 잠금을 풀었어요.": "Unlocked selected groups.",
  "선택 그룹을 숨겼어요.": "Hid selected groups.",
  "선택 그룹을 표시했어요.": "Showed selected groups.",
  "잠긴 레이어 그룹은 복제할 수 없어요.": "Locked layer groups cannot be duplicated.",
  "트랙 또는 클립 개수 제한 때문에 복제하지 않았어요.": "The track or clip limit prevents duplication.",
  "분리 오디오 또는 연결된 편집이 있는 그룹은 복제할 수 없어요.": "Groups with detached audio or linked edits cannot be duplicated.",
  "(복제)": "(Copy)",
  "레이어 그룹 {0}개를 복제했어요.": "Duplicated {0} layer groups.",
  "트랙 관리": "Manage tracks",
  "위에 있는 영상 트랙이 화면 앞에 합성됩니다. 잠근 트랙의 클립은 편집할 수 없어요.": "Higher video tracks appear in front. Clips on locked tracks cannot be edited.",
  "트랙 잠금": "Lock track",
  "트랙 잠금 해제": "Unlock track",
  "잠긴 트랙의 클립은 편집할 수 없어요.": "Clips on a locked track cannot be edited.",
  "트랙 이름": "Track name",
  "트랙 위로": "Move track up",
  "트랙 아래로": "Move track down",
  "같은 종류의 편집 가능한 트랙을 먼저 만드세요.": "Create an unlocked track of the matching type first.",

  "열기 전 검수": "Preflight report",
  "빠진 항목을 확인하세요. 호환되지 않는 항목은 원래 저장본에서 삭제하지 않습니다.": "Review these items. Unsupported items will not be removed from the original save.",
  "빠진 항목을 제외한 사본 열기": "Open a copy without unavailable items",
  "검수 후 미디어 다시 연결": "Review and relink media",
  "누락 미디어: {0}": "Missing media: {0}",
  "읽을 수 없는 미디어: {0}": "Unreadable media: {0}",
  "누락 글꼴: {0}": "Missing font: {0}",
  "글꼴을 교체할 사본 열기": "Open a copy to replace fonts",
  "내보내기 전에 누락 글꼴을 선택해 교체하세요.": "Choose a replacement for missing fonts before exporting.",
  "누락 글꼴은 그대로예요. 속성에서 대체 글꼴을 직접 선택하세요.": "Missing fonts are preserved. Select a replacement in the Inspector.",
  "임시 대체 글꼴로 미리 보고 있어요. 글꼴을 고르면 줄 너비가 달라질 수 있어요.": "Preview uses a temporary font. Choosing a replacement may change line widths.",
  "임시 대체 글꼴과 후보 글꼴의 제목 크기를 비교합니다. 원래 글꼴은 이 환경에서 측정할 수 없어요.": "Compare the title in the temporary and candidate fonts. The original font cannot be measured here.",
  "임시 글꼴: {0}": "Temporary font: {0}",
  "후보 글꼴: {0}": "Candidate font: {0}",
  "제목 범위 {0} × {1} px → {2} × {3} px (변화 {4} × {5} px)": "Title bounds {0} × {1} px → {2} × {3} px (change {4} × {5} px)",
  "이 제목에 글꼴 적용": "Apply font to this title",
  "선택 취소": "Cancel selection",
  "누락 LUT: {0}": "Missing LUT: {0}",
  "지원하지 않는 효과: {0}": "Unsupported effect: {0}",
  "지원하지 않는 프로젝트 포맷: {0}": "Unsupported project format: {0}",
  "열기 전 검수에서 빠진 항목을 확인하세요.": "Review unavailable items in the preflight report.",
  "검수 사본": "Reviewed copy",
  "빠진 항목을 제외한 사본을 열었어요. 정식 저장본은 그대로입니다.": "Opened a copy without unavailable items. The original save is unchanged.",

  "누락 미디어 다시 연결": "Relink missing media",
  "같은 원본 파일을 직접 선택하세요. 연결 결과는 새 프로젝트로 열립니다.": "Select the same original files. The relinked edit opens as a new project.",
  "새 사본에서 연결": "Relink in a new copy",
  "선택한 원본 확인 중…": "Checking the selected source…",
  "원본 선택": "Choose source",
  "선택한 파일: {0}": "Selected file: {0}",
  "연결본": "Relinked",
  "미디어를 다시 연결한 새 사본을 열었어요. 기존 프로젝트는 바뀌지 않았습니다.": "Opened a relinked copy. The saved original was not changed.",
  "누락 미디어의 대체 파일을 모두 선택하세요.": "Choose replacement files for all missing media.",
  "대체 파일의 미디어 유형·크기·오디오 구성이 원본과 달라요.": "The replacement has a different media type, size, or audio layout.",
  "대체 파일의 길이가 원본과 달라요.": "The replacement duration differs from the original.",
  "프로젝트를 확인하지 못했어요.": "Could not inspect the project.",

  "자동 저장 사본": "Recovery drafts",
  "복구하면 새 프로젝트로 열립니다. 저장해 둔 원본은 바뀌지 않아요.": "Recover into a new project. Your original save stays unchanged.",
  "복구": "Recover",
  "사본 삭제": "Discard draft",
  "자동 저장 사본만 삭제할까요? 정식 저장본은 그대로예요.": "Discard this recovery draft? Your manual save will not be changed.",
  "복구본": "Recovered",
  "복구 사본을 새 프로젝트로 열었어요. 저장하면 별도로 남습니다.": "Opened a recovered copy. Save it as a separate project.",
  "자동 저장 사본이 있어요. 열기에서 복구할 수 있습니다.": "Recovery drafts are available in Open.",
  "복구 사본을 읽지 못했어요.": "Could not read this recovery draft.",
  "복구 사본이 100개예요. 프로젝트 열기에서 불필요한 사본을 정리하세요.": "There are 100 recovery drafts. Remove unwanted drafts from Open.",
  "자동 저장 사본을 남기지 못했어요. {0}": "Could not create a recovery draft. {0}",
  "최근 사본이 아직 없어요.": "No recovery drafts yet.",

  "3D LUT 가져오기": "Import 3D LUT",
  "LUT 제거": "Remove LUT",
  "LUT를 적용했어요.": "LUT applied.",
  "유효하지 않은 LUT예요.": "Invalid LUT.",
  "2~33 크기의 3D LUT만 지원해요.": "Only 3D LUT dimensions 2–33 are supported.",
  "0~1 입력 범위의 LUT만 지원해요.": "Only LUT input values in the 0–1 range are supported.",
  "0~1 출력 범위의 LUT만 지원해요.": "Only LUT output values in the 0–1 range are supported.",
  "지원하지 않는 3D LUT 형식이에요.": "Unsupported 3D LUT format.",
  "LUT 행 수가 맞지 않아요.": "The LUT row count does not match its size.",
  "LUT 파일은 1.5 MB 이하여야 해요.": "The LUT file must be 1.5 MB or smaller.",

  "프레임별 마스크 보정은 교환 형식에서 보존할 수 없어요.": "This exchange format cannot preserve frame mask corrections.",
  "구간이나 마스크 모양을 변경하려면 프레임별 마스크 보정을 먼저 지우세요.": "Clear the frame mask corrections before changing the clip range or mask shape.",
  "다각형 안에 자동 추적에 쓸 충분한 영역이 없어요.": "There is not enough room inside the polygon to start tracking.",
  "다각형 마스크 추적은 편집 교환 파일에 보존할 수 없어요.": "Polygon mask tracking cannot be preserved in an edit interchange file.",
  "원본 영상과 프로젝트의 고정 프레임 속도를 맞춘 뒤 안정화하세요.": "Match the source and project fixed frame rates before stabilization.",
  "흔들림 분석 중…": "Analyzing camera shake…",
  "흔들림 안정화를 적용했어요.": "Applied stabilization.",
  "구간이나 배속을 바꾸기 전에 안정화를 해제하세요.": "Clear stabilization before changing the range or speed.",
  "움직임 단서가 부족하거나 장면 전환이 의심돼요. 컷을 나누고 다시 분석하세요.": "Too little detail or a possible scene cut. Split the shot and analyze it again.",
  "안정화는 24·25·30fps 프로젝트의 0.5~2초 일반 속도 영상에서 사용할 수 있어요.": "Stabilization supports normal speed 0.5–2 second videos in 24, 25 or 30 fps projects.",
  "안정화 데이터는 편집 교환 파일에 보존할 수 없어요. 합성으로 내보내세요.": "Export composited media: edit interchange cannot preserve stabilization.",
  "모션 연결은 화면 비율이 같은 불투명 JPEG·H.264 MP4 두 클립의 깨끗한 겹침에만 사용할 수 있어요. 왜곡이 보이면 일반 디졸브를 사용하세요.": "Motion match needs two unmodified opaque full-frame JPEG or H.264 MP4 clips. If motion distorts, use a normal dissolve.",
  "모션 연결 전환의 계산량이 너무 커요. 전환 길이·개수 또는 프로젝트 해상도를 줄이세요.": "Motion match processing limit exceeded. Reduce transition duration, count, or project resolution.",
  "모션 연결 전환은 불투명 합성 출력만 지원해요.": "Motion match supports opaque composited output only.",
  "마스크 추적": "Track mask",
  "회전·크기 추적": "Track rotation and scale",
  "회전·크기를 안정적으로 추적하지 못해 마스크를 변경하지 않았어요.": "The tracker could not reliably follow rotation and scale. The mask was not changed.",
  "회전·크기 추적은 0.67~6초, 가로세로 비율 0.5~2.4인 영상 구간에서 사용할 수 있어요.": "Rotation and scale tracking supports clips of 0.67–6 seconds with a 0.5–2.4 aspect ratio.",
  "구간이나 마스크 모양을 변경하려면 프레임별 마스크 보정이나 마스크 추적을 먼저 지우세요.": "Clear frame mask corrections or mask tracking before changing the range or mask shape.",
  "회전·크기 마스크 추적의 출력 계산량이 너무 커요. 해상도, 추적 클립 수 또는 길이를 줄이세요.": "This export exceeds the rotation and scale mask limit. Reduce the resolution, tracked clip count, or clip length.",
  "추적 끄기": "Clear tracking",
  "마스크 추적 중…": "Tracking the mask…",
  "영상만 추적할 수 있어요.": "Only video masks can be tracked.",
  "마스크 추적을 적용했어요.": "Applied mask tracking.",
  "영상 구간이 바뀌어 추적을 적용하지 않았어요.": "The clip changed, so tracking was not applied.",
  "자동 추적은 0.5~8초 영상 구간에서 사용할 수 있어요.": "Automatic tracking works on video ranges of 0.5–8 seconds.",
  "추적할 영상 프레임을 읽지 못했어요.": "Could not read video frames for tracking.",
  "영상 가장자리에서는 자동 추적을 시작할 수 없어요.": "Tracking cannot start near the edge of the video.",
  "추적 단서가 부족해 마스크를 변경하지 않았어요.": "Not enough visual evidence to track; the mask is unchanged.",

  "자유형 마스크": "Freeform mask",
  "마스크 꼭짓점 편집": "Edit mask vertices",
  "소스 위를 클릭해 꼭짓점을 3~12개 지정하세요.": "Click on the source to add 3–12 vertices.",
  "마지막 점 취소": "Undo vertex",
  "점 지우기": "Clear points",
  "마스크 적용": "Apply mask",
  "다각형 점 편집": "Edit polygon vertices",
  "다각형": "Polygon",

  "선택 영상 일괄 프록시": "Build selected video proxies",
  "일괄 프록시에 {0} 선택": "Select {0} for batch proxy",
  "{0} 대기 취소": "Cancel queued proxy for {0}",
  "이 일괄 작업에서 취소할 영상을 찾지 못했어요.": "The selected video was not found in this proxy batch.",
  "대기 모두 취소": "Cancel all waiting proxies",
  "프록시: 대기 {0} · 진행 {1} · 완료 {2} · 취소 {3} · 실패 {4}": "Proxies: waiting {0} · running {1} · done {2} · cancelled {3} · failed {4}",
  "한 번에 영상 6개까지 선택할 수 있어요.": "Select at most six videos per batch.",
  "프록시 일괄 작업을 찾지 못했어요.": "The proxy batch could not be found.",
  "프록시 일괄 작업은 영상 미디어 ID 목록을 받아요.": "A proxy batch requires a list of video media IDs.",
  "일괄 프록시는 중복 없이 영상 1개에서 6개까지 선택하세요.": "A proxy batch requires one to six distinct videos.",
  "선택한 영상에 이미 대기 중이거나 생성 중인 프록시가 있어요.": "A selected video already has a proxy queued or running.",
  "프록시 대기열이 가득 찼어요. 작업이 끝나거나 대기를 취소한 뒤 다시 시도하세요.": "The proxy queue is full. Wait or cancel queued work and try again.",
  "프록시 미리보기": "Proxy previews",
  "프록시 만들기": "Create proxy",
  "프록시 준비됨": "Proxy ready",
  "프록시 생성 중…": "Creating proxy…",
  "프록시 생성에 실패했어요.": "Proxy generation failed.",
  "영상만 프록시를 만들 수 있어요.": "Only video assets can have proxies.",
  "다른 프록시 생성이 끝난 뒤 다시 시도하세요.": "Wait for another proxy to finish and try again.",
  "프록시 생성이 끝난 뒤 종료하세요.": "Wait for proxy generation to finish before closing.",
  "프록시 만들기: {0}": "Create proxy: {0}",

  "저장되는 브러시 획": "Saved brush strokes",
  "브러시 획 목록": "Brush strokes",
  "브러시 획 편집": "Edit brush strokes",
  "지우개 획 {0}": "Eraser stroke {0}",
  "브러시 획 {0}": "Brush stroke {0}",
  "획 {0} 삭제": "Delete stroke {0}",
  "획 변경 적용": "Apply stroke changes",
  "저장할 수 있는 브러시 획 한도에 도달했어요.": "The brush stroke limit has been reached.",
  "프로젝트의 미디어 또는 클립 개수 한도에 도달했어요.": "The project media or clip limit has been reached.",
  "브러시 획을 수정했어요.": "Updated brush strokes.",
  "브러시 획 데이터가 지원 범위를 벗어났어요.": "Brush stroke data exceeds the supported limits.",
  "선택 영역 채우기": "Fill image selection",
  "선택 방식": "Selection mode",
  "다각형 올가미": "Polygon lasso",
  "원본 이미지 선택 미리보기": "Source image selection preview",
  "미리보기에서 점을 클릭해 올가미를 만드세요.": "Click points on the preview to draw the lasso.",
  "마지막 점 지우기": "Remove last point",
  "모든 점 지우기": "Clear all points",
  "선택 반전": "Invert selection",
  "선택 영역 적용": "Apply selection",
  "선택 영역 정보가 지원 범위를 벗어났어요.": "Selection data exceeds the supported limits.",
  "선택 영역 채우기는 가로·세로 1920px까지의 이미지를 지원해요.": "Selection fill supports images up to 1920px on each side.",
  "모션 제목": "Motion title",
  "모션 제목 템플릿": "Motion title templates",
  "다른 프로젝트에서도 재사용": "Reuse in other projects",
  "템플릿 이름": "Template name",
  "이름으로 저장": "Save by name",
  "저장된 제목 템플릿": "Saved title templates",
  "저장본 삭제": "Delete saved template",
  "편집 가능한 제목 추가": "Add editable title",
  "편집 가능한 모션 제목을 추가했어요.": "Added an editable motion title.",
  "하위 트랙 조정": "Lower-track adjustment",
  "제어 트랙보다 아래에 있는 한 영상 트랙의 정지 이미지만 보정합니다. 영상과 텍스트는 바뀌지 않습니다.": "Adjusts still images on one visual track below the control track. Video and text are unchanged.",
  "제어 트랙": "Control track",
  "연결 이미지 소스": "Linked image source",
  "편집 가능한 소스 연결": "Enable editable source link",
  "현재 소스": "Current source",
  "원본: {0}": "Original: {0}",
  "원래 이미지로 복귀": "Restore original image",
  "같은 크기의 프로젝트 이미지만 선택할 수 있어요. 효과와 위치는 그대로 유지돼요.": "Choose a project image of the same dimensions. Effects and position stay unchanged.",
  "멀티캠 앵글 다시 선택": "Reselect multicam angle",
  "현재 컷 전체를 덮는 앵글만 선택할 수 있어요.": "Only angles covering the full cut can be selected.",
  "배속·정지 프레임·분리 오디오·추적 마스크가 있는 컷은 앵글을 바꿀 수 없어요.": "Angles cannot be replaced on retimed, frozen, detached-audio, or tracked-mask clips.",
  "컷 위치와 길이를 유지한 채 앵글을 바꿨어요.": "Switched angles without moving or resizing the cut.",
  "혼합 모드와 레이어 스타일의 합성 크기 한도를 넘었어요.": "The combined blend and layer styles exceed the compositing size limit.",
  "레이어 스타일 · 광택": "Layer style · Gloss",
  "광택 켜기": "Enable gloss",
  "광택 강도 (%)": "Gloss strength (%)",
  "광택 위치 (%)": "Gloss position (%)",
  "광택 너비 (%)": "Gloss width (%)",
  "광택 방향 (°)": "Gloss direction (°)",
  "광택 이미지 처리 한도를 넘었어요.": "The glossy layer exceeds the image processing limit.",
  "레이어 스타일 · 외곽선": "Layer style · Outer outline",
  "외곽선 켜기": "Enable outline",
  "외곽선 색": "Outline color",
  "외곽선 불투명도 (%)": "Outline opacity (%)",
  "외곽선 두께 (px)": "Outline width (px)",
  "외곽선 이미지 처리 한도를 넘었어요.": "The outlined layer exceeds the image processing limit.",
  "레이어 스타일 · 그림자": "Layer style · Shadow",
  "그림자 켜기": "Enable shadow",
  "그림자 색": "Shadow color",
  "그림자 불투명도 (%)": "Shadow opacity (%)",
  "그림자 X (프레임 px)": "Shadow X (frame px)",
  "그림자 Y (프레임 px)": "Shadow Y (frame px)",
  "미리보기와 정지 프레임에서 지원합니다. 영상과 PNG 시퀀스는 추가 효과 없이 배치한 일반 PNG 클립에서만 지원합니다.": "Previews and still frames are supported. Movie and PNG sequence exports require a plain PNG clip without additional effects.",
  "리터칭 작업 추가 (최대 6개)": "Add retouch operation (max 6)",
  "개별 리터칭 작업": "Individual retouch operations",
  "리터칭 작업": "Retouch operation",
  "선택 작업 표시": "Show selected operation",
  "작업 순서 위로": "Move operation earlier",
  "작업 순서 아래로": "Move operation later",
  "선택 작업 삭제": "Remove selected operation",
  "리터칭 레이어": "Retouch layer",
  "리터칭 레이어 이름": "Retouch layer name",
  "리터칭 레이어 표시": "Show retouch layer",
  "리터칭 레이어 편집": "Edit retouch layer",
  "리터칭을 레이어 목록에 추가": "Add retouch to the layer list",
  "복제 스탬프": "Clone stamp",
  "리터칭 방식": "Retouching method",
  "복제": "Clone",
  "색조 맞춤 힐링": "Tone-matched healing",
  "샘플과 대상 둘레에 충분히 불투명한 픽셀이 있어야 힐링할 수 있어요.": "Healing needs enough visible pixels around both the sample and target borders.",
  "이미지 안의 샘플과 대상을 클릭하세요. 두 원이 이미지 안에 들어와야 합니다.": "Click a sample and a target in the image. Both circles must fit inside the image.",
  "선택 도구": "Point to select",
  "샘플 위치": "Sample point",
  "대상 위치": "Target point",
  "반경 (px)": "Radius (px)",
  "원본 미리보기": "Preview original",
  "복제 스탬프 미리보기": "Clone stamp preview",
  "복제 스탬프 적용": "Apply clone stamp",
  "복제 스탬프는 가로·세로 3~1920px 이미지를 지원해요.": "The clone stamp supports images with sides between 3 and 1920 pixels.",
  "편집하는 동안 클립이 변경됐어요.": "The clip changed while editing.",
  "하위 트랙 색 조정": "Lower-track RGB adjustment",
  "호환 영상에도 RGB 적용": "Also apply RGB to compatible video",
  "새로 가져온 짧은 BT.709 H.264 원본 중 프로젝트와 프레임률이 같은 일반 컷만 지원합니다.": "Only plain clips made from newly imported short BT.709 H.264 originals at the project frame rate are supported.",
  "RGB 채널 가감 (−64~64)": "RGB channel offsets (−64 to 64)",
  "빨강": "Red",
  "초록": "Green",
  "파랑": "Blue",
  "대상 하위 트랙": "Target lower track",
  "대상 하위 그룹": "Target lower groups",
  "제어 트랙 아래에서 선택한 그룹의 정지 이미지를 보정합니다. 영상은 RGB에서 직접 선택한 경우만 적용됩니다. 여러 그룹을 선택하려면 Command 또는 Ctrl을 누르세요.": "This adjusts still images in selected groups below the control track. Video is included only when selected in the RGB adjustment. Hold Command or Ctrl to select multiple groups.",
  "보정 켜기": "Enable adjustment",
  "보정 설정 삭제": "Remove adjustment",
  "보정 적용": "Apply adjustment",
  "하위 이미지 트랙 보정 설정이 올바르지 않아요.": "Invalid lower image-track adjustment.",
  "하위 이미지 보정의 렌더 입력 한도를 넘었어요.": "The lower-image adjustment render limit was reached.",
  "활성 하위 트랙 조정은 교환 파일로 보낼 수 없어요. 먼저 끄거나 컷 스튜디오 프로젝트로 저장하세요.": "An active lower-track adjustment cannot be exported as interchange. Disable it or keep the native Cut Studio project.",
  "ATN 검사": "Inspect ATN",
  "PRFPSET 검사": "Inspect PRFPSET",
  "MOGRT 검사": "Inspect MOGRT",
  "Premiere 효과 프리셋 검사": "Inspect Premiere effect presets",
  "기록된 효과 정보만 봅니다. 프리셋을 설치하거나 적용하지 않아요.": "Shows recorded effect metadata only. Does not install or apply presets.",
  "PRFPSET 파일": "PRFPSET file",
  "Photoshop ATN 검사": "Inspect Photoshop ATN",
  "액션은 실행하지 않아요. 지원하는 일부 단계만 내장 이미지 효과로 바꿔 적용할 수 있어요.": "Photoshop actions never run. Supported steps can be translated to built-in image effects.",
  "ATN 파일": "ATN file",
  "PAT 패턴": "PAT pattern",
  "Photoshop PAT 패턴": "Photoshop PAT pattern",
  "PAT 파일": "PAT file",
  "타일 배율": "Tile scale",
  "가로 반복": "Horizontal repeats",
  "세로 반복": "Vertical repeats",
  "패턴 반복 미리보기": "Pattern repeat preview",
  "패턴 레이어 추가": "Add pattern layer",
  "패턴 레이어를 추가할 트랙과 프로젝트 한도를 확인하세요.": "Check the destination track and project limits before adding the pattern.",
  "Photoshop GRD 가져오기": "Import Photoshop GRD",
  "가져온 GRD": "Imported GRD",
  "Photoshop ABR 가져오기": "Import Photoshop ABR",
  "ABR 브러시": "ABR brush",
  "ABR 브러시 선택": "Use ABR brush",
  "기본 팁 사용": "Use default tip",
  "채우기 레이어": "Fill layer",
  "채우기 종류": "Fill type",
  "단색": "Solid",
  "선형 그라디언트": "Linear gradient",
  "체커 패턴": "Checker pattern",
  "채우기 레이어 미리보기": "Fill layer preview",
  "첫 번째 색": "First color",
  "두 번째 색": "Second color",
  "그라디언트 각도 (°)": "Gradient angle (°)",
  "패턴 크기 (px)": "Pattern size (px)",
  "채우기 알파 (%)": "Fill alpha (%)",
  "채우기 적용": "Apply fill",
  "채우기 레이어 정보가 지원 범위를 벗어났어요.": "Fill layer data exceeds the supported limits.",
  "벡터 도형": "Vector shapes",
  "도형": "Shape",
  "펜 경로": "Pen path",
  "벡터 도형 미리보기": "Vector shape preview",
  "너비 (%)": "Width (%)",
  "경로 닫기": "Close path",
  "점 추가": "Add point",
  "채우기": "Fill",
  "채우기 색": "Fill color",
  "외곽선": "Stroke",
  "외곽선 색": "Stroke color",
  "외곽선 굵기 (%)": "Stroke width (%)",
  "도형 적용": "Apply shape",
  "벡터 도형 정보가 지원 범위를 벗어났어요.": "Vector shape data exceeds the supported limits.",
  "필압 곡선": "Pressure curve",
  "저장된 획 설정": "Saved stroke settings",
  "저장된 획 {0} 설정": "Saved stroke {0} settings",
  "획 설정": "Stroke settings",
  "획 {0} 설정": "Stroke {0} settings",
  "비트맵 팁의 원본 모양과 알파는 유지돼요.": "The bitmap tip's original shape and alpha are preserved.",

  "선형": "Linear",
  "부드러움": "Soft",
  "단단함": "Firm",
  "브러시 경도 (%)": "Brush hardness (%)",
  "알파 텍스처": "Alpha texture",
  "매끈함": "Smooth",
  "입자": "Grain",
  "브러시 간격 (%)": "Brush spacing (%)",
  "기록할 수 있는 브러시 이동 한도에 도달했어요.": "The brush travel limit has been reached.",
  "브러시 레이어": "Brush layer",
  "브러시": "Brush",
  "브러시 색": "Brush color",
  "크기 (px)": "Size (px)",
  "지우개": "Eraser",
  "획 실행 취소": "Undo stroke",
  "브러시 그리기 영역": "Brush drawing area",
  "그래픽 레이어 추가": "Add graphic layer",
  "브러시 레이어를 추가했어요.": "Brush layer added.",
  "그릴 영상 트랙을 먼저 만드세요.": "Create a video track before painting.",

  "레이어 마스크": "Layer mask",
  "마스크 모양": "Mask shape",
  "없음": "None",
  "사각형": "Rectangle",
  "타원": "Ellipse",
  "중심 X (%)": "Center X (%)",
  "중심 Y (%)": "Center Y (%)",
  "폭 (%)": "Width (%)",
  "높이 (%)": "Height (%)",
  "겹친 클립 디졸브": "Dissolve overlap",
  "같은 영상 트랙 위에서 앞 클립과 겹친 뒤 적용하세요.": "Overlap this clip with a preceding clip on the same video track first.",
  "겹친 부분에 디졸브를 적용했어요.": "Applied a dissolve over the overlap.",
  "겹치는 길이를 뒤 클립의 절반 이하로 줄여주세요.": "Make the overlap no longer than half the incoming clip.",

  "QHD 16:9 · 2560 × 1440": "QHD landscape 16:9 · 2560 × 1440",
  "PSD 폴더: {0}": "PSD folder: {0}",
  "PSD 폴더 이름: {0}": "PSD folder name: {0}",
  "PSD 폴더 이름을 바꿨어요.": "Renamed the PSD folder.",
  "4K 가로 16:9 · 3840 × 2160": "4K landscape 16:9 · 3840 × 2160",
  "4K 세로 9:16 · 2160 × 3840": "4K portrait 9:16 · 2160 × 3840",
  "프레임 속도": "Frame rate",
  "대비 (%)": "Contrast (%)",
  "채도 (%)": "Saturation (%)",
  "가장자리 자르기": "Crop edges",
  "왼쪽 (%)": "Left (%)",
  "오른쪽 (%)": "Right (%)",
  "위쪽 (%)": "Top (%)",
  "아래쪽 (%)": "Bottom (%)",
  "화면 페이드": "Video fades",
  "페이드 인 (초)": "Fade in (s)",
  "페이드 아웃 (초)": "Fade out (s)",
  "리플 삭제": "Ripple delete",
  "소스 모니터": "Source Monitor",
  "원본 미디어 정보": "Original media information",
  "기록 없음": "Not recorded",
  "HLG → SDR 사본 가져오기": "Import HLG as SDR copy",
  "HDR 원본의 프레임과 오디오 시간 또는 길이를 정확히 보존할 수 없어요.": "The HDR source frame and audio timing or duration could not be preserved exactly.",
  "Möbius · PQ {0}니트 기준 → Rec.709 SDR 100니트": "Möbius · PQ {0}-nit reference → Rec.709 100-nit SDR",
  "원본 HDR10 표시 정보": "Source HDR10 mastering metadata",
  "{0} · 최대 {1}니트 · MaxCLL {2} · MaxFALL {3}": "{0} · {1} nits peak · MaxCLL {2} · MaxFALL {3}",
  "PQ의 HDR10 표시 정보는 D65 기반 P3 또는 BT.2020, 기준 최대 1000 또는 4000니트, 유효한 밝기값이 모든 프레임에 일치하는 정적 HEVC 태그만 지원해요.": "PQ HDR10 requires consistent static HEVC metadata across all frames, P3 or BT.2020 D65, 1000- or 4000-nit mastering, and valid light levels.",
  "변환한 Rec.709 MP4 다운로드": "Download converted Rec.709 MP4",
  "SDR 사본": "SDR copy",
  "표시 메타데이터 없는 HLG만 지원해요.": "Only HLG without display metadata is supported.",
  "Möbius · HLG 기준 화면 1000니트 → Rec.709 SDR 100니트": "Möbius · HLG 1000-nit reference display → 100-nit Rec.709 SDR",
  "HLG SDR 사본은 회전·Dolby Vision·표시 메타데이터 없는 단일 10비트 BT.2020 HLG 영상만 지원해요 (30초, 최대 1920×1080).": "HLG SDR copy requires one 10-bit BT.2020 HLG video without rotation, Dolby Vision, or display metadata (up to 30 seconds and 1920×1080).",
  "HLG를 SDR로 변환하지 못했어요. FFmpeg zscale 및 tonemap 지원을 확인하세요.": "Could not convert HLG to SDR. Verify FFmpeg zscale and tonemap support.",
  "HDR은 일반 가져오기를 지원하지 않아요. 지원되는 PQ 또는 HLG 영상은 해당 SDR 사본 가져오기를 사용하세요.": "Ordinary import does not support HDR. Use the explicit SDR copy import for supported PQ or HLG sources.",
  "HDR → SDR 사본은 최대 256MiB까지 지원해요.": "HDR to SDR copies support files up to 256 MiB.",
  "PQ → SDR 사본 가져오기": "Import PQ as SDR copy",
  "파일 색상 (원색 · 전달 함수 · 행렬 · 범위 · 픽셀)": "File color (primaries · transfer · matrix · range · pixel format)",
  "변환 전 원본 색상": "Source color before conversion",
  "톤매핑": "Tone mapping",
  "Möbius · PQ 1000니트 기준 → Rec.709 SDR 100니트": "Möbius · PQ 1000-nit reference → 100-nit Rec.709 SDR",
  "HDR은 일반 가져오기를 지원하지 않아요. 지원하는 PQ 영상은 PQ → SDR 사본 가져오기를 사용하세요.": "Ordinary import does not support HDR. Use Import PQ as SDR copy for supported PQ sources.",
  "SDR 사본은 30초 이내의 표시 메타데이터 없는 단일 10비트 BT.2020 PQ 영상만 지원해요.": "SDR copy supports a single 10-bit BT.2020 PQ video without display metadata, up to 30 seconds.",
  "프레임별 HDR 색상 태그가 일치하지 않거나 추가 HDR 메타데이터가 있어요.": "Frame color tags differ or the source contains additional HDR metadata.",
  "알 수 없는 색상 변환 방식이에요.": "Unknown color conversion mode.",
  "PQ → SDR 사본은 최대 256MiB까지 지원해요.": "PQ to SDR copy supports files up to 256 MiB.",
  "HDR 원본 정보를 확인하지 못했어요.": "Could not verify the HDR source information.",
  "PQ를 SDR로 변환하지 못했어요. FFmpeg zscale 및 tonemap 지원을 확인하세요.": "Could not convert PQ to SDR. Verify FFmpeg zscale and tonemap support.",
  "SDR 사본의 Rec.709 색상 태그를 확인하지 못했어요.": "Could not verify Rec.709 tags in the SDR copy.",
  "HDR10 원본 보존 가져오기 (SDR 미리보기)": "Keep HDR10 original (SDR preview)",
  "Rec.709 자르기 출력을 준비하는 중…": "Preparing the trimmed Rec.709 export…",
  "Rec.709 자르기 출력을 저장했어요.": "Saved the trimmed Rec.709 export.",
  "Rec.709 자르기 MP4를 저장했어요: {0}": "Saved trimmed Rec.709 MP4: {0}",
  "Rec.709 자르기 MP4 받기": "Download trimmed Rec.709 MP4",
  "Rec.709 MP4 자르기 출력": "Render trimmed/cropped Rec.709 MP4",
  "Rec.709 자르기 출력은 같은 트랙의 효과 없는 720p30 Rec.709 8비트 영상 1~2클립만 지원해요.": "This Rec.709 render requires one or two effects-free 720p30 Rec.709 8-bit clips on the same track.",
  "Rec.709 자르기 출력은 모두 무음이거나 동일 구성의 48kHz AAC를 지원해요.": "All cuts must be silent or contain 48 kHz AAC with matching channels.",
  "Rec.709 자르기 출력은 색차 픽셀 경계에 맞는 짝수 픽셀 자르기만 지원해요.": "Crop edges must land on even pixels for the source chroma grid.",
  "HDR10 10비트 자르기 MP4 (무음)": "HDR10 10-bit crop MP4 (silent)",
  "HDR10 10비트 자르기는 보존된 무음 720p30 HDR10 원본 한 클립, 최대 12프레임만 지원해요.": "This native HDR10 crop supports one retained silent 720p30 clip, up to 12 output frames.",
  "HDR10 자르기 영역은 색차 격자에 맞는 짝수 픽셀 경계로 맞추세요.": "Set HDR10 crop edges to even pixels on the chroma grid.",
  "HDR10 10비트 자르기를 검증하는 중…": "Verifying the HDR10 10-bit crop…",
  "HDR10 10비트 자르기 출력을 저장했어요.": "Saved the HDR10 10-bit crop.",
  "HDR10 자르기 MP4를 저장했어요: {0}": "Saved HDR10 crop MP4: {0}",
  "HDR10 자르기 MP4 받기": "Download HDR10 crop MP4",
  "편집 전 HDR10 원본 MP4": "Export untouched HDR10 source MP4",
  "HDR10 시작 가능 프레임 (0부터)": "HDR10 eligible start frames (zero-based)",
  "HDR10 컷 연결 (무음 MP4 · 음성 PCM MOV)": "Join HDR10 cuts (silent MP4 · audio PCM MOV)",
  "HDR10 컷 연결은 별도 구간이나 출력 설정 변경을 지원하지 않아요.": "HDR10 cuts do not allow a separate export range or changed output settings.",
  "HDR10 컷 연결은 같은 영상 트랙에서 빈틈 없이 연결한 720p30 클립 2~3개만 지원해요.": "HDR10 cuts require 2–3 contiguous 720p30 clips on the same track.",
  "HDR10 컷 연결은 모두 무음이거나, 같은 채널 구성의 검증된 48kHz 음성이 필요해요.": "All HDR10 cuts must be silent or carry verified 48 kHz audio with matching channel layouts.",
  "HDR10 원본의 코덱 구성, 표시 정보 또는 시간 단위가 서로 달라 컷을 연결할 수 없어요.": "Cannot join HDR10 originals with different codec configuration, display metadata or time bases.",
  "HDR10 컷을 선택한 프레임과 시간 그대로 연결하지 못했어요.": "Could not join the selected HDR10 frames without altering their content or timing.",
  "HDR10 키프레임 구간 (무음 MP4 · 음성 PCM MOV)": "HDR10 keyframe trim (silent MP4 · audio PCM MOV)",
  "HDR10 키프레임 구간에서는 타임라인의 클립을 자른 뒤 내보내세요. 별도 구간·출력 설정은 지원하지 않아요.": "Trim the selected HDR10 clip on the timeline. Separate range and export settings are unsupported.",
  "HDR10 키프레임 구간은 4초 이하의 720p30 원본 한 클립과 편집 효과 없는 구간만 지원해요.": "HDR10 trim requires one unmodified 720p30 source up to 4 seconds.",
  "HDR10 구간 시작을 키프레임에 맞춰 주세요. 재정렬되는 B 프레임이나 검증되지 않은 음성 시간축이 있는 원본은 지원하지 않아요.": "Start on an HDR10 keyframe. Sources with reordered B-frames or unverified audio clocks are unsupported.",
  "선택한 HDR10 원본 구간을 프레임과 메타데이터 손실 없이 저장하지 못했어요.": "Could not preserve the selected HDR10 frames and metadata without change.",
  "HDR10 원본을 검증하는 중…": "Verifying the HDR10 source…",
  "HDR10 원본 MP4 저장을 완료했어요.": "Saved the untouched HDR10 MP4.",
  "HDR10 MP4를 저장했어요: {0}": "Saved HDR10 MP4: {0}",
  "HDR10 MP4 열기": "Open HDR10 MP4",
  "HDR10 원본 내보내기는 구간이나 출력 설정 변경을 지원하지 않아요.": "HDR10 source export does not support a range or changed export settings.",
  "HDR10 원본 내보내기는 편집하지 않은 720p30 HDR10 보존 클립 전체 하나만 지원해요.": "HDR10 source export requires one complete untouched 720p30 retained HDR10 clip.",
  "정적 HDR10 Main10 MP4와 정확한 720p30 영상·AAC 시간 정보를 확인하지 못했어요.": "Could not verify static HDR10 Main10 MP4 or exact 720p30 video and AAC timing.",
  "HDR10 영상·음성 또는 표시 정보가 원본과 달라 파일을 저장하지 않았어요.": "Export was refused because the HDR10 video, audio, or display metadata would change.",
  "Rec.709 MP4 원본 보존": "Export untouched Rec.709 MP4",
  "Rec.709 두 클립 컷 보존 (MOV)": "Preserve two Rec.709 hard cuts (MOV)",
  "같은 Rec.709 720p 25/30fps 클립 두 개를 효과 없이 붙인 최대 4초 영상만 저장해요. 일반 공유용이 아닌 무손실 보존용이에요.": "Archives up to four seconds from two matching 720p25/30 Rec.709 clips with no effects. This lossless preset is not intended for sharing.",
  "Rec.709 컷을 확인하는 중…": "Checking Rec.709 cuts…",
  "Rec.709 컷 보존 MOV를 저장했어요.": "Preserved Rec.709 cuts as MOV.",
  "Rec.709 컷 MOV를 저장했어요: {0}": "Saved Rec.709 hard cuts: {0}",
  "Rec.709 컷 보존 MOV 받기": "Download preserved Rec.709 cuts",
  "Rec.709 컷 보존은 720p 25/30fps의 Rec.709 영상 두 개를 빈틈 없이 배치한 단일 트랙만 지원해요. 효과, 전환, 음량 편집, 구간·출력 설정 변경은 지원하지 않아요.": "Rec.709 preservation requires exactly two contiguous 720p 25/30 fps clips on one track, with no effects, transitions, audio edits, or export overrides.",
  "원본 두 개의 Rec.709 제한 범위, 고정 프레임 속도 또는 소리 규격을 확인하지 못했어요.": "Could not verify both sources as limited-range CFR Rec.709 with matching audio.",
  "Rec.709 컷 보존 출력의 프레임이나 소리 규격을 확인하지 못해 저장하지 않았어요.": "Export was not saved because the output could not be verified.",
  "시퀀스와 해상도·속도가 같은 PQ 변환 SDR 사본 한 클립 전체를 그대로 내보내요. 위 설정은 적용하지 않아요.": "Exports one entire PQ-derived SDR clip at the same resolution and frame rate as the sequence. The settings above do not apply.",
  "Rec.709 사본을 확인하는 중…": "Verifying the Rec.709 copy…",
  "Rec.709 MP4 원본 보존을 완료했어요.": "Untouched Rec.709 MP4 exported.",
  "Rec.709 MP4를 저장했어요: {0}": "Saved Rec.709 MP4: {0}",
  "Rec.709 MP4 열기": "Open Rec.709 MP4",
  "Rec.709 원본 보존은 해상도와 프레임 속도가 같은 PQ 변환 SDR 사본 한 클립 전체만 지원해요. 자르기·효과·합성·음량 수정은 기본 내보내기를 사용하세요.": "Untouched Rec.709 requires one whole PQ-derived SDR clip at matching resolution and frame rate. For trims, effects, composition or volume changes, use standard export.",
  "Rec.709 원본 보존에서는 구간과 내보내기 설정 변경을 지원하지 않아요.": "Untouched Rec.709 does not support range or export-setting overrides.",
  "Rec.709 원본 보존에 필요한 영상의 색상 태그 또는 프레임 타이밍을 확인하지 못했어요.": "Could not verify the input color tags or frame timing for Rec.709 passthrough.",
  "출력의 Rec.709 태그와 스트림 타이밍이 유지되지 않아 파일을 내보내지 않았어요.": "The Rec.709 tags or stream timing were not preserved; no file was exported.",
  "원본 타임코드 확인": "Verify source timecode",
  "표시된 원본 프레임을 시작점으로": "Mark shown source frame as In",
  "표시된 원본 프레임을 끝점으로": "Mark shown source frame as Out",
  "같은 기준 속도에서는 표시된 원본 프레임 이후의 첫 프로젝트 눈금에 표시해요. 끝점은 포함하지 않아요.": "With matching nominal rates, mark the first project tick at or after the shown frame. Out is exclusive.",
  "이전 원본 프레임": "Previous source frame",
  "다음 원본 프레임": "Next source frame",
  "원본 프레임을 찾는 중…": "Seeking the source frame…",
  "요청한 원본 프레임이 표시되지 않았어요. 다시 탐색해 주세요.": "The requested source frame was not displayed. Seek again.",
  "표시된 원본 프레임을 기다리는 중…": "Waiting for a presented source frame…",
  "원본의 프레임 타이밍을 확인하는 중…": "Verifying source frame timing…",
  "{0} · 원본 프레임 {1}": "{0} · source frame {1}",
  "원본에 확인 가능한 고정 프레임 속도와 지원되는 타임코드 트랙이 없어요.": "The original has no verifiable constant frame cadence and supported timecode track.",
  "다른 원본의 타임코드를 확인 중이에요. 잠시 후 다시 열어 주세요.": "Another source timecode is being verified. Reopen this source in a moment.",
  "원본 시작 타임코드": "Source start timecode",
  "릴 이름": "Reel name",
  "MXF 소재 패키지": "MXF material package",
  "카메라 제조사": "Camera make",
  "카메라 모델": "Camera model",
  "원본 오디오 채널": "Original audio channels",
  "오디오 없음": "No audio",
  "{0}채널": "{0} channels",
  "원본 오디오 트랙 {0}": "Original audio track {0}",
  "소스 열기: {0}": "Open in Source Monitor: {0}",
  "선택 구간을 타임라인에 추가": "Add range to timeline",
  "현재 위치를 시작점으로": "Set In to playhead",
  "현재 위치를 끝점으로": "Set Out to playhead",
  "끝 (초)": "Out (s)",
  "누른 트랙의 빈 구간을 닫았어요.": "Closed the gap on the selected track.",
  "겹치는 클립이 있어 안전하게 빈 구간을 닫을 수 없어요.": "The clips overlap, so the gap could not be closed safely.",
  "시작점과 끝점 사이에 한 프레임 이상의 구간을 선택하세요.": "Choose a range of at least one frame between In and Out.",
  "이 소스는 브라우저에서 미리 볼 수 없어요.": "The browser could not preview this source.",

  "컷 스튜디오": "Cut Studio",
  "편집 작업실": "Editing workspace",
  "프로젝트 이름": "Project name",
  "제목 없는 프로젝트": "Untitled project",
  "로컬 프로젝트": "Local project",
  "프로젝트 작업": "Project actions",
  "새 프로젝트": "New project",
  "이전 프로젝트 JSON 검수": "Review older project JSON",
  "프로젝트 이전 검수": "Project migration review",
  "새 사본 만들기": "Create new copy",
  "개인정보 없는 검수 요약 저장": "Save redacted review summary",
  "이 버전에서 빠지는 편집 항목: {0}": "Edit field omitted by this version: {0}",
  "이 버전에서 값이 바뀌는 편집 항목: {0}": "Edit value changed by this version: {0}",
  "검수 세부 내역은 처음 100건만 표시해요.": "Only the first 100 review details are shown.",
  "원본 미디어를 다시 연결해야 편집 값을 비교할 수 있어요.": "Relink the original media before comparing authored edits.",
  "프로젝트 파일 확인 중…": "Checking project file…",
  "원본 포맷 {0} → 현재 포맷 {1}": "Source format {0} → current format {1}",
  "다른 미디어가 연결되어 있어요: {0}": "A different media item is linked: {0}",
  "보존할 수 없는 편집 값: {0}": "Edit value cannot be preserved: {0}",
  "지원하지 않는 프로젝트 포맷이에요.": "This project format is not supported.",
  "올바른 프로젝트 구조가 아니에요.": "Invalid project structure.",
  "비어 있는 기본 항목 추가: {0}": "Add empty default: {0}",
  "원본을 보존하고 별도의 프로젝트 사본을 만들 수 있어요.": "A separate project copy can be created without changing the original.",
  "누락 또는 비호환 항목 때문에 사본을 만들지 않았어요.": "No copy was created because items are missing or incompatible.",
  "원본을 보존하고 새 프로젝트 사본을 열었어요.": "Opened a new project copy without changing the original.",
  "검수한 원본과 달라요. 다시 검수하세요.": "The file differs from the reviewed version. Review it again.",
  "지원하는 컷 스튜디오 프로젝트 JSON을 선택하세요.": "Choose a supported Cut Studio project JSON.",
  "편집 전 16비트 PSD 원본 포함 패키지 저장": "Save package with unchanged 16-bit PSD original",
  "HDR10 원본 포함 패키지 저장": "Save package with HDR10 original",
  "현재 타임라인에 사용한, 검증 가능한 HDR10 원본 한 개와 SDR 사본이 필요해요.": "The timeline must reference one verified retained HDR10 original and its SDR copy.",
  "HDR10 원본으로 같은 SDR 사본을 재생성하지 못해 패키지를 열지 않았어요.": "Could not recreate the same SDR copy from this HDR10 original; package was not opened.",
  "현재 프로젝트 패키지 저장": "Save current project package",
  "프로젝트 패키지 열기": "Open project package",
  "프로젝트 패키지 확인 중…": "Checking project package…",
  "프로젝트 패키지 만드는 중…": "Building project package…",
  "원본 미디어와 함께 새 프로젝트 사본을 열었어요.": "Opened a new project copy with its original media.",
  "원본 미디어를 포함한 패키지를 저장했어요.": "Saved a package with original media.",
  "지원하지 않거나 손상된 프로젝트 패키지예요.": "This project package is not supported or is damaged.",
  "패키지에 원본 미디어가 빠져 있어요. 원본이 포함된 패키지를 다시 저장해 주세요.": "Original media is missing. Export a new package that includes the originals.",
  "패키지는 미디어 32개와 원본 합계 512 MiB까지 지원해요.": "A package supports up to 32 assets and 512 MiB of originals.",
  "LUT 또는 기본 글꼴 이외의 글꼴을 쓰는 프로젝트는 아직 패키지로 옮길 수 없어요.": "Projects using LUTs or non-default fonts cannot yet be packaged.",
  "다른 패키지 작업이 진행 중이에요.": "Another project package is in progress.",
  "프로젝트 열기": "Open project",
  "열기": "Open",
  "프로젝트 저장": "Save project",
  "저장": "Save",
  "MP4 내보내기": "Export MP4",
  "편집 작업 공간": "Editing workspace",
  "미디어": "Media",
  "미디어 가져오기": "Import media",
  "이미지 시퀀스 가져오기": "Import image sequence",
  "이미지 시퀀스를 만드는 중…": "Building the image sequence…",
  "이미지 시퀀스 {0}장 · {1}fps를 가져왔어요.": "Imported image sequence: {0} frames at {1} fps.",
  "이미지 시퀀스는 2~240장, 총 96MiB까지 가져올 수 있어요.": "An image sequence may include 2–240 files, up to 96 MiB total.",
  "번호가 붙은 같은 이름의 PNG 또는 JPEG 파일을 선택하세요.": "Select numbered PNG or JPEG files with a common name prefix.",
  "이미지 시퀀스 파일을 읽지 못했어요.": "An image sequence file could not be read.",
  "이미지 시퀀스는 해상도가 서로 같은 불투명 8비트 SDR 이미지여야 해요.": "All frames must be opaque 8-bit SDR images of the same dimensions.",
  "이미지 시퀀스를 영상으로 만드는 중 오류가 났어요.": "The image sequence could not be encoded.",
  "이미지 시퀀스에 빠지거나 중복된 프레임 번호가 있어요.": "The image sequence has missing or duplicate frame numbers.",
  "다른 이미지 시퀀스를 가져오는 중이에요.": "Another image sequence is being imported.",
  "가져온 미디어": "Imported media",
  "원본 파일은 변경하지 않아요.": "Your original files are not modified.",
  "프로그램 모니터": "Program Monitor",
  "합성 미리보기": "Composite preview",
  "타임라인 미리보기": "Timeline preview",
  "합성된 영상": "Composited video",
  "현재 시간": "Current time",
  "처음으로": "Go to start",
  "재생 / 일시 정지 (Space)": "Play / Pause (Space)",
  "재생 / 일시 정지": "Play / Pause",
  "끝으로": "Go to end",
  "시퀀스 전체 길이": "Sequence duration",
  "속성": "Properties",
  "선택한 클립의 속성": "Selected clip properties",
  "타임라인": "Timeline",
  "편집 도구": "Editing tools",
  "실행 취소 (⌘Z)": "Undo (⌘Z)",
  "실행 취소": "Undo",
  "다시 실행 (⇧⌘Z)": "Redo (⇧⌘Z)",
  "다시 실행": "Redo",
  "클립 작업": "Clip actions",
  "재생 헤드 위치에서 분할": "Split at playhead",
  "분할": "Split",
  "선택 클립 삭제": "Delete selected clip",
  "삭제": "Delete",
  "텍스트 클립 추가": "Add text clip",
  "텍스트": "Text",
  "트랙 추가": "Add track",
  "영상 트랙 추가": "Add video track",
  "영상 트랙": "Video track",
  "오디오 트랙 추가": "Add audio track",
  "오디오 트랙": "Audio track",
  "확대": "Zoom",
  "타임라인 확대": "Timeline zoom",
  "타임라인 트랙": "Timeline tracks",
  "이 컴퓨터에서 편집 중": "Editing on this Mac",
  "MP4 열기": "Download MP4",
  "재생 / 정지": "Play / Pause",
  "내 작업": "My projects",
  "닫기": "Close",
  "저장된 프로젝트": "Saved projects",
  "새 작업": "New edit",
  "화면 비율과 해상도": "Aspect ratio and resolution",
  "가로 16:9 · 1920 × 1080": "Landscape 16:9 · 1920 × 1080",
  "세로 9:16 · 1080 × 1920": "Portrait 9:16 · 1080 × 1920",
  "정사각 1:1 · 1080 × 1080": "Square 1:1 · 1080 × 1080",
  "가로 16:9 · 1280 × 720": "Landscape 16:9 · 1280 × 720",
  "세로 9:16 · 720 × 1280": "Portrait 9:16 · 720 × 1280",
  "만들기": "Create",
  "언어": "Language",
  "오디오": "Audio",
  "영상": "Video",
  "그래픽": "Graphics",
  "음악": "Music",
  "제목": "Titles",
  "이미지": "Image",
  "새 제목": "New title",
  "요청을 마치지 못했어요.": "The request could not be completed.",
  "실행 취소했어요.": "Undone.",
  "다시 실행했어요.": "Redone.",
  "클립을 고르고 재생 위치를 클립 안에 놓으세요.": "Select a clip and move the playhead inside it.",
  "재생 위치에서 클립을 나눴어요.": "Clip split at the playhead.",
  "트랙은 16개까지 추가할 수 있어요.": "You can add up to 16 tracks.",
  "텍스트는 영상 트랙에 추가할 수 있어요. 영상 트랙을 먼저 만드세요.": "Create a video track before adding a text clip.",
  "오른쪽 속성에서 제목을 편집할 수 있어요.": "Edit the title in the Properties panel.",
  "영상·이미지와 오디오는 각각 맞는 트랙에 놓으세요.": "Place video and images on video tracks, and audio on audio tracks.",
  "미디어 가져오는 중…": "Importing media…",
  "{0}개 가져왔어요.": "Imported: {0}.",
  "{0}개 가져왔어요. 실패 {1}개: {2}": "Imported: {0}. Failed: {1}. {2}",
  "아직 미디어가 없어요. 파일을 가져오거나 이곳에 드롭하세요.": "No media yet. Import files or drop them here.",
  "{0}초": "{0} s",
  "{0} 타임라인에 추가": "Add {0} to the timeline",
  "재생 위치에 추가": "Add at playhead",
  "시간": "Time",
  "활성 트랙 선택": "Set as active track",
  "켜기": "Enable",
  "끄기": "Disable",
  "타임라인 트랙 위에 놓으세요.": "Drop on a timeline track.",
  "자막 클립은 자막 트랙 안에서만 이동할 수 있어요.": "Caption clips can only move within caption tracks.",
  "전환 또는 크로스페이드를 먼저 제거하고 다른 트랙으로 옮기세요.": "Remove the transition or crossfade before moving to another track.",
  "클립을 이동했어요.": "Clip moved.",
  "클립 길이를 바꿨어요.": "Clip trimmed.",
  "이 형식은 브라우저 미리보기에서 읽지 못했어요: {0}": "Browser preview doesn't support this file: {0}",
  "역재생": "Reverse playback",
  "정방향 재생": "Forward playback",
  "정지": "Stopped",
  "J 역재생 · K 정지 · L 정방향 재생": "J reverse · K stop · L forward",
  "재생": "Play",
  "일시 정지": "Pause",
  "타임라인에 클립을 먼저 추가하세요.": "Add a clip to the timeline first.",
  "편집 가능한 프로젝트를 이 맥에 저장했어요.": "Editable project saved on this Mac.",
  "저장하지 않은 변경이 있어요. 이 프로젝트를 닫을까요?": "Close this project without saving your changes?",
  "프로젝트 선택 화면을 찾지 못했어요.": "The project picker could not be opened.",
  "저장된 프로젝트를 다시 열었어요.": "Saved project reopened.",
  "저장된 프로젝트가 없어요.": "No saved projects.",
  "보호된 중첩 프로젝트": "Protected nested projects",
  "별도 탭에서 열려 지금 편집 중인 프로젝트는 그대로 유지돼요.": "Opens in a separate tab and leaves the current edit untouched.",
  "보호된 중첩 프로젝트가 없어요.": "No protected nested projects.",
  "최근 저장한 보호 프로젝트 최대 32개를 보여줘요.": "Showing up to 32 recently saved protected projects.",
  "보호 프로젝트 목록을 불러오지 못했어요.": "Could not load protected projects.",
  "보호 편집기에서 열기 · {0}": "Open in protected editor · {0}",
  "새 프로젝트 이름": "Name the new project",
  "새 프로젝트를 만들었어요.": "New project created.",
  "내보낼 타임라인이 비어 있어요.": "Add a clip to the timeline before exporting.",
  "내보내기를 시작하는 중…": "Starting export…",
  "이 맥에서 MP4 렌더링을 시작했어요.": "Started rendering the MP4 on this Mac.",
  "MP4 내보내기를 완료했어요.": "MP4 export complete.",
  "MP4를 저장했어요: {0}": "MP4 saved: {0}",
  "렌더링 {0}%": "Rendering {0}%",
  "프로젝트를 열었어요. 타임라인을 눌러 미리보세요.": "Project opened. Click the timeline to preview.",
  "타임라인에서 클립을 선택하면 위치, 길이, 효과를 조절할 수 있어요.": "Select a clip in the timeline to adjust timing, position, and effects.",
  "화면에 표시할 문구": "Text to display",
  "시작 (초)": "Start (s)",
  "길이 (초)": "Duration (s)",
  "소스 시작 (초)": "Source in (s)",
  "화면 변형": "Transform",
  "X 위치 (%)": "X position (%)",
  "Y 위치 (%)": "Y position (%)",
  "크기 (%)": "Scale (%)",
  "회전 (°)": "Rotation (°)",
  "불투명도 (%)": "Opacity (%)",
  "위치 애니메이션": "Position animation",
  "종료 위치 사용": "Use end position",
  "끝 X 위치 (%)": "End X position (%)",
  "끝 Y 위치 (%)": "End Y position (%)",
  "시작 위치에서 종료 위치까지 직선으로 이동해요.": "Moves in a straight line from the start to the end position.",
  "이미지 보정": "Image adjustments",
  "밝기 (%)": "Brightness (%)",
  "문구": "Text content",
  "글자 크기 (px)": "Font size (px)",
  "제목 글꼴": "Title font",
  "제목 정렬": "Title alignment",
  "왼쪽 정렬": "Align left",
  "가운데 정렬": "Align center",
  "오른쪽 정렬": "Align right",
  "줄 간격 (px)": "Line spacing (px)",
  "X 위치는 정렬 기준점이에요. 문구는 최대 16줄이에요.": "The X position is the alignment anchor. Titles support up to 16 lines.",
  "글자색": "Text color",
  "볼륨 (%)": "Volume (%)",
  "클립 관리": "Clip actions",
  "클립 복제": "Duplicate clip",
  "클립 삭제": "Delete clip",
  "미디어 클립": "Media clip",
  "클립": "Clip",
  "링크 파일은 읽지 않아요.": "Symbolic links are not supported.",
  "미디어 ID가 잘못됐어요.": "Invalid media ID.",
  "미디어 목록이 손상됐어요.": "The media list is damaged.",
  "미디어 파일이 없어요.": "The media file is missing.",
  "이 파일을 영상·이미지·오디오로 읽을 수 없어요.": "This file could not be read as video, image, or audio.",
  "지원하는 이미지·영상·오디오 트랙이 없어요.": "No supported image, video, or audio tracks found.",
  "길이를 읽을 수 없는 미디어예요.": "The media duration could not be read.",
  "지원 범위를 넘는 이미지·영상 해상도예요.": "The image or video resolution is too high.",
  "브라우저에서 재생할 미리보기로 변환하지 못했어요.": "A browser-compatible preview could not be created.",
  "컷 스튜디오 1번 포맷만 열 수 있어요.": "Only Cut Studio project format 1 is supported.",
  "이 프로젝트의 출력 해상도는 지원하지 않아요.": "This project's output resolution is not supported.",
  "유효하지 않은 프레임 속도예요.": "Invalid frame rate.",
  "트랙은 1~16개까지 사용할 수 있어요.": "Use between 1 and 16 tracks.",
  "트랙 목록이 올바르지 않아요.": "Invalid track list.",
  "미디어는 최대 500개까지 사용할 수 있어요.": "You can use up to 500 media items.",
  "유효하지 않은 미디어예요.": "Invalid media item.",
  "이 컴퓨터의 미디어 보관함에 없는 파일이 있어요.": "A file is missing from this Mac's media library.",
  "클립은 최대 180개까지 사용할 수 있어요.": "You can use up to 180 clips.",
  "유효하지 않은 클립 또는 트랙이에요.": "Invalid clip or track.",
  "선택한 미디어의 트랙 유형이 맞지 않아요.": "The track type does not match the selected media.",
  "클립에 필요한 미디어가 없어요.": "Media required by the clip is missing.",
  "타임라인에 클립을 추가한 뒤 내보내세요.": "Add a clip to the timeline before exporting.",
  "첫 버전에서는 30분까지 내보낼 수 있어요.": "Exports are limited to 30 minutes.",
  "이 Mac의 기본 한글 글꼴을 찾을 수 없어요.": "The default Korean font could not be found on this Mac.",
  "FFmpeg 내보내기 실패: {0}": "FFmpeg export failed: {0}",
  "요청 크기가 허용 범위를 넘어요.": "The request exceeds the size limit.",
  "전송이 끝나지 않았어요.": "The transfer did not complete.",
  "파일이 없어요.": "File not found.",
  "잘못된 범위예요.": "Invalid byte range.",
  "루프백에서만 사용할 수 있어요.": "This app is only available on this Mac.",
  "잘못된 프로젝트 ID예요.": "Invalid project ID.",
  "미리보기를 찾을 수 없어요.": "Preview not found.",
  "잘못된 파일 이름이에요.": "Invalid filename.",
  "이 렌더 작업이 없어요.": "Render job not found.",
  "요청을 찾지 못했어요.": "Request not found.",
  "파일을 찾지 못했어요.": "File not found.",
  "로컬 편집 앱에서만 변경할 수 있어요.": "Changes can only be made in the local editor.",
  "한 파일은 최대 4GiB까지 가져올 수 있어요.": "The import limit is 4 GiB per file.",
  "이 미디어 확장자는 아직 지원하지 않아요.": "This media extension is not supported.",
  "파일 전송이 끊겼어요.": "The file transfer was interrupted.",
  "MP4 내보내기가 끝난 뒤 종료하세요.": "Wait for the MP4 export to finish before closing.",
  "다른 렌더 작업이 끝난 뒤 다시 시도하세요.": "Try again after another render job finishes."
};
  const preference = 'cutStudioLanguage';
  let lang = 'ko';
  try { if (localStorage.getItem(preference) === 'en') lang = 'en'; } catch {}
  const tr = (key, ...args) => {
    const label = lang === 'en' && Object.hasOwn(english, key) ? english[key] : key;
    return args.length ? label.replace(/\{(\d+)\}/g, (_, i) => String(args[i] ?? '')) : label;
  };
  const error = value => {
    const message = String(value ?? '');
    const prefix = 'FFmpeg 내보내기 실패: ';
    if (message.startsWith(prefix)) return tr('FFmpeg 내보내기 실패: {0}', message.slice(prefix.length));
    return tr(message);
  };
  const choice = document.querySelector('#ui-language');
  const staticLabels = [];
  // Capture the shipped UI only, before the editor inserts media, project data or status.
  const walk = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walk.nextNode()) {
    const node = walk.currentNode, original = node.data, key = original.trim();
    if (Object.hasOwn(english, key) && !node.parentElement.closest('#ui-language')) {
      staticLabels.push(() => { node.data = original.replace(key, () => tr(key)); });
    }
  }
  for (const el of document.querySelectorAll('[title],[aria-label],[placeholder]')) {
    for (const attr of ['title', 'aria-label', 'placeholder']) {
      const key = el.getAttribute(attr);
      if (Object.hasOwn(english, key)) staticLabels.push(() => el.setAttribute(attr, tr(key)));
    }
  }
  const refresh = () => {
    document.documentElement.lang = lang;
    if (choice) choice.value = lang;
    for (const update of staticLabels) update();
  };
  refresh();
  choice?.addEventListener('change', () => {
    lang = choice.value === 'en' ? 'en' : 'ko';
    try { localStorage.setItem(preference, lang); } catch {}
    refresh();
    window.dispatchEvent(new Event('cutstudio:language'));
  });
  return Object.freeze({tr, error, locale: () => lang === 'en' ? 'en-US' : 'ko-KR'});
})();
/* Cut Studio · integrated clip inspector. No imports or remote assets. */
(() => {
  'use strict';
  const {tr} = window.CutStudioLocale;
  const css=`
  .ceInspector{color:var(--text,#f0f3f7);min-width:0;font:inherit}
  .ceInspector *{box-sizing:border-box}
  .ceInspector [hidden]{display:none!important}
  .ceInspector .ceiHead{display:flex;align-items:flex-start;justify-content:space-between;gap:8px;padding:2px 0 13px}
  .ceInspector .ceiName{margin:0;font-size:15px;font-weight:700;overflow-wrap:anywhere}
  .ceInspector .ceiMeta,.ceInspector .ceiHint{margin:4px 0 0;color:var(--muted,#aeb8cb);font-size:11px;line-height:1.55}
  .ceInspector .ceiBadge{flex:none;padding:3px 7px;background:#203b37;color:#c1f6df;border:1px solid #37574d;border-radius:6px;font-size:10px;font-weight:750;white-space:nowrap}
  .ceInspector .ceiSection{padding:12px 0;border-top:1px solid var(--line,#333947)}
  .ceInspector h3{margin:0 0 8px;font-size:12px}
  .ceInspector .ceiGrid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:7px}
  .ceInspector .ceiSpan{grid-column:1/-1}
  .ceInspector .ceiField{display:grid;gap:4px;min-width:0}
  .ceInspector .ceiField>span{font-size:11px;color:var(--muted,#aeb8cb)}
  .ceInspector input:not([type=checkbox]),.ceInspector textarea{
    width:100%;min-width:0;border:1px solid var(--line,#434a59);border-radius:6px;background:var(--field,#171a21);color:inherit;
    padding:6px 7px;min-height:28px;font:inherit;font-size:12px;
  }
  .ceInspector input[type=color]{padding:3px 5px}
  .ceInspector select{width:100%;min-height:28px;background:#171a21;color:inherit;border:1px solid var(--line,#434a59);border-radius:6px;padding:4px;font:inherit}
  .ceInspector textarea{resize:vertical;line-height:1.5}
  .ceInspector .ceiSwitch{display:flex;align-items:center;gap:6px;font-size:12px;color:var(--text,#f0f3f7);padding-bottom:5px}
  .ceInspector .ceiSwitch input{accent-color:#a7edcd}
  .ceInspector .ceiActions{display:flex;gap:6px;flex-wrap:wrap}
  .ceInspector button{font:inherit;font-size:12px;font-weight:650;border-radius:7px;padding:5px 9px;border:1px solid var(--line,#434a59);background:var(--field,#222732);color:inherit;cursor:pointer}
  .ceInspector button:hover{filter:brightness(1.18)}
  .ceInspector button:focus-visible,.ceInspector input:focus-visible,.ceInspector textarea:focus-visible{outline:2px solid #a7edcd;outline-offset:2px}
  .ceInspector button.ceiDanger{color:#ffc4c4}
  .ceInspector .ceiFontCompare figure{margin:0;min-width:0}
  .ceInspector .ceiFontCompare canvas{width:100%;height:auto;background:#12171d;border:1px solid #535a65;border-radius:4px}
  .ceInspector .ceiEmpty{border:1px dashed var(--line,#434a59);border-radius:8px;padding:14px;margin:4px 0;font-size:12px;color:var(--muted,#aeb8cb);line-height:1.6}
  `;
  const kindLabel={video:tr('영상'),audio:tr('오디오'),image:tr('이미지'),text:tr('텍스트')};
  const round=(n,p=4)=>Number(n.toFixed(p));
  const num=(input,fallback)=>Number.isFinite(input)&&input!==null?input:fallback;
  const clamp=(n,a,b)=>Math.max(a,Math.min(n,b));

  const make=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!=null)e.textContent=text;return e;};
  function mount(root, actions){
    if(!root||typeof actions?.updateClip!=='function')throw new TypeError('Inspector mount needs a root and updateClip callback.');
    if(!document.getElementById('cutStudioInspectorStyles')){const style=make('style');style.id='cutStudioInspectorStyles';style.textContent=css;document.head.append(style);}
    root.classList.add('ceInspector');root.replaceChildren();
    const empty=make('p','ceiEmpty',tr('타임라인에서 클립을 선택하면 위치, 길이, 효과를 조절할 수 있어요.'));
    const pane=make('section'), head=make('header','ceiHead'), about=make('div');
    const name=make('h2','ceiName'),meta=make('p','ceiMeta'), badge=make('span','ceiBadge');
    about.append(name,meta);head.append(about,badge);pane.append(head);root.append(empty,pane);
    const all=new Map();
    let project=null,clip=null,asset=null,track=null,signature='',stagedFont=null;
    function group(title){
      const section=make('section','ceiSection');section.append(make('h3','',title));const grid=make('div','ceiGrid');section.append(grid);pane.append(section);return {section,grid};
    }
    function field(grid,label,key,opt={}){
      const wrapper=make('label','ceiField'+(opt.wide?' ceiSpan':''));wrapper.append(make('span','',label));
      const input=make(opt.options?'select':opt.type==='textarea'?'textarea':'input');input.dataset.clipField=key;input.autocomplete='off';
      if(opt.options){for(const [key,label] of opt.options){const item=make('option',null,tr(label));item.value=key;input.append(item);}}
      else if(opt.type==='textarea'){input.rows=3;input.maxLength=240;input.placeholder=tr('화면에 표시할 문구');}
      else {input.type=opt.type||'number';if(opt.bounds){input.min=String(opt.bounds[0]);input.max=String(opt.bounds[1]);}if(opt.step!=null)input.step=String(opt.step);}
      wrapper.append(input);grid.append(wrapper);all.set(key,{wrapper,input,opt});
      input.addEventListener('change',()=>commit(key,input));
      input.addEventListener('keydown',e=>{
        if(e.key==='Enter'&&e.target.tagName==='INPUT'&&e.target.type==='number'){e.preventDefault();e.target.blur();}
        if(e.key==='Escape'){e.preventDefault();if(key==='fontFamily'&&stagedFont){stagedFont=null;refreshFontPreview();}e.target.value=display(key,opt);e.target.blur();}
      });
      if(opt.type==='color'&&key==='color')window.CutStudioASE?.bind(input,wrapper);
      return wrapper;
    }
    const timing=group(tr('타임라인'));
    field(timing.grid,tr('시작 (초)'),'start',{bounds:[0,86400],step:.001,def:0});
    field(timing.grid,tr('길이 (초)'),'duration',{bounds:[.001,86400],step:.001,def:1});
    field(timing.grid,tr('소스 시작 (초)'),'sourceIn',{bounds:[0,86400],step:.001,def:0});
    const transform=group(tr('화면 변형'));
    field(transform.grid,tr('X 위치 (%)'),'x',{bounds:[0,100],step:1,def:.5,factor:100});
    field(transform.grid,tr('Y 위치 (%)'),'y',{bounds:[0,100],step:1,def:.5,factor:100});
    field(transform.grid,tr('크기 (%)'),'scale',{bounds:[5,400],step:1,def:1,factor:100});
    field(transform.grid,tr('회전 (°)'),'rotation',{bounds:[-180,180],step:1,def:0});
    field(transform.grid,tr('불투명도 (%)'),'opacity',{bounds:[0,100],step:1,def:1,factor:100});
    field(transform.grid,tr('혼합 모드'),'blendMode',{def:'normal',options:[['normal','보통'],['multiply','곱하기'],['screen','스크린'],['overlay','오버레이']]});
    const motion=group(tr('위치 애니메이션'));
    const toggleLabel=make('label','ceiSwitch ceiSpan'), toggle=make('input');
    toggle.type='checkbox';toggle.dataset.clipField='positionMotion';toggleLabel.append(toggle,document.createTextNode(tr('종료 위치 사용')));motion.grid.append(toggleLabel);
    field(motion.grid,tr('끝 X 위치 (%)'),'endX',{bounds:[0,100],step:1,def:.5,factor:100});
    field(motion.grid,tr('끝 Y 위치 (%)'),'endY',{bounds:[0,100],step:1,def:.5,factor:100});
    motion.section.append(make('p','ceiHint',tr('시작 위치에서 종료 위치까지 직선으로 이동해요.')));
    const tone=group(tr('이미지 보정'));
    field(tone.grid,tr('밝기 (%)'),'brightness',{bounds:[-50,50],step:1,def:0,factor:100});
    for(const [key,label] of [['contrast','대비 (%)'],['saturation','채도 (%)']])
      field(tone.grid,tr(label),key,{bounds:[key==='contrast'?50:0,key==='contrast'?150:200],step:1,def:1,factor:100});
    const lutPick=make('input');lutPick.type='file';lutPick.accept='.cube';lutPick.hidden=true;lutPick.id='clip-lut-file';
    const lutLabel=make('p','ceiHint ceiSpan');
    const lutImport=make('button',null,tr('3D LUT 가져오기')),lutClear=make('button',null,tr('LUT 제거'));
    const lutBrowse=make('button','ceiSpan',tr('LUT 라이브러리'));lutBrowse.id='browse-clip-lut';lutBrowse.type='button';
    lutBrowse.setAttribute('aria-haspopup','dialog');
    lutBrowse.addEventListener('click',()=>{if(clip)actions.openLutLibrary?.(clip.id);});
    lutImport.type=lutClear.type='button';tone.grid.append(lutImport,lutClear,lutBrowse,lutLabel,lutPick);
    lutImport.addEventListener('click',()=>lutPick.click());
    lutPick.addEventListener('change',()=>{const f=lutPick.files?.[0];if(f&&clip)actions.importLut?.(clip.id,f);lutPick.value='';});
    lutClear.addEventListener('click',()=>{if(clip)actions.updateClip(clip.id,{lutId:null,lutName:null});});
    const crop=group(tr('가장자리 자르기'));
    for(const [key,label] of [['cropLeft','왼쪽 (%)'],['cropRight','오른쪽 (%)'],['cropTop','위쪽 (%)'],['cropBottom','아래쪽 (%)']])
      field(crop.grid,tr(label),key,{bounds:[0,45],step:1,def:0,factor:100});
    const mask=group(tr('레이어 마스크'));
    field(mask.grid,tr('마스크 모양'),'maskShape',{wide:true,def:'none',options:[['none','없음'],['rectangle','사각형'],['ellipse','타원'],['polygon','다각형']]});
    for(const [key,label,d] of [['maskX','중심 X (%)',.5],['maskY','중심 Y (%)',.5],['maskWidth','폭 (%)',.7],['maskHeight','높이 (%)',.7]])
      field(mask.grid,tr(label),key,{bounds:[key==='maskWidth'||key==='maskHeight'?5:0,100],step:1,def:d,factor:100});
    field(mask.grid,tr('페더 (px)'),'maskFeather',{bounds:[0,120],step:1,def:0});
    const invertWrapper=make('label','ceiSwitch ceiSpan'), maskInvert=make('input');
    maskInvert.type='checkbox';maskInvert.dataset.clipField='maskInvert';
    invertWrapper.append(maskInvert,document.createTextNode(tr('마스크 반전')));mask.grid.append(invertWrapper);
    maskInvert.addEventListener('change',()=>{if(clip)actions.updateClip(clip.id,{maskInvert:maskInvert.checked});});
    const featherHint=make('p','ceiHint ceiSpan',tr('페더 픽셀은 애니메이션 배율 적용 전 클립을 기준으로 합니다.'));
    mask.grid.append(featherHint);
    const poly=make('button',null,tr('다각형 점 편집'));poly.type='button';poly.className='ceiSpan';
    poly.addEventListener('click',()=>{if(clip)actions.openPolygon?.(clip.id);});mask.grid.append(poly);
    const trackMask=make('button',null,tr('마스크 추적')), clearTrack=make('button',null,tr('추적 끄기'));
    const similarityTrack=make('button',null,tr('회전·크기 추적'));similarityTrack.dataset.maskSimilarity='track';
    similarityTrack.addEventListener('click',()=>{if(clip)actions.trackMask?.(clip.id,'similarity');});
    for(const b of [trackMask,similarityTrack,clearTrack]){b.type='button';b.className='ceiSpan';mask.grid.append(b);}
    trackMask.dataset.maskTranslation='track';
    trackMask.addEventListener('click',()=>{if(clip)actions.trackMask?.(clip.id);});
    clearTrack.addEventListener('click',()=>{if(clip)actions.updateClip(clip.id,{maskKeys:null,maskSimilarity:null});});
    const fade=group(tr('화면 페이드'));
    for(const [key,label] of [['fadeIn','페이드 인 (초)'],['fadeOut','페이드 아웃 (초)']])
      field(fade.grid,tr(label),key,{bounds:[0,900],step:.01,def:0});
    const typ=group(tr('텍스트'));
    field(typ.grid,tr('문구'),'text',{type:'textarea',wide:true,def:''});
    field(typ.grid,tr('제목 글꼴'),'fontFamily',{wide:true,def:'Apple SD Gothic Neo',options:(actions.titleFonts??[]).map(f=>[f,f])});
    const fontWarning=make('p','ceiHint ceiSpan',tr('임시 대체 글꼴로 미리 보고 있어요. 글꼴을 고르면 줄 너비가 달라질 수 있어요.'));
    fontWarning.setAttribute('role','status');typ.grid.append(fontWarning);
    const comparison=make('div','ceiFontCompare ceiGrid ceiSpan');
    const proof=make('p','ceiHint ceiSpan',tr('임시 대체 글꼴과 후보 글꼴의 제목 크기를 비교합니다. 원래 글꼴은 이 환경에서 측정할 수 없어요.'));
    const faces=[0,1].map(()=>{
      const figure=make('figure'), canvas=make('canvas'), caption=make('figcaption','ceiHint');
      canvas.width=240;canvas.height=86;canvas.setAttribute('aria-hidden','true');figure.append(canvas,caption);
      comparison.append(figure);return {canvas,caption};
    });
    const delta=make('p','ceiHint ceiSpan');delta.dataset.fontBounds='';delta.setAttribute('role','status');
    const applyFont=make('button',null,tr('이 제목에 글꼴 적용'));
    const cancelFont=make('button',null,tr('선택 취소'));
    applyFont.type=cancelFont.type='button';applyFont.dataset.fontApply='';cancelFont.dataset.fontCancel='';
    comparison.prepend(proof);comparison.append(delta,applyFont,cancelFont);
    comparison.hidden=true;typ.grid.append(comparison);
    function refreshFontPreview(){
      comparison.hidden=!stagedFont;
      if(!stagedFont||!clip)return;
      const families=[actions.titleFonts[0],stagedFont], bounds=[];
      const px=Math.max(9,Math.round(clip.fontSize*clip.scale));
      const lines=clip.text.replaceAll('\t','    ').split('\n',16), spacing=clip.lineSpacing??8;
      const align=['left','center','right'].includes(clip.textAlign)?clip.textAlign:'center';
      const plans=faces.map(({canvas,caption},i)=>{
        const ctx=canvas.getContext('2d'), family=families[i];
        caption.textContent=tr(i?'후보 글꼴: {0}':'임시 글꼴: {0}',family);
        ctx.font=family?`${px}px "${family}"`:`${px}px sans-serif`;
        ctx.textAlign=align;ctx.textBaseline='alphabetic';
        const rows=lines.map((line,row)=>[line,px*.32+(row-(lines.length-1)/2)*(px+spacing)]);
        let left=Infinity,right=-Infinity,top=Infinity,bottom=-Infinity;
        for(const [line,y] of rows){
          if(!line.trim())continue;
          const m=ctx.measureText(line);
          left=Math.min(left,-m.actualBoundingBoxLeft);right=Math.max(right,m.actualBoundingBoxRight);
          top=Math.min(top,y-m.actualBoundingBoxAscent);bottom=Math.max(bottom,y+m.actualBoundingBoxDescent);
        }
        if(!Number.isFinite(left))left=right=top=bottom=0;
        bounds.push([Math.ceil(right-left),Math.ceil(bottom-top)]);
        return {ctx,canvas,left,right,top,bottom,rows};
      });
      // Use one shared scale and coordinate system so wider titles really appear wider.
      const minX=Math.min(...plans.map(q=>q.left)),maxX=Math.max(...plans.map(q=>q.right));
      const minY=Math.min(...plans.map(q=>q.top)),maxY=Math.max(...plans.map(q=>q.bottom));
      const fit=Math.min(1,224/Math.max(1,maxX-minX),70/Math.max(1,maxY-minY));
      for(const {ctx,canvas,rows} of plans){
        ctx.clearRect(0,0,canvas.width,canvas.height);
        ctx.save();ctx.translate(120-fit*(minX+maxX)/2,43-fit*(minY+maxY)/2);ctx.scale(fit,fit);ctx.fillStyle='#fff';
        for(const [line,y] of rows)ctx.fillText(line,0,y);
        ctx.restore();
      }
      const [a,b]=bounds, signed=n=>(n>0?'+':'')+n;
      delta.textContent=tr('제목 범위 {0} × {1} px → {2} × {3} px (변화 {4} × {5} px)',...a,...b,signed(b[0]-a[0]),signed(b[1]-a[1]));
    }
    applyFont.addEventListener('click',()=>{
      if(clip?.kind!=='text'||!stagedFont||!actions.titleFonts.includes(stagedFont)||track?.locked)return;
      actions.updateClip(clip.id,{fontFamily:stagedFont});
    });
    cancelFont.addEventListener('click',()=>{
      stagedFont=null;all.get('fontFamily').input.value=display('fontFamily',all.get('fontFamily').opt);
      refreshFontPreview();
    });
    field(typ.grid,tr('제목 정렬'),'textAlign',{def:'center',options:[['left','왼쪽 정렬'],['center','가운데 정렬'],['right','오른쪽 정렬']]});
    field(typ.grid,tr('줄 간격 (px)'),'lineSpacing',{bounds:[0,120],step:1,def:8});
    typ.grid.append(make('p','ceiHint ceiSpan',tr('X 위치는 정렬 기준점이에요. 문구는 최대 16줄이에요.')));
    field(typ.grid,tr('글자 크기 (px)'),'fontSize',{bounds:[16,240],step:1,def:64});
    field(typ.grid,tr('글자색'),'color',{type:'color',def:'#ffffff'});
    const audio=group(tr('오디오'));
    const audioFx=window.CutStudioAudioFX?.mount(audio.section,actions.updateClip);
    field(audio.grid,tr('볼륨 (%)'),'volume',{bounds:[0,200],step:1,def:1,factor:100});
    for(const [key,label] of [['audioFadeIn','페이드 인 (초)'],['audioFadeOut','페이드 아웃 (초)']])
      field(audio.grid,tr(label),key,{bounds:[0,900],step:.01,def:0});
    const commands=group(tr('클립 관리'));
    const buttons=make('div','ceiActions ceiSpan');commands.grid.append(buttons);
    const duplicate=make('button',null,tr('클립 복제')), remove=make('button','ceiDanger',tr('클립 삭제'));
    for(const b of [duplicate,remove])b.type='button';
    const ripple=make('button',null,tr('리플 삭제'));ripple.type='button';
    ripple.hidden=typeof actions.rippleDelete!=='function';
    ripple.addEventListener('click',()=>{if(clip)actions.rippleDelete(clip.id);});
    const dissolve=make('button',null,tr('겹친 클립 디졸브'));dissolve.type='button';
    dissolve.addEventListener('click',()=>{if(clip)actions.dissolveOverlap?.(clip.id);});
    buttons.append(duplicate,remove,ripple,dissolve);
    duplicate.hidden=typeof actions.duplicateClip!=='function';remove.hidden=typeof actions.removeClip!=='function';
    commands.section.hidden=duplicate.hidden&&remove.hidden;
    duplicate.addEventListener('click',()=>{if(clip)actions.duplicateClip?.(clip.id);});
    remove.addEventListener('click',()=>{if(clip)actions.removeClip?.(clip.id);});
    toggle.addEventListener('change',()=>{
      if(!clip)return;
      actions.updateClip(clip.id,toggle.checked
        ? {endX:num(clip.x,.5),endY:num(clip.y,.5)}
        : {endX:null,endY:null});
    });
    function display(key,opt){
      const v=clip?.[key]??((key==='endX'||key==='endY')?(clip?.[key.slice(-1).toLowerCase()]??opt.def):opt.def);
      return typeof v==='number'?String(round(v*(opt.factor||1),opt.factor?2:3)):v;
    }
    function commit(key,input){
      if(!clip)return;
      const opt=all.get(key).opt;
      let value;
      if(opt.options){value=input.value;if(!opt.options.some(([k])=>k===value))return; if(key==='maskShape'&&value==='polygon'&&!clip.maskPath?.length){actions.openPolygon?.(clip.id);input.value=display(key,opt);return;}}
      else if(opt.type==='textarea')value=input.value.slice(0,240);
      else if(opt.type==='color')value=/^#[0-9a-f]{6}$/i.test(input.value)?input.value:opt.def;
      else {
        const n=Number(input.value), [min,max]=opt.bounds;
        if(input.value.trim()===''||!Number.isFinite(n)){input.value=display(key,opt);return;}
        value=round(clamp(n,min,max)/(opt.factor||1));
        if(['start','duration','sourceIn'].includes(key)){
          const fps=Number(project.fps)||30, one=1/fps;
          value=round(Math.round(value*fps)/fps,6);
          if(key==='duration')value=Math.max(1/fps,value);
          if(['video','audio'].includes(clip.kind)&&asset?.duration>0){
            if(key==='duration')value=Math.min(value,Math.max(one,asset.duration-num(clip.sourceIn,0)));
            if(key==='sourceIn')value=Math.min(value,Math.max(0,asset.duration-num(clip.duration,one)));
          }
        }
      }
      if(key==='fontFamily'&&!actions.titleFonts.includes(clip.fontFamily??opt.def)){
        stagedFont=value;refreshFontPreview();return;
      }
      if (/^(audio)?fade(in|out)$/i.test(key)) value=Math.min(value,clip.duration/2);
      if(clip[key]===value)return;
      actions.updateClip(clip.id,{[key]:value});
      input.value=display(key,opt);
    }
    function render(doc,id){
      project=doc;clip=doc?.clips?.find(c=>c.id===id)??null;
      asset=doc?.assets?.find(a=>a.id===clip?.assetId);track=doc?.tracks?.find(t=>t.id===clip?.trackId);
      empty.hidden=!!clip;pane.hidden=!clip;if(!clip){signature='';stagedFont=null;return;}
      const sig=clip.id+':'+clip.kind;
      const changed=signature!==sig;signature=sig;if(changed)stagedFont=null;
      name.textContent=clip.kind==='text'?(clip.text||tr('텍스트')).split('\n')[0].slice(0,58):(asset?.name||tr('미디어 클립'));
      meta.textContent=[track?.name,asset?.width&&asset?.height?asset.width+' × '+asset.height:null].filter(Boolean).join(' · ');
      badge.textContent=kindLabel[clip.kind]||tr('클립');
      const visual=clip.kind!=='audio', media=clip.kind==='audio'||clip.kind==='video';
      const animated=Number.isFinite(clip.endX)&&Number.isFinite(clip.endY);
      all.get('sourceIn').wrapper.hidden=!media;
      all.get('blendMode').wrapper.hidden=clip.kind!=='image';
      transform.section.hidden=!visual;motion.section.hidden=!visual;
      crop.section.hidden=!['video','image'].includes(clip.kind);
      mask.section.hidden=!['video','image'].includes(clip.kind);
      for(const k of ['maskX','maskY','maskWidth','maskHeight'])
        all.get(k).wrapper.hidden=!['ellipse','rectangle'].includes(clip.maskShape);
      all.get('maskFeather').wrapper.hidden=invertWrapper.hidden=featherHint.hidden=!['ellipse','rectangle','polygon'].includes(clip.maskShape);
      maskInvert.checked=clip.maskInvert===true;
      dissolve.hidden=!visual||typeof actions.dissolveOverlap!=='function';
      trackMask.hidden=clip.kind!=='video'||Boolean(clip.maskCompound)||!(['ellipse','rectangle'].includes(clip.maskShape)||clip.maskShape==='polygon'&&clip.maskPath?.length>=3);
      similarityTrack.hidden=trackMask.hidden||clip.maskShape==='polygon';
      clearTrack.hidden=clip.kind!=='video'||!clip.maskKeys?.length;
      fade.section.hidden=!visual;
      tone.section.hidden=clip.kind!=='video'&&clip.kind!=='image';
      lutClear.disabled=!clip.lutId;lutLabel.textContent=clip.lutName||'';
      typ.section.hidden=clip.kind!=='text';
      const fontInput=all.get('fontFamily').input;
      const requested=clip.fontFamily??'Apple SD Gothic Neo';
      const unavailable=clip.kind==='text'&&!actions.titleFonts?.includes(requested);
      fontWarning.hidden=!unavailable;
      if(!unavailable)stagedFont=null;
      applyFont.disabled=track?.locked===true;
      refreshFontPreview();
      fontInput.querySelector('[data-missing-font]')?.remove();
      if(unavailable){
        const placeholder=make('option',null,tr('누락 글꼴: {0}',requested));
        placeholder.value=requested;placeholder.disabled=true;placeholder.dataset.missingFont='true';
        fontInput.prepend(placeholder);
      }
      audio.section.hidden=clip.kind!=='audio'&&!(clip.kind==='video'&&asset?.hasAudio&&!clip.audioDetached);
      audioFx?.render(clip,audio.section.hidden);
      toggle.checked=animated;all.get('endX').wrapper.hidden=!animated;all.get('endY').wrapper.hidden=!animated;
      for(const [key,{input,opt}] of all)if(changed||document.activeElement!==input)input.value=key==='fontFamily'&&stagedFont?stagedFont:display(key,opt);
    }
    render(null,null);
    return {render};
  }
  window.CutStudioInspector=Object.freeze({mount});
})();
