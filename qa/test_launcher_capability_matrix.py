"""Pure catalog/launcher evidence; no actual tools, media, server or install."""
import unittest
from types import SimpleNamespace
from unittest.mock import patch
import launcher_preflight as launcher
import media_toolchain
import offline_media_routes as routes

ENCODERS='''Encoders:
 V..... = Video
 A..... = Audio
 .F.... = Frame threading
 ..S... = Slice threading
 ...X.. = Experimental
 ....B. = Draw band
 .....D = Direct render
 ------
 V....D libx264 H264
 A..... aac Audio
 V..... h264_videotoolbox VT
 V..... hevc_videotoolbox VT
 V..... libx265 HEVC
 V..... prores_ks ProRes
 A..... pcm_s24le PCM
 A..... pcm_f32le Float PCM
 V..... png PNG
 V..... tiff TIFF
'''
FILTERS='''Filters:
 T.. = Timeline support
 .S. = Slice threading
 ..C = Command support
 A = Audio input/output
 V = Video input/output
 N = Dynamic type
 | = Source/sink
 ... color |->V
 ... sine |->A
 ..C drawtext V->V
 .SC scale V->V
 .S. zscale V->V
 .S. tonemap V->V
'''
MUXERS='''Formats:
 D.. = Demuxing supported
 .E. = Muxing supported
 ..d = Is a device
 ---
  E  mp4 MP4
  E  mov MOV
  E  wav WAV
  E  image2 image
  Ed audiotoolbox Device
'''
DECODERS='Decoders:\n V..... h264 Video\n A..... aac Audio\n V..... prores Video\n A..... pcm_s24le Audio\n'
DEMUXERS='Formats:\n D  mov,mp4,m4a MOV\n D d avfoundation Device\n'
DEVICES='Devices:\n D  lavfi Filter device\n  E  audiotoolbox Device\n'
PROTOCOLS='Supported file protocols:\nInput:\n file\n pipe\nOutput:\n file\n pipe\n'
LISTINGS=dict(zip(('-encoders','-filters','-muxers','-decoders','-demuxers','-devices','-protocols'),
                  (ENCODERS,FILTERS,MUXERS,DECODERS,DEMUXERS,DEVICES,PROTOCOLS)))


class MatrixTests(unittest.TestCase):
    def inventory(self):
        full={}
        for kind,(option,_,_) in routes.LISTS.items():
            full.update(routes.parse_diagnostic_listing(kind,LISTINGS[option]))
        full.update(routes.parse_diagnostic_listing('protocol',PROTOCOLS))
        return full

    def test_realistic_format_grammars_and_exact_tokens(self):
        full=self.inventory()
        self.assertEqual(full['muxer'],{'mp4','mov','wav','image2','audiotoolbox'})
        self.assertEqual(full['demuxer'],{'mov','mp4','m4a','avfoundation'})
        self.assertEqual(full['inputDevice'],{'lavfi'})
        self.assertIn('drawtext',full['filter'])
        self.assertNotIn('libx264',routes.parse_diagnostic_listing('encoder','Encoders:\n V..... libx264rgb\n')['encoder'])
        for heading in ('Muxers:','File formats:','Formats:'):
            self.assertEqual(routes.parse_diagnostic_listing('muxer',heading+'\n E mov,mp4\n')['muxer'],{'mov','mp4'})

    def test_unknown_refusal(self):
        for kind,body in (('encoder','Encoders:\n V..... aac\n extra weird row\n'),
                          ('encoder','Encoders:\n'),
                          ('filter','Filters:\n invalid row\n'),
                          ('muxer','Formats:\n D mov MOV\n'),
                          ('muxer','Formats:\n E mov,,mp4\n'),
                          ('filter','x'*(512*1024+1))):
            with self.subTest(kind=kind,body=body[:100]),self.assertRaises(ValueError):
                routes.parse_diagnostic_listing(kind,body)

    def test_all_routes_share_catalog_and_separate_smoke(self):
        inventory=self.inventory();report=routes.plan(inventory)
        self.assertEqual(set(report),set(routes.ROUTE_LABELS))
        self.assertTrue(all(r['status']=='namedComponentsListed' and not r['executionVerified'] for r in report.values()))
        lines=list(routes.report_rows(inventory,smoke=True))
        self.assertEqual(len(lines),len(routes.ROUTES)+1)
        self.assertEqual(sum('출력 검사 통과' in x for x in lines),1)
        self.assertTrue(all('실행 미검증' in x for x in lines[1:] if '출력 검사 통과' not in x))
        failed=list(routes.report_rows(inventory,smoke=False))
        self.assertEqual(sum('출력 검사 실패' in x for x in failed),1)
        self.assertEqual(sum('[기본 요구' in x for x in lines),3)

    def test_missing_known_component_and_unknown_list_are_distinct(self):
        inventory=self.inventory()
        inventory['encoder'].remove('libx265')
        inventory['muxer'].remove('mov')
        del inventory['filter']
        rows=routes.plan(inventory)
        self.assertEqual(rows['softwareHevcExport']['missing'],['encoder:libx265'])
        self.assertEqual(rows['hardwareHevcExport']['status'],'namedComponentsListed')
        self.assertEqual(rows['proresMovExport']['missing'],['muxer:mov'])
        self.assertEqual(rows['titles']['status'],'inventoryUnknown')
        self.assertEqual(rows['titles']['unknown'],['filter:drawtext'])

    def test_stem_float_pcm_is_distinct_from_ordinary_wav(self):
        inventory=self.inventory()
        inventory['encoder'].remove('pcm_f32le')
        rows=routes.plan(inventory)
        self.assertEqual(rows['wavExport']['status'],'namedComponentsListed')
        self.assertEqual(rows['audioStemsExport']['status'],'blockedByUnlistedComponent')
        self.assertEqual(rows['audioStemsExport']['missing'],['encoder:pcm_f32le'])

    def invoke(self,detail=False,capabilities=False,smoke=True,overrides=None):
        calls=[];notes=[]
        def run(args):
            calls.append(args[-1]);body=(overrides or {}).get(args[-1],LISTINGS.get(args[-1]))
            return None if body is None else SimpleNamespace(returncode=0,stdout=body.encode())
        with patch.object(media_toolchain,'configured_pair',return_value=None),patch.object(launcher,'_tool',side_effect=('/fixture/ffmpeg','/fixture/ffprobe')),patch.object(launcher,'_run',side_effect=run),patch.object(launcher,'_smoke',return_value=smoke) as runtime:
            result=launcher.evaluate(notes.append,detail,capabilities=capabilities)
        return result,calls,notes,runtime.call_count

    def test_quick_and_workspace_do_not_collect_extra_queries(self):
        result,calls,notes,smokes=self.invoke()
        self.assertTrue(result);self.assertEqual(calls,['-encoders']);self.assertEqual(smokes,0)
        result,calls,notes,smokes=self.invoke(detail=True)
        self.assertTrue(result);self.assertEqual(calls,['-encoders','-filters']);self.assertEqual(smokes,1)
        self.assertFalse(any('오프라인 기능 목록' in x for x in notes))

    def test_explicit_check_collects_shared_catalog_without_gating_optional(self):
        result,calls,notes,smokes=self.invoke(capabilities=True,overrides={'-muxers':None})
        self.assertTrue(result);self.assertEqual(set(calls),set(LISTINGS));self.assertEqual(len(calls),7)
        self.assertEqual(smokes,1)
        self.assertTrue(any('목록 확인 불가' in x and 'muxer:mov' in x for x in notes))
        self.assertTrue(any('출력 검사 통과' in x for x in notes))
        result,calls,notes,smokes=self.invoke(capabilities=True,smoke=False)
        self.assertFalse(result);self.assertEqual(smokes,1);self.assertTrue(any('출력 검사 실패' in x for x in notes))

    def test_missing_required_encoder_still_fails_without_smoke(self):
        result,calls,notes,smokes=self.invoke(capabilities=True,overrides={'-encoders':'Encoders:\n V..... h264_videotoolbox VT\n A..... aac Audio\n'})
        self.assertFalse(result);self.assertEqual(smokes,0)
        self.assertTrue(any('누락: encoder:libx264' in x for x in notes))
        self.assertEqual(set(calls),set(LISTINGS))

    def test_media_toolchain_check_vs_workspace_dispatch(self):
        with patch.object(media_toolchain,'pair',return_value=('/fixture/ffmpeg','/fixture/ffprobe')),patch('parallel_launcher.parse_port',return_value=18879),patch('parallel_launcher.start',return_value=0) as start,patch.object(launcher,'evaluate',return_value=True) as check,patch.dict('os.environ',{},clear=True):
            self.assertEqual(media_toolchain.main(['check','/fixture']),0)
            check.assert_called_once_with(detail=True,capabilities=True);start.assert_not_called()
            check.reset_mock()
            self.assertEqual(media_toolchain.main(['workspace','/fixture','18879']),0)
            check.assert_called_once_with(detail=True,capabilities=False);start.assert_called_once_with(18879)


if __name__=='__main__':unittest.main()
