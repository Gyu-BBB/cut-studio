"""MED-10 bounded approved source MP4 timing-table map. No media decoding."""
from bisect import bisect_right
from fractions import Fraction
import hashlib
import os
from pathlib import Path
import stat
import struct
import tempfile

from mcp_approved_render import _copy_bytes,_private
from mcp_approved_video_import import DIGEST
from mcp_range_plan_store import _ordinary,_signature,_source_metadata,_technical_fields
from mcp_read_store import MAX_SECONDS,READ_FLAGS,REVISION,ProjectStore,ReadFault,_id,SUFFIX
from mp4_source_clock import read_clock
import source_technical

MAX_BYTES=8*1024**2
MAX_SOURCE_SECONDS=30
MAX_QUERY=8


def _owned(info):
    return _ordinary(info) and info.st_uid==os.geteuid() and not info.st_mode&(stat.S_IWGRP|stat.S_IWOTH)


def source_map(clock,clip,fps,query):
    if (clock['trackCount']!=2 or [x['handler'] for x in clock['tracks']] not in (['vide','soun'],['soun','vide'])):
        raise ReadFault('VFR_FRAME_MAP_UNSUPPORTED_CLOCK')
    v=next(x for x in clock['tracks'] if x['handler']=='vide')
    pts=v['pts'];timescale=v['mediaTimescale']
    duration=(Fraction(sum(d for d,_ in v['edits']),clock['movieTimescale']) if v['edits']
              else Fraction(v['mediaDuration'],timescale))
    if (not 0<duration<=MAX_SOURCE_SECONDS or not 2<=len(pts)<=1800
        or pts[0]<0 or pts[-1]>=duration or any(a>=b for a,b in zip(pts,pts[1:]))):
        raise ReadFault('VFR_FRAME_MAP_UNSUPPORTED_CLOCK')
    intervals={b-a for a,b in zip(pts,pts[1:])}
    if len(intervals)<2:raise ReadFault('VFR_FRAME_MAP_VARIABLE_REQUIRED')
    points=[]
    for frame in query:
        t=Fraction(clip['sourceInFrame']+frame-clip['startFrame'],fps)
        i=bisect_right(pts,t)-1
        if i<0 or t>=duration:raise ReadFault('VFR_FRAME_MAP_OUTSIDE_VIDEO_CLOCK')
        points.append({'timelineFrame':frame,'sourceTime':str(t),'sourceFrameIndex':i,
                       'videoPts':str(pts[i]),'videoNext':str(pts[i+1] if i+1<len(pts) else duration)})
    return {'kind':'approved_vfr_frame_map','fps':fps,'videoPresentationSamples':len(pts),
            'videoInitialOffset':str(pts[0]),'videoDuration':str(duration),
            'variableIntervals':True,'points':points,'sourceDigestVerified':True,
            'containerTimingOnly':True,'mediaDecoded':False,'audioSyncCertified':False,
            'physicalContactGroundTruth':False,'renderSubmitted':False}


class ApprovedVFRFrameMapStore(ProjectStore):
    def __init__(self,root,approval):
        pid,cid,aid,rev,digest=approval
        for ident in (pid,cid,aid):_id(ident)
        if type(rev) is not str or not REVISION.fullmatch(rev) or type(digest) is not str or not DIGEST.fullmatch(digest):
            raise ReadFault('INVALID_VFR_FRAME_MAP_APPROVAL')
        super().__init__(root,pin_media=True)
        try:self._privacy()
        except ReadFault:self.close();raise
        self._approval=tuple(approval)

    def _privacy(self):
        if not _private(self._fd) or not _private(self._media_fd):
            raise ReadFault('VFR_FRAME_MAP_ROOT_NOT_PRIVATE')

    def _stage(self,asset,digest,target):
        aid=asset['id'];fd=self._media_fd;name=aid+'.mp4';side=aid+'.json'
        side_before=os.stat(side,dir_fd=fd,follow_symlinks=False)
        if not _owned(side_before):raise ReadFault('VFR_FRAME_MAP_SOURCE_UNAVAILABLE')
        row=_source_metadata(fd,aid)
        tech=source_technical.validated(row.get('sourceTechnical'))
        if (_technical_fields(asset)!=_technical_fields(row) or row.get('sourceTechnical')!=asset.get('sourceTechnical')
            or tech is None or (tech['container'],tech['videoCodec'],tech['clockStatus'],tech['audioTrackCount'],tech['audioCodecs'])
                !=('mp4','h264','timescale_reported',1,['aac'])
            or row['type']!='video' or not row['hasAudio'] or not 0<row['duration']<=MAX_SOURCE_SECONDS
            or row.get('filename')!=name or any(o.get(k) for o in (asset,row) for k in
                ('previewFilename','previewUrl','colorConversion','nativeHdr10'))):
            raise ReadFault('VFR_FRAME_MAP_SOURCE_UNSUPPORTED')
        before=os.stat(name,dir_fd=fd,follow_symlinks=False)
        if not _owned(before) or before.st_size>MAX_BYTES:raise ReadFault('VFR_FRAME_MAP_SOURCE_UNAVAILABLE')
        with os.fdopen(os.open(name,READ_FLAGS,dir_fd=fd),'rb') as src,target.open('xb') as dest:
            if _signature(os.fstat(src.fileno()))!=_signature(before):raise ReadFault('VFR_FRAME_MAP_SOURCE_CHANGED')
            _copy_bytes(src,dest,before.st_size,MAX_BYTES)
            if _signature(os.fstat(src.fileno()))!=_signature(before):raise ReadFault('VFR_FRAME_MAP_SOURCE_CHANGED')
        if (_signature(os.stat(name,dir_fd=fd,follow_symlinks=False))!=_signature(before)
            or _signature(os.stat(side,dir_fd=fd,follow_symlinks=False))!=_signature(side_before)):
            raise ReadFault('VFR_FRAME_MAP_SOURCE_CHANGED')
        with target.open('rb') as stream:
            h=hashlib.sha256()
            for block in iter(lambda:stream.read(65536),b''):h.update(block)
            if h.hexdigest()!=digest:raise ReadFault('VFR_FRAME_MAP_DIGEST_MISMATCH')
        return before,side_before,row

    def inspect_approved_vfr_frame_map(self,project_id,clip_id,asset_id,expected_revision,query_frames):
        pid,cid,aid,rev,digest=self._approval
        if (project_id,clip_id,asset_id,expected_revision)!=(pid,cid,aid,rev):
            raise ReadFault('VFR_FRAME_MAP_NOT_APPROVED')
        if (type(query_frames) is not list or not 1<=len(query_frames)<=MAX_QUERY
            or any(type(x) is not int for x in query_frames) or query_frames!=sorted(set(query_frames))):
            raise ReadFault('INVALID_VFR_FRAME_MAP_QUERY')
        with self._lock:
            self._privacy()
            try:
                project_before=os.stat(pid+SUFFIX,dir_fd=self._fd,follow_symlinks=False)
                if not _owned(project_before):raise ReadFault('VFR_FRAME_MAP_PROJECT_UNAVAILABLE')
                summary,_,clips,project=self._read(pid,include_project=True)
                if summary['revision']!=rev:raise ReadFault('REVISION_MISMATCH')
                raw=[c for c in project['clips'] if c['id']==cid]
                canonical=[c for c in clips if c['clipId']==cid]
                assets=[a for a in project.get('assets',[]) if type(a) is dict and a.get('id')==aid]
                if (len(raw)!=1 or len(canonical)!=1 or len(assets)!=1 or canonical[0]['kind']!='video'
                    or raw[0].get('assetId')!=aid or raw[0].get('ratePercent',100)!=100
                    or raw[0].get('freezeAt') is not None or any(raw[0].get(k) for k in
                        ('reverseVideo','speedCurve','frameInterpolation','audioDetached','avPeerId','avOriginId'))
                    or not all(canonical[0]['startFrame']<=f<canonical[0]['endFrameExclusive'] for f in query_frames)):
                    raise ReadFault('VFR_FRAME_MAP_CLIP_SCOPE')
                with tempfile.TemporaryDirectory(prefix='cut-mcp-vfr-frame-map-') as folder:
                    target=Path(folder)/'source.mp4'
                    before,side_before,row=self._stage(assets[0],digest,target)
                    clock=read_clock(target,exact=True,max_samples=2000)
                    if abs(float(Fraction(clock['movieDuration'],clock['movieTimescale']))-row['duration'])>1e-5:
                        raise ReadFault('VFR_FRAME_MAP_METADATA_MISMATCH')
                    result=source_map(clock,canonical[0],summary['fps'],query_frames)
                self._privacy()
                if (self._read(pid)[0]['revision']!=rev
                    or _signature(os.stat(pid+SUFFIX,dir_fd=self._fd,follow_symlinks=False))!=_signature(project_before)):
                    raise ReadFault('REVISION_MISMATCH')
                if (_signature(os.stat(aid+'.mp4',dir_fd=self._media_fd,follow_symlinks=False))!=_signature(before)
                    or _signature(os.stat(aid+'.json',dir_fd=self._media_fd,follow_symlinks=False))!=_signature(side_before)):
                    raise ReadFault('VFR_FRAME_MAP_SOURCE_CHANGED')
                return result
            except ReadFault:raise
            except (ValueError,OSError,KeyError,TypeError,IndexError,OverflowError,ZeroDivisionError,struct.error):
                raise ReadFault('VFR_FRAME_MAP_SOURCE_UNAVAILABLE') from None
