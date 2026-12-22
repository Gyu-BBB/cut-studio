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
    def test_sdk_saved_guides_are_revision_pinned_and_redacted(self):
        with tempfile.TemporaryDirectory() as td:
            data=Path(td);projects=data/'projects';projects.mkdir()
            def fixture(ident, fps=30):
                p=project(ident)|{'fps':fps}
                p['clips'][2]['start']=6/fps
                p['markers']=[{'id':SECRET,'name':PRIVATE_PATH,'time':1.5},
                              {'id':'m2','name':SECRET,'time':3/fps},
                              {'id':'m3','text':SECRET,'time':3/fps}]
                p['exportRange']={'in':3/fps,'out':1}
                return p
            cases=[fixture('rate-'+str(fps),fps) for fps in (24,30,60)]
            ranges={
                'unset': ({},None,None,'unset'),
                'in-only': ({'in':0},0,None,'incomplete'),
                'out-only': ({'out':1},None,30,'incomplete'),
                'inverted': ({'in':.5,'out':0},15,0,'invalid'),
                'equal': ({'in':0,'out':0},0,0,'invalid'),
                'past-end': ({'in':.5,'out':1.5},15,45,'invalid'),
            }
            cases += [fixture(key)|{'exportRange':value[0]} for key,value in ranges.items()]
            cases.extend((fixture('bad-marker')|{'markers':[{'time':.001,'name':SECRET}]},
                          fixture('bad-range')|{'exportRange':{'in':True}},
                          fixture('too-many')|{'markers':[{'time':0,'name':SECRET}]*101}))
            for p in cases:write(projects,p['id'],p)
            legacy=project('legacy');del legacy['markers']
            write(projects,'legacy',legacy)
            target=data/'outside.json';target.write_text(json.dumps(fixture('alias')))
            (projects/'alias.cutstudio.json').symlink_to(target)
            before={f.name:f.read_bytes() for f in projects.iterdir() if not f.is_symlink()}
            args=StdioServerParameters(command=sys.executable,args=['-B',str(ROOT/'cutstudio_mcp.py'),'--data-root',str(data)])

            async def run():
                async with stdio_client(args) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=5) as client:
                        await client.initialize()
                        tool=next(t for t in (await client.list_tools()).tools if t.name=='get_timeline_guides')
                        self.assertTrue(tool.annotations.read_only_hint)
                        self.assertFalse(tool.annotations.open_world_hint)
                        async def query(id,rev=None,error=None,**extra):
                            if rev is None:
                                rev=snapshot_revision(next((p for p in cases+[legacy] if p['id']==id),fixture(id)))
                            out=await client.call_tool(tool.name,{'project_id':id,'expected_revision':rev,**extra})
                            wire=out.model_dump_json()
                            self.assertNotIn(SECRET,wire);self.assertNotIn(PRIVATE_PATH,wire)
                            if error:
                                self.assertTrue(out.is_error,wire)
                                self.assertIn(error,wire)
                            else:
                                self.assertFalse(out.is_error,wire)
                                return out.structured_content
                        for fps in (24,30,60):
                            ident='rate-'+str(fps);out=await query(ident)
                            self.assertEqual(out,{'schemaVersion':1,'projectId':ident,'fps':fps,
                                'revision':snapshot_revision(fixture(ident,fps)),'durationFrames':fps,
                                'markerFrames':[3,3,3*fps//2],
                                'exportRange':{'startFrame':3,'endFrameExclusive':fps,'status':'ready'}})
                        for key,(_,start,end,status) in ranges.items():
                            self.assertEqual((await query(key))['exportRange'],
                                {'startFrame':start,'endFrameExclusive':end,'status':status})
                        self.assertEqual((await query('legacy'))['markerFrames'],[])
                        self.assertEqual((await query('legacy'))['exportRange']['status'],'unset')
                        await query('rate-30',snapshot_revision(fixture('rate-30')|{'name':'different'}),
                                    'REVISION_MISMATCH')
                        await query('rate-30',SECRET,'INVALID_GUIDES_ARGUMENTS')
                        await query('rate-30',error='INVALID_GUIDES_ARGUMENTS',private=SECRET)
                        await query('alias',error='PROJECT_UNAVAILABLE')
                        for key in ('bad-marker','bad-range','too-many'):
                            await query(key,error='INVALID_PROJECT')
            asyncio.run(run())
            self.assertEqual({f.name:f.read_bytes() for f in projects.iterdir() if not f.is_symlink()},before)
            self.assertEqual({f.name for f in data.iterdir()},{'projects','outside.json'})

    def test_sdk_split_batch_exact_geometry_and_atomic_rejection(self):
        with tempfile.TemporaryDirectory() as td:
            data=Path(td);projects=data/'projects';projects.mkdir()
            a={'id':'synthetic-audio','type':'audio','duration':9,'path':PRIVATE_PATH}
            def fixture(ident, fps=30):
                p=project(ident)|{'fps':fps}
                p['tracks'][0]['locked']=False
                p['assets'].append(a)
                p['clips'][2].update(start=.5,assetId=a['id'])
                return p
            fps_set=(24,30,60)
            fixtures=[fixture(f'fps-{fps}',fps) for fps in fps_set]
            locked=fixture('locked')
            locked['tracks'][1]['locked']=True
            cap=fixture('cap')
            cap['clips'] += [dict(cap['clips'][1], id=f'filler-{i}') for i in range(176)]
            for p in (*fixtures,locked,cap):
                write(projects,p['id'],p)
            before={f.name:f.read_bytes() for f in projects.iterdir()}
            args=StdioServerParameters(command=sys.executable,args=['-B',str(ROOT/'cutstudio_mcp.py'),
                '--data-root',str(data)],env={'PYTHONDONTWRITEBYTECODE':'1'})

            async def run():
                async with stdio_client(args) as (read,send):
                    async with ClientSession(read,send,read_timeout_seconds=5) as client:
                        await client.initialize()
                        tool=next(t for t in (await client.list_tools()).tools if t.name=='preview_split_batch')
                        self.assertEqual(set(tool.input_schema['required']),{'project_id','splits','expected_revision'})
                        self.assertEqual(tool.input_schema['properties']['splits']['maxItems'],8)
                        self.assertTrue(tool.annotations.read_only_hint)
                        self.assertFalse(tool.annotations.open_world_hint)
                        for p in fixtures:
                            fps=p['fps']
                            result=await client.call_tool(tool.name,{
                                'project_id':p['id'],'expected_revision':snapshot_revision(p),
                                'splits':[{'clip_id':'clip-audio','at_frame':fps*3//4},
                                          {'clip_id':'clip-video','at_frame':fps//4}]})
                            self.assertFalse(result.is_error,result)
                            for private in (SECRET,PRIVATE_PATH,'synthetic-asset','synthetic-audio'):
                                self.assertNotIn(private,result.model_dump_json())
                            payload=result.structured_content
                            self.assertEqual((payload['kind'],payload['fps'],payload['clipCountBefore'],
                                              payload['plannedClipCount']),('split_batch_preview',fps,3,5))
                            first,second=payload['plans']
                            self.assertEqual((first['clipId'],second['clipId']),('clip-audio','clip-video'))
                            self.assertEqual([q['sequenceInFrame'] for q in first['changes']],[fps//2,fps*3//4])
                            self.assertEqual([q['sourceInFrame'] for q in second['changes']],[fps,fps+fps//4])
                            self.assertIsNone(second['changes'][1]['clipId'])
                        one={'clip_id':'clip-video','at_frame':5}
                        two={'clip_id':'clip-audio','at_frame':22}
                        async def reject(p,splits,code,**overrides):
                            r=await client.call_tool(tool.name,{'project_id':p['id'],
                                'expected_revision':snapshot_revision(p),'splits':splits,**overrides})
                            self.assertTrue(r.is_error,r)
                            self.assertFalse(r.structured_content)
                            self.assertIn(code,r.model_dump_json())
                            for private in (SECRET, PRIVATE_PATH, 'synthetic-asset'):
                                self.assertNotIn(private,r.model_dump_json())
                        p=fixtures[1]
                        await reject(locked,[one,two],'SPLIT_BATCH_ITEM_REJECTED:2:TRACK_LOCKED')
                        await reject(p,[one,dict(two,at_frame=15)],'SPLIT_BATCH_ITEM_REJECTED:2:FRAME_NOT_INTERIOR')
                        await reject(p,[one,{'clip_id':'clip-title','at_frame':20}],'SPLIT_BATCH_ITEM_REJECTED:2:UNSUPPORTED_KIND')
                        await reject(p,[one,one],'SPLIT_BATCH_ITEM_REJECTED:2:DUPLICATE_CLIP')
                        await reject(cap,[one,two],'SPLIT_BATCH_CLIP_LIMIT')
                        await reject(p,[one,two],'REVISION_MISMATCH',expected_revision=snapshot_revision(cap))
                        await reject(p,[],'INVALID_SPLIT_BATCH_ARGUMENTS')
                        await reject(p,[one]*9,'INVALID_SPLIT_BATCH_ARGUMENTS')
                        await reject(p,[dict(one,at_frame=True)],'INVALID_SPLIT_BATCH_ARGUMENTS')
                        await reject(p,[one|{'unexpected':SECRET}],'INVALID_SPLIT_BATCH_ARGUMENTS')
                        await reject(p,[one],'INVALID_SPLIT_BATCH_ARGUMENTS',extra=PRIVATE_PATH)
            asyncio.run(run())
            self.assertEqual(before,{f.name:f.read_bytes() for f in projects.iterdir()})
            self.assertEqual([f.name for f in data.iterdir()],['projects'])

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
                        self.assertEqual({x.name for x in listed.tools},{'list_projects','get_timeline','get_timeline_guides','get_track_states','get_track_gaps','get_caption_export_diagnostics','get_clip_details','preview_split','preview_split_batch','preview_trim','preview_trim_batch','preview_reduce_edit_batch','preview_delete_clip','preview_move_clip','preview_duplicate_clip','preview_duplicate_clip_batch'})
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
