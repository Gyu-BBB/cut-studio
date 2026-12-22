"""GFX-07: one RGB change in a saved two-target native still-image group."""
from uuid import uuid4

from adjustment_layers import normalize,supported
from clip_opacity_edit import ordinary_visual_error
from edit_preflight import _index
from edit_split_copy import _reserved_ids
from mcp_read_store import REVISION,ReadFault,_id,snapshot_revision
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result


def checked(project_id,owner_track_id,first_target_id,second_target_id,red,green,blue,expected_revision):
    for item in (project_id,owner_track_id,first_target_id,second_target_id):_id(item)
    if len({owner_track_id,first_target_id,second_target_id})!=3:
        raise ReadFault('GROUP_RGB_DUPLICATE_TRACK')
    if any(type(v) is not int or not -64<=v<=64 for v in (red,green,blue)):
        raise ReadFault('GROUP_RGB_INVALID_AMOUNT')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


def _plan(store,project_id,owner_id,targets,rgb,revision):
    summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=revision:raise ReadFault('REVISION_MISMATCH')
    tracks=_index(project.get('tracks'),4,4)
    clips=_index(project.get('clips'),3,3)
    assets=_index(project.get('assets'),3,3)
    if not tracks or not clips or not assets or not set([owner_id,*targets])<=tracks.keys():
        raise ReadFault('GROUP_RGB_UNSUPPORTED_PROJECT')
    try:doc=normalize(project.get('trackColorAdjustment'),tracks,color=True)
    except ValueError:raise ReadFault('GROUP_RGB_UNAVAILABLE') from None
    if (doc['version']!=3 or doc.get('includeVideo') or doc['enabled'] is not True
        or project.get('trackAdjustment') or doc['ownerId']!=owner_id
        or tuple(doc['targetIds'])!=targets):
        raise ReadFault('GROUP_RGB_SCOPE_MISMATCH')
    order=list(tracks)
    if doc['targetIds']!=[tid for tid in reversed(order[:order.index(owner_id)]) if tid in targets]:
        raise ReadFault('GROUP_RGB_SCOPE_MISMATCH')
    if any(tracks[t].get('muted') or tracks[t].get('locked') for t in (owner_id,*targets)):
        raise ReadFault('GROUP_RGB_TRACK_UNAVAILABLE')
    if doc['rgb']==list(rgb):raise ReadFault('GROUP_RGB_NO_CHANGE')
    if any(round(value*10000)/10000!=value for value in doc['bounds']):
        raise ReadFault('GROUP_RGB_BOUNDS_UNSUPPORTED')
    projected={k:v for k,v in project.items() if k not in ('trackAdjustment','trackColorAdjustment')}
    seen=set(); used_assets=set()
    for clip in clips.values():
        tid=clip.get('trackId');aid=clip.get('assetId')
        if type(tid) is not str or type(aid) is not str:
            raise ReadFault('GROUP_RGB_COMPOSITE_UNSUPPORTED')
        track=tracks.get(tid);asset=assets.get(aid)
        if (not track or not asset or clip.get('kind')!='image' or tid==owner_id or tid in seen or track.get('muted')
            or not supported(asset) or asset.get('hasAudio') is not False or asset.get('nativeHdr10')
            or aid in used_assets or type(asset.get('name')) is not str or not asset['name'].lower().endswith('.png')
            or (isinstance(asset.get('sourceColor'),dict) and asset['sourceColor'].get('color_transfer') in ('smpte2084','arib-std-b67'))
            or clip.get('maskInvert') or clip.get('maskFeather') or clip.get('maskSourceSpan')
            or clip.get('transition') is not None
            or asset.get('previewUrl') or asset.get('colorConversion') or asset.get('url')!='/media/'+aid
            or ordinary_visual_error(projected,clip,track,clips,assets,kinds=('image',))):
            raise ReadFault('GROUP_RGB_COMPOSITE_UNSUPPORTED')
        seen.add(tid);used_assets.add(aid)
    if not set(targets)<=seen:raise ReadFault('GROUP_RGB_TARGET_MISSING')
    result={'ok':True,'kind':'group_rgb_preview','projectId':project_id,'revision':revision,
            'ownerTrackId':owner_id,'targetTrackIds':list(doc['targetIds']),'rgb':list(rgb),'filesVerified':False}
    return project,doc,result


def preview_saved(store,project_id,owner_track_id,first_target_id,second_target_id,red,green,blue,expected_revision):
    checked(project_id,owner_track_id,first_target_id,second_target_id,red,green,blue,expected_revision)
    with store._lock:
        return _plan(store,project_id,owner_track_id,(first_target_id,second_target_id),(red,green,blue),expected_revision)[2]


class ApprovedGroupRgbCopyStore(PrivateApprovedCopyPublisher):
    def __init__(self,data_root,approval):
        checked(*approval)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=tuple(approval)
        self._used=False

    def apply(self,project_id,owner_track_id,first_target_id,second_target_id,red,green,blue,expected_revision):
        args=(project_id,owner_track_id,first_target_id,second_target_id,red,green,blue,expected_revision)
        checked(*args)
        if args!=self._approval:raise ReadFault('GROUP_RGB_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            project,doc,plan=_plan(self,project_id,owner_track_id,(first_target_id,second_target_id),(red,green,blue),expected_revision)
            pid=uuid4().hex
            if pid in _reserved_ids(project):raise ReadFault('ID_COLLISION')
            project['id']=pid
            project['trackColorAdjustment']=doc|{'rgb':[red,green,blue]}
            result,payload=_validated_result(plan|{'kind':'group_rgb_copy','projectId':pid,
                'sourceProjectId':project_id,'sourceRevision':expected_revision,
                'revision':snapshot_revision(project),'project':project})
            self._publish(payload,pid,project_id,expected_revision)
            return {k:v for k,v in result.items() if k!='project'}
