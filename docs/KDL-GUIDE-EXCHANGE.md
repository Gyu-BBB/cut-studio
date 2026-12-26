# KDL-CUT-15: native marker JSON and chapter text

The existing marker/range dialog now provides a bilingual marker file panel.
Export preserves native ID, exact label, insertion order and integer frame at
one of the five ordinary project clocks. Own canonical UTF-8 JSON v1 (not
Kdenlive JSON or a generic interchange parser), up to 100 rows / 64 KiB,
strict same FPS. Reject unknown or duplicate keys, malformed labels, duplicate
IDs, out-of-range/nonintegral frames, noncanonical JSON or unsupported project
formats; no coercion. Point markers only. Import reads the selected local file,
previews count, labels and frame positions, then explicitly replaces the marker
list in one existing native mutation/undo snapshot. Cancel, changed project or
revision, invalid file, and an identical marker list do not mutate. Project
format remains v1, no new schema or server route. The static module is explicitly admitted to the existing local UI asset allowlist and loaded before the editor. Ordinary save/reopen carries
existing marker ID/name/time fields. No host/Kdenlive interchange claim.

Separate chapter export sorts a copy by frame, not the authored marker array.
The explicit plain-text preset requires at least three markers, first at 00:00,
whole-second positions, each spacing and final timeline interval >=10 s; rejects
rather than floors fractional seconds, merges duplicates or invents a zero
marker. Fixed MM:SS + label, no vendor upload or platform acceptance claim.
The timeline extent is taken from native clip ranges; matte-source topology is
refused because the ordinary displayed extent can differ. Invalid inputs are
shown with bilingual status, no download. No video/audio rendering or source
changes. Empty newly created native projects can import markers; chapters still
need timeline duration. Existing marks dialog editing behavior untouched.

Prepared deterministic data-only Node tests and source wiring; no runtime,
browser, actual native save/reopen or MCP proof yet. Future independent guarded
Node planner + native HTTP save/reopen acceptance can verify file roundtrip,
frame precision, mixed Korean/English label preservation, ordering, rejection
and unrelated project/source inventory. UI click/undo/browser and Kdenlive wire
remain separate acceptance work. This is a scoped partial KDL-CUT-15 feature.
