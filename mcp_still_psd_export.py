"""XCH-07: approved native layered still PSD for exact 1:1 opaque registered PNGs."""
import os
import stat
from uuid import uuid4

from clip_opacity_edit import ordinary_visual_error
from edit_preflight import _frame,_index,_number
from mcp_range_plan_store import _signature
from mcp_read_store import ProjectStore,REVISION,ReadFault,_id
from mcp_region_rectangle_fill import DIGEST,_registered_png
import psd_export_layers
import psd_icc

W,H=1280,720
MAX_FRAME=1800
MAX_SOURCE=320
_NEUTRAL={'opacity':1,'rotation':0,'brightness':0,'contrast':1,'saturation':1,
          'sourceIn':0,'cropLeft':0,'cropRight':0,'cropTop':0,'cropBottom':0}


def checked(project_id,frame,source_sha256,expected_revision):
    _id(project_id)
    if type(frame) is not int or not 0<=frame<=MAX_FRAME:raise ReadFault('STILL_PSD_INVALID_FRAME')
    if (type(source_sha256) is not list or not 1<=len(source_sha256)<=2
        or any(type(d) is not str or not DIGEST.fullmatch(d) for d in source_sha256)):
        raise ReadFault('STILL_PSD_INVALID_DIGESTS')
    if type(expected_revision) is not str or not REVISION.fullmatch(expected_revision):
        raise ReadFault('INVALID_REVISION')


def _plan(store,project_id,frame,source_sha256,expected_revision):
    checked(project_id,frame,source_sha256,expected_revision)
    summary,_,_,project=store._read(project_id,include_project=True)
    if summary['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
    if (project.get('width'),project.get('height'))!=(W,H) or not 0<=frame<summary['durationFrames']:
        raise ReadFault('STILL_PSD_PROJECT_FRAME_UNSUPPORTED')
    tracks=_index(project.get('tracks'),16,1)
    clips=_index(project.get('clips'),2,1)
    assets=_index(project.get('assets'),2,1)
    if not tracks or not clips or not assets or len(clips)!=len(source_sha256):
        raise ReadFault('STILL_PSD_UNSUPPORTED_LAYER_COUNT')
    layers={}
    for clip in clips.values():
        tid=clip.get('trackId');aid=clip.get('assetId');fps=project['fps']
        if type(tid) is not str or type(aid) is not str:raise ReadFault('STILL_PSD_SCOPE_UNSUPPORTED')
        track,asset=tracks.get(tid),assets.get(aid)
        if (tid in layers or not track or not asset or track.get('muted') or asset.get('hasAudio') is not False
            or ordinary_visual_error(project,clip,track,clips,assets,kinds=('image',))
            or any(clip.get(k,v)!=v for k,v in _NEUTRAL.items())
            or any(clip.get(k) for k in ('frei0rVideoInvert','frei0rStillInvert','overlays','maskSourceSpan','frameInterpolation',
                                         'adjustmentLayer','privacyMosaic'))
            or asset.get('url')!='/media/'+aid or any(asset.get(k) for k in ('nativeHdr10','previewUrl','colorConversion'))):
            raise ReadFault('STILL_PSD_SCOPE_UNSUPPORTED')
        start,length=_frame(clip.get('start'),fps),_frame(clip.get('duration'),fps)
        if start is None or length is None or not start<=frame<start+length:
            raise ReadFault('STILL_PSD_LAYER_NOT_ACTIVE')
        w,h=asset.get('width'),asset.get('height')
        if not all(type(d) is int and 1<=d<=MAX_SOURCE for d in (w,h)):
            raise ReadFault('STILL_PSD_SOURCE_SIZE_UNSUPPORTED')
        x,y,scale=(clip.get(k,v) for k,v in (('x',.5),('y',.5),('scale',1)))
        if (not all(_number(n) for n in (x,y,scale)) or not 0<=x<=1 or not 0<=y<=1 or not .05<=scale<=4
            or min(W/w,H/h)*scale!=1):
            raise ReadFault('STILL_PSD_REQUIRES_NATIVE_PIXEL_SCALE')
        left,top=x*W-w/2,y*H-h/2
        if not 0<=left<=W-w or not 0<=top<=H-h or left!=int(left) or top!=int(top):
            raise ReadFault('STILL_PSD_REQUIRES_INTEGER_PLACEMENT')
        name=track.get('name')
        if type(name) is not str or not name or len(name)>80:raise ReadFault('STILL_PSD_TRACK_LABEL_UNSUPPORTED')
        layers[tid]=(asset,name,int(left),int(top),w,h)
    if {row[0]['id'] for row in layers.values()}!=set(assets):raise ReadFault('STILL_PSD_SCOPE_UNSUPPORTED')
    return {'ok':True,'kind':'still_psd_export_preview','projectId':project_id,'revision':expected_revision,'frame':frame,
            'layerCount':len(layers),'width':W,'height':H},[layers[t] for t in tracks if t in layers]


def preview_saved(store,project_id,frame,source_sha256,expected_revision):
    with store._lock:return _plan(store,project_id,frame,source_sha256,expected_revision)[0]


def _prepare(store,plan,source_sha256):
    composite=bytearray(b'\x00\x00\x00\xff'*(W*H))
    layers=[];signatures={}
    for (asset,name,left,top,w,h),digest in zip(plan,source_sha256):
        (_,_,_,pixels),source=_registered_png(store._media_fd,asset,digest,error_tag='STILL_PSD')
        layer=bytearray(W*H*4)
        for y in range(h):
            start=4*((top+y)*W+left)
            row=pixels[4*y*w:4*(y+1)*w]
            composite[start:start+len(row)]=row
            layer[start:start+len(row)]=row
        layers.append((name,memoryview(layer)))
        signatures.update(source)
    return memoryview(composite),layers,signatures


class ApprovedStillPsdExportStore(ProjectStore):
    check=staticmethod(checked)
    plan=staticmethod(_plan)
    prepare=staticmethod(_prepare)
    receipt_kind='still_psd_export_receipt'

    def encode(self,target,composite,layers,profile):
        psd_export_layers.encode(target,W,H,composite,layers,profile=profile)

    def __init__(self,data_root,approval):
        self.check(*approval)
        super().__init__(data_root,pin_media=True,pin_render_output=True)
        try:self._private()
        except ReadFault:
            self.close()
            raise
        pid,frame,digests,revision=approval
        self._approval=(pid,frame,tuple(digests),revision)
        self._used=False

    def _private(self):
        info=os.fstat(self._render_output_fd)
        if info.st_uid!=os.geteuid() or stat.S_IMODE(info.st_mode)!=0o700:
            raise ReadFault('STILL_PSD_ROOT_NOT_PRIVATE')

    def apply(self,project_id,frame,source_sha256,expected_revision):
        self.check(project_id,frame,source_sha256,expected_revision)
        if (project_id,frame,tuple(source_sha256),expected_revision)!=self._approval:
            raise ReadFault('STILL_PSD_NOT_APPROVED')
        with self._lock:
            if self._used:raise ReadFault('APPROVAL_ALREADY_USED')
            self._private()
            receipt,plan=self.plan(self,project_id,frame,source_sha256,expected_revision)
            fd=self._render_output_fd
            temp='.'+uuid4().hex+'.pending'
            ident=uuid4().hex
            staged=False
            try:
                composite,layers,signatures=self.prepare(self,plan,source_sha256)
                profile=psd_icc.srgb()
                if profile is None:raise ReadFault('STILL_PSD_PROFILE_UNAVAILABLE')
                f=os.open(temp,os.O_WRONLY|os.O_CREAT|os.O_EXCL|os.O_NOFOLLOW|os.O_CLOEXEC,0o600,dir_fd=fd)
                staged=True
                with os.fdopen(f,'wb') as target:
                    self.encode(target,composite,layers,profile)
                    target.flush()
                    os.fsync(target.fileno())
                self._private()
                if self._read(project_id)[0]['revision']!=expected_revision:raise ReadFault('REVISION_MISMATCH')
                if any(_signature(os.stat(n,dir_fd=self._media_fd,follow_symlinks=False))!=v for n,v in signatures.items()):
                    raise ReadFault('STILL_PSD_SOURCE_CHANGED')
                os.link(temp,ident+'.psd',src_dir_fd=fd,dst_dir_fd=fd,follow_symlinks=False)
                self._used=True
            except ReadFault:raise
            except FileExistsError:raise ReadFault('STILL_PSD_OUTPUT_NAME_CONFLICT') from None
            except (OSError,TypeError,KeyError,ValueError):raise ReadFault('STILL_PSD_OUTPUT_FAILED') from None
            finally:
                if staged:
                    try:os.unlink(temp,dir_fd=fd)
                    except OSError:pass
            return receipt|{'kind':self.receipt_kind,'exportId':ident,'format':'psd'}
