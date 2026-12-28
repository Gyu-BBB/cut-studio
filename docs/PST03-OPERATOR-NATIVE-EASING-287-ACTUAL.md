# PST-03 authored native opacity easing — actual pure contract witness

Status: passed. The bounded macOS Node witness used held candidate
`82bd83a12bca0e4139125dba0d5a24275edf388b` on product source
`d1f9142b0f7df2f6883c8652e2f44d615449125f`.
Execution receipt d74da1: one fixed suite, exit 0, child exit 0,
namedChecksPassed true, guardEvidence null. Owned process group,
temporary marker and temporary directory cleanup were verified.

The synthetic fixture checks five explicitly selected native interpolation
modes (linear, easeIn, easeOut, smooth, hold) for two segments against
independent quarter-position samples and exact endpoints. It verifies
normalized keys, serialized native preset SHA-256 and source SHA-256,
unchanged inputs and refusal of invalid modes, missing approval and
unverified proof. Static UI checks cover a blank initial choice, localized
mode labels, selection-change invalidation, exact mode in confirmation,
stale selection checks and the full-preset replacement warning.

The source is a read-only reference; this authors native curves rather than
translating Adobe timing, values or interpolation. The bounded run did not
boot the actual editor, use a browser, read media, invoke FFmpeg, render,
save/reopen a native project, verify MCP or run full regression. Native
rendering and Adobe host validation remain outstanding. PST-03 remains
partial (50% milestone estimate unchanged); this is not full compatibility
or original preset acceptance. Combined integration awaits verification.
