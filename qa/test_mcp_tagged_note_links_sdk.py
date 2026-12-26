"""Held actual official SDK compatibility: synthetic tagged/noted/authored saved snapshot."""
import copy
import asyncio
import hashlib
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
try:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters,stdio_client
except ModuleNotFoundError as exc:
    if exc.name!='mcp':raise
    raise unittest.SkipTest('Opt-in actual official SDK required') from None

ROOT=Path(__file__).resolve().parents[1]
PID='a'*32
OTHER='b'*32
TOOL='get_approved_project_note_links'
FLAG='--approve-project-note-links'
PRIVATE='SYNTHETIC PRIVATE'
DEFAULT=('list_projects','get_timeline','get_timeline_guides','get_track_states','get_track_gaps',
    'get_caption_export_diagnostics','get_clip_details','preview_split','preview_split_batch',
    'preview_trim','preview_trim_batch','preview_reduce_edit_batch','preview_delete_clip',
    'preview_move_clip','preview_duplicate_clip','preview_duplicate_clip_batch')
# Exact previous accepted SDK note-anchor network-denial child.
CHILD='''import errno,platform,runpy,socket,sys
from pathlib import Path
assert sys.flags.isolated and sys.dont_write_bytecode and platform.system()=='Darwin' and platform.machine()=='arm64' and sys.version_info[:3]==(3,13,17)
with socket.socket() as s:
    try:s.bind(('127.0.0.1',0))
    except OSError as exc:assert exc.errno in (errno.EPERM,errno.EACCES)
    else:raise RuntimeError('child network isolation not demonstrated')
source=Path(sys.argv[1]);assert source.name=='cutstudio_mcp.py' and source.is_absolute() and source.is_file()
sys.argv=sys.argv[1:];sys.path.insert(0,str(source.parent));runpy.run_path(str(source),run_name='__main__')
'''

def sha(raw):return hashlib.sha256(raw).hexdigest()
def revision(p):return 'sha256:'+sha(json.dumps(p,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode())
def fixture(ident=PID):
    # Saved metadata declarations only: no media or native registration.
    return {'version':1,'id':ident,'name':PRIVATE+' PROJECT','width':720,'height':720,'fps':30,
            'assets':[{'id':'private-asset-one','type':'image','name':PRIVATE+' ASSET','filename':'never-open-private-source.png'},
                      {'id':'private-asset-two','type':'image','name':PRIVATE+' ASSET TWO','filename':'never-open-private-other.png'}],
            'tracks':[{'id':'v1','type':'visual','name':PRIVATE+' TRACK'}],
            'clips':[{'id':'t1','trackId':'v1','kind':'text','start':0,'duration':2,'text':PRIVATE+' TITLE'}],
            'markers':[{'id':'private-marker','time':1,'name':PRIVATE+' MARKER'}],
            'projectNotes':[{'id':'private-note-a','frame':12,'text':PRIVATE+' NOTE A'},
                            {'id':'private-note-b','frame':12,'text':PRIVATE+' NOTE B'},
                            {'id':'private-note-c','frame':60,'text':PRIVATE+' NOTE C'},
                            {'id':'private-note-d','frame':79,'text':PRIVATE+' NOTE D'}],
            'assetTags':{'tags':[{'id':'private-tag-a','name':PRIVATE+' BLUE','color':'blue'},
                                {'id':'private-tag-b','name':PRIVATE+' GREEN','color':'green'}],
                         'assignments':{'private-asset-one':['private-tag-a','private-tag-b'],
                                        'private-asset-two':['private-tag-b']}},
            'projectMetadata':{'author':PRIVATE+' AUTHOR','description':PRIVATE+' DESCRIPTION',
                               'copyright':PRIVATE+' COPYRIGHT','includeInExport':True}}
def expected():
    return {'kind':'approved_project_note_links','fps':30,'lastClipEndFrameExclusive':60,
            'noteCount':4,'links':[{'ordinal':1,'frame':12,'afterLastClipEnd':False},
                {'ordinal':2,'frame':12,'afterLastClipEnd':False},
                {'ordinal':3,'frame':60,'afterLastClipEnd':False},
                {'ordinal':4,'frame':79,'afterLastClipEnd':True}],
            'noteTextReturned':False,'mediaRead':False,'projectWritten':False}
def invalid_tags():
    p=fixture();tags=p['assetTags']['tags'];mapping=p['assetTags']['assignments']
    return [
        {'tags':[],'assignments':{}},
        {'tags':[tags[0],dict(tags[1],id=tags[0]['id'])],'assignments':{}},
        {'tags':[tags[0],dict(tags[1],name=tags[0]['name'])],'assignments':{}},
        {'tags':tags,'assignments':{'private-asset-one':['private-tag-a','private-tag-a']}},
        {'tags':tags,'assignments':{'unknown-asset':['private-tag-a']}},
        {'tags':tags,'assignments':{'private-asset-one':['unknown-tag']}},
        {'tags':[dict(tags[0],color='unknown'),tags[1]],'assignments':mapping},
        {'tags':tags,'assignments':mapping,'unknown':True},
    ]

class TaggedNoteLinksProtocol(unittest.TestCase):
    def test_actual_sdk_tagged_note_anchors_and_raw_gate(self):
        with tempfile.TemporaryDirectory(prefix='cut-sdk-tagged-note-links-') as td:
            root=Path(td).resolve();self.assertEqual(stat.S_IMODE(root.stat().st_mode),0o700)
            projects=root/'projects';projects.mkdir(mode=0o700)
            path=projects/(PID+'.cutstudio.json');prior=projects/(OTHER+'.cutstudio.json')
            prior.write_bytes(json.dumps(fixture(OTHER),ensure_ascii=False).encode());prior.chmod(0o600)
            prior_digest=sha(prior.read_bytes())
            def inventory():
                self.assertEqual(set(root.iterdir()),{projects})
                self.assertEqual(stat.S_IMODE(projects.stat().st_mode),0o700)
                self.assertTrue(set(projects.iterdir())<= {path,prior})
                result={}
                for p in projects.iterdir():
                    st=p.lstat();self.assertEqual(st.st_uid,os.geteuid())
                    self.assertTrue(stat.S_ISREG(st.st_mode));self.assertEqual(stat.S_IMODE(st.st_mode),0o600)
                    self.assertEqual(st.st_nlink,1);self.assertLess(st.st_size,16384);result[p.name]=sha(p.read_bytes())
                self.assertEqual(result[prior.name],prior_digest);return result
            def write(p):
                path.write_bytes(json.dumps(p,ensure_ascii=False).encode());path.chmod(0o600);return inventory()
            def params(*args):
                return StdioServerParameters(command=sys.executable,args=['-I','-B','-c',CHILD,str(ROOT/'cutstudio_mcp.py'),'--data-root',str(root),*args],env={'PYTHONDONTWRITEBYTECODE':'1'})
            def safe(response,ordinary=False):
                raw=response.model_dump_json()
                # Ordinary technical tool contract already exposes approved project,
                # track and clip IDs/revision. Forbid new private fields in both modes.
                for value in (PRIVATE,'private-asset-one','private-asset-two','private-tag-a','private-tag-b',
                              'private-note-a','private-note-b','private-note-c','private-note-d',
                              'private-marker','never-open-private-source.png','never-open-private-other.png',
                              'assetTags','projectNotes','projectMetadata',str(root)):
                    self.assertNotIn(value,raw)
                if not ordinary:
                    for value in (PID,OTHER):self.assertNotIn(value,raw)
                return response
            async def initialized(c):
                r=await c.initialize();self.assertEqual(r.protocol_version,'2025-11-25')
            async def refuse(c,tool,args,code,ordinary=False):
                r=safe(await c.call_tool(tool,args),ordinary)
                self.assertTrue(r.is_error);self.assertIn(code,r.model_dump_json())
            async def exact_tool(c):
                tools={t.name:t for t in (await c.list_tools()).tools};self.assertEqual(set(tools),{TOOL})
                t=tools[TOOL];a=t.annotations
                self.assertTrue(a.read_only_hint and a.idempotent_hint);self.assertFalse(a.destructive_hint or a.open_world_hint)
                self.assertEqual(set(t.input_schema['properties']),{'project_id','expected_revision'})
                self.assertEqual(set(t.input_schema['required']),{'project_id','expected_revision'})
                self.assertEqual(t.input_schema['properties']['expected_revision']['pattern'],'^sha256:[a-f0-9]{64}$')
                schema=t.output_schema;self.assertIsInstance(schema,dict)
                if '$ref' in schema:
                    ref=schema['$ref'];self.assertRegex(ref,r'^#/\$defs/[A-Za-z0-9_]+$')
                    schema=schema['$defs'][ref.rsplit('/',1)[-1]]
                self.assertEqual(set(schema['properties']),set(expected()));self.assertEqual(set(schema['required']),set(expected()))
                self.assertEqual(schema['properties']['kind']['const'],expected()['kind'])
            async def approved(p,repeat=False):
                rev=revision(p);args={'project_id':PID,'expected_revision':rev};before=inventory()
                async with stdio_client(params(FLAG,PID,rev)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=8) as c:
                        await initialized(c);await exact_tool(c)
                        for _ in range(2 if repeat else 1):
                            result=safe(await c.call_tool(TOOL,args));self.assertFalse(result.is_error)
                            self.assertEqual(result.structured_content,expected())
                        self.assertEqual(inventory(),before)
            async def run():
                p=fixture();origin=write(p);rev=revision(p);args={'project_id':PID,'expected_revision':rev}
                async with stdio_client(params()) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=8) as c:
                        await initialized(c);self.assertEqual({t.name for t in (await c.list_tools()).tools},set(DEFAULT))
                        # Ordinary redacted technical projection remains available.
                        timeline=safe(await c.call_tool('get_timeline',args),True)
                        self.assertFalse(timeline.is_error)
                        self.assertEqual(timeline.structured_content['projectId'],PID)
                        self.assertEqual(timeline.structured_content['revision'],rev)
                        self.assertEqual(timeline.structured_content['durationFrames'],60)
                        self.assertEqual(timeline.structured_content['clips'],[{
                            'clipId':'t1','trackId':'v1','kind':'text','startFrame':0,
                            'endFrameExclusive':60,'durationFrames':60,'sourceInFrame':0}])
                        # These existing default tools all use the generic raw
                        # include_project gate; it must still refuse tagged snapshots.
                        for tool in ('get_timeline_guides','get_track_states'):
                            await refuse(c,tool,args,'UNSUPPORTED_ASSET_TAG_METADATA',True)
                        await refuse(c,'preview_split',dict(args,clip_id='t1',at_frame=30),'UNSUPPORTED_ASSET_TAG_METADATA',True)
                self.assertEqual(inventory(),origin)
                changed=copy.deepcopy(p);changed['assetTags']['tags'][0]['color']='red'
                self.assertNotEqual(revision(changed),rev)
                self.assertEqual({k:v for k,v in changed.items() if k!='assetTags'},{k:v for k,v in p.items() if k!='assetTags'})
                async with stdio_client(params(FLAG,PID,rev)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=8) as c:
                        await initialized(c);await exact_tool(c)
                        result=safe(await c.call_tool(TOOL,args));self.assertFalse(result.is_error)
                        self.assertEqual(result.structured_content,expected())
                        for t in ('list_projects','get_timeline','get_timeline_guides'):
                            self.assertTrue(safe(await c.call_tool(t,{})).is_error)
                        await refuse(c,TOOL,dict(args,project_id=OTHER),'PROJECT_NOTE_LINKS_NOT_APPROVED')
                        await refuse(c,TOOL,dict(args,path='unapproved.json'),'INVALID_PROJECT_NOTE_LINKS_ARGUMENTS')
                        changed_inv=write(changed)
                        await refuse(c,TOOL,args,'PROJECT_NOTE_LINKS_REVISION_MISMATCH')
                        self.assertEqual(inventory(),changed_inv)
                await approved(changed,repeat=True)
                for invalid in invalid_tags():
                    bad=copy.deepcopy(p);bad['assetTags']=invalid;before=write(bad);r=revision(bad)
                    async with stdio_client(params(FLAG,PID,r)) as (rd,wr):
                        async with ClientSession(rd,wr,read_timeout_seconds=8) as c:
                            await initialized(c)
                            await refuse(c,TOOL,{'project_id':PID,'expected_revision':r},'INVALID_PROJECT_NOTE_LINKS')
                    self.assertEqual(inventory(),before)
                untagged=copy.deepcopy(p);del untagged['assetTags'];before=write(untagged);r=revision(untagged)
                await approved(untagged)
                async with stdio_client(params()) as (rd,wr):
                    async with ClientSession(rd,wr,read_timeout_seconds=8) as c:
                        await initialized(c)
                        guide=safe(await c.call_tool('get_timeline_guides',{'project_id':PID,'expected_revision':r}),True)
                        self.assertFalse(guide.is_error);self.assertEqual(guide.structured_content['markerFrames'],[30])
                self.assertEqual(inventory(),before)
                self.assertEqual(write(p),origin)
            asyncio.run(run())
            self.assertEqual(sha(prior.read_bytes()),prior_digest)
            self.assertEqual(set(inventory()),{path.name,prior.name})
if __name__=='__main__':unittest.main()
