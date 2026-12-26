"""Read exact preinstalled FFmpeg inventories; diagnose source-known codec routes.

This opt-in check starts no editor and encodes no media. It is not a launcher
alternative or an assertion of hardware, project, or license compatibility.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys

import media_toolchain

FORMAT='cut-studio-offline-media-routes-v1'
# Minimal components for specifically stated routes, not exhaustive filtergraph
# or arbitrary input coverage. A listed requirement means only that the named
# component is reported by the chosen ffmpeg. FFprobe's own MOV reader is not
# proven just because its version is readable.
ROUTES={
    'currentLauncherQuick': ('encoder:libx264','encoder:aac'),
    'currentLauncherSmoke': ('encoder:libx264','encoder:aac','muxer:mp4',
                             'filter:color','filter:sine','inputDevice:lavfi','protocolOut:pipe','protocolIn:pipe','demuxer:mov'),
    'ordinaryMp4SoftwareExport': ('encoder:libx264','encoder:aac','muxer:mp4','protocolOut:file'),
    'explicitOrdinaryMp4HardwareExport': ('encoder:h264_videotoolbox','encoder:aac','muxer:mp4','protocolOut:file'),
    # Actual server.py standard_proxy_codec_args/render_proxy; scoped to a
    # standard MP4 H264/AAC source, not WebM or exact-long clock acceptance.
    'standardMp4Proxy': ('decoder:h264','decoder:aac','demuxer:mov','protocolIn:file',
                         'filter:scale','encoder:libx264','encoder:aac','muxer:mp4','protocolOut:file'),
    # Explicit short, fixed 30fps native hardware proxy; software/MCP unchanged.
    'explicitShortMp4HardwareProxy': ('decoder:h264','decoder:aac','demuxer:mov','protocolIn:file',
                                      'filter:scale','encoder:h264_videotoolbox','encoder:aac','muxer:mp4','protocolOut:file'),
    # Actual server.py browser_video_preview_args for a ProRes/PCM MOV source.
    'proresPcmMovPreview': ('decoder:prores','decoder:pcm_s24le','demuxer:mov','protocolIn:file',
                            'filter:scale','encoder:libx264','encoder:aac','muxer:mp4','protocolOut:file'),
    'hardwareHevcExport': ('encoder:hevc_videotoolbox','encoder:aac','muxer:mp4','protocolOut:file'),
    'proresMovExport': ('encoder:prores_ks','encoder:pcm_s24le','muxer:mov','protocolOut:file'),
    'wavExport': ('encoder:pcm_s24le','muxer:wav','protocolOut:file'),
    'audioStemsExport': ('encoder:pcm_f32le','encoder:pcm_s24le','muxer:wav','protocolOut:file'),
    'pngSequenceExport': ('encoder:png','muxer:image2','protocolOut:file'),
    'tiffSequenceExport': ('encoder:tiff','muxer:image2','protocolOut:file'),
    'softwareHevcExport': ('encoder:libx265','encoder:aac','muxer:mp4','protocolOut:file'),
    'titles': ('filter:drawtext',),
    'pqHlgSdrConversion': ('filter:zscale','filter:tonemap','encoder:libx264'),
}
ROUTE_LABELS={
    'currentLauncherQuick':'기본 실행: H.264/AAC',
    'currentLauncherSmoke':'기본 32×32 MP4 검사',
    'ordinaryMp4SoftwareExport':'기본 H.264/AAC MP4 내보내기',
    'explicitOrdinaryMp4HardwareExport':'H.264 하드웨어 MP4 (제한된 SDR)',
    'standardMp4Proxy':'일반 MP4 프록시',
    'explicitShortMp4HardwareProxy':'짧은 MP4 하드웨어 프록시',
    'proresPcmMovPreview':'ProRes/PCM MOV 미리보기',
    'hardwareHevcExport':'HEVC 하드웨어 MP4',
    'softwareHevcExport':'HEVC 소프트웨어 MP4',
    'proresMovExport':'ProRes MOV (422 / 투명 4444)',
    'wavExport':'WAV (24비트 PCM)',
    'audioStemsExport':'오디오 스템 (32비트 float / 24비트 마스터)',
    'pngSequenceExport':'PNG 시퀀스',
    'tiffSequenceExport':'TIFF 시퀀스',
    'titles':'제목·자막 합성 (글꼴 별도)',
    'pqHlgSdrConversion':'PQ/HLG → SDR 변환',
}
REQUIRED_ROUTES=frozenset(('currentLauncherQuick','currentLauncherSmoke','ordinaryMp4SoftwareExport'))
LISTS={
    'encoder': ('-encoders','Encoders:',r'^\s*[VAS][A-Z.]{5}\s+([\w]+)\s'),
    'decoder': ('-decoders','Decoders:',r'^\s*[VAS][A-Z.]{5}\s+([\w]+)\s'),
    'filter': ('-filters','Filters:',r'^\s*[TSC.]{3}\s+([\w]+)\s'),
    'demuxer': ('-demuxers','Formats:',r'^\s*D\s+([\w,]+)\s'),
    'muxer': ('-muxers','Formats:',r'^\s*E\s+([\w,]+)\s'),
    'inputDevice': ('-devices','Devices:',r'^\s*D\s+([\w,]+)\s'),
}


def run(args):
    env={k:v for k,v in os.environ.items() if not k.startswith(('DYLD_','PYTHON'))}
    env.update(PATH='/usr/bin:/bin',LC_ALL='C')
    r=subprocess.run(args,stdin=subprocess.DEVNULL,capture_output=True,text=True,
                     timeout=5,check=False,env=env)
    if r.returncode:raise ValueError('nonzero inventory command')
    return r.stdout


def parse_listing(kind,text):
    if len(text)>2*1024**2:raise ValueError('oversized inventory')
    if kind in LISTS:
        _,heading,pattern=LISTS[kind]
        if not re.search(r'^\s*'+re.escape(heading)+r'\s*$',text,re.M):
            raise ValueError('unknown inventory heading')
        rows={item for value in re.findall(pattern,text,re.M|re.ASCII) for item in value.split(',')}
        if not rows:raise ValueError('empty inventory')
        return {kind:rows}
    if kind!='protocol':raise ValueError('unknown inventory kind')
    parts=re.fullmatch(r'\s*Supported file protocols:\s*Input:\s*(.*?)\s*Output:\s*(.*?)\s*',text,re.S)
    if not parts:raise ValueError('unknown protocol inventory')
    result={}
    for key,part in zip(('protocolIn','protocolOut'),parts.groups()):
        names=part.split()
        if not names or not all(re.fullmatch(r'[A-Za-z0-9_+.-]+',x) for x in names):
            raise ValueError('unknown protocol row')
        result[key]=set(names)
    return result


# Strict table grammar for opt-in diagnostics, from FFmpeg n7.1.6/n9.1
# fftools/opt_common.c. Keep parse_listing's established runtime callers
# unchanged, including actual hardware proxy gating.
_DIAGNOSTIC_GROUPS={
    'encoder':('Encoders:',r'[VASDT.][F.][S.][X.][B.][D.]',r'[VASDT.][F.][S.][X.][B.][D.]'),
    'decoder':('Decoders:',r'[VASDT.][F.][S.][X.][B.][D.]',r'[VASDT.][F.][S.][X.][B.][D.]'),
    'filter':('Filters:',r'[T.][S.][C.]',r'(?:[T.][S.][C.]|[AVN|])'),
}
_FORMAT_HEADERS={'demuxer':('Formats:','File formats:','Demuxers:'),
                 'muxer':('Formats:','File formats:','Muxers:'),
                 'inputDevice':('Devices:',)}
_FORMAT_ROW=r'^\s*((?:D[ .]?(?:E|d)|D|[.]?E)(?:d|\.)?)\s+([A-Za-z0-9_][A-Za-z0-9_+,.-]*)(?:\s+.*)?$'


def parse_diagnostic_listing(kind,text):
    if not isinstance(text,str) or not 0<len(text)<=512*1024:
        raise ValueError('invalid diagnostic inventory size')
    if kind=='protocol':return parse_listing(kind,text)
    if kind in _DIAGNOSTIC_GROUPS:
        heading,flags,legend=_DIAGNOSTIC_GROUPS[kind]
        headings=(heading,)
        row=r'^\s*('+flags+r')\s+([A-Za-z0-9_][A-Za-z0-9_+.-]*)(?:\s+.*)?$'
    elif kind in _FORMAT_HEADERS:
        headings=_FORMAT_HEADERS[kind];row=_FORMAT_ROW;legend=r'[DE.d]{1,3}'
    else:raise ValueError('unknown diagnostic inventory')
    observed=False;rows=set()
    for line in text.splitlines():
        value=line.strip()
        if not value:continue
        if not observed:
            if value not in headings:raise ValueError('unknown diagnostic heading')
            observed=True;continue
        if value in ('--','---','------') or re.fullmatch(r'\s*'+legend+r'\s+=\s+.+',line):continue
        match=re.fullmatch(row,line)
        if not match:raise ValueError('unknown diagnostic row')
        flags,names=match.groups()
        if kind=='inputDevice' and 'D' not in flags:continue
        if kind=='muxer' and 'E' not in flags:raise ValueError('non-muxer row')
        if kind=='demuxer' and 'D' not in flags:raise ValueError('non-demuxer row')
        names=names.split(',')
        if any(not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_+.-]*',n) for n in names):
            raise ValueError('invalid diagnostic name')
        rows.update(names)
    if not observed or not rows:raise ValueError('unknown empty diagnostic inventory')
    return {kind:rows}


def report_rows(inventory,*,smoke=None):
    if smoke is not None and type(smoke) is not bool:raise ValueError('invalid smoke evidence')
    yield '[오프라인 기능 목록] 선언된 기본 구성 요소만 확인합니다. 실제 GPU·글꼴·플러그인·픽셀 형식·전체 출력과 배포 권리는 별도 검증이 필요해요.'
    states={'namedComponentsListed':'목록 확인','blockedByUnlistedComponent':'목록 누락','inventoryUnknown':'목록 확인 불가'}
    for key,value in plan(inventory).items():
        scope='기본 요구' if key in REQUIRED_ROUTES else '선택 기능'
        details=[]
        if value['missing']:details.append('누락: '+', '.join(value['missing']))
        if value['unknown']:details.append('미확인: '+', '.join(value['unknown']))
        details.append(('기본 32×32 H.264/AAC 출력 검사 '+('통과' if smoke else '실패'))
                       if key=='currentLauncherSmoke' and smoke is not None else '실행 미검증')
        yield f'[{scope} · {states[value["status"]]}] {ROUTE_LABELS[key]} ('+'; '.join(details)+')'


def plan(inventory):
    result={}
    for route,requirements in ROUTES.items():
        missing=[];unknown=[]
        for requirement in requirements:
            category,name=requirement.split(':')
            if category not in inventory:unknown.append(requirement)
            elif name not in inventory[category]:missing.append(requirement)
        result[route]={'status':'blockedByUnlistedComponent' if missing else
                       'inventoryUnknown' if unknown else 'namedComponentsListed',
                       'missing':missing,'unknown':unknown,'executionVerified':False}
    return result


def inspect(directory,runner=run):
    ffmpeg,ffprobe=media_toolchain.pair(directory)
    versions={}
    for name,tool in (('ffmpeg',ffmpeg),('ffprobe',ffprobe)):
        lines=runner([tool,'-version']).splitlines()
        if not lines or not re.fullmatch(name+r' version \S+(?: .*)?',lines[0]):
            raise ValueError('unexpected tool version')
        versions[name]=lines[0].split()[2]
    if versions['ffmpeg']!=versions['ffprobe']:raise ValueError('media pair version mismatch')
    inventory={};failed=[]
    for kind,option in [(k,v[0]) for k,v in LISTS.items()]+[('protocol','-protocols')]:
        try:inventory.update(parse_diagnostic_listing(kind,runner([ffmpeg,'-hide_banner',option])))
        except (OSError,ValueError,subprocess.SubprocessError):failed.append(kind)
    routes=plan(inventory)
    return {'format':FORMAT,'toolVersions':versions,'inventoryQueriesFailed':failed,
            'inventories':{key:sorted(values) for key,values in inventory.items()},'routes':routes,
            'currentLauncherAllowsMissingLibx264':False,
            'hardwareOnlyLaunchImplemented':False,'hardwareProxyImplemented':True,
            'hardwareProxyScope':'Explicit native short SDR H264 MP4, 720/1080p30 to 960x540, up to 90 frames',
            'hardwarePreviewImplemented':False,'mediaEncoded':False,'editorStarted':False,
            'hardwareExecutionVerified':False,'independentRuntimeVerified':False,
            'redistributionRightsVerified':False}


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('media_directory',help='Trusted absolute directory containing your ffmpeg and ffprobe')
    args=p.parse_args(argv)
    try:r=inspect(args.media_directory)
    except (OSError,ValueError,subprocess.SubprocessError) as exc:
        print(json.dumps({'format':FORMAT,'status':'inspectionFailed','reason':str(exc)}));return 2
    print(json.dumps(r,indent=2))
    # This is a diagnostic, not a readiness command: a successful inventory
    # may reveal intentionally blocked routes. A failed query stays unknown.
    return 1 if r['inventoryQueriesFailed'] else 0


if __name__=='__main__':sys.exit(main())
