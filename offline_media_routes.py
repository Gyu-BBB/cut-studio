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
    'softwareHevcExport': ('encoder:libx265','encoder:aac','muxer:mp4','protocolOut:file'),
    'titles': ('filter:drawtext',),
    'pqHlgSdrConversion': ('filter:zscale','filter:tonemap','encoder:libx264'),
}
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
        try:inventory.update(parse_listing(kind,runner([ffmpeg,'-hide_banner',option])))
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
