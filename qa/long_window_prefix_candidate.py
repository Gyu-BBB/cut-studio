"""Pure prospective linear validator for canonical QA03 window pin prefixes.

NOT a store, a replacement for the frozen campaign, an execution approval or
a media certificate. A future caller must independently enforce directory/
file identities, modes, pending crash state, lease, source/output bytes and
all existing verification, durability and resource boundaries.
"""
from hashlib import sha256

from qa import long_chunk_plan as q
from mask_extent_store import decode

PIN_CAP = 128 * 1024  # same canonical control file cap as the frozen harness
CLOSE = b']}'


def validate_prefix(p, raw_pins, expected_count, expected_sha256):
    """Return the immutable ledger only for the exact independent end pin.

    Each canonical raw pin is validated once in order, including the exact
    prior and next full-ledger SHAs (not a substituted hash-chain scheme).
    Unknown keys, malformed canonical bytes, record clocks/signatures, all
    caps and incorrect prefix digests fail closed. The final legacy encoder
    independently confirms compatibility. No filesystem access is performed.
    """
    q.require(type(p) is q.Plan and q.integer(expected_count, 0, q.SEGMENT_COUNT)
              and q.matches(q.SHA, expected_sha256), 'QA03_STATE_CHANGED')
    empty = q.encode(p, q.initial(p))
    q.require(empty.endswith(b'[]}') and len(empty) <= q.MAX_LEDGER_BYTES)
    # Derive the exact legacy canonical header; no duplicate JSON schema.
    prefix = empty[:-len(CLOSE)]
    running = sha256(prefix)
    serialized_size = len(prefix)
    current = q.digest(empty)
    records = []
    total = 0
    previous = None
    for i, raw in enumerate(raw_pins):
        q.require(i < expected_count and type(raw) is bytes and 0 < len(raw) <= PIN_CAP,
                  'QA03_WINDOW_PIN_SET_CHANGED')
        pin = decode(raw)
        q.exact(pin, ('index', 'priorSha256', 'nextSha256', 'record'))
        # Same strict canonical bytes rule as frozen json_read.
        q.require(q.canonical(pin) == raw and type(pin['index']) is int and pin['index'] == i
                  and q.matches(q.SHA, pin['priorSha256']) and pin['priorSha256'] == current
                  and q.matches(q.SHA, pin['nextSha256']), 'QA03_WINDOW_PIN_CHANGED')
        row = pin['record']
        q.require(type(row) is list and len(row) == 8 and type(row[6]) is list)
        rec = q.Record(row[0], row[1], row[2], row[3], row[4], row[5], tuple(row[6]), row[7])
        q.checked_record(p, rec, i, previous)
        total += rec.size
        q.require(total <= q.MAX_TOTAL_BYTES, 'QA03_TOTAL_BYTES_EXCEEDED')
        encoded_row = (b',' if i else b'') + q.canonical(row)
        serialized_size += len(encoded_row)
        q.require(serialized_size + len(CLOSE) <= q.MAX_LEDGER_BYTES)
        running.update(encoded_row)
        complete = running.copy()
        complete.update(CLOSE)
        current = complete.hexdigest()
        q.require(current == pin['nextSha256'], 'QA03_WINDOW_PIN_CHANGED')
        records.append(rec)
        previous = rec.stream
    q.require(len(records) == expected_count and current == expected_sha256, 'QA03_STATE_CHANGED')
    ledger = q.Ledger(p.binding, tuple(records))
    # Retain a complete independent legacy validation and serialization once,
    # not at every prefix, and ensure the exact predicted byte length too.
    final = q.encode(p, ledger)
    q.require(len(final) == serialized_size + len(CLOSE) and q.digest(final) == current,
              'QA03_STATE_CHANGED')
    return ledger
