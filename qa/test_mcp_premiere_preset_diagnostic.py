"""PST-03 official local MCP SDK proof using owned synthetic preset only."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client,PRIVATE_PATH
from mcp_approved_premiere_preset import _inspect
from mcp_read_store import ReadFault

FLAG='--approve-premiere-preset-diagnostic'
TOOL='get_approved_premiere_preset_diagnostic'
TOKEN='e'*32
BASE=(Path(__file__).resolve().parent/'premiere_preset_diagnostic_synthetic.prfpset').read_bytes()
VALID=[BASE,BASE.replace(b'AE.ADBE Motion',b'Unknown PRIVATE-SYNTHETIC-FX'),
       BASE.replace(b'VideoFilterComponent',b'AudioFilterComponent'),
       BASE.replace(b'Version="9" ObjectID="7"',b'Version="8" ObjectID="7"')]
BAD=[BASE.replace(b'<PremiereData',b'<!DOCTYPE PremiereData><PremiereData'),
     BASE.replace(b'ObjectRef="7"',b'ObjectRef="99"'),BASE.replace(b'<Unused ObjectID="8">',b'<Unused xmlns="" ObjectID="8">'),
     BASE[:-7],b'x'*16385]


def seed(root,raw):
    for folder in ('projects','mcp-media-import'):(root/folder).mkdir(mode=0o700,exist_ok=True)
    f=root/'mcp-media-import'/(TOKEN+'.prfpset');f.write_bytes(raw);f.chmod(0o600)
    return f


async def get_reports(root,negatives=False):
    result=[]
    for known,raw in [(True,x) for x in VALID]+([(False,x) for x in BAD] if negatives else []):
        f=seed(root,raw)
        async with stdio_client(parameters(root,FLAG,TOKEN,hashlib.sha256(raw).hexdigest())) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=10) as c:
                await c.initialize()
                tools={t.name:t for t in (await c.list_tools()).tools}
                assert tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
                if negatives and known:
                    for args in ({'approval_id':'a'*32},{'approval_id':TOKEN,'path':PRIVATE_PATH}):
                        bad=await c.call_tool(TOOL,args)
                        assert bad.is_error and PRIVATE_PATH not in bad.model_dump_json()
                    f.write_bytes(raw+b' ')
                    bad=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    assert bad.is_error and 'PREMIERE_PRESET_DIGEST_MISMATCH' in bad.model_dump_json()
                    f.write_bytes(raw)
                reply=await c.call_tool(TOOL,{'approval_id':TOKEN})
                assert reply.is_error!=known,reply
                if known:
                    data=reply.structured_content
                    assert data['rawUnitsUnverified'] and not data['applied']
                    for value in ('AE.ADBE Motion','PRIVATE_OPAQUE','IGNORED_LABEL','PRIVATE-SYNTHETIC-FX','Synthetic clip effect','Rotation',str(root)):
                        assert value not in reply.model_dump_json()
                    result.append(data)
        assert f.read_bytes()==raw
    return result


class PremierePresetDiagnosticQA(unittest.TestCase):
    def test_native_parser_shared_counts(self):
        reports=[_inspect(raw) for raw in VALID]
        self.assertEqual(reports[0]['knownMotionCount'],1)
        self.assertEqual(reports[0]['animatedParameterCount'],1)
        self.assertEqual(reports[0]['opaqueEffectCount'],1)
        self.assertEqual(reports[1]['otherVideoEffectCount'],1)
        self.assertEqual(reports[2]['unsupportedEffectCount'],1)
        self.assertEqual(reports[3]['unsupportedParameterCount'],1)
        for raw in BAD[:-1]:
            with self.assertRaises(ReadFault):_inspect(raw)

    def test_actual_approved_sdk(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'projects').mkdir(mode=0o700)
            async def run():
                async with stdio_client(parameters(root)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=8) as c:
                        await c.initialize();assert TOOL not in {x.name for x in (await c.list_tools()).tools}
                return await get_reports(root,True)
            self.assertEqual(asyncio.run(run()),[_inspect(raw) for raw in VALID])
            self.assertEqual({x.name for x in root.iterdir()},{'projects','mcp-media-import'})


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser':
        print(json.dumps(asyncio.run(get_reports(Path(sys.argv[2])))))
    else:unittest.main()
