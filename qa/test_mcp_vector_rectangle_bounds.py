"""GFX-13 official SDK plus handled late publication rollback."""
import asyncio
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from mcp_read_store import ReadFault,SUFFIX,snapshot_revision
from mcp_vector_rectangle_bounds import ApprovedVectorRectangleBoundsCopyStore,_png
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,SECRET,stdio_client,write

PREVIEW='preview_vector_rectangle_bounds'
APPLY='apply_approved_vector_rectangle_bounds_copy'
TARGET={'x':1250,'y':2500,'width':2500,'height':2500}
OLD={'x':2500,'y':2500,'width':5000,'height':5000}


def request(doc):
    c=doc['clips'][0]
    return dict(project_id=doc['id'],clip_id=c['id'],track_id=c['trackId'],bounds=TARGET,
                expected_revision=snapshot_revision(doc))


def scope(doc):
    args=request(doc);return (*list(args.values())[:3],json.dumps(args['bounds']),args['expected_revision'])


class VectorRectangleQA(unittest.TestCase):
    def setUp(self):
        self.root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.projects=self.root/'projects';self.media=self.root/'media'
        for d in (self.projects,self.media):d.mkdir(mode=0o700)
        self.asset={'id':'old-asset','type':'image','width':320,'height':180,'hasAudio':False,'duration':5.0,
                    'name':SECRET,'url':'/media/old-asset'}
        self.doc={'id':'fixture','name':PRIVATE_PATH,'version':1,'width':1280,'height':720,'fps':30,
                  'assets':[self.asset],'tracks':[{'id':'v1','type':'visual'}],
                  'clips':[{'id':'fill','kind':'image','assetId':self.asset['id'],'trackId':'v1','start':0,
                   'duration':1,'sourceIn':0,'vectorDocument':{'version':1,'width':320,'height':180,'kind':'rectangle','fill':'#e02010',
                       'stroke':None,'strokeWidth':.013,'bounds':[.25,.25,.5,.5],'closed':True,'nodes':[]}}]}
        self.file=write(self.projects,'fixture',self.doc);self.source=self.file.read_bytes()
        self.source_png=self.media/'old-asset.png';self.source_json=self.media/'old-asset.json'
        self.source_png.write_bytes(_png(320,180,OLD,'#e02010'))
        self.source_json.write_text(json.dumps(self.asset|{'filename':'old-asset.png'}))
        self.original={f:f.read_bytes() for f in (self.file,self.source_png,self.source_json)}

    def test_official_sdk_exact_geometry_without_disclosing_asset_metadata(self):
        async def run():
            args=request(self.doc)
            async with stdio_client(parameters(self.root,'--enable-vector-rectangle-bounds-preview')) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                    await c.initialize()
                    self.assertNotIn(APPLY,{t.name for t in (await c.list_tools()).tools})
                    reply=await c.call_tool(PREVIEW,args)
                    self.assertFalse(reply.is_error,reply)
                    for marker in (SECRET,PRIVATE_PATH,str(self.root),'old-asset'):
                        self.assertNotIn(marker,reply.model_dump_json())
                    self.assertEqual(reply.structured_content['beforeBounds'],OLD)
                    self.assertEqual(reply.structured_content['targetBounds'],TARGET)
                    bad=await c.call_tool(PREVIEW,args|{'bounds':TARGET|{'x':1251}})
                    self.assertTrue(bad.is_error,bad)
                    self.assertIn('VECTOR_RECT_OFF_PIXEL_GRID',bad.model_dump_json())
            async with stdio_client(parameters(self.root,'--approve-vector-rectangle-bounds-copy',*scope(self.doc))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                    await c.initialize()
                    async def reject(add,code):
                        r=await c.call_tool(APPLY,args|add);self.assertTrue(r.is_error,r)
                        self.assertIn(code,r.model_dump_json())
                    await reject({'bounds':TARGET|{'x':2500}},'VECTOR_RECT_NOT_APPROVED')
                    await reject({'path':PRIVATE_PATH},'INVALID_VECTOR_RECT_COPY_ARGUMENTS')
                    reply=await c.call_tool(APPLY,args)
                    self.assertFalse(reply.is_error,reply)
                    for marker in (SECRET,PRIVATE_PATH,str(self.root),'old-asset'):
                        self.assertNotIn(marker,reply.model_dump_json())
                    dest=self.projects/(reply.structured_content['projectId']+SUFFIX)
                    copy=json.loads(dest.read_bytes())
                    aid=copy['clips'][0]['assetId'];self.assertNotEqual(aid,'old-asset')
                    self.assertEqual(copy['clips'][0]['vectorDocument'],self.doc['clips'][0]['vectorDocument']|{'bounds':[.125,.25,.25,.25]})
                    self.assertEqual((self.media/(aid+'.png')).read_bytes(),_png(320,180,TARGET,'#e02010'))
                    await reject({},'APPROVAL_ALREADY_USED')
        asyncio.run(run())
        for f,raw in self.original.items():self.assertEqual(f.read_bytes(),raw)

    def test_late_project_collision_and_revision_drift_roll_back_generated_pair(self):
        store=ApprovedVectorRectangleBoundsCopyStore(self.root,tuple(request(self.doc).values()))
        self.addCleanup(store.close)
        candidate=self.projects/('a'*32+SUFFIX);candidate.write_bytes(b'existing output')
        with patch('mcp_vector_rectangle_bounds.uuid4',side_effect=[SimpleNamespace(hex=c*32) for c in 'abcd']):
            with self.assertRaisesRegex(ReadFault,'^COPY_NAME_CONFLICT$'):
                store.apply(**request(self.doc))
        self.assertEqual(candidate.read_bytes(),b'existing output')
        self.assertCountEqual(self.media.iterdir(),[self.source_png,self.source_json])
        actual=store._publish
        def mutate_after_asset_links(payload,pid,source_id,revision):
            self.assertEqual(len(list(self.media.glob('*.png'))),2)
            self.assertEqual(len(list(self.media.glob('*.json'))),2)
            self.file.write_text(json.dumps(self.doc|{'name':'concurrent edit'}))
            actual(payload,pid,source_id,revision)
        with patch.object(store,'_publish',side_effect=mutate_after_asset_links):
            with self.assertRaisesRegex(ReadFault,'^REVISION_MISMATCH$'):
                store.apply(**request(self.doc))
        self.assertEqual(json.loads(self.file.read_bytes())['name'],'concurrent edit')
        self.assertCountEqual(self.media.iterdir(),[self.source_png,self.source_json])
        self.assertCountEqual(self.projects.iterdir(),[self.file,candidate])
        for f in (self.source_png,self.source_json):self.assertEqual(f.read_bytes(),self.original[f])


if __name__=='__main__':
    import sys
    if len(sys.argv)==3 and sys.argv[1]=='--browser-copy':
        root=Path(sys.argv[2])
        doc=json.loads((root/'projects'/'vector-original.cutstudio.json').read_bytes())
        async def publish():
            async with stdio_client(parameters(root,'--approve-vector-rectangle-bounds-copy',*scope(doc))) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=8) as c:
                    await c.initialize()
                    reply=await c.call_tool(APPLY,request(doc))
                    assert not reply.is_error,reply
                    print(json.dumps(reply.structured_content))
        asyncio.run(publish())
    else:unittest.main()
