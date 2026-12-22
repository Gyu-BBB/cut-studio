"""Official stdio MCP proof for a saved 48 kHz PCM WAV placement."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from mcp_pcm_placement import ApprovedPcmPlacementStore
from mcp_read_store import ReadFault,SUFFIX,snapshot_revision
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,project,stdio_client,write

CAT='list_pcm_placement_sources'
PRE='preview_pcm_placement'
APPLY='apply_approved_pcm_placement_copy'
FLAG='--enable-pcm-placement-preview'


def cli(root,req):
    fields=('project_id','track_id','source_slot','source_in_sample','source_out_sample_exclusive',
            'destination_start_frame','expected_revision')
    return parameters(root,'--approve-pcm-placement-copy',*(str(req[k]) for k in fields))


async def native_apply(root,req):
    async with stdio_client(cli(root,req)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=10) as c:
            await c.initialize()
            prev=await c.call_tool(PRE,req);result=await c.call_tool(APPLY,req)
            if prev.is_error or result.is_error:raise RuntimeError(f'{prev} {result}')
            assert prev.structured_content['sourceInSample']==result.structured_content['sourceInSample']
            return result.structured_content


class PcmPlacementQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.folder=self.root/'projects';self.folder.mkdir(mode=0o700)
        self.doc=project('fixture')
        self.doc['tracks'][1]['muted']=False

        self.doc['tracks'].append({'id':'a2','type':'audio','muted':True})
        source={'id':'private-pcm-storage-name','type':'audio','name':SECRET,'url':PRIVATE_PATH,
                'duration':1,'width':0,'height':0,'hasAudio':True,'nativeWavSamples':48000,
                'sourceMetadata':{'audio':[{'codec':'pcm_s16le','channels':2}]}}
        self.doc['assets']=[source,source|{'id':'private-fake-pcm','sourceMetadata':{'audio':[{'codec':'aac','channels':2}]}}]
        self.doc['clips']=[{'id':'earlier','kind':'audio','trackId':'a1','assetId':source['id'],
                            'start':.5,'duration':.3,'sourceIn':.5}]
        self.file=write(self.folder,'fixture',self.doc);self.original=self.file.read_bytes()
        self.req={'project_id':'fixture','track_id':'a1','source_slot':1,'source_in_sample':3200,
                  'source_out_sample_exclusive':8000,'destination_start_frame':2,
                  'expected_revision':snapshot_revision(self.doc)}

    def test_read_only_catalog_exact_preview_and_approved_copy_over_sdk(self):
        async def run():
            async with stdio_client(parameters(self.root,FLAG)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    self.assertNotIn(APPLY,{tool.name for tool in (await c.list_tools()).tools})
                    cat=await c.call_tool(CAT,{'project_id':'fixture','expected_revision':self.req['expected_revision']})
                    self.assertFalse(cat.is_error,cat)
                    self.assertEqual(cat.structured_content['sources'],[{'sourceSlot':1,'sampleRate':48000,
                      'channels':2,'codec':'pcm_s16le','storedSamples':48000,'addressableSamplesExclusive':48000,
                      'samplesPerTimelineFrame':1600}])
                    good=await c.call_tool(PRE,self.req)
                    self.assertFalse(good.is_error,good)
                    for change,code in (
                        ({'source_in_sample':3201},'PCM_SOURCE_OFF_FRAME_GRID'),
                        ({'source_out_sample_exclusive':49600},'PCM_SOURCE_RANGE_INVALID'),
                        ({'source_slot':2},'PCM_SOURCE_NOT_ELIGIBLE'),
                        ({'destination_start_frame':14},'PCM_AUDIO_INTERVAL_OCCUPIED'),
                        ({'track_id':'v1'},'PCM_TARGET_NOT_AUDIO'),({'track_id':'a2'},'PCM_TARGET_MUTED')):
                        bad=await c.call_tool(PRE,self.req|change)
                        self.assertTrue(bad.is_error,bad)
                        self.assertIn(code,bad.model_dump_json())
            async with stdio_client(cli(self.root,self.req)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    async def reject(changed,code):
                        bad=await c.call_tool(APPLY,self.req|changed)
                        self.assertTrue(bad.is_error,bad);self.assertIn(code,bad.model_dump_json())
                        self.assertNotIn(PRIVATE_PATH,bad.model_dump_json())
                    await reject({'source_in_sample':1600},'PCM_PLACEMENT_NOT_APPROVED')
                    await reject({'destination_start_frame':True},'INVALID_PCM_PLACEMENT_ARGUMENTS')
                    await reject({'path':PRIVATE_PATH},'INVALID_PCM_PLACEMENT_ARGUMENTS')
                    self.file.write_text(json.dumps(self.doc|{'name':'new revision'}))
                    await reject({},'REVISION_MISMATCH')
                    self.file.write_bytes(self.original)
                    ok=await c.call_tool(APPLY,self.req)
                    self.assertFalse(ok.is_error,ok)
                    for value in (SECRET,PRIVATE_PATH,str(self.root),'private-pcm-storage-name'):
                        self.assertNotIn(value,ok.model_dump_json())
                    result=ok.structured_content
                    self.assertEqual(result['timelineOutFrameExclusive'],5)
                    expected=json.loads(self.original);expected['id']=result['projectId']
                    expected['clips'].append({'id':result['createdClipId'],'trackId':'a1','kind':'audio',
                                              'assetId':self.doc['assets'][0]['id'],'start':2/30,
                                              'duration':3/30,'sourceIn':3200/48000})
                    copy=self.folder/(result['projectId']+SUFFIX)
                    self.assertEqual(json.loads(copy.read_bytes()),expected)
                    self.assertEqual(result['revision'],snapshot_revision(expected))
                    await reject({},'APPROVAL_ALREADY_USED')
            self.assertCountEqual(self.folder.iterdir(),[self.file,copy])
        asyncio.run(run())
        self.assertEqual(self.file.read_bytes(),self.original)

    def test_not_silently_inaudible_and_no_overwrite(self):
        self.doc['tracks'][0]['audioSolo']=True
        self.file.write_text(json.dumps(self.doc))
        req=self.req|{'expected_revision':snapshot_revision(self.doc)}
        store=ApprovedPcmPlacementStore(self.root,**req)
        self.addCleanup(store.close)
        with self.assertRaisesRegex(ReadFault,'^PCM_TARGET_EXCLUDED_BY_SOLO$'):
            store.apply_approved_pcm_placement_copy(**req)
        self.assertEqual(list(self.folder.iterdir()),[self.file])
        self.file.write_bytes(self.original)
        store=ApprovedPcmPlacementStore(self.root,**self.req)
        self.addCleanup(store.close)
        conflict=self.folder/('a'*32+SUFFIX);conflict.write_bytes(b'untouched')
        with patch('mcp_pcm_placement.uuid4',side_effect=[SimpleNamespace(hex=ch*32) for ch in 'ab']), \
             patch('mcp_split_copy_store.uuid4',return_value=SimpleNamespace(hex='c'*32)):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply_approved_pcm_placement_copy(**self.req)
        self.assertCountEqual(self.folder.iterdir(),[self.file,conflict])
        self.assertEqual(conflict.read_bytes(),b'untouched')


if __name__=='__main__':
    if len(sys.argv)==4 and sys.argv[1]=='--browser-bridge':
        root,ident=Path(sys.argv[2]),sys.argv[3]
        p=json.loads((root/'projects'/(ident+SUFFIX)).read_bytes())
        req={'project_id':ident,'track_id':'a1','source_slot':1,'source_in_sample':3200,
             'source_out_sample_exclusive':8000,'destination_start_frame':2,'expected_revision':snapshot_revision(p)}
        print(json.dumps(asyncio.run(native_apply(root,req))))
    else:unittest.main()
