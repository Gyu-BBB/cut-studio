"""Official MCP SDK offline AAF relink checks against ordinary synthetic native sources."""
import asyncio
import hashlib
import json
import os
from pathlib import Path
import sys

from mcp_read_store import SUFFIX
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='import_approved_aaf_offline'
TOKEN='e'*32


async def qa(root,pid,vid,aid):
    media=root/'media'; projects=root/'projects'
    staged=root/'mcp-media-import'/(TOKEN+'.aaf')
    aaf=staged.read_bytes(); v=media/(vid+'.mp4'); a=media/(aid+'.wav')
    items=[projects/(pid+SUFFIX),staged,v,a,v.with_suffix('.json'),a.with_suffix('.json')]
    preserved={p:p.read_bytes() for p in items}
    before=set(projects.iterdir())
    disk_media=set(media.iterdir())
    args={'approval_id':TOKEN}
    def digest(b):
        return hashlib.sha256(b).hexdigest()
    def session(*flags):
        config=parameters(root,*flags)
        config.env['CUT_STUDIO_AAF_PYTHON']=os.environ['CUT_STUDIO_AAF_PYTHON']
        return stdio_client(config)
    async with session() as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            assert TOOL not in {x.name for x in (await c.list_tools()).tools}
    def approved(input_hash=digest(aaf),audio_hash=digest(preserved[a])):
        return session('--approve-aaf-offline-import',TOKEN,input_hash,vid,digest(preserved[v]),aid,audio_hash)
    for mode,code in ((approved('1'*64),'AAF_IMPORT_DOCUMENT_DIGEST_MISMATCH'),
                      (approved(audio_hash='2'*64),'AAF_IMPORT_SOURCE_DIGEST_MISMATCH')):
        async with mode as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=22) as c:
                await c.initialize()
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and code in fail.model_dump_json(),fail
    async with approved() as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=22) as c:
            await c.initialize()
            for bad,code in ((args|{'path':'do-not-echo'},'INVALID_AAF_IMPORT_ARGUMENTS'),
                              ({'approval_id':'a'*32},'AAF_IMPORT_NOT_APPROVED')):
                fail=await c.call_tool(TOOL,bad)
                assert fail.is_error and code in fail.model_dump_json() and 'do-not-echo' not in fail.model_dump_json(),fail
            stash=v.with_suffix('.backup')
            v.rename(stash)
            try:
                v.symlink_to(stash.name)
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and 'AAF_IMPORT_INPUT_UNAVAILABLE' in fail.model_dump_json(),fail
            finally:
                v.unlink();stash.rename(v)
            assert set(projects.iterdir())==before and set(media.iterdir())==disk_media
            result=await c.call_tool(TOOL,args)
            assert not result.is_error,result
            receipt=result.structured_content
            assert set(receipt)=={'ok','kind','projectId','revision','pictureCuts','audioCuts','fps'}
            assert (receipt['pictureCuts'],receipt['audioCuts'],receipt['fps'])==(1,1,25)
            assert str(root) not in result.model_dump_json() and digest(aaf) not in result.model_dump_json()
            fail=await c.call_tool(TOOL,args)
            assert fail.is_error and 'APPROVAL_ALREADY_USED' in fail.model_dump_json(),fail
    new=projects/(receipt['projectId']+SUFFIX)
    assert set(projects.iterdir())==before|{new}
    assert new.stat().st_mode&0o777==0o600
    assert set(media.iterdir())==disk_media and all(p.read_bytes()==b for p,b in preserved.items())
    print(json.dumps(receipt))


if __name__=='__main__':
    asyncio.run(qa(Path(sys.argv[1]),*sys.argv[2:]))
