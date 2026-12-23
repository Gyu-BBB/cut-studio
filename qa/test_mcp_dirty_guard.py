import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client,PRIVATE_PATH
from mcp_dirty_guard import preview_dirty_guard
TOOL='preview_native_dirty_guard'
async def sdk(root,events,negative=False):
    async with stdio_client(parameters(root,'--enable-dirty-guard')) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=8) as client:
            await client.initialize()
            tools={t.name:t for t in (await client.list_tools()).tools}
            assert tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
            r=await client.call_tool(TOOL,{'events':events})
            assert not r.is_error,r
            if negative:
                for args in ({'events':[]},{'events':['edit']*33},{'events':[PRIVATE_PATH]},
                             {'events':['edit'],'project':PRIVATE_PATH},{'events':'edit'}):
                    bad=await client.call_tool(TOOL,args)
                    assert bad.is_error and PRIVATE_PATH not in bad.model_dump_json(),bad
            return r.structured_content
class DirtyGuardQA(unittest.TestCase):
    def test_event_latch_and_warning(self):
        events=['reload_requested','edit','undo_applied','change_cancelled','save_stale','save_failed',
                'change_confirmed','open_success','redo_applied','reload_requested','save_current_success','reload_requested','new_project_created']
        r=preview_dirty_guard(events)
        self.assertEqual([(s['dirty'],s['warning'],s['mayProceed']) for s in r['steps']],[
            (False,False,True),(True,False,None),(True,False,None),(True,True,False),(True,False,None),
            (True,False,None),(True,True,True),(False,False,None),(True,False,None),(True,True,None),
            (False,False,None),(False,False,True),(True,False,None)])
    def test_real_sdk_opt_in_and_scope(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'projects').mkdir(mode=0o700)
            async def run():
                async with stdio_client(parameters(root)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                        await client.initialize()
                        assert TOOL not in {t.name for t in (await client.list_tools()).tools}
                return await sdk(root,['edit','undo_applied','change_cancelled','save_current_success'],True)
            report=asyncio.run(run())
            self.assertFalse(report['readsLiveState']);self.assertFalse(report['changesProjects'])
            self.assertEqual(list(root.iterdir()),[root/'projects'])
if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser':print(json.dumps(asyncio.run(sdk(Path(sys.argv[2]),json.load(sys.stdin)))))
    else:unittest.main()
