"""Inert QA-only model of one fixed controller sibling control exchange.

No OS, IPC, process, file, audio, network, or production-route operations.
The caller in a future reviewed supervisor must prove real capability
provenance, native approval and source identity; pure tests prove none of
those things. A valid frame never constitutes permission to publish.
"""
from dataclasses import dataclass
import hashlib
import hmac
import json
import re
import struct

# Exact prior independently pinned controller receipt and synthetic fixture
# source/output PCM hashes; never accept arbitrary caller content selectors.
RECEIPT = bytes.fromhex('c63a750ea7ad42ae00394a253415fcc51c4fde531f2f5afb2ca38e2558fe7785')
SOURCE = bytes.fromhex('ed60aeb9aa1f3d73b0871e5d9f55a9337c6a8b3cccede5cd4e21142a88a3da41')
OUTPUT = bytes.fromhex('277b2d4284cb74eb1b452cc3ed8bf73853cd832cb448c607419c49e0bcd5a307')
STEP = 2
PARAMETER = 0x01020304
STATE = bytes.fromhex('43534731030000004353453103000000')
INPUT_BYTES = 192000
OUTPUT_BYTES = 192016
SLOTS = ('normal', 'replay', 'exit', 'timeout')
TIMEOUT_NS = (3_000_000_000, 3_000_000_000, 3_000_000_000, 1_000_000_000)
# No dynamic executable/options turn this model into a dispatcher.
REQUEST = struct.Struct('!6sB32s32s32s')
TERMINAL = struct.Struct('!6sBB32s32s')
MAC_SIZE = 32
REQ_MAGIC = b'CSSRQ1'
TERM_MAGIC = b'CSSTR1'
OK, EXIT, TIMEOUT, REFUSED = range(4)
ID = re.compile(r'[0-9a-f]{32}\Z')
MAX_CLOCK = (1 << 63) - 1
OUTER_WALL_NS = 75_000_000_000
TIMEOUT_CLEANUP_NS = 2_000_000_000


def require(value, msg='SIBLING_PROTOCOL_REFUSED'):
    if not value:
        raise ValueError(msg)


def digest(obj):
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).digest()


def asset_id(value):
    require(type(value) is str and ID.fullmatch(value))
    return value


def approval_pin(source_id, prior_id=None):
    """Exact digest of the held native controller's synthetic approval."""
    source_id = asset_id(source_id)
    selection = {
        'schema': 'cut-studio.fixed-vst3-controller-selection.v1',
        'parameterId': PARAMETER, 'stepIndex': STEP,
        'normalizedNumerator': STEP, 'normalizedDenominator': 3,
        'display': '0.75', 'componentStateHex': STATE[:8].hex(),
        'controllerStateHex': STATE[8:].hex(), 'receiptSha256': RECEIPT.hex(),
    }
    selection = {**selection, 'selectionSha256': digest(selection).hex()}
    require(selection['selectionSha256'] == '23a81040f000715c2d90d7c18a70da8b5e5bd227c2bf0b5a4cdb1b5d8a505157')
    data = {'sourceId': source_id, 'inputPcmSha256': SOURCE.hex(), 'parameter': selection}
    if prior_id is not None:
        require(asset_id(prior_id) != source_id)
        data.update(previousAssetId=prior_id, previousPcmSha256=OUTPUT.hex())
    return digest(data)


def fixed_bytes(raw, length):
    require(type(raw) is bytes and len(raw) == length)
    return raw


def clock(now):
    require(type(now) is int and 0 <= now <= MAX_CLOCK)
    return now


@dataclass(frozen=True, repr=False)
class Capability:
    """Test stand-in for secret and challenge handed via one owned slot FD.

    Real uniqueness, randomness and endpoint identity are external obligations;
    do not put them in HTTP, environment, logs, argv, or a shared file.
    """
    key: bytes
    nonce: bytes

    def __post_init__(self):
        for value in (self.key, self.nonce):
            fixed_bytes(value, 32)
            require(value != bytes(32))
        require(self.key != self.nonce)


def mac(cap, body):
    return hmac.digest(cap.key, body, 'sha256')


def open_frame(cap, raw, shape):
    fixed_bytes(raw, shape.size + MAC_SIZE)
    body, tag = raw[:-MAC_SIZE], raw[-MAC_SIZE:]
    require(hmac.compare_digest(tag, mac(cap, body)))
    return shape.unpack(body)


def request_frame(cap, slot, pin):
    """Pure reference writer of private server control, not a route API."""
    require(type(slot) is int and 0 <= slot < len(SLOTS))
    body = REQUEST.pack(REQ_MAGIC, slot, cap.nonce, RECEIPT, fixed_bytes(pin, 32))
    return body + mac(cap, body)


def terminal_frame(cap, slot, status, pin):
    require(type(slot) is int and 0 <= slot < len(SLOTS))
    require(type(status) is int and status in (OK, EXIT, TIMEOUT, REFUSED))
    body = TERMINAL.pack(TERM_MAGIC, slot, status, cap.nonce, fixed_bytes(pin, 32))
    return body + mac(cap, body)


@dataclass(frozen=True)
class Cleanup:
    """Evidence interface only: future supervisor must establish independently."""
    group_drained: bool
    artifact_pins_unchanged: bool
    private_stage_removed: bool
    stderr_empty: bool
    return_code: int
    deadline_kill: bool = False

    def valid(self):
        return (all(type(v) is bool for v in (self.group_drained, self.artifact_pins_unchanged,
                    self.private_stage_removed, self.stderr_empty, self.deadline_kill))
                and type(self.return_code) is int and -255 <= self.return_code <= 255)


@dataclass(frozen=True)
class ServerVerification:
    """Post-terminal assertions from independent native verification.

    This cannot be populated by a route request. No PCM bytes are received by
    the supervisor. This model can only refuse or permit the next *test slot*,
    not independently prove that supplied metadata is true.
    """
    asset: str
    pcm_sha: bytes
    output_bytes: int
    dual_state: bytes
    eof: bool
    exact_pcm: bool
    source_unchanged: bool
    approval_reverified: bool
    client_copy_verified: bool

    def valid(self):
        return (type(self.output_bytes) is int and self.output_bytes == OUTPUT_BYTES
                and type(self.dual_state) is bytes and self.dual_state == STATE
                and type(self.pcm_sha) is bytes and self.pcm_sha == OUTPUT
                and all(v is True for v in (self.eof, self.exact_pcm, self.source_unchanged,
                                             self.approval_reverified, self.client_copy_verified)))


class Slots:
    """One-shot synthetic sequence; failures close the entire sequence.

    Invalid request frames do not consume a slot. Once an exact request was
    accepted, a failed/ambiguous launch or terminal cannot retry that slot.
    """
    def __init__(self, caps, source_id, source_sha, now):
        require(type(caps) is tuple and len(caps) == len(SLOTS)
                and all(type(c) is Capability for c in caps))
        require(len({v for c in caps for v in (c.key, c.nonce)}) == 2 * len(caps))
        require(type(source_sha) is bytes and source_sha == SOURCE)
        self.caps = caps
        self.source = asset_id(source_id)
        self.prior = None
        self.slot = 0
        self.phase = 'idle'
        self.last = clock(now)
        require(self.last <= MAX_CLOCK - OUTER_WALL_NS)
        self.wall_deadline = self.last + OUTER_WALL_NS
        self.pin = None
        self.deadline = None

    def _clock(self, now):
        now = clock(now)
        require(self.last <= now < self.wall_deadline)
        self.last = now
        return now

    def expected_pin(self):
        require(self.slot < len(SLOTS))
        require(self.slot == 0 or self.prior is not None)
        return approval_pin(self.source, self.prior if self.slot else None)

    def authorize(self, raw, now):
        require(self.phase == 'idle' and self.slot < len(SLOTS))
        now = self._clock(now)
        c = self.caps[self.slot]
        magic, slot, nonce, receipt, pin = open_frame(c, raw, REQUEST)
        expected = self.expected_pin()
        require((magic, slot, nonce, receipt, pin) ==
                (REQ_MAGIC, self.slot, c.nonce, RECEIPT, expected))
        require(now + TIMEOUT_NS[self.slot] < self.wall_deadline)
        # From acceptance rather than invocation; never lengthens existing
        # invocation deadline and includes any handoff delay.
        self.deadline = now + TIMEOUT_NS[self.slot]
        self.pin = expected
        self.phase = 'authorized'
        return SLOTS[self.slot]

    def mark_launch(self, now):
        require(self.phase == 'authorized')
        try:
            require(self._clock(now) < self.deadline)
        except ValueError:
            self.phase = 'closed'
            raise
        self.phase = 'running'

    def terminate(self, cleanup, now):
        require(self.phase == 'running')
        self.phase = 'closed'  # any unexpected/ambiguous result is terminal
        now = self._clock(now)
        require(type(cleanup) is Cleanup and cleanup.valid())
        require(cleanup.group_drained and cleanup.artifact_pins_unchanged
                and cleanup.private_stage_removed)
        status = REFUSED
        if self.slot < 2 and now < self.deadline and cleanup.return_code == 0 \
                and cleanup.stderr_empty and not cleanup.deadline_kill:
            status = OK
            self.phase = 'awaiting-terminal'
        elif self.slot == 2 and now < self.deadline and cleanup.return_code == 73 \
                and cleanup.stderr_empty and not cleanup.deadline_kill:
            status = EXIT
            self.phase = 'awaiting-terminal'
        elif self.slot == 3 and self.deadline <= now < self.deadline + TIMEOUT_CLEANUP_NS and cleanup.deadline_kill \
                and cleanup.return_code != 0 and cleanup.stderr_empty:
            status = TIMEOUT
            self.phase = 'awaiting-terminal'
        self.terminal_status = status
        return terminal_frame(self.caps[self.slot], self.slot, status, self.pin)

    def consume_terminal(self, raw, now):
        require(self.phase == 'awaiting-terminal')
        self.phase = 'closed'
        now = self._clock(now)
        c = self.caps[self.slot]
        magic, slot, status, nonce, pin = open_frame(c, raw, TERMINAL)
        require((magic, slot, status, nonce, pin) ==
                (TERM_MAGIC, self.slot, self.terminal_status, c.nonce, self.pin))
        if status != TIMEOUT:
            require(now < self.deadline)
        else:
            require(self.deadline <= now < self.deadline + TIMEOUT_CLEANUP_NS)
        if status == OK:
            self.phase = 'awaiting-independent-verification'
            return 'verify-only'  # never a publication authority
        require(status in (EXIT, TIMEOUT))
        self._advance()
        return 'refused'

    def confirm_copy(self, verification, now):
        require(self.phase == 'awaiting-independent-verification' and self.slot < 2)
        self.phase = 'closed'
        self._clock(now)
        # Native verification may occur after the worker deadline; it is not
        # another launch or pipe transaction. The fixed outer QA wall applies.
        require(type(verification) is ServerVerification and verification.valid())
        aid = asset_id(verification.asset)
        require(aid not in (self.source, self.prior))
        if self.slot == 0:
            # Actual binding provenance is an external blocker: future
            # fixture observer must prove prior receipt + decoded exact PCM.
            self.prior = aid
        self._advance()

    def abort(self):
        self.phase = 'closed'

    def _advance(self):
        self.slot += 1
        self.phase = 'idle' if self.slot < len(SLOTS) else 'closed'
        self.pin = None
        self.deadline = None
