import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest

from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client,project,write,PRIVATE_PATH
from mcp_shortcut_profile import inspect_shortcut_profile

TOOL='inspect_native_shortcut_profile'
FLAG='--enable-shortcut-profile'
BASE={'language':'ko','query':'분할','profile':'defaults','action':'split','proposed_key':'x','has_modifiers':False}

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
                for req in [BASE|{'profile':{'split':'x'}},BASE|{'profile':out[0]['projectedProfile']|{'unknown':PRIVATE_PATH}},
                            BASE|{'profile':out[0]['projectedProfile']|{'split':'j'}},BASE|{'action':'unknown'},
                            BASE|{'proposed_key':PRIVATE_PATH},BASE|{'has_modifiers':1},BASE|{'path':PRIVATE_PATH}]:
                    result=await client.call_tool(TOOL,req)
                    assert result.is_error,result
                    assert PRIVATE_PATH not in result.model_dump_json()
            return out

class ShortcutProfile(unittest.TestCase):
    def test_shared_native_logic(self):
        def call(**kw):return inspect_shortcut_profile(**(BASE|kw))
        base=call()
        self.assertEqual(base['rows'],[dict(action='split',display='D',editable=True,label='재생 위치에서 분할')])
        self.assertEqual(base['projectedProfile']['split'],'x')
        self.assertEqual(call(proposed_key='j')['conflict'],'reverse')
        self.assertEqual(call(proposed_key='Backspace')['reason'],'invalid')
        self.assertEqual(call(proposed_key='Escape')['reason'],'reserved')
        self.assertEqual(call(has_modifiers=True)['reason'],'invalid')
        self.assertEqual(call(action='save')['reason'],'fixed')
        self.assertEqual(call(profile=base['projectedProfile'],language='en',query='split')['rows'][0]['display'],'X')
        self.assertEqual(len(call(query='')['rows']),12)
        self.assertEqual(call(query='←')['rows'][0]['action'],'previous')
    def test_sdk(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);projects=root/'projects';projects.mkdir(mode=0o700)
            file=write(projects,'sentinel',project('sentinel'));before=file.read_bytes()
            async def run():
                async with stdio_client(parameters(root)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                        await c.initialize()
                        assert TOOL not in {x.name for x in (await c.list_tools()).tools}
                return await sdk(root,[BASE,BASE|{'proposed_key':'j'}],True)
            a,b=asyncio.run(run())
            self.assertEqual(a['reason'],'accepted');self.assertEqual(b['reason'],'conflict')
            self.assertFalse(a['readsLiveSettings']);self.assertFalse(a['executesCommands'])
            self.assertEqual(file.read_bytes(),before)
            self.assertEqual(list(root.iterdir()),[projects])
if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser':
        print(json.dumps(asyncio.run(sdk(Path(sys.argv[2]),json.load(sys.stdin))),ensure_ascii=False))
    else:unittest.main()
