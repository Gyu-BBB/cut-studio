### PRJ-04: exact registered missing MP4 relink

`--approve-missing-media-relink-copy PROJECT MISSING_ASSET REPLACEMENT_ASSET
REVISION` enables only the exact matching `preview_missing_media_relink` and
`apply_approved_missing_media_relink_copy` operations. Neither tool exposes
names, filesystem paths, asset IDs from disk, or media contents. The native
store's registration sidecar and the ordinary file's existence are checked
using a pinned directory descriptor; media files are not opened or decoded.

The approved project may have one missing plain registered MP4 and at most
16 declared MP4 assets, with all other originals present. The already
registered replacement must match the missing video's dimensions, audio
presence, duration tolerance, and saved same-rate source frame count. At
most eight ordinary clips are remapped. The native saved clip frame and
source windows are preserved. The original remains byte-identical. Native
save/reopen resolves the replacement's current registration; the tool does
not create or modify registrations.

This subset refuses existing originals, scope changes, stale revisions,
locked/dependent/linked/dynamic clips, complex media-bin mappings and
ambiguous profiles. One new private copy only. No external paths or live
writes. Targeted official SDK tests and isolated native missing-media
dialog, save/reopen and decoded MP4/PCM regressions accompany the feature.
