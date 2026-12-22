"""Benign RGBA fixture and official SDK checks for approved PNG registration."""
import asyncio
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

from mcp_approved_png_import import PNG_MAGIC, _shape
from mcp_read_store import ReadFault
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client

TOOL='apply_approved_png_import'


def chunk(tag,data):
    return struct.pack('>I',len(data))+tag+data+struct.pack('>I',zlib.crc32(tag+data))


def png(n,w=1280,h=720):
    color,alpha={0:((32,210,80),255),1:((210,25,31),96),2:((15,65,240),172)}[n]
    c=bytes((*color,alpha))
    if n==0:
        rows=(b'\x00'+c*w)*h
    else:
        rows=b''.join(b'\x00'+((b'\0'*4*(w//4)+c*(w//2)+b'\0'*4*(w-w//4-w//2))
                             if h//4<=y<h*3//4 else b'\0'*4*w) for y in range(h))
    return PNG_MAGIC+chunk(b'IHDR',struct.pack('>IIBBBBB',w,h,8,6,0,0,0))+chunk(b'IDAT',zlib.compress(rows))+chunk(b'IEND',b'')


async def sdk(root,token):
    source=root/'mcp-media-import'/(token+'.png')
    digest=hashlib.sha256(source.read_bytes()).hexdigest()
    async def approved(h):
        return parameters(root,'--approve-png-import',token,h)
    if token=='1'*32:
        async with stdio_client(parameters(root)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=20) as c:
                await c.initialize()
                assert TOOL not in {t.name for t in (await c.list_tools()).tools}
        async with stdio_client(await approved('a'*64)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=20) as c:
                await c.initialize()
                wrong=await c.call_tool(TOOL,{'approval_id':token})
                assert wrong.is_error and 'PNG_IMPORT_DIGEST_MISMATCH' in wrong.model_dump_json(),wrong
    async with stdio_client(await approved(digest)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            for query,key in (({'approval_id':token,'path':'private-noecho'},'INVALID_PNG_IMPORT_ARGUMENTS'),
                              ({'approval_id':'3'*32},'PNG_IMPORT_NOT_APPROVED')):
                bad=await c.call_tool(TOOL,query)
                assert bad.is_error and key in bad.model_dump_json() and 'private-noecho' not in bad.model_dump_json(),bad
            ok=await c.call_tool(TOOL,{'approval_id':token})
            if token=='4'*32:
                assert ok.is_error and 'PNG_IMPORT_UNSUPPORTED' in ok.model_dump_json(),ok
                return None
            assert not ok.is_error,ok
            assert set(ok.structured_content)=={'id','width','height'}
            again=await c.call_tool(TOOL,{'approval_id':token})
            assert again.is_error and 'APPROVAL_ALREADY_USED' in again.model_dump_json()
            return ok.structured_content


class PngProfileQA(unittest.TestCase):
    def test_shape_and_strict_ordinary_profile(self):
        with tempfile.TemporaryDirectory() as d:
            file=Path(d)/'source.png'
            valid=png(1,16,12)
            file.write_bytes(valid)
            self.assertEqual(_shape(file),(16,12))
            for data in (valid[:-5],valid+b'data',valid[:-1]+b'X',
                         valid[:33]+chunk(b'tEXt',b'Comment\x00ordinary')+valid[33:],
                         PNG_MAGIC+chunk(b'IHDR',struct.pack('>IIBBBBB',16,12,8,6,0,0,0))
                         +chunk(b'IDAT',zlib.compress(b'\0'*1024))+chunk(b'IEND',b'')):
                file.write_bytes(data)
                with self.assertRaisesRegex(ReadFault,'PNG_IMPORT_UNSUPPORTED'):
                    _shape(file)


if __name__=='__main__':
    if sys.argv[1:2]==['--fixture']:
        Path(sys.argv[3]).write_bytes(png(int(sys.argv[2])))
    elif sys.argv[1:2]==['--register']:
        print(json.dumps(asyncio.run(sdk(Path(sys.argv[2]),sys.argv[3]))))
    else:unittest.main()
