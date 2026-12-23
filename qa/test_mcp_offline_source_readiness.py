"""Actual native source CLI + official local MCP SDK (no archive execution)."""
import asyncio
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,PRIVATE_PATH,ROOT,stdio_client
import offline_source_package as package

TOOL='get_approved_offline_source_readiness'
FLAG='--approve-offline-source-readiness'
TOKEN='a'*32


class OfflineReadinessQA(unittest.TestCase):
    def test_exact_native_cli_build_check_and_sdk_read_only(self):
        root=Path(self.enterContext(tempfile.TemporaryDirectory()))
        (root/'projects').mkdir(mode=0o700)
        stage=root/'mcp-media-import';stage.mkdir(mode=0o700)
        p=stage/(TOKEN+'.zip')
        def cli(op):
            result=subprocess.run([sys.executable,'-B',str(ROOT/'offline_source_package.py'),op,str(p)],
                                  capture_output=True,text=True,timeout=90,check=True)
            return json.loads(result.stdout)
        made=cli('build');checked=cli('check')
        self.assertEqual(made['files'],checked['files'])
        self.assertEqual(checked['format'],package.FORMAT)
        self.assertFalse(checked['bundledRuntime'])
        p.chmod(0o600);raw=p.read_bytes();digest=sha256(raw).hexdigest()
        self.assertLess(len(raw),8*1024**2)
        manifest,files=package.checked(p)
        expected={'kind':'approved_offline_source_readiness','sourceFormat':2,
                  'sourceFiles':checked['files'],'fixedWorkerSources':len(package.NATIVE_SOURCES),
                  'nativeDataAdapters':sum(helper in files for helper in package.NATIVE_ADAPTERS.values()),
                  'archiveIntegrityVerified':True,'currentCommittedTreeMatched':True,
                  'publisherSignatureVerified':False,'bundledRuntime':False,'installed':False,
                  'runtimeTested':False,'requiresPython310Plus':True,'requiresPreparedFFmpegFFprobe':True,
                  'optionalNodeForDataAdapters':True,'optionalCompilerForNativeImageWorker':True}
        async def verify():
            async with stdio_client(parameters(root)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    self.assertNotIn(TOOL,{x.name for x in (await c.list_tools()).tools})
            async with stdio_client(parameters(root,FLAG,TOKEN,digest)) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize()
                    tools={t.name:t for t in (await c.list_tools()).tools}
                    self.assertTrue(tools[TOOL].annotations.read_only_hint)
                    self.assertFalse(tools[TOOL].annotations.open_world_hint)
                    r=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    self.assertFalse(r.is_error,r)
                    self.assertEqual(r.structured_content,expected)
                    for private in (TOKEN,digest,str(p),manifest['revision'],'server.py','OFFLINE_SOURCE_MANIFEST.json'):
                        self.assertNotIn(private,r.model_dump_json())
                    for args,code in (({'approval_id':'b'*32},'OFFLINE_SOURCE_NOT_APPROVED'),
                                      ({'approval_id':TOKEN,'path':PRIVATE_PATH},'INVALID_OFFLINE_SOURCE_ARGUMENTS')):
                        r=await c.call_tool(TOOL,args);self.assertTrue(r.is_error,r)
                        self.assertIn(code,r.model_dump_json());self.assertNotIn(PRIVATE_PATH,r.model_dump_json())
                    p.write_bytes(raw+b'x')
                    r=await c.call_tool(TOOL,{'approval_id':TOKEN});self.assertIn('OFFLINE_SOURCE_DIGEST_MISMATCH',r.model_dump_json())
            p.write_bytes(raw)
            # Self-consistent but not committed-tree source ZIP must be refused;
            # this demonstrates no arbitrary code archive can pass on its own manifest.
            forged=root/'forged.zip'
            changed=dict(files)
            changed['server.py']+=b'\n# Synthetic mutation; never execute.\n'
            metadata={**manifest,'files':{k:package.sha(v) for k,v in changed.items() if k!=package.MANIFEST}}
            changed[package.MANIFEST]=json.dumps(metadata).encode('utf-8')
            with zipfile.ZipFile(p) as original,zipfile.ZipFile(forged,'w') as target:
                for info in original.infolist():
                    target.writestr(info,changed[info.filename])
            package.checked(forged)
            fake=forged.read_bytes();forged.unlink();p.write_bytes(fake)
            async with stdio_client(parameters(root,FLAG,TOKEN,sha256(fake).hexdigest())) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize();r=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    self.assertTrue(r.is_error,r);self.assertIn('OFFLINE_SOURCE_COMMITTED_TREE_MISMATCH',r.model_dump_json())
            p.write_bytes(b'not a source archive')
            async with stdio_client(parameters(root,FLAG,TOKEN,sha256(p.read_bytes()).hexdigest())) as (recv,send):
                async with ClientSession(recv,send,read_timeout_seconds=10) as c:
                    await c.initialize();r=await c.call_tool(TOOL,{'approval_id':TOKEN})
                    self.assertTrue(r.is_error,r);self.assertIn('OFFLINE_SOURCE_INVALID_OR_UNAVAILABLE',r.model_dump_json())
            p.write_bytes(raw)
        asyncio.run(verify())
        self.assertEqual(p.read_bytes(),raw)
        self.assertEqual(sorted(x.name for x in root.iterdir()),['mcp-media-import','projects'])
        self.assertFalse(list((root/'projects').iterdir()))


if __name__=='__main__':unittest.main()
