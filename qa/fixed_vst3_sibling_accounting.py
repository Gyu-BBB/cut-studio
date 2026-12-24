"""Pure one-session aggregate accounting candidate, not a process supervisor.

All rows, leader pins, timestamps and scratch metrics must come from a future
trusted actual sampler. No ps, process launch, signals or filesystem access.
Use the existing guard's exact checks; do not claim this is a verified real
multi-root process sampler.
"""
from dataclasses import dataclass
import math
from chunk_export_resource_guard import enforce


def require(value):
    if not value:
        raise ValueError('SIBLING_OWNERSHIP_UNVERIFIED')


def uint(value):
    return type(value) is int and value >= 0


@dataclass(frozen=True)
class Identity:
    pid: int
    uid: int
    started: int  # opaque trusted generation/start pin; no actual ps parsing

    def valid(self):
        return uint(self.pid) and uint(self.uid) and uint(self.started)


@dataclass(frozen=True)
class Row:
    identity: Identity
    parent: int
    group: int
    session: int
    rss_kib: int
    cpu: float
    nice: int
    comm: str
    live: bool

    def valid(self):
        return (type(self.identity) is Identity and self.identity.valid()
                and all(uint(v) for v in (self.parent, self.group, self.session, self.rss_kib))
                and type(self.cpu) in (int, float) and math.isfinite(self.cpu) and self.cpu >= 0
                and type(self.nice) is int
                and type(self.comm) is str and bool(self.comm)
                and type(self.live) is bool)


class Session:
    """Only the exact supervisor-owned session and its explicit sibling roots.

    Do not equate arbitrary group membership with ownership. Parentage and
    generation pins must agree. An unexpected direct child or escaped process
    refuses the sample. Real root generation pins and race-free observations
    are not provided here and are mandatory before any actual launch.
    """
    def __init__(self, supervisor, outside_pid, outside_group):
        require(type(supervisor) is Identity and supervisor.valid()
                and uint(outside_pid) and uint(outside_group)
                and supervisor.pid > 1 and supervisor.pid not in (outside_pid, outside_group))
        self.root = supervisor
        self.parent = outside_pid
        self.server = None
        self.worker = None
        self.known = {supervisor.pid: supervisor}
        self.branch = {supervisor.pid: 'root'}
        self.last_members = {supervisor.pid}

    def _bind(self, identity, role):
        require(type(identity) is Identity and identity.valid()
                and identity.uid == self.root.uid and identity.pid > 1 and identity.pid not in self.known)
        self.known[identity.pid] = identity
        self.branch[identity.pid] = role

    def bind_server(self, identity):
        require(self.server is None and self.worker is None)
        self._bind(identity, 'server')
        self.server = identity

    def bind_worker(self, identity):
        require(self.server is not None and self.worker is None)
        self._bind(identity, 'worker')
        self.worker = identity

    def _rows(self, rows):
        require(type(rows) is tuple and bool(rows)
                and all(type(r) is Row and r.valid() for r in rows))
        by_pid = {r.identity.pid: r for r in rows}
        require(len(by_pid) == len(rows))
        # Known PID reuse or identity drift never converts it into an outside
        # worker, and never grants ownership of the replacement process.
        for pid, pin in self.known.items():
            if pid in by_pid:
                require(by_pid[pid].identity == pin)
        r = by_pid.get(self.root.pid)
        require(r is not None and r.identity == self.root and r.live and r.parent == self.parent
                and r.group == r.session == self.root.pid)
        return by_pid

    def observe(self, rows, *, allow_missing_server=False, allow_missing_worker=False):
        """Returns exact reconciled member map only after full validation."""
        require(type(allow_missing_server) is bool and type(allow_missing_worker) is bool)
        by_pid = self._rows(rows)
        root = self.root.pid
        members = {pid: r for pid, r in by_pid.items() if r.group == root or r.session == root}
        require(all(r.group == r.session == root and r.identity.uid == self.root.uid for r in members.values()))
        # Any previously verified process still present must remain in the
        # exact session. Reparenting, escaping or detachment refuses.
        require(all(pid in members for pid in self.known if pid in by_pid))
        declared = {}
        for pin, role, missing in ((self.server, 'server', allow_missing_server),
                                   (self.worker, 'worker', allow_missing_worker)):
            if pin is None:
                continue
            r = members.get(pin.pid)
            require((r is None and missing) or (r is not None and r.identity == pin and r.parent == root))
            if r is not None:
                if role == 'server' and not allow_missing_server:
                    require(r.live)
                declared[pin.pid] = role
        # Only those two exact direct child roots are permitted.
        require({pid for pid, r in members.items() if r.parent == root} == set(declared))
        # Server may spawn its existing bounded media children; worker's
        # original strict profile does not permit process-fork.
        assigned = {root: 'root', **declared}
        unresolved = set(members) - set(assigned)
        while unresolved:
            before = len(unresolved)
            for pid in tuple(unresolved):
                r = members[pid]
                if r.parent in assigned:
                    require(assigned[r.parent] == 'server')
                    assigned[pid] = 'server'
                    unresolved.remove(pid)
            require(len(unresolved) < before)
        for pid, role in assigned.items():
            if pid in self.branch:
                require(self.branch[pid] == role)
        # An observed parent may not send a child into a different session,
        # even if that new child's PID was not already known.
        require(all(pid in members for pid, r in by_pid.items() if r.parent in members))
        # Update pins only after all checks have passed.
        self.known.update({pid: r.identity for pid, r in members.items()})
        self.branch.update(assigned)
        self.last_members = set(members)
        return by_pid, members

    def measure(self, rows, *, free_percent, disk_gib, stage_bytes, max_file_bytes):
        by_pid, members = self.observe(rows)
        outside = [r for pid, r in by_pid.items() if pid not in members]
        sample = {
            'outsideCPU': round(sum(r.cpu for r in outside)),
            'freePercent': free_percent,
            'rssMiB': sum(r.rss_kib for r in members.values()) / 1024,
            'outsideWorkers': any(r.comm in ('ffmpeg', 'ffprobe') for r in outside),
            'childNice': min(r.nice for r in members.values()),
            'diskGiB': disk_gib,
            'stageBytes': stage_bytes,
            'maxStageFileBytes': max_file_bytes,
        }
        # Same active guard thresholds for the *entire* owned session.
        enforce(sample, False)
        return sample

    def retire_worker(self, rows):
        require(self.worker is not None)
        by_pid, _ = self.observe(rows, allow_missing_worker=True)
        require(all(pid not in by_pid for pid, role in self.branch.items() if role == 'worker'))
        self.worker = None

    def retire_server(self, rows):
        require(self.server is not None and self.worker is None)
        by_pid, _ = self.observe(rows, allow_missing_server=True)
        require(all(pid not in by_pid for pid, role in self.branch.items() if role == 'server'))
        self.server = None

    def drained_except_supervisor(self, rows):
        require(self.server is None and self.worker is None)
        _, members = self.observe(rows)
        require(set(members) == {self.root.pid})
        # The actual outside owner must still prove supervisor termination,
        # marker absence and cleanup separately.
        return True
