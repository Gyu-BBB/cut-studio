"""SDK and schema verification for operator-approved technical source facts."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from source_technical import from_probe, validated
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,project,stdio_client,write

TOOL='inspect_approved_source_technical'


async def inspect(root,pid,aid):
    path=root/'projects'/(pid+SUFFIX)
    doc=json.loads(path.read_bytes())
    rev=snapshot_revision(doc)
    async with stdio_client(parameters(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            assert TOOL not in {t.name for t in (await c.list_tools()).tools}
    async with stdio_client(parameters(root,'--approve-source-technical',pid,aid,rev)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=15) as c:
            await c.initialize()
            contract={t.name:t for t in (await c.list_tools()).tools}[TOOL]
            assert contract.annotations.read_only_hint and not contract.annotations.open_world_hint
            args={'project_id':pid,'asset_id':aid,'expected_revision':rev}
            for wrong,code in ((args|{'source_path':'private-noecho'},'INVALID_SOURCE_TECHNICAL_ARGUMENTS'),
                               (args|{'asset_id':'unapproved'},'SOURCE_TECHNICAL_NOT_APPROVED')):
                denied=await c.call_tool(TOOL,wrong)
                assert denied.is_error and code in denied.model_dump_json() and 'private-noecho' not in denied.model_dump_json()
            reply=await c.call_tool(TOOL,args)
            assert not reply.is_error,reply
            assert 'PRIVATE_' not in reply.model_dump_json() and str(root) not in reply.model_dump_json()
            return reply.structured_content


class SourceTechnicalQA(unittest.TestCase):
    def test_legacy_without_media_never_guesses_codec(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ('projects','media'):(root/name).mkdir(mode=0o700)
            sidecar={'id':'vid','type':'video','name':'PRIVATE_original.mxf','filename':'vid.mxf',
                     'duration':1,'hasAudio':True,'width':320,'height':180}
            saved=project('fixture');saved['assets']=[sidecar]
            write(root/'projects','fixture',saved)
            (root/'media/vid.json').write_text(json.dumps(sidecar))
            out=asyncio.run(inspect(root,'fixture','vid'))
            self.assertIsNone(out['technical'])
            self.assertEqual([out['width'],out['height'],out['hasAudio']],[320,180,True])
            self.assertEqual(list((root/'media').iterdir()),[root/'media/vid.json'])

    def test_probe_projection_never_copies_tags_or_unknown_values(self):
        video={'codec_name':'mpeg2video','profile':'4:2:2','avg_frame_rate':'24/1','time_base':'1/24'}
        doc={'format':{'format_name':'mxf','tags':{'camera_make':'PRIVATE_CAMERA'}},
             'streams':[video,{'codec_type':'audio','codec_name':'PRIVATE_FUTURE_CODEC'}]}
        data=from_probe(doc,video,'.mxf')
        self.assertEqual(data,validated(data))
        self.assertEqual((data['container'],data['videoCodec'],data['videoProfile'],data['audioCodecs']),
                         ('mxf','mpeg2video','422',['unknown']))
        self.assertIsNone(validated(data|{'videoProfile':'PRIVATE_X'}))
        self.assertIsNone(validated(data|{'clockStatus':'confirmed_cfr'}))


if __name__=='__main__':
    if sys.argv[1:2]==['--browser-bridge']:
        print(json.dumps(asyncio.run(inspect(Path(sys.argv[2]),*sys.argv[3:]))))
    else:unittest.main()
