import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client,PRIVATE_PATH
from mcp_shortcut_route import preview_native_shortcut_route
TOOL='preview_native_shortcut_route'
EVENT={'key':'d','metaKey':False,'ctrlKey':False,'altKey':False,'shiftKey':False,'isComposing':False,'repeat':False,'defaultPrevented':False,'keyCode':0}
CONTEXT={'textEntry':False,'dialogOpen':False,'nativeSpace':False,'nativeArrows':False,'selected':True}
def request(key='d',context=None,**kw):return {'event':EVENT|{'key':key}|kw,'context':CONTEXT|(context or {})}
async def sdk(root,requests,negative=False):
    async with stdio_client(parameters(root,'--enable-shortcut-route')) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=8) as client:
            await client.initialize()
            tools={t.name:t for t in (await client.list_tools()).tools}
            assert tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
            reports=[]
            for req in requests:
                r=await client.call_tool(TOOL,req)
                assert not r.is_error,r
                reports.append(r.structured_content)
            if negative:
                for req in (request(PRIVATE_PATH),request('d',{'livePath':PRIVATE_PATH}),request('d',repeat=1),request('d',keyCode=True),request('d',keyCode=42)):
                    r=await client.call_tool(TOOL,req)
                    assert r.is_error and PRIVATE_PATH not in r.model_dump_json(),r
            return reports
class ShortcutRouteQA(unittest.TestCase):
    def test_default_routing(self):
        for req,action,invoke in [
          (request(),'split',True),(request(repeat=True),'split',False),
          (request('ArrowRight',repeat=True),'next',True),(request('Delete',{'selected':False}),None,False),
          (request('Space',{'nativeSpace':True}),None,False),(request('ArrowLeft',{'nativeArrows':True}),None,False),
          (request('z',metaKey=True),'undo',True),(request('z',ctrlKey=True,shiftKey=True),'redo',True),
          (request('d',{'textEntry':True}),None,False),(request('d',{'dialogOpen':True}),None,False),
          (request('d',isComposing=True),None,False),(request('d',keyCode=229),None,False),
          (request('d',defaultPrevented=True),None,False),(request('d',metaKey=True,ctrlKey=True),None,False)
        ]:
            r=preview_native_shortcut_route(**req)
            self.assertEqual((r['action'],r['invoke'],r['preventDefault']),(action,invoke,action is not None))
    def test_sdk_opt_in_and_strict(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'projects').mkdir(mode=0o700)
            async def run():
                async with stdio_client(parameters(root)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                        await client.initialize()
                        assert TOOL not in {t.name for t in (await client.list_tools()).tools}
                return await sdk(root,[request(),request('ArrowRight',repeat=True)],True)
            for r in asyncio.run(run()):
                self.assertFalse(r['readsLiveSettings']);self.assertFalse(r['executesCommands'])
            self.assertEqual(list(root.iterdir()),[root/'projects'])
if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser':print(json.dumps(asyncio.run(sdk(Path(sys.argv[2]),json.load(sys.stdin)))))
    else:unittest.main()
