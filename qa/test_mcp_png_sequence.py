"""Official SDK and transaction regression for private numbered PNG sequences."""
import asyncio
import hashlib
import json
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

from mcp_approved_png_sequence import ApprovedPngSequenceStore,publish_private_registration
from mcp_approved_png_import import PNG_MAGIC
from test_mcp_readonly import ClientSession,stdio_client
from test_mcp_approved_copy import parameters

TOOL='apply_approved_png_sequence'
TOKEN='1'*32
COLORS=((218,48,27),(29,205,78),(36,66,215))


def fixture(root):
    def chunk(key,data):
        return struct.pack('>I',len(data))+key+data+struct.pack('>I',zlib.crc32(key+data))
    for ix,rgb in enumerate(COLORS,1):
        rows=(b'\x00'+bytes(rgb)*160)*90
        png=(PNG_MAGIC+chunk(b'IHDR',struct.pack('>IIBBBBB',160,90,8,2,0,0,0))+
             chunk(b'IDAT',zlib.compress(rows))+chunk(b'IEND',b''))
        file=root/f'{TOKEN}-{ix:04}.png'
        file.write_bytes(png);file.chmod(0o600)


async def sdk(root):
    paths=[root/'mcp-media-import'/f'{TOKEN}-{i:04}.png' for i in (1,2,3)]
    original=[file.read_bytes() for file in paths]
    hashes=[hashlib.sha256(data).hexdigest() for data in original]
    media=root/'media'; prior={p.name for p in media.iterdir()}
    args={'approval_id':TOKEN}
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            assert TOOL not in {tool.name for tool in (await c.list_tools()).tools}

    def approved(hashes):
        return stdio_client(parameters(root,'--approve-png-sequence',TOKEN,'24',json.dumps(hashes)))
    async with approved(hashes[::-1]) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            bad=await c.call_tool(TOOL,args)
            assert bad.is_error and 'PNG_SEQUENCE_DIGEST_MISMATCH' in bad.model_dump_json(),bad
    assert {p.name for p in media.iterdir()}==prior
    async with approved(hashes) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=25) as c:
            await c.initialize()
            bad=await c.call_tool(TOOL,args|{'files':['private-noecho']})
            assert bad.is_error and 'INVALID_PNG_SEQUENCE_ARGUMENTS' in bad.model_dump_json() and 'private-noecho' not in bad.model_dump_json(),bad
            second=paths[1];stash=second.with_suffix('.stash');second.rename(stash)
            try:
                denied=await c.call_tool(TOOL,args)
                assert denied.is_error and 'PNG_SEQUENCE_FRAME_MISSING' in denied.model_dump_json(),denied
                assert {p.name for p in media.iterdir()}==prior
                second.symlink_to(stash)
                try:
                    denied=await c.call_tool(TOOL,args)
                    assert denied.is_error and 'PNG_SEQUENCE_FRAME_UNAVAILABLE' in denied.model_dump_json(),denied
                    assert {p.name for p in media.iterdir()}==prior
                finally:second.unlink()
            finally:stash.rename(second)
            result=await c.call_tool(TOOL,args)
            assert not result.is_error,result
            assert set(result.structured_content)=={'id','frames','fps','width','height'}
            repeated=await c.call_tool(TOOL,args)
            assert repeated.is_error and 'APPROVAL_ALREADY_USED' in repeated.model_dump_json(),repeated
            assert [p.read_bytes() for p in paths]==original
            new=result.structured_content['id']
            assert {p.name for p in media.iterdir()}-prior=={new+'.mov',new+'-preview.mp4',new+'.json'}
            return result.structured_content


class SequenceGuardQA(unittest.TestCase):
    def test_final_sidecar_collision_rolls_back_two_payloads(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ('projects','media','mcp-media-import'):(root/name).mkdir(mode=0o700)
            existing=root/'media/fixture.json';existing.write_bytes(b'keep')
            staged=root/'local';staged.write_bytes(b'new')
            store=ApprovedPngSequenceStore(root,(TOKEN,24,['1'*64,'2'*64]))
            try:
                with self.assertRaises(FileExistsError):
                    publish_private_registration(store,'fixture',(
                        (staged,'.mov',32),(staged,'-preview.mp4',32),(staged,'.json',32)))
                self.assertEqual(list((root/'media').iterdir()),[existing])
                self.assertEqual(existing.read_bytes(),b'keep')
            finally:store.close()


if __name__=='__main__':
    if sys.argv[1:2]==['--fixture']:fixture(Path(sys.argv[2]))
    elif sys.argv[1:2]==['--browser-bridge']:print(json.dumps(asyncio.run(sdk(Path(sys.argv[2])))))
    else:unittest.main()
