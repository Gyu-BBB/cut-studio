"""Official MCP SDK and native byte records for bounded private SRT."""
import asyncio
import json
from pathlib import Path
import stat
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mcp_read_store import ReadFault,snapshot_revision
from mcp_srt_export import ApprovedSrtExportStore,SCOPE
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,stdio_client,write

PREVIEW='preview_srt_export'
APPLY='apply_approved_srt_export'


def request(p):
    return dict(project_id=p['id'],scope=SCOPE,expected_revision=snapshot_revision(p))


def flags(p):
    return '--approve-srt-export',p['id'],SCOPE,snapshot_revision(p)


class SrtExportQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects'
        self.out=self.root/'mcp-render-output'
        self.projects.mkdir(mode=0o700)
        self.out.mkdir(mode=0o700)
        cue=lambda id,track,text,start:dict(id=id,trackId=track,kind='text',text=text,start=start,duration=.5)
        self.doc=dict(version=1,id='fixture',name=PRIVATE_PATH,fps=24,width=1280,height=720,assets=[],
            tracks=[{'id':'v1','type':'visual'},
                    {'id':'c1','type':'visual','role':'caption'},
                    {'id':'c2','type':'visual','role':'caption','muted':True,'locked':True}],
            clips=[cue('v1-title','v1','Exclude this title',0),
                   cue('second','c2','  English 100% \n \t\n second row  ',.25),
                   cue('first','c1','  한글 자막\n두 번째 '+SECRET+'  ',1/24),
                   cue('third','c1','Same timestamp tie',.25),
                   cue('blank','c2','  \t\n',1)])
        self.file=write(self.projects,'fixture',self.doc)
        self.raw=self.file.read_bytes()

    def test_official_sdk_no_disclosure_scope_revision_and_one_shot(self):
        async def run():
            args=request(self.doc)
            async with stdio_client(parameters(self.root,'--enable-srt-export-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={t.name:t for t in (await client.list_tools()).tools}
                    self.assertNotIn(APPLY,tools)
                    self.assertTrue(tools[PREVIEW].annotations.read_only_hint)
                    reply=await client.call_tool(PREVIEW,args)
                    self.assertFalse(reply.is_error,reply)
                    self.assertEqual((reply.structured_content['captionTrackCount'],reply.structured_content['cueCount']),(2,3))
                    for text in (PRIVATE_PATH,SECRET,'한글 자막','English 100%',str(self.root)):
                        self.assertNotIn(text,reply.model_dump_json())
                    self.assertEqual(list(self.out.iterdir()),[])
            async with stdio_client(parameters(self.root,*flags(self.doc))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(extra,code):
                        reply=await client.call_tool(APPLY,args|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
                    await reject({'project_id':'another'},'SRT_EXPORT_NOT_APPROVED')
                    await reject({'scope':'c1'},'INVALID_SRT_EXPORT_ARGUMENTS')
                    await reject({'path':PRIVATE_PATH},'INVALID_SRT_EXPORT_ARGUMENTS')
                    stale=self.doc|{'name':'New title'}
                    self.file.write_text(json.dumps(stale))
                    await reject({},'REVISION_MISMATCH')
                    self.assertEqual(list(self.out.iterdir()),[])
                    self.file.write_bytes(self.raw)
                    reply=await client.call_tool(APPLY,args)
                    self.assertFalse(reply.is_error,reply)
                    for text in (PRIVATE_PATH,SECRET,'한글 자막','English 100%',str(self.root),'.srt'):
                        self.assertNotIn(text,reply.model_dump_json())
                    f=self.out/(reply.structured_content['exportId']+'.srt')
                    self.assertEqual(stat.S_IMODE(f.stat().st_mode),0o600)
                    expected=('1\n00:00:00,042 --> 00:00:00,542\n한글 자막\n두 번째 '+SECRET+
                        '\n\n2\n00:00:00,250 --> 00:00:00,750\nEnglish 100% \n second row'+
                        '\n\n3\n00:00:00,250 --> 00:00:00,750\nSame timestamp tie\n').encode()
                    self.assertEqual(f.read_bytes(),expected)
                    await reject({},'APPROVAL_ALREADY_USED')
                    self.assertEqual(list(self.out.iterdir()),[f])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.raw)

    def test_atomic_no_overwrite_and_private_directory(self):
        args=request(self.doc)
        approval=(args['project_id'],args['scope'],args['expected_revision'])
        self.out.chmod(0o755)
        with self.assertRaisesRegex(ReadFault,'^SRT_ROOT_NOT_PRIVATE$'):
            ApprovedSrtExportStore(self.root,approval)
        self.out.chmod(0o700)
        store=ApprovedSrtExportStore(self.root,approval)
        self.addCleanup(store.close)
        dest=self.out/('a'*32+'.srt')
        dest.write_bytes(b'leave intact')
        with patch('mcp_srt_export.uuid4',side_effect=[SimpleNamespace(hex=x*32) for x in 'ab']):
            with self.assertRaisesRegex(ReadFault,'^SRT_OUTPUT_NAME_CONFLICT$'):
                store.apply(**args)
        self.assertEqual(dest.read_bytes(),b'leave intact')
        self.assertEqual(list(self.out.iterdir()),[dest])
        self.assertEqual(self.file.read_bytes(),self.raw)

    def test_source_change_during_encoding_refuses_publication(self):
        args=request(self.doc)
        store=ApprovedSrtExportStore(self.root,(args['project_id'],args['scope'],args['expected_revision']))
        self.addCleanup(store.close)
        def encoding(_):
            self.file.write_text(json.dumps(self.doc|{'name':'Changed concurrently'}))
            return b'private output\n'
        with patch('mcp_srt_export._encode',side_effect=encoding):
            with self.assertRaisesRegex(ReadFault,'^REVISION_MISMATCH$'):
                store.apply(**args)
        self.assertEqual(list(self.out.iterdir()),[])


if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--browser-export':
        root=Path(sys.argv[2])
        src=json.loads((root/'projects'/'srt-source.cutstudio.json').read_bytes())
        async def publish():
            async with stdio_client(parameters(root,*flags(src))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    reply=await client.call_tool(APPLY,request(src))
                    assert not reply.is_error,reply
                    print(json.dumps(reply.structured_content))
        asyncio.run(publish())
    else:
        unittest.main()
