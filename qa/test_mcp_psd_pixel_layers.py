"""Native synthetic PSD fixture and official SDK isolated project import verification."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import sys
import tempfile
import unittest

from psd_export_layers import encode
from mcp_approved_psd_raster_layers import ApprovedPsdRasterLayersStore
from mcp_read_store import SUFFIX,ReadFault
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='import_approved_psd_pixel_layers'
TOKEN='b'*32


def fixture(path):
    w,h=64,36
    back=bytes((20,180,70,255))*(w*h)
    top=b''.join(bytes((210,30,130,255)) if 16<=x<48 and 9<=y<27 else bytes(4)
                 for y in range(h) for x in range(w))
    merge=b''.join(bytes((115,105,100,255)) if 16<=x<48 and 9<=y<27 else bytes((20,180,70,255))
                  for y in range(h) for x in range(w))
    with path.open('wb') as f:
        encode(f,w,h,memoryview(merge),[('Base green',memoryview(back)),('Top magenta',memoryview(top))],opacities=[255,128])
    path.chmod(0o600)


async def qa(root):
    source=root/'mcp-media-import'/(TOKEN+'.psd')
    raw=source.read_bytes()
    digest=sha256(raw).hexdigest()
    media=root/'media'; projects=root/'projects'
    before=(set(media.iterdir()),set(projects.iterdir()))
    args={'approval_id':TOKEN}
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            assert TOOL not in {tool.name for tool in (await c.list_tools()).tools}
    def approved(h=digest):
        return stdio_client(parameters(root,'--approve-psd-pixel-layers',TOKEN,h))
    async with approved('1'*64) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            fail=await c.call_tool(TOOL,args)
            assert fail.is_error and 'PSD_RASTER_LAYERS_DIGEST_MISMATCH' in fail.model_dump_json(),fail
    wrong=bytearray(raw);wrong[22:24]=b'\x00\x10'
    source.write_bytes(wrong)
    try:
        async with approved(sha256(wrong).hexdigest()) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=20) as c:
                await c.initialize()
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and 'PSD_RASTER_LAYERS_UNSUPPORTED_OR_UNAVAILABLE' in fail.model_dump_json(),fail
    finally:source.write_bytes(raw)
    async with approved() as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=20) as c:
            await c.initialize()
            for bad,code in ((args|{'path':'do-not-echo'},'INVALID_PSD_RASTER_LAYERS_ARGUMENTS'),
                             ({'approval_id':'c'*32},'PSD_RASTER_LAYERS_NOT_APPROVED')):
                fail=await c.call_tool(TOOL,bad)
                assert fail.is_error and code in fail.model_dump_json() and 'do-not-echo' not in fail.model_dump_json()
            stash=source.with_suffix('.source')
            source.rename(stash)
            try:
                source.symlink_to(stash.name)
                fail=await c.call_tool(TOOL,args)
                assert fail.is_error and 'PSD_RASTER_LAYERS_SOURCE_UNAVAILABLE' in fail.model_dump_json(),fail
            finally:
                source.unlink();stash.rename(source)
            assert before==(set(media.iterdir()),set(projects.iterdir()))
            result=await c.call_tool(TOOL,args)
            assert not result.is_error,result
            receipt=result.structured_content
            assert set(receipt)=={'ok','kind','projectId','revision','sourceWidth','sourceHeight','layerCount'}
            assert (receipt['layerCount'],receipt['sourceWidth'],receipt['sourceHeight'])==(2,64,36)
            assert str(root) not in result.model_dump_json() and 'Top magenta' not in result.model_dump_json()
            fail=await c.call_tool(TOOL,args)
            assert fail.is_error and 'APPROVAL_ALREADY_USED' in fail.model_dump_json()
    new_project=projects/(receipt['projectId']+SUFFIX)
    assert set(projects.iterdir())==before[1]|{new_project}
    new_media=set(media.iterdir())-before[0]
    assert len(new_media)==4 and before[0].issubset(set(media.iterdir()))
    assert all(p.stat().st_mode&0o777==0o600 for p in new_media|{new_project})
    assert source.read_bytes()==raw
    print(json.dumps(receipt))


class PublicationQA(unittest.TestCase):
    def test_last_project_conflict_rolls_back_all_new_media(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            projects=root/'projects';media=root/'media'
            for path in (projects,media,root/'mcp-media-import'):
                path.mkdir(mode=0o700)
            source=root/'payload'
            source.write_bytes(b'test')
            conflict=projects/('unrelated'+SUFFIX)
            conflict.write_bytes(b'preserve')
            store=ApprovedPsdRasterLayersStore(root,(TOKEN,'1'*64))
            try:
                entries=[(source,store._media_fd,'one.png',100),
                         (source,store._media_fd,'two.json',100),
                         (source,store._fd,conflict.name,100)]
                with self.assertRaisesRegex(ReadFault,'PSD_RASTER_LAYERS_OUTPUT_CONFLICT'):
                    store._publish_group(entries,lambda:None)
                self.assertEqual(conflict.read_bytes(),b'preserve')
                self.assertEqual(list(media.iterdir()),[])
                self.assertEqual(list(projects.iterdir()),[conflict])
                self.assertFalse(store._used)
            finally:store.close()


if __name__=='__main__':
    if sys.argv[1]=='--fixture':fixture(Path(sys.argv[2]))
    else:asyncio.run(qa(Path(sys.argv[1])))
