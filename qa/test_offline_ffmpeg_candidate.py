import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

import offline_ffmpeg_candidate as candidate


def fixture(base_overrides=None,comp_overrides=None,missing=None):
    base={k:'1' for k in candidate.BASE_ON}|{k:'0' for k in candidate.BASE_OFF}
    base.update(OS_NAME='darwin',FFMPEG_LICENSE='"LGPL version 2.1 or later"')
    comp={'CONFIG_'+k:'1' for k in candidate.COMPONENTS_ON}|{
        'CONFIG_'+k:'0' for k in candidate.COMPONENTS_OFF}
    comp.update(CONFIG_DRAWTEXT_FILTER='0',CONFIG_ZSCALE_FILTER='0',CONFIG_TONEMAP_FILTER='1')
    base.update(base_overrides or {});comp.update(comp_overrides or {})
    if missing:base.pop(missing,None);comp.pop(missing,None)
    def header(guard,values):
        return '#ifndef '+guard+'\n#define '+guard+'\n'+''.join(
            '#define '+key+' '+val+'\n' for key,val in sorted(values.items()))+'#endif\n'
    return header('FFMPEG_CONFIG_H',base),header('FFMPEG_CONFIG_COMPONENTS_H',comp)


class ConfigureEvidence(unittest.TestCase):
    def test_candidate_is_not_current_editor_compatibility(self):
        r=candidate.inspect(*fixture())
        self.assertTrue(r['headerContractMatches'])
        self.assertFalse(r['currentLauncherRequiredEncoderListed'])
        self.assertTrue(r['existingRendererMigrationRequired'])
        self.assertFalse(r['existingLauncherCompatibilityVerified'])
        self.assertFalse(r['runtimeExecuted'])
        self.assertFalse(r['redistributionRightsVerified'])
        self.assertEqual(r['declaredLegacyCapabilities']['pq_hlg_to_sdr'],
                         {'ZSCALE_FILTER':False,'TONEMAP_FILTER':True})

    def test_reject_gpl_nonfree_static_unknown_missing_and_missing_vt(self):
        for args in ({'base_overrides':{'CONFIG_GPL':'1'}},
                     {'base_overrides':{'CONFIG_NONFREE':'1'}},
                     {'base_overrides':{'CONFIG_STATIC':'1'}},
                     {'base_overrides':{'CONFIG_LIBZIMG':'1'}},
                     {'comp_overrides':{'CONFIG_H264_VIDEOTOOLBOX_ENCODER':'0'}},
                     {'missing':'CONFIG_VIDEOTOOLBOX'},
                     {'missing':'CONFIG_LIBX264_ENCODER'},
                     {'base_overrides':{'CONFIG_NETWORK':'1'}},
                     {'base_overrides':{'FFMPEG_LICENSE':'"unrecognized"'}},
                     {'base_overrides':{'CONFIG_GPL':'true'}}):
            with self.subTest(args=args):self.assertFalse(candidate.inspect(*fixture(**args))['headerContractMatches'])
        a,b=fixture()
        with self.assertRaises(ValueError):candidate.inspect(a+'#define CONFIG_GPL 1\n',b)

    def test_explicit_cli_pure_config_and_no_linked_header(self):
        with tempfile.TemporaryDirectory(prefix='cut-ffmpeg-config-') as folder:
            d=Path(folder).resolve()
            a,b=fixture();h=d/'config.h';c=d/'config_components.h';h.write_text(a);c.write_text(b)
            with contextlib.redirect_stdout(io.StringIO()) as capture:
                self.assertEqual(candidate.main(['check-headers',str(h),str(c)]),0)
            self.assertFalse(json.loads(capture.getvalue())['runtimeExecuted'])
            linked=d/'copy';linked.symlink_to(h)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(candidate.main(['check-headers',str(linked),str(c)]),1)
            with contextlib.redirect_stdout(io.StringIO()) as capture:
                self.assertEqual(candidate.main(['plan']),0)
            plan=json.loads(capture.getvalue());self.assertFalse(plan['buildExecuted'])
            self.assertIn('--disable-gpl',plan['configureArgv'])
            self.assertIn('--enable-videotoolbox',plan['configureArgv'])
            self.assertIn('--disable-static',plan['configureArgv'])

if __name__=='__main__':unittest.main()
