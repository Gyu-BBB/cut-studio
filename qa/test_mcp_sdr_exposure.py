"""Official MCP SDK verification for COL-06 exact SDR exposure."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from mcp_sdr_exposure import exposure_copy,preview_exposure
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, PRIVATE_PATH, SECRET, project, stdio_client, write

PREVIEW='preview_sdr_exposure'
APPLY='apply_approved_sdr_exposure_copy'
PREVIEW_FLAG='--enable-sdr-exposure-preview'
APPROVAL='--approve-sdr-exposure-copy'


def arguments(doc,clip='clip-video',ev=12):
    return dict(project_id=doc['id'],clip_id=clip,track_id='v1',exposure_tenths=ev,
                expected_revision=snapshot_revision(doc))


def request(doc,ev=12):
    r=arguments(doc,ev=ev)
    return dict(projectId=r['project_id'],clipId=r['clip_id'],trackId=r['track_id'],
                exposureTenths=r['exposure_tenths'],expectedRevision=r['expected_revision'])


def flags(r):
    return (APPROVAL,r['project_id'],r['clip_id'],r['track_id'],str(r['exposure_tenths']),r['expected_revision'])


class ExposureTest(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects'
        self.folder.mkdir(mode=0o700)
        self.source=project('grade-fixture')
        self.source['tracks'][0]['locked']=False
        self.source['clips'][0].update(brightness=.15,contrast=1.1,saturation=.92,effects=[
            {'type':'sdrGrade','enabled':True,'exposure':-.3,'temperature':11,'tint':-8,'highlights':20}])
        self.file=write(self.folder,self.source['id'],self.source)
        self.original=self.file.read_bytes()

    def test_exact_copy_preserves_every_other_field_and_rejects_noncanonical(self):
        for ev in (-30,-1,0,1,30):
            original=json.loads(self.original)
            result=exposure_copy(original,request(original,ev),new_project_id='new')
            self.assertTrue(result['ok'],result)
            expect=json.loads(self.original)
            expect['id']='new'
            expect['clips'][0]['effects'][0]['exposure']=ev/10
            self.assertEqual(result['project'],expect)
            self.assertEqual(result['revision'],snapshot_revision(expect))
            self.assertFalse(result['filesVerified'])
        for what,code in (
            ('empty','SDR_EXPOSURE_STACK_UNSUPPORTED'),('disabled','SDR_EXPOSURE_STACK_UNSUPPORTED'),
            ('multiple','SDR_EXPOSURE_STACK_UNSUPPORTED'),('invalid_value','SDR_EXPOSURE_STACK_UNSUPPORTED'),
            ('hdr','SDR_EXPOSURE_SOURCE_UNSUPPORTED'),('recoded','RETIME_UNSUPPORTED'),
            ('mask','SDR_EXPOSURE_COMPOSITE_UNSUPPORTED'),('locked','TRACK_LOCKED')):
            data=json.loads(self.original)
            clip=data['clips'][0];grade=clip['effects'][0]
            if what=='empty':clip['effects']=[]
            if what=='disabled':grade['enabled']=False
            if what=='multiple':clip['effects'].append({'type':'mirrorHorizontal','enabled':True})
            if what=='invalid_value':grade['exposure']=.75
            if what=='hdr':data['assets'][0]['sourceColor']={'color_transfer':'smpte2084'}
            if what=='recoded':clip['ratePercent']=150
            if what=='mask':clip['maskShape']='ellipse'
            if what=='locked':data['tracks'][0]['locked']=True
            self.assertEqual(preview_exposure(data,request(data))['error']['code'],code)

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
                    self.assertEqual(response.structured_content,{'ok':True,'kind':'sdr_exposure_preview',
                        'projectId':self.source['id'],'revision':r['expected_revision'],'clipId':'clip-video','trackId':'v1',
                        'beforeExposureTenths':-3,'targetExposureTenths':12,'filesVerified':False})
                    for word in (SECRET,PRIVATE_PATH,str(self.root)):
                        self.assertNotIn(word,response.model_dump_json())
                    for extra,code in (({'exposure_tenths':-3},'SDR_EXPOSURE_NO_CHANGE'),
                         ({'exposure_tenths':True},'INVALID_SDR_EXPOSURE_PREVIEW_ARGUMENTS'),
                         ({'exposure_tenths':12.4},'INVALID_SDR_EXPOSURE_PREVIEW_ARGUMENTS'),
                         ({'exposure_tenths':31},'INVALID_SDR_EXPOSURE_PREVIEW_ARGUMENTS'),
                         ({'file':PRIVATE_PATH},'INVALID_SDR_EXPOSURE_PREVIEW_ARGUMENTS')):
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
                    for extra in ({'exposure_tenths':13},{'clip_id':'clip-title'},{'track_id':'a1'},
                                  {'expected_revision':'sha256:'+'0'*64}):
                        await reject(extra,'SDR_EXPOSURE_NOT_APPROVED')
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
                    expected['id']=result['projectId'];expected['clips'][0]['effects'][0]['exposure']=1.2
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
        doc=json.loads((root/'projects'/'sdr-exposure-source.cutstudio.json').read_text())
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
