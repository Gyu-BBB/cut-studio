"""Read-only native manual multicam alignment for one approved saved group."""
import math

import multicam_group
from mcp_read_store import ProjectStore, REVISION, ReadFault, _id

MAX_ANGLES=4
MAX_CUTS=12


class ApprovedMulticamAlignmentStore(ProjectStore):
    def __init__(self,root,approval):
        pid,group,revision=approval
        _id(pid)
        _id(group)
        if not isinstance(revision,str) or not REVISION.fullmatch(revision):
            raise ReadFault('INVALID_MULTICAM_ALIGNMENT_APPROVAL')
        super().__init__(root)
        self.approval=approval

    def get_approved_multicam_alignment(self,project_id,group_id,expected_revision):
        if (project_id,group_id,expected_revision)!=self.approval:
            raise ReadFault('MULTICAM_ALIGNMENT_NOT_APPROVED')
        with self._lock:
            summary,tracks,clips,project=self._read(project_id,include_project=True)
            if summary['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            result=_alignment(group_id,summary['fps'],tracks,clips,project)
            if self._read(project_id)[0]['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            return result


def _alignment(group_id,fps,tracks,clips,project,*,picture_volume=1):
    assets=project.get('assets',[])
    if not isinstance(assets,list) or len(assets)>500:
        raise ReadFault('MULTICAM_ALIGNMENT_SCOPE')
    by_asset={}
    for asset in assets:
        if not isinstance(asset,dict):
            raise ReadFault('MULTICAM_ALIGNMENT_SCOPE')
        ident=_id(asset.get('id'))
        duration=asset.get('duration')
        if (ident in by_asset or type(duration) not in (int,float) or not math.isfinite(duration)
            or not 0<duration<=10**7):
            raise ReadFault('MULTICAM_ALIGNMENT_SCOPE')
        by_asset[ident]=asset

    raw_by_id={clip['id']:clip for clip in project['clips']}
    matched=[]
    group=None
    for clip in clips:
        raw=raw_by_id[clip['clipId']]
        candidate=raw.get('multicamGroup')
        if not isinstance(candidate,dict) or candidate.get('groupId')!=group_id:
            continue
        if (len(matched)>=MAX_CUTS or clip['kind']!='video' or raw.get('volume',1)!=picture_volume
            or raw.get('ratePercent',100)!=100 or raw.get('freezeAt') is not None
            or any(raw.get(k) for k in ('speedCurve','reverseVideo','audioDetached','avPeerId','audioFromVideo','avOriginId'))):
            raise ReadFault('MULTICAM_ALIGNMENT_SCOPE')
        try:normalized=multicam_group.normalize(candidate,raw.get('assetId'),by_asset,fps)
        except (ValueError,TypeError,KeyError):
            raise ReadFault('MULTICAM_ALIGNMENT_SCOPE') from None
        if group is not None and group!=normalized:
            raise ReadFault('MULTICAM_ALIGNMENT_INCONSISTENT')
        group=normalized
        matched.append((clip,raw['assetId']))

    if not matched:
        raise ReadFault('MULTICAM_ALIGNMENT_GROUP_NOT_FOUND')
    assert group is not None
    first=matched[0][0]
    start=first['startFrame']
    track_id=first['trackId']
    track=next(t for t in tracks if t['trackId']==track_id)
    if track['type']!='visual' or track['muted']:
        raise ReadFault('MULTICAM_ALIGNMENT_SCOPE')
    angles=[{'angle':i+1,'offsetFrame':row['offsetFrame'],
             'sourceFrameLimit':math.floor(by_asset[row['assetId']]['duration']*fps+1e-7)}
            for i,row in enumerate(group['angles'])]
    if len(angles)>MAX_ANGLES:raise ReadFault('MULTICAM_ALIGNMENT_SCOPE')
    by_angle={row['assetId']:angles[i] for i,row in enumerate(group['angles'])}
    shared=min(a['sourceFrameLimit']-a['offsetFrame'] for a in angles)
    end=start
    cuts=[]
    for clip,asset_id in matched:
        angle=by_angle[asset_id]
        timeline_in=clip['startFrame']
        timeline_out=clip['endFrameExclusive']
        source_in=clip['sourceInFrame']
        source_out=source_in+clip['durationFrames']
        if (clip['trackId']!=track_id or timeline_in!=end or timeline_out>start+shared
            or source_in!=angle['offsetFrame']+timeline_in-start or source_out>angle['sourceFrameLimit']):
            raise ReadFault('MULTICAM_ALIGNMENT_INCONSISTENT')
        cuts.append({'angle':angle['angle'],'startFrame':timeline_in,'endFrameExclusive':timeline_out,
                     'sourceInFrame':source_in,'sourceOutFrameExclusive':source_out})
        end=timeline_out
    member_ids={clip['clipId'] for clip,_ in matched}
    if any(c['clipId'] not in member_ids and c['trackId']==track_id and c['startFrame']<end
           and c['endFrameExclusive']>start for c in clips):
        raise ReadFault('MULTICAM_ALIGNMENT_SCOPE')
    return {'kind':'approved_multicam_alignment','fps':fps,'groupStartFrame':start,
            'groupEndFrameExclusive':end,'sharedCapacityFrames':shared,'angles':angles,'cuts':cuts,
            'basis':'saved_native_multicam_offsets'}
