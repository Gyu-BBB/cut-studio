"""Official MCP SDK verification for FX-12 exact native static mask geometry."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_privacy_mosaic_add import mosaic_add_copy,preview_mosaic_add
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

PREVIEW='preview_privacy_mosaic_add'
APPLY='apply_approved_privacy_mosaic_add_copy'
PREVIEW_FLAG='--enable-privacy-mosaic-add-preview'
APPROVAL='--approve-privacy-mosaic-add-copy'


TARGET={'left':20,'top':22,'width':55,'height':50,'size':18}
_KEYS={'left':'mosaicLeft','top':'mosaicTop','width':'mosaicWidth','height':'mosaicHeight','size':'mosaicSize'}


def arguments(doc,clip='clip-video',settings=TARGET):
    return {'project_id':doc['id'],'clip_id':clip,'track_id':'v1',
            **settings,'expected_revision':snapshot_revision(doc)}


def request(doc,settings=TARGET):
    r=arguments(doc,settings=settings)
    return {'projectId':r['project_id'],'clipId':r['clip_id'],'trackId':r['track_id'],
            **settings,'expectedRevision':r['expected_revision']}


def flags(r):
    return (APPROVAL,r['project_id'],r['clip_id'],r['track_id'],
            *(str(r[k]) for k in _KEYS),r['expected_revision'])


def mutate(doc,settings):
    doc['clips'][0]['effects']=[{'type':'privacyMosaic','enabled':True}|
                                {native:settings[k] for k,native in _KEYS.items()}]


class PrivacyMosaicAddTest(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('sharpen-fixture')
        self.source['tracks'][0]['locked']=False
        self.source['assets'][0]['type']='image'
        self.source['assets'][0]['type']='image'
        self.source['clips'][0].update(kind='image',sourceIn=0,brightness=.09)
        self.file=write(self.folder,self.source['id'],self.source)
        self.original=self.file.read_bytes()

    def test_exact_copy_preserves_every_other_field_and_rejects_noncanonical(self):
        for settings in (TARGET,TARGET|{"left":0,"top":0,"width":100,"height":100,"size":50},TARGET|{"width":5,"height":5,"size":3}):
            original=json.loads(self.original)
            result=mosaic_add_copy(original,request(original,settings),new_project_id='new')
            self.assertTrue(result['ok'],result)
            expect=json.loads(self.original)
            expect['id']='new'
            mutate(expect,settings)
            self.assertEqual(result['project'],expect)
            self.assertEqual(result['revision'],snapshot_revision(expect))
            self.assertFalse(result['filesVerified'])
        for what,code in (
            ('mask','PRIVACY_MOSAIC_ADD_COMPOSITE_UNSUPPORTED'),('linked','LINKED_MEDIA'),
            ('enabled_mosaic','PRIVACY_MOSAIC_ADD_STACK_UNSUPPORTED'),
            ('disabled_mosaic','PRIVACY_MOSAIC_ADD_STACK_UNSUPPORTED'),
            ('unknown','PRIVACY_MOSAIC_ADD_STACK_UNSUPPORTED'),
            ('transformed','PRIVACY_MOSAIC_ADD_TRANSFORM_UNSUPPORTED'),
            ('hdr','PRIVACY_MOSAIC_ADD_SOURCE_UNSUPPORTED'),('recoded','RETIME_UNSUPPORTED'),
            ('video','UNSUPPORTED_KIND'),('locked','TRACK_LOCKED')):
            data=json.loads(self.original)
            clip=data['clips'][0]
            if what=='mask':clip['maskShape']='rectangle'
            if what=='linked':clip['avPeerId']='clip-audio'
            if what in ('enabled_mosaic','disabled_mosaic'):
                mutate(data,TARGET)
                clip['effects'][0]['enabled']=what=='enabled_mosaic'
            if what=='unknown':clip['effects']=[{'type':'sharpen','enabled':True}]
            if what=='transformed':clip['rotation']=12
            if what=='hdr':data['assets'][0]['sourceColor']={'color_transfer':'smpte2084'}
            if what=='recoded':clip['ratePercent']=150
            if what=='video':clip['kind']='video'
            if what=='locked':data['tracks'][0]['locked']=True
            self.assertEqual(preview_mosaic_add(data,request(data))['error']['code'],code)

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
                    self.assertEqual(response.structured_content,{'ok':True,'kind':'privacy_mosaic_add_preview',
                        'projectId':self.source['id'],'revision':r['expected_revision'],'clipId':'clip-video','trackId':'v1',
                        'operation':'add_enabled_privacy_mosaic','targetPercent':TARGET,'filesVerified':False})
                    for word in (SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(word,response.model_dump_json())
                    for extra,code in (({'left':90},'BAD_PRIVACY_MOSAIC_ADD_REQUEST'),
                         ({'top':True},'INVALID_PRIVACY_MOSAIC_ADD_PREVIEW_ARGUMENTS'),
                         ({'width':50.4},'INVALID_PRIVACY_MOSAIC_ADD_PREVIEW_ARGUMENTS'),
                         ({'size':2},'INVALID_PRIVACY_MOSAIC_ADD_PREVIEW_ARGUMENTS'),
                         ({'enabled':False},'INVALID_PRIVACY_MOSAIC_ADD_PREVIEW_ARGUMENTS'),
                         ({'file':PRIVATE_PATH},'INVALID_PRIVACY_MOSAIC_ADD_PREVIEW_ARGUMENTS')):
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
                    for extra in ({'left':21},{'width':56},{'top':23},{'height':51},{'size':19},{'clip_id':'clip-title'},{'track_id':'a1'},
                                  {'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'PRIVACY_MOSAIC_ADD_NOT_APPROVED')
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
                    expected['id']=result['projectId'];mutate(expected,TARGET)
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
        doc=json.loads((root/'projects'/'privacy-mosaic-add-source.cutstudio.json').read_text())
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
