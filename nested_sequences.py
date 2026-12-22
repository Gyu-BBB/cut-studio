"""Pure frame-exact model for bounded, linked single-lane sequence units.

This module does not open projects/media and is not wired into app save or
render. Callers supply trusted source frame lengths at the graph's FPS.
"""
from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from hashlib import sha256
import json
import re
from types import MappingProxyType

FPS = frozenset((24, 25, 30, 50, 60))
MAX_BYTES = 128 * 1024
MAX_NODES = 12
MAX_ITEMS = 128
MAX_LANE_ITEMS = 32
MAX_DEPTH = 4
MAX_VISITS = 256
MAX_LEAVES = 180
MAX_SECONDS = 60
MAX_ASSET_FRAMES = 100_000_000

INVALID = '중첩 시퀀스의 목록 또는 프레임 정보가 올바르지 않아요.'
BOUNDS = '중첩 시퀀스 원본 또는 상위 프레임 범위를 넘었어요.'
LINK = '같은 프로젝트 안에 연결 가능한 자식 시퀀스가 없거나 순환 참조가 있어요.'
LIMIT = '중첩 시퀀스 깊이 또는 펼치기 한도를 넘었어요.'
STALE = '편집 전에 시퀀스가 바뀌었어요. 최신 상태를 다시 확인하세요.'
_ID = re.compile(r'[A-Za-z0-9_-]{1,64}')


def _id(value):
    if type(value) is not str or not _ID.fullmatch(value):
        raise ValueError(INVALID)
    return value


def _frames(value, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ValueError(BOUNDS)
    return value


@dataclass(frozen=True, slots=True)
class Item:
    id: str
    kind: str
    ref: str
    start: int
    source: int
    length: int

    def document(self):
        key = 'assetId' if self.kind == 'media' else 'sequenceId'
        return {'id': self.id, 'kind': self.kind, key: self.ref,
                'startFrame': self.start, 'sourceFrame': self.source, 'lengthFrames': self.length}


@dataclass(frozen=True, slots=True)
class Sequence:
    id: str
    duration: int
    items: tuple[Item, ...]

    def document(self):
        return {'id': self.id, 'durationFrames': self.duration, 'items': [i.document() for i in self.items]}


@dataclass(frozen=True, slots=True)
class Graph:
    fps: int
    root_id: str
    nodes: Mapping[str, Sequence]

    def document(self):
        return {'version': 1, 'fps': self.fps, 'rootId': self.root_id,
                'nodes': [n.document() for n in self.nodes.values()]}

    @property
    def revision(self):
        # Local optimistic-concurrency token over canonical frame-domain data.
        canonical = json.dumps(self.document(), sort_keys=True, separators=(',', ':'))
        return sha256(canonical.encode()).hexdigest()


@dataclass(frozen=True, slots=True)
class Leaf:
    asset_id: str
    start_frame: int
    source_frame: int
    length_frames: int
    instance_path: tuple[str, ...]


def _node(raw, limit):
    if (type(raw) is not dict or set(raw) != {'id', 'durationFrames', 'items'}
            or type(raw['items']) is not list or len(raw['items']) > MAX_LANE_ITEMS):
        raise ValueError(INVALID)
    id_ = _id(raw['id'])
    duration = _frames(raw['durationFrames'], 1, limit)
    items = []
    seen = set()
    for item in raw['items']:
        if type(item) is not dict or item.get('kind') not in ('media', 'sequence'):
            raise ValueError(INVALID)
        kind = item['kind']
        ref = 'assetId' if kind == 'media' else 'sequenceId'
        if set(item) != {'id', 'kind', 'startFrame', 'sourceFrame', 'lengthFrames', ref}:
            raise ValueError(INVALID)
        ident = _id(item['id'])
        if ident in seen:
            raise ValueError(INVALID)
        seen.add(ident)
        start = _frames(item['startFrame'], 0, duration-1)
        length = _frames(item['lengthFrames'], 1, duration-start)
        source = _frames(item['sourceFrame'], 0, MAX_ASSET_FRAMES-length)
        items.append(Item(ident, kind, _id(item[ref]), start, source, length))
    items.sort(key=lambda i: (i.start, i.id))
    if any(a.start+a.length > b.start for a,b in zip(items,items[1:])):
        raise ValueError(BOUNDS)
    return Sequence(id_, duration, tuple(items))


def parse(document, media_frames):
    """Validate and fully copy an in-memory graph; no paths, I/O or side effects."""
    if (type(document) is not dict or set(document) != {'version','fps','rootId','nodes'}
            or type(document['version']) is not int or document['version'] != 1
            or type(document['fps']) is not int or document['fps'] not in FPS
            or type(document['nodes']) is not list or not 1 <= len(document['nodes']) <= MAX_NODES
            or not isinstance(media_frames, Mapping)):
        raise ValueError(INVALID)
    fps = document['fps']
    root = _id(document['rootId'])
    nodes = {}
    total = 0
    for raw in document['nodes']:
        n = _node(raw, MAX_SECONDS*fps)
        total += len(n.items)
        if total > MAX_ITEMS:
            raise ValueError(LIMIT)
        if n.id in nodes:
            raise ValueError(INVALID)
        nodes[n.id] = n
    if root not in nodes:
        raise ValueError(LINK)
    for n in nodes.values():
        for item in n.items:
            if item.kind == 'sequence':
                child = nodes.get(item.ref)
                if child is None:
                    raise ValueError(LINK)
                available = child.duration
            else:
                available = media_frames.get(item.ref)
                if type(available) is not int or not 1 <= available <= MAX_ASSET_FRAMES:
                    raise ValueError(INVALID)
            if item.source+item.length > available:
                raise ValueError(BOUNDS)
    visiting = set()
    depths = {}
    def depth(id_):
        if id_ in visiting:
            raise ValueError(LINK)
        if id_ not in depths:
            visiting.add(id_)
            depths[id_] = 1 + max((depth(it.ref) for it in nodes[id_].items if it.kind=='sequence'), default=0)
            visiting.remove(id_)
        return depths[id_]
    if depth(root)>MAX_DEPTH:
        raise ValueError(LIMIT)
    if set(depths)!=set(nodes):
        raise ValueError(LINK)
    graph = Graph(fps, root, MappingProxyType(dict(sorted(nodes.items()))))
    resolve(graph)  # Fail closed even before a caller requests a render plan.
    return graph


def parse_json(data, media_frames):
    if type(data) is not bytes or not 1 <= len(data) <= MAX_BYTES:
        raise ValueError(LIMIT)
    def distinct(entries):
        pairs = {}
        for k,v in entries:
            if k in pairs:
                raise ValueError(INVALID)
            pairs[k]=v
        return pairs
    def reject(_):
        raise ValueError(INVALID)
    try:
        doc = json.loads(data.decode('utf-8'), object_pairs_hook=distinct, parse_constant=reject)
    except (ValueError,RecursionError) as e:
        raise ValueError(INVALID) from e
    return parse(doc,media_frames)


def resolve(graph, start_frame=0, end_frame=None):
    """Expand only the selected time window into parent-frame-addressed leaves.

    Empty regions stay empty (no implicit holds). Internal windows are
    half-open; a leaf exactly at a right boundary is not included.
    """
    root = graph.nodes[graph.root_id]
    first = _frames(start_frame,0,root.duration-1)
    end = root.duration if end_frame is None else _frames(end_frame,first+1,root.duration)
    leaves = []
    visits = 0
    def walk(node, lo, hi, at, prefix, depth):
        nonlocal visits
        if depth > MAX_DEPTH:
            raise ValueError(LIMIT)
        for item in node.items:
            left,right=max(lo,item.start),min(hi,item.start+item.length)
            if right<=left:
                continue
            visits+=1
            if visits>MAX_VISITS:
                raise ValueError(LIMIT)
            dest=at+left-lo
            source=item.source+left-item.start
            span=right-left
            route=(*prefix,item.id)
            if item.kind=='sequence':
                walk(graph.nodes[item.ref],source,source+span,dest,route,depth+1)
            else:
                if len(leaves)>=MAX_LEAVES:
                    raise ValueError(LIMIT)
                leaves.append(Leaf(item.ref,dest,source,span,route))
    walk(root,first,end,first,(),1)
    return tuple(leaves)


def replace_child(graph, child_document, expected_revision, media_frames):
    """Prepare a new candidate; shared linked instances see one child edit.

    Stale operations or parent windows made invalid by the replacement
    leave the original graph untouched. Publication is the caller's job.
    """
    if type(expected_revision) is not str or expected_revision!=graph.revision:
        raise ValueError(STALE)
    if type(child_document) is not dict:
        raise ValueError(INVALID)
    id_ = _id(child_document.get('id'))
    if id_==graph.root_id or id_ not in graph.nodes:
        raise ValueError(LINK)
    candidate=graph.document()
    candidate['nodes']=[child_document if n['id']==id_ else n for n in candidate['nodes']]
    return parse(candidate,media_frames)
