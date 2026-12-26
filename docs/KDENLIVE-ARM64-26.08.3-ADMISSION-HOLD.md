# Kdenlive ARM64 26.08.3 metadata admission record (QA-05 held)

The prior exact 26.12.0 application signature child exited -6 (`childBlocked`)
under the reviewed strict policy. Both captured streams were empty and owned
cleanup succeeded. No Kdenlive native verification or host render occurred;
the cause remains unidentified. See `qa/KDENLIVE-OUTPUT-COMPARISON.md`.
The prior binary and denied policy path will not be retried or relaxed.

## Distinct official candidate: metadata only

One separately bounded HTTPS metadata-only request returned HTTP 200 (no
redirect following, cap 65,536 bytes, wall 15 seconds). Its official KDE
mirrorlist identifies the following distinct archived stable ARM64 asset:

- [Official mirror metadata](https://download.kde.org/Attic/kdenlive/26.08/macOS/kdenlive-26.08.3-arm64.dmg.mirrorlist)
- Exact candidate URL: `https://download.kde.org/Attic/kdenlive/26.08/macOS/kdenlive-26.08.3-arm64.dmg`
- Exact size 141459245 bytes; last modified 2026-11-06 16:51:02 UTC.
- SHA-256 `22b385f1e2e5bf45c5bb6954bd58a97db34cead219a9a9ae6faa499f0096d71e`.
- Official checksum metadata link: `https://download.kde.org/Attic/kdenlive/26.08/macOS/kdenlive-26.08.3-arm64.dmg.sha256`.

The official [26.08.3 release note](https://kdenlive.org/news/releases/26.08.3/)
includes a macOS Qt startup fix; the [installation manual](https://docs.kdenlive.org/en/getting_started/installation.html)
identifies Apple Silicon and macOS 13 or later. Neither is an attestation of
this exact binary's signature or notarization. The mirrorlist observation
contains no release-specific signing certificate, Team ID, detached signature
or Apple notarization ticket. A historical [24.05.1 release note](https://kdenlive.org/news/releases/24.05.1/)
announced notarization capability, not a specific 26.08.3 asset attestation.
An older 25.12.0 exact checksum is also not a signing confirmation. The only
specific KDE Team Identifier observed in metadata searches is a user-supplied
2024 [KDiff3 bug report archived on KDE mailing list](https://mail.kde.org/pipermail/kde-mac/2024-December/010995.html).
That unrelated, unnotarized KDiff3 example is NOT authoritative evidence of
the expected Kdenlive signer or approval for a Team ID. Do not infer the
signer from the untrusted candidate itself. No independently authoritative
expected Kdenlive 26.08.3 signing identity is established. **HOLD before
binary acquisition or mount.**

## Conditions for a separately reviewed future admission

This is a checklist, not an executable installer/verifier. Do not implement
or execute an acquisition path until independently authoritative release
signer evidence is available and the exact approval scope is reviewed.

1. Obtain release-bound official expected Developer ID Application legal
   identity and Team Identifier (or a cryptographically authenticated release
   signing attestation) independently of the downloaded bundle. Retain the
   exact authoritative reference. Missing identity/evidence is a refusal.
2. Only when separately authorized, acquire the exact URL above into one
   newly created owner-private quarantine-preserving stage with bounded bytes
   and time, no redirected substitution or alternate versions. Validate the
   exact size/SHA while holding a stable regular-file identity; deny symlinks,
   hardlinks, stale bytes, unexpected data and writes outside the stage.
3. Review a distinct read-only DMG admission operation, never installation
   or execution. It must bind the owned DMG and exact returned mount/device
   identity to a private controlled mount point, reject unexpected volumes,
   auto-open, unowned aliases and unsafe nested paths, and detach only that
   owned verified device. Preserve quarantine; do not override Gatekeeper,
   remove security attributes, re-sign, or alter user/system applications.
4. Verify exact bundle version and identifier, ARM64 and OS requirement,
   full nested executable/library/resource closure, strict deep code signature
   integrity and the independently expected Developer ID with Apple trust
   chain. Require positive Apple notarization ticket and/or accepted notarized
   Developer ID policy assessment as applicable to the exact candidate, not
   ad-hoc signature or provenance inferred from successful mount. Apple
   [notarization guidance](https://developer.apple.com/videos/play/wwdc2019/703/)
   and [code-signing guidance](https://developer.apple.com/library/archive/technotes/tn2206/_index.html)
   distinguish these checks; a checksum or a valid signature alone is not
   notarization. A separate bounded reviewed assessment scope may be needed
   to avoid weakening the existing deny-network host policy. If trust cannot
   be established without weakening the guard, stop. No actual app launch.
5. Only after separate admission review, exact acquired/verified bundle
   closure and signer/approval receipt, consider one distinct guarded native
   host test on synthetic content. Maintain existing aggregate resources,
   private workspace, precise own-process cleanup, no user data and no broad
   policy fallback. Native host project acceptance and rendered output are
   separate test claims, not implied by admission.

No binary was downloaded, mounted, installed, re-signed, or executed. No
signature, notarization, native host/render, real project migration or full
QA-05 claim; this is a metadata-only readiness/negative result. No prior
failed host evidence, product code, feature status or runtime policy changed.
