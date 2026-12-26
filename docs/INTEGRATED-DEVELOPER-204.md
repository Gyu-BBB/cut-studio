# Separate integrated developer candidate (not release)

This source-only branch is based on the exact proposed 0.192 preview
`850c914b9ff80a0d18f34d5724a34fd6c1508f84`, not a newer published main or app
installation. VERSION remains 0.192.0 as development baseline only. Do not
publish a stable release, reuse the previous exact targeted CI receipt for
these changed product files, auto-deploy to the user's Mac or interpret the
existing `.192` changelog as the candidate's new regression result. The
preview approval/publication is separate. Existing exact `.192` targeted
QA pins are intentionally historical, not rewritten to claim new coverage.

## Incorporated scoped implementations

| Implementation | Reviewed source attribution | Integration commit(s) |
|---|---|---|
| Smart PSD binary alpha + correct tagged/linked alignment | 6e2be4e, 9cec818, 9b5a137 | 5512685, d14bc0e, d79ef58, 8a4acda |
| Explicit bottom-first asset pair wire/import/export + owner descriptor safety | 84c4694, b1ff71a, 8965ca2 (same product at 9d93a2c) | aca0580, f5bc9d3, 2d30767 |
| External/native PSD pair evidence and bilingual media-only controls | 21f86b7, abfbbb0, 8e3b121 | cc5d856, a59eff8 |
| Declared PSD editable title copy + independent pure tests and actual source-branch evidence | 3c266d7, 53754b5, f435c203 | 7ad7242, 74161f3, 300b6ef |
| Native two-source audio-only AAF | a452d05 | 02e1dc5 |
| Coalesced pen input, same brush schema | b1e50a5 | 226f38f |
| Explicit opt-in multipatch tracker + terminal coverage/work bound | f8e7de4, 6a02567 | 5857034, 7331997 |
| Offline route capability listing and float stems versus WAV distinction | dd13f4b, b3b25649 | 0efe5f3, 89eb12e |
| Exact latest public spec203 evidence only | ec5a1a9 | 7caaa8a |

The binary-alpha pure tests depend on the exact earlier guard/fixture helper
functions (`9cec818` and `9b5a137`); these two required helper files were
adopted at 8a4acda after initial pure test collection refused a missing
`BINARY_CASES` attribute. These helpers are not an authorization to execute
actual HTTP. No new external SDK CI workflows, native pair bootstrap,
Gorilla or count factorial data harness, pending PSD MCP candidate c25da66,
or other unverified source branch product changes are imported. No new MCP
route or static capability support grant. The styled evidence document alone
conflicted because its original held actual QA instructions were deliberately
not adopted; preserved existing doc and appended exact accepted-witness
section only. All product merges were automatic; reviewed combined diffs to
retain legacy routes and original adjacent functionality.

## Targeted pure verification on this integration

- 50 Python tests, 4.140 seconds, all passed: binary smart PSD/alignments,
  exact smart legacy, bottom-first asset pair, declared styled title,
  two-source audio-only AAF synthetic graph, brush v1 document, mocked
  toolchain capability matrix, opt-in synthetic multipatch.
- Five pure Node script suites passed: styled title report, bottom-first
  pair KR/EN controls/mock transport, AAF timing CSV (including two-original),
  brush coalesced events/mock alpha/JSON replay and 4 pen diagnostic pure
  tests. Eight changed JavaScript files passed `node --check`.
- Static exact Git object comparison confirmed 17 non-overlapping product
  files byte-identical to their originating feature source at the named
  commits. Combined server/editor/PSD report/PSD layers diffs inspected;
  existing UI asset list and legacy route branches retained. VERSION,
  `cutstudio_mcp.py` and existing `.github` workflows unchanged.
- Exact latest spec workbook SHA256
  `5d7bae152401f5e26157645392a44d626cad2ca680ba2b82368a836ad891f43c`,
  same blob as ec5a1a9, with prior evidence and status unchanged:
  173/188 complete, 12 reverify, 3 unimplemented, MCP 186 partial /2 unlinked.

These are not full integration regression, actual browser/media/render,
real hardware, host SDK interoperability, real camera, full offline clean
installation or actual MCP acceptance on this combined source. Previously
actual verified feature-branch receipts are evidence at those exact source
commits only. The complete release regression and further independent peer
review remain required. No public release/tag/main update or user install.
