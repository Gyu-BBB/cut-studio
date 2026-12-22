"""Official MCP precise title size without disclosing synthetic private title text."""
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_split_copy_store import ApprovedTitleSizeCopyStore
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ROOT, ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write
from title_size_edit import title_size_copy

PREVIEW='preview_title_size'
APPLY='apply_approved_title_size_copy'


class TitleSizeQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('fixture')
        self.source['tracks'][0]['locked']=False
        self.source['clips'][1].update(text=f'Protected synthetic {SECRET}\n{PRIVATE_PATH}',fontSize=70,
            fontFamily='Arial',lineSpacing=11,textAlign='left',color='#8833ff',scale=.8)
        self.file=write(self.folder,'fixture',self.source)
        self.original=self.file.read_bytes()
        self.r=dict(project_id='fixture',clip_id='clip-title',track_id='v1',font_size_px=112,
                    expected_revision=snapshot_revision(self.source))

    def test_shared_browser_sizes_preserve_every_other_field(self):
        model=json.loads(self.original)
        for i,size in enumerate(json.loads((ROOT/'qa/fixtures/title-size-values.json').read_text())):
            dest=f'case{i}'
            result=title_size_copy(model,dict(projectId=model['id'],clipId='clip-title',trackId='v1',
                              fontSizePx=size,expectedRevision=snapshot_revision(model)),new_project_id=dest)
            self.assertTrue(result['ok'],result)
            expected=json.loads(json.dumps(model))
            expected['id']=dest;expected['clips'][1]['fontSize']=size
            self.assertEqual(result['project'],expected)
            model=result['project']

    def test_official_sdk_exact_approval_without_text_or_original_changes(self):
        async def run():
            async with stdio_client(parameters(self.root,'--enable-title-size-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(tools[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,tools)
                    reply=await client.call_tool(PREVIEW,self.r)
                    self.assertFalse(reply.is_error,reply)
                    proof=reply.structured_content
                    self.assertEqual((proof['beforeFontSizePx'],proof['targetFontSizePx']),(70,112))
                    for word in (SECRET,PRIVATE_PATH,'Protected synthetic',str(self.root)):
                        self.assertNotIn(word,reply.model_dump_json())
                    for extra,code in (({'clip_id':'clip-video'},'UNSUPPORTED_KIND'),
                         ({'font_size_px':70},'TITLE_SIZE_NO_CHANGE'),
                         ({'font_size_px':15},'INVALID_TITLE_SIZE_PREVIEW_ARGUMENTS'),
                         ({'font_size_px':241},'INVALID_TITLE_SIZE_PREVIEW_ARGUMENTS'),
                         ({'text':PRIVATE_PATH},'INVALID_TITLE_SIZE_PREVIEW_ARGUMENTS')):
                        reply=await client.call_tool(PREVIEW,self.r|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
            flags=('--approve-title-size-copy','fixture','clip-title','v1','112',self.r['expected_revision'])
            async with stdio_client(parameters(self.root,*flags)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(extra,code):
                        reply=await client.call_tool(APPLY,self.r|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
                    for extra in ({'clip_id':'clip-video'},{'font_size_px':111},{'track_id':'a1'},
                                  {'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'TITLE_SIZE_NOT_APPROVED')
                    for extra in ({'font_size_px':True},{'font_size_px':112.0},{'text':PRIVATE_PATH}):
                        await reject(extra,'INVALID_TITLE_SIZE_COPY_ARGUMENTS')
                    stale=json.loads(self.original)
                    stale['clips'][1]['text']='modified body'
                    self.file.write_text(json.dumps(stale))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.original)
                    reply=await client.call_tool(APPLY,self.r)
                    self.assertFalse(reply.is_error,reply)
                    for word in (SECRET,PRIVATE_PATH,'Protected synthetic',str(self.root)):
                        self.assertNotIn(word,reply.model_dump_json())
                    result=reply.structured_content
                    for key in ('clipId','trackId','beforeFontSizePx','targetFontSizePx'):
                        self.assertEqual(result[key],proof[key])
                    dest=self.folder/(result['projectId']+SUFFIX)
                    expected=json.loads(self.original)
                    expected['id']=result['projectId']
                    expected['clips'][1]['fontSize']=112
                    saved=json.loads(dest.read_bytes())
                    self.assertEqual(saved,expected)
                    self.assertEqual(result['revision'],snapshot_revision(saved))
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_caption_dynamic_missing_size_and_collision(self):
        store=ApprovedTitleSizeCopyStore(self.root,tuple(self.r.values()))
        self.addCleanup(store.close)
        sentinel=self.root/'guard'
        sentinel.write_bytes(b'untouched')
        dest=self.folder/('a'*32+SUFFIX)
        dest.symlink_to(sentinel)
        with patch('mcp_split_copy_store.uuid4',side_effect=[SimpleNamespace(hex=ch*32) for ch in 'ab']):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply_approved_title_size_copy(**self.r)
        self.assertTrue(dest.is_symlink())
        self.assertEqual(sentinel.read_bytes(),b'untouched')
        self.assertEqual(self.file.read_bytes(),self.original)
        for restricted,code in (('locked','TRACK_LOCKED'),('caption','UNSUPPORTED_KIND'),
                                ('animated','TITLE_COMPOSITE_UNSUPPORTED'),('missing','TITLE_SIZE_UNAVAILABLE')):
            model=json.loads(self.original)
            clip=model['clips'][1]
            if restricted=='locked':model['tracks'][0]['locked']=True
            if restricted=='caption':model['tracks'][0]['role']='caption'
            if restricted=='animated':clip['transformKeys']={'opacity':[{'t':0,'v':1}]}
            if restricted=='missing':clip.pop('fontSize')
            self.file.write_text(json.dumps(model))
            req=self.r|{'expected_revision':snapshot_revision(model)}
            store=ApprovedTitleSizeCopyStore(self.root,tuple(req.values()))
            self.addCleanup(store.close)
            with self.assertRaisesRegex(ReadFault,'^'+code+'$'):
                store.apply_approved_title_size_copy(**req)
        self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
