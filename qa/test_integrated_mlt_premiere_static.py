"""Static combined catalog, dispatch and native route compatibility rehearsal."""
import ast
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
FLAGS={'--approve-psd-bottom-first-preview','--approve-psd-bottom-first-export','--approve-mlt-elementary-plan','--approve-mlt-native-profile-plan'}


def tree(name):
    return ast.parse((ROOT/name).read_text())


def named_assignment(root,name):
    return next(n.value for n in root.body if isinstance(n,ast.Assign) and
                any(isinstance(t,ast.Name) and t.id==name for t in n.targets))


def named_function(root,name):
    return next(n for n in root.body if isinstance(n,ast.FunctionDef) and n.name==name)


class CombinedStatic(unittest.TestCase):
    def test_full_argparse_catalog_and_scope_union(self):
        report=tree('mcp_capability_report.py')
        # Evaluate only the literal static tuple, replacing its two named
        # string constants, never importing SDK or product runtime.
        class Constants(ast.NodeTransformer):
            def visit_Name(self,node):
                if node.id in ('FLAG','TOOL'):
                    return ast.copy_location(ast.Constant(ast.literal_eval(named_assignment(report,node.id))),node)
                return node
        modes=ast.literal_eval(Constants().visit(named_assignment(report,'MODES')))
        rows={row[0]:row for row in modes};self.assertEqual(len(rows),len(modes))
        product=tree('cutstudio_mcp.py');parser=named_function(product,'build_argument_parser')
        flags=[ast.literal_eval(n.args[0]) for n in ast.walk(parser) if isinstance(n,ast.Call)
               and isinstance(n.func,ast.Attribute) and isinstance(n.func.value,ast.Name)
               and n.func.value.id=='modes' and n.func.attr=='add_argument']
        self.assertEqual(len(flags),len(set(flags)));self.assertEqual(set(flags),set(rows))
        self.assertTrue(FLAGS<=set(rows))
        self.assertEqual(rows['--approve-mlt-elementary-plan'][1:5],(('get_approved_mlt_elementary_plan',),'read_only',True,False))
        self.assertEqual(rows['--approve-mlt-native-profile-plan'][1:5],(('get_approved_mlt_native_profile_plan',),'read_only',True,False))
        self.assertEqual(rows['--approve-psd-bottom-first-preview'][1],('preview_approved_psd_bottom_first_pair',))
        self.assertEqual(rows['--approve-psd-bottom-first-export'][1],('export_approved_psd_bottom_first_pair',))
        test=tree('qa/test_mcp_capability_report.py')
        # Every selected mode's test expectation explicitly includes the
        # complete independent branch union, plus all prior modes.
        scope=next(n for n in ast.walk(test) if isinstance(n,ast.Set) and FLAGS <=
                   {x.value for x in n.elts if isinstance(x,ast.Constant)})
        self.assertTrue(FLAGS<=ast.literal_eval(scope))
        main=named_function(product,'main')
        for label,call in [('approve_psd_bottom_first_preview','create_psd_bottom_first_pair_server'),
                           ('approve_mlt_elementary_plan','create_mlt_elementary_plan_server'),
                           ('approve_mlt_native_profile_plan','create_mlt_native_profile_plan_server')]:
            gate=next(n for n in main.body if isinstance(n,ast.If) and label in ast.unparse(n.test))
            self.assertIsInstance(gate.body[-1],ast.Return)
            self.assertEqual(ast.literal_eval(gate.body[-1].value),0)
            body=ast.unparse(gate);self.assertIn(call+'(store).run(transport=',body)
            self.assertTrue(any(isinstance(n,ast.Try) and any(ast.unparse(x)=='store.close()' for x in n.finalbody) for n in gate.body))
        self.assertNotIn('get_approved_mlt_elementary_plan',ast.literal_eval(named_assignment(report,'DEFAULT_TOOLS')))
        self.assertNotIn('get_approved_mlt_native_profile_plan',ast.literal_eval(named_assignment(report,'DEFAULT_TOOLS')))
        self.assertNotIn('preview_approved_psd_bottom_first_pair',ast.literal_eval(named_assignment(report,'DEFAULT_TOOLS')))
        routing=ast.literal_eval(named_assignment(tree('mcp_feature_routing.py'),'ROUTE_GROUPS'))
        self.assertIn('approve-mlt-elementary-plan',routing['QA'][4].split())
        self.assertIn('approve-mlt-native-profile-plan',routing['QA'][4].split())
        self.assertIn('approve-psd-bottom-first-preview',routing['XCH'][9].split())
        self.assertIn('approve-psd-bottom-first-export',routing['XCH'][9].split())

    def test_integrated_native_routes_no_cross_dispatch(self):
        source=(ROOT/'server.py').read_text()
        self.assertEqual(source.count("if self.path=='/api/exchange/premiere-declared-clock/preview':"),1)
        self.assertEqual(source.count("if self.path=='/api/exchange/mlt-elementary/inspect':"),1)
        self.assertEqual(source.count("if self.path=='/api/exchange/mlt-elementary/preview':"),1)
        for path,required in (('premiere-declared-clock/preview','premiere_declared_clock_plan.preview_request'),
                              ('mlt-elementary/inspect','mlt.inspect'),('mlt-elementary/preview','mlt.preview')):
            block=source.split("if self.path=='/api/exchange/"+path+"':",1)[1].split('if self.path==',1)[0]
            self.assertIn(required,block);self.assertNotIn('write_json',block)
            if path!='mlt-elementary/preview':self.assertNotIn('read_asset',block)
        block=source.split("if self.path=='/api/exchange/mlt-elementary/preview':",1)[1].split('if self.path==',1)[0]
        self.assertIn('mlt.stream_probe(path,FFPROBE,deadline)',block)
        self.assertIn('mlt.packet_probe(path,FFPROBE,deadline)',block)

    def test_explicit_native_premiere_draft_route_and_ui_union(self):
        source=(ROOT/'server.py').read_text();tree_=ast.parse(source)
        assignment=named_assignment(tree_,'UI_ASSETS')
        self.assertIn('premiere-declared-draft.js',ast.literal_eval(assignment))
        for path in ('/api/exchange/premiere-declared-clock/preview','/api/exchange/premiere-declared-clock/native-draft-describe','/api/exchange/premiere-declared-clock/native-draft-preview','/api/exchange/premiere-declared-clock/native-draft-confirm'):
            self.assertEqual(source.count("'"+path+"'"),1,path)
        self.assertEqual((ROOT/'static/index.html').read_text().count('src="/premiere-declared-draft.js"'),1)
        exchange=(ROOT/'static/exchange.js').read_text()
        self.assertEqual(exchange.count('CutStudioPremiereDeclaredDraft?.mount('),1)
        self.assertIn("confirmed=self.path.endswith('-confirm')",source)
