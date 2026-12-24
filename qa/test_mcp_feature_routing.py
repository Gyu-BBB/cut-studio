"""Feature ID routing is an inventory, not authorization or proof of full parity."""
import ast,asyncio,collections,json,re,tempfile,unittest,zipfile
from pathlib import Path
import xml.etree.ElementTree as ET
from pydantic import TypeAdapter
from test_mcp_approved_copy import parameters
from test_mcp_readonly import ClientSession,stdio_client,PRIVATE_PATH
from cutstudio_mcp import startup_mode_arguments,build_argument_parser
from mcp_capability_report import MODES,DEFAULT_TOOLS,FLAG
from mcp_feature_routing import (FEATURES,ROUTES,UNLINKED,FeatureRoutingList,FeatureRoutingResult,
    feature_index,feature_route)
ROOT=Path(__file__).resolve().parents[1]
class FeatureRoutingQA(unittest.TestCase):
    def test_static_spec_ids_modes_and_actual_parser_fields(self):
        ns={'x':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
        with zipfile.ZipFile(ROOT/'docs/컷 스튜디오 기능명세서.xlsx') as archive:
            rows=ET.fromstring(archive.read('xl/worksheets/sheet2.xml')).findall('x:sheetData/x:row',ns)
        ids=set()
        for row in rows:
            for cell in row:
                if re.fullmatch(r'B\d+',cell.attrib['r']):
                    text=cell.findtext('x:v',namespaces=ns)
                    if text and re.fullmatch(r'[A-Z]{2,3}-\d{2}',text):ids.add(text)
        self.assertEqual(ids,set(FEATURES));self.assertEqual(len(ids),188)
        self.assertEqual(set(ROUTES),ids)
        d=startup_mode_arguments()
        declarations={r[0]:r for r in MODES}
        parser=build_argument_parser()
        parsed_actions={flag:a for a in parser._actions for flag in a.option_strings}
        tree=ast.parse((ROOT/'cutstudio_mcp.py').read_text())
        tool_declarations={node.name for node in ast.walk(tree) if isinstance(node,(ast.FunctionDef,ast.AsyncFunctionDef)) and
                           any(isinstance(d,ast.Call) and isinstance(d.func,ast.Attribute) and d.func.attr=='tool' for d in node.decorator_list)}
        index=TypeAdapter(FeatureRoutingList).validate_python(feature_index())
        self.assertEqual(collections.Counter(x['coverage'] for x in index['features']),{'partial':186,'unlinked':2})
        for feat in ids:
            result=TypeAdapter(FeatureRoutingResult).validate_python(feature_route(feat,d))
            self.assertFalse(result['grantsApproval']);self.assertNotEqual(result['coverage'],'full')
            self.assertEqual(bool(result['routes']),feat not in UNLINKED)
            for route in result['routes']:
                flag=route['startupFlag']
                self.assertTrue(set(route['tools'])<=tool_declarations)
                if flag is None:
                    self.assertTrue(set(route['tools'])<=set(DEFAULT_TOOLS));continue
                row=declarations[flag];action=parsed_actions[flag]
                self.assertEqual(route['tools'],list(row[1]))
                self.assertEqual(route['requiresExactOperatorApproval'],row[3])
                self.assertEqual(route['opensMedia'],row[4])
                self.assertEqual(route['startupArguments'],([] if action.nargs==0 else list(action.metavar) if isinstance(action.metavar,tuple) else [action.metavar]))
        self.assertEqual(feature_route('MED-11',d)['routes'][0]['startupFlag'],'--enable-analysis-window')
        self.assertEqual(feature_route('MSK-05',d)['routes'][0]['startupArguments'],['APPROVAL_ID','PROJECT_ID','REVISION','RECORD_SHA256'])
        self.assertEqual(feature_route('XCH-04',d)['routes'][0]['startupFlag'],'--approve-premiere-native-inventory')
        with self.assertRaisesRegex(ValueError,'UNKNOWN_FEATURE_ID'):feature_route('ZZ-99',d)
        with self.assertRaisesRegex(ValueError,'STALE_FEATURE_ROUTING'):feature_route('UI-02',{})
    def test_real_sdk_lookup_and_actual_mode_inventory(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            for sub in ('projects','media','mcp-media-import'):(root/sub).mkdir(mode=0o700)
            async def inventory(*flags):
                async with stdio_client(parameters(root,*flags)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                        await client.initialize()
                        return {t.name:t for t in (await client.list_tools()).tools}
            async def run():
                default=await inventory()
                self.assertNotIn('get_feature_mcp_route',default)
                async with stdio_client(parameters(root,FLAG)) as (recv,send):
                    async with ClientSession(recv,send,read_timeout_seconds=8) as client:
                        await client.initialize()
                        tools={t.name:t for t in (await client.list_tools()).tools}
                        self.assertTrue(tools['get_feature_mcp_route'].annotations.read_only_hint)
                        self.assertTrue(tools['list_feature_mcp_routes'].annotations.read_only_hint)
                        listing=await client.call_tool('list_feature_mcp_routes',{})
                        self.assertFalse(listing.is_error,listing)
                        self.assertEqual(len(listing.structured_content['features']),188)
                        reports={}
                        for id in ['UI-02','CUT-05','FX-07','MSK-05','XCH-04','MED-11','AUD-10','XCH-10']:
                            result=await client.call_tool('get_feature_mcp_route',{'feature_id':id})
                            self.assertFalse(result.is_error,result)
                            self.assertFalse(result.structured_content['grantsApproval'])
                            self.assertNotIn(str(root),result.model_dump_json())
                            reports[id]=result.structured_content
                        for args in ({'feature_id':'ZZ-99'},{'feature_id':PRIVATE_PATH},
                                     {'feature_id':'UI-02','path':PRIVATE_PATH},{}):
                            result=await client.call_tool('get_feature_mcp_route',args)
                            self.assertTrue(result.is_error,result)
                            self.assertNotIn(PRIVATE_PATH,result.model_dump_json())
                        bad=await client.call_tool('list_feature_mcp_routes',{'path':PRIVATE_PATH})
                        self.assertTrue(bad.is_error);self.assertNotIn(PRIVATE_PATH,bad.model_dump_json())
                rev='sha256:'+'0'*64
                observed=await inventory('--enable-locale-catalog')
                self.assertEqual(set(observed),set(default)|set(reports['UI-02']['routes'][0]['tools']))
                split=next(r for r in reports['CUT-05']['routes'] if r['startupFlag']=='--approve-split-copy')
                self.assertEqual(split['startupArguments'],['SOURCE_ID','CLIP_ID','FRAME','REVISION'])
                approved=await inventory(split['startupFlag'],'project','clip','12',rev)
                self.assertEqual(set(approved),set(default)|set(split['tools']))
                preview=next(r for r in reports['FX-07']['routes'] if r['startupFlag']=='--enable-gaussian-blur-preview')
                observed=await inventory(preview['startupFlag'])
                self.assertEqual(set(observed),set(default)|set(preview['tools']))
                observed=await inventory('--enable-analysis-window')
                self.assertEqual(set(observed),set(default)|set(reports['MED-11']['routes'][0]['tools']))
                self.assertEqual(reports['XCH-04']['routes'][0]['startupFlag'],'--approve-premiere-native-inventory')
                vst=next(r for r in reports['AUD-10']['routes'] if r['startupFlag']=='--approve-fixed-vst3-copy')
                self.assertEqual(vst['startupArguments'],['ASSET_ID','WAV_SHA256','PREVIOUS_ID_OR_DASH','PREVIOUS_WAV_SHA256_OR_DASH'])
                self.assertTrue(vst['requiresExactOperatorApproval']);self.assertTrue(vst['opensMedia'])
                observed=await inventory(vst['startupFlag'],'1'*32,'2'*64,'-','-')
                self.assertEqual(set(observed),set(vst['tools'])) # exclusive, no default tools
                parameter=next(r for r in reports['AUD-10']['routes'] if r['startupFlag']=='--approve-fixed-vst3-parameter-copy')
                self.assertEqual(parameter['startupArguments'],['ASSET_ID','WAV_SHA256','STEP_INDEX','PREVIOUS_ID_OR_DASH','PREVIOUS_WAV_SHA256_OR_DASH'])
                self.assertTrue(parameter['requiresExactOperatorApproval']);self.assertTrue(parameter['opensMedia'])
                observed=await inventory(parameter['startupFlag'],'1'*32,'2'*64,'2','-','-')
                self.assertEqual(set(observed),set(parameter['tools']))
                plugin=next(r for r in reports['AUD-10']['routes'] if r['startupFlag']=='--approve-audio-plugin-selection')
                self.assertEqual(plugin['startupArguments'],['STAGED_TOKEN','FORMAT','BUNDLE_BASENAME','INVENTORY_SHA256'])
                self.assertTrue(plugin['requiresExactOperatorApproval']);self.assertTrue(plugin['opensMedia'])
                observed=await inventory(plugin['startupFlag'],'1'*32,'vst3','Fixture.vst3','2'*64)
                self.assertEqual(set(observed),set(plugin['tools'])) # exclusive, no default tools
                psd=next(r for r in reports['XCH-10']['routes'] if r['startupFlag']=='--approve-psd-vector-rectangle')
                self.assertEqual(psd['startupArguments'],['APPROVAL_ID','PSD_SHA256'])
                self.assertTrue(psd['requiresExactOperatorApproval']);self.assertTrue(psd['opensMedia'])
                observed=await inventory(psd['startupFlag'],'a'*32,'1'*64)
                self.assertEqual(set(observed),set(default)|set(psd['tools']))
                title=next(r for r in reports['XCH-10']['routes'] if r['startupFlag']=='--approve-psd-visible-title-copy')
                self.assertEqual(title['startupArguments'],['APPROVAL_ID','PSD_SHA256'])
                self.assertTrue(title['requiresExactOperatorApproval']);self.assertTrue(title['opensMedia'])
                observed=await inventory(title['startupFlag'],'a'*32,'1'*64)
                self.assertEqual(set(observed),set(default)|set(title['tools']))
            asyncio.run(run())
            self.assertEqual({p.name for p in root.iterdir()},{'projects','media','mcp-media-import'})
if __name__=='__main__':unittest.main()
