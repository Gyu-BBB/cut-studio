"""The GFX-18 native caption-track dialog, as an exact private MCP copy."""
import re
from uuid import uuid4

from edit_preflight import snapshot_revision
from edit_split_copy import _reserved_ids
from mcp_read_store import REVISION,ReadFault,_id
from mcp_split_copy_store import PrivateApprovedCopyPublisher,_validated_result

# Native HTML color inputs commit lowercase six-digit RGB.
COLOR_PATTERN=r'^#[0-9a-f]{6}$'
_INT_FIELDS={'font_size_px':(16,240),'x_percent':(0,100),'y_percent':(0,100),'line_spacing_px':(0,120)}
_FIELDS=_INT_FIELDS.keys()|{'color_hex','alignment'}


def checked(project_id,track_id,style,expected_revision):
    _id(project_id);_id(track_id)
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')
    if (type(style) is not dict or set(style)!=_FIELDS or
        any(type(style[k]) is not int or not lo<=style[k]<=hi for k,(lo,hi) in _INT_FIELDS.items()) or
        type(style['color_hex']) is not str or not re.fullmatch(COLOR_PATTERN,style['color_hex']) or
        type(style['alignment']) is not str or style['alignment'] not in ('left','center','right')):
        raise ReadFault('BAD_CAPTION_STYLE_REQUEST')
    return {'fontSize':style['font_size_px'],'x':style['x_percent']/100,'y':style['y_percent']/100,
            'color':style['color_hex'],'lineSpacing':style['line_spacing_px'],'textAlign':style['alignment']}


def _plan(store,project_id,track_id,style,expected_revision):
    patch=checked(project_id,track_id,style,expected_revision)
    summary,tracks,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    track=next((t for t in project['tracks'] if t['id']==track_id),None)
    if track is None:raise ReadFault('TRACK_NOT_FOUND')
    if track.get('role')!='caption' or track['type']!='visual':raise ReadFault('NOT_CAPTION_TRACK')
    if next(t for t in tracks if t['trackId']==track_id)['locked']:raise ReadFault('TRACK_LOCKED')
    cues=[c for c in project['clips'] if c['trackId']==track_id and c['kind']=='text']
    if not cues:raise ReadFault('CAPTION_TRACK_EMPTY')
    changed=sum(any(c.get(k)!=v for k,v in patch.items()) for c in cues)
    if not changed:raise ReadFault('CAPTION_STYLE_NO_CHANGE')
    return ({'ok':True,'kind':'caption_style_preview','projectId':project_id,'revision':expected_revision,
             'trackId':track_id,'targetStyle':style.copy(),'cueCount':len(cues),'changedCueCount':changed},
            project,cues,patch)


def preview_saved(store,project_id,track_id,style,expected_revision):
    with store._lock:
        return _plan(store,project_id,track_id,style,expected_revision)[0]


class ApprovedCaptionStyleCopyStore(PrivateApprovedCopyPublisher):
    """Apply exactly six native track-style fields without reading any SRT/media files."""
    def __init__(self,data_root,approval):
        project_id,track_id,style,revision=approval
        checked(project_id,track_id,style,revision)
        super().__init__(data_root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._approval=(project_id,track_id,style.copy(),revision)
        self._used=False

    def apply(self,project_id,track_id,style,expected_revision):
        checked(project_id,track_id,style,expected_revision)
        if (project_id,track_id,style,expected_revision)!=self._approval:
            raise ReadFault('CAPTION_STYLE_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            preview,project,cues,patch=_plan(self,project_id,track_id,style,expected_revision)
            pid=uuid4().hex
            if pid in _reserved_ids(project):raise ReadFault('ID_COLLISION')
            project['id']=pid
            for cue in cues:cue.update(patch)
            result,payload=_validated_result(preview|{'kind':'caption_style_copy',
                'sourceProjectId':project_id,'sourceRevision':expected_revision,'projectId':pid,
                'revision':snapshot_revision(project),'project':project})
            self._publish(payload,pid,project_id,expected_revision)
            return {key:value for key,value in result.items() if key!='project'}
