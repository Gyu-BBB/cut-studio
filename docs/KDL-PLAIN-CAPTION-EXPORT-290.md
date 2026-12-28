# Plain VTT / SBV subtitle export candidate
This source-only candidate adds explicit Korean/English plain VTT and SBV
download actions. The existing SRT route and MCP tool remain unchanged.
The new serializer uses frame-grid timing, rounds to milliseconds and
requires exact roundtrip through the strict plain parser. It supports the
native imported default caption appearance only, refusing styled, muted,
malformed, overlapping, unknown cue fields and lossy text. VTT refuses raw
ampersands rather than emit invalid WebVTT or escape to unsupported entities;
SBV retains non-entity ampersands. Existing import and SRT are unchanged.
The independent synthetic fixture checks five integer frame rates, exact
timestamp strings, one-frame cues, bilingual text, final 30-minute boundary,
refusals and unchanged source/SRT. No actual browser/download/save/render,
ASS/styled or MCP verification is claimed by this source-only commit.
