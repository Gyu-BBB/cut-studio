"""Official SDK saved-only analysis and a bridge for a separate native app fixture."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest

from mcp_read_store import SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,project,stdio_client,write

TOOL='inspect_saved_analysis_window'
FLAG='--enable-analysis-window'


async def inspect(root,ident,start,end,limit=16,offset=0):
    doc=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
    async with stdio_client(parameters(root,FLAG)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as c:
            await c.initialize()
            reply=await c.call_tool(TOOL,{'project_id':ident,'start_frame':start,'end_frame_exclusive':end,
              'expected_revision':snapshot_revision(doc),'limit':limit,'offset':offset})
            if reply.is_error:raise RuntimeError(str(reply))
            return reply.structured_content


class AnalysisWindowQA(unittest.TestCase):
    def test_saved_only_projections_pagination_revision_and_private_redaction(self):
        folder=Path(self.enterContext(tempfile.TemporaryDirectory()))
        projects=folder/'projects';projects.mkdir()
        doc=project('fixture')
        doc['tracks'][0]['locked']=True
        doc['tracks'][1]['muted']=True
        secret='asset-private-not-on-wire'
        asset=doc['assets'][0]
        asset.update(id=secret,sourceMetadata={'timecode':'01:02:03;04','cameraMake':SECRET,'cameraModel':PRIVATE_PATH,
            'audio':[{'codec':PRIVATE_PATH,'channels':2,'layout':SECRET}],'reel':SECRET},
            sourceColor={'color_transfer':SECRET},reverseSource={'fps':30,'frames':90},
            width=640,height=360,duration=3,hasAudio=True)
        first=doc['clips'][0]
        doc['clips']=[first|{'assetId':secret,'start':0,'duration':1,'sourceIn':0},
            first|{'id':'second','assetId':secret,'start':1,'duration':1,'sourceIn':1,'ratePercent':50},
            doc['clips'][1]|{'start':2,'duration':1,'text':SECRET},
            doc['clips'][2]|{'start':3,'duration':1,'assetId':'unknown-private-reference'}]
        file=write(projects,'fixture',doc);original=file.read_bytes()
        req={'project_id':'fixture','start_frame':15,'end_frame_exclusive':105,'expected_revision':snapshot_revision(doc)}

        async def run():
            async with stdio_client(parameters(folder)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    self.assertNotIn(TOOL,{tool.name for tool in (await c.list_tools()).tools})
            async with stdio_client(parameters(folder,FLAG)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={tool.name:tool for tool in (await c.list_tools()).tools}
                    self.assertTrue(tools[TOOL].annotations.read_only_hint)
                    self.assertFalse(tools[TOOL].annotations.open_world_hint)
                    async def call(extra,code=None):
                        reply=await c.call_tool(TOOL,req|extra)
                        wire=reply.model_dump_json()
                        for marker in (secret,SECRET,PRIVATE_PATH,str(folder),'unknown-private-reference'):
                            self.assertNotIn(marker,wire)
                        if code:
                            self.assertTrue(reply.is_error,reply)
                            self.assertIn(code,wire)
                        else:
                            self.assertFalse(reply.is_error,reply)
                            return reply.structured_content
                    page=await call({'limit':2})
                    self.assertEqual((page['matchingClipCount'],page['nextOffset']),(4,2))
                    self.assertEqual(page['range'],{'startFrame':15,'endFrameExclusive':105})
                    a,b=page['clips']
                    self.assertEqual([a[k] for k in ('intersectionStartFrame','intersectionEndFrameExclusive','sourceSlot','sourceTiming','trackLocked')],
                                     [15,30,1,'ordinary',True])
                    self.assertEqual([b[k] for k in ('sourceSlot','sourceTiming','clipSourceInProjectFrames')],[1,'dynamic',30])
                    self.assertEqual(page['sources'],[{
                        'slot':1,'kind':'video','width':640,'height':360,'durationMicroseconds':3000000,
                        'declaredAudio':True,'savedAudioStreamCount':1,'savedAudioFirstChannels':2,
                        'savedAudioFirstCodec':'other','savedIntegralClockHint':{'fps':30,'frameCount':90},
                        'savedTimecode':{'hours':1,'minutes':2,'seconds':3,'frames':4,'notation':'semicolon'},
                        'savedColorTransfer':'other'}])
                    self.assertTrue(page['readiness']['fitsJobRangeLimit'])
                    self.assertFalse(page['readiness']['filesVerified'])
                    self.assertFalse(page['readiness']['approvalGranted'])
                    tail=await call({'offset':2,'limit':2})
                    self.assertEqual(tail['sources'],[])
                    self.assertIsNone(tail['nextOffset'])
                    self.assertEqual([row['sourceBinding'] for row in tail['clips']],['not_applicable','unresolved'])
                    self.assertTrue(tail['clips'][1]['trackMuted'])
                    await call({'expected_revision':'sha256:'+'0'*64},'REVISION_MISMATCH')
                    await call({'end_frame_exclusive':121},'INVALID_ANALYSIS_RANGE')
                    await call({'limit':17},'INVALID_ANALYSIS_WINDOW_ARGUMENTS')
                    await call({'offset':True},'INVALID_ANALYSIS_WINDOW_ARGUMENTS')
                    await call({'path':PRIVATE_PATH},'INVALID_ANALYSIS_WINDOW_ARGUMENTS')
        asyncio.run(run())
        self.assertEqual(list(folder.iterdir()),[projects])
        self.assertEqual(file.read_bytes(),original)


if __name__=='__main__':
    if len(sys.argv)==6 and sys.argv[1]=='--browser-bridge':
        root,ident,start,end=Path(sys.argv[2]),sys.argv[3],int(sys.argv[4]),int(sys.argv[5])
        print(json.dumps(asyncio.run(inspect(root,ident,start,end))))
    else:unittest.main()
