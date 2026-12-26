"""Held exact official SDK wire test; fixed synthetic capture metadata only."""
import asyncio,base64,hashlib,json,stat,sys,tempfile,unittest
from pathlib import Path
try:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters,stdio_client
except ModuleNotFoundError as exc:
    if exc.name!='mcp':raise
    raise unittest.SkipTest('Opt-in actual official SDK required') from None

ROOT=Path(__file__).resolve().parents[1]
TOKEN='e'*32
TOOL='get_approved_premiere_copy_capture_preflight'
FLAG='--approve-premiere-copy-capture'
PRIVATE='private-synthetic-sentinel-project'
PAIR='cut-studio-premiere-copy-before-edit-pair-v1'
DEFAULT=('list_projects','get_timeline','get_timeline_guides','get_track_states','get_track_gaps',
    'get_caption_export_diagnostics','get_clip_details','preview_split','preview_split_batch',
    'preview_trim','preview_trim_batch','preview_reduce_edit_batch','preview_delete_clip',
    'preview_move_clip','preview_duplicate_clip','preview_duplicate_clip_batch')
# Exact previous ff2f430 child network-denial proof, unchanged.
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
def capture(*,changed=False,rename=False,reordered=False):
    # Independent literal QA kit fixture: no import from shared oracle.
    step=8467200000
    rows=((0,3,13,4,14),(1,18,25 if changed else 28,11,18 if changed else 21),(0,31,37,21,27))
    names=['source-a.mp4','source-b.mp4' if not rename else 'synthetic-private-name.mp4']
    if reordered:names.reverse()
    return json.dumps({'schema':'cut-studio-premiere-picture-cuts-v1','ticksPerSecond':254016000000,
        'ticksPerFrame':step,'width':1280,'height':720,
        'sources':[{'id':f'src{i+1}','name':name} for i,name in enumerate(names)],
        'cuts':[{'sourceId':f'src{2-i if reordered else i+1}','start':a*step,'end':b*step,'sourceIn':c*step,'sourceOut':d*step}
                for i,a,b,c,d in rows],
        'exclusions':['audio','captions','markers','effects','transforms','color','source-paths']},separators=(',',':')).encode()
def pair(a,b):
    return json.dumps({'schema':PAIR,'originalBeforeBase64':base64.b64encode(a).decode(),
                       'copyBeforeEditBase64':base64.b64encode(b).decode()},separators=(',',':')).encode()
def expected(a,b):
    return {'kind':'approved_premiere_copy_capture_preflight','originalBeforeMetadataMatches':a,
        'copyBeforeEditMetadataMatches':b,'fixedCaptureMetadataMatches':a and b,
        'manualIdentityCheckStillRequired':True,'hostRunIndependentlyVerified':False,
        'copyFileIdentityVerified':False,'nativeProjectFormatImplemented':False,
        'editAuthorized':False,'editApplied':False,'mediaRead':False,'pathsReturned':False}
def scenarios():
    return ((pair(capture(),capture(reordered=True)),expected(True,True)),
            (pair(capture(changed=True),capture()),expected(False,True)),
            (pair(capture(),capture(rename=True)),expected(True,False)),
            (pair(capture(changed=True),capture(rename=True)),expected(False,False)))
def malformed():
    return (pair(capture(),capture().replace(b'"width":1280',b'"width":1280,"width":1280')),
            pair(capture(),capture().replace(b'source-a.mp4',b'/never-open/secret.mp4')),
            pair(capture(),b'\xff'),b'{"schema":"x","schema":"y"}')

class CaptureProtocol(unittest.TestCase):
    def test_actual_sdk_default_unchanged_and_exact_pair_readonly(self):
        with tempfile.TemporaryDirectory(prefix='cut-sdk-copy-capture-') as td:
            root=Path(td).resolve();self.assertEqual(stat.S_IMODE(root.stat().st_mode),0o700)
            for part in ('projects','media','mcp-media-import','mcp-package-output'):(root/part).mkdir(mode=0o700)
            stage=root/'mcp-media-import'/(TOKEN+'.json')
            prior=root/'projects'/PRIVATE;prior.write_bytes(b'fixed synthetic non-project sentinel');prior.chmod(0o600)
            def inventory():
                out={}
                for p in root.rglob('*'):
                    st=p.lstat();self.assertFalse(st.st_mode&0o077);name=str(p.relative_to(root))
                    if stat.S_ISDIR(st.st_mode):out[name]=('dir',stat.S_IMODE(st.st_mode))
                    else:
                        self.assertTrue(stat.S_ISREG(st.st_mode));self.assertEqual(st.st_nlink,1);self.assertLessEqual(st.st_size,192*1024)
                        out[name]=('file',stat.S_IMODE(st.st_mode),sha(p.read_bytes()))
                return out
            def stage_raw(raw):
                stage.write_bytes(raw);stage.chmod(0o600);return inventory()
            def params(*args):
                return StdioServerParameters(command=sys.executable,args=['-I','-B','-c',CHILD,str(ROOT/'cutstudio_mcp.py'),'--data-root',str(root),*args],env={'PYTHONDONTWRITEBYTECODE':'1'})
            def safe(response):
                raw=response.model_dump_json()
                for value in (PRIVATE,str(root),'source-a.mp4','source-b.mp4','synthetic-private-name.mp4','/never-open/secret.mp4','sourceIn','sourceOut'):
                    self.assertNotIn(value,raw)
                return response
            async def initialized(c):
                result=await c.initialize();self.assertEqual(result.protocol_version,'2025-11-25')
            async def refused(c,tool,args,code):
                r=safe(await c.call_tool(tool,args));self.assertTrue(r.is_error);self.assertIn(code,r.model_dump_json())
            async def exact_tool(c,want):
                tools={t.name:t for t in (await c.list_tools()).tools};self.assertEqual(set(tools),{TOOL})
                t=tools[TOOL];a=t.annotations
                self.assertTrue(a.read_only_hint and a.idempotent_hint);self.assertFalse(a.destructive_hint or a.open_world_hint)
                self.assertEqual(set(t.input_schema['properties']),{'approval_id'})
                self.assertEqual(set(t.input_schema['required']),{'approval_id'})
                self.assertEqual(t.input_schema['properties']['approval_id']['pattern'],'^[0-9a-f]{32}$')
                schema=t.output_schema;self.assertIsInstance(schema,dict)
                if '$ref' in schema:
                    ref=schema['$ref'];self.assertRegex(ref,r'^#/\$defs/[A-Za-z0-9_]+$')
                    schema=schema['$defs'][ref.rsplit('/',1)[-1]]
                self.assertEqual(set(schema['properties']),set(want));self.assertEqual(set(schema['required']),set(want))
                self.assertEqual(schema['properties']['kind']['const'],want['kind'])
            async def run():
                baseline=inventory()
                async with stdio_client(params()) as (r,w):
                    async with ClientSession(r,w,read_timeout_seconds=8) as c:
                        await initialized(c);self.assertEqual({t.name for t in (await c.list_tools()).tools},set(DEFAULT))
                self.assertEqual(inventory(),baseline)
                for i,(raw,want) in enumerate(scenarios()):
                    original=stage_raw(raw)
                    async with stdio_client(params(FLAG,TOKEN,sha(raw))) as (r,w):
                        async with ClientSession(r,w,read_timeout_seconds=8) as c:
                            await initialized(c);await exact_tool(c,want)
                            response=safe(await c.call_tool(TOOL,{'approval_id':TOKEN}));self.assertFalse(response.is_error)
                            self.assertEqual(response.structured_content,want)
                            self.assertEqual(safe(await c.call_tool(TOOL,{'approval_id':TOKEN})).structured_content,want)
                            if i==0:
                                await refused(c,TOOL,{'approval_id':'b'*32},'PREMIERE_COPY_CAPTURE_NOT_APPROVED')
                                await refused(c,TOOL,{'approval_id':TOKEN,'path':'unapproved.json'},'INVALID_PREMIERE_COPY_CAPTURE_ARGUMENTS')
                                for t in ('list_projects','get_timeline'):
                                    result=safe(await c.call_tool(t,{}));self.assertTrue(result.is_error)
                                stale=stage_raw(raw+b' ')
                                await refused(c,TOOL,{'approval_id':TOKEN},'PREMIERE_COPY_CAPTURE_DIGEST_MISMATCH')
                                self.assertEqual(inventory(),stale);stage_raw(raw)
                            self.assertEqual(inventory(),original)
                for raw in malformed():
                    original=stage_raw(raw)
                    async with stdio_client(params(FLAG,TOKEN,sha(raw))) as (r,w):
                        async with ClientSession(r,w,read_timeout_seconds=8) as c:
                            await initialized(c);await refused(c,TOOL,{'approval_id':TOKEN},'PREMIERE_COPY_CAPTURE_INVALID_OR_UNSUPPORTED')
                            self.assertEqual(inventory(),original)
            asyncio.run(run())
            self.assertEqual(prior.read_bytes(),b'fixed synthetic non-project sentinel')
            self.assertEqual(set(inventory()),{'projects','projects/'+PRIVATE,'media','mcp-package-output','mcp-media-import','mcp-media-import/'+TOKEN+'.json'})
if __name__=='__main__':unittest.main()
