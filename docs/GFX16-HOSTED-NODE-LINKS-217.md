# Distinct hosted signed Node archive refusal diagnostic (held)

The exact previous static admission refused at the combined symlink condition
(67b132b; run 51936896608/job 160578405654; failure receipt f2f453e).
Do not rerun it. This separate fixed-source diagnostic does not call
archive_member, inspect a native binary, reproduce successful admission, or
change any accepted profile. It checks the already authenticated exact
archive/metadata digests again and uses the same bounded read-only capture,
gzip inflater, immutable OCI and kernel restrictions. It traverses tar
metadata only, stops at the first predicate mismatch within 25,000 entries
and 64 symlink declarations, and reports separately the type/size/mode/name/
target predicates, mode, declared size, entry index, and finite signed public
archive path/target literals (otherwise digest only). No path resolution,
link following, member extraction, native binary hash, or subprocess.
No favorable selection; if no mismatch, diagnostic refuses.

The original official v24.24.0 tools/install.py
(https://github.com/nodejs/node/blob/v24.24.0/tools/install.py) declares the
npm/npx/corepack bin symlink targets previously used for the admission
allowlist. That source alone does not prove the tar header permissions or
any extra links. A different observed property is evidence for a later,
separate source comparison against the exact official release authoring
source. No new whitelist is proposed; lack of authoritative corroboration
requires holding further admission.

Same fixed HTTPS downloads and exact body/hash limits as the original
witness; no alternate source, network inside containment, Node execution,
installation, SDK, artifacts, or GFX completion. This is a separate
diagnostic branch, not a successful retry, held pending independent review.

## Actual bounded outcome

Source 8d12d427a5fe2104a2f02d1eb778b3eff335b8b2 ran at GitHub Actions
run 51937303013/job 160579677140, SUCCESS. The distinct diagnosis found
the first mismatch at the known corepack archive symlink: exact declared
name and exact fixed relative target, SYMTYPE and zero size all matched.
Mode was 0755 rather than the prior exact 0777 predicate; this was the
only false property. This is a successful diagnosis of the earlier
refusal, not admission. No native binary summary, extraction, execution,
runtime, SDK or GFX completion. The prior static-admission refusal remains.
