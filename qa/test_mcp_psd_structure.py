"""XCH-10 synthetic PSD structural markers with exact SDK read boundary."""
import asyncio,hashlib,json,struct,sys,tempfile,unittest
from pathlib import Path
from pydantic import TypeAdapter
from mcp_capability_report import CapabilityReport,capability_report
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client
from qa.test_psd_structure_inventory import document,tagged
from mcp_psd_structure import assess
from mcp_read_store import ReadFault

TOKEN='c'*32
FLAG='--approve-psd-structure'
TOOL='get_approved_psd_structure'
def fixture():
    text=tagged(b'TySh',b'\0\1'+bytes(48)+b'\0\x32\0\0\0\x10'+b'private dummy text')
    smart=tagged(b'SoLd',b'soLD'+struct.pack('>II',4,16)+b'private dummy linked name')
    vector=tagged(b'vmsk',struct.pack('>II',3,0))
    return document((text,smart,vector))
RAW=fixture()

def seed(root,data=RAW):
    for name in ('projects','mcp-media-import'):(root/name).mkdir(mode=0o700,exist_ok=True)
    path=root/'mcp-media-import'/(TOKEN+'.psd')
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

class PSDStructureQA(unittest.TestCase):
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
                    for args,err in (({'approval_id':'e'*32},'PSD_STRUCTURE_NOT_APPROVED'),
                                     ({'approval_id':TOKEN,'path':'private.psd'},'INVALID_PSD_STRUCTURE_ARGUMENTS')):
                        result=await c.call_tool(TOOL,args);self.assertTrue(result.is_error);self.assertIn(err,result.model_dump_json())
                    path.write_bytes(RAW+b'x')
                    result=await c.call_tool(TOOL,{'approval_id':TOKEN});self.assertTrue(result.is_error)
                    self.assertIn('PSD_STRUCTURE_DIGEST_MISMATCH',result.model_dump_json())
                    path.write_bytes(RAW)
                    result=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    self.assertFalse(result.is_error,result)
                    self.assertEqual(result.structured_content,{'kind':'psd_structure_assessment','scope':'primary_checked',
                        'layersChecked':1,'counts':{'text':1,'smartObject':1,'rasterMask':0,'vectorMask':1},
                        'editableImportBlocked':True,'compositePotentiallyAvailable':True,
                        'projectWritten':False,'externalDereferenceAttempted':False,'adobeHostVerified':False})
                    for private in ('private dummy','TySh','SoLd',str(root)):
                        self.assertNotIn(private,result.model_dump_json())
            self.assertEqual(path.read_bytes(),RAW);self.assertEqual(list(path.parent.iterdir()),[path])
            self.assertEqual(list((root/'projects').iterdir()),[])
        asyncio.run(run())

    def test_scope_and_bounded_refusal(self):
        self.assertEqual(assess(document((tagged(b'Txt2',b'unknown'),)))['scope'],'partial')
        self.assertEqual(assess(document())['counts'],dict.fromkeys(['text','smartObject','rasterMask','vectorMask'],0))
        self.assertFalse(assess(document())['editableImportBlocked'])
        for data in (b'not PSD',RAW[:50],document(count=17),RAW[:22]+b'\0\x10'+RAW[24:],RAW[:4]+b'\0\x02'+RAW[6:]):
            with self.assertRaises(ReadFault):assess(data)

    def test_catalog(self):
        row=next(x for x in TypeAdapter(CapabilityReport).validate_python(capability_report())['availableModes'] if x['startupFlag']==FLAG)
        self.assertEqual(row['additionalTools'],[TOOL]);self.assertTrue(row['opensMedia'])

if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser-bridge':print(json.dumps(asyncio.run(bridge(Path(sys.argv[2])))))
    else:unittest.main()
