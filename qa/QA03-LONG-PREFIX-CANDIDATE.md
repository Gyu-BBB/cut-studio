# Prospective pure linear window-prefix validation

The frozen campaign's external window snapshot verifies every prior and
next ledger SHA, repeatedly validating the entire prefix at each row.
At n pins the existing external-pin loop makes 2n²+n record validations;
at n=600 this is 720,600 validations, before the independent durable Store
checks. This is a source inspection count, not a runtime benchmark or an
attribution of resource deferrals.

The isolated, uncalled candidate
`qa/long_window_prefix_candidate.py` derives the exact canonical header
from the legacy empty-ledger encoder. It validates each canonical raw
pin and record once, maintains the exact count and cumulative output
and serialized-ledger byte bounds, and incrementally hashes exactly the
same JSON record rows, comma separators, and closing bytes. A copied
hash context provides the full legacy prior/next digest at every
prefix, not a different chained-hash format. It compares the externally
supplied exact final count and digest and independently validates and
serializes the complete ledger using the existing encoder once. At 600
records the test counts 1,200 record validations (600 incremental plus
600 final), not including any future caller's independent checks.

The synthetic data-only tests compare all 600 prefix digests against a
direct full-byte SHA oracle, and selected prefixes against the actual
legacy canonical encoder. Twelve initial pins also match actual legacy
append/encode output. Recomputed alternate suffixes cannot replace an
external end pin; malformed order, type, source, signature, hash, byte
budget and noncanonical serialization are refused. Exact prior and
next anchor acceptance is tested without modeling or performing a
durable commit.

    PYTHONPATH=.:qa python3 -B -m unittest -v qa.test_long_window_prefix_candidate

No production or frozen harness imports this candidate. It does not
open a file or run a media process; it does not certify media,
directory identity, hardlink/pending ordering, crash recovery, durability,
or resource admission. A future fresh campaign can consider integrating
it only while retaining all those checks and independently verifying
equivalence. The existing sealed campaign's harness SHA and worker
configuration are part of its binding. Do not alter its source, pins,
owner marker, or replace any frozen verification/approval boundary with
this candidate. No existing campaign acceleration or media completion
has been measured or claimed.
