"""UI-09 native static search on the actual opt-in local MCP SDK."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest

from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client, project, write, SECRET, PRIVATE_PATH
from mcp_command_catalog import search_native_commands

TOOL='search_native_commands'
FLAG='--enable-command-catalog'
BASE={'language':'ko','query':'','available_controls':['project-save','project-open','split-clip'],
      'include_effects':True}


async def sdk(root, requests, negatives=False):
    async with stdio_client(parameters(root,FLAG)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=8) as client:
            await client.initialize()
            tools={t.name:t for t in (await client.list_tools()).tools}
            assert TOOL in tools and all(t.annotations.read_only_hint for t in tools.values())
            assert not tools[TOOL].annotations.open_world_hint
            output=[]
            for req in requests:
                result=await client.call_tool(TOOL,req)
                assert not result.is_error,result
                output.append(result.structured_content)
                assert SECRET not in result.model_dump_json() and PRIVATE_PATH not in result.model_dump_json()
            if negatives:
                for req in (BASE|{'query':{'path':PRIVATE_PATH}},BASE|{'query':'x'*97},
                    BASE|{'available_controls':['project-save','project-save']},
                    BASE|{'available_controls':['not-a-control']},
                    BASE|{'include_effects':1},BASE|{'language':'jp'},BASE|{'caller_path':PRIVATE_PATH}):
                    result=await client.call_tool(TOOL,req)
                    assert result.is_error,result
                    assert PRIVATE_PATH not in result.model_dump_json()
            return output


class CommandCatalog(unittest.TestCase):
    def test_shared_query_aliases_and_declared_scope(self):
        query=lambda **kw: search_native_commands(**(BASE|kw))['results']
        self.assertEqual(query(query='ＢＬＯＯＭ'),[{'id':'effect:highlightGlow','label':'효과 적용: 하이라이트 글로우'}])
        self.assertEqual(query(query='블룸',language='en'),[{'id':'effect:highlightGlow','label':'Apply effect: Highlight glow'}])
        self.assertEqual(query(query='save project'),[{'id':'control:project-save','label':'프로젝트 저장'}])
        self.assertEqual(query(query='save project',available_controls=[]),[])
        self.assertEqual(query(query='bloom',include_effects=False),[])
        self.assertEqual(query(query=SECRET),[])

    def test_actual_opt_in_sdk_read_only(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);projects=root/'projects';projects.mkdir(mode=0o700)
            source=write(projects,'sentinel',project('sentinel'));before=source.read_bytes()
            async def run():
                async with stdio_client(parameters(root)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                        await client.initialize()
                        assert TOOL not in {x.name for x in (await client.list_tools()).tools}
                return await sdk(root,[BASE,BASE|{'query':'bloom','language':'en'},BASE|{'query':SECRET}],True)
            reports=asyncio.run(run())
            for report in reports:
                self.assertFalse(report['includesProjectMedia'])
                self.assertFalse(report['executesCommands'])
                self.assertTrue(report['declaredAvailabilityOnly'])
            self.assertEqual(reports[-1]['results'],[])
            self.assertEqual(source.read_bytes(),before)
            self.assertEqual(list(root.iterdir()),[projects])


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser':
        # Browser supplies synthetic control availability and queries only.
        print(json.dumps(asyncio.run(sdk(Path(sys.argv[2]),json.load(sys.stdin))),ensure_ascii=False))
    else:unittest.main()
