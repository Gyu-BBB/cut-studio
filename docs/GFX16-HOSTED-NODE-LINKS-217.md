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
