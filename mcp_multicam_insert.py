"""One bounded native initial multicam switch list; no media decoding."""
import json
import math
from uuid import uuid4

from edit_split_copy import _reserved_ids
import multicam_group
from mcp_read_store import FPS, ProjectStore, REVISION, ReadFault, _id, snapshot_revision
from mcp_split_copy_store import PrivateApprovedCopyPublisher, _validated_result

MAX_PROJECT_FRAME=1800*max(FPS)
MAX_DURATION_FRAMES=120


def checked_plan(plan):
    if (type(plan) is not dict or set(plan)!={'startFrame','durationFrames','angles','switches'}
        or type(plan['startFrame']) is not int or not 0<=plan['startFrame']<MAX_PROJECT_FRAME
        or type(plan['durationFrames']) is not int or not 2<=plan['durationFrames']<=MAX_DURATION_FRAMES
        or type(plan['angles']) is not list or len(plan['angles'])!=2
        or type(plan['switches']) is not list or not 2<=len(plan['switches'])<=3):
        raise ReadFault('INVALID_MULTICAM_INSERT_PLAN')
    seen=set()
    for row in plan['angles']:
        if (type(row) is not dict or set(row)!={'assetId','offsetFrame'} or type(row['offsetFrame']) is not int
            or not 0<=row['offsetFrame']<MAX_PROJECT_FRAME):
            raise ReadFault('INVALID_MULTICAM_INSERT_PLAN')
        aid=_id(row['assetId'])
        if aid in seen:raise ReadFault('INVALID_MULTICAM_INSERT_PLAN')
        seen.add(aid)
    previous=-1
    last_angle=None
    for row in plan['switches']:
        if (type(row) is not dict or set(row)!={'frame','angle'} or type(row['angle']) is not int
            or row['angle'] not in (1,2) or row['angle']==last_angle or type(row['frame']) is not int
            or not previous<row['frame']<plan['durationFrames'] or (previous<0 and row['frame']!=0)):
            raise ReadFault('INVALID_MULTICAM_INSERT_PLAN')
        previous=row['frame']
        last_angle=row['angle']
    return json.dumps(plan,sort_keys=True,separators=(',',':'))


def _arguments(pid,tid,plan,rev):
    _id(pid);_id(tid)
    if not isinstance(rev,str) or not REVISION.fullmatch(rev):
        raise ReadFault('INVALID_MULTICAM_INSERT_REVISION')
    return checked_plan(plan)


def _prepare(store,pid,tid,plan,rev):
    plan=json.loads(_arguments(pid,tid,plan,rev))
    summary,tracks,clips,project=store._read(pid,include_project=True)
    if summary['revision']!=rev:raise ReadFault('REVISION_MISMATCH')
    fps=summary['fps']
    track=next((t for t in tracks if t['trackId']==tid),None)
    if not track or track['type']!='visual' or track['locked'] or track['muted']:
        raise ReadFault('MULTICAM_INSERT_TRACK_UNAVAILABLE')
    raw_track=next(t for t in project['tracks'] if t['id']==tid)
    if raw_track.get('role') in ('caption','adjustment'):
        raise ReadFault('MULTICAM_INSERT_TRACK_UNAVAILABLE')
    start=plan['startFrame']
    end=start+plan['durationFrames']
    if (end>1800*fps or len(clips)+len(plan['switches'])>180
        or any(c['trackId']==tid and c['startFrame']<end and start<c['endFrameExclusive'] for c in clips)):
        raise ReadFault('MULTICAM_INSERT_TRACK_OCCUPIED')
    all_assets=project.get('assets')
    if type(all_assets) is not list or len(all_assets)>500:
        raise ReadFault('MULTICAM_INSERT_ASSETS')
    wanted={angle['assetId'] for angle in plan['angles']}
    by_id={}
    for asset in all_assets:
        if type(asset) is not dict or type(asset.get('id')) is not str:
            raise ReadFault('MULTICAM_INSERT_ASSETS')
        aid=asset['id']
        if aid not in wanted:continue
        duration=asset.get('duration')
        if (aid in by_id or asset.get('type')!='video' or type(asset.get('hasAudio')) is not bool
            or type(duration) not in (int,float) or not math.isfinite(duration) or not 0<duration<=1800):
            raise ReadFault('MULTICAM_INSERT_ASSETS')
        by_id[aid]=asset
    if len(by_id)!=2:
        raise ReadFault('MULTICAM_INSERT_ASSETS')
    group={'version':1,'groupId':'validation-placeholder','fps':fps,'angles':plan['angles']}
    try:group=multicam_group.normalize(group,plan['angles'][0]['assetId'],by_id,fps)
    except ValueError:
        raise ReadFault('MULTICAM_INSERT_SOURCE_RANGE') from None
    capacity=min(math.floor(by_id[a['assetId']]['duration']*fps+1e-7)-a['offsetFrame'] for a in group['angles'])
    if plan['durationFrames']>capacity:raise ReadFault('MULTICAM_INSERT_SOURCE_RANGE')
    public=[]
    native=[]
    for i,change in enumerate(plan['switches']):
        left=change['frame']
        right=plan['switches'][i+1]['frame'] if i+1<len(plan['switches']) else plan['durationFrames']
        angle=group['angles'][change['angle']-1]
        source=angle['offsetFrame']+left
        public.append({'angle':change['angle'],'startFrame':start+left,'endFrameExclusive':start+right,
            'sourceInFrame':source,'sourceOutFrameExclusive':source+right-left})
        native.append({'kind':'video','trackId':tid,'assetId':angle['assetId'],'start':(start+left)/fps,
                       'sourceIn':source/fps,'duration':(right-left)/fps,'volume':1})
    result={'ok':True,'kind':'multicam_insert_preview','projectId':pid,'revision':rev,'trackId':tid,
            'fps':fps,'startFrame':start,'endFrameExclusive':end,'audioRouting':'follow_selected_angle','cuts':public}
    return project,result,group,native


class MulticamInsertPreviewStore(ProjectStore):
    def preview_multicam_insert(self,project_id,track_id,plan,expected_revision):
        with self._lock:
            _,result,_,_=_prepare(self,project_id,track_id,plan,expected_revision)
            if self._read(project_id)[0]['revision']!=expected_revision:
                raise ReadFault('REVISION_MISMATCH')
            return result


class ApprovedMulticamInsertStore(PrivateApprovedCopyPublisher,MulticamInsertPreviewStore):
    def __init__(self,root,approval):
        pid,tid,plan,revision=approval
        self.approval=(pid,tid,_arguments(pid,tid,plan,revision),revision)
        super().__init__(root)
        try:self._ensure_publisher_private()
        except ReadFault:
            self.close()
            raise
        self._used=False

    def apply_approved_multicam_insert_copy(self,project_id,track_id,plan,expected_revision):
        policy=_arguments(project_id,track_id,plan,expected_revision)
        if (project_id,track_id,policy,expected_revision)!=self.approval:
            raise ReadFault('MULTICAM_INSERT_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._ensure_publisher_private()
            source,preview,group,native=_prepare(self,project_id,track_id,json.loads(policy),expected_revision)
            reserved=_reserved_ids(source)
            reserved.update(c['multicamGroup'].get('groupId') for c in source['clips'] if type(c.get('multicamGroup')) is dict
                            and type(c['multicamGroup'].get('groupId')) is str)
            made=[uuid4().hex for _ in range(2+len(native))]
            if len(set(made))!=len(made) or reserved.intersection(made):
                raise ReadFault('ID_COLLISION')
            new,group_id,*clip_ids=made
            source['id']=new
            group['groupId']=group_id
            source['clips'].extend(row|{'id':clip_id,'multicamGroup':group} for row,clip_id in zip(native,clip_ids))
            result,payload=_validated_result(preview|{'kind':'multicam_insert_copy','projectId':new,
                'sourceProjectId':project_id,'sourceRevision':expected_revision,'revision':snapshot_revision(source),
                'groupId':group_id,'createdClipIds':clip_ids,'project':source})
            self._publish(payload,new,project_id,expected_revision)
            return {k:v for k,v in result.items() if k!='project'}
