"""Held actual official SDK wire test; only disposable synthetic saved note anchors."""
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
SECRET='PRIVATE SYNTHETIC NOTE'
DEFAULT=('list_projects','get_timeline','get_timeline_guides','get_track_states','get_track_gaps',
    'get_caption_export_diagnostics','get_clip_details','preview_split','preview_split_batch',
    'preview_trim','preview_trim_batch','preview_reduce_edit_batch','preview_delete_clip',
    'preview_move_clip','preview_duplicate_clip','preview_duplicate_clip_batch')
# Exact previous accepted XCH04 child network-denial proof, unchanged.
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
def revision(p):
    # Independent wire author, exactly the documented canonical JSON digest.
    return 'sha256:'+sha(json.dumps(p,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode())
def fixture(ident=PID):
    return {'version':1,'id':ident,'name':'PRIVATE PROJECT','width':720,'height':720,'fps':30,
            'assets':[],'tracks':[{'id':'v1','type':'visual','name':'PRIVATE TRACK'}],
            'clips':[{'id':'t1','trackId':'v1','kind':'text','start':0,'duration':2,'text':'PRIVATE TITLE'}],
            'projectNotes':[{'id':'private-a','frame':12,'text':SECRET+' A'},
                            {'id':'private-b','frame':12,'text':SECRET+' B'},
                            {'id':'private-c','frame':60,'text':SECRET+' C'},
                            {'id':'private-d','frame':79,'text':SECRET+' D'}]}
def expected(empty=False):
    return {'kind':'approved_project_note_links','fps':30,'lastClipEndFrameExclusive':60,
            'noteCount':0 if empty else 4,'links':[] if empty else [
               {'ordinal':1,'frame':12,'afterLastClipEnd':False},
               {'ordinal':2,'frame':12,'afterLastClipEnd':False},
               {'ordinal':3,'frame':60,'afterLastClipEnd':False},
               {'ordinal':4,'frame':79,'afterLastClipEnd':True}],
            'noteTextReturned':False,'mediaRead':False,'projectWritten':False}
def malformed():
    base=fixture()
    return [dict(base,projectNotes=[{'id':'n1','frame':True,'text':'x'}]),
            dict(base,projectNotes=[{'id':'n1','frame':54001,'text':'x'}]),
            dict(base,projectNotes=[{'id':'n1','frame':1,'text':'x','extra':1}]),
            dict(base,projectNotes=[{'id':'n1','frame':1,'text':'x'}]*2)]

class NoteLinksProtocol(unittest.TestCase):
    def test_actual_sdk_exact_note_anchors_and_isolation(self):
        with tempfile.TemporaryDirectory(prefix='cut-sdk-note-links-') as td:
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
                    if stat.S_ISREG(st.st_mode):
                        self.assertEqual(stat.S_IMODE(st.st_mode),0o600);self.assertEqual(st.st_nlink,1);self.assertLess(st.st_size,16384)
                        result[p.name]=('file',sha(p.read_bytes()))
                    elif stat.S_ISFIFO(st.st_mode):
                        self.assertEqual(p,path);self.assertEqual(stat.S_IMODE(st.st_mode),0o600)
                        result[p.name]=('fifo',)
                    elif stat.S_ISLNK(st.st_mode):
                        self.assertEqual(p,path);self.assertEqual(os.readlink(p),prior.name)
                        result[p.name]=('symlink',prior.name)
                    else:self.fail('unexpected fixture entry')
                self.assertEqual(result[prior.name],('file',prior_digest))
                return result
            def write(p):
                path.write_bytes(json.dumps(p,ensure_ascii=False).encode());path.chmod(0o600)
                return inventory()
            def params(*args):
                return StdioServerParameters(command=sys.executable,args=['-I','-B','-c',CHILD,str(ROOT/'cutstudio_mcp.py'),'--data-root',str(root),*args],env={'PYTHONDONTWRITEBYTECODE':'1'})
            def safe(response):
                raw=response.model_dump_json()
                for value in (SECRET,'PRIVATE PROJECT','PRIVATE TITLE','PRIVATE TRACK','private-a','private-b','private-c','private-d',str(root),PID,OTHER):
                    self.assertNotIn(value,raw)
                return response
            async def initialized(c):
                r=await c.initialize();self.assertEqual(r.protocol_version,'2025-11-25')
            async def refuse(c,tool,args,code):
                r=safe(await c.call_tool(tool,args));self.assertTrue(r.is_error);self.assertIn(code,r.model_dump_json())
            async def exact_tool(c,want):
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
                self.assertEqual(set(schema['properties']),set(want));self.assertEqual(set(schema['required']),set(want))
                self.assertEqual(schema['properties']['kind']['const'],want['kind'])
            async def run():
                baseline=write(fixture())
                async with stdio_client(params()) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=8) as c:
                        await initialized(c);self.assertEqual({t.name for t in (await c.list_tools()).tools},set(DEFAULT))
                self.assertEqual(inventory(),baseline)
                p=fixture();rev=revision(p);args={'project_id':PID,'expected_revision':rev}
                async with stdio_client(params(FLAG,PID,rev)) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=8) as c:
                        await initialized(c);await exact_tool(c,expected())
                        for _ in range(2):
                            result=safe(await c.call_tool(TOOL,args));self.assertFalse(result.is_error)
                            self.assertEqual(result.structured_content,expected())
                        self.assertEqual(inventory(),baseline)
                        for t in ('list_projects','get_timeline','get_timeline_guides'):
                            self.assertTrue(safe(await c.call_tool(t,{})).is_error)
                        await refuse(c,TOOL,dict(args,path='unapproved.json'),'INVALID_PROJECT_NOTE_LINKS_ARGUMENTS')
                        await refuse(c,TOOL,dict(args,expected_revision=True),'INVALID_PROJECT_NOTE_LINKS_ARGUMENTS')
                        await refuse(c,TOOL,dict(args,project_id=OTHER),'PROJECT_NOTE_LINKS_NOT_APPROVED')
                        await refuse(c,TOOL,dict(args,expected_revision='sha256:'+'0'*64),'PROJECT_NOTE_LINKS_NOT_APPROVED')
                        changed=fixture();changed['projectNotes'][0]['frame']=13
                        stale=write(changed)
                        await refuse(c,TOOL,args,'PROJECT_NOTE_LINKS_REVISION_MISMATCH')
                        self.assertEqual(inventory(),stale)
                        path.unlink();os.mkfifo(path,0o600);fifo=inventory()
                        # Wrong scope still rejects before the invalid approved source's read.
                        await refuse(c,TOOL,dict(args,project_id=OTHER),'PROJECT_NOTE_LINKS_NOT_APPROVED')
                        await refuse(c,TOOL,args,'PROJECT_NOTE_LINKS_UNAVAILABLE')
                        self.assertEqual(inventory(),fifo)
                        path.unlink();path.symlink_to(prior.name);symlink=inventory()
                        await refuse(c,TOOL,args,'PROJECT_NOTE_LINKS_UNAVAILABLE')
                        self.assertEqual(inventory(),symlink);path.unlink();write(p)
                    self.assertEqual(inventory(),baseline)
                legacy=fixture();del legacy['projectNotes']
                for p in (legacy,dict(legacy,projectNotes=[])):
                    origin=write(p);rev=revision(p)
                    async with stdio_client(params(FLAG,PID,rev)) as (r,w):
                        async with ClientSession(r,w,read_timeout_seconds=8) as c:
                            await initialized(c);await exact_tool(c,expected(True))
                            result=safe(await c.call_tool(TOOL,{'project_id':PID,'expected_revision':rev}));self.assertFalse(result.is_error)
                            self.assertEqual(result.structured_content,expected(True))
                    self.assertEqual(inventory(),origin)
                for p in malformed():
                    origin=write(p);rev=revision(p)
                    async with stdio_client(params(FLAG,PID,rev)) as (r,w):
                        async with ClientSession(r,w,read_timeout_seconds=8) as c:
                            await initialized(c)
                            await refuse(c,TOOL,{'project_id':PID,'expected_revision':rev},'INVALID_PROJECT_NOTE_LINKS')
                    self.assertEqual(inventory(),origin)
                self.assertEqual(write(fixture()),baseline)
            asyncio.run(run())
            self.assertEqual(sha(prior.read_bytes()),prior_digest)
            self.assertEqual(set(inventory()),{path.name,prior.name})
if __name__=='__main__':unittest.main()
