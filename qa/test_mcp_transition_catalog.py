"""Pure enum and targeted official SDK proof for static transition discovery."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest

from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client
from transition_catalog import transition_catalog
from transitions import KINDS, normalize_transition, _MAX_DURATION

TOOL='list_native_transitions'
FLAG='--enable-transition-catalog'

async def sdk(root,negative=False):
    if negative:
        async with stdio_client(parameters(root)) as (recv,send):
            async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                await client.initialize()
                assert TOOL not in {tool.name for tool in (await client.list_tools()).tools}
    async with stdio_client(parameters(root,FLAG)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=8) as client:
            await client.initialize()
            tools={tool.name:tool for tool in (await client.list_tools()).tools}
            assert tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
            assert all(tool.annotations.read_only_hint for tool in tools.values())
            assert not tools[TOOL].input_schema['properties']
            result=await client.call_tool(TOOL,{})
            assert not result.is_error,result
            assert str(root) not in result.model_dump_json()
            if negative:
                denied=await client.call_tool(TOOL,{'project_id':'/private/sentinel'})
                assert denied.is_error and 'INVALID_TRANSITION_CATALOG_ARGUMENTS' in denied.model_dump_json()
                assert '/private/sentinel' not in denied.model_dump_json()
            return result.structured_content

class Catalog(unittest.TestCase):
    def test_model_matches_native_renderer(self):
        report=transition_catalog()
        transitions=[row for group in report['groups'] for row in group['transitions']]
        self.assertEqual({row['kind'] for row in transitions},KINDS)
        self.assertEqual(len(transitions),len(KINDS))
        for t in transitions:
            for seconds in (t['minSeconds'],t['maxSeconds']):
                data={'kind':t['kind'],'fromId':'e','duration':seconds}
                if t['requiresLandmarkOffset']:data.update(dx=.05,dy=0)
                self.assertIsNotNone(normalize_transition(data),data)
            self.assertEqual(t['supportsTransparentMov'],t['kind'].startswith('wipe'))
            self.assertEqual(t['supportsTransparentPngSequence'],t['kind'].startswith('wipe'))
        self.assertEqual([r['fps'] for r in report['timelineRates']],[24,25,30,50,60])
        for row in report['timelineRates']:
            self.assertEqual(row['maxOverlapFrames'],row['fps']*_MAX_DURATION)
        report['groups'].clear()
        self.assertTrue(transition_catalog()['groups'])

    def test_sdk_empty_root_exact_scope(self):
        with tempfile.TemporaryDirectory() as dir:
            root=Path(dir)
            projects=root/'projects';projects.mkdir(mode=0o700)
            self.assertEqual(asyncio.run(sdk(root,True)),transition_catalog())
            self.assertFalse(list(projects.iterdir()))

if __name__=='__main__':
    if len(sys.argv)==2:
        print(json.dumps(asyncio.run(sdk(Path(sys.argv[1]))),ensure_ascii=False))
    else:unittest.main()
