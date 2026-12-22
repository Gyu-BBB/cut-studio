"""Official MCP SDK verification for FX-11 exact native chroma key."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_chroma_key import key_copy,preview_key
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

PREVIEW='preview_chroma_key'
APPLY='apply_approved_chroma_key_copy'
PREVIEW_FLAG='--enable-chroma-key-preview'
APPROVAL='--approve-chroma-key-copy'


BASE={'keyColor':'#002aff','tolerance':15,'softness':9,'spill':5}
TARGET={'keyColor':'#00ff00','tolerance':30,'softness':25,'spill':80}


def arguments(doc,clip='clip-video',settings=TARGET):
    return dict(project_id=doc['id'],clip_id=clip,track_id='v1',
                key_color=settings['keyColor'],tolerance=settings['tolerance'],
                softness=settings['softness'],spill=settings['spill'],
                expected_revision=snapshot_revision(doc))


def request(doc,settings=TARGET):
    r=arguments(doc,settings=settings)
    return dict(projectId=r['project_id'],clipId=r['clip_id'],trackId=r['track_id'],
                **settings,expectedRevision=r['expected_revision'])


def flags(r):
    return (APPROVAL,r['project_id'],r['clip_id'],r['track_id'],r['key_color'],
            str(r['tolerance']),str(r['softness']),str(r['spill']),r['expected_revision'])


class ChromaKeyTest(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('sharpen-fixture')
        self.source['tracks'][0]['locked']=False
        self.source['clips'][0].update(brightness=.15,contrast=1.1,saturation=.92,effects=[
            {'type':'mirrorHorizontal','enabled':True},
            {'type':'chromaKey','enabled':True,**BASE}])
        self.file=write(self.folder,self.source['id'],self.source)
        self.original=self.file.read_bytes()

    def test_exact_copy_preserves_every_other_field_and_rejects_noncanonical(self):
        for settings in (TARGET, BASE|{"tolerance":1,"softness":0,"spill":100}, BASE|{"tolerance":100}):
            original=json.loads(self.original)
            result=key_copy(original,request(original,settings),new_project_id='new')
            self.assertTrue(result['ok'],result)
            expect=json.loads(self.original)
            expect['id']='new'
            expect['clips'][0]['effects'][1].update(settings)
            self.assertEqual(result['project'],expect)
            self.assertEqual(result['revision'],snapshot_revision(expect))
            self.assertFalse(result['filesVerified'])
        for what,code in (
            ('empty','CHROMA_KEY_STACK_UNSUPPORTED'),('disabled','CHROMA_KEY_STACK_UNSUPPORTED'),
            ('multiple','CHROMA_KEY_STACK_UNSUPPORTED'),('unknown','CHROMA_KEY_STACK_UNSUPPORTED'),('invalid_value','CHROMA_KEY_STACK_UNSUPPORTED'),
            ('hdr','CHROMA_KEY_SOURCE_UNSUPPORTED'),('recoded','RETIME_UNSUPPORTED'),
            ('mask','CHROMA_KEY_COMPOSITE_UNSUPPORTED'),('locked','TRACK_LOCKED')):
            data=json.loads(self.original)
            clip=data['clips'][0];grade=clip['effects'][1]
            if what=='empty':clip['effects']=[]
            if what=='disabled':grade['enabled']=False
            if what=='multiple':clip['effects'].append(dict(grade))
            if what=='unknown':clip['effects'].append({'type':'lensWarp','enabled':True})
            if what=='invalid_value':grade['spill']=.75
            if what=='hdr':data['assets'][0]['sourceColor']={'color_transfer':'smpte2084'}
            if what=='recoded':clip['ratePercent']=150
            if what=='mask':clip['maskShape']='ellipse'
            if what=='locked':data['tracks'][0]['locked']=True
            self.assertEqual(preview_key(data,request(data))['error']['code'],code)

    def test_official_preview_and_single_use_approved_copy(self):
        r=arguments(self.source)
        async def verify():
            async with stdio_client(parameters(self.root,PREVIEW_FLAG)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertTrue(tools[PREVIEW].annotations.read_only_hint)
                    self.assertNotIn(APPLY,tools)
                    response=await c.call_tool(PREVIEW,r)
                    self.assertFalse(response.is_error,response)
                    self.assertEqual(response.structured_content,{'ok':True,'kind':'chroma_key_preview',
                        'projectId':self.source['id'],'revision':r['expected_revision'],'clipId':'clip-video','trackId':'v1',
                        'effectIndex':1,'before':BASE,'target':TARGET,'filesVerified':False})
                    for word in (SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(word,response.model_dump_json())
                    for extra,code in (({'key_color':'#002aff','tolerance':15,'softness':9,'spill':5},'CHROMA_KEY_NO_CHANGE'),
                         ({'tolerance':True},'INVALID_CHROMA_KEY_PREVIEW_ARGUMENTS'),
                         ({'softness':42.4},'INVALID_CHROMA_KEY_PREVIEW_ARGUMENTS'),
                         ({'key_color':'#00FF00'},'INVALID_CHROMA_KEY_PREVIEW_ARGUMENTS'), ({'spill':101},'INVALID_CHROMA_KEY_PREVIEW_ARGUMENTS'),
                         ({'file':PRIVATE_PATH},'INVALID_CHROMA_KEY_PREVIEW_ARGUMENTS')):
                        response=await c.call_tool(PREVIEW,r|extra)
                        self.assertTrue(response.is_error,response)
                        self.assertIn(code,response.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,response.model_dump_json())
            self.assertEqual(list(self.folder.iterdir()),[self.file])
            async with stdio_client(parameters(self.root,*flags(r))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                    await c.initialize()
                    async def reject(extra,code):
                        response=await c.call_tool(APPLY,r|extra)
                        self.assertTrue(response.is_error,response)
                        self.assertIn(code,response.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,response.model_dump_json())
                    for extra in ({'key_color':'#00ef00'},{'tolerance':31},{'softness':26},{'spill':81},{'clip_id':'clip-title'},{'track_id':'a1'},
                                  {'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'CHROMA_KEY_NOT_APPROVED')
                    stale=json.loads(self.original);stale['clips'][0]['brightness']=.2
                    self.file.write_text(json.dumps(stale))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.original)
                    self.assertEqual(list(self.folder.iterdir()),[self.file])
                    response=await c.call_tool(APPLY,r)
                    self.assertFalse(response.is_error,response)
                    for word in (SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(word,response.model_dump_json())
                    result=response.structured_content
                    self.assertEqual(result['sourceRevision'],r['expected_revision'])
                    path=self.folder/(result['projectId']+SUFFIX)
                    expected=json.loads(self.original)
                    expected['id']=result['projectId'];expected['clips'][0]['effects'][1].update(TARGET)
                    self.assertEqual(json.loads(path.read_bytes()),expected)
                    self.assertEqual(result['revision'],snapshot_revision(expected))
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(self.folder.iterdir(),[self.file,path])
        asyncio.run(verify())
        self.assertEqual(self.file.read_bytes(),self.original)


if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--browser-copy':
        root=Path(sys.argv[2])
        doc=json.loads((root/'projects'/'chroma-key-source.cutstudio.json').read_text())
        r=arguments(doc,'target')
        async def publish():
            async with stdio_client(parameters(root,*flags(r))) as (inp,out):
                async with ClientSession(inp,out,read_timeout_seconds=8) as client:
                    await client.initialize()
                    reply=await client.call_tool(APPLY,r)
                    assert not reply.is_error,reply
                    print(json.dumps(reply.structured_content))
        asyncio.run(publish())
    else:unittest.main()
