# Visible PSD literal → native title copy (experimental)

This is an explicit, deliberately narrow **copy**, not a Photoshop text import
or a font/layout or pixel-parity claim. Select the dedicated PSD visible-title
copy command in a blank 1280×720 timeline with two spare tracks.

The only positive profile is the owned synthetic fixture in
`qa/test_psd_visible_title_copy.py`: raw RGB8 PSD, one visible Normal layer, one
TySh v1 text descriptor containing exactly the documented `Txt ` / `TEXT`
typed literal, no warp fields, no extra resources, masks, blend ranges or
alternate records. It accepts one to four characters C/U/T only when a fixed
visible bitmap glyph pattern matches every channel and the merged RGB.
This is a synthetic interchange research boundary, not a general PSD
text-recognition or font recovery method. Other strings, styles, layouts, hidden
RGB, complex Photoshop files and opaque EngineData are refused.

The preflight shows the literal and raster preview; confirmation binds the exact
SHA-256 bytes. It creates a visible raster track and a separate **initially
hidden** native title copy. The original PSD file is untouched. The new title
uses Cut Studio's native typography; Photoshop fonts, layout and styles aren't
carried over. Show the title track explicitly, edit it, and optionally hide
the raster track for a native replacement. No Photoshop host is installed or
tested, and there is no PSD text re-export or MCP support claimed here.

Reference: Adobe Photoshop File Formats Specification,
https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/ (Type Tool Object
Setting and Descriptor structures). The visible glyph constraint and native
copy behavior are Cut Studio's own restrictions.

## Explicit local MCP counterpart

The separately gated `--approve-psd-visible-title-copy TOKEN SHA256`
startup mode adds only `apply_approved_psd_visible_title_copy`.
Stage the owner-approved synthetic PSD at private
`mcp-media-import/TOKEN.psd` (directory 0700, file 0600). The exact digest
is checked against the same strict native parser and before private
publication. The operation creates a new native project with visible
source raster and initially muted native title; no existing project is
modified or title literal/path/media returned in the MCP receipt. The
source stays unchanged. The receipt explicitly says original typography
is not retained. Approval applies to the one exact staged source only.
Modified bytes, links, hidden data and complex PSDs are refused.
