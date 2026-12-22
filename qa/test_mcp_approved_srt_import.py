"""Official SDK exact SRT import scope and literal payload acceptance."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_srt_import import SCOPE,payload_digest
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,stdio_client,write

PREVIEW='preview_srt_import'
APPLY='apply_approved_srt_import_copy'
SRT='\ufeff2\r\n00:00:00,833 --> 00:00:01,250\r\n<b>English 100%</b>\r\n\r\n1\r\n00:00:00,000 --> 00:00:00,500\r\n한글 자막\r\n둘째 줄\r\n'


def request(project):
    return dict(project_id=project['id'],scope=SCOPE,srt_text=SRT,expected_revision=snapshot_revision(project))


def flags(project):
    return '--approve-srt-import-copy',project['id'],SCOPE,payload_digest(SRT.encode('utf-8')),snapshot_revision(project)


class SrtImportQA(unittest.TestCase):
    def test_sdk_exact_literal_cues_without_disclosure(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        projects=root/'projects';projects.mkdir(mode=0o700)
        doc={'version':1,'id':'fixture','name':PRIVATE_PATH,'width':1280,'height':720,'fps':24,
             'tracks':[{'id':'other','name':SECRET,'type':'visual'}],'assets':[],
             'clips':[{'id':'keep','trackId':'other','kind':'text','start':3,'duration':1,'text':'Existing '+SECRET}]}
        f=write(projects,'fixture',doc)
        untouched=f.read_bytes()
        async def run():
            args=request(doc)
            async with stdio_client(parameters(root,'--enable-srt-import-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={t.name:t for t in (await client.list_tools()).tools}
                    self.assertNotIn(APPLY,tools)
                    self.assertTrue(tools[PREVIEW].annotations.read_only_hint)
                    reply=await client.call_tool(PREVIEW,args)
                    self.assertFalse(reply.is_error,reply)
                    self.assertEqual(reply.structured_content['cueCount'],2)
                    for text in ('한글 자막','English 100%',SECRET,PRIVATE_PATH,str(root)):
                        self.assertNotIn(text,reply.model_dump_json())
                    for extra,code in (({'file':PRIVATE_PATH},'INVALID_SRT_IMPORT_PREVIEW_ARGUMENTS'),
                        ({'scope':'other'},'INVALID_SRT_IMPORT_PREVIEW_ARGUMENTS'),
                        ({'srt_text':SRT.replace('00:00:00,833','00:00:00,250')},'SRT_CUES_OVERLAP'),
                        ({'srt_text':SRT.replace('00:00:00,833','00:00:99,833')},'SRT_CUES_INVALID'),
                        ({'srt_text':SRT.replace('00:00:01,250','00:00:01,250 position:20')},'SRT_CUES_INVALID'),
                        ({'srt_text':SRT.replace('둘째 줄','둘째\u202e 줄')},'SRT_CUES_INVALID'),
                        ({'srt_text':SRT.replace('둘째 줄','가'*241)},'SRT_CUES_INVALID')):
                        reply=await client.call_tool(PREVIEW,args|extra)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                    self.assertEqual(list(projects.iterdir()),[f])
            async with stdio_client(parameters(root,*flags(doc))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(extra,code):
                        reply=await client.call_tool(APPLY,args|extra)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertTrue(reply.is_error,reply)
                    await reject({'srt_text':SRT+'\n'},'SRT_IMPORT_NOT_APPROVED')
                    await reject({'project_id':'wrong'},'SRT_IMPORT_NOT_APPROVED')
                    stale=doc|{'name':'changed'};f.write_text(json.dumps(stale))
                    await reject({},'REVISION_MISMATCH')
                    self.assertEqual(list(projects.iterdir()),[f])
                    f.write_bytes(untouched)
                    reply=await client.call_tool(APPLY,args)
                    self.assertFalse(reply.is_error,reply)
                    for text in ('한글 자막','English 100%',SECRET,PRIVATE_PATH,str(root)):
                        self.assertNotIn(text,reply.model_dump_json())
                    r=reply.structured_content
                    dest=projects/(r['projectId']+SUFFIX)
                    data=json.loads(dest.read_bytes())
                    self.assertEqual(data['tracks'][:-1],doc['tracks'])
                    self.assertEqual(data['clips'][:1],doc['clips'])
                    self.assertEqual(data['tracks'][-1]['role'],'caption')
                    self.assertEqual(data['tracks'][-1]['id'],r['trackId'])
                    self.assertEqual([(x['start'],x['duration'],x['text']) for x in data['clips'][1:]],[
                        (0,.5,'한글 자막\n둘째 줄'),(20/24,10/24,'English 100%')])
                    await reject({},'APPROVAL_ALREADY_USED')
                    self.assertCountEqual(projects.iterdir(),[f,dest])
        asyncio.run(run())
        self.assertEqual(f.read_bytes(),untouched)


if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--browser-import':
        root=Path(sys.argv[2])
        src=json.loads((root/'projects'/'srt-import-source.cutstudio.json').read_bytes())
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
