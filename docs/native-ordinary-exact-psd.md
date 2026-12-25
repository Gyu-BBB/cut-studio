# Exact ordinary multilayer PSD (raw / PackBits input)

**Import exact multilayer PSD (RAW/RLE)** uses an otherwise empty matching
canvas. The original raster bounds are retained on each ordinaryExact track
(including all-zero-alpha padding inside the authored rectangle). The Layers
panel displays those bounds. Existing native controls can change layer names
and byte-representable opacity. Printable, already-trimmed layer labels (up to
80 UTF-16 units) retain punctuation in native save/reopen and export; separate
registered PNG names remain safe and usable. Invalid label edits are refused. **Exact multilayer PSD** exports the eligible
current frame as standard top-down raw PSD; retaining the compression format
is not necessary for the lossless raster roundtrip.

Scope is PSD v1, trusted local sRGB RGB8+A, 3–5 visible normal raster layers,
one whole-canvas opaque base, and partial upper contributions so no lower
source is completely concealed. Maximum 1,000,000 canvas pixels, 8192 per side
and 24 MiB input. RAW and standard PSD v1 PackBits are accepted for each layer
plane and the independent embedded merged RGB. PackBits row lengths are exact
16-bit big-endian counts, with bounded per-row packet data and exact sample
count; truncated or overlong tables/rows, unsupported ZIP modes, hidden RGB,
non-normal layers, effects, masks, groups, custom blending ranges and
unverified profiles are refused. Every source channel and the complete
embedded merged RGB must agree with the bounded native composition rule
before publishing assets. Registered PNG sources are verified and staged
together after digest-bound explicit confirmation.

The exact export preserves the stored authored rectangles, names, layer
order, byte opacity and source pixels (raw canonical encoding). It refuses
unsupported effects/transform/visibility or nonzero source pixels outside
the original crop rather than silently infer a new rectangle. Legacy
one-level and nested folder export paths refuse this distinct metadata
profile rather than flattening it. Explicit flattened exports are separate.
The project-data profile is not mixed with folder profiles, and duplicating
exact tracks is disabled pending copy semantics.

This is an independently tested native data-only raster subset; no general
Photoshop/PSB host, arbitrary externally authored documents, browser render
parity, or expanded MCP coverage are claimed.

Approved quiet isolated native HTTP witness (exact disposable worktree only):

    CUT_STUDIO_QA_GUARDED_PSD_ORDINARY_EXACT_HTTP=1 PYTHONPATH=. /opt/homebrew/bin/python3 -B -m qa.guarded_psd_ordinary_exact_http

The independent synthetic 720p source uses mixed RAW/RLE layer planes, a
PackBits merged RGB stream, standard top-down records, zero-alpha authored
crop borders, and an 80-character track name. The native proof checks all
registered source pixels, save/reopen and a data-only opacity edit, canonical
raw export with separate binary parser, reimport of that edited output, and
malformed compression/refusal inventory invariance. It does not exercise a
browser UI or media playback.
