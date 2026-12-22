"""Ordinary synthetic Photoshop composite and official SDK acceptance/denials."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='import_approved_psd_composite'
W,H=64,36
TOKEN='d'*32


def fixture(path,reference):
    colors=((230,15,60),(30,105,230),(10,210,100),(180,160,20))
    pixels=[colors[(x>=W//2)+2*(y>=H//2)] for y in range(H) for x in range(W)]
    header=struct.pack('>4sH6xHIIHH',b'8BPS',1,3,H,W,8,3)
    planes=b''.join(bytes(rgb[i] for rgb in pixels) for i in range(3))
    path.write_bytes(header+bytes(14)+planes)
    path.chmod(0o600)
    reference.write_bytes(b''.join(bytes((*rgb,255)) for rgb in pixels))


async def qa(root):
    origin=root/'mcp-media-import'/(TOKEN+'.psd')
    media=root/'media'
    original=origin.read_bytes()
    digest=sha256(original).hexdigest()
    prior=set(media.iterdir())
    args={'approval_id':TOKEN}
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            assert TOOL not in {t.name for t in (await c.list_tools()).tools}
    def approved(value=digest):
        return stdio_client(parameters(root,'--approve-psd-composite-import',TOKEN,value))
    async with approved('1'*64) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            fail=await c.call_tool(TOOL,args)
            assert fail.is_error and 'PSD_COMPOSITE_DIGEST_MISMATCH' in fail.model_dump_json(),fail
    variant=bytearray(original);variant[22:24]=b'\x00\x10'  # unsupported 16-bit header
    origin.write_bytes(variant)
    try:
        async with approved(sha256(variant).hexdigest()) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=20) as c:
                await c.initialize()
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and 'PSD_COMPOSITE_UNSUPPORTED' in fail.model_dump_json(),fail
    finally:origin.write_bytes(original)
    async with approved() as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            for bad,code in ((args|{'path':'do-not-echo'},'INVALID_PSD_COMPOSITE_ARGUMENTS'),
                              ({'approval_id':'f'*32},'PSD_COMPOSITE_NOT_APPROVED')):
                fail=await c.call_tool(TOOL,bad)
                assert fail.is_error and code in fail.model_dump_json() and 'do-not-echo' not in fail.model_dump_json(),fail
            link=origin.with_suffix('.backup')
            origin.rename(link)
            try:
                origin.symlink_to(link.name)
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and 'PSD_COMPOSITE_SOURCE_UNAVAILABLE' in fail.model_dump_json(),fail
            finally:
                origin.unlink()
                link.rename(origin)
            assert set(media.iterdir())==prior
            response=await c.call_tool(TOOL,args)
            assert not response.is_error,response
            receipt=response.structured_content
            assert set(receipt)=={'id','width','height'} and (receipt['width'],receipt['height'])==(W,H)
            fail=await c.call_tool(TOOL,args)
            assert fail.is_error and 'APPROVAL_ALREADY_USED' in fail.model_dump_json(),fail
    assert origin.read_bytes()==original
    png=media/(receipt['id']+'.png')
    meta=png.with_suffix('.json')
    assert set(media.iterdir())==prior|{png,meta}
    assert all(i.stat().st_mode&0o777==0o600 for i in (png,meta))
    assert json.loads(meta.read_text())['mcpApprovedImageImport'] is True
    assert digest not in response.model_dump_json() and str(root) not in response.model_dump_json()
    return receipt


if __name__=='__main__':
    if sys.argv[1]=='--fixture':fixture(Path(sys.argv[2]),Path(sys.argv[3]))
    else:print(json.dumps(asyncio.run(qa(Path(sys.argv[1])))))
