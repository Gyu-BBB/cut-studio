"""Official SDK exact clip volume tests without any media files."""
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from clip_volume_edit import clip_volume_copy
from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_split_copy_store import ApprovedClipVolumeCopyStore
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ROOT, ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

PREVIEW='preview_clip_volume'
APPLY='apply_approved_clip_volume_copy'


class ClipVolumeQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('fixture')
        self.source['tracks'][0]['locked']=False
        self.source['assets'][0]['hasAudio']=False
        self.source['assets'].append(dict(id='audio-asset-synthetic',type='audio',duration=3,
                                         name=SECRET,path=PRIVATE_PATH))
        self.source['clips'][2].update(assetId='audio-asset-synthetic',volume=.5,
            audioFadeIn=.1,audioFX={'eq':{'enabled':True,'bands':[{'gain':4}]}})
        self.file=write(self.folder,'fixture',self.source)
        self.original=self.file.read_bytes()
        self.r=dict(project_id='fixture',clip_id='clip-audio',track_id='a1',volume_percent=73,
                    expected_revision=snapshot_revision(self.source))

    def test_browser_native_shared_values(self):
        model=json.loads(self.original)
        for i,row in enumerate(json.loads((ROOT/'qa/fixtures/clip-volume-values.json').read_text())):
            req=dict(projectId=model['id'],clipId='clip-audio',trackId='a1',volumePercent=row['percent'],
                     expectedRevision=snapshot_revision(model))
            dest=f'case{i}'
            result=clip_volume_copy(model,req,new_project_id=dest)
            self.assertTrue(result['ok'],result)
            expected=json.loads(json.dumps(model))
            expected['id']=dest
            expected['clips'][2]['volume']=row['scalar']
            self.assertEqual(result['project'],expected)
            model=result['project']

    def test_audio_bearing_video_is_eligible_without_loading_any_asset(self):
        model=json.loads(self.original)
        model['assets'][0]['hasAudio']=True
        result=clip_volume_copy(model,dict(projectId='fixture',clipId='clip-video',trackId='v1',
            volumePercent=130,expectedRevision=snapshot_revision(model)),new_project_id='proof')
        self.assertTrue(result['ok'],result)
        expected=json.loads(json.dumps(model))
        expected['id']='proof';expected['clips'][0]['volume']=1.3
        self.assertEqual(result['project'],expected)

    def test_official_sdk_exact_value_and_preservation(self):
        async def run():
            async with stdio_client(parameters(self.root,'--enable-clip-volume-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(tools[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,tools)
                    reply=await client.call_tool(PREVIEW,self.r)
                    self.assertFalse(reply.is_error,reply)
                    preview=reply.structured_content
                    self.assertEqual((preview['beforeVolumeScalar'],preview['targetVolumePercent']),(.5,73))
                    for extra,code in (({'clip_id':'clip-video','track_id':'v1'},'CLIP_AUDIO_UNAVAILABLE'),
                     ({'clip_id':'clip-title','track_id':'v1'},'UNSUPPORTED_KIND'),
                     ({'volume_percent':50},'CLIP_VOLUME_NO_CHANGE'),({'volume_percent':201},'INVALID_CLIP_VOLUME_PREVIEW_ARGUMENTS'),
                     ({'track_id':'v1'},'TRACK_MISMATCH')):
                        reply=await client.call_tool(PREVIEW,self.r|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
            flags=('--approve-clip-volume-copy','fixture','clip-audio','a1','73',self.r['expected_revision'])
            async with stdio_client(parameters(self.root,*flags)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(extra,code):
                        reply=await client.call_tool(APPLY,self.r|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
                    for extra in ({'track_id':'v1'},{'clip_id':'clip-video'},{'volume_percent':72},
                                  {'project_id':'other'},{'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'CLIP_VOLUME_NOT_APPROVED')
                    for extra in ({'volume_percent':True},{'volume_percent':73.0},{'destination':PRIVATE_PATH}):
                        await reject(extra,'INVALID_CLIP_VOLUME_COPY_ARGUMENTS')
                    self.file.write_text(json.dumps(self.source|{'name':'changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.original)
                    reply=await client.call_tool(APPLY,self.r)
                    self.assertFalse(reply.is_error,reply)
                    for field in (PRIVATE_PATH,SECRET,str(self.root),'audio-asset-synthetic'):
                        self.assertNotIn(field,reply.model_dump_json())
                    result=reply.structured_content
                    for key in ('clipId','trackId','clipKind','beforeVolumeScalar','targetVolumePercent'):
                        self.assertEqual(result[key],preview[key])
                    target=self.folder/(result['projectId']+SUFFIX)
                    original=json.loads(self.original)
                    original['id']=result['projectId'];original['clips'][2]['volume']=.73
                    saved=json.loads(target.read_bytes())
                    self.assertEqual(saved,original)
                    self.assertEqual(result['revision'],snapshot_revision(saved))
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(self.folder.iterdir(),[self.file,target])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_guards_and_no_overwrite(self):
        store=ApprovedClipVolumeCopyStore(self.root,tuple(self.r.values()))
        self.addCleanup(store.close)
        sentinel=self.root/'guard'
        sentinel.write_bytes(b'untouched')
        dest=self.folder/('a'*32+SUFFIX)
        dest.symlink_to(sentinel)
        with patch('mcp_split_copy_store.uuid4',side_effect=[SimpleNamespace(hex=ch*32) for ch in 'ab']):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply_approved_clip_volume_copy(**self.r)
        self.assertTrue(dest.is_symlink())
        self.assertEqual(sentinel.read_bytes(),b'untouched')
        self.assertEqual(self.file.read_bytes(),self.original)
        for change,code in (({'ratePercent':125},'RETIME_UNSUPPORTED'),({'avPeerId':'clip-video'},'LINKED_MEDIA'),({},'TRACK_LOCKED')):
            saved=json.loads(self.original)
            saved['clips'][2].update(change)
            if not change:saved['tracks'][1]['locked']=True
            self.file.write_text(json.dumps(saved))
            args=self.r|{'expected_revision':snapshot_revision(saved)}
            store=ApprovedClipVolumeCopyStore(self.root,tuple(args.values()))
            self.addCleanup(store.close)
            with self.assertRaisesRegex(ReadFault,'^'+code+'$'):
                store.apply_approved_clip_volume_copy(**args)
        self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
