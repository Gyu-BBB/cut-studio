# KDL-GFX-03 plain caption import — actual pure contract witness

Status: passed. The bounded macOS Node witness used held candidate
`ed7af57544e565b874730d72e636c9bec865bdf1` on product source
`7c176c8902db9515beb79b171bbf0b9c0a77d888`.
Execution receipt a43f9e: one fixed suite, exit 0, child exit 0,
namedChecksPassed true, guardEvidence null. Owned process group,
temporary marker and temporary directory cleanup were verified.

The synthetic VTT/SBV fixture checks multilingual, multiline plain
text with BOM and CRLF input; independent start/duration expectations
at 24/25/30/50/60 fps; strict SRT encode/parse roundtrip; and
refusals for unsupported metadata, styling, entities, control
characters, excessive duration/size/cue count/line limits, invalid
frame rate, collapsed intervals and overlap. Static UI checks cover
a separate localized KR/EN import action, fatal UTF-8 decoding,
byte-count check, stale-file/project checks, existing insertion routing
and unchanged SRT picker. These UI checks are source assertions only.

The run did not boot the actual editor, use a browser, read media,
invoke FFmpeg, render, save/reopen a native project, verify MCP,
or run full regression. Actual insertion, browser undo/persistence,
output and full QA remain unverified. ASS, styled caption parity and
VTT/SBV export are not implemented by this change. This is scoped
Kdenlive supplemental evidence; no original-core completion promotion.
Combined integration awaits verification.
