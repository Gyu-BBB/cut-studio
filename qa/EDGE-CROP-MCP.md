# MSK-01: native four-edge crop through local MCP

`--enable-edge-crop-preview` exposes read-only `preview_edge_crop`.
`--approve-edge-crop-copy SOURCE_ID CLIP_ID TRACK_ID LEFT RIGHT TOP BOTTOM
REVISION` enables one `apply_approved_edge_crop_copy` in a separate
private project. All four arguments are required integer percentages
from 0–45%; an opposing pair never removes the entire dimension.
The crop changes only the clip-plane edges, not the project output
dimensions or clip position, scale, rotation or any original data.
Existing simple mirror/gray companion effects are kept intact.
Unrecognized stacks (including privacy effects), linked/retimed clips,
known HDR, masks, and complex compositing are refused. The MCP operations
don't read media or export a render.

Targeted official SDK tests cover requested edges, wrong arguments,
revision changes, single approval consumption, and preservation of
nondefault scale/rotation and a companion effect. Isolated Chrome with
synthetic 720p still media and three frames compared actual inspector
and approved SDK save/reopen. The decoded RGBA PNG and ProRes 4444
matched within each format. At 10/20/15/25%, the alpha coverage changes
from the whole 1280×720 frame to inclusive edges x=128–1023 and
y=108–539 (896×432). All 534,528 removed-area pixels became transparent,
and both outputs still decode at 1280×720. The browser verification uses
synthetic still media; video output and external-host parity are not claimed.
