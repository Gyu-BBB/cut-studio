"""Declared native timing, synthetic structure and optional exact CC0 witness."""
import asyncio
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from mcp_approved_premiere_timing import ApprovedPremiereTimingStore
from mcp_read_store import ReadFault
from premiere_native_timing import project_timing
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client,PRIVATE_PATH
from test_mcp_premiere_native_inventory import (SAMPLE_SHA,PRIVATE_LABEL,TRACK,SEQ,MEDIA,seed,TOKEN)

FLAG='--approve-premiere-native-timing'
TOOL='get_approved_premiere_native_timing'
MASTER='a1b020f6-09be-4c0a-85df-6afa75c0c2ea'
UNIT=8_475_667_200
SOURCE_ZERO=914_456_685_542_400
START=3*UNIT
END=7*UNIT
OUT=SOURCE_ZERO+END-START


def graph(*,version=38,zero=False,adjustment=False):
    s=0 if zero else START
    start='' if zero and version==45 else f'<Start>{s}</Start>'
    end=END if not zero else 4*UNIT
    rev=4 if version==45 else 3
    flag='true' if adjustment else 'false'
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<PremiereData Version="3">
<Project ObjectRef="1"/>
<Project ObjectID="1" ClassID="62ad66dd-0dcd-42da-a660-6d8fbde94876" Version="{version}"/>
<Sequence ObjectUID="{SEQ}"><Name>{PRIVATE_LABEL}</Name>
 <TrackGroups><TrackGroup Index="0"><Second ObjectRef="8"/></TrackGroup></TrackGroups>
</Sequence>
<VideoTrackGroup ObjectID="8"><TrackGroup><FrameRate>{UNIT}</FrameRate>
 <Tracks><Track Index="0" ObjectURef="{TRACK}"/></Tracks></TrackGroup>
</VideoTrackGroup>
<VideoClipTrack ObjectUID="{TRACK}"><ClipTrack>
 <Track><Index>0</Index></Track>
 <ClipItems><TrackItems><TrackItem Index="0" ObjectRef="9"/></TrackItems></ClipItems>
</ClipTrack></VideoClipTrack>
<VideoClipTrackItem ObjectID="9"><ClipTrackItem Version="8">
 <TrackItem Version="{rev}">{start}<End>{end}</End></TrackItem>
 <SubClip ObjectRef="10"/>
</ClipTrackItem></VideoClipTrackItem>
<SubClip ObjectID="10"><Clip ObjectRef="11"/><MasterClip ObjectURef="{MASTER}"/>
 <Name>{PRIVATE_LABEL}</Name></SubClip>
<VideoClip ObjectID="11"><Clip Version="18"><Source ObjectRef="12"/>
 <InPoint>{SOURCE_ZERO}</InPoint><OutPoint>{OUT}</OutPoint></Clip>
 <AdjustmentLayer>{flag}</AdjustmentLayer></VideoClip>
<VideoMediaSource ObjectID="12"><MediaSource><Media ObjectURef="{MEDIA}"/></MediaSource></VideoMediaSource>
<MasterClip ObjectUID="{MASTER}"><IsAdjustmentLayer>{flag}</IsAdjustmentLayer></MasterClip>
<Media ObjectUID="{MEDIA}"><FilePath>{PRIVATE_PATH}</FilePath></Media>
</PremiereData>'''.encode()


def exact_actual(raw):
    result=project_timing(raw)
    selfseq=result['sequences'][0]
    assert len(result['sequences'])==1 and [selfseq[k] for k in ('videoRateNumerator','videoRateDenominator','audioRateHz')]==[30000,1001,44100]
    assert len(selfseq['tracks'])==6
    items=[item for track in selfseq['tracks'] for item in track['items']]
    assert len(items)==3
    for row in items[:2]:
        assert [row[k] for k in ('timelineStartFrame','timelineEndFrame','declaredSourceInTicks','declaredSourceOutTicks','sourceState','mediaObjectOrdinal')]==[149,298,'914456685542400','915719559955200','adjustment_layer_requires_recreation',None]
    assert [items[2][k] for k in ('timelineStartFrame','timelineEndFrame','timelineStartTicks','timelineEndTicks','declaredSourceInTicks','declaredSourceOutTicks','sourceState','mediaObjectOrdinal','timelineOnSequenceAudioSampleGrid')]==[149,2596,'1262874412800','22002832051200','0','20739957638400','unresolved_media_object',3,False]
    assert result['adjustmentLayerItems']==2 and result['unresolvedMediaItems']==1
    return result


class NativeTimingQA(unittest.TestCase):
    def test_declared_exact_projection(self):
        for version,zero,adjustment in ((38,False,False),(45,True,True),(45,False,False)):
            raw=gzip.compress(graph(version=version,zero=zero,adjustment=adjustment))
            r=project_timing(raw)
            s=r['sequences'][0]
            self.assertEqual((s['videoRateNumerator'],s['videoRateDenominator']),(30000,1001))
            item=s['tracks'][0]['items'][0]
            self.assertEqual((item['timelineStartFrame'],item['timelineEndFrame']),(0,4) if zero else (3,7))
            self.assertEqual((item['declaredSourceInTicks'],item['declaredSourceOutTicks']),(str(SOURCE_ZERO),str(OUT)))
            self.assertEqual(item['sourceState'],'adjustment_layer_requires_recreation' if adjustment else 'unresolved_media_object')
            self.assertEqual(item['mediaObjectOrdinal'],None if adjustment else 1)
            for k in ('sourceOffsetNormalized','sourceAssignmentsVerified','effectsVerified','hostRunVerified','actualRenderParityVerified','mediaOpened','pathsReturned','nativeImportSupported','projectModified'):
                self.assertIs(r[k],False)
            for secret in (PRIVATE_LABEL,PRIVATE_PATH,SEQ,TRACK,MEDIA,MASTER):
                self.assertNotIn(secret,json.dumps(r))

    def test_unsupported_or_ambiguous_time_and_source(self):
        b=graph()
        for raw in (b.replace(f'<Start>{START}</Start>'.encode(),b''),
                    b.replace(f'<Start>{START}</Start>'.encode(),f'<Start>{START+1}</Start>'.encode()).replace(f'<OutPoint>{OUT}</OutPoint>'.encode(),f'<OutPoint>{OUT-1}</OutPoint>'.encode()),
                    b.replace(f'<OutPoint>{OUT}</OutPoint>'.encode(),f'<OutPoint>{OUT+1}</OutPoint>'.encode()),
                    b.replace(b'<InPoint>',b'<PlaybackSpeed>2</PlaybackSpeed><InPoint>'),
                    b.replace(b'<InPoint>',b'<TimeRemapping ObjectRef="1"/><InPoint>'),
                    b.replace(b'<InPoint>',b'<Reverse>true</Reverse><InPoint>'),
                    b.replace(b'<SubClip ObjectRef="10"/>',b'<SubClip ObjectRef="10"/><HeadTransition ObjectRef="12"/>'),
                    b.replace(b'</PremiereData>',b'<VideoTransitionTrackItem ObjectID="53"/></PremiereData>'),
                    b.replace(b'<FrameRate>8475667200</FrameRate>',b'<FrameRate>320</FrameRate>'),
                    b.replace(b'<Track Index="0"',b'<Track Index="1"'),
                    b.replace(b'<TrackItem Index="0"',b'<TrackItem Index="1"'),
                    b.replace(b'<Index>0</Index>',b'<Index>1</Index>'),
                    b.replace(b'<Source ObjectRef="12"/>',b'<Source ObjectRef="99"/>'),
                    b.replace(b'VideoMediaSource',b'VideoSequenceSource'),
                    b.replace(b'<AdjustmentLayer>false</AdjustmentLayer>',b'<AdjustmentLayer>true</AdjustmentLayer>'),
                    b.replace(b'<Clip Version="18">',b'<Clip Version="19">')):
            with self.subTest(prefix=raw[:50]),self.assertRaises(ValueError):
                project_timing(raw)

    def test_staged_identity_and_privacy(self):
        raw=graph()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p=seed(root,raw)
            s=ApprovedPremiereTimingStore(root,(TOKEN,hashlib.sha256(raw).hexdigest()))
            try:
                self.assertEqual(s.get_approved_premiere_native_timing(TOKEN),project_timing(raw))
                with self.assertRaisesRegex(ReadFault,'NOT_APPROVED'):s.get_approved_premiere_native_timing('a'*32)
                p.write_bytes(raw+b' ')
                with self.assertRaisesRegex(ReadFault,'DIGEST_MISMATCH'):s.get_approved_premiere_native_timing(TOKEN)
                p.write_bytes(raw);p.chmod(0o644)
                with self.assertRaisesRegex(ReadFault,'SOURCE_UNAVAILABLE'):s.get_approved_premiere_native_timing(TOKEN)
            finally:s.close()

    def test_actual_exact_sdk(self):
        sources=[gzip.compress(graph())]
        sample=os.environ.get('CUT_STUDIO_QA_PINNED_PRPROJ')
        if sample:
            raw=Path(sample).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(),SAMPLE_SHA)
            exact_actual(raw)
            sources.append(raw)
        async def run(root):
            async with stdio_client(parameters(root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=8) as c:
                    await c.initialize();default={x.name for x in (await c.list_tools()).tools}
                    self.assertNotIn(TOOL,default)
            for raw in sources:
                p=seed(root,raw)
                async with stdio_client(parameters(root,FLAG,TOKEN,hashlib.sha256(raw).hexdigest())) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=8) as c:
                        await c.initialize();tools={x.name:x for x in (await c.list_tools()).tools}
                        self.assertEqual(set(tools),default|{TOOL})
                        self.assertTrue(tools[TOOL].annotations.read_only_hint)
                        self.assertFalse(tools[TOOL].annotations.open_world_hint)
                        bad=await c.call_tool(TOOL,{'approval_id':TOKEN,'path':PRIVATE_PATH})
                        self.assertTrue(bad.is_error);self.assertNotIn(PRIVATE_PATH,bad.model_dump_json())
                        got=await c.call_tool(TOOL,{'approval_id':TOKEN})
                        self.assertFalse(got.is_error,got)
                        self.assertEqual(got.structured_content,project_timing(raw))
                        for secret in (PRIVATE_LABEL,PRIVATE_PATH,str(root)):
                            self.assertNotIn(secret,got.model_dump_json())
                        p.write_bytes(raw+b' ')
                        bad=await c.call_tool(TOOL,{'approval_id':TOKEN})
                        self.assertTrue(bad.is_error);self.assertIn('DIGEST_MISMATCH',bad.model_dump_json())
                        p.write_bytes(raw)
                self.assertEqual(p.read_bytes(),raw)
            self.assertEqual(list((root/'projects').iterdir()),[])
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);seed(root,sources[0]);asyncio.run(run(root))

if __name__=='__main__':unittest.main()
