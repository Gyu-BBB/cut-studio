"""Resolve video export acceleration without codec changes or runtime fallback."""

from dataclasses import dataclass
from hardware_diagnostics import media_encoder

H264_POLICY='h264Hardware'
POLICIES=frozenset(('auto','preferHardware','off',H264_POLICY))
# Hardware-only target bitrate, not an x264 CRF/preset substitution.
H264_HARDWARE=(
    '-c:v','h264_videotoolbox','-allow_sw','0','-profile:v','high',
    '-b:v','8000k','-tag:v','avc1','-c:a','aac','-b:a','192k','-movflags','+faststart',
)
H264_SCOPE='H.264 하드웨어는 일반 SDR 가로 720p/1080p 30fps MP4 내보내기만 지원해요. 해상도/FPS 변환, HDR, 고급 리타임, 제목·외부 효과 및 음량 정상화는 이 경로에서 지원하지 않아요.'
SOFTWARE_HEVC=(
    '-c:v','libx265','-threads','4','-preset','fast','-crf','21','-profile:v','main',
    '-x265-params','pools=2:frame-threads=2:log-level=error',
    '-tag:v','hvc1','-c:a','aac','-b:a','192k','-movflags','+faststart',
)
ERRORS={
    'hardwareUnavailable':'이 FFmpeg에 HEVC 하드웨어 인코더가 없어요. 자동 또는 끔을 선택하세요.',
    'softwareUnavailable':'이 FFmpeg에 소프트웨어 HEVC 인코더가 없어요.',
    'softwareUnverified':'소프트웨어 HEVC 인코더를 확인하지 못해 내보내지 않았어요.',
    'noHevcPath':'이 FFmpeg에 확인된 HEVC 인코더가 없어요.',
    'formatEncoderMissing':'이 FFmpeg에 선택한 영상 형식의 인코더가 없어요.',
    'h264HardwareOnlyMp4':'H.264 하드웨어는 일반 MP4 형식에서만 선택할 수 있어요.',
    'h264HardwareUnverified':'FFmpeg의 H.264 VideoToolbox 인코더 목록을 확인하지 못했어요.',
    'h264HardwareUnavailable':'이 FFmpeg에 H.264 VideoToolbox 인코더가 없어요.',
}


def check_policy(value):
    if not isinstance(value,str) or value not in POLICIES:
        raise ValueError('지원하지 않는 영상 인코딩 가속 설정이에요.')
    return value


@dataclass(frozen=True)
class Plan:
    policy: str
    args: tuple
    reason: str
    unavailable: str|None=None

    def public(self):
        codec,path=media_encoder(self.args)
        return dict(policy=self.policy,encoder=codec,path=path,reason=self.reason,
                    allowed=self.unavailable is None,errorCode=self.unavailable)

    def require(self):
        if self.unavailable:raise ValueError(ERRORS[self.unavailable])
        return self


def choose(export_format,policy,default_args,listed):
    check_policy(policy)
    def denied(code):
        return Plan(policy,tuple(),code,code)
    def route(args,reason):
        return Plan(policy,tuple(args),reason)
    if policy==H264_POLICY:
        if export_format!='mp4':return denied('h264HardwareOnlyMp4')
        if listed is None:return denied('h264HardwareUnverified')
        if 'h264_videotoolbox' not in listed:return denied('h264HardwareUnavailable')
        return route(H264_HARDWARE,'h264VideoToolbox')
    if export_format!='hevc':
        codec,_=media_encoder(default_args)
        if codec and listed is not None and codec not in listed:
            return denied('formatEncoderMissing')
        return route(default_args,'softwareOnly')
    if policy=='off':
        if listed is None:return denied('softwareUnverified')
        if 'libx265' not in listed:return denied('softwareUnavailable')
        return route(SOFTWARE_HEVC,'offSoftware')
    if listed is None or 'hevc_videotoolbox' in listed:
        return route(default_args,'unverifiedHardware' if listed is None else 'videoToolbox')
    if policy=='preferHardware':
        return denied('hardwareUnavailable')
    if 'libx265' in listed:
        return route(SOFTWARE_HEVC,'autoSoftware')
    return denied('noHevcPath')


def require_h264_scope(project, policy, export_format, *, output_fps=None,
                       output_dimensions=None, loudness_target=None, isolated=False):
    """Check the first explicit hardware scope using server-validated project data.

    Existing software paths remain available as a separate user choice. Reject
    special cases before scheduling or launching a hardware encoder; never
    silently revise the requested format, frame rate, output size, or encoder.
    """
    if policy!=H264_POLICY:return
    if export_format!='mp4':raise ValueError(ERRORS['h264HardwareOnlyMp4'])
    if (isolated or output_fps is not None or output_dimensions is not None or loudness_target is not None
            or (project.get('width'),project.get('height')) not in ((1280,720),(1920,1080))
            or project.get('fps')!=30 or project.get('stillWorkingColor')):
        raise ValueError(H264_SCOPE)
    assets={a['id']:a for a in project.get('assets',())}
    picture=False
    for clip in project.get('clips',()):
        if (clip.get('kind') not in ('image','video','audio') or
                clip.get('ratePercent',100)!=100 or clip.get('freezeAt') is not None or
                any(clip.get(key) for key in ('speedCurve','reverseVideo','reverseAudio',
                    'frameInterpolation','maskSourceSpan','frei0rStillInvert','frei0rVideoInvert','frei0rSeatbeltSourceSha256'))):
            raise ValueError(H264_SCOPE)
        if clip['kind'] not in ('image','video'):continue
        picture=True
        asset=assets.get(clip.get('assetId'),{})
        if asset.get('type')!=clip['kind'] or asset.get('nativeHdr10') or asset.get('colorConversion'):
            raise ValueError(H264_SCOPE)
        if clip['kind']=='video':
            color=asset.get('sourceColor') or {}
            if (color.get('pix_fmt') not in ('yuv420p','yuvj420p','nv12')
                    or color.get('color_transfer') in ('smpte2084','arib-std-b67')
                    or color.get('color_primaries')=='bt2020'):
                raise ValueError(H264_SCOPE)
    if not picture:raise ValueError(H264_SCOPE)
