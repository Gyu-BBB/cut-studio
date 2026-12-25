"""Read-free OTIO native-data proof using the same sealed actual VUI receipt.

The fixed source/probe evidence is revalidated by the already reviewed
FCPXML adoption contract. Only the independently authored silent picture
OTIO is edited. Nothing in this module opens media, launches probes, or
uses real registration, HTTP, SDK, renderer, disk drafts, or host runtime.
"""
import copy
import json
from unittest.mock import patch

from qa import fcpxml_origin_adopted_data_contract as adopted

ROOT=adopted.ROOT
PICTURE=ROOT/'Origin Picture.mp4'
FPS,W,H=25,1280,720
ORIGIN=91357
FRAMES=30
CUTS=((2,12,5),(10,53,9),(23,93,7))
WIRE=(('Gap.1',0,2),('Clip.2',12,5),('Gap.1',0,3),
      ('Clip.2',53,9),('Gap.1',0,4),('Clip.2',93,7))
ERROR='OTIO adopted fixture evidence refused'


def need(ok):
    if not ok:raise ValueError(ERROR)


def time(frame,rate=FPS):
    return {'OTIO_SCHEMA':'RationalTime.1','rate':float(rate),'value':float(frame)}


def span(start,length):
    return {'OTIO_SCHEMA':'TimeRange.1','start_time':time(start),'duration':time(length)}


def document(origin=ORIGIN):
    # Independent wire authoring; no use of OTIO product helpers.
    children=[]
    for schema,trim,length in WIRE:
        row={'OTIO_SCHEMA':schema,'source_range':span(trim,length)}
        if schema=='Clip.2':
            row.update(media_references={'Main':{'OTIO_SCHEMA':'ExternalReference.1',
                        'target_url':PICTURE.as_uri(),'available_range':span(0,100)}},
                       active_media_reference_key='Main')
        children.append(row)
    return {'OTIO_SCHEMA':'Timeline.1','name':'Adopted silent picture OTIO',
            'global_start_time':time(origin),'tracks':{'OTIO_SCHEMA':'Stack.1','children':[
                {'OTIO_SCHEMA':'Track.1','kind':'Video','name':'Picture','children':children}]}}


def request(wire):
    return {'otio':json.dumps(wire,ensure_ascii=False,allow_nan=False),
            'assetIds':['picture'],'fps':FPS,'width':W,'height':H}


def exact_project(p,origin):
    need((p['fps'],p['width'],p['height'])==(FPS,W,H))
    if origin:
        need(p.get('aafTimecode')=={'fps':FPS,'startFrame':origin}
             and type(p['aafTimecode']['fps']) is int and type(p['aafTimecode']['startFrame']) is int)
    else:need('aafTimecode' not in p)
    need(len(p['tracks'])==1 and p['tracks'][0]['type']=='visual' and p['tracks'][0]['name']=='Picture')
    need(len(p['assets'])==1 and p['assets'][0]['id']=='picture' and p['assets'][0]['hasAudio'] is False)
    need(len(p['clips'])==3)
    for c,(record,trim,length) in zip(p['clips'],CUTS,strict=True):
        need(c['kind']=='video' and c['assetId']=='picture' and c['trackId']==p['tracks'][0]['id'])
        need(tuple(c[k] for k in ('start','sourceIn','duration'))==(record/FPS,trim/FPS,length/FPS))


def exact_wire(result,origin):
    need(result.get('cuts')==3 and result.get('localPaths') is True)
    doc=json.loads(result['otio']);need(doc['OTIO_SCHEMA']=='Timeline.1' and doc['global_start_time']==time(origin))
    tracks=doc['tracks']['children'];need(len(tracks)==1 and tracks[0]['kind']=='Video' and tracks[0]['name']=='Picture')
    children=tracks[0]['children'];need(len(children)==len(WIRE))
    for c,(schema,trim,length) in zip(children,WIRE,strict=True):
        need(c['OTIO_SCHEMA']==schema and c['source_range']==span(trim,length))
        if schema=='Clip.2':
            key=c['active_media_reference_key'];refs=c['media_references'];need(set(refs)=={key})
            ref=refs[key];need(ref['OTIO_SCHEMA']=='ExternalReference.1'
                and ref['target_url']==PICTURE.as_uri() and ref['available_range']==span(0,100))
    return doc


def roundtrip(receipt,sources,probes,xml):
    # The entire earlier adopted evidence predicate is kept, including the
    # WAV proof and source inventory; the sound is not an OTIO asset.
    observed=adopted.adopt(receipt,sources,probes,xml)
    import server
    import otio_import
    import otio_export
    import exchange_preflight
    assets={'picture':({'id':'picture','name':PICTURE.name,'type':'video','width':W,'height':H,
                       'duration':4,'hasAudio':False,'reverseSource':{'fps':FPS,'frames':100}},PICTURE)}
    before=copy.deepcopy((assets,observed))
    reads=[];inspects=[];validations=[]
    def read(aid):
        need(aid=='picture');reads.append(aid);return copy.deepcopy(assets[aid])
    def inspect(path,_deadline=None):
        need(type(path) is type(PICTURE) and path==PICTURE);inspects.append(path)
        return copy.deepcopy(observed[path])
    native=server.validate
    def validate(p):
        validations.append(True);return native(p,isolated_assets=assets)
    def import_doc(wire,origin):
        payload=request(wire);original=copy.deepcopy(payload)
        r=otio_import.preview(payload,read,inspect,validate)
        need((r['cuts'],r['gaps'],r['frames'])==(3,3,FRAMES) and payload==original)
        exact_project(r['project'],origin)
        return r['project']
    def calls(n):
        need(reads==['picture']*n and inspects==[PICTURE]*n)
        reads.clear();inspects.clear()
    original=document();wire_before=copy.deepcopy(original)
    p=import_doc(original,ORIGIN);calls(1)
    reopened=validate(json.loads(json.dumps(p)));exact_project(reopened,ORIGIN)
    need(reopened==p);initial=copy.deepcopy(reopened)
    with patch.object(server,'validate',side_effect=validate),patch.object(server,'read_asset',side_effect=read),patch.object(server,'inspect_fcpxml_asset',side_effect=inspect):
        result=server.run_exchange_export('otio',reopened)
        wire=exact_wire(result,ORIGIN);calls(1)
        need(exchange_preflight.check({'format':'otio','project':reopened},server.run_exchange_export)==
             {'format':'otio','status':'review','warnings':[{'code':'local-media-paths','count':1}],'cuts':3});calls(1)
        again=import_doc(wire,ORIGIN);calls(1)
        exact_wire(server.run_exchange_export('otio',again),ORIGIN);calls(1)
        for mode in ('zero','missing','null'):
            old=document(0)
            if mode=='missing':old.pop('global_start_time')
            elif mode=='null':old['global_start_time']=None
            zero=import_doc(old,0);calls(1)
            exact_wire(server.run_exchange_export('otio',zero),0);calls(1)
        validations.clear()
        for bad in (time(86400*FPS),time(86400*FPS-FRAMES+1),time(1.5),time(6,30)):
            invalid=document();invalid['global_start_time']=bad
            try:otio_import.preview(request(invalid),read,inspect,validate)
            except ValueError:pass
            else:need(False)
        need(not reads and not inspects and not validations)
        bad=copy.deepcopy(reopened);bad['aafTimecode']={'fps':FPS,'startFrame':86400*FPS-FRAMES+1}
        bad_before=copy.deepcopy(bad)
        need(exchange_preflight.check({'format':'otio','project':bad},server.run_exchange_export)['status']=='blocked')
        need(not reads and not inspects and bad==bad_before)
        def umid(n):return 'urn:smpte:umid:060a2b34'+'.00000000'*6+f'.{n:08x}'
        bound=copy.deepcopy(reopened)
        bound['aafReferenceBinding']={kind:dict(assetId=aid,span=span,masterId=umid(n),sourceId=umid(n+1),
                                                   masterSlot=1,sourceSlot=1)
            for kind,aid,span,n in (('video','unavailable-v',100,1),('audio','unavailable-a',48000,3))}
        bound_before=copy.deepcopy(bound);validations.clear();refused=0
        try:server.run_exchange_export('otio',bound)
        except ValueError as e:need(str(e)==otio_export.BINDING);refused+=1
        else:need(False)
        need(exchange_preflight.check({'format':'otio','project':bound},server.run_exchange_export)==
             {'format':'otio','status':'blocked','issue':otio_export.BINDING});refused+=1
        try:otio_export.export_otio(bound,read,inspect)
        except ValueError as e:need(str(e)==otio_export.BINDING);refused+=1
        else:need(False)
        need(refused==3 and not reads and not inspects and not validations and bound==bound_before)
    need((assets,observed)==before and original==wire_before and reopened==initial)
    return {'receiptAndSuppliedSourceProbePinsMatch':True,'suppliedProbeNormalizationExact':True,
            'suppliedPictureFramesExact':100,'nativeDataValidationExact':True,'inMemoryJsonRevalidationExact':True,
            'nativeDataExportReimportExact':True,'ndfStartFrame':ORIGIN,'pictureCuts':3,'gaps':3,'relativeFrames':FRAMES,
            'zeroOriginProfilesExact':3,'invalidInputClockRefusalsBeforeMediaOrValidation':4,
            'invalidEndClockRefusedBeforeProbeAdapter':True,'preflightSummaryExact':True,
            'unrepresentedBindingRefusalsBeforeMedia':3,'sourceAndDraftDataUnchanged':True,
            'liveProbeVerified':False,'actualRegistrationVerified':False,'diskSaveReopenVerified':False,
            'nativeHttpVerified':False,'browserVerified':False,'rendererVerified':False,'sdkVerified':False,
            'mcpVerified':False,'externalHostVerified':False,'osContainmentVerified':False}
