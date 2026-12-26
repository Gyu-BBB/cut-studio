# Held official external PSD raster-stack SDK proof

Separate hosted branch `feature/psd-bottom-first-stack-sdk-205`, exact product
base `1c6da484447c41f553abf2e9410c9c7f7ae1e30a`. No product changes; prior
pair workflow, parser and isolation implementation remain untouched. New
workflow uses the identical previously successful pinned official psd-tools
1.29.0 / attrs 26.1.0 / Pillow 13.0.0 / NumPy 2.5.5 wheels, directory/RECORD
and ELF validators, exact Linux ARM64 Python OCI digest, and no other package
or fallback. Explicit count gate 620 files / 47 native ELFs; exact 18 product
source and five witness/helper hashes, checkout commit/ref and stage hash
checked. No credential persistence. No artifacts, secrets, user media,
network inside the container, source builds, additional executable, or
installation on the user's Mac. Disposable free Ubuntu ARM runner only.

After same Landlock/seccomp/PID1, read-only root, network-none, no-new-privileges,
nonroot, byte inventory and negative controls, the actual pinned SDK reads
synthetic 9x7 PSD v1 outputs from the unmodified stack writer. The test-only
ICC provider uses the SDK LittleCMS synthetic sRGB, not a real Mac profile.
Five fixed independent cases: 2, 3, 5, 8 binary-alpha stacks and 8 with an
opaque top. All exact full-canvas source R/G/B/alpha planes, Unicode layer
names, normal blend, visible opacity 255, bottom-first iteration, cached
merged RGB, and forced `composite(ignore_preview=True,apply_icc=False)`
must match the independent topmost-opaque-source oracle. Seven unsupported
cases require explicit refusal rather than output. No media files generated
or published; only bounded aggregate pass receipt after all checks. This
is executable source prepared for peer approval, not an actual execution
receipt; UI/HTTP/MCP, actual Photoshop host and general PSD compatibility,
fractional alpha/opacity, full XCH09/QA completion remain unverified.

## Actual hosted execution receipt

The exact held source above, commit
`e7086cb7bd452bda001a10b834cba0172e9a70e8`, subsequently succeeded on the
disposable GitHub Actions ARM runner:
[run 51925857431, job 160543555885](https://github.com/Gyu-BBB/cut-studio/actions/runs/51925857431/job/160543555885).

The independently checked bounded aggregate reported official SDK 1.29.0,
620 wheel files, 47 native ELFs, all guard checks true, five fixed flat-stack
cases (maximum eight layers), exact source channel planes, exact cached
preview, exact forced layer recomposition, and seven explicit unsupported
profile refusals. This is evidence for the exact synthetic flat normal
full-opacity, opaque/binary-alpha profile only. The receipt marked browser,
HTTP, MCP, Mac profile, color fidelity, Photoshop host, and QA completion
false. It is not evidence of native Photoshop compatibility, fractional
alpha/opacity, general PSD support, or full XCH09 completion. No product
code, release or installation changed in recording this receipt.
