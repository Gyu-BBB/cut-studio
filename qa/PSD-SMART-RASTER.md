# XCH-10/XCH-11: verified embedded PNG source as a reversible linked clip

**Import PSD embedded PNG** is an explicit option on an empty timeline. It
registers the embedded PNG bytes unchanged (not the PSD's flattened image)
and creates an ordinary linked image clip. Use the clip inspector to choose
another same-size project image or **Restore original**. Timeline positioning
is Cut Studio's normal still-image fit, not a Photoshop document transform.
The selected source and the original link survive saving and reopening.

The bounded profile requires PSD v1 RGB8/sRGB (exact local ICC), one simple
opaque-setting Normal raster smart object, at most 512 px per edge, at most
8 MiB PSD and 2 MiB PNG payload. The [Adobe PSD spec](https://www.adobe.com/devnet-apps/photoshop/fileformatashtml/)
documents the placed-layer identity/transform, descriptor types and linked
layer container. The admitted version-7 embedded data envelope is also
verified against a pinned PNG object from the MIT psd-tools corpus. Its
PlLd and SoLd agree on ID, full-canvas identity geometry, and no warp.
The PNG is read only from that matching in-file liFD record; a path,
embedded display filename, external liFE, alias liFA, smart filters,
unsupported descriptors, conflicting IDs, perspective or other transforms
are never followed or executed. Decoder input is fixed-format PNG, no script,
plugin, external path or network.

Before registering the source, compare expanded cached layer RGB and alpha
pixel-for-pixel against the PNG inside the declared crop; alpha outside must
be zero. Existing visible result is therefore independently corroborated, not
inferred from the transform alone. Application-side replacement is a native
reversible linked image clip, not a Photoshop-compatible smart object writer,
nested Photoshop project editor, or substitute for vectors/embedded PSB,
layer effects, text or adjustment layers. No Photoshop host test.

Fixture [identity](https://github.com/psd-tools/psd-tools/blob/d81735834b00eac7a6bcc631c404ca97cbaff02c/tests/psd_files/layers-minimal/smartobject-layer.psd)
SHA-256 `f451b816bb5292564eaad9a29eb7543c3b2ad6b5dc35d1babc0a4c799502ee01`.
The independently found 378-byte embedded PNG SHA-256 is
`582ae5daa72a495b9d8fcee8593d5253f62ea268c357d0816b3bd00b5065267c`.
An independently published [unsupported fixture](https://github.com/psd-tools/psd-tools/blob/d81735834b00eac7a6bcc631c404ca97cbaff02c/tests/psd_files/layers/smartobject-layer.psd)
SHA-256 `a34abf773a64f21b59d5a854f7d394e7ac41e402d0ce546ddd86d19c764a63a2`
turns into a read-only diagnostic, not an automatic flattening action. No
binaries are bundled. Run `CUT_STUDIO_SMART_PSD_DIR=/path/to/test-files
python3 -B -m unittest qa.test_psd_smart_raster` and
`CUT_STUDIO_SMART_PSD_DIR=/path/to/test-files CUT_STUDIO_QA_LOOPBACK_ONLY=1
node qa/test_psd_smart_raster_browser.cjs` with the files named identity.psd
and unsupported.psd.

Actual Mac Chrome: cancellation and unsupported fixture write no new assets.
The imported source digest matches the original embedded PNG. A same-size
replacement appears in the independently decoded PNG frame after save and
reopen. Restoring the original yields an exact frame match and leaves the
registered embedded bytes unchanged.
