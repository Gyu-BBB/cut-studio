"""Real SDK locale query and exact, bounded protocol."""
import asyncio,json,sys,tempfile,unittest
from pathlib import Path
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client,PRIVATE_PATH
from mcp_locale_catalog import get_native_locale
TOOL='get_native_locale'
async def sdk(root,negative=False):
    async with stdio_client(parameters(root,'--enable-locale-catalog')) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=8) as client:
            await client.initialize()
            tools={t.name:t for t in (await client.list_tools()).tools}
            assert tools[TOOL].annotations.read_only_hint and not tools[TOOL].annotations.open_world_hint
            reports=[]
            for language in ['ko','en']:
                r=await client.call_tool(TOOL,{'language':language})
                assert not r.is_error,r
                reports.append(r.structured_content)
            if negative:
                for args in ({'language':'jp'},{'language':'en','path':PRIVATE_PATH},{'language':{'path':PRIVATE_PATH}},{}):
                    r=await client.call_tool(TOOL,args)
                    assert r.is_error and PRIVATE_PATH not in r.model_dump_json(),r
            return reports

class LocaleQA(unittest.TestCase):
    def test_native_metadata(self):
        ko,en=map(get_native_locale,['ko','en'])
        self.assertEqual(ko['defaultLanguage'],'ko')
        self.assertEqual(ko['supportedLanguages'],['ko','en'])
        self.assertEqual([x['id'] for x in ko['labels']],[x['id'] for x in en['labels']])
        self.assertEqual([r['label'] for r in ko['labels'] if r['id']=='language'],['언어'])
        self.assertEqual([r['label'] for r in en['labels'] if r['id']=='language'],['Language'])
    def test_sdk_opt_in_and_strict(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'projects').mkdir(mode=0o700)
            async def run():
                async with stdio_client(parameters(root)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                        await client.initialize()
                        assert TOOL not in {t.name for t in (await client.list_tools()).tools}
                return await sdk(root,True)
            for r in asyncio.run(run()):
                self.assertFalse(r['readsLivePreferences'])
                self.assertFalse(r['changesPreferences'])
            self.assertEqual(list(root.iterdir()),[root/'projects'])
if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser':print(json.dumps(asyncio.run(sdk(Path(sys.argv[2]))),ensure_ascii=False))
    else:unittest.main()
