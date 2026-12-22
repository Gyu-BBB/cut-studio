"""Exact protected native nested structural preflight, with no media access."""
import os
import re
import stat

from edit_preflight import _canonical
from mcp_range_plan_store import _signature
from mcp_read_store import READ_FLAGS, SUFFIX, ProjectStore, ReadFault, _snapshot
from mcp_shot_assembly import _inventory
import nested_preview
import nested_project_store as native
import nested_sequences as graph
import nested_timeline

_NATIVE_REV=re.compile(r'[0-9a-f]{64}')


def _validate(project_id,expected_revision):
    if type(project_id) is not str or not native.OWNED.fullmatch(project_id):
        raise ReadFault('INVALID_NESTED_PROJECT_ID')
    if type(expected_revision) is not str or not _NATIVE_REV.fullmatch(expected_revision):
        raise ReadFault('INVALID_NATIVE_NESTED_REVISION')


def nested_structure(project,ident,expected_revision):
    """Report structural graph validity, never certify physical source assets."""
    try:
        if not native.nested(project) or project.get('id')!=ident:
            raise ReadFault('INVALID_NESTED_PROJECT')
        if native.revision(project)!=expected_revision:raise ReadFault('REVISION_MISMATCH')
        core={k:v for k,v in project.items() if k!=native.KEY}
        summary,_,_,_=_snapshot(_canonical(core),ident,include_project=True)
        if (summary['width'],summary['height'],summary['fps'])!=(1280,720,30):
            raise ReadFault('NESTED_PROFILE_UNSUPPORTED')
        if any(core.get(k) for k in ('trackAdjustment','trackColorAdjustment','trackGroups','audioCrossfades','transitions')):
            raise ReadFault('NESTED_PROJECT_UNSUPPORTED')
        if any(c['kind'] not in ('image','audio') or c['start']+c['duration']>60+1e-8 for c in core['clips']):
            raise ReadFault('NESTED_PROJECT_UNSUPPORTED')
        assets=_inventory(core)
        if len(assets)>32:raise ReadFault('NESTED_ASSET_COUNT_LIMIT')
        # Eligibility hints must come from already saved project asset rows,
        # not from a caller-provided allowlist. This is intentionally not the
        # physical PNG capability list produced by native materialize().
        hints={a['id'] for a in assets if a.get('type')=='image' and a.get('hasAudio') is False
            and all(type(a.get(k)) is int and 1<=a[k]<=4096 for k in ('width','height'))}
        if any(c['kind']=='image' and c.get('assetId') not in hints for c in core['clips']):
            raise ReadFault('NESTED_SOURCE_METADATA_UNSUPPORTED')
        audio={a['id'] for a in assets if a.get('type')=='audio'}
        if any(c['kind']=='audio' and c.get('assetId') not in audio for c in core['clips']):
            raise ReadFault('NESTED_SOURCE_METADATA_UNSUPPORTED')
        native_timeline=nested_timeline.parse(core,project[native.KEY],hints)
        if any(t['id']==native_timeline.track_id and t.get('role') for t in core['tracks']):
            raise ReadFault('NESTED_TRACK_UNSUPPORTED')
        leaves=graph.resolve(native_timeline.graph)
        placements=[{'startFrame':p.start_frame,'endFrameExclusive':p.start_frame+p.length_frames,
                     'sourceInFrame':p.source_frame,'sourceOutFrameExclusive':p.source_frame+p.length_frames}
                    for p in native_timeline.placements]
    except ReadFault:
        raise
    except (ValueError,TypeError,KeyError,RecursionError,OverflowError):
        raise ReadFault('NESTED_GRAPH_INVALID') from None
    return {'schemaVersion':1,'projectId':ident,'revision':expected_revision,
            'graphRevision':native_timeline.revision,'scope':'protected_native_structure_only','fps':summary['fps'],
            'ordinaryClipCount':summary['clipCount'],'childSequenceCount':len(native_timeline.graph.nodes)-1,
            'placementCount':len(placements),'resolvedLeafCount':len(leaves),
            'maximumExpandedLeafDepth':max((len(leaf.instance_path)-1 for leaf in leaves),default=0),
            'placements':placements,'physicalSourcesChecked':False}


class ProtectedNestedStructureStore(ProjectStore):
    def __init__(self,data_root,scope):
        _validate(*scope)
        super().__init__(data_root)
        self._scope=scope

    def inspect_native_nested_structure(self,project_id,expected_revision):
        _validate(project_id,expected_revision)
        if (project_id,expected_revision)!=self._scope:raise ReadFault('NESTED_STRUCTURE_OUTSIDE_SCOPE')
        with self._lock:
            try:
                name=project_id+SUFFIX
                handle=os.open(name,READ_FLAGS,dir_fd=self._fd)
                with os.fdopen(handle,'rb') as stream:
                    before=os.fstat(stream.fileno())
                    if (not stat.S_ISREG(before.st_mode) or before.st_nlink!=1
                        or not 0<before.st_size<=graph.MAX_BYTES):
                        raise ReadFault('NESTED_PROJECT_UNAVAILABLE')
                    raw=stream.read(graph.MAX_BYTES+1)
                    after=os.fstat(stream.fileno())
                if (len(raw)!=before.st_size or _signature(before)!=_signature(after)
                    or _signature(os.stat(name,dir_fd=self._fd,follow_symlinks=False))!=_signature(before)):
                    raise ReadFault('NESTED_PROJECT_CHANGED_DURING_READ')
            except OSError:raise ReadFault('NESTED_PROJECT_UNAVAILABLE') from None
            try:project=nested_preview.read_request(raw)
            except (ValueError,TypeError,RecursionError,OverflowError):
                raise ReadFault('INVALID_NESTED_PROJECT') from None
            return nested_structure(project,project_id,expected_revision)
