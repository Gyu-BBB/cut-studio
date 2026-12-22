### CUT-17: protected native nested graph diagnostics

`--scope-native-nested-structure NESTED_PROJECT NATIVE_REVISION` exposes
`inspect_native_nested_structure` only for that exact native project
revision. It reads one protected project through the pinned projects
descriptor, applies the native pure graph parser and returns the native
graph revision, child/placement/expanded counts, depth and anonymous
half-open placement/source windows. It exposes no asset or child IDs,
media paths, names, pixels or general project contents. Existing ordinary
edit tools still refuse protected native timelines.

This is a read-only 720p30 protected graph preflight; source capabilities are
inferred from the saved structural hints only. It does not open, probe, or
certify physical PNGs, play/render the graph, edit parent/child nodes, or
publish any new project. The bounded native graph rejects cycles, missing
references, collisions, incompatible shapes or locked target tracks.

The official SDK tests cover stale/out-of-scope access, redaction, graph
guards and typed catalog. Real isolated Mac Chrome separately saves and
reopens an owned two-level native graph, compares exact native revisions,
placement bounds and child rows, and verifies no render was triggered.
