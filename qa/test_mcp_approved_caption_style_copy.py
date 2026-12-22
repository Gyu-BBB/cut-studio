"""Official MCP SDK: private GFX-18 all-cue styling with no cue content in responses."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from mcp_read_store import snapshot_revision,SUFFIX
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,project,stdio_client,write

PREVIEW='preview_caption_style'
APPLY='apply_approved_caption_style_copy'
STYLE={'font_size_px':64,'x_percent':60,'y_percent':30,'line_spacing_px':17,'color_hex':'#00ff00','alignment':'left'}
PATCH={'fontSize':64,'x':.6,'y':.3,'lineSpacing':17,'color':'#00ff00','textAlign':'left'}


def args(source):
    return dict(project_id=source['id'],track_id='caption',style=STYLE,expected_revision=snapshot_revision(source))


def flags(source):
    a=args(source)
    return '--approve-caption-style-copy',a['project_id'],a['track_id'],a['expected_revision'],json.dumps(STYLE)


class CaptionStyleQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('fixture')
        self.source['tracks'] += [
            {'id':'caption','type':'visual','role':'caption','name':f'Protected {PRIVATE_PATH}'},
            {'id':'caption2','type':'visual','role':'caption','locked':True,'name':'Second caption'},
            {'id':'caption3','type':'visual','role':'caption','name':'Empty'},
        ]
        template=self.source['clips'][1]
        for i,tid in enumerate(('caption','caption','caption2')):
            self.source['clips'].append({**template,'id':f'cue{i}','trackId':tid,'start':i+1,'duration':1,
                                         'text':f'Protected {SECRET} {PRIVATE_PATH}'})
        self.file=write(self.folder,self.source['id'],self.source)
        self.original=self.file.read_bytes()

    def test_scopes_exact_revision_and_content_nondisclosure(self):
        async def run():
            request=args(self.source)
            async with stdio_client(parameters(self.root,'--enable-caption-style-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    tools={t.name:t for t in (await client.list_tools()).tools}
                    self.assertTrue(tools[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,tools)
                    reply=await client.call_tool(PREVIEW,request)
                    self.assertFalse(reply.is_error,reply)
                    self.assertEqual(reply.structured_content['changedCueCount'],2)
                    for word in ('Protected',SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(word,reply.model_dump_json())
                    for patch,code in (({'track_id':'v1'},'NOT_CAPTION_TRACK'),
                           ({'track_id':'caption2'},'TRACK_LOCKED'),
                           ({'track_id':'caption3'},'CAPTION_TRACK_EMPTY'),
                           ({'style':STYLE|{'x_percent':True}},'INVALID_CAPTION_STYLE_PREVIEW_ARGUMENTS'),
                           ({'style':STYLE|{'color_hex':'#00FF00'}},'INVALID_CAPTION_STYLE_PREVIEW_ARGUMENTS'),
                           ({'style':STYLE|{'text':PRIVATE_PATH}},'INVALID_CAPTION_STYLE_PREVIEW_ARGUMENTS')):
                        reply=await client.call_tool(PREVIEW,request|patch)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,reply.model_dump_json())
            async with stdio_client(parameters(self.root,*flags(self.source))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    async def reject(patch,code):
                        reply=await client.call_tool(APPLY,request|patch)
                        self.assertTrue(reply.is_error,reply)
                        self.assertIn(code,reply.model_dump_json())
                    await reject({'style':STYLE|{'font_size_px':65}},'CAPTION_STYLE_NOT_APPROVED')
                    await reject({'track_id':'caption2'},'CAPTION_STYLE_NOT_APPROVED')
                    stale=json.loads(self.original)
                    stale['clips'][-1]['text']='changed but never echoed'
                    self.file.write_text(json.dumps(stale))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.original)
                    reply=await client.call_tool(APPLY,request)
                    self.assertFalse(reply.is_error,reply)
                    for word in ('Protected',SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(word,reply.model_dump_json())
                    result=reply.structured_content
                    self.assertEqual((result['cueCount'],result['changedCueCount']),(2,2))
                    dest=self.folder/(result['projectId']+SUFFIX)
                    expected=json.loads(self.original);expected['id']=result['projectId']
                    for cue in expected['clips']:
                        if cue['trackId']=='caption':cue.update(PATCH)
                    self.assertEqual(json.loads(dest.read_bytes()),expected)
                    await reject({},'APPROVAL_ALREADY_USED')
                    self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.original)


if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--browser-copy':
        root=Path(sys.argv[2])
        src=json.loads((root/'projects'/'caption-source.cutstudio.json').read_bytes())
        async def publish():
            async with stdio_client(parameters(root,*flags(src))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                    await client.initialize()
                    reply=await client.call_tool(APPLY,args(src))
                    assert not reply.is_error,reply
                    print(json.dumps(reply.structured_content))
        asyncio.run(publish())
    else:
        unittest.main()
