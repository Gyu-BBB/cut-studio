"""Opt-in addresses from one visual track; metadata only. No media access."""
from mcp_read_store import FPS, MAX_SECONDS, REVISION, ProjectStore, _fault, _id, _int

MAX_FRAMES = 16


def _source_frame(clip, asset, offset, fps):
    # Never infer a source offset for time-dependent or replacement sources.
    if (clip.get('ratePercent',100)!=100 or type(clip.get('ratePercent',100)) is not int
            or clip.get('freezeAt') is not None or clip.get('maskShape','none')!='none'
            or any(clip.get(key) for key in ('speedCurve','reverseVideo','frameInterpolation',
                        'stabilization','transition','linkedSource','multicamGroup','maskCompound',
                        'maskKeys','maskFrameEdits','maskSimilarity','trackMatte'))):
        return 'unsupported_clip',None
    if not isinstance(asset,dict) or asset.get('type')!='video':
        return 'source_metadata_unavailable',None
    tag = asset.get('reverseSource')
    if (not isinstance(tag,dict) or type(tag.get('fps')) is not int or tag['fps']!=fps
            or type(tag.get('frames')) is not int or not 1<=tag['frames']<=999_999_999):
        return 'source_metadata_unavailable',None
    if not 0<=offset<tag['frames']:
        return 'source_metadata_out_of_range',None
    return 'source_frame',offset


class FrameSourceAddressStore(ProjectStore):
    """Only the usual pinned project catalog; no media directory or render handle."""

    def get_frame_source_addresses(self,project_id,track_id,frames,expected_revision):
        _id(project_id); _id(track_id)
        if not isinstance(expected_revision,str) or not REVISION.fullmatch(expected_revision):
            _fault('INVALID_REVISION')
        if not isinstance(frames,list) or not 1<=len(frames)<=MAX_FRAMES:
            _fault('INVALID_FRAME_LIST')
        for frame in frames:
            _int(frame,0,MAX_SECONDS*max(FPS),'INVALID_FRAME_LIST')
        if len(set(frames))!=len(frames):
            _fault('INVALID_FRAME_LIST')
        with self._lock:
            summary,tracks,projected,project = self._read(project_id,include_project=True)
        if expected_revision!=summary['revision']:
            _fault('REVISION_MISMATCH')
        fps=summary['fps']
        if any(frame>=summary['durationFrames'] for frame in frames):
            _fault('FRAME_OUTSIDE_TIMELINE')
        track = next((t for t in tracks if t['trackId']==track_id),None)
        if not track or track['type']!='visual':
            _fault('VISUAL_TRACK_UNAVAILABLE')
        source_assets = project.get('assets',[])
        if not isinstance(source_assets,list) or len(source_assets)>500:
            _fault('INVALID_PROJECT')
        assets={}
        for asset in source_assets:
            if not isinstance(asset,dict):_fault('INVALID_PROJECT')
            aid=_id(asset.get('id'))
            if aid in assets:_fault('INVALID_PROJECT')
            assets[aid]=asset
        raw={c['id']:c for c in project['clips']}
        samples=[]
        candidates=[c for c in projected if c['trackId']==track_id]
        for frame in frames:
            row={'timelineFrame':frame,'state':'gap'}
            if track['muted']:
                row['state']='muted'
            else:
                covering=[c for c in candidates if c['startFrame']<=frame<c['endFrameExclusive']]
                if len(covering)>1:
                    row['state']='overlap'
                elif covering:
                    c=covering[0]
                    if c['kind']!='video':
                        row['state']='not_video'
                    else:
                        original=raw[c['clipId']]
                        aid=_id(original.get('assetId'))
                        state,offset=_source_frame(original,assets.get(aid),c['sourceInFrame']+frame-c['startFrame'],fps)
                        row['state']=state
                        if state=='source_frame':
                            row.update(clipId=c['clipId'],sourceFrame=offset)
            samples.append(row)
        return {'schemaVersion':1,'projectId':project_id,'revision':expected_revision,'fps':fps,'trackId':track_id,
                'basis':'saved_source_metadata','mediaOpened':False,'frames':samples}
