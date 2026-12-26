"""Held actual official read-only SDK wire test for the exact synthetic curve."""
import asyncio,hashlib,json,os,stat,sys,tempfile,unittest
from pathlib import Path
try:
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters,stdio_client
except ModuleNotFoundError as exc:
    if exc.name!='mcp':raise
    raise unittest.SkipTest('Opt-in actual official SDK required') from None
from brush_custom_geometry_oracle import FLAG,TOOL,SECRET,PATH,COLOR,doc,expected,invalid_cases,legacy_doc,legacy_expected
from test_mcp_readonly import ROOT,write
from mcp_read_store import snapshot_revision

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

def req(p):
    return {'project_id':p['id'],'clip_id':'still','track_id':'v1','stroke_number':1,'expected_revision':snapshot_revision(p)}
def params(root,*flags):
    return StdioServerParameters(command=sys.executable,args=['-I','-B','-c',CHILD,str(ROOT/'cutstudio_mcp.py'),'--data-root',str(root),*flags],env={'PYTHONDONTWRITEBYTECODE':'1'})
def approved(root,r):
    return params(root,FLAG,r['project_id'],r['clip_id'],r['track_id'],str(r['stroke_number']),r['expected_revision'])
def inventory(root):
    out={}
    for path in root.rglob('*'):
        s=path.lstat();key=str(path.relative_to(root));assert s.st_uid==os.geteuid() and not s.st_mode&0o077
        if stat.S_ISDIR(s.st_mode):out[key]=('dir',stat.S_IMODE(s.st_mode))
        else:
            assert stat.S_ISREG(s.st_mode) and s.st_nlink==1 and s.st_size<=128*1024
            out[key]=('file',stat.S_IMODE(s.st_mode),hashlib.sha256(path.read_bytes()).hexdigest())
    return out
def safe(response,root):
    wire=response.model_dump_json()
    for private in (SECRET,PATH,COLOR,str(root),'"points"','"color"','"assetId"'):
        if private in wire:raise AssertionError('unexpected private field')
    return response
def geometry_schema(schema):
    found=[]
    def visit(x):
        if isinstance(x,dict):
            if isinstance(x.get('properties'),dict) and {'curve','curvePoints','dabCount'}<=x['properties'].keys():found.append(x)
            for v in x.values():visit(v)
        elif isinstance(x,list):
            for v in x:visit(v)
    visit(schema)
    if len(found)!=1:raise AssertionError('geometry output schema unavailable')
    return found[0]

class CustomWire(unittest.TestCase):
    def fixture(self,root,p):
        self.assertEqual(stat.S_IMODE(root.stat().st_mode),0o700)
        folder=root/'projects';folder.mkdir(mode=0o700)
        prior=folder/'prior-synthetic';prior.write_bytes(b'untouched synthetic sentinel');prior.chmod(0o600)
        path=write(folder,p['id'],p);path.chmod(0o600);return path
    def check_scope(self,tool):
        self.assertTrue(tool.annotations.read_only_hint);self.assertFalse(tool.annotations.open_world_hint)
        self.assertEqual(set(tool.input_schema['properties']),{'project_id','clip_id','track_id','stroke_number','expected_revision'})
        g=geometry_schema(tool.output_schema);props=g['properties']
        self.assertEqual(set(props['curve']['enum']),{'soft','linear','firm','custom'})
        knots=props['curvePoints'];self.assertNotIn('curvePoints',g['required'])
        self.assertEqual((knots['type'],knots['minItems'],knots['maxItems']),('array',3,3))
        self.assertEqual((knots['items']['type'],knots['items']['minimum'],knots['items']['maximum']),('integer',0,100))
    def test_custom_wire_exact_schema_geometry_scope_and_stale(self):
        with tempfile.TemporaryDirectory(prefix='cut-sdk-custom-curve-') as td:
            root=Path(td).resolve();p=doc();path=self.fixture(root,p);before=inventory(root);r=req(p)
            async def run():
                async with stdio_client(params(root)) as (rx,tx):
                    async with ClientSession(rx,tx,read_timeout_seconds=8) as c:
                        init=await c.initialize();self.assertEqual(init.protocol_version,'2025-11-25')
                        self.assertNotIn(TOOL,{t.name for t in (await c.list_tools()).tools})
                async with stdio_client(approved(root,r)) as (rx,tx):
                    async with ClientSession(rx,tx,read_timeout_seconds=8) as c:
                        init=await c.initialize();self.assertEqual(init.protocol_version,'2025-11-25')
                        tools={t.name:t for t in (await c.list_tools()).tools};self.check_scope(tools[TOOL])
                        for payload,code in ((r|{'stroke_number':2},'BRUSH_PRESSURE_NOT_APPROVED'),
                          (r|{'stroke_number':True},'INVALID_BRUSH_PRESSURE_ARGUMENTS'),(r|{'clip_id':'other'},'BRUSH_PRESSURE_NOT_APPROVED'),
                          (r|{'expected_revision':'sha256:'+'f'*64},'BRUSH_PRESSURE_NOT_APPROVED'),(r|{'path':PATH},'INVALID_BRUSH_PRESSURE_ARGUMENTS')):
                            result=safe(await c.call_tool(TOOL,payload),root);self.assertTrue(result.is_error);self.assertIn(code,result.model_dump_json())
                        result=safe(await c.call_tool(TOOL,r),root);self.assertFalse(result.is_error)
                        want={'kind':'approved_native_brush_pressure_geometry','projectId':p['id'],'clipId':'still','trackId':'v1','strokeNumber':1,
                              'revision':r['expected_revision'],'geometry':expected(),'filesVerified':False}
                        self.assertEqual(result.structured_content,want);self.assertEqual(inventory(root),before)
                        # Controlled change of the synthetic owned project prior to
                        # stale request (no user project/media). Tool may not write.
                        stale=doc();stale['clips'][0]['brushDocument']['strokes'][0]['tip']['curvePoints']=[5,55,95]
                        path.write_text(json.dumps(stale,ensure_ascii=False));changed=inventory(root)
                        self.assertNotEqual(snapshot_revision(stale),r['expected_revision'])
                        refused=safe(await c.call_tool(TOOL,r),root);self.assertTrue(refused.is_error)
                        self.assertIn('REVISION_MISMATCH',refused.model_dump_json());self.assertEqual(inventory(root),changed)
            asyncio.run(run())
            self.assertFalse((root/'media').exists())
    def test_unchanged_firm_wire_has_no_optional_curve_points(self):
        with tempfile.TemporaryDirectory(prefix='cut-sdk-firm-legacy-') as td:
            root=Path(td).resolve();p=legacy_doc();self.fixture(root,p);before=inventory(root);r=req(p)
            async def run():
                async with stdio_client(approved(root,r)) as (rx,tx):
                    async with ClientSession(rx,tx,read_timeout_seconds=8) as c:
                        await c.initialize();result=safe(await c.call_tool(TOOL,r),root)
                        self.assertFalse(result.is_error);self.assertEqual(result.structured_content['geometry'],legacy_expected())
                        self.assertNotIn('curvePoints',result.structured_content['geometry'])
            asyncio.run(run());self.assertEqual(inventory(root),before);self.assertFalse((root/'media').exists())
    def test_invalid_and_unsupported_documents_refused_without_media(self):
        async def run(root,p,code):
            r=req(p);before=inventory(root)
            async with stdio_client(approved(root,r)) as (rx,tx):
                async with ClientSession(rx,tx,read_timeout_seconds=8) as c:
                    await c.initialize();response=safe(await c.call_tool(TOOL,r),root)
                    self.assertTrue(response.is_error);self.assertIn(code,response.model_dump_json())
            self.assertEqual(inventory(root),before);self.assertFalse((root/'media').exists())
        for index,(p,code) in enumerate(invalid_cases()):
            with self.subTest(case=index),tempfile.TemporaryDirectory(prefix='cut-sdk-custom-curve-invalid-') as td:
                root=Path(td).resolve();self.fixture(root,p);asyncio.run(run(root,p,code))
