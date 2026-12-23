"""PLG-04: read-only fixed Invert0r capability through the official SDK."""
import asyncio
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import frei0r_capability as native
from cutstudio_mcp import Frei0rVideoCapability
from pydantic import TypeAdapter
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

FLAG='--enable-frei0r-video-capability'
TOOL='get_frei0r_video_capability'
ARGS={'effect_id':'frei0r-invert0r'}


async def sdk(root, with_opt_in=False, policy='0'):
    config=parameters(root, *((FLAG,) if with_opt_in else ()))
    config.env={'PYTHONDONTWRITEBYTECODE':'1','CUT_STUDIO_FREI0R_REQUIRE_SEATBELT':policy}
    async with stdio_client(config) as (r,w), ClientSession(r,w,read_timeout_seconds=8) as client:
        await client.initialize()
        tools={tool.name:tool for tool in (await client.list_tools()).tools}
        if not with_opt_in:
            assert TOOL not in tools
            return
        assert tools[TOOL].annotations.read_only_hint
        assert not tools[TOOL].annotations.open_world_hint
        for args in ({},ARGS|{'effect_id':'arbitrary'},ARGS|{'path':'no-leaks.dylib'}):
            result=await client.call_tool(TOOL,args)
            raw=result.model_dump_json()
            assert result.is_error and 'INVALID_FREI0R_CAPABILITY_ARGUMENTS' in raw,result
            assert 'no-leaks.dylib' not in raw and str(root) not in raw
        result=await client.call_tool(TOOL,ARGS)
        assert not result.is_error,result
        data=TypeAdapter(Frei0rVideoCapability).validate_python(result.structured_content)
        assert not any(data[k] for k in ('workerExecuted','sandboxEnforcementVerified','mediaInspected'))
        return data


class Frei0rCapabilityQA(unittest.TestCase):
    def test_preflight_policy_requires_legacy_prerequisites_to_be_ready(self):
        with tempfile.TemporaryDirectory() as temp, patch.object(native.frei0r_local,'INSTALL',Path(temp)):
            with (patch.object(native.frei0r_local,'checked',return_value=(b'do not execute',b'fake worker')),
                  patch.object(native.frei0r_seatbelt,'available',return_value=False),
                  patch.object(native.frei0r_local,'try_worker',side_effect=AssertionError('must not execute'))):
                for mode,word,ready in (('0','process-only',True),('1','legacy-required',False),('invalid','invalid',False)):
                    with patch.dict(os.environ,{'CUT_STUDIO_FREI0R_REQUIRE_SEATBELT':mode}):
                        result=native.report()
                    self.assertEqual((result['registration'],result['isolationPolicy'],result['preflightReady']),
                                     ('verified',word,ready))
        with tempfile.TemporaryDirectory() as temp, patch.object(native.frei0r_local,'INSTALL',Path(temp)/'no-registration'):
            with patch.object(native.frei0r_local,'checked',side_effect=AssertionError('must not read binary')):
                self.assertEqual(native.report()['registration'],'missing')

    def test_official_opt_in_and_invalid_policy_fail_closed(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);(root/'projects').mkdir()
            asyncio.run(sdk(root))
            out=asyncio.run(sdk(root,True,'unexpected'))
            self.assertEqual(out['isolationPolicy'],'invalid');self.assertFalse(out['preflightReady'])
            self.assertEqual(out['frameRates'],[24,25,30,50,60])
            self.assertEqual(list(root.iterdir()),[root/'projects'])


if __name__=='__main__':
    if len(sys.argv)==3:
        import json
        print(json.dumps(asyncio.run(sdk(Path(sys.argv[1]),True,sys.argv[2]))))
    else:
        unittest.main()
