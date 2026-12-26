"""Source-only exact imported-feature and shared registration rehearsal."""
import ast
import hashlib
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
PINS={
    'exchange.py':'7f4b18b85cce5c7e4646df8b482e7c4cb8b7bf72af35b493a2a369c2633d52d3',
    'static/mogrt-inspect.js':'1a38ee396bc035e18d2573810d277e9e94a3e3f86c967917233fa49eab1593e5',
    'static/premiere-opacity-handoff.js':'0cee76c4aba4444497af18c16c2fc6d75d0927d4a61a91e3f42a8e35cf0fc716',
    'static/premiere-opacity-draft.js':'ea1589c8c8ee72b56f40eb066c42d3c1d9915561921ce3abec51c047a2a614d5',
    'static/premiere-opacity-keys-draft.js':'5b2134150777e95707c55b70fd694186a94ca5e5d579a97c1f065924f8bcfa7b',
    'static/premiere-preset-inspect.js':'41b257e11becf0d38c8cf1385c90f8b06f29e599b03842e272044d1ca5df17dd',
    'fixed_vst3_parameter_extended.py':'5d93f08c2e14a3df8d4772443578c3a5ab7fbcb062a2c978b40a08248b8e47a3',
    'mcp_fixed_vst3_extended_copy.py':'672e37ff2e4c91eb8f9768ad80d605ac8d7f24b9c94fbfbd67c3b31603063a15',
    'vst3_copy_publish.py':'e1d2f3a6e143dbd01c3bb44a5182bcd8ab308724baab1978eb04ac91ddcb73e1',
    'static/fixed-vst3-parameter.js':'99e93b683efa1350a8975eca2189832793d936b1255262b9a9f26f535f074a19',
    'psd_bottom_first_stack.py':'0e8db2236207d4e8bf7656a09b0709344156c8f67c098efc0207385eeabd09b2',
    'static/psd_bottom_first_stack.js':'c7d3e779edf436da3cf18bc79a5f402a5b8b5970d131e7bafe6bf0186b4784f1',
    'psd_bottom_first_stack.py':'0e8db2236207d4e8bf7656a09b0709344156c8f67c098efc0207385eeabd09b2',
    'psd_bottom_first_stack_opacity.py':'c66214152c5e5e06e34f7ebf79e30837fade24dd3ea1b93d2ccdcf0ce65f6d28',
    'fixed_vst3_parameter_local.py':'58fef69d577b82170bfbc9864711ffafd20d2558d058a21941ed956c3bd01069',
    'mcp_fixed_vst3_parameter_copy.py':'4ca4de51f012adba86d93931c9c41ddfaea821bd40887eed23f4f1fcbb7db20d',
    'psd_bottom_first_pair.py':'15870ea118904d8f452d457d9ba96b756c415d9c1d0c98b4ef2a7d27a4db120c',
    'mcp_approved_psd_bottom_first_pair.py':'755b744556dd1af94249f5b340fdda22f58927cfba017222b654fbcd4ee0d4f9',
}


class WaveStatic(unittest.TestCase):
    def test_exact_new_modules_and_unchanged_legacy(self):
        for path,digest in PINS.items():
            self.assertEqual(hashlib.sha256((ROOT/path).read_bytes()).hexdigest(),digest,path)

    def test_ui_asset_union_mounts_and_distinct_native_routes(self):
        server=(ROOT/'server.py').read_text();html=(ROOT/'static/index.html').read_text()
        editor=(ROOT/'static/editor.js').read_text()
        assignment=next(n for n in ast.parse(server).body if isinstance(n,ast.Assign)
                        and any(isinstance(t,ast.Name) and t.id=='UI_ASSETS' for t in n.targets))
        assets=ast.literal_eval(assignment.value)
        for script,mount in (('premiere-opacity-handoff.js','CutStudioPremiereOpacityHandoff'),
                             ('premiere-opacity-draft.js','CutStudioPremiereOpacityDraft'),
                             ('premiere-opacity-keys-draft.js','CutStudioPremiereOpacityKeysDraft'),
                             ('psd_bottom_first_pair.js','CutStudioPSDBottomFirstPair'),
                             ('psd_bottom_first_stack.js','CutStudioPSDBottomFirstStack'),
                             ('mogrt-inspect.js','CutStudioMogrtText')):
            self.assertIn(script,assets);self.assertEqual(html.count('src="/'+script+'"'),1)
            self.assertEqual(editor.count(mount+'?.mount('),1)
        for id_ in ('premiere-opacity-handoff-open','premiere-opacity-draft-open','premiere-opacity-keys-draft-open'):
            self.assertEqual(html.count('id="'+id_+'"'),1)
        self.assertEqual(server.count("if self.path=='/api/psd/export-bottom-first-pair':"),1)
        self.assertEqual(server.count("if self.path=='/api/psd/export-bottom-first-raster-stack':"),1)
        self.assertEqual(server.count("if self.path=='/api/psd/export-bottom-first-raster-stack-opacity':"),1)
        for path,module in (('pair','psd_bottom_first_pair'),('raster-stack','psd_bottom_first_stack')):
            block=server.split("if self.path=='/api/psd/export-bottom-first-"+path+"':",1)[1].split('if self.path==',1)[0]
            self.assertIn(module+'.dispatch_export',block)
        self.assertEqual(server.count("if self.path=='/api/assets/fixed-vst3-parameter-gain-extended':"),1)
        self.assertEqual(server.count("if self.path=='/api/assets/fixed-vst3-parameter-gain':"),1)

    def test_complete_exclusive_flag_union(self):
        names={'--approve-fixed-vst3-extended-copy','--approve-psd-bottom-first-preview',
               '--approve-psd-bottom-first-export','--approve-mlt-elementary-plan',
               '--approve-fixed-vst3-parameter-copy','--approve-fixed-vst3-copy'}
        fixture=ast.parse((ROOT/'qa/test_mcp_capability_report.py').read_text())
        self.assertTrue(any(isinstance(n,ast.Set) and names<={x.value for x in n.elts if isinstance(x,ast.Constant)}
                            for n in ast.walk(fixture)))
        product=ast.parse((ROOT/'cutstudio_mcp.py').read_text())
        server=next(n for n in product.body if isinstance(n,ast.FunctionDef) and n.name=='create_server')
        branch=next(n for n in server.body if isinstance(n,ast.If) and ast.unparse(n.test)=='allow_fixed_vst3_extended_copy')
        self.assertEqual([n.name for n in branch.body if isinstance(n,ast.FunctionDef)],['apply_approved_fixed_vst3_extended_copy'])
        self.assertIsInstance(branch.body[-1],ast.Return)
