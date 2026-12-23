"""Real native private assembly + exact SDK readiness; no runtime launch."""
import asyncio
import hashlib
import json
from pathlib import Path
import unittest

from check_runtime_manifest_native import check
from offline_local_assembler import assemble
import offline_source_package as source
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,ROOT,stdio_client

TOKEN='a'*32;FLAG='--approve-offline-assembly-readiness';TOOL='get_approved_offline_assembly_readiness'

def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()

class OfflineAssemblyQA(unittest.TestCase):
    def test_real_assembly_sdk_hash_parity(self):
        def run(scratch,bundle,doc):
            root=scratch/'data';root.mkdir(mode=0o700);(root/'projects').mkdir(mode=0o700)
            stage=root/'mcp-media-import';stage.mkdir(mode=0o700);output=stage/(TOKEN+'.assembly')
            zip_path=scratch/'source.zip';source.build(ROOT,zip_path)
            manifest=scratch/'manifest.json';manifest.write_text(json.dumps(doc,sort_keys=True))
            receipt=assemble(zip_path,sha(zip_path),bundle,manifest,sha(manifest),output,approve_local_only=True)
            digest=sha(output/'ASSEMBLY.json')
            sm,files=source.checked(zip_path)
            expected={'kind':'approved_offline_assembly_readiness','sourceFiles':len(files)-1,'runtimeFiles':receipt['runtime_static_receipt']['pinned_files'],'machOFiles':receipt['runtime_static_receipt']['mach_o_files'],'receiptStaticEdges':receipt['runtime_static_receipt']['static_edges'],'components':receipt['runtime_static_receipt']['components'],'fileInventoryVerified':True,'currentCommittedTreeMatched':True,'nativeStaticReceiptMatched':True,'staticClosureReverified':False,'runtimeExecuted':False,'independentRuntimeVerified':False,'redistributionRightsVerified':False,'publisherSignatureVerified':False}
            async def exercise():
                async with stdio_client(parameters(root)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=30) as client:
                        await client.initialize();self.assertNotIn(TOOL,{x.name for x in (await client.list_tools()).tools})
                async with stdio_client(parameters(root,FLAG,TOKEN,digest)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=30) as client:
                        await client.initialize();tools={x.name:x for x in (await client.list_tools()).tools};self.assertEqual(set(tools),{TOOL})
                        self.assertTrue(tools[TOOL].annotations.read_only_hint);self.assertFalse(tools[TOOL].annotations.open_world_hint)
                        async def call(args={'approval_id':TOKEN}):return await client.call_tool(TOOL,args)
                        r=await call();self.assertFalse(r.is_error,r);self.assertEqual(r.structured_content,expected)
                        for value in (TOKEN,digest,str(output),sm['revision'],'runtime/bin','SOURCE.zip'):
                            self.assertNotIn(value,r.model_dump_json())
                        for args,code in (({'approval_id':'b'*32},'OFFLINE_ASSEMBLY_NOT_APPROVED'),({'approval_id':TOKEN,'path':'/private/test'},'INVALID_OFFLINE_ASSEMBLY_ARGUMENTS')):
                            r=await call(args);self.assertTrue(r.is_error,r);self.assertIn(code,r.model_dump_json());self.assertNotIn('/private/test',r.model_dump_json())
                        # Any changed runtime artifact or app file invalidates exact inventory.
                        for target in (output/'runtime/lib/libleaf.dylib',output/'app/server.py',output/'ASSEMBLY.json'):
                            original=target.read_bytes();target.write_bytes(original+b'x')
                            r=await call();self.assertTrue(r.is_error,r);self.assertIn('OFFLINE_ASSEMBLY_INVALID_OR_CHANGED',r.model_dump_json());target.write_bytes(original)
                        rogue=output/'runtime/rogue';rogue.write_bytes(b'never approved');rogue.chmod(0o600)
                        r=await call();self.assertTrue(r.is_error,r);rogue.unlink()
                        target=output/'runtime/lib/libleaf.dylib';back=target.with_suffix('.backup');target.rename(back);target.symlink_to(back)
                        r=await call();self.assertTrue(r.is_error,r);target.unlink();back.rename(target)
                        r=await call();self.assertFalse(r.is_error,r);self.assertEqual(r.structured_content,expected)
            asyncio.run(exercise())
            self.assertEqual(sha(output/'ASSEMBLY.json'),digest);self.assertFalse(list((root/'projects').iterdir()))
        check(run)

if __name__=='__main__':unittest.main()
