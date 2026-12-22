"""Official MCP plus browser-shared exact scale metadata vectors."""
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from clip_position_edit import clip_position_copy
from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_split_copy_store import ApprovedClipPositionCopyStore
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ROOT, ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

PREVIEW='preview_clip_position'
APPLY='apply_approved_clip_position_copy'


class ClipPositionQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('fixture')
        self.source['tracks'][0]['locked']=False
        self.source['assets'].append(dict(id='synthetic-image',type='image',name=SECRET,path=PRIVATE_PATH))
        self.source['tracks'].append(dict(id='v2',type='visual',name=SECRET))
        self.source['clips'].append(dict(id='still',kind='image',trackId='v2',assetId='synthetic-image',
                                         start=0,duration=1,sourceIn=0,opacity=.5,brightness=.1,scale=.8,rotation=12,x=.3,y=.7))
        self.file=write(self.folder,'fixture',self.source)
        self.original=self.file.read_bytes()
        self.r=dict(project_id='fixture',clip_id='still',track_id='v2',x_percent=27,y_percent=84,
                    expected_revision=snapshot_revision(self.source))

    def test_shared_native_values_and_ordinary_video_without_loading_media(self):
        model=json.loads(self.original)
        tasks=json.loads((ROOT/'qa/fixtures/clip-position-values.json').read_text())
        for i,row in enumerate(tasks):
            req=dict(projectId=model['id'],clipId='still',trackId='v2',xPercent=row['x'],yPercent=row['y'],
                     expectedRevision=snapshot_revision(model))
            dest=f'case{i}'
            result=clip_position_copy(model,req,new_project_id=dest)
            self.assertTrue(result['ok'],result)
            expected=json.loads(json.dumps(model))
            expected['id']=dest
            expected['clips'][3].update(x=row['x']/100,y=row['y']/100)
            self.assertEqual(result['project'],expected)
            model=result['project']
        req=dict(projectId=model['id'],clipId='clip-video',trackId='v1',xPercent=25,yPercent=73,
                 expectedRevision=snapshot_revision(model))
        result=clip_position_copy(model,req,new_project_id='video')
        self.assertTrue(result['ok'],result)
        self.assertEqual(result['project']['clips'][0],model['clips'][0]|{'x':.25,'y':.73})

    def test_official_sdk_exact_value_and_atomic_native_copy(self):
        async def run():
            async with stdio_client(parameters(self.root,'--enable-clip-position-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(tools[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,tools)
                    reply=await client.call_tool(PREVIEW,self.r)
                    self.assertFalse(reply.is_error,reply)
                    preview=reply.structured_content
                    self.assertEqual((preview['beforeXScalar'],preview['beforeYScalar'],preview['targetXPercent'],preview['targetYPercent']),(.3,.7,27,84))
                    for extra,code in (({'clip_id':'clip-title','track_id':'v1'},'UNSUPPORTED_KIND'),
                     ({'clip_id':'clip-audio','track_id':'a1'},'UNSUPPORTED_KIND'),
                     ({'x_percent':30,'y_percent':70},'CLIP_POSITION_NO_CHANGE'),
                     ({'x_percent':101},'INVALID_CLIP_POSITION_PREVIEW_ARGUMENTS'),
                     ({'y_percent':-1},'INVALID_CLIP_POSITION_PREVIEW_ARGUMENTS'),
                     ({'track_id':'v1'},'TRACK_MISMATCH')):
                        reply=await client.call_tool(PREVIEW,self.r|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
            flags=('--approve-clip-position-copy','fixture','still','v2','27','84',self.r['expected_revision'])
            async with stdio_client(parameters(self.root,*flags)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(extra,code):
                        reply=await client.call_tool(APPLY,self.r|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
                    for extra in ({'track_id':'v1'},{'clip_id':'clip-video'},{'x_percent':28},{'y_percent':83},
                                  {'project_id':'other'},{'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'CLIP_POSITION_NOT_APPROVED')
                    for extra in ({'x_percent':True},{'y_percent':84.0},{'destination':PRIVATE_PATH}):
                        await reject(extra,'INVALID_CLIP_POSITION_COPY_ARGUMENTS')
                    invalid=self.r.copy();invalid.pop('y_percent')
                    missing=await client.call_tool(APPLY,invalid)
                    self.assertTrue(missing.is_error,missing)
                    self.assertIn('INVALID_CLIP_POSITION_COPY_ARGUMENTS',missing.model_dump_json())
                    self.file.write_text(json.dumps(self.source|{'name':'changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.original)
                    reply=await client.call_tool(APPLY,self.r)
                    self.assertFalse(reply.is_error,reply)
                    for field in (PRIVATE_PATH,SECRET,str(self.root),'synthetic-image'):
                        self.assertNotIn(field,reply.model_dump_json())
                    result=reply.structured_content
                    for key in ('clipId','trackId','clipKind','beforeXScalar','beforeYScalar','targetXPercent','targetYPercent'):
                        self.assertEqual(result[key],preview[key])
                    dest=self.folder/(result['projectId']+SUFFIX)
                    orig=json.loads(self.original)
                    orig['id']=result['projectId'];orig['clips'][3].update(x=.27,y=.84)
                    saved=json.loads(dest.read_bytes())
                    self.assertEqual(saved,orig)
                    self.assertEqual(result['revision'],snapshot_revision(saved))
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_composite_guards_and_collision(self):
        store=ApprovedClipPositionCopyStore(self.root,tuple(self.r.values()))
        self.addCleanup(store.close)
        sentinel=self.root/'guard'
        sentinel.write_bytes(b'untouched')
        dest=self.folder/('a'*32+SUFFIX)
        dest.symlink_to(sentinel)
        with patch('mcp_split_copy_store.uuid4',side_effect=[SimpleNamespace(hex=ch*32) for ch in 'ab']):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply_approved_clip_position_copy(**self.r)
        self.assertTrue(dest.is_symlink())
        self.assertEqual(sentinel.read_bytes(),b'untouched')
        self.assertEqual(self.file.read_bytes(),self.original)
        for change,code in (({'transformKeys':{'opacity':[{'t':0,'v':1}]}},'POSITION_COMPOSITE_UNSUPPORTED'),
                            ({'maskShape':'rectangle'},'POSITION_COMPOSITE_UNSUPPORTED'),
                            ({'effects':[{'type':'chromaKey'}]},'POSITION_COMPOSITE_UNSUPPORTED'),
                            ({'blendMode':'screen'},'POSITION_COMPOSITE_UNSUPPORTED'),
                            ({'transition':{'fromId':'clip-video'}},'TRANSITION_UNSUPPORTED'),
                            ({'avPeerId':'clip-audio'},'LINKED_MEDIA'),({'ratePercent':125},'RETIME_UNSUPPORTED'),
                            ({},'TRACK_LOCKED')):
            model=json.loads(self.original)
            model['clips'][3].update(change)
            if not change:model['tracks'][2]['locked']=True
            self.file.write_text(json.dumps(model))
            req=self.r|{'expected_revision':snapshot_revision(model)}
            store=ApprovedClipPositionCopyStore(self.root,tuple(req.values()))
            self.addCleanup(store.close)
            with self.assertRaisesRegex(ReadFault,'^'+code+'$'):
                store.apply_approved_clip_position_copy(**req)
        self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
