# FCP 7 XML track lock (XCH-03 partial)

The existing local xmeml v5 writer used to emit FALSE for every track, and the
reader did not retain this field. Native visual/audio tracks already have
persisted editable `locked` state; this change preserves their Boolean lock
without inventing a new project schema or altering timeline positions.

Apple's retired but primary [Final Cut Pro 7 XML element catalog, `track` and
`locked`](https://developer.apple.com/library/archive/documentation/AppleApplications/Reference/FinalCutPro_XML/Elements/Elements.html)
places the lock Boolean under video/audio tracks and specifies FALSE when the
element is absent. The importer uses TRUE/FALSE only (case-insensitive ASCII
plain text); duplicate, attribute-bearing, nested, empty or ambiguous declarations
refuse before registry access. Lock-like elements in nested source/unknown data
wrappers are outside this direct track scope and also refused. The writer emits explicit TRUE/FALSE for each
ordinary native track. Native validation must preserve its retained track ID
and lock state exactly. Muting, source/frame positions, named point markers,
and nonzero NDF sequence origins keep their existing paths.

For embedded source audio generated from a visual clip on export, the generated
track inherits the visual track's lock because native embedded audio has no
independent lock. Legacy folded imports refuse audio/picture lock conflicts,
including contradictory declarations for matched source/record spans. Explicit
separate linked-audio imports retain independent locks on the editable peer
tracks when the existing link validation succeeds. A locked track with no
retained/native-representable clip is refused rather than silently losing the
lock (including empty or unsupported-only tracks). An unlocked empty track
continues the legacy omission behavior. No new host or media access is added.

Pure tests use independently authored xmeml with mixed track states, exact
25fps nonzero NDF origin and named point marker; native isolated validation and
JSON serialization/revalidation, re-export/re-import, malformed declarations,
legacy folded/explicit linked behavior and injected validator lock loss. This
is software data-only behavior; no actual file save, browser, Premiere/Final
Cut host, media render or MCP compatibility claim. XCH-03 remains partial.
