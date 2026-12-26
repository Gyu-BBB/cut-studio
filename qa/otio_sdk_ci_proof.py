"""Held official OTIO SDK object/string nonzero origin proof; no host/media."""
import copy
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import sys

ROOT=Path(__file__).resolve().parent.parent
FPS,W,H=25,1280,720
ORIGIN=91357
DURATION=30
SOURCE=Path('/CUT-OTIO-SDK-SYNTHETIC-NEVER-OPEN/picture.mp4')
WIRE=(('Gap',0,2),('Clip',12,5),('Gap',0,3),('Clip',53,9),
      ('Gap',0,4),('Clip',93,7))
EXPECTED=((2,12,5),(10,53,9),(23,93,7))


def need(ok):
    if not ok:raise ValueError('fixed OTIO SDK proof refused')


def authored(sdk):
    s,t=sdk.schema,sdk.opentime
    def tr(start,length):return t.TimeRange(t.RationalTime(start,FPS),t.RationalTime(length,FPS))
    timeline=s.Timeline(name='SDK authored NDF origin')
    timeline.global_start_time=t.RationalTime(ORIGIN,FPS)
    track=s.Track(name='Picture',kind=s.TrackKind.Video);timeline.tracks.append(track)
    for kind,trim,length in WIRE:
        if kind=='Gap':track.append(s.Gap(source_range=tr(trim,length)))
        else:track.append(s.Clip(name='Synthetic picture',media_reference=s.ExternalReference(
            target_url=SOURCE.as_uri(),available_range=tr(0,100)),source_range=tr(trim,length)))
    return timeline


def exact_sdk(sdk,timeline):
    s=sdk.schema
    def time(t,value):need(t is not None and t.rate==FPS and t.value==value)
    def span(r,start,length):
        need(r is not None);time(r.start_time,start);time(r.duration,length)
    need(isinstance(timeline,s.Timeline) and len(timeline.tracks)==1 and not timeline.metadata)
    time(timeline.global_start_time,ORIGIN)
    track=timeline.tracks[0]
    need(isinstance(track,s.Track) and track.kind==s.TrackKind.Video
         and track.source_range is None and not track.metadata and not track.effects and not track.markers
         and len(track)==len(WIRE))
    time(timeline.duration(),DURATION)
    for child,(kind,trim,length) in zip(track,WIRE,strict=True):
        need(not child.metadata and not child.effects and not child.markers and child.enabled)
        span(child.source_range,trim,length)
        if kind=='Gap':need(isinstance(child,s.Gap))
        else:
            need(isinstance(child,s.Clip) and isinstance(child.media_reference,s.ExternalReference))
            ref=child.media_reference
            need(ref.target_url==SOURCE.as_uri() and not ref.metadata)
            span(ref.available_range,0,100)


def exact_project(p):
    need((p['fps'],p['width'],p['height'])==(FPS,W,H)
         and p['aafTimecode']=={'fps':FPS,'startFrame':ORIGIN}
         and len(p['tracks'])==1 and p['tracks'][0]['type']=='visual'
         and len(p['assets'])==1 and p['assets'][0]['id']=='picture' and p['assets'][0]['hasAudio'] is False
         and len(p['clips'])==3)
    for clip,(record,trim,length) in zip(p['clips'],EXPECTED,strict=True):
        need(clip['kind']=='video' and clip['assetId']=='picture' and clip['trackId']==p['tracks'][0]['id']
             and tuple(clip[k] for k in ('start','sourceIn','duration'))==(record/FPS,trim/FPS,length/FPS))


class Native:
    """No media opens; only fixed synthetic registry/probe metadata by value."""
    def __init__(self):
        import server
        self.server=server
        self.assets={'picture':({'id':'picture','name':SOURCE.name,'type':'video','width':W,'height':H,
                                 'duration':4,'hasAudio':False},SOURCE)}
        self.before=copy.deepcopy(self.assets);self.reads=[];self.probes=[];self.validations=[]
    def read(self,aid):
        need(aid=='picture');self.reads.append(aid);return copy.deepcopy(self.assets[aid])
    def probe(self,path):
        need(type(path) is type(SOURCE) and path==SOURCE);self.probes.append(True)
        return {'streams':[{'codec_type':'video','codec_name':'h264','width':W,'height':H,
            'avg_frame_rate':'25/1','r_frame_rate':'25/1','nb_frames':'100',
            'sample_aspect_ratio':'1:1','field_order':'progressive','start_time':'0.000000'}]}
    def validate(self,d):
        self.validations.append(True);return self.server.validate(d,isolated_assets=self.assets)
    def preview(self,raw):
        import otio_import
        need(type(raw) is str and 0<len(raw.encode('utf-8'))<=1_000_000)
        return otio_import.preview(dict(otio=raw,assetIds=['picture'],fps=FPS,width=W,height=H),
                                   self.read,self.probe,self.validate)
    def exact_preview(self,raw):
        result=self.preview(raw)
        need((result['cuts'],result['gaps'],result['frames'])==(3,3,DURATION));p=result['project']
        exact_project(p);reopened=self.validate(json.loads(json.dumps(p,allow_nan=False)))
        exact_project(reopened);need(reopened==p and self.assets==self.before)
        return reopened
    def export(self,p):
        import otio_export
        saved=copy.deepcopy(p)
        result=otio_export.export_otio(p,self.read,self.probe)
        need(result['cuts']==3 and result['localPaths'] is True and p==saved and self.assets==self.before)
        return result['otio']
    def refusal(self,raw):
        before=(list(self.reads),list(self.probes),list(self.validations))
        try:self.preview(raw)
        except ValueError:pass
        else:need(False)
        need(before==(self.reads,self.probes,self.validations) and self.assets==self.before)


def roundtrip(sdk):
    def write(t):
        raw=sdk.adapters.write_to_string(t,adapter_name='otio_json')
        need(type(raw) is str and 0<len(raw.encode('utf-8'))<=1_000_000)
        return raw
    def read(raw):return sdk.adapters.read_from_string(raw,adapter_name='otio_json')
    native=Native()
    source=authored(sdk);exact_sdk(sdk,source)
    initial=write(source);exact_sdk(sdk,read(initial))
    project=native.exact_preview(initial)
    exported=native.export(project)
    imported=read(exported);exact_sdk(sdk,imported)
    rewritten=write(imported);exact_sdk(sdk,read(rewritten))
    final=native.exact_preview(rewritten)
    exact_project(final)
    need(project['id']!=final['id'] and {k:v for k,v in final.items() if k!='id'}=={k:v for k,v in project.items() if k!='id'})
    # Independently author unsupported metadata/clock in SDK objects. These
    # must refuse before any asset callback or native validation.
    for location in ('timeline','track','clip','reference'):
        bad=authored(sdk)
        target={'timeline':bad,'track':bad.tracks[0],'clip':bad.tracks[0][1],
                'reference':bad.tracks[0][1].media_reference}[location]
        target.metadata['unsupported_fixed_metadata']=True
        native.refusal(write(bad))
    bad=authored(sdk);bad.global_start_time=sdk.opentime.RationalTime(86400*FPS-DURATION+1,FPS)
    native.refusal(write(bad))
    return {'schema':'cut-studio.otio-sdk-origin-ci-proof.v1','sdkVerified':True,
            'sdkVersion':importlib.metadata.version('opentimelineio'),
            'sdkAuthoredAndReadNativeRoundtripExact':True,'sdkRewrittenReimportExact':True,
            'integerNdfStartFrame':ORIGIN,'fps':FPS,'cuts':3,'gaps':3,'relativeFrames':DURATION,
            'unsupportedMetadataRefusalsBeforeMedia':4,'overflowOriginRefusalsBeforeMedia':1,
            'syntheticProbeMetadataOnly':True,'mediaOpened':False,'liveProbeVerified':False,
            'actualRegistrationVerified':False,'nativeHttpVerified':False,'diskProjectSaveReopenVerified':False,
            'browserVerified':False,'rendererVerified':False,'mcpVerified':False,
            'externalHostVerified':False,'fullFeatureComplete':False}


def main():
    need(os.environ.get('CUT_OTIO_CI_PROOF')=='1' and sys.version_info[:3]==(3,13,17)
         and platform.system()=='Darwin' and platform.machine()=='arm64'
         and sys.flags.isolated and sys.dont_write_bytecode and not sys.flags.optimize
         and Path.cwd()==ROOT and not SOURCE.exists())
    # No path decoding or media opening; all project inputs are authored
    # source data. Audit hook is additional Python-layer fail-closed control,
    # not native sandbox evidence. The CI job uses a network-denied profile.
    def audit(event,args):
        if event=='open' and args and isinstance(args[0],(str,bytes,os.PathLike)):
            path=os.fsdecode(args[0])
            if '/CUT-OTIO-SDK-SYNTHETIC-NEVER-OPEN' in path:raise RuntimeError('synthetic media opening refused')
        if event.startswith('socket.') or event in ('subprocess.Popen','os.system','os.exec','os.posix_spawn'):
            raise RuntimeError('unexpected side effect refused')
    sys.addaudithook(audit)
    sys.path.insert(0,str(ROOT))
    import opentimelineio as sdk
    need(importlib.metadata.version('opentimelineio')=='0.18.1'
         and Path(sdk.__file__).resolve().is_relative_to(Path(sys.prefix).resolve()))
    print(json.dumps(roundtrip(sdk),sort_keys=True,ensure_ascii=True))


if __name__=='__main__':main()
