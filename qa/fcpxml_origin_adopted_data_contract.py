"""Read-free contract for adopting the exact independently observed source receipt.

An authorized caller supplies fixed receipt, source and raw probe bytes; this
module has no file/command/socket entry point. Application validation and
serializer code run with fixture-only adapters, not a registered media store or
a live FFprobe. It is not a native HTTP, Save/Load, host, or rendered proof.
The constants bind the successful explicit-VUI fixture, not an authorization
to open it; any future reader/launcher requires its own scoped approval.
"""
from __future__ import annotations
import copy
from fractions import Fraction
import hashlib
import json
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree as ET

from qa import fcpxml_origin_media_contract as contract
from qa import fcpxml_origin_probe_contract as prepare

ROOT=Path('/private/tmp/cut-fcpxml-origin-media-fixture-explicit-vui-185')
RECEIPT_SHA='e546bbf0f06ae3f5c8b80d4301900f67ece2b68574b9bbf590647ef6c0e6e44a'
FFPROBE_SHA='3ab81763b06d8b3ab4a11d24ed85cca0ea6697e862362be48d532c7e944e920c'
SOURCE_SHA={
    'Origin Picture.mp4':'2f79a1b3f87b9be2f5fe3bebfac7228d9cd24d7df6aae49a4749c429e6ce3c82',
    'Origin Sound.wav':'ae55c16061066829b4ae3424f41465f84eb908653df12378f8684307b3318de9',
}
PROBE_SHA={
    'Origin Picture.mp4':'e4632dcf47f85ee6f113454d4d66f35fff14a2a0dcead6187cccf22a9bcea4fd',
    'Origin Sound.wav':'6a5470215beaf169378770863e07fb6a52a059a803baa926286b2f997eca9e86',
}
XML_SHA='d536c8573571cb94bd74f8660fdb7d7f0e1cfa5c0274a1c6452c3653652a737e'
CAP=16*1024**2
ERROR='FCPXML adopted fixture evidence refused'


def need(ok):
    if not ok:raise ValueError(ERROR)


def digest(body,cap):
    need(type(body) is bytes and 0<len(body)<=cap)
    return hashlib.sha256(body).hexdigest()


def _decode(raw):
    return json.loads(raw,object_pairs_hook=contract.unique)


def adopt(receipt,sources,probes,xml):
    """Check fixed supplied byte identity, raw-to-normalized proof, exact PCM.

    No digest is accepted from a caller as approval. No path opens, no
    process launch and no caller-selected filenames or clip parameters.
    """
    need(prepare.ROOT==ROOT and type(sources) is dict and type(probes) is dict)
    need(set(sources)==set(probes)==set(contract.NAMES))
    need(digest(receipt,contract.CAP)==RECEIPT_SHA and
         digest(xml,64*1024)==XML_SHA)
    for name in contract.NAMES:
        need(digest(sources[name],CAP)==SOURCE_SHA[name]
             and digest(probes[name],prepare.CLOCK_CAP)==PROBE_SHA[name])
    accepted=contract.receipt(receipt,approved_receipt_sha=RECEIPT_SHA,
        approved_tool_sha=FFPROBE_SHA,approved_source_sha=SOURCE_SHA,
        approved_probe_sha=PROBE_SHA)
    need(accepted['contractValid'] is True and accepted['videoFrames']==100
         and accepted['audioSamples']==48000)
    rows=_decode(receipt)['sources']
    observations={}
    for name in contract.NAMES:
        norm=prepare.normalize_probe(name,probes[name])
        need(contract.strict_equal(norm,{'stream':rows[name]['stream'],'spans':rows[name]['spans']}))
        observations[ROOT/name]=_decode(probes[name])
    need(prepare.validate_dc_wav(sources[contract.NAMES[1]]) is True)
    return observations


def _clock(value):
    need(type(value) is str and value.endswith('s'))
    return Fraction(value[:-1])


def _check_export(result):
    """Fixed independent FCPXML geometry oracle, no exporter helper reuse."""
    need(result['cuts']==2 and result['audioCuts']==1)
    need(all(not result[k] for k in ('omittedClips','omittedEffects','omittedMarkers',
                                    'omittedAudioCuts','ignoredRange')))
    # Explicit video-only clips are muted by the import path. The existing
    # serializer counts those two silent-source volume edits as warnings.
    # Do not conceal that report or mistake it for audio essence loss.
    need(result['omittedAudioEdits']==2)
    root=ET.fromstring(result['xml'])
    need(root.tag=='fcpxml' and root.get('version')=='1.10')
    res=root.find('resources');seq=root.find('./library/event/project/sequence')
    need(res is not None and seq is not None and seq.get('tcFormat')=='NDF')
    need(_clock(seq.get('tcStart'))==3600 and _clock(seq.get('duration'))==2)
    formats=res.findall('format');assets=res.findall('asset')
    need(len(formats)==1 and len(assets)==2 and len(res)==3)
    fmt=formats[0]
    need((fmt.get('width'),fmt.get('height'),_clock(fmt.get('frameDuration')))==('1280','720',Fraction(1,25)))
    need(seq.get('format')==fmt.get('id'))
    media={a.get('name'):a for a in assets}
    need(set(media)==set(contract.NAMES))
    picture,sound=(media[n] for n in contract.NAMES)
    for row,name,dur,video,audio in ((picture,contract.NAMES[0],4,'1','0'),
                                     (sound,contract.NAMES[1],1,'0','1')):
        need(_clock(row.get('start'))==0 and _clock(row.get('duration'))==dur
             and row.get('hasVideo')==video and row.get('hasAudio')==audio
             and len(row)==1 and row[0].tag=='media-rep' and row[0].get('kind')=='original-media'
             and row[0].get('src')==(ROOT/name).as_uri())
    need(picture.get('format')==fmt.get('id')
         and (sound.get('audioRate'),sound.get('audioChannels'),sound.get('audioSources'))==('48000','2','1'))
    spine=seq.find('spine');need(spine is not None and len(spine)==4)
    rows=[(n.tag,_clock(n.get('offset'))*25,_clock(n.get('start'))*25,_clock(n.get('duration'))*25) for n in spine]
    need(rows==[('gap',90000,0,3),('asset-clip',90003,7,19),('gap',90022,0,11),('asset-clip',90033,53,17)])
    need(all(len(spine[i])==0 for i in (0,2,3)) and len(spine[1])==1)
    need(all(spine[i].get('ref')==picture.get('id') and spine[i].get('srcEnable')=='video' for i in (1,3)))
    anchor=spine[1][0]
    need(anchor.tag=='asset-clip' and anchor.get('ref')==sound.get('id')
         and anchor.get('lane')=='-1' and anchor.get('srcEnable')=='audio' and len(anchor)==0)
    need(tuple(_clock(anchor.get(k))*25 for k in ('offset','start','duration'))==(10,8,6))


def roundtrip(receipt,sources,probes,xml):
    """Run the actual native data validator/serializer with adopted raw probes.

    Exact in-memory JSON revalidation is not disk save/reopen. Adapters are
    intentionally private and do not perform media registration. The exact
    passed source probes were measured elsewhere and are not re-executed here.
    """
    observed=adopt(receipt,sources,probes,xml)
    import server
    import fcpxml_import
    import fcpxml_export
    import exchange_preflight
    picture,sound=(ROOT/n for n in contract.NAMES)
    assets={
        'v':({'id':'v','name':picture.name,'type':'video','width':1280,'height':720,
              'duration':4,'hasAudio':False,'reverseSource':{'fps':25,'frames':100}},picture),
        'a':({'id':'a','name':sound.name,'type':'audio','duration':1,'hasAudio':True,
              'aafPcmSource':{'samples':48000},'sourceMetadata':{'audio':[{'channels':2}]}},sound),
    }
    initial_assets=copy.deepcopy(assets);initial_observed=copy.deepcopy(observed)
    read_calls=[];validate_calls=[]
    def read(aid):
        need(aid in assets)
        read_calls.append(aid)
        return copy.deepcopy(assets[aid])
    probe_calls=[]
    def inspect(path,_deadline):
        need(type(path) is type(picture) and path in observed)
        probe_calls.append(path)
        return copy.deepcopy(observed[path])
    native_validate=server.validate
    def validate(project):
        validate_calls.append(True)
        return native_validate(project,isolated_assets=assets)
    def imported(doc):
        return fcpxml_import.import_fcpxml({'xml':doc,'assetIds':['v','a'],'preserveNdfOrigin':True},
                                          read,validate)['project']
    def shape(p):
        need((p['width'],p['height'],p['fps'],p['aafTimecode'])==
             (1280,720,25,{'fps':25,'startFrame':90000}))
        result=[(c['kind'],c.get('assetId'),c['start'],c['sourceIn'],c['duration'],c['volume']) for c in p['clips']]
        expected=[('video','v',3/25,7/25,19/25,0),
                  ('video','v',33/25,53/25,17/25,0),
                  ('audio','a',6/25,8/25,6/25,1)]
        need(result==expected)
        return result
    first=imported(xml.decode('utf-8'));shape(first)
    reopened=validate(json.loads(json.dumps(first)))
    old_shape=shape(reopened);before=copy.deepcopy(reopened)
    with patch.object(server,'validate',side_effect=validate),patch.object(server,'read_asset',side_effect=read),patch.object(server,'inspect_fcpxml_asset',side_effect=inspect):
        kind='fcpxml-origin-with-wav'
        result=server.run_exchange_export(kind,reopened)
        _check_export(result)
        need(probe_calls==[picture,sound]);probe_calls.clear()
        summary=exchange_preflight.check({'format':kind,'project':reopened},server.run_exchange_export)
        need(summary=={'status':'review','format':kind,'warnings':[{'code':'audio-edits','count':2}],
                       'cuts':2,'audioCuts':1})
        need(probe_calls==[picture,sound]);probe_calls.clear()
        again=imported(result['xml']);need(shape(again)==old_shape)
        _check_export(server.run_exchange_export(kind,again))
        need(probe_calls==[picture,sound]);probe_calls.clear()
        bad=copy.deepcopy(reopened);bad['aafTimecode']={'fps':25,'startFrame':86400*25-1}
        bad_before=copy.deepcopy(bad)
        need(exchange_preflight.check({'format':kind,'project':bad},server.run_exchange_export)['status']=='blocked')
        need(not probe_calls and bad==bad_before)
        # Metadata-only synthetic binding: no real AAF registration is
        # asserted. A populated binding tied to unresolved IDs must not be
        # dropped by native validation before the new explicit route refuses.
        def umid(n):return 'urn:smpte:umid:060a2b34'+'.00000000'*6+f'.{n:08x}'
        bound=copy.deepcopy(reopened)
        bound['aafReferenceBinding']={kind:dict(assetId=aid,span=span,masterId=umid(n),sourceId=umid(n+1),
                                                   masterSlot=1,sourceSlot=1)
            for kind,aid,span,n in (('video','unavailable-v',100,1),('audio','unavailable-a',48000,3))}
        bound_before=copy.deepcopy(bound)
        read_calls.clear();validate_calls.clear()
        refused=0
        for form,include in (('fcpxml-origin',False),(kind,True)):
            try:server.run_exchange_export(form,bound)
            except ValueError as e:need(str(e)==fcpxml_export.ORIGIN_BINDING);refused+=1
            else:need(False)
            need(exchange_preflight.check({'format':form,'project':bound},server.run_exchange_export)==
                 {'status':'blocked','format':form,'issue':fcpxml_export.ORIGIN_BINDING});refused+=1
            try:fcpxml_export.export_fcpxml(bound,read,lambda path:inspect(path,None),
                                             include_wav=include,preserve_ndf_origin=True)
            except ValueError as e:need(str(e)==fcpxml_export.ORIGIN_BINDING);refused+=1
            else:need(False)
        need(refused==6 and not read_calls and not validate_calls and not probe_calls and bound==bound_before)
    need(reopened==before and assets==initial_assets and observed==initial_observed)
    return {'receiptAndSuppliedSourceProbePinsMatch':True,'suppliedProbeNormalizationExact':True,
            'suppliedPcmSamplesExact':48000,'suppliedPictureFramesExact':100,
            'nativeDataValidationExact':True,'inMemoryJsonRevalidationExact':True,
            'nativeDataExportReimportExact':True,'ndfStartFrame':90000,'pictureCuts':2,'wavCuts':1,
            'invalidEndClockRefusedBeforeProbeAdapter':True,'preflightSummaryExact':True,
            'unrepresentedBindingRefusalsBeforeMedia':6,
            'sourceAndDraftDataUnchanged':True,
            'liveProbeVerified':False,'actualRegistrationVerified':False,'diskSaveReopenVerified':False,
            'nativeHttpVerified':False,'browserVerified':False,'rendererVerified':False,'mcpVerified':False,
            'externalHostVerified':False,'osContainmentVerified':False}
