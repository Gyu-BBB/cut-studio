"""Official SDK and the shared native/browser two-clip roll fixture."""
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from edit_roll import preview_roll_cut
from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_split_copy_store import ApprovedRollCopyStore
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ROOT, ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

PREVIEW='preview_roll_cut'
APPLY='apply_approved_roll_copy'


class RollQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('fixture')
        self.source['tracks'][0]['locked']=False
        clip=self.source['clips'][0]
        self.source['clips']=[clip|{'id':'right','start':.5},clip|{'id':'left'},
                              self.source['clips'][1]|{'start':1.1},self.source['clips'][2]]
        self.file=write(self.folder,'fixture',self.source)
        self.original=self.file.read_bytes()
        self.req=dict(project_id='fixture',left_clip_id='left',right_clip_id='right',track_id='v1',
                      delta_frames=-5,expected_revision=snapshot_revision(self.source))

    def test_native_parity_vectors(self):
        for r in json.loads((ROOT/'qa/fixtures/roll-parity.json').read_text()):
            fps,kind=r['fps'],r['kind']
            shared=dict(kind=kind,trackId='track',start=0,duration=12/fps,sourceIn=8/fps)
            lhs=shared|{'id':'left','assetId':'one'}
            rhs=shared|{'id':'right','assetId':'two','start':(12+r.get('gap',0))/fps}
            if r.get('retime'):rhs['reverseVideo']=True
            if r.get('linked'):lhs['avPeerId']='same'
            if r.get('transition'):rhs['transition']={'fromId':'left'}
            clips=[rhs,lhs]
            if r.get('overlap'):clips.append(lhs|{'id':'other','start':20/fps,'duration':5/fps})
            p=dict(id='fixture',version=1,fps=fps,clips=clips,
                   assets=[dict(id='one',type=kind,duration=28/fps),dict(id='two',type=kind,duration=44/fps)],
                   tracks=[dict(id='track',type='audio' if kind=='audio' else 'visual',locked=bool(r.get('locked')))])
            req=dict(projectId='fixture',leftClipId='left',rightClipId='right',trackId='track',
                     deltaFrames=r['delta'],expectedRevision=snapshot_revision(p))
            result=preview_roll_cut(p,req)
            if r.get('native'):
                self.assertEqual(result['error']['code'],r['native'],r)
            else:
                self.assertTrue(result['ok'],result)
                a,b=result['changes']
                self.assertEqual((a['sequenceInFrame'],a['sequenceOutFrame'],a['sourceInFrame'],a['sourceOutFrame']),
                                 (0,r['cut'],8,8+r['cut']))
                self.assertEqual((b['sequenceInFrame'],b['sequenceOutFrame'],b['sourceInFrame'],b['sourceOutFrame']),
                                 (r['cut'],24,8+r['delta'],20))

    def test_official_sdk_exact_ordered_roll_copy(self):
        async def run():
            revision=self.req['expected_revision']
            flags=('--approve-roll-copy','fixture','left','right','v1','-5',revision)
            async with stdio_client(parameters(self.root,'--enable-roll-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    listed={t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(listed[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,listed)
                    reply=await client.call_tool(PREVIEW,self.req)
                    self.assertFalse(reply.is_error,reply)
                    preview=reply.structured_content
                    self.assertEqual((preview['beforeCutFrame'],preview['targetCutFrame']),(15,10))
                    for extra,code in (({'left_clip_id':'right','right_clip_id':'left'},'ROLL_NOT_ADJACENT'),
                                       ({'track_id':'a1'},'ROLL_TRACK_MISMATCH'),
                                       ({'delta_frames':-15},'ROLL_SEQUENCE_RANGE_INVALID'),
                                       ({'left_clip_id':'right'},'BAD_ROLL_REQUEST')):
                        reply=await client.call_tool(PREVIEW,self.req|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
            async with stdio_client(parameters(self.root,*flags)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(extra,code):
                        reply=await client.call_tool(APPLY,self.req|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
                    for extra in ({'delta_frames':5},{'track_id':'a1'},{'left_clip_id':'right'},
                                  {'right_clip_id':'left'},{'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'ROLL_NOT_APPROVED')
                    await reject({'delta_frames':True},'INVALID_ROLL_COPY_ARGUMENTS')
                    await reject({'destination':PRIVATE_PATH},'INVALID_ROLL_COPY_ARGUMENTS')
                    self.file.write_text(json.dumps(self.source|{'name':'changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.original)
                    reply=await client.call_tool(APPLY,self.req)
                    self.assertFalse(reply.is_error,reply)
                    for value in (SECRET,PRIVATE_PATH,'synthetic-asset',str(self.root)):
                        self.assertNotIn(value,reply.model_dump_json())
                    result=reply.structured_content
                    for key in ('before','changes','deltaFrames','fps','trackId','beforeCutFrame','targetCutFrame'):
                        self.assertEqual(result[key],preview[key])
                    dest=self.folder/(result['projectId']+SUFFIX)
                    native=json.loads(dest.read_bytes())
                    expected=json.loads(self.original)
                    expected['id']=result['projectId']
                    expected['clips'][1]['duration']=10/30
                    expected['clips'][0].update(start=10/30,duration=20/30,sourceIn=25/30)
                    self.assertEqual(native,expected)
                    self.assertEqual(snapshot_revision(native),result['revision'])
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_destination_collision_has_no_partial_changes(self):
        store=ApprovedRollCopyStore(self.root,tuple(self.req.values()))
        self.addCleanup(store.close)
        dest=self.folder/('a'*32+SUFFIX)
        sentinel=self.root/'sentinel'
        sentinel.write_bytes(b'unmodified')
        dest.symlink_to(sentinel)
        with patch('mcp_split_copy_store.uuid4',side_effect=[SimpleNamespace(hex=ch*32) for ch in 'ab']):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply_approved_roll_copy(**self.req)
        self.assertTrue(dest.is_symlink())
        self.assertEqual(self.file.read_bytes(),self.original)
        self.assertEqual(sentinel.read_bytes(),b'unmodified')
        self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
