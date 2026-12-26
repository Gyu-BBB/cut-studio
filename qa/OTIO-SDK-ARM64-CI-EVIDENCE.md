# Actual official OTIO SDK nonzero-origin evidence (bounded)

On 2026-12-26, the separately submitted branch
`feature/otio-sdk-ci-200` exact proof commit
`ebe2536165b25585bdb6d1b9ec86f115488bbd34` completed successfully on the
disposable standard macOS ARM64 GitHub runner.

- Workflow run: <https://github.com/Gyu-BBB/cut-studio/actions/runs/51911344066>
- Job: <https://github.com/Gyu-BBB/cut-studio/actions/runs/51911344066/job/160497111698>
- The actual job log's closed JSON result, timestamp 06:48:19 UTC, was
  independently retrieved via the GitHub connector after the run.

Observed SDK version 0.18.1; official wheel exact lock and CI profile are in
the proof commit. The result declared both
`sdkAuthoredAndReadNativeRoundtripExact` and `sdkRewrittenReimportExact`
true: independent SDK object author/write/read, native preview/validate,
in-memory native JSON revalidation/export, SDK read/rewrite/read and native
reimport into a separate project identifier. Exact integer 25fps NDF origin
frame 91357; 3 cuts, 3 preceding gaps, 30 relative frames. Fixed source trim
intervals and timeline record positions checked by the source proof, with
source range ending at frame 100. Four unsupported metadata cases and one
sequence-end overflow were refused before media/validation callbacks.

Observed boundary flags in the same log: `syntheticProbeMetadataOnly=true`,
`actualRegistrationVerified=false`, `browserVerified=false`,
`diskProjectSaveReopenVerified=false`, `externalHostVerified=false`,
`fullFeatureComplete=false`, `liveProbeVerified=false`,
`mcpVerified=false`, `mediaOpened=false`, `nativeHttpVerified=false`,
`rendererVerified=false`. The actual SDK test exercises synthetic
source-reference/timing data and isolated mocked probe metadata, not real
media, editor host, actual timeline project disk I/O, or Kdenlive/Adobe/Avid
interoperation. This closes the newer bounded NDF SDK data-path gap only.
No change to product code or reason for a standalone application version.

## Specification merge recommendation (held)

Read-only checked eventual .192 pending workbook SHA256
`d57613d6281faaf4de97a8d8c3b436a7f36b4b2aab4e76f0e3170b0fc3fe1792` at
integration commit `3151727b0906acb81852a021fdc1cfdd0c870b4a`. There is no
separate OTIO feature ID among XCH rows in this workbook; OTIO interoperability
evidence is tracked at sheet2 row194 `QA-05` (이관 승인과 예외 처리).
F194 remains `재검증 필요`: overarching stated acceptance requires user
projects and real target host migration; this SDK test is not that. Preserve
H194/I194 requirements, L194 MCP status, and existing row history. Do not
change summary counts, sheet5 row48 QA-05 status or sheet6 row13 G7 gate.
Append narrowly scoped evidence to these cells on the eventual merge baseline,
not by replacing or relabeling historical host results:

- G194 append: "외부 GitHub macOS ARM64 CI의 공식 OpenTimelineIO 0.18.1로
  비영점 NDF SDK 객체 작성·읽기·재직렬화 및 native 데이터 왕복 검증."
- J194 append: "실제 SDK CI run 51911344066/job 160497111698 성공:
  25fps NDF 시작 91,357, 3컷·3갭·상대30프레임, 원본 범위 및 재가져오기
  정확; 미지원 metadata 4건 및 종료 시계 초과 1건 미디어 조회 전 거부.
  synthetic probe metadata만 사용."
- K194 append explicit scope clarification: "위 기존 '새 SDK 미검증'
  기록은 해당 버전 당시 기준. 이번 신규 공식 OTIO SDK 비영점
  데이터 왕복에 한해 검증 완료; 실제 사용자 프로젝트·Adobe/Avid/Kdenlive
  host·live media/probe·native HTTP·디스크 저장/재열기·브라우저·MCP·렌더
  왕복은 미검증, QA-05 재검증 필요 유지."

No independent OTIO-related XCH status change. In particular XCH-03/04/12/15
external host or direct Premiere/AAF I/O criteria are unaffected; XCH-01/02/
13/14 already completed for their own formats and are not OTIO rows.
No workbook modification, upload, Library replacement, or push performed
by this evidence-only commit. Cherry-pick only the evidence document as
appropriate into the next integrated release (do not push the proof branch
again just to publish this note, which could trigger a new CI run).
