"""Official MCP SDK verification for FX-13 exact native highlight glow."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_highlight_glow import key_copy,preview_key
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

PREVIEW='preview_highlight_glow'
APPLY='apply_approved_highlight_glow_copy'
PREVIEW_FLAG='--enable-highlight-glow-preview'
APPROVAL='--approve-highlight-glow-copy'


BASE={'glowThreshold':100,'glowRadius':4,'glowStrength':40}
TARGET={'glowThreshold':58,'glowRadius':12,'glowStrength':130}


def arguments(doc,clip='clip-video',settings=TARGET):
    return dict(project_id=doc['id'],clip_id=clip,track_id='v1',
                glow_threshold=settings['glowThreshold'],
                glow_radius=settings['glowRadius'],glow_strength=settings['glowStrength'],
                expected_revision=snapshot_revision(doc))


def request(doc,settings=TARGET):
    r=arguments(doc,settings=settings)
    return dict(projectId=r['project_id'],clipId=r['clip_id'],trackId=r['track_id'],
                **settings,expectedRevision=r['expected_revision'])


def flags(r):
    return (APPROVAL,r['project_id'],r['clip_id'],r['track_id'],
            str(r['glow_threshold']),str(r['glow_radius']),str(r['glow_strength']),r['expected_revision'])


class HighlightGlowTest(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('sharpen-fixture')
        self.source['tracks'][0]['locked']=False
        self.source['clips'][0].update(brightness=.15,contrast=1.1,saturation=.92,effects=[
            {'type':'mirrorHorizontal','enabled':True},
            {'type':'highlightGlow','enabled':True,**BASE}])
        self.file=write(self.folder,self.source['id'],self.source)
        self.original=self.file.read_bytes()

    def test_exact_copy_preserves_every_other_field_and_rejects_noncanonical(self):
        for settings in (TARGET, BASE|{"glowThreshold":0,"glowRadius":1,"glowStrength":200}, BASE|{"glowRadius":24}):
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
            ('empty','HIGHLIGHT_GLOW_STACK_UNSUPPORTED'),('disabled','HIGHLIGHT_GLOW_STACK_UNSUPPORTED'),
            ('multiple','HIGHLIGHT_GLOW_STACK_UNSUPPORTED'),('unknown','HIGHLIGHT_GLOW_STACK_UNSUPPORTED'),('invalid_value','HIGHLIGHT_GLOW_STACK_UNSUPPORTED'),
            ('hdr','HIGHLIGHT_GLOW_SOURCE_UNSUPPORTED'),('recoded','RETIME_UNSUPPORTED'),
            ('mask','HIGHLIGHT_GLOW_COMPOSITE_UNSUPPORTED'),('locked','TRACK_LOCKED')):
            data=json.loads(self.original)
            clip=data['clips'][0];grade=clip['effects'][1]
            if what=='empty':clip['effects']=[]
            if what=='disabled':grade['enabled']=False
            if what=='multiple':clip['effects'].append(dict(grade))
            if what=='unknown':clip['effects'].append({'type':'lensWarp','enabled':True})
            if what=='invalid_value':grade['glowStrength']=.75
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
                    self.assertEqual(response.structured_content,{'ok':True,'kind':'highlight_glow_preview',
                        'projectId':self.source['id'],'revision':r['expected_revision'],'clipId':'clip-video','trackId':'v1',
                        'effectIndex':1,'before':BASE,'target':TARGET,'filesVerified':False})
                    for word in (SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(word,response.model_dump_json())
                    for extra,code in (({'glow_threshold':100,'glow_radius':4,'glow_strength':40},'HIGHLIGHT_GLOW_NO_CHANGE'),
                         ({'glow_threshold':True},'INVALID_HIGHLIGHT_GLOW_PREVIEW_ARGUMENTS'),
                         ({'glow_radius':12.4},'INVALID_HIGHLIGHT_GLOW_PREVIEW_ARGUMENTS'),
                         ({'glow_radius':0},'INVALID_HIGHLIGHT_GLOW_PREVIEW_ARGUMENTS'), ({'glow_strength':201},'INVALID_HIGHLIGHT_GLOW_PREVIEW_ARGUMENTS'),
                         ({'file':PRIVATE_PATH},'INVALID_HIGHLIGHT_GLOW_PREVIEW_ARGUMENTS')):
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
                    for extra in ({'glow_threshold':59},{'glow_radius':13},{'glow_strength':131},{'clip_id':'clip-title'},{'track_id':'a1'},
                                  {'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'HIGHLIGHT_GLOW_NOT_APPROVED')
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
        doc=json.loads((root/'projects'/'highlight-glow-source.cutstudio.json').read_text())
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
