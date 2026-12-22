"""Ordinary synthetic Photoshop large-document composite and official SDK acceptance/denials."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import struct
import sys

from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='import_approved_psb_composite'
W,H=64,36
TOKENS={'raw':'d'*32,'rle':'e'*32}


def fixture(path,reference,mode):
    colors=((230,15,60),(30,105,230),(10,210,100),(180,160,20))
    pixels=[colors[(x>=W//2)+2*(y>=H//2)] for y in range(H) for x in range(W)]
    header=struct.pack('>4sH6xHIIHH',b'8BPS',2,3,H,W,8,3)
    planes=[bytes(rgb[i] for rgb in pixels) for i in range(3)]
    if mode=='rle':
        packed=[]
        for plane in planes:
            for y in range(H):
                row=plane[y*W:(y+1)*W]
                # A two-byte literal followed by one 30-byte run and one 32-byte run.
                packed.append(b'\x01'+row[:2]+bytes((257-30,row[2],257-32,row[32])))
        body=struct.pack('>H',1)+b''.join(struct.pack('>I',len(r)) for r in packed)+b''.join(packed)
    else:body=bytes(2)+b''.join(planes)
    path.write_bytes(header+bytes(16)+body)
    path.chmod(0o600)
    reference.write_bytes(b''.join(bytes((*rgb,255)) for rgb in pixels))


async def qa(root,mode):
    token=TOKENS[mode]
    origin=root/'mcp-media-import'/(token+'.psb')
    media=root/'media'
    original=origin.read_bytes()
    digest=sha256(original).hexdigest()
    prior=set(media.iterdir())
    args={'approval_id':token}
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            assert TOOL not in {t.name for t in (await c.list_tools()).tools}
    def approved(value=digest):
        return stdio_client(parameters(root,'--approve-psb-composite-import',token,value))
    async with approved('1'*64) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            fail=await c.call_tool(TOOL,args)
            assert fail.is_error and 'PSB_COMPOSITE_DIGEST_MISMATCH' in fail.model_dump_json(),fail
    variant=bytearray(original);variant[4:6]=b'\x00\x01'  # ordinary PSD v1 is not a PSB v2
    origin.write_bytes(variant)
    try:
        async with approved(sha256(variant).hexdigest()) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=20) as c:
                await c.initialize()
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and 'PSB_COMPOSITE_UNSUPPORTED' in fail.model_dump_json(),fail
    finally:origin.write_bytes(original)
    async with approved() as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            for bad,code in ((args|{'path':'do-not-echo'},'INVALID_PSB_COMPOSITE_ARGUMENTS'),
                              ({'approval_id':'f'*32},'PSB_COMPOSITE_NOT_APPROVED')):
                fail=await c.call_tool(TOOL,bad)
                assert fail.is_error and code in fail.model_dump_json() and 'do-not-echo' not in fail.model_dump_json(),fail
            link=origin.with_suffix('.backup')
            origin.rename(link)
            try:
                origin.symlink_to(link.name)
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and 'PSB_COMPOSITE_SOURCE_UNAVAILABLE' in fail.model_dump_json(),fail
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
    if sys.argv[1]=='--fixture':fixture(Path(sys.argv[2]),Path(sys.argv[3]),sys.argv[4])
    else:print(json.dumps(asyncio.run(qa(Path(sys.argv[1]),sys.argv[2]))))
