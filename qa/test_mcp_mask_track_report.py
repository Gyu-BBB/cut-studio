"""Targeted official SDK checks for the exact read-only tracking report."""
import asyncio
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_mask_track_report import saved_mask_track_report
from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client

TOOL='inspect_approved_mask_track_report'
FLAG='--approve-mask-track-report'
NAME='PRIVATE_SYNTHETIC_TRACK_REPORT'
KEYS=[{'t':0,'x':.25,'y':.5,'ease':'linear'},{'t':1,'x':.35,'y':.5,'ease':'linear'}]
CORRECTIONS=[{'frame':i,'x':.75,'y':.5} for i in range(4,7)]


def fixture():
    return {'id':'mask-track-report','name':NAME,'version':1,'width':720,'height':720,'fps':24,
            'tracks':[{'id':'v1','type':'visual','name':'Visual'}],
            'assets':[{'id':'src','type':'video','name':'source.mp4','duration':.5,'hasAudio':False,'width':720,'height':720,
                       'reverseSource':{'fps':24,'frames':12}}],
            'clips':[{'id':'target','trackId':'v1','kind':'video','assetId':'src','start':.125,'duration':.5,'sourceIn':0,
                      'maskShape':'rectangle','maskX':.25,'maskY':.5,'maskWidth':.2,'maskHeight':.3,
                      'maskKeys':copy.deepcopy(KEYS),'maskFrameEdits':copy.deepcopy(CORRECTIONS)}]}


def request(project):
    return dict(projectId=project['id'],clipId='target',trackId='v1',expectedRevision=snapshot_revision(project))


async def sdk(root,doc,negative=False):
    rev=snapshot_revision(doc)
    args=dict(project_id=doc['id'],clip_id='target',track_id='v1',expected_revision=rev)
    if negative:
        async with stdio_client(parameters(root)) as (r,w):
            async with ClientSession(r,w,read_timeout_seconds=10) as client:
                await client.initialize()
                assert TOOL not in {t.name for t in (await client.list_tools()).tools}
    async with stdio_client(parameters(root,FLAG,doc['id'],'target','v1',rev)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as client:
            await client.initialize()
            tools={t.name:t for t in (await client.list_tools()).tools}
            assert tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
            assert all(t.annotations.read_only_hint for t in tools.values())
            async def call(body,code=None):
                response=await client.call_tool(TOOL,body)
                raw=response.model_dump_json()
                assert NAME not in raw and str(root) not in raw and '/private/noecho' not in raw
                if code:assert response.is_error and code in raw,response
                else:assert not response.is_error,response
                return response.structured_content
            if negative:
                await call(args|{'clip_id':'different'},'MASK_TRACK_REPORT_NOT_APPROVED')
                await call(args|{'path':'/private/noecho'},'INVALID_MASK_TRACK_REPORT_ARGUMENTS')
                await call(args|{'expected_revision':'sha256:'+'0'*64},'MASK_TRACK_REPORT_NOT_APPROVED')
            first=await call(args)
            assert await call(args)==first
            return first


class MaskReport(unittest.TestCase):
    def test_native_centers_and_refusal(self):
        doc=fixture()
        result=saved_mask_track_report(doc,request(doc))
        self.assertEqual(result['trackingKeys'],KEYS)
        self.assertEqual(result['manualCorrections'],CORRECTIONS)
        self.assertEqual([row['basis'] for row in result['frames']],['saved_path']*4+['manual_correction']*3+['saved_path']*5)
        for i,row in enumerate(result['frames']):
            self.assertEqual(row['timelineFrame'],i+3)
            self.assertAlmostEqual(row['pathX'],.25+(.35-.25)*i/12,places=7)
            self.assertEqual(row['effectiveX'],.75 if 4<=i<=6 else row['pathX'])
        for delta in ({'effects':[{'type':'privacyMosaic','enabled':True}]},{'maskInvert':True},
                      {'maskSimilarity':[{'t':0}]},{'maskKeys':[KEYS[0]|{'ease':'smooth'},KEYS[1]]},
                      {'maskFrameEdits':[{'frame':True,'x':.8,'y':.2}]},{'trackMatte':{'track':'hidden','mode':'alpha'}}):
            broken=copy.deepcopy(doc);broken['clips'][0].update(delta)
            self.assertIn('error',saved_mask_track_report(broken,request(broken)),delta)

    def test_official_sdk_without_media(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);d=root/'projects';d.mkdir(mode=0o700)
            project=fixture();source=d/(project['id']+SUFFIX)
            source.write_text(json.dumps(project));before=source.read_bytes()
            self.assertEqual(asyncio.run(sdk(root,project,True)),saved_mask_track_report(project,request(project)))
            self.assertEqual(source.read_bytes(),before)
            self.assertEqual(list(d.iterdir()),[source])
            self.assertFalse((root/'media').exists())


if __name__=='__main__':
    if len(sys.argv)==2:
        root=Path(sys.argv[1]);doc=json.loads((root/'projects'/('mask-track-report'+SUFFIX)).read_bytes())
        print(json.dumps(asyncio.run(sdk(root,doc))))
    else:unittest.main()
