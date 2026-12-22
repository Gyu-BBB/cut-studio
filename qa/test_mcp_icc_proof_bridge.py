"""Official local stdio SDK proof for protected native ICC workbench results."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys

from mcp_capability_report import FLAG, TOOL
from mcp_read_store import snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

MODE='--approve-still-icc-proof'
PROOF='get_approved_still_icc_proof'


async def run(root,pid,aid,failure=None):
    report=json.loads((root/'projects'/(pid+'.cutstudio.json')).read_bytes())
    rev=snapshot_revision(report)
    path=root/'media'/(aid+'.png')
    sha=hashlib.sha256(path.read_bytes()).hexdigest()
    args=dict(project_id=pid,expected_revision=rev)
    if not failure:
        async with stdio_client(parameters(root)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                default={t.name for t in (await c.list_tools()).tools}
                assert PROOF not in default
        async with stdio_client(parameters(root,FLAG)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                catalog=await c.call_tool(TOOL,{})
                assert not catalog.is_error,catalog
                row=next(x for x in catalog.structured_content['availableModes'] if x['startupFlag']==MODE)
                assert row['access']=='read_only' and row['requiresExactOperatorApproval'] and row['opensMedia']
                assert row['additionalTools']==[PROOF]
    async def query(h,code=None):
        async with stdio_client(parameters(root,MODE,pid,aid,rev,h)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=18) as c:
                await c.initialize()
                tools={t.name:t for t in (await c.list_tools()).tools}
                if not failure:assert set(tools)==default|{PROOF}
                hints=tools[PROOF].annotations
                assert hints.read_only_hint and not hints.open_world_hint and not hints.destructive_hint
                async def call(patch,error=None):
                    value=await c.call_tool(PROOF,args|patch)
                    wire=value.model_dump_json()
                    for critical in (str(root),aid,'unapproved-path',*[a['name'] for a in report['assets']]):
                        assert critical not in wire,wire[:256]
                    if error:
                        assert value.is_error and error in wire,value
                        return None
                    assert not value.is_error,value
                    assert not any(item.type=='image' for item in value.content)
                    return value.structured_content
                await call({'source_path':'unapproved-path'},'INVALID_ICC_PROOF_ARGUMENTS')
                await call({'asset_id':aid},'INVALID_ICC_PROOF_ARGUMENTS')
                await call({'expected_revision':rev[:-1]+('0' if rev[-1]!='0' else '1')},'ICC_PROOF_NOT_APPROVED')
                result=await call({},code)
                await call({},'APPROVAL_ALREADY_USED')
                return result
    if not failure:
        await query('0'*64 if sha!='0'*64 else '1'*64,'ICC_PROOF_DIGEST_MISMATCH')
    return await query(sha,failure)


if __name__=='__main__':
    print(json.dumps(asyncio.run(run(Path(sys.argv[1]),*sys.argv[2:]))))
