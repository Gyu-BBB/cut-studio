import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client,project,write,PRIVATE_PATH
from mcp_workspace_panel import inspect_workspace_resize

FLAG='--enable-workspace-resize'
TOOL='inspect_native_workspace_resize'
BASE=dict(viewport_width=1480,viewport_height=920,deck_width=1460,workspace_height=840,preset='color',panel='media',delta=-100)
async def sdk(root,requests,negative=False):
    async with stdio_client(parameters(root,FLAG)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=8) as client:
            await client.initialize()
            tools={t.name:t for t in (await client.list_tools()).tools}
            assert TOOL in tools and tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
            out=[]
            for req in requests:
                result=await client.call_tool(TOOL,req)
                assert not result.is_error,result
                out.append(result.structured_content)
            if negative:
                for req in [BASE|{'delta':True},BASE|{'deck_width':1481},BASE|{'workspace_height':921},BASE|{'delta':4097},
                            BASE|{'preset':'edit'},BASE|{'panel':'unknown'},BASE|{'path':PRIVATE_PATH}]:
                    result=await client.call_tool(TOOL,req)
                    assert result.is_error,result
                    assert PRIVATE_PATH not in result.model_dump_json()
            return out
class WorkspacePanel(unittest.TestCase):
    def test_native_geometry(self):
        def call(**kw):return inspect_workspace_resize(**(BASE|kw))
        self.assertEqual(call()['after']['media']['value'],265)
        self.assertEqual(call(delta=500)['after']['media']['value'],160)
        self.assertEqual(call(delta=-1000)['after']['media']['value'],620)
        self.assertEqual(call(panel='properties',delta=50)['after']['properties']['value'],470)
        self.assertEqual(call(preset='audio',panel='timeline',delta=-1000)['after']['timeline']['value'],549)
        self.assertEqual(call(viewport_width=390,deck_width=380)['after'],dict(media=None,properties=None,timeline=None))
        self.assertEqual(call(viewport_height=540,workspace_height=480)['after']['timeline'],None)
    def test_sdk(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);projects=root/'projects';projects.mkdir(mode=0o700)
            file=write(projects,'sentinel',project('sentinel'));before=file.read_bytes()
            async def run():
                async with stdio_client(parameters(root)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                        await c.initialize()
                        assert TOOL not in {x.name for x in (await c.list_tools()).tools}
                return await sdk(root,[BASE,BASE|{'preset':'audio','panel':'timeline'}],True)
            a,b=asyncio.run(run())
            self.assertEqual(a['after']['media']['value'],265)
            self.assertFalse(a['readsLiveSettings']);self.assertFalse(a['writesSettings'])
            self.assertEqual(b['direction'],-1)
            self.assertEqual(file.read_bytes(),before)
            self.assertEqual(list(root.iterdir()),[projects])
if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser':
        print(json.dumps(asyncio.run(sdk(Path(sys.argv[2]),json.load(sys.stdin)))))
    else:unittest.main()
