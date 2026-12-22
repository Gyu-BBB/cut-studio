"""Official SDK bridge for QA-02 staged stock XML → native metadata copy."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys

from mcp_capability_report import FLAG, TOOL
from mcp_read_store import snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

MODE='--approve-kdenlive-stock-stack-copy'
PREVIEW='preview_kdenlive_stock_stack'
APPLY='apply_approved_kdenlive_stock_stack_copy'


async def run(root,pid,token,failed=None):
    project=json.loads((root/'projects'/(pid+'.cutstudio.json')).read_bytes())
    revision=snapshot_revision(project)
    path=root/'mcp-media-import'/(token+'.xml')
    digest=hashlib.sha256(path.read_bytes()).hexdigest()
    req=dict(approval_id=token,project_id=pid,clip_id='clip',track_id='v',expected_revision=revision)
    if not failed:
        async with stdio_client(parameters(root)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                default={t.name for t in (await c.list_tools()).tools}
                assert not default&{PREVIEW,APPLY}
        async with stdio_client(parameters(root,FLAG)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                answer=await c.call_tool(TOOL,{})
                assert not answer.is_error,answer
                row=next(x for x in answer.structured_content['availableModes'] if x['startupFlag']==MODE)
                assert row['access']=='approved_copy_only' and row['requiresExactOperatorApproval'] and row['opensMedia']
                assert row['additionalTools']==[PREVIEW,APPLY]
    async def staged(sha,error=None):
        async with stdio_client(parameters(root,MODE,token,sha,pid,'clip','v',revision)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                tools={t.name:t for t in (await c.list_tools()).tools}
                if not failed:assert set(tools)==default|{PREVIEW,APPLY}
                assert tools[PREVIEW].annotations.read_only_hint and not tools[APPLY].annotations.read_only_hint
                assert not tools[APPLY].annotations.open_world_hint and not tools[APPLY].annotations.destructive_hint
                async def call(tool,patch=None,code=None):
                    answer=await c.call_tool(tool,req|(patch or {}))
                    wire=answer.model_dump_json()
                    for hidden in (token,str(root),digest,'unapproved-path','QA fixed flip and channel swap','avfilter.hflip',
                                   *[a['id'] for a in project['assets']]):
                        assert hidden not in wire,wire[:300]
                    if code:
                        assert answer.is_error and code in wire,answer
                        return None
                    assert not answer.is_error,answer
                    return answer.structured_content
                await call(APPLY,{'path':'unapproved-path'},'INVALID_KDENLIVE_STACK_ARGUMENTS')
                await call(APPLY,{'clip_id':'not-allowed'},'KDENLIVE_STACK_NOT_APPROVED')
                await call(APPLY,{'expected_revision':revision[:-1]+('0' if revision[-1]!='0' else '1')},'KDENLIVE_STACK_NOT_APPROVED')
                preview=await call(PREVIEW,code=error)
                if error:return None
                result=await call(APPLY)
                await call(APPLY,code='APPROVAL_ALREADY_USED')
                return {'preview':preview,'copy':result}
    if not failed:
        await staged('0'*64 if digest!='0'*64 else '1'*64,'KDENLIVE_STACK_DIGEST_MISMATCH')
    return await staged(digest,failed)


if __name__=='__main__':
    print(json.dumps(asyncio.run(run(Path(sys.argv[1]),*sys.argv[2:]))))
