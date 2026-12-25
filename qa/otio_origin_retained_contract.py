"""Fixed OTIO data-path witness for an existing retained synthetic source pair.

No path is opened here, no probe subprocess/server/network is started. The
optional existing retained-source test may supply its independently pinned
source metadata *after* its unchanged state verification. Pure tests provide
synthetic metadata only; neither path claims media decoding or host execution.
"""
import copy
import json
from pathlib import Path

import otio_export
import otio_import

ROOT=Path('/private/tmp/cut-kden-migration-clock-schema-166')
PINS=(
    'e173723a6951547c01d00acaa4a22ecdb78052de95a4bbd3c157dd95828ebb35',
    'b817c7b89b740ff60e310cafacce4c5c21c3d56a8af48cf5e703f794ddcc1818',
    'ac04cd9a3f6ecdf4f300a5f1f7c8d40c5b222ddd4c44f98be95ebb9f9669ab98',
    '3a4279ac03f96f7fea460935164c8f2ced56eb9d13a8f82a8156af9365e05b6c',
)
FPS,W,H=30,1280,720
ORIGIN=111697  # 01:02:03:07 NDF
FRAMES=16
NAMES={'red':'red.mp4','blue':'blue.mp4'}
ROWS=(('blue',2,4,3),('red',9,1,4),('blue',14,9,2))
EXPECTED={
    'relativeCutsAndGapsExact':True,'nativeSequenceClockExact':True,
    'nativeValidationReopenExact':True,'otioReexportReimportExact':True,
    'invalidClockRefusals':4,'sourceMetadataUnchanged':True,
    'sourceBytesVerifiedHere':False,'actualProbeRun':False,
    'sdkVerified':False,'httpVerified':False,'hostVerified':False,
    'renderVerified':False,'mcpVerified':False,
}


def need(test):
    if not test:raise ValueError('fixed OTIO origin source contract refused')


def bound_request(root,pins):
    # A lexical gate only; does not establish file identity. Existing retained
    # test verifies these pins separately using the approved receipt reader.
    return type(root) is type(ROOT) and root==ROOT and tuple(pins)==PINS


def time(frame):
    return {'OTIO_SCHEMA':'RationalTime.1','rate':30.0,'value':float(frame)}


def span(start,length):
    return {'OTIO_SCHEMA':'TimeRange.1','start_time':time(start),'duration':time(length)}


def authored():
    def gap(length):return {'OTIO_SCHEMA':'Gap.1','source_range':span(0,length)}
    def cut(name,trim,length):
        return {'OTIO_SCHEMA':'Clip.2','source_range':span(trim,length),
                'active_media_reference_key':'Main','media_references':{'Main':{
                    'OTIO_SCHEMA':'ExternalReference.1','target_url':(ROOT/NAMES[name]).as_uri(),
                    'available_range':span(0,12)}}}
    # Independent authored sequence, distinct from the Kdenlive bridge's
    # existing zero-based cuts; all source trims fit its fixed 12-frame media.
    return {'OTIO_SCHEMA':'Timeline.1','name':'Synthetic sequence origin',
            'global_start_time':time(ORIGIN),'tracks':{'OTIO_SCHEMA':'Stack.1',
                'children':[{'OTIO_SCHEMA':'Track.1','kind':'Video','name':'Picture','children':[
                    gap(2),cut('blue',4,3),gap(4),cut('red',1,4),gap(1),cut('blue',9,2)]}]}}


def request(wire):
    return {'otio':json.dumps(wire,ensure_ascii=False,allow_nan=False),
            'assetIds':['red','blue'],'fps':FPS,'width':W,'height':H}


def exact_project(project):
    need((project.get('width'),project.get('height'),project.get('fps'))==(W,H,FPS))
    need(project.get('aafTimecode')=={'fps':FPS,'startFrame':ORIGIN})
    need(type(project['aafTimecode']['startFrame']) is int and type(project['aafTimecode']['fps']) is int)
    tracks,clips=project['tracks'],project['clips']
    need(len(tracks)==1 and tracks[0]['type']=='visual' and tracks[0]['name']=='Picture')
    need(len(clips)==3 and {a['id'] for a in project['assets']}==set(NAMES))
    for clip,(aid,record,trim,length) in zip(clips,ROWS,strict=True):
        need(clip['kind']=='video' and clip['trackId']==tracks[0]['id'] and clip['assetId']==aid)
        # Independently specified frame positions; no product clock reader.
        need(tuple(clip[k] for k in ('start','sourceIn','duration'))==(record/FPS,trim/FPS,length/FPS))


def exact_wire(wire):
    need(wire['OTIO_SCHEMA']=='Timeline.1' and wire['global_start_time']==time(ORIGIN))
    tracks=wire['tracks']['children']
    need(len(tracks)==1 and tracks[0]['kind']=='Video' and tracks[0]['name']=='Picture')
    children=tracks[0]['children']
    expected=(('Gap.1',0,2),('Clip.2',4,3),('Gap.1',0,4),
              ('Clip.2',1,4),('Gap.1',0,1),('Clip.2',9,2))
    need(len(children)==len(expected))
    refs=iter(('blue','red','blue'))
    for child,(schema,trim,length) in zip(children,expected,strict=True):
        need(child['OTIO_SCHEMA']==schema and child['source_range']==span(trim,length))
        if schema=='Clip.2':
            key=child['active_media_reference_key']
            sources=child['media_references']
            need(set(sources)=={key})
            ref=sources[key];aid=next(refs)
            need(ref['OTIO_SCHEMA']=='ExternalReference.1' and ref['target_url']==(ROOT/NAMES[aid]).as_uri()
                 and ref['available_range']==span(0,12))


def verify(root,pins,refs,probes,validate):
    need(bound_request(root,pins))
    need(type(refs) is dict and set(refs)==set(NAMES) and type(probes) is dict
         and set(probes)=={ROOT/name for name in NAMES.values()})
    for aid,name in NAMES.items():
        asset,path=refs[aid]
        need(path==ROOT/name and asset.get('id')==aid and asset.get('name')==name
             and asset.get('type')=='video' and asset.get('duration')==12/FPS
             and asset.get('hasAudio') is False and asset.get('width')==W and asset.get('height')==H)
        # Fixed expected source clock, independent of the application's media
        # gate and no inference from source names or equal duration alone.
        probe=probes[path];need(type(probe) is dict and set(probe)=={'streams'}
                                and len(probe['streams'])==1)
        s=probe['streams'][0]
        need({k:s.get(k) for k in ('codec_type','codec_name','width','height',
              'avg_frame_rate','r_frame_rate','nb_frames')}==
             {'codec_type':'video','codec_name':'h264','width':W,'height':H,
              'avg_frame_rate':'30/1','r_frame_rate':'30/1','nb_frames':'12'})
    before=copy.deepcopy((refs,probes))
    payload=request(authored());unchanged=copy.deepcopy(payload)
    result=otio_import.preview(payload,refs.__getitem__,probes.__getitem__,validate)
    need((result['cuts'],result['gaps'],result['frames'])==(3,3,FRAMES))
    exact_project(result['project'])
    reopened=validate(result['project']);exact_project(reopened)
    need(reopened==result['project'])
    exported=otio_export.export_otio(reopened,refs.__getitem__,probes.__getitem__)
    need(exported['cuts']==3 and exported['localPaths'] is True)
    wire=json.loads(exported['otio']);exact_wire(wire)
    imported=otio_import.preview(request(wire),refs.__getitem__,probes.__getitem__,validate)
    exact_project(imported['project'])
    need((imported['cuts'],imported['gaps'],imported['frames'])==(3,3,FRAMES))

    # Rejected before either caller can resolve or open any registered source.
    def never(*_):raise AssertionError('invalid clock reached media/validation')
    for bad in (time(86400*FPS),time(86400*FPS-FRAMES+1),time(1.5),{**time(5),'rate':25.0}):
        doc=authored();doc['global_start_time']=bad
        try:otio_import.preview(request(doc),never,never,never)
        except ValueError:pass
        else:raise ValueError('invalid clock accepted')
    need(payload==unchanged and (refs,probes)==before)
    return EXPECTED.copy()
