"""Resolve video export acceleration without codec changes or runtime fallback."""

from dataclasses import dataclass
from hardware_diagnostics import media_encoder

POLICIES=frozenset(('auto','preferHardware','off'))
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
