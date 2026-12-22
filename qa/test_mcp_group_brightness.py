"""Official SDK approval for existing two-target native still brightness adjustments."""
import asyncio
import json
from pathlib import Path
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,stdio_client,write

PREVIEW='preview_group_brightness'
APPLY='apply_approved_group_brightness_copy'


def request(d):
    return dict(project_id=d['id'],owner_track_id='owner',first_target_id='second',second_target_id='target',
                brightness_percent=40,expected_revision=snapshot_revision(d))


def flags(a):
    return ('--approve-group-brightness-copy',a['project_id'],a['owner_track_id'],a['first_target_id'],
            a['second_target_id'],str(a['brightness_percent']),a['expected_revision'])


class GroupBrightnessQA(unittest.TestCase):
    def test_sdk_exact_saved_group_scope_and_brightness(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        projects=root/'projects';projects.mkdir(mode=0o700)
        tracks=[dict(id=n,type='visual',name=PRIVATE_PATH,muted=False) for n in ('target','peer','second','owner')]
        assets=[dict(id=n,name=PRIVATE_PATH,type='image',width=320,height=180,duration=5,hasAudio=False,url='/media/'+n)
                for n in ('img1','img2','img3')]
        clips=[dict(id='c'+str(i),kind='image',assetId=a['id'],trackId=t['id'],start=0,duration=.5)
               for i,(a,t) in enumerate(zip(assets,tracks))]
        adjustment=dict(version=2,ownerId='owner',targetIds=['second','target'],amount=.1,enabled=True,bounds=[.25,.25,.5,.5])
        doc=dict(id='group-fixture',version=1,width=1280,height=720,fps=24,name=PRIVATE_PATH,
                 tracks=tracks,assets=assets,clips=clips,trackAdjustment=adjustment)
        f=write(projects,doc['id'],doc);original=f.read_bytes();args=request(doc)
        async def run():
            async with stdio_client(parameters(root,'--enable-group-brightness-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=12) as c:
                    await c.initialize();self.assertNotIn(APPLY,{t.name for t in (await c.list_tools()).tools})
                    r=await c.call_tool(PREVIEW,args);self.assertFalse(r.is_error,r)
                    self.assertFalse(r.structured_content['filesVerified'])
                    for extra,code in (({'second_target_id':'peer'},'GROUP_BRIGHTNESS_SCOPE_MISMATCH'),
                                       ({'path':PRIVATE_PATH},'INVALID_GROUP_BRIGHTNESS_ARGUMENTS'),
                                       ({'brightness_percent':10},'GROUP_BRIGHTNESS_NO_CHANGE')):
                        r=await c.call_tool(PREVIEW,args|extra)
                        self.assertTrue(r.is_error,r);self.assertIn(code,r.model_dump_json());self.assertNotIn(PRIVATE_PATH,r.model_dump_json())
                    changed=doc|{'trackColorAdjustment':{'enabled':True}}
                    f.write_text(json.dumps(changed));r=await c.call_tool(PREVIEW,request(changed))
                    self.assertIn('GROUP_BRIGHTNESS_SCOPE_MISMATCH',r.model_dump_json())
                    f.write_bytes(original)
            async with stdio_client(parameters(root,*flags(args))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=12) as c:
                    await c.initialize()
                    async def reject(extra,code):
                        r=await c.call_tool(APPLY,args|extra);self.assertTrue(r.is_error,r);self.assertIn(code,r.model_dump_json())
                    await reject({'brightness_percent':41},'GROUP_BRIGHTNESS_NOT_APPROVED')
                    f.write_text(json.dumps(doc|{'name':'stale'}));await reject({},'REVISION_MISMATCH');f.write_bytes(original)
                    r=await c.call_tool(APPLY,args);self.assertFalse(r.is_error,r)
                    self.assertNotIn(PRIVATE_PATH,r.model_dump_json())
                    result=r.structured_content
                    out=json.loads((projects/(result['projectId']+SUFFIX)).read_bytes())
                    self.assertEqual(out,doc|{'id':result['projectId'],'trackAdjustment':adjustment|{'amount':.4}})
                    await reject({},'APPROVAL_ALREADY_USED')
        asyncio.run(run())
        self.assertEqual(f.read_bytes(),original);self.assertFalse((root/'media').exists())


if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--browser-copy':
        root=Path(sys.argv[2]);doc=json.loads((root/'projects'/('group-fixture'+SUFFIX)).read_bytes());args=request(doc)
        async def publish():
            async with stdio_client(parameters(root,*flags(args))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=12) as c:
                    await c.initialize();reply=await c.call_tool(APPLY,args)
                    assert not reply.is_error,reply
                    print(json.dumps(reply.structured_content))
        asyncio.run(publish())
    else:unittest.main()
