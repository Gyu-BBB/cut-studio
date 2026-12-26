# Isolated PSD source-stack hidden-layer visibility integration

Base `b76b3cd66eb80ade545643f9b8e34308b1dec3df`. Exact reviewed
`46f36bc6df446a5c2bdf98101df463cc049314cf` applied without conflict as
`d29ff201c3eda98cc1f74b614d7c23c3a434f7af`. All seven final feature
code, tests, document and shared server/stack UI blobs match the approved
source. Existing all-visible/opacity/pair/PSB paths and previous import
publisher remain unchanged. This is the distinct explicit hidden upper
layer profile, preserving original source bytes, independent opacity and
visibility flags under the canonical limited source stack. Import/export
are exact reviewed bounded profile only, no timeline/canvas change or
arbitrary PSD/Photoshop compatibility claim.

Integration-only older static scope pin for static/psd_bottom_first_stack.js
updated to exact final SHA256
`c7d3e779edf436da3cf18bc79a5f402a5b8b5970d131e7bafe6bf0186b4784f1`.
Old pin matched `07d47d7` and only intervening file changes were reviewed
explicit import `aec283d` and this exact visibility profile `d29ff20`.
Other static pins and scope assertions remain unchanged.

Focused pure checks: 29 Python tests (0.345s) for visibility, existing
pair/stack/opacity/import and old integration scope; process creation and
socket bind/connect denied. Five Node mocked UI tests (56.019ms) include
hidden profile select/restoration and stale/malformed refusal, existing
all-visible and pair behavior. All 34 passed, zero skips. No actual HTTP,
browser, SDK/Photoshop host, renderer/forced composite, MCP or full QA
run. Exact spec219 SHA256
`a51eb696e5b79516408e96414fcb3467c88203851c30484468111799083852db`
and prior original-source AAF receipt blob
`8fff8c1bc41c5f95325e70e6f33d43bef1cf8364` retained. No version/main,
deployment, release or push.
