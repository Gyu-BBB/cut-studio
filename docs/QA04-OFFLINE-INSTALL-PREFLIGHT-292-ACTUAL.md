# QA04 combined offline preassembly preflight — synthetic witness

Status: passed for the two fixed synthetic unit tests only.
The bounded pure fixture at held candidate
`8524135c774d6861a4b707011e97cba002e65099` tested product
`52d7d442ce6d8fb02861fa0aa0982287e1492f6d`.
Execution receipt ff412c: exit 0, child exit 0, two tests passed,
last stage invariant, valid sequence and all owned-resource cleanup checks true.

The combined-gate fixture used a synthetic source ZIP and synthetic
local runtime manifest with mocked inspection metadata. It checked exact
source digest, v2 revision and source version, manifest digest, closure
and declared destination floor, and distinct adjacent FFmpeg/FFprobe role
paths. Below-floor and exact-floor cases were distinguished; wrong
source/revision/manifest bindings and nonadjacent role paths were refused
before inspection. The synthetic source archive stayed unchanged and no
assembly output was created. The portable-ancestor test independently
refused three case/Unicode-collision patterns.

The command is an optional read-only preassembly aid; not an installer or
replacement for the existing assembler and receipt contract. No actual
destination measurement, Apple inspection/tool execution, real runtime
verification or launch, installation, application/media editing,
browser, render, MCP, full regression or redistribution rights were
verified. A clean Mac with an authorized complete offline runtime bundle
and representative edit/export workflows remains necessary. QA04 remains
50%. Combined integration verification is separate.
