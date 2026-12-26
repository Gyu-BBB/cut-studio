# Held disposable ARM64 proof (not an installed editor feature)

Never run this proof on the owner's Mac. The only proposed trigger is a push
to the separate `feature/aud10-ci-proof-198` branch of the existing public
repo. No merge, release, artifact upload, repository settings, secrets, or
self-hosted runner. Standard macos-26 (not a larger paid runner), 10-minute job,
read-only contents token, no persisted checkout credentials. Checkout is
pinned to official actions/checkout 4.2.2
[commit](https://github.com/actions/checkout/commit/11bd71901bbe5b1630ceea73d27597364c9af683).
Official [runner specification](https://docs.github.com/en/actions/reference/runners/github-hosted-runners)
documents standard ARM64 runner availability and public repository pricing.

The explicit initial network phase downloads only pinned official generated C
header and notice. Both fixed size and digest must agree. Subsequent compiler,
linker, code sign and fixed runtime children receive deny-default/no-network
Seatbelt policies and a scrubbed environment. Compiler scope is the selected
fresh Xcode toolchain, macOS SDK, Apple system roots and exclusive private
scratch; only specific native compiler executables (including resolved
aliases), linker and codesign may execute. Scratch-only writes. No shell,
arbitrary executable/output execution in the build policy, home or repository
reads by those children. A failing policy, compiler, signing, or native
worker is terminal; no unrestricted fallback. The hosted runner has normal
network access outside these subprocesses; this is not whole-VM network denial.

VST3 uses exact existing own source and historical independent PCM/state/
failure-after-output/timeout/tamper/strict denial proof. AU uses the exact
existing own Apple highpass worker with its existing compile-time QA_FAILURE
switch (no patched vendor or native application registration), exact fixed PCM
input and separately strict worker policy. Native response, repeated output,
invalid argument and known failure-after-output refusal are separate. This
does not prove AU crash recovery of the actual editor or AU state serialization,
general vendor plugin hosting, application state/save, MCP, host compatibility,
or Mac mini runtime. Output is technical JSON only; no binary upload or
registration, and no changes to product artifact pins. This candidate has
not been executed, built, signed or pushed. Independent source review
required before any one-branch push. If policy is not accepted by the
fresh runner, hold and report; do not relax it.
