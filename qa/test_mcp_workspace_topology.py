import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client,project,write,PRIVATE_PATH
from mcp_workspace_topology import inspect_workspace_topology
FLAG='--enable-workspace-topology'
TOOL='inspect_native_workspace_topology'
BASE=dict(preset='color',custom=None,viewport_width=1480,viewport_height=920,deck_width=1480,workspace_height=840,language='ko')
async def sdk(root,requests,negative=False):
    if negative:
        async with stdio_client(parameters(root)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=8) as c:
                await c.initialize();assert TOOL not in {t.name for t in (await c.list_tools()).tools}
    async with stdio_client(parameters(root,FLAG)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=8) as c:
            await c.initialize();tools={t.name:t for t in (await c.list_tools()).tools}
            assert tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
            out=[]
            for req in requests:
                x=await c.call_tool(TOOL,req);assert not x.is_error,(req,x);out.append(x.structured_content)
            if negative:
                for req in [BASE|{'viewport_width':True},BASE|{'deck_width':8193},BASE|{'language':'fr'},BASE|{'preset':'custom'},
                            BASE|{'path':PRIVATE_PATH},BASE|{'custom':{'flipped':False,'media':None,'properties':None,'timeline':None}}]:
                    x=await c.call_tool(TOOL,req);assert x.is_error,x;assert PRIVATE_PATH not in x.model_dump_json()
            return out
class WorkspaceTopology(unittest.TestCase):
    def test_actual_layout_rules(self):
        self.assertEqual(inspect_workspace_topology(**BASE)['visualRows'],[['properties','monitor','media'],['timeline']])
        self.assertEqual(inspect_workspace_topology(**(BASE|{'preset':'edit'}))['visualRows'],[['media','monitor','properties'],['timeline']])
        narrow=inspect_workspace_topology(**(BASE|{'viewport_width':390,'deck_width':390,'language':'en'}))
        self.assertEqual(narrow['visualRows'],[['monitor'],['media','properties'],['timeline']])
        self.assertTrue(all(p['rendered'] and not p['resizeSeparatorVisible'] for p in narrow['panels']))
        self.assertEqual(narrow['panels'][1]['label'],'Program Monitor')
        self.assertEqual(inspect_workspace_topology(**(BASE|{'viewport_width':800,'deck_width':800}))['visualRows'],[['media','monitor','properties'],['timeline']])
    def test_offline_source_closure(self):
        import offline_source_package as p
        required=p.required_sources("v2",{"mcp_workspace_topology.py"})
        self.assertTrue({"static/styles.css","static/index.html","native/workspace-plan.cjs","native/locale-catalog.cjs"}<=required)
    def test_sdk(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);projects=root/'projects';projects.mkdir(mode=0o700)
            f=write(projects,'sentinel',project('sentinel'));before=f.read_bytes()
            r=asyncio.run(sdk(root,[BASE],True))[0]
            self.assertFalse(r['readsLiveEditor']);self.assertFalse(r['changesEditorState'])
            self.assertEqual(r['domOrder'],['media','monitor','properties','timeline'])
            self.assertEqual(f.read_bytes(),before);self.assertEqual(list(root.iterdir()),[projects])
if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser':
        print(json.dumps(asyncio.run(sdk(Path(sys.argv[2]),json.load(sys.stdin))),ensure_ascii=False))
    else:unittest.main()
