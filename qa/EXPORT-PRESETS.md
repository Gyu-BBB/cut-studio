# OUT-09 · 컷 스튜디오 내보내기 프리셋

내보내기 버튼 옆 화살표 → 내보내기 프리셋에서 지원 영상 형식·인코더·해상도·FPS·비트레이트·음량 설정을 이름 붙여 저장하거나 컷 스튜디오 JSON 파일로 받을 수 있습니다. 불러오기는 설정 창에만 미리 반영하며 **적용**을 눌러야 사용됩니다. 프로젝트의 크기·FPS·편집 내용과는 별도입니다.

형식은 H.264 MP4, HEVC MP4, ProRes 422 MOV, ProRes 4444 Alpha MOV이며, 옵션은 형식별 지원 범위로 제한됩니다. v1 JSON은 형식과 인코더만 저장하며 다시 불러오면 생략된 비트레이트·음량·독립 해상도/FPS는 기본으로 돌아갑니다. v2부터 지원 비트레이트 및 LUFS/True Peak, v3부터 독립 FPS, v4부터 독립 해상도를 추가합니다. 알 수 없는 버전·필드나 지원하지 않는 조합은 적용하지 않고 경고합니다.

## Adobe .epr

[Adobe Media Encoder 공식 문서](https://helpx.adobe.com/kr/media-encoder/desktop/encoding-quick-start-and-basics/using-preset-browser.html)는 .epr을 XML로 저장한다고 명시합니다. 공식 공개 자료에서 필드별 XML 매핑과 검증 가능한 샘플은 확인하지 못했습니다. .epr은 파일 이름만 바꾸거나 내용을 추측해 적용하지 않으며, 현재는 명시적 미지원 경고로 차단합니다. Adobe에서의 가져오기·실행 및 왕복 호환은 검증되지 않았습니다.

## 검증

```sh
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_export_presets_browser.cjs
CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_export_presets_v4_browser.cjs
```

Mac Chrome에서 v4 프리셋 10종의 옵션 전체를 저장하고 새로고침 뒤 복원했습니다. v4 JSON 다운로드와 다시 열기, 레거시 v1의 생략값 초기화, 취소, 지원되지 않는 조합 6개와 .epr 거부를 확인했습니다. 가져온 세로 프리셋으로 720×1280/25fps H.264/AAC MP4 20프레임을 출력·전체 디코딩했고, 프로젝트 크기 1280×720/30fps는 유지됐습니다. 10종 모두를 렌더링하거나 Adobe에서 확인했다는 뜻은 아닙니다.

### Exact approved v4 preset via local MCP (OUT-09)

The operator privately stages a native v4 preset JSON (up to 8 KiB, mode 0600)
as `mcp-media-import/<approval-id>.json`. Start stdio with
`--approve-native-output-preset APPROVAL_ID PROJECT_ID ASSET_ID REVISION PRESET_SHA256 SOURCE_SHA256`.
The `render_approved_output_preset` tool takes only that opaque approval ID.
The native v4 subset is software MP4 H.264/AAC, 1280×720 at 30 fps (unchanged
size and rate), 500–8000 nominal video kbps and 96/128/192 nominal AAC kbps,
without loudness processing. The saved project must contain one plain
video clip from one approved short native H.264/AAC source with independently
verified 30 fps and 48 kHz AAC sample clocks, and an explicit
saved range from frame zero through the end of that clip, at most 30 frames.
Use the equivalent native **range export** for parity. Whole-project
exports, when requested through the distinct native action, may follow
different AAC filters and are not claimed as PCM-equivalent.

The project, preset and source are left unchanged. One private 0600 MP4
is published without overwrite. The receipt reports the opaque output ID,
verified dimensions/codec/frame count and requested, not measured, target
rates. No path, settings label or media returned; no preferences modified.
No .epr, other profiles, other native versions/options or Adobe host claim.

Focused Mac browser and official SDK proof:
`CUT_STUDIO_QA_LOOPBACK_ONLY=1 node qa/test_mcp_output_preset_browser.cjs`
with `CUT_STUDIO_MCP_QA_PYTHON` pointing to the official SDK environment.
