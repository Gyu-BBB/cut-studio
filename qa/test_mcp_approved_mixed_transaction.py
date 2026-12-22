"""Official stdio proof for one mixed cut/property transaction."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path

from mcp_read_store import snapshot_revision,SUFFIX
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,project,stdio_client,write

PREVIEW='preview_mixed_transaction'
APPLY='apply_approved_mixed_transaction_copy'


def cli(root,ident,plan,rev):
    return parameters(root,'--approve-mixed-transaction-copy',ident,rev,json.dumps(plan))


async def preview_apply(root,ident,plan,rev):
    async with stdio_client(cli(root,ident,plan,rev)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as c:
            await c.initialize()
            req={'project_id':ident,'plan':plan,'expected_revision':rev}
            check=await c.call_tool(PREVIEW,req)
            result=await c.call_tool(APPLY,req)
            if check.is_error or result.is_error:raise RuntimeError(f'{check} {result}')
            for key in ('cutPlan','propertyPlan','stepCount'):
                assert result.structured_content[key]==check.structured_content[key]
            return result.structured_content


class MixedTransactionQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects';self.folder.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['tracks'][0]['locked']=False
        one=self.doc['clips'][0]|{'start':0,'duration':1,'sourceIn':0}
        title=self.doc['clips'][1]|{'start':4,'textAlign':'left','color':'#ffffff'}
        self.doc['clips']=[one,one|{'id':'shorten','start':1},one|{'id':'omit','start':2},title]
        self.file=write(self.folder,'fixture',self.doc);self.orig=self.file.read_bytes()
        self.rev=snapshot_revision(self.doc)
        self.plan={'cuts':[{'op':'trim','clip_id':'shorten','start_frame':42,'end_frame_exclusive':60},
                           {'op':'delete','clip_id':'omit'}],
                   'properties':[{'op':'scale','clip_id':'clip-video','track_id':'v1','scale_percent':50},
                                 {'op':'opacity','clip_id':'clip-video','track_id':'v1','opacity_percent':55},
                                 {'op':'title_alignment','clip_id':'clip-title','track_id':'v1','text_align':'right'},
                                 {'op':'title_color','clip_id':'clip-title','track_id':'v1','color_hex':'#00ff00'}]}
        self.request={'project_id':'fixture','plan':self.plan,'expected_revision':self.rev}

    def test_mixed_preview_then_exact_approved_copy_preserve_unrelated_data(self):
        async def go():
            async with stdio_client(parameters(self.root,'--enable-mixed-transaction-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={x.name for x in (await c.list_tools()).tools}
                    self.assertIn(PREVIEW,tools);self.assertNotIn(APPLY,tools)
                    good=await c.call_tool(PREVIEW,self.request)
                    self.assertFalse(good.is_error,good)
                    for value in (PRIVATE_PATH,SECRET,str(self.root)):
                        self.assertNotIn(value,good.model_dump_json())
                    overlap=self.plan|{'properties':[self.plan['properties'][0]|{'clip_id':'shorten'}]}
                    total=self.plan|{'properties':self.plan['properties']*4}
                    duplicate=self.plan|{'properties':[self.plan['properties'][-1]]*2}
                    private=self.plan|{'properties':[self.plan['properties'][-1]|{'text':SECRET}]}
                    bad_color=self.plan|{'properties':[self.plan['properties'][-1]|{'color_hex':'red'}]}
                    for plan,code in ((overlap,'MIXED_TRANSACTION_CROSS_FAMILY_TARGET'),
                                      (total,'INVALID_MIXED_TRANSACTION_ARGUMENTS'),
                                      (duplicate,'PROPERTY_BATCH_ITEM_REJECTED:2:DUPLICATE_FIELD'),
                                      (private,'INVALID_MIXED_TRANSACTION_ARGUMENTS'),
                                      (bad_color,'INVALID_MIXED_TRANSACTION_ARGUMENTS')):
                        bad=await c.call_tool(PREVIEW,self.request|{'plan':plan})
                        self.assertTrue(bad.is_error,bad);self.assertIn(code,bad.model_dump_json())
            self.assertEqual(list(self.folder.iterdir()),[self.file])
            async with stdio_client(cli(self.root,'fixture',self.plan,self.rev)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    async def reject(new,code):
                        bad=await c.call_tool(APPLY,self.request|new)
                        self.assertTrue(bad.is_error,bad)
                        self.assertIn(code,bad.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,bad.model_dump_json())
                    await reject({'plan':self.plan|{'cuts':list(reversed(self.plan['cuts']))}},'MIXED_TRANSACTION_NOT_APPROVED')
                    await reject({'plan':self.plan|{'path':PRIVATE_PATH}},'INVALID_MIXED_TRANSACTION_ARGUMENTS')
                    altered=self.plan|{'properties':self.plan['properties'][:-1]+[self.plan['properties'][-1]|{'color_hex':'#0000ff'}]}
                    await reject({'plan':altered},'MIXED_TRANSACTION_NOT_APPROVED')
                    self.file.write_text(json.dumps(self.doc|{'name':'changed synthetic title'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.orig)
                    result=await c.call_tool(APPLY,self.request)
                    self.assertFalse(result.is_error,result)
                    for value in (PRIVATE_PATH,SECRET,str(self.root)):
                        self.assertNotIn(value,result.model_dump_json())
                    for key in ('cutPlan','propertyPlan','stepCount'):
                        self.assertEqual(result.structured_content[key],good.structured_content[key])
                    copied=result.structured_content
                    raw=json.loads(self.orig);raw['id']=copied['projectId']
                    raw['clips'][0].update(scale=.5,opacity=.55)
                    raw['clips'][1].update(start=42/30,duration=18/30,sourceIn=12/30)
                    del raw['clips'][2]
                    raw['clips'][2].update(textAlign='right',color='#00ff00')
                    dest=self.folder/(copied['projectId']+SUFFIX)
                    self.assertEqual(json.loads(dest.read_bytes()),raw)
                    self.assertEqual(copied['revision'],snapshot_revision(raw))
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(self.folder.iterdir(),[self.file,dest])
        asyncio.run(go())
        self.assertEqual(self.file.read_bytes(),self.orig)

    def test_valid_cut_cannot_publish_when_later_property_plan_fails(self):
        plan=self.plan|{'properties':self.plan['properties'][:-1]+[self.plan['properties'][-1]|{'color_hex':'#FFFFFF'}]}
        async def go():
            async with stdio_client(cli(self.root,'fixture',plan,self.rev)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    x=await c.call_tool(APPLY,self.request|{'plan':plan})
                    self.assertTrue(x.is_error,x)
                    self.assertIn('PROPERTY_BATCH_ITEM_REJECTED:4:TITLE_COLOR_NO_CHANGE',x.model_dump_json())
        asyncio.run(go())
        self.assertEqual(list(self.folder.iterdir()),[self.file])
        self.assertEqual(self.file.read_bytes(),self.orig)


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--browser-bridge':
        root,ident,plan=Path(sys.argv[2]),sys.argv[3],json.loads(sys.argv[4])
        p=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(preview_apply(root,ident,plan,snapshot_revision(p)))))
    else:unittest.main()
