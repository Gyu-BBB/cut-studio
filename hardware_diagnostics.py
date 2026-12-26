"""Read-only observations of this application's configured and actual encoding paths."""

import re
import subprocess
import threading
import time

_CACHE={}
_LOCK=threading.Lock()
_ENCODER=re.compile(r'^\s*V[A-Z.]{5}\s+(\S+)',re.MULTILINE)
_TTL=120


def parse_build(out):
    # A successful command without an encoder table is unknown, not absent.
    if not re.search(r'^\s*Encoders:\s*$',out,re.MULTILINE):
        return None
    return set(_ENCODER.findall(out))-{'='}


def build_encoders(ffmpeg):
    with _LOCK:
        now=time.monotonic()
        cached=_CACHE.get(ffmpeg)
        if cached and cached[0]>now:
            return cached[1]
        try:
            result=subprocess.run([ffmpeg,'-hide_banner','-encoders'],capture_output=True,timeout=2.4,
                                  stdin=subprocess.DEVNULL,check=False)
            entries=parse_build(result.stdout.decode('utf-8','replace')) if not result.returncode else None
        except (OSError,subprocess.SubprocessError):
            entries=None
        _CACHE.clear()
        _CACHE[ffmpeg]=(now+(_TTL if entries is not None else 10),entries)
        return entries


def media_encoder(args):
    def value(name):
        try:return args[args.index(name)+1]
        except (IndexError,ValueError):return None
    codec=value('-c:v')
    if codec is None and value('-c:a')=='flac':return 'flac','software'
    if codec in ('libx264','libx265','prores_ks'):
        return codec,'software'
    if codec in ('hevc_videotoolbox','h264_videotoolbox'):
        return codec,'videotoolbox-nosw' if value('-allow_sw')=='0' else 'videotoolbox'
    return None,'unknown'


def report(ffmpeg,profiles,jobs,software_hevc=None,hardware_h264=None):
    listed=build_encoders(ffmpeg)
    outputs={}
    for name,(_,_,opts) in profiles.items():
        codec,path=media_encoder(opts)
        build='unknown' if listed is None or not codec else 'listed' if codec in listed else 'not-listed'
        recent=next((item.get('state') for item in reversed(jobs) if item.get('renderFormat')==name
                     and (name!='mp4' or item.get('encoderCodec')!='h264_videotoolbox')),None)
        completed=any(item.get('renderFormat')==name and item.get('state')=='complete' and
                      item.get('encoderPath')==path and item.get('encoderCodec')==codec
                      for item in jobs)
        outputs[name]={'encoder':codec,'path':path,'build':build,'lastState':recent or 'none','completed':completed}
    if software_hevc:
        codec,path=media_encoder(software_hevc)
        build='unknown' if listed is None else 'listed' if codec in listed else 'not-listed'
        matches=[j for j in jobs if j.get('renderFormat')=='hevc' and j.get('encoderCodec')==codec and j.get('encoderPath')==path]
        hardware=[j for j in jobs if j.get('renderFormat')=='hevc' and j.get('encoderCodec')!=codec]
        outputs['hevc']['lastState']=hardware[-1]['state'] if hardware else 'none'
        outputs['hevcSoftware']=dict(encoder=codec,path=path,build=build,
            lastState=matches[-1]['state'] if matches else 'none',completed=any(j['state']=='complete' for j in matches))
    if hardware_h264:
        codec,path=media_encoder(hardware_h264)
        build='unknown' if listed is None else 'listed' if codec in listed else 'not-listed'
        matches=[j for j in jobs if j.get('renderFormat')=='mp4' and j.get('encoderCodec')==codec and j.get('encoderPath')==path]
        outputs['mp4Hardware']=dict(encoder=codec,path=path,build=build,
            lastState=matches[-1]['state'] if matches else 'none',completed=any(j['state']=='complete' for j in matches))
    return {'profiles':outputs}
