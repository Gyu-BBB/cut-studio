"""Opt-in read-only native effect panel search: real local SDK."""
import asyncio
import json
from pathlib import Path
import sys
import tempfile
import unittest
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession, stdio_client, project, write, SECRET, PRIVATE_PATH
from mcp_effect_browser import search_native_effects

TOOL='search_native_effects'
FLAG='--enable-effect-browser'
BASE={'language':'ko','query':'','declared_favorites':['highlightGlow','chromaKey'],'favorites_only':False}

async def sdk(root,requests,negative=False):
    async with stdio_client(parameters(root,FLAG)) as (recv,send):
        async with ClientSession(recv,send,read_timeout_seconds=8) as client:
            await client.initialize()
            tools={t.name:t for t in (await client.list_tools()).tools}
            assert TOOL in tools and all(t.annotations.read_only_hint for t in tools.values())
            assert not tools[TOOL].annotations.open_world_hint
            assert 'search_native_commands' not in tools
            reports=[]
            for req in requests:
                result=await client.call_tool(TOOL,req)
                assert not result.is_error,result
                assert SECRET not in result.model_dump_json() and PRIVATE_PATH not in result.model_dump_json()
                reports.append(result.structured_content)
            if negative:
                for req in (BASE|{'query':{'path':PRIVATE_PATH}},BASE|{'query':'x'*97},
                    BASE|{'declared_favorites':['highlightGlow','highlightGlow']},
                    BASE|{'declared_favorites':['unknownExternalPlugin']},BASE|{'favorites_only':1},
                    BASE|{'language':'jp'},BASE|{'live_path':PRIVATE_PATH}):
                    r=await client.call_tool(TOOL,req)
                    assert r.is_error,r
                    assert PRIVATE_PATH not in r.model_dump_json()
            return reports


class EffectBrowser(unittest.TestCase):
    def test_native_compact_aliases_and_favorites(self):
        search=lambda **kw: search_native_effects(**(BASE|kw))['results']
        self.assertEqual(search(query='ＨＩＧＨＬＩＧＨＴＧＬＯＷ'),
          [{'type':'highlightGlow','label':'하이라이트 글로우','favorite':True}])
        self.assertEqual(search(query='green-screen',language='en'),
          [{'type':'chromaKey','label':'Chroma key','favorite':True}])
        self.assertEqual(search(query='bloom',declared_favorites=[],favorites_only=True),[])
        self.assertEqual(search(query='bloom',declared_favorites=[],language='en'),
          [{'type':'highlightGlow','label':'Highlight glow','favorite':False}])
        self.assertEqual([r['type'] for r in search(favorites_only=True)],['highlightGlow','chromaKey'])
        self.assertEqual(search(query=SECRET),[])
        self.assertEqual(len(search()),19)

    def test_real_sdk_and_no_project_or_preferences_access(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);projects=root/'projects';projects.mkdir(mode=0o700)
            file=write(projects,'sentinel',project('sentinel'));before=file.read_bytes()
            async def run():
                async with stdio_client(parameters(root)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                        await client.initialize()
                        assert TOOL not in {t.name for t in (await client.list_tools()).tools}
                return await sdk(root,[BASE,BASE|{'favorites_only':True},BASE|{'query':SECRET}],True)
            reports=asyncio.run(run())
            for r in reports:
                self.assertFalse(r['readsLivePreferences']);self.assertFalse(r['appliesEffects'])
                self.assertTrue(r['declaredFavoritesOnly'])
            self.assertEqual(reports[-1]['results'],[])
            self.assertEqual(file.read_bytes(),before)
            self.assertEqual(list(root.iterdir()),[projects])


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--browser':
        print(json.dumps(asyncio.run(sdk(Path(sys.argv[2]),json.load(sys.stdin))),ensure_ascii=False))
    else:unittest.main()
