"""Pinned official SDK tests for one existing native audio overlap."""
import asyncio
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,project,stdio_client,write

PRE='preview_audio_crossfade'
APPLY='apply_approved_audio_crossfade_copy'
FLAG='--enable-audio-crossfade-preview'


def cli(root,req):
    return parameters(root,'--approve-audio-crossfade-copy',req['project_id'],req['left_clip_id'],req['right_clip_id'],
                      req['track_id'],str(req['overlap_frames']),req['curve'],req['expected_revision'])


async def approved(root,req):
    async with stdio_client(cli(root,req)) as (rx,tx):
        async with ClientSession(rx,tx,read_timeout_seconds=10) as c:
            await c.initialize()
            before=await c.call_tool(PRE,req)
            after=await c.call_tool(APPLY,req)
            if before.is_error or after.is_error:raise ValueError(f'{before} {after}')
            for k in ('leftClipId','clipId','curve','overlapFrames','timelineInFrame','timelineOutFrameExclusive',
                      'timelineInSample','timelineOutSampleExclusive','filesVerified'):
                assert before.structured_content[k]==after.structured_content[k]
            return after.structured_content


class AudioCrossfadeQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects';self.projects.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['assets'].append({'id':'private-audio','type':'audio','hasAudio':True,'duration':3.0,
                                   'name':SECRET,'path':PRIVATE_PATH,'filename':PRIVATE_PATH})
        member={'kind':'audio','trackId':'a1','sourceIn':.1,'assetId':'private-audio','duration':.5}
        self.doc['clips'][2:]=[member|{'id':'left','start':.2},member|{'id':'right','start':.5}]
        self.file=write(self.projects,'fixture',self.doc);self.before=self.file.read_bytes()
        self.request={'project_id':'fixture','left_clip_id':'left','right_clip_id':'right','track_id':'a1',
                      'overlap_frames':6,'curve':'gain','expected_revision':snapshot_revision(self.doc)}

    def test_scoped_sdk_exact_copy_and_metadata_only(self):
        async def run():
            async with stdio_client(parameters(self.root,FLAG)) as (rx,tx):
                async with ClientSession(rx,tx,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={x.name:x for x in (await c.list_tools()).tools}
                    self.assertTrue(tools[PRE].annotations.read_only_hint)
                    self.assertNotIn(APPLY,tools)
                    for edits,code in [({'curve':'linear'},'INVALID_AUDIO_CROSSFADE_ARGUMENTS'),
                        ({'overlap_frames':True},'INVALID_AUDIO_CROSSFADE_ARGUMENTS'),
                        ({'overlap_frames':7},'AUDIO_CROSSFADE_OVERLAP_MISMATCH'),
                        ({'left_clip_id':'right','right_clip_id':'left'},'AUDIO_CROSSFADE_OVERLAP_MISMATCH'),
                        ({'track_id':'v1'},'TRACK_MISMATCH')]:
                        bad=await c.call_tool(PRE,self.request|edits)
                        self.assertTrue(bad.is_error,bad);self.assertIn(code,bad.model_dump_json())
            async with stdio_client(cli(self.root,self.request)) as (rx,tx):
                async with ClientSession(rx,tx,read_timeout_seconds=10) as c:
                    await c.initialize()
                    bad=await c.call_tool(APPLY,self.request|{'curve':'power'})
                    self.assertIn('AUDIO_CROSSFADE_NOT_APPROVED',bad.model_dump_json())
                    self.file.write_text(json.dumps(self.doc|{'name':'changed'}))
                    bad=await c.call_tool(APPLY,self.request)
                    self.assertIn('REVISION_MISMATCH',bad.model_dump_json())
                    self.file.write_bytes(self.before)
                    good=await c.call_tool(APPLY,self.request)
                    self.assertFalse(good.is_error,good)
                    for secret in (PRIVATE_PATH,SECRET,'private-audio',str(self.root)):
                        self.assertNotIn(secret,good.model_dump_json())
                    data=good.structured_content
                    self.assertEqual((data['timelineInFrame'],data['timelineOutFrameExclusive'],
                                      data['timelineInSample'],data['timelineOutSampleExclusive']),(15,21,24000,33600))
                    saved=json.loads((self.projects/(data['projectId']+SUFFIX)).read_bytes())
                    expected=json.loads(self.before);expected['id']=data['projectId']
                    expected['clips'][-1]['audioCrossfade']={'kind':'gain','fromId':'left','duration':.2}
                    self.assertEqual(saved,expected)
                    self.assertEqual(self.file.read_bytes(),self.before)
                    bad=await c.call_tool(APPLY,self.request)
                    self.assertIn('APPROVAL_ALREADY_USED',bad.model_dump_json())
        asyncio.run(run())

    def test_rejects_unsupported_geometry_then_switches_canonical_curve(self):
        async def run():
            async with stdio_client(parameters(self.root,FLAG)) as (rx,tx):
                async with ClientSession(rx,tx,read_timeout_seconds=10) as c:
                    await c.initialize()
                    for case,code in [
                        (lambda d:d['tracks'][1].update(locked=True),'TRACK_LOCKED'),
                        (lambda d:d['clips'][2].update(reverseAudio=True),'AUDIO_CROSSFADE_COMPOSITE_UNSUPPORTED'),
                        (lambda d:d['clips'][2].update(avPeerId='video'),'LINKED_MEDIA'),
                        (lambda d:d['clips'][2].update(start=.251),'INVALID_PROJECT'),
                        (lambda d:d['clips'].append(dict(d['clips'][2],id='third')),'AUDIO_CROSSFADE_THIRD_CLIP'),
                        (lambda d:d['clips'][3].update(audioCrossfade={'fromId':'left','kind':'gain','duration':.21}),
                         'AUDIO_CROSSFADE_COMPOSITE_UNSUPPORTED'),
                    ]:
                        edited=copy.deepcopy(self.doc);case(edited)
                        self.file.write_text(json.dumps(edited))
                        bad=await c.call_tool(PRE,self.request|{'expected_revision':snapshot_revision(edited)})
                        self.assertTrue(bad.is_error,bad);self.assertIn(code,bad.model_dump_json())
            edited=copy.deepcopy(self.doc)
            edited['clips'][-1]['audioCrossfade']={'kind':'gain','fromId':'left','duration':.2}
            self.file.write_text(json.dumps(edited))
            switched=await approved(self.root,self.request|{'curve':'power','expected_revision':snapshot_revision(edited)})
            payload=json.loads((self.projects/(switched['projectId']+SUFFIX)).read_bytes())
            self.assertEqual(payload['clips'][-1]['audioCrossfade'],{'kind':'power','fromId':'left','duration':.2})
            self.assertEqual(json.loads(self.file.read_bytes()),edited)
        asyncio.run(run())


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--browser-bridge':
        root,ident,curve=Path(sys.argv[2]),sys.argv[3],sys.argv[4]
        p=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        req={'project_id':ident,'left_clip_id':'left','right_clip_id':'right','track_id':'a1',
             'overlap_frames':5,'curve':curve,'expected_revision':snapshot_revision(p)}
        print(json.dumps(asyncio.run(approved(root,req))))
    else:unittest.main()
