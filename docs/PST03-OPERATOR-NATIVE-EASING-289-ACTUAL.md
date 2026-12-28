# PST-03 authored smooth opacity easing — native output witness

Status: passed on macOS. The isolated native HTTP witness at held candidate
`015db3be178cfef5d56cadc429e1f315306baaed` tested product source
`d1f9142b0f7df2f6883c8652e2f44d615449125f`.
Execution receipt 31750 / 8d1458: exit 0, fixture exit 0, all stages
entered, valid sequence, accepted final stage, no HTTP mismatch,
no guard evidence, owned process group and temporary root cleaned.

One independently generated 16×16 RGB PNG was registered in two
synthetic projects. A manually authored native three-key smooth
opacity preset was applied through the read-only native preset endpoint;
the returned patch did not mutate stored data. An invalid easing mode
was refused without mutation. The witness explicitly applied the
patch to one target clip, saved and reopened it, preserved clip
identity/timing, and verified unchanged prior project and source bytes.

The reopened 720×720, 25 fps, eight-frame target was rendered through
the native PNG-sequence endpoint. ZIP entry names, CRCs and downloaded
bytes matched. FFmpeg-decoded RGBA had 32 alpha samples within 2 of
independent smoothstep expectations (51, 83, 153, 223, 255, 231, 179,
126); four opaque RGB samples were within 5 per channel of the
source RGB. Only the target project and expected export changed.
Kernel loopback isolation and owned server cleanup were verified.

This is a native smooth-curve render witness, not a repeat of the
five-mode pure contract or execution of the JavaScript draft generator.
The preset was authored independently in the native schema; no original
Adobe timing, keyframe or effect mapping, Premiere host, browser UI,
undo, MCP or full regression was verified. PST-03 remains incomplete;
combined integration and milestone evaluation are separate.
