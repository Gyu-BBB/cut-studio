# Held actual official MCP stdio SDK acceptance (CI only)

The existing historical local SDK test records are not proof of the current
checkout's active SDK. On a fresh disposable standard GitHub macOS ARM64
runner, use the official MCP 2.4.0 SDK and its fixed 28-distribution closure.
Lock hashes are from the exact official PyPI version JSON wheel entries:
24 platform-independent py3 wheels, three CPython 3.13 macOS arm64 wheels
and one cp311-abi3 macOS arm64 wheel, total 8,988,857 bytes; metadata only was
read during preparation. No wheel has been downloaded or executed here.
The workflow refuses a different Python ABI or hash, source distribution,
missing dependency or dependency incompatibility. Only the initial PyPI
download phase is online; pip installation, dependency check and real SDK
tests are each in network-denied seatbelt processes with scrubbed env and
private temporary HOME/TMPDIR. No listener required; the test runner checks
loopback bind denial and refuses skipped tests. If host policy interrupts
SDK or child startup, no fallback. No user device, media or secrets.
The workflow is restricted to the exact branch, no merges or deployment,
no artifact upload, no binary redistribution. Checkout action pinned.
Four actual test methods use only synthetic files: SDK initialize/catalog,
reads/guides/revision/split plans, path/redaction refusals and exact scoped
approved split copy preserving original and unrelated project, one-shot
approval and native project revision. No render/undo or all 186 feature
coverage; not evidence until the CI run passes. No release change.

## Observed CI run (2026-12-26)

GitHub Actions [run 51903330049](https://github.com/Gyu-BBB/cut-studio/actions/runs/51903330049)
job 160471657227 executed commit
`d68a1d41b301f9e75d2e5d1f04a0b19c9c2953f3` successfully. The exact cached
CPython 3.13.17 ARM64 interpreter was selected. The 28 hash-pinned wheels
were provisioned, then installed offline; pip check reported no broken
requirements. SDK 2.4.0 initialized with protocol 2025-11-25. Four actual
stdio tests passed in 7.747 seconds, zero skipped:

- Initialize, exact tool catalog, saved-project list/read, revision and
  path/invalid-input/lock refusals and redaction.
- Revision-pinned saved markers and export range projection, redacted.
- Split batch preview exact geometry at 24/30/60 fps; atomic rejection,
  no partial plan or file mutation.
- Default read-only versus exact operator-approved split copy: saved
  new project/revision, one-shot approval, original and unrelated project
  unchanged, wrong/stale approvals refused.

The harness reported `renderTested=false` and `allFeatureCoverage=false`.
This supplements earlier historical SDK proof with a current, fresh
runner test of this narrow stdio surface only. No user Mac SDK installation,
actual user project, model connection, general render, undo, native plug-in
host or Adobe acceptance is established.

## Proposed specification evidence update (no status promotion)

The v0.191.0 workbook's **기능 명세** sheet has these exact rows and MCP
cells. Preserve all existing cell text, status, count and scope; append only
the observed evidence below through the existing release workbook workflow.

| ID / MCP cell | Evidence to append (Korean) |
| --- | --- |
| PRJ-01 / L13 | GitHub macOS ARM64 CI 51903330049, 공식 SDK 2.4.0 실제 stdio 저장본 목록·조회·리비전 및 승인 새 사본 4개 시험 중 해당 검증 통과; 원본·별개 프로젝트 불변. UI 재열기 및 빈 프로젝트 생성 재검증 아님. |
| CUT-05 / L31 | 동일 CI 실제 stdio 단일 승인 분할 및 24/30/60fps 다중 분할 미리보기 기하·원자적 거절 통과; 원본 불변, 일반 분할 적용 확대 아님. |
| CUT-12 / L38 | 동일 CI 저장된 트랙 잠금 조회/잠긴 컷 분할 거절 확인; 잠금 변경·이름 변경·순서 변경 동작 재검증 아님. |
| CUT-14 / L40 | 동일 CI 저장 마커 위치·In/Out 조회, 리비전 오류 및 민감값 제외 확인; 마커/구간 편집 재검증 아님. |

QA-04 (row 193) may additionally record this run as *SDK component only*
offline install + stdio proof on a fresh hosted environment, not as the
required three-project, dependency-free offline application/install
acceptance. The 173/188 overall complete and 186 partial/2 unlinked MCP
counts are unchanged. No other row is promoted by catalog discovery alone.
No workbook byte modification is included in this commit.
