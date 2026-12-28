# XCH-10 binary-alpha smart PSD — native roundtrip witness

Status: passed on macOS, narrow synthetic binary-alpha source profile.
The guarded exact native HTTP fixture at
`5a4d9050badfe7494324909fd8ecfef917f2d63a` tested integrated source
`662d0f190ed6a68359dc3425a577e9041ee9db45`.
Execution receipt 99819 / fb3213: exit 0, all stages accepted.
Owned temporary resources, loopback isolation and server cleanup were verified.

Two independently authored 320×180 PSDs contained binary-alpha embedded
PNG sources (transparent pixels have zero RGB). The receipt verifies
native read-only preview without registry mutation, 115,200 registered
PNG pixels exact, 57,600 stored merged RGBA pixels exact, cached source
planes, embedded PNG bytes, descriptor schema and consistent linked
identity. Synthetic projects saved and reopened with original, replacement
and restored linked sources. Source replacement/restore was represented by
explicit project-data edits, not a browser gesture. Native export retained
the selected source (not a composite render), exact replacement/restore
and native reimport. Original/replacement inputs and prior project
remained unchanged.

Before registration, ten malformed wire inputs and eleven binary-alpha
malformations were each refused in preview and correct-digest confirmed
apply (10+10 and 11+11); nine additional malformed imports and six
export refusals were verified without unintended registry changes.
The wrong-digest replacement was refused as well.

This is the fresh exact bounded witness on integrated source, not execution
of the older held test command. It does not establish Adobe Photoshop
host compatibility, general alpha/transforms/effects, browser gestures,
timeline rendering, or MCP verification. XCH-10 remains 75%; broader
format and actual host validation remain outstanding.
