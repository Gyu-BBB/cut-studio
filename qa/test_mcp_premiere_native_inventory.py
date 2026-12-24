"""Native .prproj inventory: synthetic graph and optional exact CC0 bytes."""
import asyncio
import gzip
import hashlib
import json
import os
from pathlib import Path
import tempfile
import unittest

from mcp_approved_premiere_native import ApprovedPremiereNativeStore
from mcp_read_store import ReadFault
from premiere_native_preflight import MAX_XML, inspect
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client, PRIVATE_PATH

FLAG='--approve-premiere-native-inventory'
TOOL='get_approved_premiere_native_inventory'
TOKEN='f'*32
PRIVATE_LABEL='DO_NOT_DISCLOSE_SYNTHETIC'
TRACK='d1b020f6-09be-4c0a-85df-6afa75c0c2ea'
SEQ='e1b020f6-09be-4c0a-85df-6afa75c0c2ea'
MEDIA='f1b020f6-09be-4c0a-85df-6afa75c0c2ea'
SAMPLE_SHA='1ef53506bc881ca5df3e73e75abc7e7a1aa949183148071e7017a99a98d26687'

def graph(revision=45):
    return f'''<?xml version="1.0" encoding="UTF-8"?>
<PremiereData Version="3">
<Project ObjectRef="1"/>
<Project ObjectID="1" ClassID="62ad66dd-0dcd-42da-a660-6d8fbde94876" Version="{revision}">
  <Name>{PRIVATE_LABEL}</Name><UI><Ignored ObjectID="8"/></UI>
</Project>
<Sequence ObjectUID="{SEQ}">
  <TrackGroups><TrackGroup><Second ObjectRef="8"/></TrackGroup></TrackGroups>
</Sequence>
<VideoTrackGroup ObjectID="8">
  <TrackGroup><Tracks><Track Index="0" ObjectURef="{TRACK}"/></Tracks></TrackGroup>
</VideoTrackGroup>
<VideoClipTrack ObjectUID="{TRACK}">
  <ClipTrack><ClipItems><TrackItems><TrackItem ObjectRef="9"/></TrackItems></ClipItems></ClipTrack>
</VideoClipTrack>
<VideoClipTrackItem ObjectID="9"><Uninterpreted>content</Uninterpreted></VideoClipTrackItem>
<Media ObjectUID="{MEDIA}"><FilePath>{PRIVATE_PATH}</FilePath><Title>{PRIVATE_LABEL}</Title></Media>
</PremiereData>'''.encode()

def seed(root, raw):
    for sub in ('projects','mcp-media-import'):
        (root/sub).mkdir(mode=0o700,exist_ok=True)
    p=root/'mcp-media-import'/(TOKEN+'.prproj')
    p.write_bytes(raw);p.chmod(0o600)
    return p

class NativeInventoryQA(unittest.TestCase):
    def test_inventory_and_wrapper(self):
        for raw in (graph(),gzip.compress(graph())):
            result=inspect(raw)
            self.assertEqual([result[k] for k in ('sequenceCount','videoTracks','audioTracks','videoItems','audioItems','topLevelMediaObjects')],
                             [1,1,0,1,0,1])
            self.assertEqual(result['compression'],'gzip' if raw.startswith(b'\x1f\x8b') else 'plain')
            for field in ('timelineTimingVerified','sourceAssignmentsVerified','effectsVerified','nativeImportSupported','hostRunVerified','mediaOpened','pathsReturned','projectModified'):
                self.assertIs(result[field],False)
            for secret in (PRIVATE_LABEL,PRIVATE_PATH,TRACK,SEQ,MEDIA):
                self.assertNotIn(secret,json.dumps(result))

    def test_fail_closed_bad_wrappers_and_graph(self):
        b=graph()
        for raw in (b.replace(b'Version="45"',b'Version="44"'),
                    b.replace(b'PremiereData Version="3"',b'PremiereData Version="4"'),
                    b.replace(b'<Project ObjectRef="1"/>',b'<Project ObjectRef="2"/>'),
                    b.replace(b'<TrackItem ObjectRef="9"/>',b'<TrackItem ObjectRef="10"/>'),
                    b.replace(b'<TrackItem ObjectRef="9"/>',b'<TrackItem ObjectRef="9"/><TrackItem ObjectRef="9"/>'),
                    b.replace(b'ObjectRef="8"/>',b'ObjectURef="8"/>'),
                    b.replace(b'ObjectID="9"><Uninterpreted>',b'ObjectID="8"><Uninterpreted>'),
                    b.replace(b'<TrackItem ObjectRef="9"/>',b''),
                    b.replace(b'VideoClipTrackItem ObjectID',b'AudioClipTrackItem ObjectID').replace(b'</VideoClipTrackItem>',b'</AudioClipTrackItem>'),
                    b.replace(b'<PremiereData',b'<!DOCTYPE PremiereData SYSTEM "file:///never"><PremiereData'),
                    b.replace(b'<PremiereData',b'<!DOCTYPE PremiereData [<!ENTITY x "unsafe">]><PremiereData'),
                    b.replace(b'<PremiereData',b'<?unsafe instruction?><PremiereData'),
                    b.replace(b'<PremiereData',b'<PremiereData xmlns="urn:x"'),
                    b.replace(b'<Uninterpreted>',b'<x>'*65+b'<Uninterpreted>').replace(b'</Uninterpreted>',b'</Uninterpreted>'+b'</x>'*65),
                    gzip.compress(b)+gzip.compress(b),
                    gzip.compress(b)[:-4], gzip.compress(b'x'*(MAX_XML+1)),b'\xff'):
            with self.subTest(prefix=raw[:30]),self.assertRaises(ValueError):
                inspect(raw)

    def test_staged_safety(self):
        raw=gzip.compress(graph())
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);p=seed(root,raw)
            s=ApprovedPremiereNativeStore(root,(TOKEN,hashlib.sha256(raw).hexdigest()))
            try:
                self.assertEqual(s.get_approved_premiere_native_inventory(TOKEN),inspect(raw))
                with self.assertRaisesRegex(ReadFault,'NOT_APPROVED'):s.get_approved_premiere_native_inventory('a'*32)
                p.write_bytes(raw+b'\n')
                with self.assertRaisesRegex(ReadFault,'DIGEST_MISMATCH'):s.get_approved_premiere_native_inventory(TOKEN)
                p.write_bytes(raw);p.chmod(0o644)
                with self.assertRaisesRegex(ReadFault,'SOURCE_UNAVAILABLE'):s.get_approved_premiere_native_inventory(TOKEN)
                other=root/'unapproved.prproj';other.write_bytes(raw);other.chmod(0o600)
                p.unlink();p.symlink_to(other)
                with self.assertRaises(ReadFault):s.get_approved_premiere_native_inventory(TOKEN)
                p.unlink();p.hardlink_to(other)
                with self.assertRaises(ReadFault):s.get_approved_premiere_native_inventory(TOKEN)
            finally:s.close()

    def test_actual_sdk_exact_mode(self):
        sources=[gzip.compress(graph())]
        # Optional explicitly provided operator-created private staging copy
        # of prior verified CC0 sample; no network in normal regression.
        actual=os.environ.get('CUT_STUDIO_QA_PINNED_PRPROJ')
        if actual:
            raw=Path(actual).read_bytes()
            self.assertEqual(hashlib.sha256(raw).hexdigest(),SAMPLE_SHA)
            result=inspect(raw)
            self.assertEqual([result[k] for k in ('projectRevision','sequenceCount','videoTracks','audioTracks','videoItems','audioItems','topLevelMediaObjects')],
                             [38,1,2,4,2,1,3])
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
                        for args in ({'approval_id':'a'*32},{'approval_id':TOKEN,'path':PRIVATE_PATH}):
                            bad=await c.call_tool(TOOL,args);self.assertTrue(bad.is_error)
                            self.assertNotIn(PRIVATE_PATH,bad.model_dump_json())
                        got=await c.call_tool(TOOL,{'approval_id':TOKEN})
                        self.assertFalse(got.is_error,got)
                        self.assertEqual(got.structured_content,inspect(raw))
                        for secret in (PRIVATE_LABEL,PRIVATE_PATH,str(root)):
                            self.assertNotIn(secret,got.model_dump_json())
                        p.write_bytes(raw+b' ')
                        bad=await c.call_tool(TOOL,{'approval_id':TOKEN})
                        self.assertTrue(bad.is_error);self.assertIn('DIGEST_MISMATCH',bad.model_dump_json())
                        p.write_bytes(raw)
                self.assertEqual(p.read_bytes(),raw)
            self.assertEqual({p.name for p in root.iterdir()},{'projects','mcp-media-import'})
            self.assertEqual(list((root/'projects').iterdir()),[])
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            seed(root,sources[0])
            asyncio.run(run(root))

if __name__=='__main__':unittest.main()
