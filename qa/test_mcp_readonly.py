"""Run with the opt-in SDK 2.4.0 interpreter. Generates only synthetic fixtures."""
import asyncio
import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest

try:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client
    from mcp.shared.exceptions import MCPError
except ModuleNotFoundError as exc:
    if exc.name != 'mcp':
        raise
    raise unittest.SkipTest('Opt-in MCP tests require requirements-mcp.txt.') from None


ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from mcp_read_store import ProjectStore,ReadFault,snapshot_revision

SECRET='DO_NOT_LEAK_SYNTHETIC_PRIVATE_TOKEN'
PRIVATE_PATH='/private/never/open/media.mov'

def project(id):
    return {'version':1,'id':id,'name':'Experimental '+SECRET,'fps':30,'width':1280,'height':720,
            'tokens':{'secret':SECRET},'nameEmbeddedPath':PRIVATE_PATH,
            'tracks':[{'id':'v1','name':SECRET,'type':'visual','locked':True},{'id':'a1','type':'audio','muted':True}],
            'assets':[{'id':'synthetic-asset','type':'video','duration':3.0,'name':SECRET,'path':PRIVATE_PATH,'filename':PRIVATE_PATH}],
            'clips':[{'id':'clip-video','trackId':'v1','kind':'video','start':0,'duration':.5,'sourceIn':1,'assetId':'synthetic-asset'},
                     {'id':'clip-title','trackId':'v1','kind':'text','text':SECRET,'start':.5,'duration':.5},
                     {'id':'clip-audio','trackId':'a1','kind':'audio','start':.2,'duration':.5,'sourceIn':2}],
            'markers':[{'id':'secret-marker','name':SECRET,'time':0}],
            'recovery_file':PRIVATE_PATH}

def write(folder,id,p=None):
    dest=folder/(id+'.cutstudio.json');dest.write_text(json.dumps(project(id) if p is None else p,ensure_ascii=False),encoding='utf-8')
    return dest

class StoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.base=Path(self.tmp.name)
        self.data=self.base/'data';self.projects=self.data/'projects'
        self.projects.mkdir(parents=True)
    def tearDown(self):self.tmp.cleanup()

    def test_descriptor_rooted_actual_projection(self):
        write(self.projects,'alpha')
        store=ProjectStore(self.data)
        moved=self.base/'moved';self.projects.rename(moved)
        self.projects.symlink_to(self.base,target_is_directory=True)
        try:
            self.assertEqual(store.get_timeline('alpha')['clips'][0]['sourceInFrame'],30)
            with self.assertRaisesRegex(ReadFault,'PROJECT_ROOT_UNAVAILABLE'):
                ProjectStore(self.data)
        finally:store.close()

    def test_catalog_caps_and_empty_ranges(self):
        p=project('abc');p['clips']=[]
        write(self.projects,'abc',p)
        store=ProjectStore(self.data)
        try:
            self.assertEqual(store.get_timeline('abc')['range'],{'startFrame':0,'endFrameExclusive':0})
            for j in range(66): (self.projects/f'bad-{j:03}.cutstudio.json').write_text('broken')
            write(self.projects,'omega')
            page=store.list_projects()
            self.assertEqual([q['projectId'] for q in page['items']],['abc'])
            self.assertEqual(page['skippedInvalid'],63)
            self.assertEqual([q['projectId'] for q in store.list_projects(after_project_id=page['nextAfterProjectId'])['items']],['omega'])
        finally:store.close()

    def test_schema_fails_closed(self):
        for i,p in enumerate((project('mismatch-id'),project('abc')|{'fps':30.0},
                project('abc')|{'tracks':[]},project('abc')|{'clips':project('abc')['clips']*2},
                project('abc')|{'clips':[project('abc')['clips'][0]|{'start':.123}]})):
            with self.subTest(i=i):
                write(self.projects,'abc',p)
                store=ProjectStore(self.data)
                try:
                    with self.assertRaisesRegex(ReadFault,'INVALID_PROJECT'):store.get_timeline('abc')
                finally:store.close()

    def test_clip_details_overlap_is_same_track_and_half_open(self):
        fixture=project('overlap')
        fixture['clips'] += [{'id':'clip-overlay','trackId':'v1','kind':'text','start':.4,'duration':.2}]
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);projects=root/'projects';projects.mkdir()
            write(projects,'overlap',fixture)
            store=ProjectStore(root)
            try:
                rev=snapshot_revision(fixture)
                video=store.get_clip_details('overlap','clip-video',rev)
                self.assertEqual(video['overlappingClipsOnTrack'],1)
                self.assertEqual(video['nextClipStartFrame'],15)
                audio=store.get_clip_details('overlap','clip-audio',rev)
                self.assertEqual(audio['overlappingClipsOnTrack'],0)
                self.assertTrue(audio['track']['muted'])
            finally:store.close()

    def test_canonical_hash_contract(self):
        p=project('ver-1')
        self.assertEqual(snapshot_revision(p),snapshot_revision(dict(reversed(list(p.items())))))
        self.assertNotEqual(snapshot_revision(p),snapshot_revision(p|{'name':'changed'}))
        candidate=os.environ.get('CUT_MCP_PREFLIGHT_DIR')
        if candidate:
            sys.path.insert(0,candidate)
            from edit_preflight import preview_split, snapshot_revision as planner_revision
            self.assertEqual(snapshot_revision(p),planner_revision(p))
            p['tracks'][0]['locked']=False
            p['assets'][0].update(type='video',duration=2.0)
            write(self.projects,'ver-1',p)
            store=ProjectStore(self.data)
            try:out=store.get_timeline('ver-1')
            finally:store.close()
            request={'projectId':out['projectId'],'clipId':out['clips'][0]['clipId'],'atFrame':6,'expectedRevision':out['revision']}
            plan=preview_split(p,request)
            self.assertTrue(plan['ok'],plan)
            self.assertEqual([x['sourceInFrame'] for x in plan['changes']],[30,36])


class ProtocolTest(unittest.TestCase):
    def test_sdk_initialize_discovery_read_and_rejections(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td);data=base/'data';projects=data/'projects'
            projects.mkdir(parents=True)
            alpha=write(projects,'alpha');write(projects,'delta',project('delta')|{'tracks':[{'id':'v1','type':'visual'},{'id':'a1','type':'audio','muted':True}]})
            outside=write(base,'linked');(projects/('linked.cutstudio.json')).symlink_to(outside)
            hard=write(base,'hard');os.link(hard, projects/'hard.cutstudio.json')
            os.mkfifo(projects/'fifo.cutstudio.json')
            (projects/'bad.cutstudio.json').write_text('{"id":"bad","id":"alpha"}')
            (projects/'large.cutstudio.json').write_bytes(b' '*((2*1024**2)+1))
            (data/'recovery').mkdir()
            write(data/'recovery','recovery')
            data_before={str(f.relative_to(data)):f.read_bytes() for f in (alpha,projects/'delta.cutstudio.json')}
            args=StdioServerParameters(command=sys.executable,args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(data)],
                                       env={'PYTHONDONTWRITEBYTECODE':'1','SYNTHETIC_SECRET_TEST':SECRET})

            async def run():
                async with stdio_client(args) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=5) as client:
                        init=await client.initialize()
                        self.assertEqual(init.server_info.name,'Cut Studio Read Only')
                        self.assertTrue(init.protocol_version)
                        listed=await client.list_tools()
                        self.assertEqual({x.name for x in listed.tools},{'list_projects','get_timeline','get_clip_details','preview_split'})
                        for t in listed.tools:
                            self.assertTrue(t.annotations.read_only_hint)
                            self.assertFalse(t.annotations.open_world_hint)
                            self.assertIn('properties',t.input_schema)
                            self.assertTrue('properties' in t.output_schema or 'anyOf' in t.output_schema or '$ref' in t.output_schema)
                        async def call(tool,**kwargs):
                            result=await client.call_tool(tool,kwargs)
                            self.assertFalse(result.is_error,result)
                            self.assertNotIn(SECRET,result.model_dump_json())
                            self.assertNotIn(PRIVATE_PATH,result.model_dump_json())
                            self.assertNotIn('synthetic-asset',result.model_dump_json())
                            return result.structured_content
                        async def expect_error(tool,code=None,**kwargs):
                            out=await client.call_tool(tool,kwargs)
                            self.assertTrue(out.is_error,out)
                            text=out.model_dump_json()
                            if code:self.assertIn(code,text)
                            self.assertNotIn(SECRET,text);self.assertNotIn(PRIVATE_PATH,text)
                        first=await call('list_projects',limit=1)
                        self.assertEqual([x['projectId'] for x in first['items']],['alpha'])
                        self.assertEqual(first['items'][0]['clipCount'],3)
                        rev=first['items'][0]['revision'];self.assertEqual(rev,snapshot_revision(project('alpha')))
                        second=await call('list_projects',after_project_id=first['nextAfterProjectId'])
                        self.assertEqual([x['projectId'] for x in second['items']],['delta'])
                        self.assertEqual(second['skippedInvalid'],2)
                        self.assertEqual((await call('list_projects'))['items'],first['items']+second['items'])
                        page=await call('get_timeline',project_id='alpha',start_frame=15,end_frame_exclusive=21,limit=1,expected_revision=rev)
                        self.assertEqual(page['range'],{'startFrame':15,'endFrameExclusive':21})
                        self.assertEqual(page['totalClipsInRange'],2)
                        self.assertEqual(page['clips'][0],{'clipId':'clip-audio','trackId':'a1','kind':'audio','startFrame':6,
                                                         'endFrameExclusive':21,'durationFrames':15,'sourceInFrame':60})
                        tail=await call('get_timeline',project_id='alpha',start_frame=15,end_frame_exclusive=21,
                                        offset=page['nextOffset'],expected_revision=rev)
                        self.assertEqual([c['clipId'] for c in tail['clips']],['clip-title'])
                        self.assertEqual((await call('get_timeline',project_id='alpha',start_frame=15,end_frame_exclusive=15))['clips'],[])
                        detail=await call('get_clip_details',project_id='alpha',clip_id='clip-video',expected_revision=rev)
                        self.assertEqual(detail,{'schemaVersion':1,'projectId':'alpha','revision':rev,'fps':30,
                            'clip':{'clipId':'clip-video','trackId':'v1','kind':'video','startFrame':0,
                                    'endFrameExclusive':15,'durationFrames':15,'sourceInFrame':30},
                            'track':{'trackId':'v1','type':'visual','locked':True,'muted':False},
                            'priorClipEndFrameExclusive':None,'nextClipStartFrame':15,'overlappingClipsOnTrack':0})
                        title=await call('get_clip_details',project_id='alpha',clip_id='clip-title',expected_revision=rev)
                        self.assertEqual(title['priorClipEndFrameExclusive'],15)
                        self.assertIsNone(title['nextClipStartFrame'])
                        self.assertEqual(title['overlappingClipsOnTrack'],0)
                        await expect_error('get_clip_details','CLIP_UNAVAILABLE',project_id='alpha',
                                           clip_id='missing',expected_revision=rev)
                        await expect_error('get_clip_details','REVISION_MISMATCH',project_id='delta',
                                           clip_id='missing',expected_revision=rev)
                        await expect_error('get_clip_details','PROJECT_UNAVAILABLE',project_id='linked',
                                           clip_id='clip-video',expected_revision=rev)
                        await expect_error('preview_split','TRACK_LOCKED',project_id='alpha',
                                           clip_id='clip-video',at_frame=6,expected_revision=rev)
                        other=(await call('get_timeline',project_id='delta'))['revision']
                        await expect_error('preview_split','REVISION_MISMATCH',project_id='delta',
                                           clip_id='clip-video',at_frame=6,expected_revision=rev)
                        good=await call('preview_split',project_id='delta',clip_id='clip-video',
                                        at_frame=6,expected_revision=other)
                        self.assertEqual([q['sequenceInFrame'] for q in good['changes']],[0,6])
                        self.assertEqual([q['sourceInFrame'] for q in good['changes']],[30,36])
                        self.assertFalse(any('assetId' in q for q in [good['before'],*good['changes']]))
                        for invalid in ('../../../id','%2E%2E','/etc/passwd','..\\hidden','alpha.json'):
                            await expect_error('get_timeline',project_id=invalid)
                        for inaccessible in ('linked','hard','fifo','recovery','missing'):
                            await expect_error('get_timeline','PROJECT_UNAVAILABLE',project_id=inaccessible)
                        await expect_error('get_timeline','PROJECT_TOO_LARGE_OR_EMPTY',project_id='large')
                        await expect_error('get_timeline','INVALID_PROJECT',project_id='bad')
                        await expect_error('get_timeline','INVALID_RANGE',project_id='alpha',start_frame=21,end_frame_exclusive=20)
                        await expect_error('list_projects',limit=True)
                        await expect_error('get_timeline',project_id='alpha',start_frame='15')
                        try:await expect_error('render',project_id='alpha')
                        except MCPError:pass
                        self.assertEqual(data_before,{str(f.relative_to(data)):f.read_bytes() for f in (alpha,projects/'delta.cutstudio.json')})
                        alpha.write_text(json.dumps(project('alpha')|{'name':'changed'}))
                        await expect_error('get_timeline','REVISION_MISMATCH',project_id='alpha',expected_revision=rev)
                        self.assertNotEqual((await call('get_timeline',project_id='alpha'))['revision'],rev)
                        return init.protocol_version

            protocol=asyncio.run(run())
            self.assertGreater(len(protocol),1)
            print('MCP initialized with protocol',protocol)
            # Invalid roots fail on stderr only and do not create a projects directory.
            failed=subprocess.run([sys.executable,'-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(base/'missing')],
                                  capture_output=True,timeout=5,check=False)
            self.assertEqual(failed.returncode,2)
            self.assertEqual(failed.stdout,b'')
            self.assertIn(b'PROJECT_ROOT_UNAVAILABLE',failed.stderr)
            self.assertFalse((base/'missing').exists())

if __name__=='__main__':unittest.main()
