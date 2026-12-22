"""Opt-in ordinary-timeline nesting contract; no route or native schema hook.

Only dispatch a projected copy to read-only preview/render consumers. Never
save one as the authoritative project or pass the descriptor to a legacy
reader that does not understand it.
"""
from copy import deepcopy
from dataclasses import dataclass
from hashlib import sha256
import json
import re

import nested_sequences as ns

KEY = 'nestedTimeline'
TRACK = '중첩 클립은 잠그지 않은 일반 시각 트랙 한 개에만 배치할 수 있어요.'
COLLISION = '중첩 클립끼리 또는 같은 트랙의 기존 클립과 겹쳐요.'
OWNER = '현재 프로젝트에 등록된 지원 PNG와 같은 프레임 속도만 사용할 수 있어요.'
UNSUPPORTED = '이 동작은 중첩 타임라인을 변경하거나 내보낼 수 없어요.'
ROOT = '__timeline__'
ID = re.compile(r'[A-Za-z0-9_-]{1,64}')
MAX_INSTANCES = 16
MAX_NODES = 8


def _valid_id(value):
    return type(value) is str and bool(ID.fullmatch(value))


def _frame_bounds(clip, fps):
    start,length=clip.get('start'),clip.get('duration')
    if (type(start) not in (int,float) or type(length) not in (int,float)
            or not 0<=start<=86400 or not 0<length<=86400):
        raise ValueError(ns.BOUNDS)
    return fps*start, fps*(start+length)


def _stable_id(project_id, track, path):
    key=json.dumps([project_id,track,*path],separators=(',',':'))
    return 'nested-leaf-'+sha256(key.encode()).hexdigest()[:32]


@dataclass(frozen=True,slots=True)
class Placement:
    id: str
    track_id: str
    start_frame: int
    source_frame: int
    length_frames: int
    sequence_id: str


@dataclass(frozen=True,slots=True)
class Timeline:
    project_id: str
    track_id: str
    graph: ns.Graph

    @property
    def placements(self):
        return tuple(Placement(i.id,self.track_id,i.start,i.source,i.length,i.ref)
                     for i in self.graph.nodes[ROOT].items)

    @property
    def revision(self):
        return sha256(f'{self.project_id}:{self.track_id}:{self.graph.revision}'.encode()).hexdigest()

    def document(self):
        # JSON cannot contain the derived root; only authoritative children
        # and independently editable parent placements are persisted.
        return {'version':1,'projectId':self.project_id,'fps':self.graph.fps,
                'trackId':self.track_id,'children':[n.document() for k,n in self.graph.nodes.items() if k!=ROOT],
                'instances':[i.document() for i in self.graph.nodes[ROOT].items]}

    def frame(self,target_frame):
        """Resolve one parent frame for preview; a gap returns None."""
        if type(target_frame) is not int or target_frame<0:
            raise ValueError(ns.BOUNDS)
        if target_frame>=self.graph.nodes[ROOT].duration:return None
        leaves=ns.resolve(self.graph,target_frame,target_frame+1)
        return leaves[0] if leaves else None


def parse(project, document, still_ids):
    """Bind to a previously validated ordinary project and detected still IDs.

    still_ids are trusted capabilities from local PNG inspection, not fields
    from the client. Each must also appear in the project-owned media bin.
    """
    if type(document) is not dict or set(document)!={'version','projectId','fps','trackId','children','instances'}:
        raise ValueError(ns.INVALID)
    project_id,fps,track_id=document['projectId'],document['fps'],document['trackId']
    if (type(document['version']) is not int or document['version']!=1
            or not _valid_id(project_id) or project_id!=project.get('id')
            or type(fps) is not int or fps not in ns.FPS or fps!=project.get('fps')):
        raise ValueError(OWNER)
    track=next((t for t in project.get('tracks',()) if t.get('id')==track_id),None)
    if not _valid_id(track_id) or not track or track.get('type')!='visual' or track.get('locked') or track.get('muted'):
        raise ValueError(TRACK)
    children,instances=document['children'],document['instances']
    if (type(children) is not list or not 1<=len(children)<=MAX_NODES
            or any(type(n) is not dict or n.get('id')==ROOT for n in children)
            or type(instances) is not list or not 1<=len(instances)<=MAX_INSTANCES
            or any(type(i) is not dict or i.get('kind')!='sequence' for i in instances)):
        raise ValueError(ns.INVALID)
    ids=set(still_ids)
    available={a['id'] for a in project.get('assets',()) if a.get('id') in ids and a.get('type')=='image'}
    graph=ns.parse({'version':1,'fps':fps,'rootId':ROOT,
                    'nodes':[{'id':ROOT,'durationFrames':ns.MAX_SECONDS*fps,'items':instances},*children]},
                   {i:ns.MAX_SECONDS*fps for i in available})
    root=graph.nodes[ROOT]
    placed={i.id for i in root.items}
    for clip in project.get('clips',()):
        if clip.get('id') in placed:raise ValueError(COLLISION)
        if clip.get('trackId')!=track_id:continue
        left,right=_frame_bounds(clip,fps)
        # Ordinary JSON stores decimal seconds, not integer frames. Only
        # insignificant serialization drift can bridge adjacent boundaries.
        for i in root.items:
            if min(right,i.start+i.length)-max(left,i.start)>1e-8:
                raise ValueError(COLLISION)
    return Timeline(project_id,track_id,graph)


def replace_child(project,timeline,child,expected_revision,still_ids):
    """Prepare one new validated descriptor; leave previous documents intact."""
    if type(expected_revision) is not str or expected_revision!=timeline.revision:
        raise ValueError(ns.STALE)
    if type(child) is not dict or type(child.get('id')) is not str:
        raise ValueError(ns.INVALID)
    known=timeline.graph.nodes.get(child['id'])
    if known is None or known.id==ROOT:raise ValueError(ns.LINK)
    candidate=timeline.document()
    candidate['children']=[child if n['id']==known.id else n for n in candidate['children']]
    return parse(project,candidate,still_ids)


def project_for_render(project,timeline,still_ids):
    """Transient native renderer copy; never persist this output as native."""
    # Rebind to current project state before using any earlier plan.
    timeline=parse(project,timeline.document(),still_ids)
    fps=timeline.graph.fps
    current={c['id'] for c in project.get('clips',())}
    leaves=ns.resolve(timeline.graph)
    projected=[]
    for leaf in leaves:
        ident=_stable_id(timeline.project_id,timeline.track_id,leaf.instance_path)
        if ident in current:raise ValueError(COLLISION)
        current.add(ident)
        projected.append({'id':ident,'trackId':timeline.track_id,'kind':'image',
                          'assetId':leaf.asset_id,'start':leaf.start_frame/fps,
                          'duration':leaf.length_frames/fps})
    last=0
    unmuted={t['id'] for t in project.get('tracks',()) if not t.get('muted')}
    for clip in project.get('clips',()):
        if clip.get('trackId') in unmuted:
            last=max(last,_frame_bounds(clip,fps)[1])
    if leaves:last=max(last,leaves[-1].start_frame+leaves[-1].length_frames)
    if last+1e-8<max(i.start_frame+i.length_frames for i in timeline.placements):
        raise ValueError(ns.BOUNDS)
    output=deepcopy(project)
    output.pop(KEY,None)
    output.setdefault('clips',[]).extend(projected)
    return output
