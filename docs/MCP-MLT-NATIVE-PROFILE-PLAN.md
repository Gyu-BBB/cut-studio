# Elementary MLT native-profile v2 approved MCP declaration (QA-05 partial)

The distinct exclusive startup approval flag
--approve-mlt-native-profile-plan STAGED_TOKEN SOURCE_SHA256
exposes exactly one read-only local stdio tool,
get_approved_mlt_native_profile_plan, with a single strict approval_id.
It is not exposed in default MCP tools. The existing v1 flag, store,
schema, output/plan digest and exclusive tool are unchanged. A v1 approval
does not create the v2 tool. Both flags are in the existing mutually
exclusive startup group and multiple approvals in either mode refuse.

The existing exact owner-private staged read boundary is reused: one
bounded owner-controlled .mlt file identified by 32-hex token, exact
64-hex SHA-256, descriptor-bound regular single-link file, private mode,
before/after identity and digest checks. The operator explicitly selects
the v2 approval flag; the client cannot change profile, input path or
approved digest. Only the v2 native elementary parser is called; no
media/source registry lookup, preview, export, executable, ordinary
project reads, project writing or host access is performed.

Result is a distinct typed MltNativeProfilePlan: exact declared native
dimensions, integer FPS, reduced display aspect numerator/denominator,
declared square/progressive status, anonymous source ordinals and
declared capacities, cut/gap counts and frame totals, and a deterministic
declaration digest covering exact source timing through the same accepted
native parser. It returns no resource names, actual source path, producer
IDs, individual source trims or media. The v2 range supports native
portrait, square and landscape sizes and integer 24/25/30/50/60 clocks,
with unchanged strict elementary one-playlist restrictions. Source
declared extent remains bounded to 10800 frames, total to 108000 at 60fps.
A plan exposes declaration facts only: no selected source clock, source
identity, application rendering, Kdenlive host verification or written
project. Declaration validation is not native migration or full QA-05.

The capability report and QA-05 route catalog expose the new mode
separately without altering v1; the future full SDK inventory test's
exclusive mode and placeholder arguments are updated accordingly.

Pure tests independently author vertical 720x1280@50 and square 720x720@60
XML, compare exact typed aggregates and digest, verify v1 rejects both,
verify existing HD v1 response parity and distinct explicit v2 digest,
check 108000-frame bound, grammar/aspect/clock/external reference
refusals. Private-stage tests bind exact bytes and token, stale digest,
wrong permissions and unapproved token; cross-preview cannot access
the other tool, and existing files remain unchanged. Source-wiring
tests verify one-tool scope, typed keys, no default tool and read-only
catalog. No actual MCP SDK transport, FFmpeg, native HTTP, Kdenlive,
media or host was run. The product's native v2 import/export actual
acceptance is a separate lane; this does not claim it.
