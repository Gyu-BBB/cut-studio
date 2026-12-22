"""Official SDK: one exact solo flag, no media, approvals and regression."""
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mcp_read_store import ReadFault, SUFFIX, ProjectStore, snapshot_revision
from mcp_split_copy_store import ApprovedTrackSoloCopyStore
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ROOT, ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write
from track_gain_edit import track_solo_copy

PREVIEW='preview_track_solo'
APPLY='apply_approved_track_solo_copy'


class TrackSoloQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('fixture')
        self.source['tracks'][0].update(locked=False,muted=True)
        self.source['tracks'][1].update(muted=False,audioGainDb=2.4)
        self.source['tracks'].append(dict(id='caption',name=SECRET,type='visual',role='caption'))
        self.file=write(self.folder,'fixture',self.source)
        self.original=self.file.read_bytes()
        self.r=dict(project_id='fixture',track_id='a1',audio_solo=True,expected_revision=snapshot_revision(self.source))

    def test_browser_native_shared_values_and_mix_gate(self):
        model=json.loads(self.original)
        for i,row in enumerate(json.loads((ROOT/'qa/fixtures/track-solo-values.json').read_text())):
            req=dict(projectId=model['id'],trackId=row['track'],audioSolo=row['solo'],expectedRevision=snapshot_revision(model))
            dest=f'case{i}'
            result=track_solo_copy(model,req,new_project_id=dest)
            self.assertTrue(result['ok'],result)
            native=result['project']
            expected=json.loads(json.dumps(model))
            expected['id']=dest
            track=next(t for t in expected['tracks'] if t['id']==row['track'])
            if row['solo']:
                track['audioSolo']=True
            else:
                track.pop('audioSolo',None)
            self.assertEqual(native,expected)
            write(self.folder,dest,native)
            store=ProjectStore(self.root)
            self.addCleanup(store.close)
            flags=store.get_track_states(dest,result['revision'])
            self.assertEqual(flags['audioSoloActive'],row['active'])
            self.assertTrue(next(t for t in flags['tracks'] if t['trackId']=='a1')['audioMixEnabled'])
            model=native

    def test_official_sdk_exact_boolean_preview_and_exact_copy(self):
        async def run():
            async with stdio_client(parameters(self.root,'--enable-track-solo-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    listed={t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(listed[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,listed)
                    reply=await client.call_tool(PREVIEW,self.r)
                    self.assertFalse(reply.is_error,reply)
                    expected=reply.structured_content
                    for edits,code in (({'track_id':'caption'},'CAPTION_TRACK_UNSUPPORTED'),
                        ({'audio_solo':False},'TRACK_SOLO_NO_CHANGE'),({'audio_solo':1},'INVALID_TRACK_SOLO_PREVIEW_ARGUMENTS')):
                        rejected=await client.call_tool(PREVIEW,self.r|edits)
                        self.assertTrue(rejected.is_error,rejected)
                        self.assertIn(code,rejected.model_dump_json())
            flags=('--approve-track-solo-copy','fixture','a1','true',self.r['expected_revision'])
            async with stdio_client(parameters(self.root,*flags)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(edits,code):
                        reply=await client.call_tool(APPLY,self.r|edits)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
                    await reject({'audio_solo':False},'TRACK_SOLO_NOT_APPROVED')
                    await reject({'track_id':'v1'},'TRACK_SOLO_NOT_APPROVED')
                    await reject({'audio_solo':'true'},'INVALID_TRACK_SOLO_COPY_ARGUMENTS')
                    await reject({'destination':PRIVATE_PATH},'INVALID_TRACK_SOLO_COPY_ARGUMENTS')
                    self.file.write_text(json.dumps(self.source|{'name':'changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.original)
                    reply=await client.call_tool(APPLY,self.r)
                    self.assertFalse(reply.is_error,reply)
                    for value in (SECRET,PRIVATE_PATH,str(self.root),'synthetic-asset'):
                        self.assertNotIn(value,reply.model_dump_json())
                    result=reply.structured_content
                    self.assertEqual(result['beforeAudioSolo'],expected['beforeAudioSolo'])
                    self.assertEqual(result['targetAudioSolo'],expected['targetAudioSolo'])
                    dest=self.folder/(result['projectId']+SUFFIX)
                    model=json.loads(self.original)
                    model['id']=result['projectId']
                    model['tracks'][1]['audioSolo']=True
                    self.assertEqual(json.loads(dest.read_bytes()),model)
                    self.assertEqual(snapshot_revision(model),result['revision'])
                    await reject({},'APPROVAL_ALREADY_USED')
            async with stdio_client(parameters(self.root,'--approve-track-solo-copy',result['projectId'],'a1',
                                                  'false',result['revision'])) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    reply=await client.call_tool(APPLY,dict(project_id=result['projectId'],track_id='a1',
                            audio_solo=False,expected_revision=result['revision']))
                    self.assertFalse(reply.is_error,reply)
                    off=reply.structured_content
                    target=self.folder/(off['projectId']+SUFFIX)
                    model['id']=off['projectId']
                    model['tracks'][1].pop('audioSolo')
                    self.assertEqual(json.loads(target.read_bytes()),model)
            self.assertCountEqual(self.folder.iterdir(),[self.file,dest,target])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_collision_locked_and_original_bytes(self):
        store=ApprovedTrackSoloCopyStore(self.root,tuple(self.r.values()))
        self.addCleanup(store.close)
        sentinel=self.root/'guard'
        sentinel.write_bytes(b'unchanged')
        dest=self.folder/('a'*32+SUFFIX)
        dest.symlink_to(sentinel)
        with patch('mcp_split_copy_store.uuid4',side_effect=[SimpleNamespace(hex=ch*32) for ch in 'ab']):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply_approved_track_solo_copy(**self.r)
        self.assertEqual(sentinel.read_bytes(),b'unchanged')
        self.assertTrue(dest.is_symlink())
        self.assertEqual(self.file.read_bytes(),self.original)
        locked=json.loads(self.original)
        locked['tracks'][1]['locked']=True
        self.file.write_text(json.dumps(locked))
        args=self.r|{'expected_revision':snapshot_revision(locked)}
        store=ApprovedTrackSoloCopyStore(self.root,tuple(args.values()))
        self.addCleanup(store.close)
        with self.assertRaisesRegex(ReadFault,'^TRACK_LOCKED$'):
            store.apply_approved_track_solo_copy(**args)
        self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
