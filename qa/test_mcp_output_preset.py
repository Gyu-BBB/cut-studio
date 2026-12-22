"""Official SDK exact preset, source and revision pinning."""
import asyncio
import hashlib
import json
from pathlib import Path
import sys

from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='render_approved_output_preset'
TOKEN='9'*32


async def qa(root,pid,aid):
    dest=root/'mcp-render-output';media=root/'media'
    preset=root/'mcp-media-import'/(TOKEN+'.json'); proj=root/'projects'/(pid+SUFFIX)
    source=media/(aid+'.mp4'); meta=source.with_suffix('.json')
    old={p:p.read_bytes() for p in (preset,proj,source,meta)}
    revision=snapshot_revision(json.loads(old[proj]))
    def sha(data):
        return hashlib.sha256(data).hexdigest()
    preset_hash,source_hash=sha(old[preset]),sha(old[source])
    args={'approval_id':TOKEN}
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            assert TOOL not in {t.name for t in (await c.list_tools()).tools}
    def approved(config=preset_hash,orig=source_hash,rev=revision):
        return stdio_client(parameters(root,'--approve-native-output-preset',TOKEN,pid,aid,rev,config,orig))
    for mode,code in ((approved('1'*64),'OUTPUT_PRESET_DIGEST_MISMATCH'),
                      (approved(orig='2'*64),'OUTPUT_PRESET_SOURCE_DIGEST_MISMATCH'),
                      (approved(rev='sha256:'+'3'*64),'REVISION_MISMATCH')):
        async with mode as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=20) as c:
                await c.initialize()
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and code in fail.model_dump_json(),fail
    rejected=json.loads(old[preset]); rejected['settings']['outputSize']='720x1280'
    raw=json.dumps(rejected).encode()
    preset.write_bytes(raw)
    try:
        async with approved(sha(raw)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=20) as c:
                await c.initialize()
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and 'OUTPUT_PRESET_SCOPE' in fail.model_dump_json(),fail
    finally:preset.write_bytes(old[preset])
    assert not list(dest.iterdir())
    async with approved() as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=25) as c:
            await c.initialize()
            for bad,code in ((args|{'output':'do-not-echo'},'INVALID_OUTPUT_PRESET_ARGUMENTS'),
                              ({'approval_id':'a'*32},'OUTPUT_PRESET_NOT_APPROVED')):
                fail=await c.call_tool(TOOL,bad)
                assert fail.is_error and code in fail.model_dump_json() and 'do-not-echo' not in fail.model_dump_json(),fail
            moved=preset.with_suffix('.backup')
            preset.rename(moved)
            try:
                preset.symlink_to(moved.name)
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and 'OUTPUT_PRESET_INPUT_UNAVAILABLE' in fail.model_dump_json(),fail
            finally:
                preset.unlink();moved.rename(preset)
            assert not list(dest.iterdir())
            reply=await c.call_tool(TOOL,args)
            assert not reply.is_error,reply
            receipt=reply.structured_content
            assert set(receipt)=={'ok','kind','outputId','sizeBytes','frameCount','format','width','height','fps',
                                  'encoder','videoTargetKbps','audioTargetKbps'}
            assert (receipt['frameCount'],receipt['videoTargetKbps'],receipt['audioTargetKbps'],receipt['encoder'])==(6,720,96,'libx264')
            assert all(s not in reply.model_dump_json() for s in (str(root),preset_hash,source_hash,'private preset label'))
            fail=await c.call_tool(TOOL,args)
            assert fail.is_error and 'APPROVAL_ALREADY_USED' in fail.model_dump_json(),fail
    assert all(p.read_bytes()==before for p,before in old.items())
    out=dest/(receipt['outputId']+'.mp4')
    assert list(dest.iterdir())==[out] and out.stat().st_mode&0o777==0o600
    print(json.dumps(receipt))


if __name__=='__main__':
    asyncio.run(qa(Path(sys.argv[1]),*sys.argv[2:]))
