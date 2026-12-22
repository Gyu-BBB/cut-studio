"""Official MCP and shared browser format test; no asset access in MCP fixtures."""
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from audio_fade_edit import audio_fades_copy, preview_audio_fades
from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_split_copy_store import ApprovedAudioFadesCopyStore
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ROOT, ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

PREVIEW='preview_audio_fades'
APPLY='apply_approved_audio_fades_copy'


class AudioFadeQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('fixture')
        self.source['tracks'][0]['locked']=False
        self.source['assets'].append({'id':'fixture-audio','type':'audio','duration':4,'name':SECRET,'path':PRIVATE_PATH})
        self.source['clips'][2].update(assetId='fixture-audio',volume=.7,audioFadeIn=.05,audioFadeOut=.07)
        self.file=write(self.folder,'fixture',self.source)
        self.original=self.file.read_bytes()
        self.r=dict(project_id='fixture',clip_id='clip-audio',track_id='a1',fade_in_frames=3,fade_out_frames=7,
                    expected_revision=snapshot_revision(self.source))

    @staticmethod
    def native_request(p,fi,fo):
        return dict(projectId=p['id'],clipId='clip-audio',trackId='a1',fadeInFrames=fi,
                    fadeOutFrames=fo,expectedRevision=snapshot_revision(p))

    def test_shared_browser_pairs_and_odd_frame_limit(self):
        model=json.loads(self.original)
        model['clips'][2]['duration']=.8
        for i,row in enumerate(json.loads((ROOT/'qa/fixtures/audio-fades-values.json').read_text())):
            fi,fo=row['fadeInFrames'],row['fadeOutFrames']
            result=audio_fades_copy(model,self.native_request(model,fi,fo),new_project_id=f'case{i}')
            self.assertTrue(result['ok'],result)
            expected=json.loads(json.dumps(model))
            expected['id']=f'case{i}'
            expected['clips'][2].update(audioFadeIn=fi/30,audioFadeOut=fo/30)
            self.assertEqual(result['project'],expected)
            model=result['project']
        odd=json.loads(self.original)
        for fps in (24,25,30,50,60):
            odd['fps']=fps
            odd['clips'][-1].update(start=0,duration=15/fps,sourceIn=0)
            good=preview_audio_fades(odd,self.native_request(odd,7,7))
            self.assertTrue(good['ok'],good)
            self.assertEqual(good['maxFadeFrames'],7)
            invalid=preview_audio_fades(odd,self.native_request(odd,8,7))
            self.assertEqual(invalid['error']['code'],'AUDIO_FADE_TOO_LONG')

    def test_official_sdk_exact_pair_unchanged_track_and_source(self):
        async def run():
            async with stdio_client(parameters(self.root,'--enable-audio-fades-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(tools[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,tools)
                    reply=await client.call_tool(PREVIEW,self.r)
                    self.assertFalse(reply.is_error,reply)
                    preview=reply.structured_content
                    self.assertEqual((preview['beforeFadeInSeconds'],preview['beforeFadeOutSeconds'],
                        preview['targetFadeInFrames'],preview['targetFadeOutFrames'],preview['maxFadeFrames']),(.05,.07,3,7,7))
                    for extra,code in (({'clip_id':'clip-video','track_id':'v1'},'UNSUPPORTED_KIND'),
                                       ({'fade_in_frames':8},'AUDIO_FADE_TOO_LONG'),
                                       ({'fade_out_frames':8},'AUDIO_FADE_TOO_LONG'),
                                       ({'track_id':'v1'},'TRACK_MISMATCH')):
                        reply=await client.call_tool(PREVIEW,self.r|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
            flags=('--approve-audio-fades-copy','fixture','clip-audio','a1','3','7',self.r['expected_revision'])
            async with stdio_client(parameters(self.root,*flags)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(extra,code):
                        reply=await client.call_tool(APPLY,self.r|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
                    for extra in ({'clip_id':'clip-video'},{'fade_in_frames':4},{'fade_out_frames':6},
                                  {'track_id':'v1'},{'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'AUDIO_FADES_NOT_APPROVED')
                    for extra in ({'fade_in_frames':True},{'fade_out_frames':7.0},{'destination':PRIVATE_PATH}):
                        await reject(extra,'INVALID_AUDIO_FADES_COPY_ARGUMENTS')
                    req=self.r.copy();req.pop('fade_out_frames')
                    missing=await client.call_tool(APPLY,req)
                    self.assertTrue(missing.is_error,missing)
                    self.assertIn('INVALID_AUDIO_FADES_COPY_ARGUMENTS',missing.model_dump_json())
                    self.file.write_text(json.dumps(self.source|{'name':'changed'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.original)
                    reply=await client.call_tool(APPLY,self.r)
                    self.assertFalse(reply.is_error,reply)
                    for field in (PRIVATE_PATH,SECRET,str(self.root),'fixture-audio'):
                        self.assertNotIn(field,reply.model_dump_json())
                    result=reply.structured_content
                    for key in ('clipId','trackId','fps','durationFrames','maxFadeFrames','beforeFadeInSeconds',
                                'beforeFadeOutSeconds','targetFadeInFrames','targetFadeOutFrames'):
                        self.assertEqual(result[key],preview[key])
                    dest=self.folder/(result['projectId']+SUFFIX)
                    orig=json.loads(self.original)
                    orig['id']=result['projectId']
                    orig['clips'][2].update(audioFadeIn=.1,audioFadeOut=7/30)
                    self.assertEqual(json.loads(dest.read_bytes()),orig)
                    self.assertEqual(result['revision'],snapshot_revision(orig))
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_fail_closed_for_overlap_crossfade_link_retime_lock_and_collision(self):
        store=ApprovedAudioFadesCopyStore(self.root,tuple(self.r.values()))
        self.addCleanup(store.close)
        sentinel=self.root/'guard'
        sentinel.write_bytes(b'untouched')
        dest=self.folder/('a'*32+SUFFIX)
        dest.symlink_to(sentinel)
        with patch('mcp_split_copy_store.uuid4',side_effect=[SimpleNamespace(hex=ch*32) for ch in 'ab']):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply_approved_audio_fades_copy(**self.r)
        self.assertTrue(dest.is_symlink())
        self.assertEqual(sentinel.read_bytes(),b'untouched')
        self.assertEqual(self.file.read_bytes(),self.original)
        for restricted,code in (('linked','LINKED_MEDIA'),('retimed','RETIME_UNSUPPORTED'),
                                ('locked','TRACK_LOCKED'),('overlap','AUDIO_FADE_OVERLAP'),
                                ('incoming','TRANSITION_UNSUPPORTED'),('outgoing','TRANSITION_UNSUPPORTED')):
            model=json.loads(self.original)
            c=model['clips'][2]
            if restricted=='linked':c['avPeerId']='clip-video'
            if restricted=='retimed':c['ratePercent']=125
            if restricted=='locked':model['tracks'][1]['locked']=True
            if restricted in ('overlap','incoming'):
                peer=c|{'id':'peer','start':.4}
                if restricted=='incoming':peer['audioCrossfade']={'fromId':c['id']}
                model['clips'].append(peer)
            if restricted=='outgoing':c['audioCrossfade']={'fromId':'peer'}
            self.file.write_text(json.dumps(model))
            req=self.r|{'expected_revision':snapshot_revision(model)}
            store=ApprovedAudioFadesCopyStore(self.root,tuple(req.values()))
            self.addCleanup(store.close)
            with self.assertRaisesRegex(ReadFault,'^'+code+'$'):
                store.apply_approved_audio_fades_copy(**req)
        self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
