"""PST-05 redacted exact native declaration parity via official SDK."""
import asyncio,hashlib,json,sys,tempfile,unittest
from pathlib import Path
from pydantic import TypeAdapter
from mcp_capability_report import CapabilityReport,capability_report
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client
from qa.test_mogrt_inspect import samples,container
from mcp_mogrt_declarations import assess

TOKEN='b'*32
FLAG='--approve-mogrt-declarations'
TOOL='get_approved_mogrt_declarations'
def fixture():
    d=samples()|{'apiVersion':'1.7','capsuleName':'Private sample'}
    base=d['clientControls'][0]
    d['clientControls'].append({'type':4,'id':'opaque','uiName':base['uiName'],'value':[.2,.6,.8,1]})
    d['clientControls'].append({'type':4,'id':'alpha','uiName':base['uiName'],'value':[.2,.6,.8,.2]})
    d['clientControls'].append(base|{'id':'too-long','value':{'strDB':[{'localeString':'en_US','str':'😀'*121}]}})
    return d
RAW=container(fixture())

def seed(root,data=RAW):
    for name in ('projects','mcp-media-import'):(root/name).mkdir(mode=0o700,exist_ok=True)
    path=root/'mcp-media-import'/(TOKEN+'.mogrt')
    path.write_bytes(data);path.chmod(0o600)
    return path

def scoped(root,data=RAW):
    return parameters(root,FLAG,TOKEN,hashlib.sha256(data).hexdigest())

async def bridge(root):
    path=seed(root)
    async with stdio_client(scoped(root)) as (r,w):
        async with ClientSession(r,w,read_timeout_seconds=10) as c:
            await c.initialize()
            result=await c.call_tool(TOOL,{'approval_id':TOKEN})
            if result.is_error:raise RuntimeError(result)
            assert path.read_bytes()==RAW
            return result.structured_content

class MogrtDeclarationsQA(unittest.TestCase):
    def test_exact_sdk_scope_redaction(self):
        async def run():
            root=Path(self.enterContext(tempfile.TemporaryDirectory()));path=seed(root)
            async with stdio_client(parameters(root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize();default={t.name for t in (await c.list_tools()).tools}
                    self.assertNotIn(TOOL,default)
            async with stdio_client(scoped(root)) as (r,w):
                async with ClientSession(r,w,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertEqual(set(tools),default|{TOOL});self.assertTrue(tools[TOOL].annotations.read_only_hint)
                    for args,err in (({'approval_id':'e'*32},'MOGRT_DECLARATIONS_NOT_APPROVED'),
                                     ({'approval_id':TOKEN,'path':'private.mogrt'},'INVALID_MOGRT_DECLARATIONS_ARGUMENTS')):
                        result=await c.call_tool(TOOL,args);self.assertTrue(result.is_error);self.assertIn(err,result.model_dump_json())
                    path.write_bytes(RAW+b'x')
                    result=await c.call_tool(TOOL,{'approval_id':TOKEN});self.assertTrue(result.is_error)
                    self.assertIn('MOGRT_DECLARATIONS_DIGEST_MISMATCH',result.model_dump_json())
                    path.write_bytes(RAW)
                    result=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    self.assertFalse(result.is_error,result)
                    self.assertEqual(result.structured_content,{'kind':'mogrt_declaration_assessment','apiVersion':'1.7',
                        'controlCount':6,'nativePlainTitleCount':1,'opaqueSwatchCount':1,'unsupportedControlCount':1,
                        'sliderCount':1,'declaredFontCount':1,'declaredEffectCount':1,'declaredFileTypeCount':1,
                        'declaredRendererCount':1,'directCompatibility':'unsupported','executionAttempted':False,'projectWritten':False})
                    for private in ('Private','Hello','Sample Font','Sample Blur','opaque','#3399cc',str(root)):
                        if private=='opaque':continue # typed key contains the word
                        self.assertNotIn(private,result.model_dump_json())
            self.assertEqual(path.read_bytes(),RAW);self.assertEqual(list(path.parent.iterdir()),[path])
            self.assertEqual(list((root/'projects').iterdir()),[])
        asyncio.run(run())

    def test_bad_archive_and_js_native_text_limits(self):
        from mcp_mogrt_declarations import native_text_eligible
        for value,expected in [('😀'*120,True),('😀'*121,False),('\ufeff',False),('\u202eX',False),
                               ('A\r\nB',True),('A\vB',False),('A\n'*16,False)]:
            self.assertEqual(native_text_eligible(value),expected)
        for data in (b'not a zip',container(fixture()|{'authorApp':'ppro'}),container(fixture()|{'apiVersion':'2.0'})):
            with self.assertRaises(ValueError):assess(data)

    def test_catalog(self):
        row=next(x for x in TypeAdapter(CapabilityReport).validate_python(capability_report())['availableModes'] if x['startupFlag']==FLAG)
        self.assertEqual(row['additionalTools'],[TOOL]);self.assertTrue(row['opensMedia'])

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser-bridge':print(json.dumps(asyncio.run(bridge(Path(sys.argv[2])))))
    else:unittest.main()
