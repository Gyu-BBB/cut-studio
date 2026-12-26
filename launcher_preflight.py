"""Read-only local tool check for the Finder launcher; no server or installer."""
from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys

import media_toolchain

_REQUIRED = {'libx264': '기본 H.264 MP4 영상', 'aac': '기본 MP4 오디오'}
_OPTIONAL = {'hevc_videotoolbox': 'HEVC 하드웨어', 'libx265': 'HEVC 소프트웨어',
             'prores_ks': 'ProRes MOV', 'pcm_s24le': 'ProRes MOV 오디오'}
_ENCODER = re.compile(r'^\s*[VAS][A-Z.]{5}\s+([a-zA-Z0-9_]+)\b', re.MULTILINE)
_FILTER = re.compile(r'^\s*[TSC.]{2,3}\s+([a-zA-Z0-9_]+)\s', re.MULTILINE)
_WAIT = 5


def _run(args, data=None):
    try:
        if data is None:
            return subprocess.run(args, stdin=subprocess.DEVNULL, capture_output=True,
                                  timeout=_WAIT, check=False)
        return subprocess.run(args, input=data, capture_output=True,
                              timeout=_WAIT, check=False)
    except (OSError, subprocess.SubprocessError):
        return None


def _tool(name, report, explicit=None):
    path = explicit if explicit is not None else shutil.which(name)
    if not path:
        report(f'[필수 없음] {name} 실행 파일 (앱 실행 경로에서 찾지 못했어요.)')
        return None
    result = _run([path, '-version'])
    if result is None or result.returncode or not result.stdout.startswith((name+' version ').encode()):
        report(f'[실행 불가] {name}: {path}')
        return None
    report(f'[확인] {name}: {path}')
    return path


def _smoke(ffmpeg, ffprobe):
    # Actual software H.264/AAC runtime, not a claimed hardware test. The tiny
    # result is bounded and goes through an in-memory pipe, never disk or HTTP.
    media = _run([ffmpeg, '-v','error','-nostdin','-xerror',
                  '-f','lavfi','-i','color=red:s=32x32:r=24',
                  '-f','lavfi','-i','sine=frequency=440:sample_rate=48000',
                  '-t','0.167','-c:v','libx264','-pix_fmt','yuv420p','-threads','1',
                  '-c:a','aac','-movflags','frag_keyframe+empty_moov','-f','mp4','pipe:1'])
    if media is None or media.returncode or not 128 < len(media.stdout)<128*1024:
        return False
    proof = _run([ffprobe,'-v','error','-protocol_whitelist','pipe','-f','mov','-show_entries',
                  'stream=codec_name','-of','csv=p=0','pipe:0'], media.stdout)
    return proof is not None and not proof.returncode and proof.stdout.splitlines()==[b'h264',b'aac']


# Read the same source-known route catalog as the optional JSON diagnostic.
# Only explicit checks collect extra inventories; ordinary startup is unchanged.
def _report_capability_matrix(report,ffmpeg=None,*,encoders=None,filters=None,smoke=None):
    from offline_media_routes import report_rows, parse_diagnostic_listing, LISTS
    inventory={}
    previous={'encoder':encoders,'filter':filters}
    if ffmpeg is not None:
        for kind,option in [(k,v[0]) for k,v in LISTS.items()]+[('protocol','-protocols')]:
            result=previous[kind] if kind in previous else _run([ffmpeg,'-hide_banner',option])
            if result is None or result.returncode:continue
            try:inventory.update(parse_diagnostic_listing(kind,result.stdout.decode('utf-8','strict')))
            except (UnicodeError,ValueError):pass
    for line in report_rows(inventory,smoke=smoke):report(line)


def evaluate(report=print, detail=False, *, capabilities=False):

    if capabilities:detail=True
    report(f'[확인] Python {sys.version_info.major}.{sys.version_info.minor}: {sys.executable}')
    try:explicit=media_toolchain.configured_pair()
    except ValueError as exc:
        report(str(exc));return False
    a,b=explicit or (None,None)
    ffmpeg, ffprobe = _tool('ffmpeg', report, a), _tool('ffprobe', report, b)
    if ffmpeg is None or ffprobe is None:
        if capabilities:_report_capability_matrix(report)
        return False
    result = _run([ffmpeg,'-hide_banner','-encoders'])
    listing = result.stdout.decode('utf-8','replace') if result is not None and not result.returncode else ''
    if not re.search(r'^\s*Encoders:\s*$',listing,re.MULTILINE):
        report(f'[확인 불가] FFmpeg 인코더 목록: {ffmpeg}')
        if capabilities:
            filters=_run([ffmpeg,'-hide_banner','-filters'])
            _report_capability_matrix(report,ffmpeg,encoders=result,filters=filters)
        return False
    codecs = set(_ENCODER.findall(listing))
    missing = _REQUIRED.keys() - codecs
    for encoder in sorted(missing):
        report(f'[필수 인코더 없음] {encoder} ({_REQUIRED[encoder]})')
    if missing:
        if capabilities:
            filters=_run([ffmpeg,'-hide_banner','-filters'])
            _report_capability_matrix(report,ffmpeg,encoders=result,filters=filters)
        return False
    report('[확인] 기본 MP4 인코더 목록: libx264, aac')
    if detail:
        for codec,feature in _OPTIONAL.items():
            state = '목록에 있음 · 실행 미검증' if codec in codecs else '선택 기능 없음'
            report(f'[{state}] {codec} ({feature})')
        filters = _run([ffmpeg,'-hide_banner','-filters'])
        if filters is None or filters.returncode or not re.search(rb'^\s*Filters:\s*$',filters.stdout,re.MULTILINE):
            report('[확인 불가] FFmpeg 필터 목록 (PQ → SDR)')
        else:
            present = set(_FILTER.findall(filters.stdout.decode('utf-8','replace')))
            for filt in ('zscale','tonemap'):
                report(f'[{"목록에 있음 · 실행 미검증" if filt in present else "선택 기능 없음"}] {filt} (PQ → SDR)')
        smoke=_smoke(ffmpeg,ffprobe)
        if capabilities:
            _report_capability_matrix(report,ffmpeg,encoders=result,filters=filters,smoke=smoke)
        if not smoke:
            report('[실행 불가] 32×32 H.264/AAC MP4 인코딩 및 FFprobe 확인')
            return False
        report('[확인] 32×32 H.264/AAC MP4 인코딩 및 FFprobe 확인')
    return True


def main():
    parser=argparse.ArgumentParser(description='Check preinstalled Cut Studio dependencies without launching the editor.')
    parser.add_argument('--detail',action='store_true')
    args=parser.parse_args()
    if sys.version_info < (3,10):
        print('[필수] Python 3.10 이상이 필요해요.')
        return 1
    if not evaluate(detail=args.detail,capabilities=args.detail):
        print('오프라인에서 준비한 로컬 도구를 확인하세요. 자동 설치나 다운로드는 하지 않았어요.')
        return 1
    return 0


if __name__=='__main__':
    sys.exit(main())
