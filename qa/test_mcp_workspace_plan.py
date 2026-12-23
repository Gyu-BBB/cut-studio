"""Actual opt-in SDK calls for native workspace plans."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest
from test_mcp_readonly import ClientSession, stdio_client, project, write, PRIVATE_PATH
from test_mcp_approved_copy import parameters
from mcp_workspace_plan import workspace_plan

TOOL='plan_native_workspace'
FLAG='--enable-workspace-plan'
BASE={'preset':'color','custom':None,'viewport_width':1480,'viewport_height':920,
      'deck_width':1479,'workspace_height':810}
CUSTOM={'flipped':True,'media':3000,'properties':500,'timeline':3000}


async def sdk(root, requests, negatives=False):
    async with stdio_client(parameters(root,FLAG)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=8) as client:
            await client.initialize()
            mode={t.name:t for t in (await client.list_tools()).tools}
            assert TOOL in mode and mode[TOOL].annotations.read_only_hint
            assert not mode[TOOL].annotations.open_world_hint
            out=[]
            for a in requests:
                result=await client.call_tool(TOOL,a)
                assert not result.is_error,result
                out.append(result.structured_content)
            if negatives:
                for req in (BASE|{'custom':CUSTOM}, BASE|{'preset':'custom'},
                    BASE|{'preset':'custom','custom':CUSTOM|{'media':-1}},
                    BASE|{'preset':'custom','custom':CUSTOM|{'path':PRIVATE_PATH}},
                    BASE|{'viewport_width':True}, BASE|{'deck_width':9000},
                    BASE|{'preset':'unknown'},BASE|{'path':PRIVATE_PATH}):
                    result=await client.call_tool(TOOL,req)
                    assert result.is_error,result
                    assert PRIVATE_PATH not in result.model_dump_json()
            return out


class WorkspacePlanTests(unittest.TestCase):
    def test_native_math(self):
        color=workspace_plan(**BASE)
        self.assertEqual(color['columnOverrides'],{'media':165,'properties':420,'center':345})
        self.assertEqual(color['rowOverrides'],{'timeline':230,'upperMinimum':290})
        edit=workspace_plan(**(BASE|{'preset':'edit'}))
        self.assertIsNone(edit['columnOverrides'])
        self.assertIsNone(edit['rowOverrides'])
        narrow=workspace_plan(**(BASE|{'viewport_width':390,'deck_width':390}))
        self.assertFalse(narrow['columns'])
        self.assertFalse(narrow['flipped'])
        self.assertIsNone(narrow['rowOverrides'])
        custom=workspace_plan(**(BASE|{'preset':'custom','custom':CUSTOM}))
        self.assertEqual(custom['columnOverrides']['media'],620)
        self.assertLess(custom['rowOverrides']['timeline'],CUSTOM['timeline'])

    def test_sdk(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);projects=root/'projects';projects.mkdir(mode=0o700)
            src=write(projects,'sentinel',project('sentinel'));before=src.read_bytes()
            out=asyncio.run(sdk(root,[BASE,BASE|{'preset':'custom','custom':CUSTOM}],True))
            self.assertEqual(out,[workspace_plan(**BASE),workspace_plan(**(BASE|{'preset':'custom','custom':CUSTOM}))])
            self.assertFalse(out[0]['changesEditorState'])
            self.assertEqual(src.read_bytes(),before)
            self.assertEqual(list(root.iterdir()),[projects])


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser':
        print(json.dumps(asyncio.run(sdk(Path(sys.argv[2]),json.load(sys.stdin)))))
    else:unittest.main()
