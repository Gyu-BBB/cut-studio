"""Native migration summary of exact staged asset-free legacy titles."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

from mcp_approved_project_migration import inspect
from mcp_read_store import ReadFault
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client,PRIVATE_PATH

TOOL='get_approved_project_migration_summary'
FLAG='--approve-project-migration-summary'
TOKEN='d'*32
BASE=json.loads((Path(__file__).resolve().parent/'legacy_title_migration_fixture.json').read_text())
VALID=[BASE,BASE|{'clips':[BASE['clips'][0]|{'opacity':2}]},BASE|{'version':99}]
BAD=[BASE|{'assets':[{'id':'private-media'}]},BASE|{'clips':[BASE['clips'][0]|{'lutId':'private-lut'}]},
     BASE|{'clips':[BASE['clips'][0]|{'fontFamily':PRIVATE_PATH}]}]


def seed(root,raw):
    for folder in ('projects','mcp-media-import'):(root/folder).mkdir(mode=0o700,exist_ok=True)
    f=root/'mcp-media-import'/(TOKEN+'.cutstudio.json');f.write_bytes(raw);f.chmod(0o600)
    return f


async def get_reports(root,negatives=False):
    out=[]
    for accepted,fixture in [(True,x) for x in VALID]+([(False,x) for x in BAD] if negatives else []):
        raw=json.dumps(fixture).encode();f=seed(root,raw)
        async with stdio_client(parameters(root,FLAG,TOKEN,hashlib.sha256(raw).hexdigest())) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=10) as c:
                await c.initialize()
                tools={t.name:t for t in (await c.list_tools()).tools}
                assert tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
                if negatives and accepted:
                    for args in ({'approval_id':'a'*32},{'approval_id':TOKEN,'path':PRIVATE_PATH}):
                        bad=await c.call_tool(TOOL,args)
                        assert bad.is_error and PRIVATE_PATH not in bad.model_dump_json()
                    f.write_bytes(raw+b' ')
                    bad=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    assert bad.is_error and 'PROJECT_MIGRATION_DIGEST_MISMATCH' in bad.model_dump_json()
                    f.write_bytes(raw)
                reply=await c.call_tool(TOOL,{'approval_id':TOKEN})
                assert reply.is_error!=accepted,reply
                if accepted:
                    for value in ('Legacy edit','legacy-fixture-02','Legacy 0.2 Fixture','opacity','private-media',PRIVATE_PATH,str(root)):
                        assert value not in reply.model_dump_json()
                    out.append(reply.structured_content)
        assert f.read_bytes()==raw
    return out


class ProjectMigrationSummaryQA(unittest.TestCase):
    def test_native_review_scope_and_counts(self):
        with patch('server.read_asset',side_effect=AssertionError('No registry lookup')):
            good,changed,future=[inspect(json.dumps(x).encode()) for x in VALID]
            self.assertTrue(good['canCopy'])
            self.assertEqual(good['addedDefaults'],['markers','exportRange'])
            self.assertFalse(changed['canCopy'])
            self.assertEqual(changed['counts']['changedFields'],1)
            self.assertFalse(future['canCopy'])
            self.assertEqual(future['sourceFormat'],99)
            self.assertEqual(future['authoredComparison'],'not-run')
            for fixture in BAD:
                with self.assertRaises(ReadFault):inspect(json.dumps(fixture).encode())

    def test_actual_staged_sdk(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'projects').mkdir(mode=0o700)
            async def run():
                async with stdio_client(parameters(root)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=10) as c:
                        await c.initialize();assert TOOL not in {x.name for x in (await c.list_tools()).tools}
                return await get_reports(root,True)
            self.assertEqual(asyncio.run(run()),[inspect(json.dumps(x).encode()) for x in VALID])
            self.assertEqual({x.name for x in root.iterdir()},{'projects','mcp-media-import'})
            self.assertEqual(list((root/'projects').iterdir()),[])


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser':
        print(json.dumps(asyncio.run(get_reports(Path(sys.argv[2])))))
    else:unittest.main()
