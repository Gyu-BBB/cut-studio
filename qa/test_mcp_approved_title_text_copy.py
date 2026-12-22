"""Official MCP precise title replacement without disclosing synthetic private title text."""
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mcp_read_store import ReadFault, SUFFIX, snapshot_revision
from mcp_title_text import ApprovedTitleTextCopyStore,title_text_copy,replacement_digest,valid
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ROOT, ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

REPLACEMENT='한글 제목 100% + Café\n<Literal English> & 42'
PREVIEW='preview_title_text'
APPLY='apply_approved_title_text_copy'


class TitleTextQA(unittest.TestCase):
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
        self.r=dict(project_id='fixture',clip_id='clip-title',track_id='v1',replacement_text=REPLACEMENT,
                    expected_revision=snapshot_revision(self.source))

    def test_native_length_and_literal_boundaries(self):
        for value in ('가'*240,'A'*240,'🌊'*120,'첫째 줄\n둘째 줄','100% & <English>'):
            self.assertTrue(valid(value))
        for value in ('가'*241,'🌊'*121,'\n'.join('x' for _ in range(17)),'a\rb','a\tb','\u200da','\n '):
            self.assertFalse(valid(value))
        model=json.loads(self.original)
        target='case-native'
        result=title_text_copy(model,dict(projectId=model['id'],clipId='clip-title',trackId='v1',
                          replacementText=REPLACEMENT,expectedRevision=snapshot_revision(model)),new_project_id=target)
        self.assertTrue(result['ok'],result)
        expected=json.loads(json.dumps(model))
        expected['id']=target;expected['clips'][1]['text']=REPLACEMENT
        self.assertEqual(result['project'],expected)

    def test_official_sdk_exact_approval_without_text_or_original_changes(self):
        async def run():
            async with stdio_client(parameters(self.root,'--enable-title-text-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(tools[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,tools)
                    reply=await client.call_tool(PREVIEW,self.r)
                    self.assertFalse(reply.is_error,reply)
                    proof=reply.structured_content
                    self.assertEqual((proof['targetUtf16Units'],proof['targetLineCount']),(len(REPLACEMENT),2))
                    for word in (SECRET,PRIVATE_PATH,'Protected synthetic',str(self.root),REPLACEMENT,'Literal English'):
                        self.assertNotIn(word,reply.model_dump_json())
                    echo=await client.call_tool(PREVIEW,self.r|{'replacement_text':'Protected synthetic'})
                    self.assertFalse(echo.is_error,echo)
                    self.assertEqual(set(echo.structured_content),set(proof))
                    for extra,code in (({'clip_id':'clip-video'},'UNSUPPORTED_KIND'),
                         ({'replacement_text':'\t bad'},'BAD_TITLE_TEXT_REQUEST'),
                         ({'replacement_text':'가'*241},'INVALID_TITLE_TEXT_PREVIEW_ARGUMENTS'),
                         ({'text':PRIVATE_PATH},'INVALID_TITLE_TEXT_PREVIEW_ARGUMENTS')):
                        reply=await client.call_tool(PREVIEW,self.r|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
            flags=('--approve-title-text-copy','fixture','clip-title','v1',replacement_digest(REPLACEMENT),self.r['expected_revision'])
            async with stdio_client(parameters(self.root,*flags)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(extra,code):
                        reply=await client.call_tool(APPLY,self.r|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
                    for extra in ({'clip_id':'clip-video'},{'replacement_text':'한글 제목만'},{'track_id':'a1'},
                                  {'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'TITLE_TEXT_NOT_APPROVED')
                    for extra in ({'replacement_text':True},{'text':PRIVATE_PATH}):
                        await reject(extra,'INVALID_TITLE_TEXT_COPY_ARGUMENTS')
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
                    for key in ('clipId','trackId','targetUtf16Units','targetLineCount'):
                        self.assertEqual(result[key],proof[key])
                    dest=self.folder/(result['projectId']+SUFFIX)
                    expected=json.loads(self.original)
                    expected['id']=result['projectId']
                    expected['clips'][1]['text']=REPLACEMENT
                    saved=json.loads(dest.read_bytes())
                    self.assertEqual(saved,expected)
                    self.assertEqual(result['revision'],snapshot_revision(saved))
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_caption_dynamic_and_collision(self):
        store=ApprovedTitleTextCopyStore(self.root,(self.r['project_id'],self.r['clip_id'],self.r['track_id'],replacement_digest(REPLACEMENT),self.r['expected_revision']))
        self.addCleanup(store.close)
        sentinel=self.root/'guard'
        sentinel.write_bytes(b'untouched')
        dest=self.folder/('a'*32+SUFFIX)
        dest.symlink_to(sentinel)
        with patch('mcp_title_text.uuid4',side_effect=[SimpleNamespace(hex=ch*32) for ch in 'ab']):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply(**self.r)
        self.assertTrue(dest.is_symlink())
        self.assertEqual(sentinel.read_bytes(),b'untouched')
        self.assertEqual(self.file.read_bytes(),self.original)
        for restricted,code in (('locked','TRACK_LOCKED'),('caption','UNSUPPORTED_KIND'),
                                ('animated','TITLE_COMPOSITE_UNSUPPORTED')):
            model=json.loads(self.original)
            clip=model['clips'][1]
            if restricted=='locked':model['tracks'][0]['locked']=True
            if restricted=='caption':model['tracks'][0]['role']='caption'
            if restricted=='animated':clip['transformKeys']={'opacity':[{'t':0,'v':1}]}
            self.file.write_text(json.dumps(model))
            req=self.r|{'expected_revision':snapshot_revision(model)}
            store=ApprovedTitleTextCopyStore(self.root,(req['project_id'],req['clip_id'],req['track_id'],replacement_digest(REPLACEMENT),req['expected_revision']))
            self.addCleanup(store.close)
            with self.assertRaisesRegex(ReadFault,'^'+code+'$'):
                store.apply(**req)
        self.assertCountEqual(self.folder.iterdir(),[self.file,dest])



if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--browser-copy':
        root=Path(sys.argv[2])
        src=json.loads((root/'projects'/'title-text-source.cutstudio.json').read_bytes())
        rev=snapshot_revision(src)
        async def publish():
            approval=('--approve-title-text-copy','title-text-source','target','v1',replacement_digest(REPLACEMENT),rev)
            async with stdio_client(parameters(root,*approval)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    reply=await client.call_tool(APPLY,dict(project_id='title-text-source',clip_id='target',track_id='v1',
                                                 replacement_text=REPLACEMENT,expected_revision=rev))
                    assert not reply.is_error,reply
                    print(json.dumps(reply.structured_content))
        asyncio.run(publish())
    else:
        unittest.main()
