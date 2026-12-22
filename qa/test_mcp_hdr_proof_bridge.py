"""Official local MCP SDK proof bridge for the retained HDR10 synthetic pair."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys

from mcp_capability_report import FLAG, TOOL
from mcp_read_store import snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

MODE='--approve-native-hdr-proof'
PROOF='get_approved_native_hdr_proof'


async def run(root,pid,aid,failure=None):
    project=json.loads((root/'projects'/(pid+'.cutstudio.json')).read_bytes())
    revision=snapshot_revision(project)
    original=root/'hdr10-originals'/(aid+'.mp4')
    editing=root/'media'/(aid+'.mp4')
    first=hashlib.sha256(original.read_bytes()).hexdigest()
    second=hashlib.sha256(editing.read_bytes()).hexdigest()
    req=dict(project_id=pid,expected_revision=revision)
    if not failure:
        async with stdio_client(parameters(root)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                defaults={x.name for x in (await c.list_tools()).tools}
                assert PROOF not in defaults
        async with stdio_client(parameters(root,FLAG)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=15) as c:
                await c.initialize()
                response=await c.call_tool(TOOL,{})
                assert not response.is_error,response
                row=next(x for x in response.structured_content['availableModes'] if x['startupFlag']==MODE)
                assert row['access']=='read_only' and row['requiresExactOperatorApproval'] and row['opensMedia']
                assert row['additionalTools']==[PROOF]
    async def prove(digest,error=None):
        async with stdio_client(parameters(root,MODE,pid,aid,revision,first,digest)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=25) as c:
                await c.initialize()
                tools={x.name:x for x in (await c.list_tools()).tools}
                if not failure:assert set(tools)==defaults|{PROOF}
                attrs=tools[PROOF].annotations
                assert attrs.read_only_hint and not attrs.destructive_hint and not attrs.open_world_hint
                async def call(patch,code=None):
                    reply=await c.call_tool(PROOF,req|patch)
                    wire=reply.model_dump_json()
                    for element in (aid,first,second,str(root),'unapproved-file',*[v['name'] for v in project['assets']]):
                        assert element not in wire,wire[:240]
                    if code:
                        assert reply.is_error and code in wire,reply
                        return None
                    assert not reply.is_error,reply
                    assert not any(x.type=='image' for x in reply.content)
                    return reply.structured_content
                await call({'asset_id':aid},'INVALID_HDR_PROOF_ARGUMENTS')
                await call({'source_path':'unapproved-file'},'INVALID_HDR_PROOF_ARGUMENTS')
                await call({'expected_revision':revision[:-1]+('0' if revision[-1]!='0' else '1')},'HDR_PROOF_NOT_APPROVED')
                result=await call({},error)
                await call({},'APPROVAL_ALREADY_USED')
                return result
    if not failure:
        await prove('0'*64 if second!='0'*64 else '1'*64,'HDR_PROOF_DIGEST_MISMATCH')
    return await prove(second,failure)


if __name__=='__main__':
    print(json.dumps(asyncio.run(run(Path(sys.argv[1]),*sys.argv[2:]))))
