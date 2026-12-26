# Actual isolated native smart-source evidence (binary alpha)

On 2026-12-26, the separate feature branch
`feature/smart-binary-alpha-192`, based on public v0.191.0
`dfd977b4bfefad94fe4e7270755e9c8af6174179`, successfully completed both
the explicit binary-alpha and the original opaque native HTTP witnesses.
Feature product commit: `6e2be4eb756915a49cdfa7a2de8aaab21b8c5cb6`.
Independent fixture/witness commit actually exercised:
`9cec818383fe45332a5d6ecceea8fc16ac1709db`.
This is verified candidate-branch evidence, not public v0.192.0 integration
or a release announcement. The two actual guarded native runs exited 0.

The binary profile verifies a 4-channel RAW PSD with signed layer count -1,
one identity-placed locally embedded sRGB RGBA8 PNG, alpha values only 0
and 255 (both present), and zero RGB under fully transparent pixels. Two
independent 320×180 PNGs are registered (115,200 pixels); each document's
57,600 merged RGBA pixels, stored cached layer planes, embedded PNG bytes,
known descriptor and linkage IDs agree with the independent wire oracle.
Native project data save/reopen, linked replacement and restore, selected
source canonical PSD re-export, and replacement reimport passed. All
original input/source and prior inventory remained unchanged.

The additional 11 malformed binary inputs were refused in both preview
and digest-confirmed apply before registration. Existing 10+10 descriptor
wire, nine malformed imports and six incompatible exports were refused.
The original opaque profile separately passed its unchanged native
acceptance predicates. The four new and 13 selected existing data-only
unit tests passed with zero skips before the actual native witness.

No partial-alpha, arbitrary transforms/effects, external links, generalized
text/mask/smart object, Photoshop host, browser interaction, actual
renderer or MCP execution is asserted. Replacement and restoration are
verified via native saved project data, not UI gestures. XCH-10 remains
`재검증 필요`; MCP coverage status and overall feature counts are unchanged.

Adobe Photoshop File Formats Specification, layer info and merged alpha:
<https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/>.

The associated evidence workbook is a separate copy of pending .192
baseline `3151727b0906acb81852a021fdc1cfdd0c870b4a`. Only XCH-10, XCH-12 and QA-05
history cells G/J/K receive bounded evidence appendages; no product merge,
public release, or feature completion follows from this record.
